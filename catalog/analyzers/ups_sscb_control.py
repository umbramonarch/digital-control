from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import control
import numpy as np

from powersim.analysis.control_math import (
    digital_pi_delay_tf,
    evaluate_complex_bode,
    log_frequency_grid,
    middlebrook_input_filter_check,
    type2_compensator_tf,
)
from powersim.datasheets.loader import load_datasheet
from powersim.datasheets.query import find_specs
from powersim.ir import CircuitBuilder


def _sbb_complex_loop(
    name: str,
    vin_v: float,
    vout_v: float,
    r_load_ohm: float,
    l_h: float,
    c_bus_f: float,
    esr_ohm: float,
    c_damp_f: float,
    r_damp_ohm: float,
    r_cs_ohm: float,
    a_cs: float,
    comp_tf: Any,
    freqs_hz: np.ndarray,
    targets: dict[str, Any],
) -> dict[str, Any]:
    omega = 2.0 * math.pi * freqs_hz
    jw = 1j * omega
    y_bus = (1.0 / float(r_load_ohm)) + 1.0 / (float(esr_ohm) + 1.0 / (jw * float(c_bus_f)))
    if float(c_damp_f) > 0.0 and float(r_damp_ohm) > 0.0:
        y_bus = y_bus + 1.0 / (float(r_damp_ohm) + 1.0 / (jw * float(c_damp_f)))
    z_bus = 1.0 / y_bus
    g_sense = 1.0 / (float(a_cs) * float(r_cs_ohm))

    if vin_v > vout_v:
        plant_resp = g_sense * z_bus
    elif vin_v < vout_v:
        d_prime = vin_v / vout_v
        tau_rhpz = float(l_h) / (float(r_load_ohm) * (d_prime ** 2))
        plant_resp = g_sense * 0.5 * d_prime * z_bus * (1.0 - jw * tau_rhpz)
    else:
        d_prime = 1.0 - 0.5 * 0.5
        tau_rhpz = float(l_h) / (float(r_load_ohm) * (d_prime ** 2))
        plant_resp = g_sense * 0.5 * z_bus * (1.0 - jw * tau_rhpz)

    comp_resp = np.asarray(control.frequency_response(comp_tf, omega).frdata).reshape(-1)
    loop_resp = plant_resp * comp_resp
    bode = evaluate_complex_bode(freqs_hz, loop_resp)
    margins = bode["margins"]
    pm = margins["phase_margin_deg"]
    gm = margins["gain_margin_db"]
    ms = margins["sensitivity_peak_ms"]
    passed = (
        pm is not None
        and pm >= float(targets["min_phase_margin_deg"])
        and (gm is None or gm >= float(targets["min_gain_margin_db"]))
        and ms is not None
        and ms <= float(targets["max_sensitivity_ms"])
    )
    return {
        "name": name,
        "vin_v": float(vin_v),
        "vout_v": float(vout_v),
        "r_load_ohm": float(r_load_ohm),
        "bode": bode,
        "margins": margins,
        "passed": bool(passed),
    }


def _sbb_closed_loop_zout(
    vin_v: float,
    vout_v: float,
    r_load_ohm: float,
    l_h: float,
    c_bus_f: float,
    esr_ohm: float,
    c_damp_f: float,
    r_damp_ohm: float,
    r_cs_ohm: float,
    a_cs: float,
    comp_tf: Any,
    freqs_hz: np.ndarray,
) -> np.ndarray:
    omega = 2.0 * math.pi * freqs_hz
    jw = 1j * omega
    y_bus = (1.0 / float(r_load_ohm)) + 1.0 / (float(esr_ohm) + 1.0 / (jw * float(c_bus_f)))
    if float(c_damp_f) > 0.0 and float(r_damp_ohm) > 0.0:
        y_bus = y_bus + 1.0 / (float(r_damp_ohm) + 1.0 / (jw * float(c_damp_f)))
    z_bus = 1.0 / y_bus
    g_sense = 1.0 / (float(a_cs) * float(r_cs_ohm))
    if vin_v < vout_v:
        d_prime = vin_v / vout_v
        tau_rhpz = float(l_h) / (float(r_load_ohm) * (d_prime ** 2))
        plant_resp = g_sense * 0.5 * d_prime * z_bus * (1.0 - jw * tau_rhpz)
    else:
        plant_resp = g_sense * z_bus
    comp_resp = np.asarray(control.frequency_response(comp_tf, omega).frdata).reshape(-1)
    t_loop = plant_resp * comp_resp
    return z_bus / (1.0 + t_loop)


