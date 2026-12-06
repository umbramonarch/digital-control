from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import control
import numpy as np

from powersim.analysis.control_math import (
    evaluate_complex_bode,
    evaluate_tf_bode,
    log_frequency_grid,
    middlebrook_input_filter_check,
    type2_compensator_tf,
)
from powersim.datasheets.loader import load_datasheet
from powersim.datasheets.query import find_specs
from powersim.ir import CircuitBuilder


def _regime_loop(
    name: str,
    vin_v: float,
    vout_v: float,
    r_load_ohm: float,
    l_h: float,
    c_out_f: float,
    esr_ohm: float,
    r_cs_ohm: float,
    a_cs: float,
    comp_tf: Any,
    freqs_hz: np.ndarray,
    targets: dict[str, Any],
) -> dict[str, Any]:
    g_sense = 1.0 / (float(a_cs) * float(r_cs_ohm))
    tau_esr = float(esr_ohm) * float(c_out_f)
    if vin_v > vout_v:
        g_dc = g_sense * float(r_load_ohm)
        tau_p1 = float(r_load_ohm) * float(c_out_f)
        plant_tf = control.TransferFunction([g_dc * tau_esr, g_dc], [tau_p1, 1.0])
    elif vin_v < vout_v:
        d_eff = 1.0 - vin_v / vout_v
        d_prime = 1.0 - d_eff
        g_dc = g_sense * 0.5 * float(r_load_ohm) * (vin_v / vout_v)
        tau_p1 = 0.5 * float(r_load_ohm) * float(c_out_f)
        tau_rhpz = float(l_h) / (float(r_load_ohm) * (d_prime ** 2))
        num_poly = np.convolve([g_dc * tau_esr, g_dc], [-tau_rhpz, 1.0])
        plant_tf = control.TransferFunction(num_poly, [tau_p1, 1.0])
    else:
        d_prime = 1.0 - 0.5 * 0.5
        g_dc = g_sense * 0.5 * float(r_load_ohm)
        tau_p1 = float(r_load_ohm) * float(c_out_f) * d_prime
        tau_rhpz = float(l_h) / (float(r_load_ohm) * (d_prime ** 2))
        num_poly = np.convolve([g_dc * tau_esr, g_dc], [-tau_rhpz, 1.0])
        plant_tf = control.TransferFunction(num_poly, [tau_p1, 1.0])

    loop_tf = plant_tf * comp_tf
    bode = evaluate_tf_bode(loop_tf, freqs_hz)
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


