import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any
import numpy as np
from lab.core.lint import run_all_checks
from lab.core.registry import get_plugin
from lab.core.schema import ProjectBundle, SpecModel, load_project
from lab.core.simba import run_transient
from lab.core.statechart import check_statechart, load_statechart, render_c_table
from lab.features.verification.contract import (
    ExcludedCornerItem,
    GateResult,
    VerificationRequest,
    VerificationResponse,
)
from lab.plugins.analysis.margins import evaluate_margin_table
from lab.plugins.analysis.reaction_time import (
    cycle_average_waveform,
    evaluate_averaged_reaction_suite,
    measure_waveform_reaction,
)
import lab.plugins.component.capacitor
import lab.plugins.component.diode
import lab.plugins.component.inductor
import lab.plugins.component.mosfet
import lab.plugins.component.shunt
from lab.plugins.controller.c_firmware import (
    OcpSilDriver,
    amalgamate_for_simba,
    compile_firmware_dll,
    run_conformance,
    write_and_verify_amalgamation,
)
from lab.plugins.controller.digital_pi import (
    build_regulating_corners,
    evaluate_loop_bode,
    quantisation_audit,
)
from lab.plugins.stimulus.load_sequence import build_load_sequence_branches, extract_fault_episodes
from lab.plugins.topology.buck_nonsync import build_buck_netlist

_STATE_SOFT_START = 0
_STATE_DETECT = 2
_STATE_CLASSIFY = 3
_STATE_PHASE1 = 4
_STATE_PHASE2 = 5
_STATE_PHASE3 = 6
_STATE_LATCHED = 7


