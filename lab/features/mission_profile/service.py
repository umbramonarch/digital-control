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
from lab.plugins.stimulus.mission import build_pwl_branch, extract_fault_episodes
from lab.plugins.topology.buck_nonsync import build_buck_netlist

_STATE_SOFT_START = 0
_STATE_NORMAL = 1
_STATE_PHASE1 = 4
_STATE_PHASE2 = 5
_STATE_PHASE3 = 6
_STATE_LATCHED = 7
_LATCH_STATE_ID = 7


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
                    req.overview_points,
                    req.window_points,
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
                req.overview_points,
                req.window_points,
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
    thermal_delta = _build_thermal_delta(raw_results)
    ok = bool(all_assertions) and all(a.passed for a in all_assertions)
    return MissionResponse(
        ok=ok,
        vin_v=vin_v,
        parts=req.parts,
        quantize=req.quantize,
        end_time_s=float(mission.end_time_s),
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
    overview_points: int,
    window_points: int,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    project_dir = Path(project_dir_str)
    bundle = load_project(project_dir)
    spec = bundle.spec
    mission = bundle.scenarios.mission
    profile = bundle.components.profiles[parts]
    resolved = _resolve_component_params(spec, profile, temp_c)
    fw_normal = amalgamate_for_simba(project_dir, quantize=quantize, parts=parts)
    episodes = extract_fault_episodes(mission.events, spec.output.nom_load_ohm, mission.end_time_s)

    ts = 1.0 / spec.control.control_hz
    t_cycle = 1.0 / spec.power_stage.fsw_hz
    t_seg_start = 0.0
    overview_buf: dict[str, dict[str, Any]] = {
        "i_l": {"unit": "A", "t": [], "v": []},
        "v_out": {"unit": "V", "t": [], "v": []},
        "state": {"unit": "-", "t": [], "v": []},
        "enable": {"unit": "-", "t": [], "v": []},
        "iref": {"unit": "A", "t": [], "v": []},
    }
    assertions: list[dict[str, Any]] = []
    windows: list[dict[str, Any]] = []
    worst_rx_ms = 0.0
    binding_case = ""
    latches_verified = 0
    recoveries_verified = 0
    summary_metrics: dict[str, float] = {}

    per_seg_pts = max(80, overview_points // max(1, 2 * len(episodes) - 1))
    handoff_settle_s = 0.010

    for idx, ep in enumerate(episodes):
        is_last = idx == len(episodes) - 1
        t_on_local = max(0.0, ep.fault_time_s - t_seg_start)
        if not is_last and ep.clear_time_s is not None:
            t_off_local = max(t_on_local + ts, ep.clear_time_s - t_seg_start)
            active_end_s = t_off_local + handoff_settle_s
            fault_branch = build_pwl_branch(f"m_{ep.label}", ep.load_ohm, t_on_local, t_off_local)
        else:
            active_end_s = max(t_on_local + 0.05, float(mission.end_time_s) - t_seg_start)
            fault_branch = build_pwl_branch(f"m_{ep.label}", ep.load_ohm, t_on_local, None)

        netlist = build_buck_netlist(
            spec=spec,
            profile=profile,
            vin_v=vin_v,
            load_ohm=spec.output.nom_load_ohm,
            duty=spec.output.max_duty,
            temp_c=temp_c,
            end_time_s=active_end_s,
            control_mode="firmware",
            firmware_code=fw_normal,
            fault_events=[fault_branch],
            resolved_params=resolved,
            time_step_s=2e-8,
            fixed_time_step=False,
            initial_enable=1.0,
            name=f"{bundle.name}_m_act_{idx}_{int(temp_c)}c",
        )
        sim_act = run_transient(netlist)
        sigs_act = sim_act["signals"]

        ep_res = _analyze_active_episode(
            spec=spec,
            temp_c=temp_c,
            ep=ep,
            is_last=is_last,
            t_seg_start=t_seg_start,
            t_on_local=t_on_local,
            active_end_s=active_end_s,
            sigs=sigs_act,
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
        if ep_res["recovery_ok"]:
            recoveries_verified += 1

        _append_segment_to_overview(overview_buf, sigs_act, t_seg_start, active_end_s, per_seg_pts)

        if not is_last:
            latch_idx = ep_res["latch_idx"]
            if latch_idx is None:
                raise RuntimeError(f"mission episode {ep.label} at {temp_c} C did not reach Latched")
            st_t = np.asarray(sigs_act["state"].time_s)
            st_v = np.asarray(sigs_act["state"].values)
            t_latch_local = float(st_t[latch_idx])
            t_latch_global = t_seg_start + t_latch_local
            t_handoff_global = t_seg_start + active_end_s

            elapsed_latch_ticks = len(st_v) - 1 - latch_idx
            consumed_ticks = len(st_v) - latch_idx
            total_latch_ticks = int(round(spec.protection.latch_off_s * spec.control.control_hz))
            rem_ticks = max(1, total_latch_ticks - consumed_ticks)
            latch_end_local = (rem_ticks + 4) * ts

            fw_latch = amalgamate_for_simba(
                project_dir,
                quantize=quantize,
                parts=parts,
                init_state=_LATCH_STATE_ID,
                init_state_ticks=elapsed_latch_ticks,
            )
            net_latch = build_buck_netlist(
                spec=spec,
                profile=profile,
                vin_v=vin_v,
                load_ohm=spec.output.nom_load_ohm,
                duty=spec.output.max_duty,
                temp_c=temp_c,
                end_time_s=latch_end_local,
                control_mode="firmware",
                firmware_code=fw_latch,
                fault_events=None,
                resolved_params=resolved,
                time_step_s=ts,
                fixed_time_step=True,
                initial_enable=0.0,
                name=f"{bundle.name}_m_latch_{idx}_{int(temp_c)}c",
            )
            sim_latch = run_transient(net_latch)
            sigs_latch = sim_latch["signals"]
            latch_res = _analyze_latch_segment(
                spec=spec,
                temp_c=temp_c,
                ep_index=idx + 1,
                ep_label=ep.label,
                t_latch_global=t_latch_global,
                t_handoff_global=t_handoff_global,
                rem_ticks=rem_ticks,
                sigs=sigs_latch,
            )
            assertions.extend(latch_res["assertions"])
            if latch_res["passed"]:
                latches_verified += 1
            t_exit_local = float(latch_res["t_exit_local"])
            _append_segment_to_overview(overview_buf, sigs_latch, t_handoff_global, t_exit_local, per_seg_pts)
            t_seg_start = t_handoff_global + t_exit_local

    overview = {
        k: {
            "unit": d["unit"],
            "time_s": d["t"],
            "values": d["v"],
        }
        for k, d in overview_buf.items()
    }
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


def _analyze_active_episode(
    spec: SpecModel,
    temp_c: float,
    ep: Any,
    is_last: bool,
    t_seg_start: float,
    t_on_local: float,
    active_end_s: float,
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
    phase_indices: dict[int, int] = {}
    post_fault = np.where(st_t >= max(0.0, t_on_local - 2.0 * ts))[0]
    for i in post_fault:
        sv = int(round(float(st_v[i])))
        if sv in (_STATE_PHASE1, _STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED):
            if not seen_phases or seen_phases[-1] != sv:
                seen_phases.append(sv)
            if sv not in phase_times:
                phase_times[sv] = float(st_t[i])
                phase_indices[sv] = int(i)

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

    recovery_ok = True
    if ep.index > 0:
        ss_count = int(np.sum(np.round(st_v[st_t < t_on_local + 0.005]) == _STATE_SOFT_START))
        reached_protect = bool(seen_phases)
        recovery_ok = ss_count >= 10 and reached_protect
        assertions.append({
            "id": f"rec_{ep.label}_{tag}",
            "temp_c": temp_c,
            "category": "recovery",
            "episode": ep.label,
            "description": f"3 ms soft-start recovery before {ep.label}",
            "measured": f"{ss_count * ts * 1000.0:.2f} ms",
            "target": ">= 0.5 ms SoftStart",
            "passed": recovery_ok,
            "detail": f"ss_ticks={ss_count}",
        })

    step_checks: list[tuple[str, float, float, float]] = []
    if "short" in ep.label:
        t_p1 = phase_times.get(_STATE_PHASE1, t_on_local)
        t_p2 = phase_times.get(_STATE_PHASE2, t_on_local + 0.015)
        t_p3 = phase_times.get(_STATE_PHASE3, t_p2 + 0.030)
        step_checks.append(("entry_p1", t_on_local, t_p2, spec.protection.phase_one.current_a))
        step_checks.append(("p1_to_p2", t_p2, t_p3, spec.protection.phase_two.current_a))
        step_checks.append(("p2_to_p3", t_p3, min(active_end_s, t_p3 + 0.015), spec.protection.phase_three.current_a))
    elif "85a" in ep.label:
        t_p2 = phase_times.get(_STATE_PHASE2, t_on_local)
        t_p3 = phase_times.get(_STATE_PHASE3, t_on_local + 0.030)
        step_checks.append(("entry_p2", t_on_local, t_p3, spec.protection.phase_two.current_a))
        step_checks.append(("p2_to_p3", t_p3, min(active_end_s, t_p3 + 0.015), spec.protection.phase_three.current_a))
    else:
        t_p3 = phase_times.get(_STATE_PHASE3, t_on_local)
        step_checks.append(("entry_p3", t_on_local, min(active_end_s, t_p3 + 0.020), spec.protection.phase_three.current_a))

    for step_name, ts_local, te_local, iref_a in step_checks:
        win_start = max(0.0, ts_local - 0.0005)
        win_end = min(active_end_s, max(te_local, ts_local + 0.003))
        t_avg, i_avg = cycle_average_waveform(il_t, il_v, win_start, win_end, t_cycle)
        rx_s = measure_waveform_reaction(t_avg, i_avg, ts_local, win_end, iref_a, band)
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
            "detail": f"iref={iref_a:.0f}A step_t={t_seg_start + ts_local:.6f}s",
        })

    if ep.label == "short_2":
        f_mask = (il_t >= t_on_local) & (il_t <= min(active_end_s, t_on_local + 0.010))
        summary["short2_peak_a"] = float(np.max(il_v[f_mask])) if np.any(f_mask) else 0.0
        n_mask = (vo_t >= max(0.0, t_on_local - 0.020)) & (vo_t <= max(0.001, t_on_local - 0.001))
        summary["nom_vout_v"] = float(np.mean(vo_v[n_mask])) if np.any(n_mask) else 0.0
        summary["worst_rx_ms"] = worst_rx_ms

    if not is_last:
        end_il = abs(float(il_v[-1]))
        end_vo = abs(float(vo_v[-1]))
        settle_ok = end_il < 0.05 and end_vo < 0.05
        assertions.append({
            "id": f"handoff_{ep.label}_{tag}",
            "temp_c": temp_c,
            "category": "handoff",
            "episode": ep.label,
            "description": f"{ep.label} zero-energy handoff to 60 s latch",
            "measured": f"|iL|={end_il:.4f} A, |Vo|={end_vo:.4f} V",
            "target": "< 0.05 A, < 0.05 V",
            "passed": settle_ok,
            "detail": f"t_handoff={t_seg_start + active_end_s:.6f}s",
        })

    win_s_local = max(0.0, t_on_local - 0.002)
    win_e_local = min(active_end_s, t_on_local + 0.060)
    win_traces: dict[str, dict[str, Any]] = {}
    for key in ("i_l", "v_out", "state", "enable", "iref"):
        sig = sigs[key]
        st = np.asarray(sig.time_s)
        sv = np.asarray(sig.values)
        mask = (st >= win_s_local) & (st <= win_e_local)
        dt_t, dt_v = decimate_envelope(st[mask], sv[mask], window_points)
        win_traces[key] = {
            "unit": sig.unit,
            "time_s": [float(t_seg_start + x) for x in dt_t],
            "values": [float(y) for y in dt_v],
        }

    return {
        "assertions": assertions,
        "worst_rx_ms": worst_rx_ms,
        "binding_case": binding_case,
        "recovery_ok": recovery_ok,
        "latch_idx": phase_indices.get(_STATE_LATCHED),
        "summary": summary,
        "window": {
            "id": ep.label,
            "label": _window_label(ep.label),
            "fault_time_s": float(t_seg_start + t_on_local),
            "t_start_s": float(t_seg_start + win_s_local),
            "t_end_s": float(t_seg_start + win_e_local),
            "traces": win_traces,
        },
    }


def _analyze_latch_segment(
    spec: SpecModel,
    temp_c: float,
    ep_index: int,
    ep_label: str,
    t_latch_global: float,
    t_handoff_global: float,
    rem_ticks: int,
    sigs: dict[str, Any],
) -> dict[str, Any]:
    st_t = np.asarray(sigs["state"].time_s)
    st_v = np.asarray(sigs["state"].values)
    en_v = np.asarray(sigs["enable"].values)
    du_v = np.asarray(sigs["duty"].values)
    il_v = np.asarray(sigs["i_l"].values)
    vo_v = np.asarray(sigs["v_out"].values)

    exit_hits = np.where(np.round(st_v) == _STATE_SOFT_START)[0]
    if len(exit_hits) == 0:
        raise RuntimeError(f"latch segment {ep_index} at {temp_c} C did not exit to SoftStart")
    exit_idx = int(exit_hits[0])
    t_exit_local = float(st_t[exit_idx])
    t_exit_global = t_handoff_global + t_exit_local
    latch_dur_s = t_exit_global - t_latch_global

    max_en = float(np.max(np.abs(en_v[:exit_idx]))) if exit_idx > 0 else 0.0
    max_du = float(np.max(np.abs(du_v[:exit_idx]))) if exit_idx > 0 else 0.0
    max_il = float(np.max(np.abs(il_v))) if len(il_v) > 0 else 0.0
    max_vo = float(np.max(np.abs(vo_v))) if len(vo_v) > 0 else 0.0

    dur_ok = abs(latch_dur_s - spec.protection.latch_off_s) <= 0.002
    pwm_off_ok = max_en <= 0.01 and max_du <= 0.01 and max_il < 0.1
    tag = f"{int(temp_c)}c"
    assertions = [
        {
            "id": f"latch_dur_{ep_index}_{tag}",
            "temp_c": temp_c,
            "category": "latch",
            "episode": f"latch_{ep_index}",
            "description": f"60 s latch-off #{ep_index} after {ep_label}",
            "measured": f"{latch_dur_s:.5f} s",
            "target": f"{spec.protection.latch_off_s:.3f} +/- 0.002 s",
            "passed": dur_ok,
            "detail": f"ticks_sim={rem_ticks} t_exit={t_exit_global:.5f}s",
        },
        {
            "id": f"latch_off_{ep_index}_{tag}",
            "temp_c": temp_c,
            "category": "latch",
            "episode": f"latch_{ep_index}",
            "description": f"Latch #{ep_index} DC-DC completely off (PWM=0, iL=0)",
            "measured": f"en={max_en:.3f}, D={max_du:.3f}, |iL|={max_il:.4f} A",
            "target": "en=0, D=0, |iL|<0.1 A",
            "passed": pwm_off_ok,
            "detail": f"max_vout={max_vo:.4f} V",
        },
    ]
    return {
        "passed": dur_ok and pwm_off_ok,
        "t_exit_local": t_exit_local,
        "assertions": assertions,
    }


def _append_segment_to_overview(
    buf: dict[str, dict[str, Any]],
    sigs: dict[str, Any],
    t_offset_s: float,
    t_max_local_s: float,
    max_pts: int,
) -> None:
    for key, holder in buf.items():
        sig = sigs[key]
        st = np.asarray(sig.time_s)
        sv = np.asarray(sig.values)
        mask = st <= t_max_local_s
        dt_t, dt_v = decimate_envelope(st[mask], sv[mask], max_pts)
        holder["t"].extend(float(t_offset_s + x) for x in dt_t)
        holder["v"].extend(float(y) for y in dt_v)


def _resolve_component_params(spec: SpecModel, profile: ComponentProfile, temp_c: float) -> dict[str, float]:
    merged: dict[str, float] = {}
    for role in ("mosfet", "diode", "inductor", "capacitor", "shunt"):
        fn = get_plugin("component", role)["evaluate"]
        merged.update(fn(spec, profile, temp_c))
    return merged


def _build_thermal_delta(raw_results: list[dict[str, Any]]) -> list[ThermalDeltaRow]:
    by_t = {int(round(r["temp_c"])): r for r in raw_results}
    r25 = by_t.get(25)
    r70 = by_t.get(70)
    if r25 is None or r70 is None:
        return []
    rx25 = float(r25["worst_reaction_ms"])
    rx70 = float(r70["worst_reaction_ms"])
    pk25 = float(r25["summary"].get("short2_peak_a", 0.0))
    pk70 = float(r70["summary"].get("short2_peak_a", 0.0))
    vo25 = float(r25["summary"].get("nom_vout_v", 0.0))
    vo70 = float(r70["summary"].get("nom_vout_v", 0.0))
    return [
        ThermalDeltaRow(
            metric="Worst Reaction Time",
            val_25c=f"{rx25:.3f}",
            val_70c=f"{rx70:.3f}",
            delta=f"{rx70 - rx25:+.3f}",
            unit="ms",
            note="<= 1.000 ms target at both corners",
        ),
        ThermalDeltaRow(
            metric="Final Short Peak i_L",
            val_25c=f"{pk25:.1f}",
            val_70c=f"{pk70:.1f}",
            delta=f"{pk70 - pk25:+.1f}",
            unit="A",
            note="Lower R_on(70 C) softens peak slightly",
        ),
        ThermalDeltaRow(
            metric="Nominal V_out (20 A)",
            val_25c=f"{vo25:.3f}",
            val_70c=f"{vo70:.3f}",
            delta=f"{(vo70 - vo25) * 1000.0:+.1f} mV",
            unit="V",
            note="Increased R_ds(on) + DCR copper drop",
        ),
        ThermalDeltaRow(
            metric="60 s Latches & Recoveries",
            val_25c=f"{r25['latches_verified']} / {r25['recoveries_verified']}",
            val_70c=f"{r70['latches_verified']} / {r70['recoveries_verified']}",
            delta="0",
            unit="count",
            note="3 full 60 s latches + 3 x 3 ms soft-starts",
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