def analyze_sbb_control(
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
    emi_cfg = spec.analysis["emi_filter"]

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
    c_out_f = float(spec.plant.bus_capacitance_f)
    esr_ohm = float(p_extra.get("output_cap_esr_design_ohm", 0.0))
    r_cs_ohm = float(p_extra["r_cs_ohm"])
    v_out = float(elec.dc_bus.nominal_voltage_v)
    r_load = float(elec.nominal_bus_load_ohm)
    freqs = log_frequency_grid(
        float(targets["f_min_hz"]),
        float(targets["f_max_hz"]),
        int(targets["num_points"]),
    )

    cases = [
        _regime_loop(
            "buck_discharge_30v_to_24v",
            float(elec.battery.max_voltage_v),
            v_out,
            r_load,
            l_h,
            c_out_f,
            esr_ohm,
            r_cs_ohm,
            a_cs,
            comp_tf,
            freqs,
            targets,
        ),
        _regime_loop(
            "buck_boost_24v_to_24v",
            float(elec.battery.nominal_voltage_v),
            v_out,
            r_load,
            l_h,
            c_out_f,
            esr_ohm,
            r_cs_ohm,
            a_cs,
            comp_tf,
            freqs,
            targets,
        ),
        _regime_loop(
            "boost_discharge_18v_to_24v",
            float(elec.battery.min_voltage_v),
            v_out,
            r_load,
            l_h,
            c_out_f,
            esr_ohm,
            r_cs_ohm,
            a_cs,
            comp_tf,
            freqs,
            targets,
        ),
    ]

    ac_vin = float(ac_cfg["input_voltage_v"])
    ac_r = float(ac_cfg["load_ohm"])
    dc_duty = float(ac_cfg["dc_duty"])
    fsw = float(elec.switching_frequency_hz)
    ac_freqs = log_frequency_grid(
        min(float(targets["f_min_hz"]), float(ac_cfg["f_min_hz"])),
        max(float(targets["f_max_hz"]), float(ac_cfg["f_max_hz"])),
        int(targets["num_points"]),
    )
    plant_v_num = [ac_vin * esr_ohm * c_out_f, ac_vin]
    plant_v_den = [l_h * c_out_f * (1.0 + esr_ohm / ac_r), l_h / ac_r + esr_ohm * c_out_f, 1.0]
    plant_v_tf = control.TransferFunction(plant_v_num, plant_v_den)
    omega_ac = 2.0 * math.pi * ac_freqs
    plant_v_resp = np.asarray(control.frequency_response(plant_v_tf, omega_ac).frdata).reshape(-1)
    pwm_delay = np.exp(-1j * omega_ac * (dc_duty / fsw))
    plant_open_loop_bode = evaluate_complex_bode(ac_freqs, plant_v_resp * pwm_delay)

    omega = 2.0 * math.pi * freqs
    jw = 1j * omega
    z_l = jw * float(emi_cfg["l_emi_h"])
    z_c = float(emi_cfg["esr_emi_ohm"]) + 1.0 / (jw * float(emi_cfg["c_emi_f"]))
    z_d = float(emi_cfg["r_damp_ohm"]) + 1.0 / (jw * float(emi_cfg["c_damp_f"]))
    y_out = (1.0 / z_l) + (1.0 / z_c) + (1.0 / z_d)
    z_out = 1.0 / y_out

    v_in_min = float(elec.battery.min_voltage_v)
    p_out_max = float(elec.dc_bus.nominal_voltage_v) * float(elec.dc_bus.max_discharge_current_a)
    z_in_mag = (v_in_min ** 2) / p_out_max
    z_in = np.full_like(freqs, z_in_mag, dtype=complex)
    middlebrook = middlebrook_input_filter_check(
        freqs,
        z_out,
        z_in,
        float(targets["min_middlebrook_margin_db"]),
    )

    all_passed = all(c["passed"] for c in cases) and bool(middlebrook["passed"])
    return {
        "project": bundle.name,
        "topology": spec.topology,
        "ok": all_passed,
        "a_cs": a_cs,
        "gm_ea_s": gm_ea,
        "divider_gain": divider_gain,
        "cases": cases,
        "plant_open_loop_bode": plant_open_loop_bode,
        "middlebrook": middlebrook,
    }


def build_sbb_ac_sweep_blueprint(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    _ = (repo_root, options)
    spec = bundle.spec
    ac_cfg = dict(spec.analysis["ac_sweep"])
    elec = spec.electrical
    p_extra = spec.plant.extra
    sampling_zero = float(spec.control.continuous_sampling_time)
    fsw = float(elec.switching_frequency_hz)
    vin = float(ac_cfg["input_voltage_v"])
    r_load = float(ac_cfg["load_ohm"])
    dc_duty = float(ac_cfg["dc_duty"])
    l_h = float(spec.plant.inductance_h)
    c_out_f = float(spec.plant.bus_capacitance_f)
    esr_ohm = float(p_extra.get("output_cap_esr_design_ohm", 0.0))
    v_init = vin * dc_duty

    builder = CircuitBuilder()
    vin_node = builder.power("vin")
    sw1 = builder.power("sw1")
    ind_mid = builder.power("ind_mid")
    sw2 = builder.power("sw2")
    vout = builder.power("vout")
    cout_esr_n = builder.power("cout_esr_n") if esr_ohm > 0.0 else vout
    gnd = builder.ground("gnd")

    builder.add_device("GND", "ground", pins={"G": gnd}, position=(0, 18), section="power")
    builder.add_device("V_BAT", "dc_voltage_source", {"Voltage": vin}, pins={"P": vin_node, "N": gnd}, position=(0, 0), section="power")
    sw_params = {
        "OnValue": float(spec.component_profiles["ideal_numeric"].switch_control_on_threshold),
        "OffValue": float(spec.component_profiles["ideal_numeric"].switch_control_off_threshold),
        "Ron": float(spec.component_profiles["ideal_numeric"].switch_on_resistance_ohm),
    }
    builder.add_device("Q1", "controlled_switch_threshold", sw_params, pins={"P": vin_node, "N": sw1}, position=(20, 0), section="power")
    builder.add_device("Q2", "controlled_switch_threshold", sw_params, pins={"P": sw1, "N": gnd}, position=(20, 18), section="power")
    builder.add_device("L1", "inductor", {"Value": l_h, "Iinit": v_init / r_load}, pins={"P": sw1, "N": ind_mid}, position=(40, 0), section="power")
    builder.add_device("Q3", "controlled_switch_threshold", sw_params, pins={"P": ind_mid, "N": vout}, position=(60, 0), section="power")
    if esr_ohm > 0.0:
        builder.add_device("R_COUT_ESR", "resistor", {"Value": esr_ohm}, pins={"P": vout, "N": cout_esr_n}, position=(80, 18), section="power")
    builder.add_device("C_OUT", "capacitor", {"Value": c_out_f, "Vinit": v_init}, pins={"P": cout_esr_n, "N": gnd}, position=(100, 18), section="power")
    builder.add_device("R_LOAD", "resistor", {"Value": r_load}, pins={"P": vout, "N": gnd}, position=(120, 18), section="power")

    k_duty = builder.net("dc_duty")
    pert_net = builder.net("ac_pert")
    duty_sum = builder.net("duty_cmd")
    fsw_net = builder.net("fsw_net")
    phase_net = builder.net("phase_net")
    ho1_gate = builder.net("ho1_gate")
    lo1_gate = builder.net("lo1_gate")
    ho2_gate = builder.net("ho2_gate")

    builder.add_device("K_DUTY", "constant", {"Value": dc_duty, "SamplingTime": sampling_zero}, pins={"Out": k_duty}, position=(0, 50), section="control")
    builder.add_device("AC_PERT", "ac_sweep_perturbation", {"SamplingTime": sampling_zero}, pins={"Out": pert_net}, position=(0, 62), section="control")
    builder.add_device("SUM1", "sum", {"NumberOfInputs": 2, "Gains": "[1 1]", "SamplingTime": sampling_zero}, pins={"inputs[0]": k_duty, "inputs[1]": pert_net, "Out": duty_sum}, position=(20, 56), section="control")
    builder.add_device("K_FSW", "constant", {"Value": fsw, "SamplingTime": sampling_zero}, pins={"Out": fsw_net}, position=(20, 72), section="control")
    builder.add_device("K_PH", "constant", {"Value": 0.0, "SamplingTime": sampling_zero}, pins={"Out": phase_net}, position=(20, 82), section="control")
    builder.add_device("PWM1", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, pins={"Frequency": fsw_net, "PhaseShift": phase_net, "DutyCycle": duty_sum, "Out": ho1_gate}, position=(44, 56), section="control")
    builder.add_device("NOT1", "not_gate", {"SamplingTime": sampling_zero}, pins={"In": ho1_gate, "Out": lo1_gate}, position=(64, 56), section="control")
    builder.add_device("K_Q3_ON", "constant", {"Value": 1.0, "SamplingTime": sampling_zero}, pins={"Out": ho2_gate}, position=(64, 72), section="control")

    builder.connect(ho1_gate, "Q1", "In")
    builder.connect(lo1_gate, "Q2", "In")
    builder.connect(ho2_gate, "Q3", "In")

    solver = {
        "fixed_time_step": False,
        "time_step_s": float(ac_cfg["time_step_s"]),
        "end_time_s": float(ac_cfg["end_time_s"]),
        "extra": {},
    }
    blueprint = builder.build(f"{bundle.name}_ac_sweep", solver=solver, layout=bundle.catalog.layout)
    return {"blueprint": blueprint, "ac_config": ac_cfg}