def run_verification_worker(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = VerificationRequest.model_validate(params)
    return run_verification(project_dir, req).model_dump(mode="json")


def run_verification(project_dir: Path, req: VerificationRequest) -> VerificationResponse:
    t0 = time.perf_counter()
    resolved_dir = project_dir.resolve()
    root = resolved_dir.parent.parent
    bundle = load_project(resolved_dir)
    if req.parts not in bundle.components.profiles:
        raise KeyError("unknown component profile: " + req.parts)

    g1 = _gate_lint_and_statechart(root, resolved_dir)
    g2 = _gate_csil_and_amalg(root, resolved_dir, req.parts)
    g3, min_pm, min_gm, excluded = _gate_bode_and_quantisation(bundle, req.parts)
    g4, avg_worst_ms = _gate_averaged_reactions(root, resolved_dir, bundle)
    g5, matrix_worst_ms = _gate_simba_closed_loop_matrix(resolved_dir, bundle, req.parts)
    g6, ss_worst_ms = _gate_simba_soft_start_short(resolved_dir, bundle, req.parts)

    gates = [g1, g2, g3, g4, g5, g6]
    mission_worst_ms: float | None = None
    if req.include_mission:
        g7, mission_worst_ms = _gate_simba_mission_dual_temp(resolved_dir, bundle, req.parts)
        gates.append(g7)

    passed_count = sum(1 for g in gates if g.passed)
    return VerificationResponse(
        ok=all(g.passed for g in gates),
        project=bundle.name,
        parts=req.parts,
        wall_time_s=time.perf_counter() - t0,
        cached=False,
        min_pm_deg=min_pm,
        min_gm_db=min_gm,
        averaged_worst_rx_ms=avg_worst_ms,
        simba_matrix_worst_rx_ms=matrix_worst_ms,
        soft_start_short_rx_ms=ss_worst_ms,
        mission_worst_rx_ms=mission_worst_ms,
        gates=gates,
        excluded_corners=excluded,
        assertions_total=len(gates),
        assertions_passed=passed_count,
    )


def _gate_lint_and_statechart(root: Path, project_dir: Path) -> GateResult:
    violations = run_all_checks(root)
    sc = load_statechart(project_dir)
    res = check_statechart(sc)
    expected_h = render_c_table(sc)
    table_h = (project_dir / "firmware" / "fault_fsm" / "fault_fsm_table.h").read_text(encoding="utf-8")
    fresh = expected_h == table_h
    ok = not violations and res.ok and fresh
    return GateResult(
        id="lint_statechart",
        name="Lint, Architecture DAG & Statechart Proof",
        category="formal",
        passed=ok,
        metric=f"{len(violations)} violations, {res.states_explored} states / {res.transitions_explored} edges",
        target="0 violations, fresh C tables",
        detail="table_fresh=" + str(fresh) if ok else "; ".join(violations + res.violations),
    )


def _gate_csil_and_amalg(root: Path, project_dir: Path, parts: str) -> GateResult:
    conf = run_conformance(project_dir, root / "build" / "sil")
    _, st_ideal = write_and_verify_amalgamation(project_dir, root / "build" / "simba_v_ideal", quantize=True, parts="ideal")
    _, st_parts = write_and_verify_amalgamation(project_dir, root / "build" / "simba_v_parts", quantize=True, parts=parts)
    amalg_ok = st_ideal == "PASS" and st_parts == "PASS"
    ok = conf.ok and amalg_ok
    return GateResult(
        id="c_sil_conformance",
        name="C99 Firmware (-Werror) & C-SIL Conformance",
        category="firmware",
        passed=ok,
        metric=f"{conf.ticks_checked} ticks across {conf.scenarios_checked} scenarios",
        target="100% FSM/output match, 0 warnings",
        detail=f"{conf.detail} | amalg ideal={st_ideal}, {parts}={st_parts}",
    )


def _gate_bode_and_quantisation(
    bundle: ProjectBundle,
    parts: str,
) -> tuple[GateResult, float, float, list[ExcludedCornerItem]]:
    spec = bundle.spec
    profiles = bundle.components.profiles
    names = [n for n in ("ideal", "reference_real", parts) if n in profiles]
    names = list(dict.fromkeys(names))
    corners, excluded_raw = build_regulating_corners(spec, profiles, names)
    kp = spec.control.tuning.kp
    ki = spec.control.tuning.ki
    m_res = evaluate_margin_table(spec, corners, lambda c: evaluate_loop_bode(spec, c, kp, ki))
    q_res = quantisation_audit(spec, corners)
    min_pm = float(m_res["min_pm_deg"])
    min_gm = float(m_res["min_gm_db"])
    q_pct = float(q_res["worst_pct_of_iref"])
    ok = bool(m_res["ok"]) and bool(q_res["passed"])
    excluded = [
        ExcludedCornerItem(
            load=str(e["load"]),
            setpoint=str(e["setpoint"]),
            reason=str(e["reason"]),
        )
        for e in excluded_raw
    ]
    return (
        GateResult(
            id="bode_quantisation",
            name="Digital Bode Margins & MCU Quantisation",
            category="control",
            passed=ok,
            metric=f"PM={min_pm:.2f} deg, GM={min_gm:.2f} dB, quant={q_pct:.3f}%",
            target=f"PM>={spec.targets.min_pm_deg:.0f} deg, GM>={spec.targets.min_gm_db:.0f} dB, q<1%",
            detail=f"{len(corners)} regulating corners ({len(excluded)} saturated corners excluded)",
        ),
        min_pm,
        min_gm,
        excluded,
    )


def _gate_averaged_reactions(
    root: Path,
    project_dir: Path,
    bundle: ProjectBundle,
) -> tuple[GateResult, float]:
    spec = bundle.spec
    profiles = bundle.components.profiles
    names = [n for n in ("ideal", "reference_real", "selected") if n in profiles]
    dll_path, err = compile_firmware_dll(project_dir, root / "build" / "sil")
    if dll_path is None:
        raise RuntimeError(err)
    rx = evaluate_averaged_reaction_suite(
        spec,
        profiles,
        lambda kp, ki, vf_ff, req_ff: OcpSilDriver(
            dll_path, bundle, quantize=True, kp=kp, ki=ki, vf_ff=vf_ff, req_ff=req_ff
        ),
        spec.control.tuning.kp,
        spec.control.tuning.ki,
        names,
    )
    worst_ms = float(rx["worst_reaction_s"]) * 1000.0
    ok = bool(rx["passed"])
    return (
        GateResult(
            id="averaged_reactions",
            name="Averaged State-Space + C-SIL Reaction Suite",
            category="control",
            passed=ok,
            metric=f"worst {worst_ms:.3f} ms ({len(rx['cases'])} transitions)",
            target=f"<= {spec.targets.max_reaction_s * 1000.0:.2f} ms",
            detail="binding=" + str(rx["binding_case"]),
        ),
        worst_ms,
    )


def _gate_simba_closed_loop_matrix(
    project_dir: Path,
    bundle: ProjectBundle,
    parts: str,
) -> tuple[GateResult, float]:
    spec = bundle.spec
    vins = [float(spec.input.min_v), float(spec.input.nom_v), float(spec.input.max_v)]
    temps = [float(t) for t in spec.thermal.temperatures_c]
    faults = ["short", "85a", "45a"]
    tasks = [
        (str(project_dir), parts, temp_c, vin_v, flt)
        for temp_c in temps
        for vin_v in vins
        for flt in faults
    ]
    results = _run_parallel_tasks(_simba_matrix_worker, tasks)
    all_rx = [r for item in results for r in item["reactions"]]
    worst_ms = max((float(r["rx_ms"]) for r in all_rx if r["rx_ms"] >= 0.0), default=0.0)
    worst_case = max(all_rx, key=lambda r: float(r["rx_ms"]), default={"label": "none"})
    all_ok = all(bool(r["passed"]) for r in all_rx)
    return (
        GateResult(
            id="simba_closed_loop_matrix",
            name="SIMBA Closed-Loop Corner Matrix (25/70 C)",
            category="simba",
            passed=all_ok,
            metric=f"worst {worst_ms:.3f} ms across {len(all_rx)} transitions",
            target=f"<= {spec.targets.max_reaction_s * 1000.0:.2f} ms",
            detail=f"{len(tasks)} live SIMBA runs ({parts}), binding={worst_case['label']}",
        ),
        worst_ms,
    )


def _gate_simba_soft_start_short(
    project_dir: Path,
    bundle: ProjectBundle,
    parts: str,
) -> tuple[GateResult, float]:
    spec = bundle.spec
    temps = [float(t) for t in spec.thermal.temperatures_c]
    tasks = [(str(project_dir), parts, temp_c) for temp_c in temps]
    results = _run_parallel_tasks(_soft_start_short_worker, tasks)
    all_ok = all(bool(r["ok"]) for r in results)
    worst_ms = max(float(r["worst_rx_ms"]) for r in results)
    details = "; ".join(
        f"{int(r['temp_c'])}C seq={r['seq']} P1={r['p1_ms']:.3f}ms"
        for r in results
    )
    return (
        GateResult(
            id="simba_soft_start_short",
            name="SIMBA Short-During-Soft-Start (t=1 ms)",
            category="simba",
            passed=all_ok,
            metric=f"worst {worst_ms:.3f} ms (25/70 C)",
            target=f"SoftStart->Detect->P1->P2->P3->Latch, <= {spec.targets.max_reaction_s * 1000.0:.2f} ms",
            detail=details,
        ),
        worst_ms,
    )


def _gate_simba_mission_dual_temp(
    project_dir: Path,
    bundle: ProjectBundle,
    parts: str,
) -> tuple[GateResult, float]:
    spec = bundle.spec
    temps = [float(t) for t in spec.thermal.temperatures_c]
    tasks = [(str(project_dir), parts, temp_c) for temp_c in temps]
    results = _run_parallel_tasks(_mission_gate_worker, tasks)
    all_ok = all(bool(r["ok"]) for r in results)
    worst_ms = max(float(r["worst_rx_ms"]) for r in results)
    total_asserts = sum(int(r["assertions_total"]) for r in results)
    passed_asserts = sum(int(r["assertions_passed"]) for r in results)
    details = "; ".join(
        f"{int(r['temp_c'])}C latches={r['latches']}/3 rec={r['recoveries']}/3 worst={r['worst_rx_ms']:.3f}ms"
        for r in results
    )
    return (
        GateResult(
            id="simba_mission_dual_temp",
            name="SIMBA Full 182.78 s Continuous Mission (25/70 C)",
            category="simba",
            passed=all_ok,
            metric=f"{passed_asserts}/{total_asserts} checks, worst {worst_ms:.3f} ms",
            target=f"3x60s latches, 3x3ms soft-start, <= {spec.targets.max_reaction_s * 1000.0:.2f} ms",
            detail=details,
        ),
        worst_ms,
    )


def _run_parallel_tasks(fn: Any, tasks: list[tuple[Any, ...]]) -> list[dict[str, Any]]:
    can_parallel = len(tasks) > 1 and not multiprocessing.current_process().daemon
    if not can_parallel:
        return [fn(*t) for t in tasks]
    with ProcessPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(fn, *t) for t in tasks]
        return [f.result() for f in futs]


