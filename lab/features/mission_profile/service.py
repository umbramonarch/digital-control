import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any
import numpy as np
from lab.core.registry import get_plugin
from lab.core.schema import ComponentProfile, ProjectBundle, SpecModel, load_project
from lab.core.signals import decimate_envelope
from lab.core.simba import run_transient
from lab.features.mission_profile.contract import (
    MissionAssertion,
    MissionRequest,
    MissionResponse,
    MissionTrace,
    MissionWindow,
    TempMissionResult,
    ThermalDeltaRow,
)
from lab.plugins.analysis.reaction_time import cycle_average_waveform, measure_waveform_reaction
import lab.plugins.component.capacitor
import lab.plugins.component.diode
import lab.plugins.component.inductor
import lab.plugins.component.mosfet
import lab.plugins.component.shunt
from lab.plugins.controller.c_firmware import amalgamate_for_simba
from lab.plugins.stimulus.load_sequence import (
    build_load_sequence_branches,
    build_steps_events,
    extract_fault_episodes,
)
from lab.plugins.topology.buck_nonsync import build_buck_netlist

_STATE_SOFT_START = 0
_STATE_NORMAL = 1
_STATE_DETECT = 2
_STATE_PHASE1 = 4
_STATE_PHASE2 = 5
_STATE_PHASE3 = 6
_STATE_LATCHED = 7