def _emi_filter_zout(cfg: dict[str, Any], freqs_hz: np.ndarray) -> np.ndarray:
    jw = 1j * 2.0 * math.pi * freqs_hz
    z_l = jw * float(cfg["l_emi_h"]) + float(cfg.get("l_dcr_ohm", 0.0))
    z_c = float(cfg["esr_emi_ohm"]) + 1.0 / (jw * float(cfg["c_emi_f"]))
    z_d = float(cfg["r_damp_ohm"]) + 1.0 / (jw * float(cfg["c_damp_f"]))
    return 1.0 / ((1.0 / z_l) + (1.0 / z_c) + (1.0 / z_d))


def analyze_ups_sscb_control(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    _ = options
    spec = bundle.spec
    elec = spec.electrical
    p_extra = spec.plant.extra
    c_extra = spec.control.extra
    targets = spec.analysis["control_targets"]
    ac_cfg = spec.analysis["ac_sweep"]
    emi_vbus_cfg = spec.analysis["emi_filter"]
    emi_jbat_cfg = spec.analysis["emi_filter_jbat"]
    emi_jin_cfg = spec.analysis["emi_filter_jin"]
    prof = spec.component_profiles["real_estimate"]

    a_cs = float(c_extra.get("a_cs_v_per_v", 1.0))
    gm_ea = float(targets["gm_ea_s"])
    if spec.datasheet_id:
        ds = load_datasheet(spec.datasheet_id, repo_root=Path(repo_root))
        a_cs = float(ds.functional_modes["control_loop_and_slope_comp"]["thresholds"]["a_cs_v_per_v"])
        for row in find_specs(ds, category="electrical_characteristics", symbol="gm(ea)"):
            if row.get("typ") is not None:
                val = float(row["typ"])
                unit = str(row.get("unit") or "").lower()
                if "ms" in unit:
                    gm_ea = val / float(1000)
                elif "us" in unit or "\u00b5s" in unit or "\u03bcs" in unit:
                    gm_ea = val / float(1000000)
                else:
                    gm_ea = val
                break

    r_fb_top = float(c_extra["r_fb_top_ohm"])
    r_fb_bot = float(c_extra["r_fb_bot_ohm"])
    divider_gain = r_fb_bot / (r_fb_top + r_fb_bot)
    comp_tf = type2_compensator_tf(
        gm_s=gm_ea,
        r_c1_ohm=float(c_extra["r_c1_ohm"]),
        c_c1_f=float(c_extra["c_c1_f"]),
        c_c2_f=float(c_extra["c_c2_f"]),
        r_out_ea_ohm=float(targets["r_out_ea_ohm"]),
        divider_gain=divider_gain,
    )

    l_h = float(spec.plant.inductance_h)
    c_bus_f = float(spec.plant.bus_capacitance_f)
    esr_ohm = float(p_extra.get("output_cap_esr_design_ohm", 0.0))
    c_damp_f = float(spec.plant.bus_damper_capacitance_f)
    r_damp_ohm = float(spec.plant.bus_damper_resistance_ohm)
    r_cs_ohm = float(p_extra["r_cs_ohm"])
    v_bus = float(elec.dc_bus.nominal_voltage_v)
    r_load = float(elec.nominal_bus_load_ohm)
    freqs = log_frequency_grid(
        float(targets["f_min_hz"]),
        float(targets["f_max_hz"]),
        int(targets["num_points"]),
    )

    cases = [
        _sbb_complex_loop(
            "sbb_buck_discharge_30v_to_24v",
            float(elec.battery.max_voltage_v),
            v_bus,
            r_load,
            l_h,
            c_bus_f,
            esr_ohm,
            c_damp_f,
            r_damp_ohm,
            r_cs_ohm,
            a_cs,
            comp_tf,
            freqs,
            targets,
        ),
        _sbb_complex_loop(
            "sbb_buck_boost_24v_to_24v",
            float(elec.battery.nominal_voltage_v),
            v_bus,
            r_load,
            l_h,
            c_bus_f,
            esr_ohm,
            c_damp_f,
            r_damp_ohm,
            r_cs_ohm,
            a_cs,
            comp_tf,
            freqs,
            targets,
        ),
        _sbb_complex_loop(
            "sbb_boost_discharge_18v_to_24v",
            float(elec.battery.min_voltage_v),
            v_bus,
            r_load,
            l_h,
            c_bus_f,
            esr_ohm,
            c_damp_f,
            r_damp_ohm,
            r_cs_ohm,
            a_cs,
            comp_tf,
            freqs,
            targets,
        ),
    ]

    buck_l = float(prof.output_inductance_h)
    buck_r_series = (
        float(prof.output_inductor_dcr_ohm)
        + float(prof.shunt_resistance_ohm)
        + float(prof.buck_switch_on_resistance_ohm)
    )
    buck_c = float(prof.output_capacitance_f)
    buck_esr = float(prof.output_capacitor_esr_ohm)
    r_base = float(elec.buck_base_load_ohm)
    r_fault = float(targets["fault_test_resistance_ohm"])
    r_eq = (r_base * r_fault) / (r_base + r_fault)
    ts_s = 1.0 / float(elec.control_update_frequency_hz)
    pi_resp = digital_pi_delay_tf(
        float(spec.control.tuning.proportional_gain),
        float(spec.control.tuning.integral_gain),
        ts_s,
        float(targets["buck_delay_samples"]),
        freqs,
    )
    jw = 1j * 2.0 * math.pi * freqs
    z_cap_b = buck_esr + 1.0 / (jw * buck_c)
    z_out_b = 1.0 / (1.0 / r_eq + 1.0 / z_cap_b)
    z_del = np.exp(-jw * ts_s)
    buck_plant = v_bus / (jw * buck_l + buck_r_series + z_out_b * (1.0 - z_del))
    buck_bode = evaluate_complex_bode(freqs, buck_plant * pi_resp)
    b_m = buck_bode["margins"]
    b_pm = b_m["phase_margin_deg"]
    b_gm = b_m["gain_margin_db"]
    b_ms = b_m["sensitivity_peak_ms"]
    cases.append(
        {
            "name": "buck_ocp_current_loop_24v_fault",
            "vin_v": v_bus,
            "vout_v": 0.0,
            "r_load_ohm": r_eq,
            "bode": buck_bode,
            "margins": b_m,
            "passed": bool(
                b_pm is not None
                and b_pm >= float(targets["min_phase_margin_deg"])
                and (b_gm is None or b_gm >= float(targets["buck_min_gain_margin_db"]))
                and b_ms is not None
                and b_ms <= float(targets["buck_max_sensitivity_ms"])
            ),
        }
    )

    ac_vin = float(ac_cfg["input_voltage_v"])
    ac_r = float(ac_cfg["load_ohm"])
    dc_duty = float(ac_cfg["dc_duty"])
    fsw_buck = float(elec.buck_switching_frequency_hz)
    ac_freqs = log_frequency_grid(
        min(float(targets["f_min_hz"]), float(ac_cfg["f_min_hz"])),
        max(float(targets["f_max_hz"]), float(ac_cfg["f_max_hz"])),
        int(targets["num_points"]),
    )
    dcr_ac = (
        float(prof.output_inductor_dcr_ohm)
        + float(prof.buck_switch_on_resistance_ohm) * dc_duty
        + float(prof.diode_resistance_ohm) * (1.0 - dc_duty)
        + float(prof.shunt_resistance_ohm)
    )
    v_num = [ac_vin * buck_c * buck_esr, ac_vin]
    v_den = [
        buck_l * buck_c * (1.0 + buck_esr / ac_r),
        buck_l / ac_r + buck_c * (buck_esr + dcr_ac * (1.0 + buck_esr / ac_r)),
        1.0 + dcr_ac / ac_r,
    ]
    omega_ac = 2.0 * math.pi * ac_freqs
    v_resp = np.asarray(control.frequency_response(control.TransferFunction(v_num, v_den), omega_ac).frdata).reshape(-1)
    pwm_delay = np.exp(-1j * omega_ac * (dc_duty / fsw_buck))
    plant_open_loop_bode = evaluate_complex_bode(ac_freqs, v_resp * pwm_delay)

    z_out_sbb = _sbb_closed_loop_zout(
        float(elec.battery.min_voltage_v),
        v_bus,
        r_load,
        l_h,
        c_bus_f,
        esr_ohm,
        c_damp_f,
        r_damp_ohm,
        r_cs_ohm,
        a_cs,
        comp_tf,
        freqs,
    )
    v_bus_cpl_min = float(targets["cpl_vbus_min_v"])
    p_buck_cpl = float(targets["cpl_buck_power_w"])
    z_in_vbus = np.full_like(freqs, (v_bus_cpl_min ** 2) / p_buck_cpl, dtype=complex)
    mb_vbus = middlebrook_input_filter_check(
        freqs,
        z_out_sbb,
        z_in_vbus,
        float(targets["min_middlebrook_margin_db"]),
    )

    z_out_jbat = _emi_filter_zout(emi_jbat_cfg, freqs)
    p_sbb_cpl = float(emi_jbat_cfg["cpl_power_w"])
    v_bat_min = float(elec.battery.min_voltage_v)
    z_in_jbat = np.full_like(freqs, (v_bat_min ** 2) / p_sbb_cpl, dtype=complex)
    mb_jbat = middlebrook_input_filter_check(
        freqs,
        z_out_jbat,
        z_in_jbat,
        float(targets["min_port_middlebrook_margin_db"]),
    )

    z_out_jin = _emi_filter_zout(emi_jin_cfg, freqs)
    p_jin_cpl = float(emi_jin_cfg["cpl_power_w"])
    v_jin_min = float(emi_jin_cfg["v_min_v"])
    z_in_jin = np.full_like(freqs, (v_jin_min ** 2) / p_jin_cpl, dtype=complex)
    mb_jin = middlebrook_input_filter_check(
        freqs,
        z_out_jin,
        z_in_jin,
        float(targets["min_port_middlebrook_margin_db"]),
    )

    z_out_aux = _emi_filter_zout(emi_vbus_cfg, freqs)
    mb_aux = middlebrook_input_filter_check(
        freqs,
        z_out_aux,
        z_in_vbus,
        float(targets["min_middlebrook_margin_db"]),
    )

    all_passed = (
        all(c["passed"] for c in cases)
        and bool(mb_vbus["passed"])
        and bool(mb_jbat["passed"])
        and bool(mb_jin["passed"])
        and bool(mb_aux["passed"])
    )
    return {
        "project": bundle.name,
        "topology": spec.topology,
        "ok": all_passed,
        "a_cs": a_cs,
        "gm_ea_s": gm_ea,
        "divider_gain": divider_gain,
        "cases": cases,
        "plant_open_loop_bode": plant_open_loop_bode,
        "middlebrook": mb_vbus,
        "middlebrook_ports": {
            "vbus_4sbb_to_buck": mb_vbus,
            "j_bat_emi_to_4sbb": mb_jbat,
            "j_in_emi_to_vbus": mb_jin,
            "vbus_filter_ref": mb_aux,
        },
    }


def build_ups_sscb_ac_sweep_blueprint(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    _ = (repo_root, options)
    spec = bundle.spec
    ac_cfg = dict(spec.analysis["ac_sweep"])
    elec = spec.electrical
    prof = spec.component_profiles["real_estimate"]
    sampling_zero = float(spec.control.continuous_sampling_time)
    fsw = float(elec.buck_switching_frequency_hz)
    vin = float(ac_cfg["input_voltage_v"])
    r_load = float(ac_cfg["load_ohm"])
    dc_duty = float(ac_cfg["dc_duty"])
    l_h = float(prof.output_inductance_h)
    dcr = float(prof.output_inductor_dcr_ohm) + float(prof.shunt_resistance_ohm)
    c_out = float(prof.output_capacitance_f)
    esr = float(prof.output_capacitor_esr_ohm)
    v_init = vin * dc_duty

    builder = CircuitBuilder()
    vbus = builder.power("vbus")
    sw_node = builder.power("switch_node")
    ind_dcr = builder.power("ind_dcr")
    vout = builder.power("vout")
    cout_esr = builder.power("cout_esr") if esr > 0.0 else vout
    gnd = builder.ground("gnd")

    builder.add_device("GND", "ground", pins={"G": gnd}, section="power")
    builder.add_device("V_in", "dc_voltage_source", {"Voltage": vin}, pins={"P": vbus, "N": gnd}, section="power")
    builder.add_device(
        "S_main",
        "controlled_switch_threshold",
        {
            "OnValue": float(prof.switch_control_on_threshold),
            "OffValue": float(prof.switch_control_off_threshold),
            "Ron": float(prof.buck_switch_on_resistance_ohm),
        },
        pins={"P": vbus, "N": sw_node},
        section="power",
    )
    builder.add_device(
        "D_free",
        "ideal_diode",
        {"Rd": float(prof.diode_resistance_ohm), "Vf": 0.0},
        pins={"Anode": gnd, "Cathode": sw_node},
        section="power",
    )
    builder.add_device("L_out", "inductor", {"Value": l_h, "Iinit": v_init / r_load}, pins={"P": sw_node, "N": ind_dcr}, section="power")
    builder.add_device("R_dcr", "resistor", {"Value": dcr}, pins={"P": ind_dcr, "N": vout}, section="power")
    if esr > 0.0:
        builder.add_device("R_cout_esr", "resistor", {"Value": esr}, pins={"P": vout, "N": cout_esr}, section="power")
    builder.add_device("C_out", "capacitor", {"Value": c_out, "Vinit": v_init}, pins={"P": cout_esr, "N": gnd}, section="power")
    builder.add_device("R_base", "resistor", {"Value": r_load}, pins={"P": vout, "N": gnd}, section="power")

    k_duty = builder.net("dc_duty")
    pert_net = builder.net("ac_pert")
    duty_sum = builder.net("duty_sum")
    fsw_net = builder.net("fsw_net")
    ph_net = builder.net("ph_net")
    gate_net = builder.net("gate_net")

    builder.add_device("K_DUTY", "constant", {"Value": dc_duty, "SamplingTime": sampling_zero}, pins={"Out": k_duty}, section="control")
    builder.add_device("AC_PERT", "ac_sweep_perturbation", {"SamplingTime": sampling_zero}, pins={"Out": pert_net}, section="control")
    builder.add_device("SUM1", "sum", {"NumberOfInputs": 2, "Gains": "[1 1]", "SamplingTime": sampling_zero}, pins={"inputs[0]": k_duty, "inputs[1]": pert_net, "Out": duty_sum}, section="control")
    builder.add_device("K_PWM_FREQ", "constant", {"Value": fsw, "SamplingTime": sampling_zero}, pins={"Out": fsw_net}, section="control")
    builder.add_device("K_PWM_PH", "constant", {"Value": 0.0, "SamplingTime": sampling_zero}, pins={"Out": ph_net}, section="control")
    builder.add_device("PWM_gen", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, pins={"Frequency": fsw_net, "PhaseShift": ph_net, "DutyCycle": duty_sum, "Out": gate_net}, section="control")
    builder.connect(gate_net, "S_main", "In")

    solver = {
        "fixed_time_step": False,
        "time_step_s": float(ac_cfg["time_step_s"]),
        "end_time_s": float(ac_cfg["end_time_s"]),
        "extra": {},
    }
    blueprint = builder.build(f"{bundle.name}_ac_sweep", solver=solver, layout=bundle.catalog.layout)
    return {"blueprint": blueprint, "ac_config": ac_cfg}