def _simba_matrix_worker(
    project_dir_str: str,
    parts: str,
    temp_c: float,
    vin_v: float,
    fault_type: str,
) -> dict[str, Any]:
    project_dir = Path(project_dir_str)
    bundle = load_project(project_dir)
    spec = bundle.spec
    profile = bundle.components.profiles[parts]
    resolved = _resolve_component_params(spec, profile, temp_c)
    fw = amalgamate_for_simba(project_dir, quantize=True, parts=parts)
    t_fault = 0.005
    if fault_type == "short":
        r_flt = spec.protection.short_test_resistance_ohm
        end_s = 0.060
    elif fault_type == "85a":
        r_flt = vin_v / (spec.protection.phase_two.current_a + spec.output.nom_current_a + 5.0)
        end_s = 0.045
    else:
        r_flt = vin_v / (spec.protection.phase_three.current_a + spec.output.nom_current_a - 5.0)
        end_s = 0.020

    fe = [{
        "name": f"m_{fault_type}",
        "r_target_ohm": r_flt,
        "events": [(0.0, 0.0), (t_fault - 1e-7, 0.0), (t_fault, 1.0)],
    }]
    nl = build_buck_netlist(
        spec=spec,
        profile=profile,
        vin_v=vin_v,
        load_ohm=spec.output.nom_load_ohm,
        duty=spec.output.max_duty,
        temp_c=temp_c,
        end_time_s=end_s,
        control_mode="firmware",
        firmware_code=fw,
        fault_events=fe,
        resolved_params=resolved,
        time_step_s=2e-8,
        name=f"v_{parts}_{int(temp_c)}_{int(vin_v)}_{fault_type}",
    )
    sigs = run_transient(nl)["signals"]
    il_t = np.asarray(sigs["i_l"].time_s)
    il_v = np.asarray(sigs["i_l"].values)
    st_t = np.asarray(sigs["state"].time_s)
    st_v = np.round(np.asarray(sigs["state"].values)).astype(int)
    t_cycle = 1.0 / spec.power_stage.fsw_hz
    band = spec.targets.reaction_band_fraction
    max_rx_s = spec.targets.max_reaction_s

    transitions = _extract_phase_times(st_t, st_v, t_fault - 1e-4)
    checks: list[tuple[str, float, float, float]] = []
    if fault_type == "short":
        tp2 = transitions.get(_STATE_PHASE2, t_fault + 0.015)
        tp3 = transitions.get(_STATE_PHASE3, tp2 + 0.030)
        checks.append((f"{int(temp_c)}C_v{int(vin_v)}_short_p1", t_fault, tp2, spec.protection.phase_one.current_a))
        checks.append((f"{int(temp_c)}C_v{int(vin_v)}_short_p1_p2", tp2, tp3, spec.protection.phase_two.current_a))
        checks.append((f"{int(temp_c)}C_v{int(vin_v)}_short_p2_p3", tp3, end_s - 0.0005, spec.protection.phase_three.current_a))
    elif fault_type == "85a":
        tp3 = transitions.get(_STATE_PHASE3, t_fault + 0.030)
        checks.append((f"{int(temp_c)}C_v{int(vin_v)}_85a_p2", t_fault, tp3, spec.protection.phase_two.current_a))
        checks.append((f"{int(temp_c)}C_v{int(vin_v)}_85a_p2_p3", tp3, end_s - 0.0005, spec.protection.phase_three.current_a))
    else:
        checks.append((f"{int(temp_c)}C_v{int(vin_v)}_45a_p3", t_fault, end_s - 0.0005, spec.protection.phase_three.current_a))

    rx_list: list[dict[str, Any]] = []
    for label, ts_step, te_step, iref_a in checks:
        w0 = max(0.0, ts_step - 0.0005)
        mask = (il_t >= w0 - 0.0002) & (il_t <= te_step + 0.0002)
        ta, va = cycle_average_waveform(il_t[mask], il_v[mask], w0, te_step, t_cycle)
        rx_s = measure_waveform_reaction(ta, va, ts_step, te_step, iref_a, band)
        rx_ms = rx_s * 1000.0 if rx_s is not None else -1.0
        rx_list.append({
            "label": label,
            "rx_ms": rx_ms,
            "passed": rx_s is not None and rx_s <= max_rx_s,
        })
    return {"reactions": rx_list}