def run_mission_worker(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = MissionRequest.model_validate(params)
    return run_mission_profile(project_dir, req).model_dump(mode="json")


def run_mission_profile(project_dir: Path, req: MissionRequest) -> MissionResponse:
    t_start = time.perf_counter()
    bundle = load_project(project_dir)
    spec = bundle.spec
    mission = bundle.scenarios.mission
    vin_v = float(req.vin_v) if req.vin_v is not None else float(mission.vin_v)
    temps = list(req.temperatures_c) if req.temperatures_c is not None else [float(t) for t in spec.thermal.temperatures_c]

    if req.parts not in bundle.components.profiles:
        raise KeyError("unknown component profile: " + req.parts)

    req_dict = req.model_dump(mode="json")
    _, _, end_time_s, schedule_rows = _resolve_load_plan(bundle, req_dict)

    can_parallel = len(temps) > 1 and not multiprocessing.current_process().daemon
    raw_results: list[dict[str, Any]]
    if can_parallel:
        with ProcessPoolExecutor(max_workers=2) as pool:
            futs = [
                pool.submit(
                    _run_temp_task,
                    str(project_dir),
                    vin_v,
                    req.parts,
                    req.quantize,
                    temp_c,
                    req_dict,
                )
                for temp_c in temps
            ]
            raw_results = [f.result() for f in futs]
    else:
        raw_results = [
            _run_temp_task(
                str(project_dir),
                vin_v,
                req.parts,
                req.quantize,
                temp_c,
                req_dict,
            )
            for temp_c in temps
        ]

    temp_models: list[TempMissionResult] = []
    all_assertions: list[MissionAssertion] = []
    windows_map: dict[str, dict[str, Any]] = {}

    for item in raw_results:
        temp_key = f"{int(item['temp_c'])}C"
        overview_traces = {
            k: MissionTrace(key=k, unit=v["unit"], time_s=v["time_s"], values=v["values"])
            for k, v in item["overview"].items()
        }
        temp_models.append(
            TempMissionResult(
                temp_c=float(item["temp_c"]),
                wall_time_s=float(item["wall_time_s"]),
                overview=overview_traces,
                worst_reaction_ms=float(item["worst_reaction_ms"]),
                binding_case=str(item["binding_case"]),
                latches_verified=int(item["latches_verified"]),
                recoveries_verified=int(item["recoveries_verified"]),
                all_passed=bool(item["all_passed"]),
            )
        )
        all_assertions.extend(MissionAssertion(**a) for a in item["assertions"])
        for win in item["windows"]:
            wid = win["id"]
            if wid not in windows_map:
                windows_map[wid] = {
                    "id": wid,
                    "label": win["label"],
                    "fault_time_s": float(win["fault_time_s"]),
                    "t_start_s": float(win["t_start_s"]),
                    "t_end_s": float(win["t_end_s"]),
                    "traces_by_temp": {},
                }
            windows_map[wid]["traces_by_temp"][temp_key] = {
                k: MissionTrace(key=k, unit=v["unit"], time_s=v["time_s"], values=v["values"])
                for k, v in win["traces"].items()
            }

    windows = [
        MissionWindow(
            id=w["id"],
            label=w["label"],
            fault_time_s=w["fault_time_s"],
            t_start_s=w["t_start_s"],
            t_end_s=w["t_end_s"],
            traces_by_temp=w["traces_by_temp"],
        )
        for w in windows_map.values()
    ]
    thermal_delta = _build_thermal_delta(raw_results, req.load_mode)
    ok = bool(all_assertions) and all(a.passed for a in all_assertions)
    return MissionResponse(
        ok=ok,
        vin_v=vin_v,
        parts=req.parts,
        quantize=req.quantize,
        load_mode=req.load_mode,
        load_schedule=schedule_rows,
        end_time_s=float(end_time_s),
        wall_time_s=time.perf_counter() - t_start,
        cached=False,
        temperatures=temp_models,
        windows=windows,
        assertions=all_assertions,
        thermal_delta=thermal_delta,
    )


def _run_temp_task(
    project_dir_str: str,
    vin_v: float,
    parts: str,
    quantize: bool,
    temp_c: float,
    req_dict: dict[str, Any],
) -> dict[str, Any]:
    t0 = time.perf_counter()
    project_dir = Path(project_dir_str)
    bundle = load_project(project_dir)
    spec = bundle.spec
    profile = bundle.components.profiles[parts]
    resolved = _resolve_component_params(spec, profile, temp_c)
    fw_code = amalgamate_for_simba(project_dir, quantize=quantize, parts=parts)

    base_load_ohm, branches, end_time_s, schedule_rows = _resolve_load_plan(bundle, req_dict)
    load_mode = str(req_dict.get("load_mode", "quint4_mission"))
    overview_points = int(req_dict.get("overview_points", 3200))
    if float(end_time_s) > 2.0:
        overview_points = max(overview_points, 6000)
    window_points = int(req_dict.get("window_points", 1200))

    netlist = build_buck_netlist(
        spec=spec,
        profile=profile,
        vin_v=vin_v,
        load_ohm=base_load_ohm,
        duty=spec.output.max_duty,
        temp_c=temp_c,
        end_time_s=float(end_time_s),
        control_mode="firmware",
        firmware_code=fw_code,
        fault_events=branches if branches else None,
        resolved_params=resolved,
        time_step_s=2e-8,
        name=f"{bundle.name}_{load_mode}_{int(temp_c)}c",
    )
    sim = run_transient(netlist)
    sigs = sim["signals"]

    ts = 1.0 / spec.control.control_hz
    t_cycle = 1.0 / spec.power_stage.fsw_hz
    overview: dict[str, dict[str, Any]] = {}
    for key in ("i_l", "v_out", "state", "enable", "iref"):
        sig = sigs[key]
        dt_t, dt_v = decimate_envelope(sig.time_s, sig.values, overview_points)
        overview[key] = {
            "unit": sig.unit,
            "time_s": [float(x) for x in dt_t],
            "values": [float(y) for y in dt_v],
        }

    st_t = np.asarray(sigs["state"].time_s)
    st_v = np.asarray(sigs["state"].values)
    il_v = np.asarray(sigs["i_l"].values)
    vo_v = np.asarray(sigs["v_out"].values)
    latch_pairs = _find_completed_latches(st_t, st_v)

    assertions: list[dict[str, Any]] = []
    windows: list[dict[str, Any]] = []
    worst_rx_ms = 0.0
    binding_case = ""
    latches_verified = 0
    recoveries_verified = 0
    summary_metrics: dict[str, float] = {
        "overall_peak_a": float(np.max(il_v)) if len(il_v) > 0 else 0.0,
        "end_vout_v": float(np.mean(vo_v[max(0, len(vo_v) - 200):])) if len(vo_v) > 0 else 0.0,
    }

    for l_idx, (entry_idx, exit_idx) in enumerate(latch_pairs):
        ep_lbl = (
            bundle.scenarios.mission.events[min(l_idx * 2 + 1, len(bundle.scenarios.mission.events) - 1)].label
            if load_mode == "quint4_mission"
            else f"latch_{l_idx + 1}"
        )
        latch_res = _verify_latch_interval(
            spec=spec,
            temp_c=temp_c,
            latch_num=l_idx + 1,
            ep_label=ep_lbl,
            entry_idx=entry_idx,
            exit_idx=exit_idx,
            sigs=sigs,
            ts=ts,
        )
        assertions.extend(latch_res["assertions"])
        if latch_res["latch_ok"]:
            latches_verified += 1
        if latch_res["recovery_ok"]:
            recoveries_verified += 1

    if load_mode == "quint4_mission":
        mission = bundle.scenarios.mission
        episodes = extract_fault_episodes(mission.events, spec.output.nom_load_ohm, mission.end_time_s)
        for idx, ep in enumerate(episodes):
            prev_latch_exit = float(st_t[latch_pairs[idx - 1][1]]) if idx > 0 and idx - 1 < len(latch_pairs) else 0.0
            next_limit = float(st_t[latch_pairs[idx][0]] + 0.005) if idx < len(latch_pairs) else float(mission.end_time_s)
            ep_res = _analyze_continuous_episode(
                spec=spec,
                temp_c=temp_c,
                ep=ep,
                win_start_s=prev_latch_exit,
                win_end_s=min(float(mission.end_time_s), next_limit),
                sigs=sigs,
                t_cycle=t_cycle,
                ts=ts,
                window_points=window_points,
            )
            assertions.extend(ep_res["assertions"])
            windows.append(ep_res["window"])
            summary_metrics.update(ep_res["summary"])
            if ep_res["worst_rx_ms"] > worst_rx_ms:
                worst_rx_ms = ep_res["worst_rx_ms"]
                binding_case = ep_res["binding_case"]
        all_passed = bool(assertions) and all(a["passed"] for a in assertions) and latches_verified >= 3
    else:
        custom_res = _analyze_custom_schedule(
            spec=spec,
            vin_v=vin_v,
            temp_c=temp_c,
            schedule_rows=schedule_rows,
            sigs=sigs,
            t_cycle=t_cycle,
            ts=ts,
        )
        assertions.extend(custom_res["assertions"])
        worst_rx_ms = float(custom_res["worst_rx_ms"])
        binding_case = str(custom_res["binding_case"])
        for l_idx, (_, exit_idx) in enumerate(latch_pairs):
            t_exit = float(st_t[exit_idx])
            z_start = max(0.0, t_exit - 0.005)
            z_end = min(float(end_time_s), t_exit + 0.025)
            rec_points = max(window_points, 1600)
            rec_traces: dict[str, dict[str, Any]] = {}
            for key in ("i_l", "v_out", "state", "enable", "iref"):
                sig = sigs[key]
                st_arr = np.asarray(sig.time_s)
                sv_arr = np.asarray(sig.values)
                mask = (st_arr >= z_start) & (st_arr <= z_end)
                dt_t, dt_v = decimate_envelope(st_arr[mask], sv_arr[mask], rec_points)
                rec_traces[key] = {
                    "unit": sig.unit,
                    "time_s": [float(x) for x in dt_t],
                    "values": [float(y) for y in dt_v],
                }
            windows.append({
                "id": f"recovery_{l_idx + 1}",
                "label": f"60 s Latch Exit & 3 ms Soft-Start Recovery #{l_idx + 1}",
                "fault_time_s": t_exit,
                "t_start_s": float(z_start),
                "t_end_s": float(z_end),
                "traces": rec_traces,
            })
        all_passed = bool(assertions) and all(a["passed"] for a in assertions)

    return {
        "temp_c": float(temp_c),
        "wall_time_s": time.perf_counter() - t0,
        "overview": overview,
        "worst_reaction_ms": worst_rx_ms,
        "binding_case": binding_case,
        "latches_verified": latches_verified,
        "recoveries_verified": recoveries_verified,
        "all_passed": all_passed,
        "assertions": assertions,
        "windows": windows,
        "summary": summary_metrics,
    }


def _resolve_load_plan(
    bundle: ProjectBundle,
    req_dict: dict[str, Any],
) -> tuple[float, list[dict[str, Any]], float, list[dict[str, Any]]]:
    spec = bundle.spec
    load_mode = str(req_dict.get("load_mode", "quint4_mission"))
    if load_mode == "quint4_mission":
        mission = bundle.scenarios.mission
        nom = float(spec.output.nom_load_ohm)
        branches = build_load_sequence_branches(mission.events, nom, float(mission.end_time_s))
        rows = _events_to_schedule(mission.events, float(mission.end_time_s))
        return nom, branches, float(mission.end_time_s), rows

    if load_mode == "constant":
        r_const = float(req_dict.get("constant_load_ohm") or spec.output.nom_load_ohm)
        dur_s = float(req_dict.get("constant_duration_s", 0.060))
        delay_s = float(req_dict.get("constant_delay_s", 0.005))
        steps: list[tuple[str, float, float]] = []
        if delay_s > 0.0:
            steps.append(("nominal_pre", float(spec.output.nom_load_ohm), delay_s))
        steps.append(("constant_load", r_const, dur_s))
    else:
        raw_steps = req_dict.get("custom_steps") or []
        if raw_steps:
            steps = [(str(s["label"]), float(s["load_ohm"]), float(s["duration_s"])) for s in raw_steps]
        else:
            steps = [
                ("nominal", float(spec.output.nom_load_ohm), 0.015),
                ("overload_45a", 0.533333, 0.025),
                ("overload_85a", 0.282353, 0.045),
            ]

    events, base_load_ohm, total_end_s = build_steps_events(steps)
    branches = build_load_sequence_branches(events, base_load_ohm, total_end_s)
    rows: list[dict[str, Any]] = []
    t_cur = 0.0
    for idx, (lbl, r_ohm, d_s) in enumerate(steps, 1):
        rows.append({
            "index": idx,
            "label": lbl,
            "load_ohm": float(r_ohm),
            "t_start_s": t_cur,
            "t_end_s": t_cur + float(d_s),
            "duration_s": float(d_s),
        })
        t_cur += float(d_s)
    return base_load_ohm, branches, total_end_s, rows


def _events_to_schedule(events: list[Any], end_time_s: float) -> list[dict[str, Any]]:
    ordered = sorted(events, key=lambda e: float(e.time_s))
    rows: list[dict[str, Any]] = []
    for idx, ev in enumerate(ordered):
        t0 = float(ev.time_s)
        t1 = float(ordered[idx + 1].time_s) if idx + 1 < len(ordered) else float(end_time_s)
        rows.append({
            "index": idx + 1,
            "label": str(ev.label),
            "load_ohm": float(ev.load_ohm),
            "t_start_s": t0,
            "t_end_s": t1,
            "duration_s": max(0.0, t1 - t0),
        })
    return rows


def _analyze_custom_schedule(
    spec: SpecModel,
    vin_v: float,
    temp_c: float,
    schedule_rows: list[dict[str, Any]],
    sigs: dict[str, Any],
    t_cycle: float,
    ts: float,
) -> dict[str, Any]:
    st_t = np.asarray(sigs["state"].time_s)
    st_v = np.round(np.asarray(sigs["state"].values)).astype(int)
    il_t = np.asarray(sigs["i_l"].time_s)
    il_v = np.asarray(sigs["i_l"].values)
    vo_t = np.asarray(sigs["v_out"].time_s)
    vo_v = np.asarray(sigs["v_out"].values)

    tag = f"{int(temp_c)}c"
    max_rx_s = spec.targets.max_reaction_s
    band = spec.targets.reaction_band_fraction
    assertions: list[dict[str, Any]] = []
    worst_rx_ms = 0.0
    binding_case = ""

    for row in schedule_rows:
        lbl = str(row["label"])
        r_ohm = float(row["load_ohm"])
        t0 = float(row["t_start_s"])
        t1 = float(row["t_end_s"])
        dur = float(row["duration_s"])
        i_est = vin_v * spec.output.max_duty / max(r_ohm, 1e-4)

        il_mask = (il_t >= t0) & (il_t <= t1)
        vo_mask = (vo_t >= t0) & (vo_t <= t1)
        step_peak = float(np.max(il_v[il_mask])) if np.any(il_mask) else 0.0
        st_idx0 = int(np.searchsorted(st_t, t0))
        entry_state = int(st_v[min(st_idx0, len(st_v) - 1)]) if len(st_v) > 0 else 0

        if i_est >= spec.protection.trip_current_a and dur >= 0.002 and entry_state in (_STATE_SOFT_START, _STATE_NORMAL, _STATE_DETECT):
            ep_idx = np.where((st_t >= max(0.0, t0 - 2.0 * ts)) & (st_t <= t1))[0]
            seen_phases: list[int] = []
            ptimes: dict[int, float] = {}
            for i in ep_idx:
                sv = int(st_v[i])
                if sv in (_STATE_PHASE1, _STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED):
                    if not seen_phases or seen_phases[-1] != sv:
                        seen_phases.append(sv)
                    if sv not in ptimes:
                        ptimes[sv] = float(st_t[i])
            first_phase = seen_phases[0] if seen_phases else None
            iref_map = {
                _STATE_PHASE1: spec.protection.phase_one.current_a,
                _STATE_PHASE2: spec.protection.phase_two.current_a,
                _STATE_PHASE3: spec.protection.phase_three.current_a,
            }
            if first_phase in iref_map:
                iref_a = iref_map[first_phase]
                nxt_time = t1
                for nxt_state in (_STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED):
                    if nxt_state > first_phase and nxt_state in ptimes:
                        nxt_time = min(nxt_time, ptimes[nxt_state])
                        break
                avg0 = max(0.0, t0 - 0.0005)
                avg1 = min(t1, max(nxt_time, t0 + 0.002))
                m_sub = (il_t >= avg0 - 0.0002) & (il_t <= avg1 + 0.0002)
                ta, va = cycle_average_waveform(il_t[m_sub], il_v[m_sub], avg0, avg1, t_cycle)
                rx_s = measure_waveform_reaction(ta, va, t0, avg1, iref_a, band)
                rx_ms = rx_s * 1000.0 if rx_s is not None else -1.0
                passed = rx_s is not None and rx_s <= max_rx_s
                if rx_s is not None and rx_ms > worst_rx_ms:
                    worst_rx_ms = rx_ms
                    binding_case = f"{lbl}_{tag}"
                assertions.append({
                    "id": f"step_{row['index']}_{lbl}_{tag}",
                    "temp_c": temp_c,
                    "category": "overcurrent",
                    "episode": lbl,
                    "description": f"{lbl} ({r_ohm:.3f} Ohm, {dur * 1000.0:.1f} ms) settle to {iref_a:.0f} A",
                    "measured": f"{rx_ms:.3f} ms (pk {step_peak:.1f} A)" if rx_s is not None else f"unsettled (pk {step_peak:.1f} A)",
                    "target": f"<= {max_rx_s * 1000.0:.2f} ms",
                    "passed": passed,
                    "detail": f"states={[int(x) for x in seen_phases]}",
                })
            else:
                v_mean = float(np.mean(vo_v[vo_mask])) if np.any(vo_mask) else 0.0
                i_mean = float(np.mean(il_v[il_mask])) if np.any(il_mask) else 0.0
                assertions.append({
                    "id": f"step_{row['index']}_{lbl}_{tag}",
                    "temp_c": temp_c,
                    "category": "overcurrent",
                    "episode": lbl,
                    "description": f"{lbl} ({r_ohm:.3f} Ohm, {dur * 1000.0:.1f} ms) OCP trip",
                    "measured": f"iL={i_mean:.1f} A, Vo={v_mean:.2f} V",
                    "target": "Enter OCP phase",
                    "passed": False,
                    "detail": f"entry_state={entry_state}, states={seen_phases}",
                })
        else:
            ss_offset = spec.output.soft_start_s if t0 < spec.output.soft_start_s else min(0.002, dur * 0.3)
            t_set = min(t1, t0 + ss_offset)
            m_vo = (vo_t >= t_set) & (vo_t <= t1)
            m_il = (il_t >= t_set) & (il_t <= t1)
            v_mean = float(np.mean(vo_v[m_vo])) if np.any(m_vo) else (float(np.mean(vo_v[vo_mask])) if np.any(vo_mask) else 0.0)
            i_mean = float(np.mean(il_v[m_il])) if np.any(m_il) else (float(np.mean(il_v[il_mask])) if np.any(il_mask) else 0.0)
            no_trip_ok = True
            if i_est <= spec.protection.release_current_a - 1.0 and entry_state in (_STATE_SOFT_START, _STATE_NORMAL) and dur >= 0.004:
                m_st = (st_t >= t_set) & (st_t <= t1)
                bad = np.any(np.isin(st_v[m_st], [_STATE_PHASE1, _STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED])) if np.any(m_st) else False
                no_trip_ok = not bool(bad)
            assertions.append({
                "id": f"step_{row['index']}_{lbl}_{tag}",
                "temp_c": temp_c,
                "category": "load_step",
                "episode": lbl,
                "description": f"{lbl} ({r_ohm:.3f} Ohm, {dur * 1000.0:.1f} ms)",
                "measured": f"iL={i_mean:.2f} A, Vo={v_mean:.2f} V (pk {step_peak:.1f} A)",
                "target": "Nominal regulation" if no_trip_ok else "No false trip",
                "passed": no_trip_ok,
                "detail": f"entry_state={entry_state}",
            })

    return {
        "assertions": assertions,
        "worst_rx_ms": worst_rx_ms,
        "binding_case": binding_case,
    }


def _find_completed_latches(st_t: np.ndarray, st_v: np.ndarray) -> list[tuple[int, int]]:
    rounded = np.round(st_v).astype(int)
    pairs: list[tuple[int, int]] = []
    i = 0
    n = len(rounded)
    while i < n:
        if rounded[i] == _STATE_LATCHED:
            j = i + 1
            while j < n and rounded[j] == _STATE_LATCHED:
                j += 1
            if j < n and rounded[j] == _STATE_SOFT_START:
                pairs.append((i, j))
            i = j
        else:
            i += 1
    return pairs


def _verify_latch_interval(
    spec: SpecModel,
    temp_c: float,
    latch_num: int,
    ep_label: str,
    entry_idx: int,
    exit_idx: int,
    sigs: dict[str, Any],
    ts: float,
) -> dict[str, Any]:
    st_t = np.asarray(sigs["state"].time_s)
    st_v = np.round(np.asarray(sigs["state"].values)).astype(int)
    en_t = np.asarray(sigs["enable"].time_s)
    en_v = np.asarray(sigs["enable"].values)
    du_v = np.asarray(sigs["duty"].values)
    il_t = np.asarray(sigs["i_l"].time_s)
    il_v = np.asarray(sigs["i_l"].values)
    vo_t = np.asarray(sigs["v_out"].time_s)
    vo_v = np.asarray(sigs["v_out"].values)

    t_entry = float(st_t[entry_idx])
    t_exit = float(st_t[exit_idx])
    latch_dur_s = t_exit - t_entry

    en_mask = (en_t >= t_entry + ts) & (en_t <= t_exit - ts)
    max_en = float(np.max(np.abs(en_v[en_mask]))) if np.any(en_mask) else 0.0
    max_du = float(np.max(np.abs(du_v[en_mask]))) if np.any(en_mask) else 0.0

    settle_offset_s = 0.015
    il_mask = (il_t >= t_entry + settle_offset_s) & (il_t <= t_exit - ts)
    vo_mask = (vo_t >= t_entry + settle_offset_s) & (vo_t <= t_exit - ts)
    max_il = (
        float(np.max(np.abs(il_v[il_mask])))
        if np.any(il_mask)
        else float(np.max(np.abs(np.interp([t_entry + settle_offset_s, t_exit - ts], il_t, il_v))))
    )
    max_vo = (
        float(np.max(np.abs(vo_v[vo_mask])))
        if np.any(vo_mask)
        else float(np.max(np.abs(np.interp([t_entry + settle_offset_s, t_exit - ts], vo_t, vo_v))))
    )

    dur_ok = abs(latch_dur_s - spec.protection.latch_off_s) <= 0.002
    pwm_off_ok = max_en <= 0.01 and max_du <= 0.01 and max_il < 0.1 and max_vo < 0.1

    ss_end = exit_idx
    while ss_end < len(st_v) and st_v[ss_end] == _STATE_SOFT_START:
        ss_end += 1
    ss_ticks = ss_end - exit_idx
    ss_ms = ss_ticks * ts * 1000.0
    expected_ss = int(round(spec.output.soft_start_s / ts))
    tol_ss = max(2, int(round(0.00015 / ts)))
    recovery_ok = (expected_ss - tol_ss) <= ss_ticks <= (expected_ss + tol_ss)

    tag = f"{int(temp_c)}c"
    assertions = [
        {
            "id": f"latch_dur_{latch_num}_{tag}",
            "temp_c": temp_c,
            "category": "latch",
            "episode": f"latch_{latch_num}",
            "description": f"60 s latch-off #{latch_num} after {ep_label}",
            "measured": f"{latch_dur_s:.5f} s",
            "target": f"{spec.protection.latch_off_s:.3f} +/- 0.002 s",
            "passed": dur_ok,
            "detail": f"t_entry={t_entry:.5f}s t_exit={t_exit:.5f}s",
        },
        {
            "id": f"latch_off_{latch_num}_{tag}",
            "temp_c": temp_c,
            "category": "latch",
            "episode": f"latch_{latch_num}",
            "description": f"Latch #{latch_num} DC-DC completely off (PWM=0, iL=0)",
            "measured": f"en={max_en:.3f}, D={max_du:.3f}, |iL|={max_il:.4f} A",
            "target": "en=0, D=0, |iL|<0.1 A",
            "passed": pwm_off_ok,
            "detail": f"max_vout={max_vo:.4f} V",
        },
        {
            "id": f"rec_{latch_num}_{tag}",
            "temp_c": temp_c,
            "category": "recovery",
            "episode": f"recovery_{latch_num}",
            "description": f"3 ms soft-start recovery after latch #{latch_num}",
            "measured": f"{ss_ms:.2f} ms ({ss_ticks} ticks)",
            "target": f"{(expected_ss - tol_ss) * ts * 1000.0:.2f}..{(expected_ss + tol_ss) * ts * 1000.0:.2f} ms ({expected_ss - tol_ss}..{expected_ss + tol_ss} ticks)",
            "passed": recovery_ok,
            "detail": f"t_ss_start={t_exit:.5f}s",
        },
    ]
    return {
        "latch_ok": dur_ok and pwm_off_ok,
        "recovery_ok": recovery_ok,
        "assertions": assertions,
    }


def _analyze_continuous_episode(
    spec: SpecModel,
    temp_c: float,
    ep: Any,
    win_start_s: float,
    win_end_s: float,
    sigs: dict[str, Any],
    t_cycle: float,
    ts: float,
    window_points: int,
) -> dict[str, Any]:
    st_t = np.asarray(sigs["state"].time_s)
    st_v = np.asarray(sigs["state"].values)
    il_t = np.asarray(sigs["i_l"].time_s)
    il_v = np.asarray(sigs["i_l"].values)
    vo_t = np.asarray(sigs["v_out"].time_s)
    vo_v = np.asarray(sigs["v_out"].values)

    tag = f"{int(temp_c)}c"
    max_rx_s = spec.targets.max_reaction_s
    band = spec.targets.reaction_band_fraction
    assertions: list[dict[str, Any]] = []
    worst_rx_ms = 0.0
    binding_case = ""
    summary: dict[str, float] = {}

    if "short" in ep.label:
        expected_phases = [_STATE_PHASE1, _STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED]
        expected_str = "P1->P2->P3->Latch"
    elif "85a" in ep.label:
        expected_phases = [_STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED]
        expected_str = "P2->P3->Latch"
    else:
        expected_phases = [_STATE_PHASE3, _STATE_LATCHED]
        expected_str = "P3->Latch"

    seen_phases: list[int] = []
    phase_times: dict[int, float] = {}
    t_search_start = max(win_start_s, ep.fault_time_s - 2.0 * ts)
    ep_indices = np.where((st_t >= t_search_start) & (st_t <= win_end_s))[0]
    for i in ep_indices:
        sv = int(round(float(st_v[i])))
        if sv in (_STATE_PHASE1, _STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED):
            if not seen_phases or seen_phases[-1] != sv:
                seen_phases.append(sv)
            if sv not in phase_times:
                phase_times[sv] = float(st_t[i])

    seq_ok = seen_phases == expected_phases
    assertions.append({
        "id": f"seq_{ep.label}_{tag}",
        "temp_c": temp_c,
        "category": "sequence",
        "episode": ep.label,
        "description": f"{ep.label} follows {expected_str}",
        "measured": "->".join(str(x) for x in seen_phases),
        "target": expected_str,
        "passed": seq_ok,
        "detail": f"states={[int(x) for x in seen_phases]} at {tag}",
    })

    step_checks: list[tuple[str, float, float, float]] = []
    if "short" in ep.label:
        t_p2 = phase_times.get(_STATE_PHASE2, ep.fault_time_s + 0.015)
        t_p3 = phase_times.get(_STATE_PHASE3, t_p2 + 0.030)
        step_checks.append(("entry_p1", ep.fault_time_s, t_p2, spec.protection.phase_one.current_a))
        step_checks.append(("p1_to_p2", t_p2, t_p3, spec.protection.phase_two.current_a))
        step_checks.append(("p2_to_p3", t_p3, min(win_end_s, t_p3 + 0.015), spec.protection.phase_three.current_a))
    elif "85a" in ep.label:
        t_p3 = phase_times.get(_STATE_PHASE3, ep.fault_time_s + 0.030)
        step_checks.append(("entry_p2", ep.fault_time_s, t_p3, spec.protection.phase_two.current_a))
        step_checks.append(("p2_to_p3", t_p3, min(win_end_s, t_p3 + 0.015), spec.protection.phase_three.current_a))
    else:
        t_p3 = phase_times.get(_STATE_PHASE3, ep.fault_time_s)
        step_checks.append(("entry_p3", ep.fault_time_s, min(win_end_s, t_p3 + 0.020), spec.protection.phase_three.current_a))

    for step_name, ts_step, te_step, iref_a in step_checks:
        avg_start = max(win_start_s, ts_step - 0.0005)
        avg_end = min(win_end_s, max(te_step, ts_step + 0.003))
        il_win_mask = (il_t >= avg_start - 0.0002) & (il_t <= avg_end + 0.0002)
        t_avg, i_avg = cycle_average_waveform(il_t[il_win_mask], il_v[il_win_mask], avg_start, avg_end, t_cycle)
        rx_s = measure_waveform_reaction(t_avg, i_avg, ts_step, avg_end, iref_a, band)
        rx_ms = rx_s * 1000.0 if rx_s is not None else -1.0
        passed = rx_s is not None and rx_s <= max_rx_s
        if rx_s is not None and rx_ms > worst_rx_ms:
            worst_rx_ms = rx_ms
            binding_case = f"{ep.label}_{step_name}_{tag}"
        assertions.append({
            "id": f"rx_{ep.label}_{step_name}_{tag}",
            "temp_c": temp_c,
            "category": "reaction",
            "episode": ep.label,
            "description": f"{ep.label} {step_name} settle to {iref_a:.0f} A",
            "measured": f"{rx_ms:.3f} ms" if rx_s is not None else "unsettled",
            "target": f"<= {max_rx_s * 1000.0:.2f} ms",
            "passed": passed,
            "detail": f"iref={iref_a:.0f}A step_t={ts_step:.6f}s",
        })

    if ep.label == "short_2":
        f_mask = (il_t >= ep.fault_time_s) & (il_t <= min(win_end_s, ep.fault_time_s + 0.010))
        summary["short2_peak_a"] = float(np.max(il_v[f_mask])) if np.any(f_mask) else 0.0
        n_mask = (vo_t >= max(win_start_s, ep.fault_time_s - 0.020)) & (vo_t <= max(win_start_s + 0.001, ep.fault_time_s - 0.001))
        summary["nom_vout_v"] = float(np.mean(vo_v[n_mask])) if np.any(n_mask) else 0.0
        summary["worst_rx_ms"] = worst_rx_ms

    z_start = max(0.0, ep.fault_time_s - 0.002)
    z_end = min(win_end_s, ep.fault_time_s + 0.060)
    win_traces: dict[str, dict[str, Any]] = {}
    for key in ("i_l", "v_out", "state", "enable", "iref"):
        sig = sigs[key]
        st = np.asarray(sig.time_s)
        sv = np.asarray(sig.values)
        mask = (st >= z_start) & (st <= z_end)
        dt_t, dt_v = decimate_envelope(st[mask], sv[mask], window_points)
        win_traces[key] = {
            "unit": sig.unit,
            "time_s": [float(x) for x in dt_t],
            "values": [float(y) for y in dt_v],
        }

    return {
        "assertions": assertions,
        "worst_rx_ms": worst_rx_ms,
        "binding_case": binding_case,
        "summary": summary,
        "window": {
            "id": ep.label,
            "label": _window_label(ep.label),
            "fault_time_s": float(ep.fault_time_s),
            "t_start_s": float(z_start),
            "t_end_s": float(z_end),
            "traces": win_traces,
        },
    }


def _resolve_component_params(spec: SpecModel, profile: ComponentProfile, temp_c: float) -> dict[str, float]:
    merged: dict[str, float] = {}
    for role in ("mosfet", "diode", "inductor", "capacitor", "shunt"):
        fn = get_plugin("component", role)["evaluate"]
        merged.update(fn(spec, profile, temp_c))
    return merged


def _build_thermal_delta(raw_results: list[dict[str, Any]], load_mode: str) -> list[ThermalDeltaRow]:
    by_t = {int(round(r["temp_c"])): r for r in raw_results}
    r25 = by_t.get(25)
    r70 = by_t.get(70)
    if r25 is None or r70 is None:
        return []
    rx25 = float(r25["worst_reaction_ms"])
    rx70 = float(r70["worst_reaction_ms"])
    pk25 = float(r25["summary"].get("short2_peak_a", r25["summary"].get("overall_peak_a", 0.0)))
    pk70 = float(r70["summary"].get("short2_peak_a", r70["summary"].get("overall_peak_a", 0.0)))
    vo25 = float(r25["summary"].get("nom_vout_v", r25["summary"].get("end_vout_v", 0.0)))
    vo70 = float(r70["summary"].get("nom_vout_v", r70["summary"].get("end_vout_v", 0.0)))
    has_rx = rx25 > 0.0 or rx70 > 0.0
    return [
        ThermalDeltaRow(
            metric="Worst Reaction Time",
            val_25c=f"{rx25:.3f}" if rx25 > 0.0 else "--",
            val_70c=f"{rx70:.3f}" if rx70 > 0.0 else "--",
            delta=f"{rx70 - rx25:+.3f}" if has_rx else "--",
            unit="ms",
            note="<= 1.000 ms target across overcurrent steps",
        ),
        ThermalDeltaRow(
            metric="Final Short Peak i_L" if load_mode == "quint4_mission" else "Overall Peak i_L",
            val_25c=f"{pk25:.1f}",
            val_70c=f"{pk70:.1f}",
            delta=f"{pk70 - pk25:+.1f}",
            unit="A",
            note="R_ds(on) + DCR thermal coefficient",
        ),
        ThermalDeltaRow(
            metric="Nominal V_out (20 A)" if load_mode == "quint4_mission" else "End Window V_out",
            val_25c=f"{vo25:.3f}",
            val_70c=f"{vo70:.3f}",
            delta=f"{(vo70 - vo25) * 1000.0:+.1f} mV",
            unit="V",
            note="Copper + semiconductor conduction drop",
        ),
        ThermalDeltaRow(
            metric="60 s Latches & Recoveries",
            val_25c=f"{r25['latches_verified']} / {r25['recoveries_verified']}",
            val_70c=f"{r70['latches_verified']} / {r70['recoveries_verified']}",
            delta="0",
            unit="count",
            note="Completed 60 s PWM-off latch + 3 ms soft-start cycles",
        ),
    ]


def _window_label(ep_label: str) -> str:
    labels = {
        "short_1": "Episode 1: Short (P1->P2->P3)",
        "overload_45a": "Episode 2: 45 A (P3 only)",
        "overload_85a": "Episode 3: 85 A Post-Recovery (P2->P3)",
        "short_2": "Episode 4: Short (25 C vs 70 C)",
    }
    return labels.get(ep_label, ep_label)
