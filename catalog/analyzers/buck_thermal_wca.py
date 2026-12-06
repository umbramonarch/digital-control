from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from powersim.analysis.control_math import bode_margins, digital_pi_delay_tf
from powersim.analysis.thermal_math import (
    compute_conducted_emi_fft,
    evaluate_derating_item,
    solve_foster_thermal_transient,
)
from powersim.analysis.wca_math import run_eva_and_mc


def analyze_buck_thermal(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    _ = repo_root
    spec = bundle.spec
    elec = spec.electrical
    prot = spec.protection
    prof = spec.component_profiles["real_macro"]
    therm_cfg = spec.analysis["thermal"]
    wca_cfg = spec.analysis["wca"]

    vin_nom = float(elec.nominal_input_voltage_v)
    fsw = float(elec.switching_frequency_hz)
    rds_hot = float(prof.switch_on_resistance_ohm) * (1.0 + float(wca_cfg["tolerances"]["r_dson_scale"]))
    d_free_rd = float(prof.diode_resistance_ohm)
    d_free_vf = float(prof.diode_forward_voltage_v)
    r_dcr = float(prof.output_inductor_dcr_ohm)
    r_shunt = float(prof.shunt_resistance_ohm)

    t_p1 = float(prot.phase_one_duration_s)
    t_p2 = float(prot.phase_two_duration_s)
    t_end = float(therm_cfg["pulse_duration_s"])
    i1 = float(prot.phase_one_current_a)
    i2 = float(prot.phase_two_current_a)
    i3 = float(prot.phase_three_current_a)
    d_fault = 0.5 * (float(prot.classification_voltage_floor_v) / vin_nom)
    d_fault = max(d_fault, float(1) / float(20))

    def _current_at(t: float) -> float:
        if t < t_p1:
            return i1
        if t < t_p1 + t_p2:
            return i2
        return i3

    def _p_mosfet(t: float) -> float:
        cur = _current_at(t)
        return (cur ** 2) * rds_hot * d_fault + 0.5 * vin_nom * cur * (float(1) / float(5000000)) * fsw

    def _p_diode(t: float) -> float:
        cur = _current_at(t)
        return (d_free_vf * cur + (cur ** 2) * d_free_rd) * (1.0 - d_fault)

    def _p_inductor(t: float) -> float:
        cur = _current_at(t)
        return (cur ** 2) * r_dcr

    def _p_shunt(t: float) -> float:
        cur = _current_at(t)
        return (cur ** 2) * r_shunt

    power_fns = {
        "S_MAIN_MOSFET": _p_mosfet,
        "D_FREE_SCHOTTKY": _p_diode,
        "L_OUT": _p_inductor,
        "R_SHUNT": _p_shunt,
    }

    t_j_limit = float(therm_cfg["t_j_derated_max_c"])
    curves: list[dict[str, Any]] = []
    derating_table: list[dict[str, Any]] = []
    peak_powers: dict[str, float] = {}

    for comp in therm_cfg["components"]:
        cid = str(comp["id"])
        p_fn = power_fns[cid]
        peak_powers[cid] = p_fn(0.0)
        t_j_worst = float("-inf")
        for t_amb in therm_cfg["ambient_corners_c"]:
            res = solve_foster_thermal_transient(
                p_fn,
                comp["r_th"],
                comp["c_th"],
                float(t_amb),
                t_end,
            )
            t_j_worst = max(t_j_worst, res["t_j_peak_c"])
            if cid in ("S_MAIN_MOSFET", "D_FREE_SCHOTTKY"):
                curves.append(
                    {
                        "label": f"{cid} @ {float(t_amb):.0f}C",
                        "time_s": res["time_s"],
                        "t_j_c": res["t_j_c"],
                        "t_j_peak_c": res["t_j_peak_c"],
                    }
                )
        derating_table.append(
            evaluate_derating_item(
                cid,
                "Peak Junction Temp (Fault @ 65C)",
                t_j_worst,
                float(therm_cfg["t_j_max_rated_c"]),
                t_j_limit / float(therm_cfg["t_j_max_rated_c"]),
                "C",
            )
        )
        derating_table.append(
            evaluate_derating_item(
                cid,
                "Phase-1 Peak Loss",
                peak_powers[cid],
                float(comp["p_rated_w"]),
                float(therm_cfg["power_derating_max"]),
                "W",
            )
        )

    derating_table.append(
        evaluate_derating_item(
            "S_MAIN_MOSFET",
            "Peak Switch Voltage",
            float(therm_cfg["v_switch_peak_design_v"]),
            float(therm_cfg["components"][0]["v_rated_v"]),
            float(therm_cfg["voltage_derating_max"]),
            "V",
        )
    )
    derating_table.append(
        evaluate_derating_item(
            "S_MAIN_MOSFET",
            "Hardware OCP Clamp Current",
            float(therm_cfg["i_switch_peak_design_a"]),
            float(therm_cfg["components"][0]["i_rated_a"]),
            float(therm_cfg["current_derating_max"]),
            "A",
        )
    )

    cold_esr = float(prof.output_capacitor_esr_ohm) * float(wca_cfg["cold_esr_multiplier"])
    c_eff_cold = float(prof.output_capacitance_f) * float(wca_cfg["mlcc_dc_bias_factor"]) * float(wca_cfg["mlcc_temp_factor"])
    di_l = (vin_nom * 0.5) * 0.5 / (fsw * float(prof.output_inductance_h))
    dv_cold = di_l * cold_esr + di_l / (float(8) * fsw * c_eff_cold)
    derating_table.append(
        evaluate_derating_item(
            "C_OUT_BANK",
            "Cold -40C Effective Ripple",
            dv_cold,
            float(wca_cfg["limits"]["vout_ripple_cold_v"]["max"]),
            1.0,
            "V",
        )
    )

    emi_fft: dict[str, Any] = {"available": False, "reason": "no SIMBA waveform loaded"}
    npz_raw = options.get("waveform_npz")
    if npz_raw and Path(str(npz_raw)).is_file():
        npz_path = Path(str(npz_raw))
        idx_path = npz_path.parent / "signals_index.json"
        if idx_path.is_file():
            idx = json.loads(idx_path.read_text(encoding="utf-8"))
            if "inductor_current" in idx:
                with np.load(npz_path) as arc:
                    t_arr = arc[idx["inductor_current"]["time_key"]]
                    y_arr = arc[idx["inductor_current"]["values_key"]]
                emi_fft = compute_conducted_emi_fft(
                    t_arr,
                    y_arr,
                    spec.analysis["emi_mask"]["points_hz_dbua"],
                )

    all_passed = all(item["passed"] for item in derating_table)
    return {
        "project": bundle.name,
        "ok": all_passed,
        "peak_losses_p1_w": peak_powers,
        "cold_esr_ohm": cold_esr,
        "c_out_derated_f": c_eff_cold,
        "vout_ripple_cold_v": dv_cold,
        "derating_table": derating_table,
        "curves": curves,
        "emi_fft": emi_fft,
    }


def analyze_buck_wca(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    _ = repo_root
    spec = bundle.spec
    elec = spec.electrical
    prot = spec.protection
    ctrl = spec.control
    prof = spec.component_profiles["real_estimate"]
    wca_cfg = spec.analysis["wca"]
    targets = spec.analysis["control_targets"]
    therm_cfg = spec.analysis["thermal"]

    tol = wca_cfg["tolerances"]
    n_trials = int(options.get("n_trials", wca_cfg["n_trials"]))
    seed = int(options.get("seed", wca_cfg["seed"]))

    l_nom = float(prof.output_inductance_h)
    c_nom = float(prof.output_capacitance_f)
    r_shunt_nom = float(prof.shunt_resistance_ohm)
    vin_nom = float(elec.nominal_input_voltage_v)
    r_base_nom = float(elec.base_load_ohm)
    esr_nom = float(prof.output_capacitor_esr_ohm)
    r_dcr = float(prof.output_inductor_dcr_ohm)

    param_specs = {
        "l_out_h": {"nominal": l_nom, "min": l_nom * (1.0 - float(tol["l_out_h"])), "max": l_nom * (1.0 + float(tol["l_out_h"]))},
        "c_out_f": {
            "nominal": c_nom,
            "min": c_nom * (1.0 - float(tol["c_out_f"])) * float(wca_cfg["mlcc_temp_factor"]),
            "max": c_nom * (1.0 + float(tol["c_out_f"])),
        },
        "r_shunt_ohm": {"nominal": r_shunt_nom, "min": r_shunt_nom * (1.0 - float(tol["r_shunt_ohm"])), "max": r_shunt_nom * (1.0 + float(tol["r_shunt_ohm"]))},
        "esr_scale": {"nominal": 1.0, "min": 1.0 - float(tol["esr_scale"]), "max": float(wca_cfg["cold_esr_multiplier"])},
        "v_in_v": {"nominal": vin_nom, "min": float(elec.minimum_input_voltage_v), "max": float(elec.maximum_input_voltage_v)},
        "r_load_ohm": {"nominal": r_base_nom, "min": r_base_nom * (1.0 - float(tol["r_load_ohm"])), "max": r_base_nom * (1.0 + float(tol["r_load_ohm"]))},
    }

    freqs = np.logspace(math.log10(float(targets["f_min_hz"])), math.log10(float(targets["f_max_hz"])), 100)
    ts_s = 1.0 / float(elec.control_update_frequency_hz)
    pi_resp = digital_pi_delay_tf(
        float(ctrl.tuning.proportional_gain),
        float(ctrl.tuning.integral_gain),
        ts_s,
        float(targets["delay_samples"]),
        freqs,
    )
    omega = 2.0 * math.pi * freqs
    fsw = float(elec.switching_frequency_hz)
    r_fault = float(targets["fault_test_resistance_ohm"])
    i1 = float(prot.phase_one_current_a)
    rds_hot = float(prof.switch_on_resistance_ohm) * (1.0 + float(tol["r_dson_scale"]))
    r_series = (
        float(prof.output_inductor_dcr_ohm)
        + float(prof.shunt_resistance_ohm)
        + float(prof.cable_resistance_ohm)
        + float(prof.switch_on_resistance_ohm)
    )
    d_free_rd = float(prof.diode_resistance_ohm)
    d_free_vf = float(prof.diode_forward_voltage_v)
    t_p1 = float(prot.phase_one_duration_s)
    zth_mos = sum(
        float(r) * (1.0 - math.exp(-t_p1 / (float(r) * float(c))))
        for r, c in zip(therm_cfg["components"][0]["r_th"], therm_cfg["components"][0]["c_th"])
    )
    zth_dio = sum(
        float(r) * (1.0 - math.exp(-t_p1 / (float(r) * float(c))))
        for r, c in zip(therm_cfg["components"][1]["r_th"], therm_cfg["components"][1]["c_th"])
    )
    t_hot = float(wca_cfg["hot_temp_c"])
    jw = 1j * omega
    z_del = np.exp(-jw * ts_s)

    def _eval(p: dict[str, float]) -> dict[str, float]:
        r_eq = (p["r_load_ohm"] * r_fault) / (p["r_load_ohm"] + r_fault)
        esr_eff = esr_nom * p["esr_scale"]
        z_cap = esr_eff + 1.0 / (jw * p["c_out_f"])
        z_out = 1.0 / (1.0 / r_eq + 1.0 / z_cap)
        plant_resp = vin_nom / (jw * p["l_out_h"] + r_series + z_out * (1.0 - z_del))
        loop = plant_resp * pi_resp
        eps = 1.0 / float(10 ** 12)
        db_mult = float(20)
        mag_db = db_mult * np.log10(np.maximum(np.abs(loop), eps))
        phase_deg = np.degrees(np.unwrap(np.angle(loop)))
        margins = bode_margins(freqs, mag_db, phase_deg)

        ripple_il = (p["v_in_v"] * 0.5) * 0.5 / (fsw * p["l_out_h"])
        vout_ripple = ripple_il * esr_eff + ripple_il / (float(8) * fsw * p["c_out_f"])
        d_f = max(float(1) / float(20), float(prot.classification_voltage_floor_v) / p["v_in_v"])
        p_mos = (i1 ** 2) * rds_hot * d_f + 0.5 * p["v_in_v"] * i1 * (float(1) / float(5000000)) * fsw
        p_dio = (d_free_vf * i1 + (i1 ** 2) * d_free_rd) * (1.0 - d_f)

        return {
            "phase_margin_deg": float(margins["phase_margin_deg"] or 0.0),
            "gain_margin_db": float(margins["gain_margin_db"] or float(40)),
            "ripple_il_a": float(ripple_il),
            "vout_ripple_cold_v": float(vout_ripple),
            "t_j_mosfet_fault_c": float(t_hot + p_mos * zth_mos),
            "t_j_diode_fault_c": float(t_hot + p_dio * zth_dio),
            "p_shunt_p1_w": float((i1 ** 2) * p["r_shunt_ohm"]),
        }

    summary = run_eva_and_mc(param_specs, _eval, wca_cfg["limits"], n_trials=n_trials, seed=seed)
    return {
        "project": bundle.name,
        "ok": bool(summary["eva_all_passed"]),
        "summary": summary,
    }