def _soft_start_short_worker(project_dir_str: str, parts: str, temp_c: float) -> dict[str, Any]:
    project_dir = Path(project_dir_str)
    bundle = load_project(project_dir)
    spec = bundle.spec
    sc = bundle.scenarios.soft_start_short
    profile = bundle.components.profiles[parts]
    resolved = _resolve_component_params(spec, profile, temp_c)
    fw = amalgamate_for_simba(project_dir, quantize=True, parts=parts)
    branches = build_load_sequence_branches(sc.events, spec.output.nom_load_ohm, sc.end_time_s)
    episodes = extract_fault_episodes(sc.events, spec.output.nom_load_ohm, sc.end_time_s)
    ep = episodes[0]

    nl = build_buck_netlist(
        spec=spec,
        profile=profile,
        vin_v=sc.vin_v,
        load_ohm=spec.output.nom_load_ohm,
        duty=spec.output.max_duty,
        temp_c=temp_c,
        end_time_s=sc.end_time_s,
        control_mode="firmware",
        firmware_code=fw,
        fault_events=branches,
        resolved_params=resolved,
        time_step_s=2e-8,
        name=f"v_ss_short_{parts}_{int(temp_c)}",
    )
    sigs = run_transient(nl)["signals"]
    st_t = np.asarray(sigs["state"].time_s)
    st_v = np.round(np.asarray(sigs["state"].values)).astype(int)
    il_t = np.asarray(sigs["i_l"].time_s)
    il_v = np.asarray(sigs["i_l"].values)

    seq: list[int] = []
    for sv in st_v:
        if not seq or seq[-1] != int(sv):
            seq.append(int(sv))
    expected_seq = [
        _STATE_SOFT_START,
        _STATE_DETECT,
        _STATE_CLASSIFY,
        _STATE_PHASE1,
        _STATE_PHASE2,
        _STATE_PHASE3,
        _STATE_LATCHED,
    ]
    trans = _extract_phase_times(st_t, st_v, ep.fault_time_s - 0.0001)
    tp2 = trans.get(_STATE_PHASE2, ep.fault_time_s + 0.015)
    tp3 = trans.get(_STATE_PHASE3, tp2 + 0.030)
    tlatch = trans.get(_STATE_LATCHED, sc.end_time_s)
    t_cycle = 1.0 / spec.power_stage.fsw_hz
    band = spec.targets.reaction_band_fraction
    max_rx = spec.targets.max_reaction_s

    step_checks = [
        (ep.fault_time_s, tp2, spec.protection.phase_one.current_a),
        (tp2, tp3, spec.protection.phase_two.current_a),
        (tp3, min(tp3 + 0.015, tlatch - 0.0005), spec.protection.phase_three.current_a),
    ]
    rx_vals: list[float] = []
    all_rx_ok = True
    for ts_s, te_s, iref_a in step_checks:
        w0 = max(0.0, ts_s - 0.0005)
        mask = (il_t >= w0 - 0.0002) & (il_t <= te_s + 0.0002)
        ta, va = cycle_average_waveform(il_t[mask], il_v[mask], w0, te_s, t_cycle)
        rx_s = measure_waveform_reaction(ta, va, ts_s, te_s, iref_a, band)
        if rx_s is None or rx_s > max_rx:
            all_rx_ok = False
        rx_vals.append(rx_s * 1000.0 if rx_s is not None else -1.0)

    return {
        "temp_c": temp_c,
        "ok": seq == expected_seq and all_rx_ok,
        "seq": "->".join(str(x) for x in seq),
        "p1_ms": rx_vals[0],
        "worst_rx_ms": max(v for v in rx_vals if v >= 0.0) if any(v >= 0.0 for v in rx_vals) else -1.0,
    }


