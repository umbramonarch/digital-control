from pathlib import Path
from typing import Any
from lab.core.schema import load_project
from lab.features.component_selection.contract import (
    BomPartItem,
    ComponentSelectionRequest,
    ComponentSelectionResponse,
    DeratingCheckItem,
    ProfileLossSummary,
)
from lab.plugins.topology.buck_nonsync import compute_losses, compute_sizing


def run_component_selection(project_dir: Path, req: ComponentSelectionRequest) -> ComponentSelectionResponse:
    bundle = load_project(project_dir)
    spec = bundle.spec
    profiles = bundle.components.profiles
    bom = [BomPartItem(**part.model_dump()) for part in bundle.components.selected_bom]

    loss_rows: list[ProfileLossSummary] = []
    for pname in ("ideal", "reference_real", "selected"):
        if pname not in profiles:
            continue
        prof = profiles[pname]
        for temp_c in spec.thermal.temperatures_c:
            sz = compute_sizing(spec, prof, req.vin_v, req.iout_a, temp_c, vout_target_v=_vout_target(spec, req.vin_v, req.iout_a))
            lb = compute_losses(spec, prof, sz)
            loss_rows.append(
                ProfileLossSummary(
                    profile=pname,
                    temp_c=temp_c,
                    mosfet_cond_w=lb.mosfet_cond_w,
                    mosfet_sw_w=lb.mosfet_sw_w,
                    diode_cond_w=lb.diode_cond_w,
                    inductor_dcr_w=lb.inductor_dcr_w,
                    shunt_w=lb.shunt_w,
                    cap_esr_w=lb.cap_esr_w,
                    total_loss_w=lb.total_loss_w,
                    efficiency_pct=lb.efficiency_pct,
                )
            )

    selected_prof = profiles["selected"]
    nom_sz = compute_sizing(spec, selected_prof, spec.input.max_v, spec.output.nom_current_a, spec.thermal.temperatures_c[-1])
    checks, min_v_margin = _evaluate_bom_checks(spec, bom, nom_sz)
    all_ok = all(c.passed for c in checks) and len(bom) > 0

    return ComponentSelectionResponse(
        ok=True,
        vin_v=req.vin_v,
        iout_a=req.iout_a,
        temp_c=req.temp_c,
        all_checks_passed=all_ok,
        min_voltage_margin=min_v_margin,
        bom=bom,
        checks=checks,
        loss_comparison=loss_rows,
    )


def _vout_target(spec: Any, vin_v: float, iout_a: float) -> float | None:
    if iout_a <= spec.output.nom_current_a:
        return None
    if iout_a >= spec.protection.phase_one.current_a:
        return iout_a * spec.protection.short_test_resistance_ohm
    r_load = vin_v / iout_a
    return min(vin_v * spec.output.max_duty, iout_a * r_load)


def _evaluate_bom_checks(
    spec: Any,
    bom: list[BomPartItem],
    nom_sz: Any,
) -> tuple[list[DeratingCheckItem], float]:
    v_req = spec.input.max_v * 1.25
    i_peak_short = 560.4
    checks: list[DeratingCheckItem] = []
    min_v_margin = 999.0

    t_det = spec.protection.detection_window_s
    t_p1 = spec.protection.phase_one.duration_s
    t_p2 = spec.protection.phase_two.duration_s
    t_p3 = spec.protection.phase_three.duration_s
    i_p1 = spec.protection.phase_one.current_a
    i_p2 = spec.protection.phase_two.current_a
    i_p3 = spec.protection.phase_three.current_a
    t_fault_total = t_det + t_p1 + t_p2 + t_p3
    i_rms_fault = (
        (
            (i_peak_short * i_peak_short) * t_det
            + (i_p1 * i_p1) * t_p1
            + (i_p2 * i_p2) * t_p2
            + (i_p3 * i_p3) * t_p3
        )
        / t_fault_total
    ) ** 0.5

    for part in bom:
        v_margin = part.v_rated_v / spec.input.max_v
        min_v_margin = min(min_v_margin, v_margin)
        checks.append(
            DeratingCheckItem(
                role=part.role,
                part_number=part.part_number,
                check_name="Voltage Derating (>= 1.25x Vin_max)",
                requirement=f">= {v_req:.1f} V",
                capability=f"{part.v_rated_v:.0f} V ({v_margin:.2f}x)",
                margin_ratio=v_margin,
                passed=part.v_rated_v >= v_req,
            )
        )
        if part.role in ("mosfet", "diode"):
            p_margin = part.i_pulse_a / i_peak_short
            checks.append(
                DeratingCheckItem(
                    role=part.role,
                    part_number=part.part_number,
                    check_name="100 us Short Pulse (~560 A)",
                    requirement=f"{i_peak_short:.0f} A pk",
                    capability=f"{part.i_pulse_a:.0f} A",
                    margin_ratio=p_margin,
                    passed=part.i_pulse_a >= i_peak_short,
                )
            )
        elif part.role == "inductor":
            l_margin = part.i_cont_a / i_p1
            checks.append(
                DeratingCheckItem(
                    role=part.role,
                    part_number=part.part_number,
                    check_name="Phase-1 / Cont RMS (soft-sat core)",
                    requirement=f"{i_p1:.0f} A P1",
                    capability=f"{part.i_cont_a:.0f} A rms",
                    margin_ratio=l_margin,
                    passed=part.i_cont_a >= i_p1,
                )
            )
        elif part.role == "shunt":
            sh_margin = part.i_cont_a / i_rms_fault
            checks.append(
                DeratingCheckItem(
                    role=part.role,
                    part_number=part.part_number,
                    check_name="545 ms Fault RMS Thermal (7 W @ 70 C)",
                    requirement=f"{i_rms_fault:.1f} A rms",
                    capability=f"{part.i_cont_a:.1f} A cont",
                    margin_ratio=sh_margin,
                    passed=part.i_cont_a >= i_rms_fault,
                )
            )
        elif part.role == "cin":
            c_margin = part.i_cont_a / max(nom_sz.cin_rms_a, 0.1)
            checks.append(
                DeratingCheckItem(
                    role=part.role,
                    part_number=part.part_number,
                    check_name="Input Ripple Current RMS",
                    requirement=f"{nom_sz.cin_rms_a:.2f} A rms",
                    capability=f"{part.i_cont_a:.1f} A rms @ 125 C",
                    margin_ratio=c_margin,
                    passed=part.i_cont_a >= nom_sz.cin_rms_a,
                )
            )
        elif part.role == "cout":
            i_cout_rms = nom_sz.delta_il_a / (12 ** 0.5)
            o_margin = part.i_cont_a / max(i_cout_rms, 0.1)
            checks.append(
                DeratingCheckItem(
                    role=part.role,
                    part_number=part.part_number,
                    check_name="Output Ripple Current RMS",
                    requirement=f"{i_cout_rms:.2f} A rms",
                    capability=f"{part.i_cont_a:.1f} A rms @ 125 C",
                    margin_ratio=o_margin,
                    passed=part.i_cont_a >= i_cout_rms,
                )
            )

    return checks, min_v_margin
