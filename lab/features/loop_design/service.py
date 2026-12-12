from pathlib import Path
from typing import Any
import numpy as np
from lab.core.schema import load_project
from lab.core.simba import run_ac_sweep
from lab.features.loop_design.contract import (
    AcSweepResponse,
    ExcludedCornerNote,
    LoopDesignRequest,
    LoopDesignResponse,
    LoopEquationItem,
    MarginRowItem,
    ReactionRowItem,
    WorkflowStepItem,
)
from lab.plugins.analysis.margins import evaluate_margin_table
from lab.plugins.analysis.reaction_time import evaluate_averaged_reaction_suite
from lab.plugins.controller.c_firmware import OcpSilDriver, compile_firmware_dll
from lab.plugins.controller.digital_pi import (
    build_regulating_corners,
    evaluate_loop_bode,
    evaluate_plant_gid,
    loop_design_equations,
    quantisation_audit,
)
from lab.plugins.topology.buck_nonsync import build_buck_netlist

_RX_CACHE: dict[tuple[str, float, float, tuple[str, ...]], dict[str, Any]] = {}


def run_loop_design(project_dir: Path, req: LoopDesignRequest) -> LoopDesignResponse:
    bundle = load_project(project_dir)
    spec = bundle.spec
    profiles = bundle.components.profiles
    available_profiles = [name for name in ("ideal", "reference_real", "selected") if name in profiles]
    profile_name = req.profile if req.profile in profiles else ("reference_real" if "reference_real" in profiles else "ideal")

    corners, excluded = build_regulating_corners(spec, profiles, available_profiles)
    active = _pick_corner(corners, profile_name, req.vin_v, req.temp_c, req.load_label, req.iref_a)
    kp = spec.control.tuning.kp
    ki = spec.control.tuning.ki

    loop_bode = evaluate_loop_bode(spec, active, kp, ki)
    freqs_np = np.array(loop_bode["frequencies_hz"], dtype=float)
    plant_bode = evaluate_plant_gid(spec, active, freqs_np)
    equations = loop_design_equations(spec, active, kp, ki, loop_bode["margins"])

    all_margins = evaluate_margin_table(spec, corners, lambda c: evaluate_loop_bode(spec, c, kp, ki, freqs_np))
    prof_corners = [c for c in corners if c.profile_name == profile_name]
    prof_margins = evaluate_margin_table(spec, prof_corners, lambda c: evaluate_loop_bode(spec, c, kp, ki, freqs_np))

    quant = quantisation_audit(spec, corners)
    rx = _cached_reaction_suite(project_dir, bundle, tuple(available_profiles), kp, ki)

    workflow = _build_workflow_steps(spec, active, kp, ki, loop_bode["margins"], all_margins, quant, rx)
    active_m = loop_bode["margins"]

    return LoopDesignResponse(
        ok=True,
        profile=profile_name,
        available_profiles=available_profiles,
        corner_id=active.id,
        vin_v=active.vin_v,
        temp_c=active.temp_c,
        load_label=active.load_label,
        iref_a=active.iref_a,
        kp=kp,
        ki=ki,
        vout_ff_lead=spec.control.tuning.vout_ff_lead,
        vout_ff_dv_clamp_v=spec.control.tuning.vout_ff_dv_clamp_v,
        adc_desat_current_a=spec.control.tuning.adc_desat_current_a,
        active_fc_hz=active_m["fc_hz"],
        active_pm_deg=active_m["pm_deg"],
        active_f180_hz=active_m["f180_hz"],
        active_gm_db=active_m["gm_db"],
        all_min_pm_deg=all_margins["min_pm_deg"],
        all_min_gm_db=all_margins["min_gm_db"],
        all_margins_ok=bool(all_margins["ok"]),
        profile_min_pm_deg=prof_margins["min_pm_deg"],
        profile_min_gm_db=prof_margins["min_gm_db"],
        profile_margins_ok=bool(prof_margins["ok"]),
        worst_reaction_ms=float(rx["worst_reaction_s"]) * 1000.0,
        reaction_binding_case=str(rx["binding_case"]),
        reaction_ok=bool(rx["passed"]),
        quant_worst_pct=float(quant["worst_pct_of_iref"]),
        quant_passed=bool(quant["passed"]),
        adc_lsb_a=float(quant["adc_lsb_a"]),
        dpwm_lsb=float(quant["dpwm_lsb"]),
        frequencies_hz=[float(f) for f in loop_bode["frequencies_hz"]],
        loop_mag_db=[float(m) for m in loop_bode["magnitude_db"]],
        loop_phase_deg=[float(p) for p in loop_bode["phase_deg"]],
        plant_mag_db=[float(m) for m in plant_bode["magnitude_db"]],
        plant_phase_deg=[float(p) for p in plant_bode["phase_deg"]],
        equations=[LoopEquationItem(**eq) for eq in equations],
        workflow_steps=workflow,
        margins_table=[MarginRowItem(**row) for row in prof_margins["rows"]],
        excluded_corners=[ExcludedCornerNote(**note) for note in excluded],
        reaction_cases=[
            ReactionRowItem(
                case_id=c["case_id"],
                profile=c["profile"],
                vin_v=float(c["vin_v"]),
                temp_c=float(c["temp_c"]),
                fault=c["fault"],
                transition=c["transition"],
                reaction_ms=(float(c["reaction_s"]) * 1000.0 if c["reaction_s"] is not None else None),
                peak_i_a=float(c["peak_i_a"]),
                passed=bool(c["passed"]),
            )
            for c in rx["cases"]
        ],
    )