def _mission_gate_worker(project_dir_str: str, parts: str, temp_c: float) -> dict[str, Any]:
    project_dir = Path(project_dir_str)
    bundle = load_project(project_dir)
    spec = bundle.spec
    mission = bundle.scenarios.mission
    profile = bundle.components.profiles[parts]
    resolved = _resolve_component_params(spec, profile, temp_c)
    fw = amalgamate_for_simba(project_dir, quantize=True, parts=parts)
    branches = build_load_sequence_branches(mission.events, spec.output.nom_load_ohm, mission.end_time_s)
    episodes = extract_fault_episodes(mission.events, spec.output.nom_load_ohm, mission.end_time_s)

    nl = build_buck_netlist(
        spec=spec,
        profile=profile,
        vin_v=mission.vin_v,
        load_ohm=spec.output.nom_load_ohm,
        duty=spec.output.max_duty,
        temp_c=temp_c,
        end_time_s=float(mission.end_time_s),
        control_mode="firmware",
        firmware_code=fw,
        fault_events=branches,
        resolved_params=resolved,
        time_step_s=2e-8,
        name=f"v_mission_{parts}_{int(temp_c)}",
    )
    sigs = run_transient(nl)["signals"]
    st_t = np.asarray(sigs["state"].time_s)
    st_v = np.round(np.asarray(sigs["state"].values)).astype(int)
    en_t = np.asarray(sigs["enable"].time_s)
    en_v = np.asarray(sigs["enable"].values)
    du_v = np.asarray(sigs["duty"].values)
    il_t = np.asarray(sigs["i_l"].time_s)
    il_v = np.asarray(sigs["i_l"].values)
    vo_t = np.asarray(sigs["v_out"].time_s)
    vo_v = np.asarray(sigs["v_out"].values)

    ts = 1.0 / spec.control.control_hz
    t_cycle = 1.0 / spec.power_stage.fsw_hz
    band = spec.targets.reaction_band_fraction
    max_rx = spec.targets.max_reaction_s

    latch_pairs: list[tuple[int, int]] = []
    i = 0
    n = len(st_v)
    while i < n:
        if st_v[i] == _STATE_LATCHED:
            j = i + 1
            while j < n and st_v[j] == _STATE_LATCHED:
                j += 1
            if j < n and st_v[j] == _STATE_SOFT_START:
                latch_pairs.append((i, j))
            i = j
        else:
            i += 1

    total = 0
    passed = 0
    latches_ok = 0
    rec_ok = 0
    worst_rx_ms = 0.0

    for entry_idx, exit_idx in latch_pairs:
        t_in = float(st_t[entry_idx])
        t_out = float(st_t[exit_idx])
        en_m = (en_t >= t_in + ts) & (en_t <= t_out - ts)
        il_m = (il_t >= t_in + 0.015) & (il_t <= t_out - ts)
        vo_m = (vo_t >= t_in + 0.015) & (vo_t <= t_out - ts)
        max_il = (
            float(np.max(np.abs(il_v[il_m])))
            if np.any(il_m)
            else float(np.max(np.abs(np.interp([t_in + 0.015, t_out - ts], il_t, il_v))))
        )
        max_vo = (
            float(np.max(np.abs(vo_v[vo_m])))
            if np.any(vo_m)
            else float(np.max(np.abs(np.interp([t_in + 0.015, t_out - ts], vo_t, vo_v))))
        )
        dur_ok = abs((t_out - t_in) - spec.protection.latch_off_s) <= 0.002
        off_ok = (
            (float(np.max(np.abs(en_v[en_m]))) <= 0.01 if np.any(en_m) else True)
            and (float(np.max(np.abs(du_v[en_m]))) <= 0.01 if np.any(en_m) else True)
            and max_il < 0.1
            and max_vo < 0.1
        )
        ss_end = exit_idx
        while ss_end < n and st_v[ss_end] == _STATE_SOFT_START:
            ss_end += 1
        expected_ss = int(round(spec.output.soft_start_s / ts))
        tol_ss = max(2, int(round(0.00015 / ts)))
        r_ok = (expected_ss - tol_ss) <= (ss_end - exit_idx) <= (expected_ss + tol_ss)
        total += 3
        passed += int(dur_ok) + int(off_ok) + int(r_ok)
        if dur_ok and off_ok:
            latches_ok += 1
        if r_ok:
            rec_ok += 1

    for idx, ep in enumerate(episodes):
        w_start = float(st_t[latch_pairs[idx - 1][1]]) if idx > 0 and idx - 1 < len(latch_pairs) else 0.0
        w_end = float(st_t[latch_pairs[idx][0]] + 0.005) if idx < len(latch_pairs) else float(mission.end_time_s)
        t_search = max(w_start, ep.fault_time_s - 2.0 * ts)
        ep_idx = np.where((st_t >= t_search) & (st_t <= w_end))[0]
        seen: list[int] = []
        ptimes: dict[int, float] = {}
        for k in ep_idx:
            sv = int(st_v[k])
            if sv in (_STATE_PHASE1, _STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED):
                if not seen or seen[-1] != sv:
                    seen.append(sv)
                if sv not in ptimes:
                    ptimes[sv] = float(st_t[k])
        if "short" in ep.label:
            exp = [_STATE_PHASE1, _STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED]
            tp2 = ptimes.get(_STATE_PHASE2, ep.fault_time_s + 0.015)
            tp3 = ptimes.get(_STATE_PHASE3, tp2 + 0.030)
            steps = [
                (ep.fault_time_s, tp2, spec.protection.phase_one.current_a),
                (tp2, tp3, spec.protection.phase_two.current_a),
                (tp3, min(w_end, tp3 + 0.015), spec.protection.phase_three.current_a),
            ]
        elif "85a" in ep.label:
            exp = [_STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED]
            tp3 = ptimes.get(_STATE_PHASE3, ep.fault_time_s + 0.030)
            steps = [
                (ep.fault_time_s, tp3, spec.protection.phase_two.current_a),
                (tp3, min(w_end, tp3 + 0.015), spec.protection.phase_three.current_a),
            ]
        else:
            exp = [_STATE_PHASE3, _STATE_LATCHED]
            tp3 = ptimes.get(_STATE_PHASE3, ep.fault_time_s)
            steps = [(ep.fault_time_s, min(w_end, tp3 + 0.020), spec.protection.phase_three.current_a)]

        total += 1
        passed += int(seen == exp)
        for ts_s, te_s, iref_a in steps:
            a0 = max(w_start, ts_s - 0.0005)
            a1 = min(w_end, max(te_s, ts_s + 0.003))
            mask = (il_t >= a0 - 0.0002) & (il_t <= a1 + 0.0002)
            ta, va = cycle_average_waveform(il_t[mask], il_v[mask], a0, a1, t_cycle)
            rx_s = measure_waveform_reaction(ta, va, ts_s, a1, iref_a, band)
            total += 1
            if rx_s is not None and rx_s <= max_rx:
                passed += 1
            if rx_s is not None:
                worst_rx_ms = max(worst_rx_ms, rx_s * 1000.0)

    return {
        "temp_c": temp_c,
        "ok": total > 0 and passed == total and latches_ok >= 3 and rec_ok >= 3,
        "latches": latches_ok,
        "recoveries": rec_ok,
        "worst_rx_ms": worst_rx_ms,
        "assertions_total": total,
        "assertions_passed": passed,
    }


def _extract_phase_times(st_t: np.ndarray, st_v: np.ndarray, start_s: float) -> dict[int, float]:
    out: dict[int, float] = {}
    for k in np.where(st_t >= start_s)[0]:
        sv = int(st_v[k])
        if sv in (_STATE_PHASE1, _STATE_PHASE2, _STATE_PHASE3, _STATE_LATCHED) and sv not in out:
            out[sv] = float(st_t[k])
    return out


def _resolve_component_params(spec: SpecModel, profile: Any, temp_c: float) -> dict[str, float]:
    merged: dict[str, float] = {}
    for role in ("mosfet", "diode", "inductor", "capacitor", "shunt"):
        fn = get_plugin("component", role)["evaluate"]
        merged.update(fn(spec, profile, temp_c))
    return merged
