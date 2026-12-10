from pathlib import Path
from lab.core.schema import load_project
from lab.plugins.topology.buck_nonsync import compute_losses, compute_sizing
from lab.features.sizing.contract import CornerStressItem, EquationItem, SizingRequest, SizingResponse


def run_sizing(project_dir: Path, req: SizingRequest) -> SizingResponse:
    bundle = load_project(project_dir)
    spec = bundle.spec
    profile_name = req.profile
    if profile_name not in bundle.components.profiles:
        profile_name = "ideal"
    profile = bundle.components.profiles[profile_name]

    vin_v = req.vin_v if req.vin_v is not None else spec.input.nom_v
    iout_a = req.iout_a if req.iout_a is not None else spec.output.nom_current_a
    temp_c = req.temp_c if req.temp_c is not None else spec.thermal.temperatures_c[0]

    vout_target = None if iout_a <= spec.output.nom_current_a else iout_a * spec.protection.short_test_resistance_ohm
    if iout_a > spec.output.nom_current_a and iout_a < spec.protection.phase_one.current_a:
        r_load = spec.input.nom_v / iout_a
        vout_target = min(spec.input.nom_v * spec.output.max_duty, iout_a * r_load)

    sizing = compute_sizing(spec, profile, vin_v, iout_a, temp_c, vout_target_v=vout_target)
    losses = compute_losses(spec, profile, sizing)

    eq_items = [
        EquationItem(symbol=e.symbol, label=e.label, latex=e.latex, value=e.value, unit=e.unit)
        for e in (sizing.equations + losses.equations)
    ]

    corners: list[CornerStressItem] = []
    vins = [spec.input.min_v, spec.input.nom_v, spec.input.max_v]
    phase_currents = [
        ("Nominal", spec.output.nom_current_a, None),
        ("Phase 3", spec.protection.phase_three.current_a, spec.protection.phase_three.current_a * spec.protection.short_test_resistance_ohm),
        ("Phase 2", spec.protection.phase_two.current_a, spec.protection.phase_two.current_a * spec.protection.short_test_resistance_ohm),
        ("Phase 1", spec.protection.phase_one.current_a, spec.protection.phase_one.current_a * spec.protection.short_test_resistance_ohm),
    ]
    for c_vin in vins:
        for lbl, c_i, c_vtarget in phase_currents:
            for c_t in spec.thermal.temperatures_c:
                cs = compute_sizing(spec, profile, c_vin, c_i, c_t, vout_target_v=c_vtarget)
                cl = compute_losses(spec, profile, cs)
                corners.append(
                    CornerStressItem(
                        label=lbl,
                        vin_v=c_vin,
                        iout_a=c_i,
                        temp_c=c_t,
                        duty=cs.duty,
                        vout_v=cs.vout_v,
                        delta_il_a=cs.delta_il_a,
                        il_peak_a=cs.il_peak_a,
                        delta_vout_v=cs.delta_vout_v,
                        r_eq_ohm=cl.r_eq_ohm,
                        total_loss_w=cl.total_loss_w,
                        efficiency_pct=cl.efficiency_pct,
                    )
                )

    t_det = spec.protection.detection_window_s
    r_fault = spec.protection.short_test_resistance_ohm
    i_peak_est = spec.output.nom_current_a + (spec.input.max_v / (profile.l_out_h + profile.cable_l_h)) * t_det
    i_steady_short = spec.input.max_v / max(r_fault + profile.cable_r_ohm + profile.rds_on_70c_ohm + profile.l_dcr_25c_ohm, 0.01)
    uncontrolled_peak = min(i_peak_est, i_steady_short)

    return SizingResponse(
        ok=True,
        vin_v=vin_v,
        iout_a=iout_a,
        temp_c=temp_c,
        profile=profile_name,
        equations=eq_items,
        corners=corners,
        uncontrolled_short_peak_a=uncontrolled_peak,
    )