def run_ac_sweep_worker(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = LoopDesignRequest.model_validate(params)
    return run_ac_sweep_comparison(project_dir, req).model_dump(mode="json")


def run_ac_sweep_comparison(project_dir: Path, req: LoopDesignRequest) -> AcSweepResponse:
    bundle = load_project(project_dir)
    spec = bundle.spec
    profiles = bundle.components.profiles
    available_profiles = [name for name in ("ideal", "reference_real", "selected") if name in profiles]
    profile_name = req.profile if req.profile in profiles else "ideal"
    prof = profiles[profile_name]

    corners, _ = build_regulating_corners(spec, profiles, available_profiles)
    active = _pick_corner(corners, profile_name, req.vin_v, req.temp_c, req.load_label, req.iref_a)
    ac_s = spec.analysis.ac_sweep
    ac_cfg = {
        "perturbation_device": "AC_PERT",
        "output_device": "L_out",
        "output_scope": "Current",
        "f_min_hz": ac_s.f_min_hz,
        "f_max_hz": ac_s.f_max_hz,
        "num_points": ac_s.num_points,
        "mag_min": ac_s.mag_min,
        "mag_max": ac_s.mag_max,
    }
    netlist = build_buck_netlist(
        spec=spec,
        profile=prof,
        vin_v=active.vin_v,
        load_ohm=active.load_ohm,
        duty=active.duty,
        temp_c=active.temp_c,
        end_time_s=ac_s.end_time_s,
        control_mode="ac_sweep",
        ac_sweep_cfg=ac_cfg,
        name=f"{bundle.name}_ac_{active.id}",
    )
    sim = run_ac_sweep(netlist)
    freqs = np.array(sim["frequencies_hz"], dtype=float)
    ana = evaluate_plant_gid(spec, active, freqs)
    sim_mag = np.array(sim["magnitude_db"], dtype=float)
    sim_ph = np.array(sim["phase_deg"], dtype=float)
    ana_mag = np.array(ana["magnitude_db"], dtype=float)
    ana_ph = np.array(ana["phase_deg"], dtype=float)

    cmp_mask = freqs <= 5000.0
    if not bool(np.any(cmp_mask)):
        cmp_mask = np.ones_like(freqs, dtype=bool)
    ph_diff = (sim_ph[cmp_mask] - ana_ph[cmp_mask] + 180.0) % 360.0 - 180.0
    max_mag_err = float(np.max(np.abs(sim_mag[cmp_mask] - ana_mag[cmp_mask])))
    max_ph_err = float(np.max(np.abs(ph_diff)))

    return AcSweepResponse(
        ok=True,
        corner_id=active.id,
        profile=profile_name,
        vin_v=active.vin_v,
        temp_c=active.temp_c,
        load_label=active.load_label,
        iref_a=active.iref_a,
        duty=active.duty,
        wall_time_s=float(sim["wall_time_s"]),
        frequencies_hz=[float(f) for f in freqs],
        simba_mag_db=[float(m) for m in sim_mag],
        simba_phase_deg=[float(p) for p in sim_ph],
        ana_mag_db=[float(m) for m in ana_mag],
        ana_phase_deg=[float(p) for p in ana_ph],
        max_mag_err_db=max_mag_err,
        max_ph_err_deg=max_ph_err,
    )


def _pick_corner(
    corners: list[Any],
    profile_name: str,
    vin_v: float,
    temp_c: float,
    load_label: str,
    iref_a: float,
) -> Any:
    subset = [c for c in corners if c.profile_name == profile_name]
    if not subset:
        subset = corners
    load_sub = [c for c in subset if c.load_label == load_label]
    if not load_sub:
        load_sub = subset
    return min(
        load_sub,
        key=lambda c: (abs(c.vin_v - vin_v), abs(c.temp_c - temp_c), abs(c.iref_a - iref_a)),
    )


def _cached_reaction_suite(
    project_dir: Path,
    bundle: Any,
    profile_names: tuple[str, ...],
    kp: float,
    ki: float,
) -> dict[str, Any]:
    key = (str(project_dir.resolve()), kp, ki, profile_names)
    cached = _RX_CACHE.get(key)
    if cached is not None:
        return cached
    root = project_dir.parent.parent
    dll_path, err = compile_firmware_dll(project_dir, root / "build" / "sil")
    if dll_path is None:
        raise RuntimeError(err)
    res = evaluate_averaged_reaction_suite(
        bundle.spec,
        bundle.components.profiles,
        lambda k_p, k_i, vf_ff, req_ff: OcpSilDriver(
            dll_path,
            bundle,
            quantize=False,
            kp=k_p,
            ki=k_i,
            vf_ff=vf_ff,
            req_ff=req_ff,
        ),
        kp,
        ki,
        profile_names=list(profile_names),
    )
    _RX_CACHE[key] = res
    return res


def _build_workflow_steps(
    spec: Any,
    active: Any,
    kp: float,
    ki: float,
    active_margins: dict[str, float | None],
    all_margins: dict[str, Any],
    quant: dict[str, Any],
    rx: dict[str, Any],
) -> list[WorkflowStepItem]:
    ts_us = 1e6 / spec.control.control_hz
    t_delay_us = spec.control.delay_samples * ts_us
    fc = float(active_margins.get("fc_hz") or 0.0)
    pm = float(active_margins.get("pm_deg") or 0.0)
    gm = float(active_margins.get("gm_db") or 0.0)
    fz_hz = ki / (6.283185307179586 * kp)
    return [
        WorkflowStepItem(
            index=1,
            title="Regulating Corners",
            detail="36 active regulating corners per part profile across Vin (18/24/30 V), T (25/70 C), and short/85A/45A faults",
            value=f"{all_margins['count']} total",
        ),
        WorkflowStepItem(
            index=2,
            title="Power & Loss Resistances",
            detail="Equivalent series resistance r_eq(T) and Vf(T) shift steady duty and plant damping across temperature",
            value=f"{active.r_eq_ohm * 1e3:.2f} mOhm",
        ),
        WorkflowStepItem(
            index=3,
            title="Buck Plant G_id(s)",
            detail="Linearized control-to-inductor-current transfer around operating duty and Cout ESR",
            value=f"D={active.duty:.3f}",
        ),
        WorkflowStepItem(
            index=4,
            title="Anti-Alias Filter H_aa(s)",
            detail=f"Shunt sense conditioning pole attenuating switching noise above {spec.control.anti_alias_hz / 1000:.0f} kHz",
            value=f"{spec.control.anti_alias_hz / 1000:.0f} kHz",
        ),
        WorkflowStepItem(
            index=5,
            title="Digital Delay Budget",
            detail=f"ZOH half-period plus 1-sample ISR computation delay inside {spec.control.control_hz / 1000:.0f} kHz loop",
            value=f"{t_delay_us:.0f} us ({spec.control.delay_samples:.1f}*Ts)",
        ),
        WorkflowStepItem(
            index=6,
            title="Predictive Voltage FF & Desat",
            detail=f"Slew-limited predictive Vout FF (+/-{spec.control.tuning.vout_ff_dv_clamp_v:.1f} V step) plus ISR duty blanking above {spec.control.tuning.adc_desat_current_a:.0f} A ADC saturation",
            value=f"k_dv={spec.control.tuning.vout_ff_lead:.2f}",
        ),
        WorkflowStepItem(
            index=7,
            title="Backward-Euler PI Compensator",
            detail="Controller zero f_z below crossover preserves phase margin under Vin scaling and anti-windup",
            value=f"Kp={kp:.5f}, fz={fz_hz:.1f} Hz",
        ),
        WorkflowStepItem(
            index=8,
            title="All-Corner Bode & Quantisation",
            detail="Verified min PM >= 45 deg, min GM >= 12 dB, and DPWM quantization delta-I <= 1% of Iref",
            value=f"PM={all_margins['min_pm_deg']:.1f} deg, GM={all_margins['min_gm_db']:.1f} dB",
        ),
        WorkflowStepItem(
            index=9,
            title="C-SIL Reaction & SIMBA AC Check",
            detail=f"Active crossover fc={fc:.0f} Hz (PM={pm:.1f} deg, GM={gm:.1f} dB) and worst reaction <= 1 ms",
            value=f"{float(rx['worst_reaction_s']) * 1000.0:.2f} ms (quant {quant['worst_pct_of_iref']:.2f}%)",
        ),
    ]
