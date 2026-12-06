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
)
from powersim.ir import CircuitBuilder


def _buck_id_plant_response(
    vin_nom_v: float,
    l_h: float,
    r_series_ohm: float,
    c_out_f: float,
    esr_ohm: float,
    r_eq_ohm: float,
    ts_s: float,
    freqs_hz: np.ndarray,
) -> np.ndarray:
    jw = 1j * 2.0 * math.pi * freqs_hz
    z_cap = float(esr_ohm) + 1.0 / (jw * float(c_out_f))
    z_out = 1.0 / (1.0 / float(r_eq_ohm) + 1.0 / z_cap)
    z_del = np.exp(-jw * float(ts_s))
    return float(vin_nom_v) / (jw * float(l_h) + float(r_series_ohm) + z_out * (1.0 - z_del))


def analyze_buck_control(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    _ = (repo_root, options)
    spec = bundle.spec
    elec = spec.electrical
    ctrl = spec.control
    targets = spec.analysis["control_targets"]
    ac_cfg = spec.analysis["ac_sweep"]
    emi_cfg = spec.analysis["emi_filter"]
    prof = spec.component_profiles["real_estimate"]

    l_h = float(prof.output_inductance_h)
    r_series = (
        float(prof.output_inductor_dcr_ohm)
        + float(prof.shunt_resistance_ohm)
        + float(prof.cable_resistance_ohm)
        + float(prof.switch_on_resistance_ohm)
    )
    c_out = float(prof.output_capacitance_f)
    esr = float(prof.output_capacitor_esr_ohm)
    r_base = float(elec.base_load_ohm)
    r_fault = float(targets["fault_test_resistance_ohm"])
    r_eq = (r_base * r_fault) / (r_base + r_fault)

    ts_s = 1.0 / float(elec.control_update_frequency_hz)
    kp = float(ctrl.tuning.proportional_gain)
    ki = float(ctrl.tuning.integral_gain)
    delay_samples = float(targets["delay_samples"])
    vin_nom = float(elec.nominal_input_voltage_v)

    freqs = log_frequency_grid(
        float(targets["f_min_hz"]),
        float(targets["f_max_hz"]),
        int(targets["num_points"]),
    )
    pi_resp = digital_pi_delay_tf(kp, ki, ts_s, delay_samples, freqs)

    corners = (
        ("min_vin_18v_fault", float(elec.minimum_input_voltage_v), r_eq),
        ("nom_vin_24v_fault", vin_nom, r_eq),
        ("max_vin_30v_fault", float(elec.maximum_input_voltage_v), r_eq),
    )
    cases: list[dict[str, Any]] = []
    for name, vin_v, req_val in corners:
        plant_resp = _buck_id_plant_response(vin_nom, l_h, r_series, c_out, esr, req_val, ts_s, freqs)
        loop_resp = plant_resp * pi_resp
        bode = evaluate_complex_bode(freqs, loop_resp)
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
        cases.append(
            {
                "name": name,
                "vin_v": vin_v,
                "r_eq_ohm": req_val,
                "bode": bode,
                "margins": margins,
                "passed": bool(passed),
            }
        )

    ac_vin = float(ac_cfg["input_voltage_v"])
    ac_r = float(ac_cfg["load_ohm"])
    dc_duty = float(ac_cfg["dc_duty"])
    fsw = float(elec.switching_frequency_hz)
    p_ac = spec.component_profiles["real_macro"]
    l_ac = float(p_ac.output_inductance_h)
    c_ac = float(p_ac.output_capacitance_f)
    esr_ac = float(p_ac.output_capacitor_esr_ohm)
    dcr_ac = (
        float(p_ac.output_inductor_dcr_ohm)
        + float(p_ac.switch_on_resistance_ohm) * dc_duty
        + float(p_ac.diode_resistance_ohm) * (1.0 - dc_duty)
        + float(p_ac.shunt_resistance_ohm)
        + float(p_ac.cable_resistance_ohm) * dc_duty
    )
    ac_freqs = log_frequency_grid(
        min(float(targets["f_min_hz"]), float(ac_cfg["f_min_hz"])),
        max(float(targets["f_max_hz"]), float(ac_cfg["f_max_hz"])),
        int(targets["num_points"]),
    )
    v_num = [ac_vin * c_ac * esr_ac, ac_vin]
    v_den = [
        l_ac * c_ac * (1.0 + esr_ac / ac_r),
        l_ac / ac_r + c_ac * (esr_ac + dcr_ac * (1.0 + esr_ac / ac_r)),
        1.0 + dcr_ac / ac_r,
    ]
    omega_ac = 2.0 * math.pi * ac_freqs
    v_resp = np.asarray(control.frequency_response(control.TransferFunction(v_num, v_den), omega_ac).frdata).reshape(-1)
    pwm_delay = np.exp(-1j * omega_ac * (dc_duty / fsw))
    plant_open_loop_bode = evaluate_complex_bode(ac_freqs, v_resp * pwm_delay)

    omega = 2.0 * math.pi * freqs
    jw = 1j * omega
    z_l = jw * float(emi_cfg["l_emi_h"])
    z_c = float(emi_cfg["esr_emi_ohm"]) + 1.0 / (jw * float(emi_cfg["c_emi_f"]))
    z_d = float(emi_cfg["r_damp_ohm"]) + 1.0 / (jw * float(emi_cfg["c_damp_f"]))
    z_out = 1.0 / ((1.0 / z_l) + (1.0 / z_c) + (1.0 / z_d))

    v_in_min = float(elec.minimum_input_voltage_v)
    p_nom = float(elec.nominal_input_voltage_v) * float(elec.nominal_output_current_a)
    z_in_mag = (v_in_min ** 2) / p_nom
    z_in = np.full_like(freqs, z_in_mag, dtype=complex)
    middlebrook = middlebrook_input_filter_check(
        freqs,
        z_out,
        z_in,
        float(targets["min_middlebrook_margin_db"]),
    )

    quant_info: dict[str, Any] = {}
    if ctrl.mcu_quantization is not None:
        mq = ctrl.mcu_quantization
        adc_steps = float((1 << int(mq.adc_bits)) - 1)
        pwm_steps = float((1 << int(mq.pwm_bits)) - 1)
        quant_info = {
            "adc_i_lsb_a": float(mq.adc_current_full_scale_a) / adc_steps,
            "adc_v_lsb_v": float(mq.adc_voltage_full_scale_v) / adc_steps,
            "pwm_duty_lsb": 1.0 / pwm_steps,
            "sample_period_s": ts_s,
        }

    all_passed = all(c["passed"] for c in cases) and bool(middlebrook["passed"])
    return {
        "project": bundle.name,
        "topology": spec.topology,
        "ok": all_passed,
        "kp": kp,
        "ki": ki,
        "pi_zero_hz": ki / (2.0 * math.pi * kp),
        "quantization": quant_info,
        "cases": cases,
        "plant_open_loop_bode": plant_open_loop_bode,
        "middlebrook": middlebrook,
    }


def build_buck_ac_sweep_blueprint(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    _ = (repo_root, options)
    spec = bundle.spec
    ac_cfg = dict(spec.analysis["ac_sweep"])
    elec = spec.electrical
    p_ac = spec.component_profiles["real_macro"]
    sampling_zero = float(spec.control.continuous_sampling_time)
    fsw = float(elec.switching_frequency_hz)
    vin = float(ac_cfg["input_voltage_v"])
    r_load = float(ac_cfg["load_ohm"])
    dc_duty = float(ac_cfg["dc_duty"])
    l_h = float(p_ac.output_inductance_h)
    dcr = float(p_ac.output_inductor_dcr_ohm) + float(p_ac.shunt_resistance_ohm)
    c_out = float(p_ac.output_capacitance_f)
    esr = float(p_ac.output_capacitor_esr_ohm)
    v_init = vin * dc_duty

    builder = CircuitBuilder()
    vin_src = builder.power("vin_src")
    vbus = builder.power("vbus")
    sw_node = builder.power("switch_node")
    ind_dcr = builder.power("ind_dcr")
    vout = builder.power("vout")
    cout_esr = builder.power("cout_esr") if esr > 0.0 else vout
    gnd = builder.ground("gnd")

    builder.add_device("GND", "ground", pins={"G": gnd}, position=(0, 32), section="power")
    builder.add_device("V_in", "dc_voltage_source", {"Voltage": vin}, pins={"P": vin_src, "N": gnd}, position=(0, 12), section="power")
    builder.add_device("R_cable", "resistor", {"Value": float(p_ac.cable_resistance_ohm)}, pins={"P": vin_src, "N": vbus}, position=(12, 12), section="power")
    builder.add_device(
        "S_main",
        "controlled_switch_threshold",
        {
            "OnValue": float(p_ac.switch_control_on_threshold),
            "OffValue": float(p_ac.switch_control_off_threshold),
            "Ron": float(p_ac.switch_on_resistance_ohm),
        },
        pins={"P": vbus, "N": sw_node},
        position=(24, 12),
        section="power",
    )
    builder.add_device(
        "D_free",
        "ideal_diode",
        {"Rd": float(p_ac.diode_resistance_ohm), "Vf": 0.0},
        pins={"Anode": gnd, "Cathode": sw_node},
        position=(24, 32),
        section="power",
    )
    builder.add_device("L_out", "inductor", {"Value": l_h, "Iinit": v_init / r_load}, pins={"P": sw_node, "N": ind_dcr}, position=(48, 12), section="power")
    builder.add_device("R_dcr", "resistor", {"Value": dcr}, pins={"P": ind_dcr, "N": vout}, position=(68, 12), section="power")
    if esr > 0.0:
        builder.add_device("R_cout_esr", "resistor", {"Value": esr}, pins={"P": vout, "N": cout_esr}, position=(90, 22), section="power")
    builder.add_device("C_out", "capacitor", {"Value": c_out, "Vinit": v_init}, pins={"P": cout_esr, "N": gnd}, position=(90, 36), section="power")
    builder.add_device("R_base", "resistor", {"Value": r_load}, pins={"P": vout, "N": gnd}, position=(115, 24), section="power")

    k_duty = builder.net("dc_duty")
    pert_net = builder.net("ac_pert")
    duty_sum = builder.net("duty_sum")
    fsw_net = builder.net("fsw_net")
    ph_net = builder.net("ph_net")
    gate_net = builder.net("gate_net")

    builder.add_device("K_DUTY", "constant", {"Value": dc_duty, "SamplingTime": sampling_zero}, pins={"Out": k_duty}, position=(0, 62), section="control")
    builder.add_device("AC_PERT", "ac_sweep_perturbation", {"SamplingTime": sampling_zero}, pins={"Out": pert_net}, position=(0, 74), section="control")
    builder.add_device("SUM1", "sum", {"NumberOfInputs": 2, "Gains": "[1 1]", "SamplingTime": sampling_zero}, pins={"inputs[0]": k_duty, "inputs[1]": pert_net, "Out": duty_sum}, position=(24, 68), section="control")
    builder.add_device("K_PWM_FREQ", "constant", {"Value": fsw, "SamplingTime": sampling_zero}, pins={"Out": fsw_net}, position=(24, 86), section="control")
    builder.add_device("K_PWM_PH", "constant", {"Value": 0.0, "SamplingTime": sampling_zero}, pins={"Out": ph_net}, position=(24, 98), section="control")
    builder.add_device("PWM_gen", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, pins={"Frequency": fsw_net, "PhaseShift": ph_net, "DutyCycle": duty_sum, "Out": gate_net}, position=(52, 68), section="control")
    builder.connect(gate_net, "S_main", "In")

    solver = {
        "fixed_time_step": False,
        "time_step_s": float(ac_cfg["time_step_s"]),
        "end_time_s": float(ac_cfg["end_time_s"]),
        "extra": {},
    }
    blueprint = builder.build(f"{bundle.name}_ac_sweep", solver=solver, layout=bundle.catalog.layout)
    return {"blueprint": blueprint, "ac_config": ac_cfg}
