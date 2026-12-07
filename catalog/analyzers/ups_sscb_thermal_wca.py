from __future__ import annotations

import json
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
from powersim.analysis.thermal_math import (
    compute_conducted_emi_fft,
    evaluate_derating_item,
    solve_foster_thermal_transient,
)
from powersim.analysis.wca_math import run_eva_and_mc
from powersim.datasheets.loader import load_datasheet
from powersim.datasheets.query import find_specs


def _foster_with_preheat(
    p_steady_w: float,
    p_fault_fn: Any,
    r_th: list[float],
    c_th: list[float],
    t_amb_c: float,
    t_end_s: float,
) -> dict[str, Any]:
    t_steady_offset = float(p_steady_w) * float(sum(float(r) for r in r_th))
    res = solve_foster_thermal_transient(
        lambda t: float(p_fault_fn(t)) - float(p_steady_w),
        r_th,
        c_th,
        float(t_amb_c) + t_steady_offset,
        t_end_s,
    )
    res["t_j_steady_dc_c"] = float(t_amb_c) + t_steady_offset
    return res


def analyze_ups_sscb_thermal(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    _ = repo_root
    spec = bundle.spec
    elec = spec.electrical
    prot = spec.protection
    p_extra = spec.plant.extra
    prof = spec.component_profiles["real_estimate"]
    therm_cfg = spec.analysis["thermal"]
    wca_cfg = spec.analysis["wca"]

    v_bat_min = float(elec.battery.min_voltage_v)
    v_bus_nom = float(elec.dc_bus.nominal_voltage_v)
    i_nom = float(elec.buck_nominal_output_current_a)
    fsw_sbb = float(elec.switching_frequency_hz)
    fsw_buck = float(elec.buck_switching_frequency_hz)
    eta_sbb = float(elec.extra["design_efficiency"])
    r_dson_hot_scale = 1.0 + float(wca_cfg["tolerances"]["r_dson_scale"])

    sbb_rds_hot = float(p_extra["mosfet_rds_on_ohm"]) * r_dson_hot_scale
    sbb_tr_tf = float(p_extra["mosfet_tr_s"]) + float(p_extra["mosfet_tf_s"])
    sbb_coss = float(p_extra["mosfet_coss_f"])
    sbb_qrr = float(p_extra["mosfet_qrr_c"])
    sbb_t_dt = float(p_extra["mosfet_dead_time_s"])
    sbb_v_sd = float(p_extra["mosfet_body_vf_v"])
    sbb_qg = float(p_extra["mosfet_qg_c"])
    d_boost = 1.0 - v_bat_min / v_bus_nom
    il_sbb_st = (v_bus_nom * i_nom + float(prot.aux_power_reserve_w)) / (eta_sbb * v_bat_min)
    il_sbb_f1 = float(p_extra["sbb_fault_il_p1_a"])
    il_sbb_f3 = float(p_extra["sbb_fault_il_p3_a"])

    t_p1 = float(prot.phase_one_duration_s)
    t_p2 = float(prot.phase_two_duration_s)
    t_end = float(therm_cfg["pulse_duration_s"])

    def _sbb_il(t: float) -> float:
        return il_sbb_f1 if t < t_p1 + t_p2 else il_sbb_f3

    def _p_sbb_q1(il: float) -> float:
        return (il ** 2) * sbb_rds_hot

    def _p_sbb_q3(il: float) -> float:
        return (il ** 2) * sbb_rds_hot * (1.0 - d_boost) + 2.0 * sbb_t_dt * sbb_v_sd * il * fsw_sbb + sbb_qrr * v_bus_nom * fsw_sbb

    def _p_sbb_q4(il: float) -> float:
        return (il ** 2) * sbb_rds_hot * d_boost + 0.5 * v_bus_nom * il * sbb_tr_tf * fsw_sbb + 0.5 * sbb_coss * (v_bus_nom ** 2) * fsw_sbb

    i1 = float(prot.phase_one_current_a)
    i2 = float(prot.phase_two_current_a)
    i3 = float(prot.phase_three_current_a)
    buck_rds_hot = float(prof.buck_switch_on_resistance_ohm) * r_dson_hot_scale
    buck_tr_tf = float(p_extra["buck_mosfet_tr_tf_s"])
    d_fault_min = max(float(p_extra["buck_fault_min_duty"]), float(prot.classification_voltage_floor_v) / v_bus_nom)
    d_fault_diode_worst = float(p_extra["buck_fault_diode_worst_duty"])
    d_free_vf = float(prof.diode_forward_voltage_v)
    d_free_rd = float(prof.diode_resistance_ohm)
    r_dcr_buck = float(prof.output_inductor_dcr_ohm)
    r_shunt_buck = float(prof.shunt_resistance_ohm)

    def _buck_i(t: float) -> float:
        if t < t_p1:
            return i1
        if t < t_p1 + t_p2:
            return i2
        return i3

    p_buck_st = {
        "S_MAIN_MOSFET": (i_nom ** 2) * buck_rds_hot,
        "D_FREE_SCHOTTKY": 0.0,
        "L_OCP": (i_nom ** 2) * r_dcr_buck,
        "R_SHUNT_OCP": (i_nom ** 2) * r_shunt_buck,
        "Q_BAT_RP": (il_sbb_st ** 2) * float(prof.bat_rp_on_resistance_ohm) * r_dson_hot_scale,
        "Q_ORING": (i_nom ** 2) * float(prof.oring_on_resistance_ohm) * r_dson_hot_scale,
    }

    p_sbb_st = {
        "Q1_HO1_HS": _p_sbb_q1(il_sbb_st),
        "Q3_HO2_SYNC": _p_sbb_q3(il_sbb_st),
        "Q4_LO2_BOOST": _p_sbb_q4(il_sbb_st),
        "L1_MAIN": (il_sbb_st ** 2) * float(prof.inductor_dcr_ohm),
        "R_CS": (il_sbb_st ** 2) * float(p_extra["r_cs_ohm"]),
        "R_ISNS": (il_sbb_st ** 2) * float(p_extra["r_isns_ohm"]),
        "U_LM51770": max(0.0, v_bus_nom - float(spec.control.extra["ic_vcc_supply_v"])) * (float(4) * sbb_qg * fsw_sbb + float(p_extra["ic_iq_a"])),
        "C_BUS_BANK": float(p_extra["c_bus_steady_loss_w"]),
    }

    fault_fns = {
        "Q1_HO1_HS": lambda t: _p_sbb_q1(_sbb_il(t)),
        "Q3_HO2_SYNC": lambda t: _p_sbb_q3(_sbb_il(t)),
        "Q4_LO2_BOOST": lambda t: _p_sbb_q4(_sbb_il(t)),
        "L1_MAIN": lambda t: (_sbb_il(t) ** 2) * float(prof.inductor_dcr_ohm),
        "R_CS": lambda t: (_sbb_il(t) ** 2) * float(p_extra["r_cs_ohm"]),
        "R_ISNS": lambda t: (_sbb_il(t) ** 2) * float(p_extra["r_isns_ohm"]),
        "U_LM51770": lambda _t: p_sbb_st["U_LM51770"],
        "C_BUS_BANK": lambda _t: float(p_extra["c_bus_fault_loss_w"]),
        "Q_BAT_RP": lambda t: (_sbb_il(t) ** 2) * float(prof.bat_rp_on_resistance_ohm) * r_dson_hot_scale,
        "Q_ORING": lambda _t: p_buck_st["Q_ORING"],
        "S_MAIN_MOSFET": lambda t: (_buck_i(t) ** 2) * buck_rds_hot * d_fault_min + 0.5 * v_bus_nom * _buck_i(t) * buck_tr_tf * fsw_buck,
        "D_FREE_SCHOTTKY": lambda t: (d_free_vf * _buck_i(t) + (_buck_i(t) ** 2) * d_free_rd) * (1.0 - d_fault_diode_worst),
        "L_OCP": lambda t: (_buck_i(t) ** 2) * r_dcr_buck,
        "R_SHUNT_OCP": lambda t: (_buck_i(t) ** 2) * r_shunt_buck,
    }
    steady_map = {**p_sbb_st, **p_buck_st}

    curves: list[dict[str, Any]] = []
    derating_table: list[dict[str, Any]] = []
    peak_losses: dict[str, float] = {}

    for comp in therm_cfg["components"]:
        cid = str(comp["id"])
        p_st = float(steady_map.get(cid, 0.0))
        p_fn = fault_fns.get(cid, lambda _t, val=p_st: val)
        peak_losses[cid] = max(p_st, float(p_fn(0.0)))
        t_j_worst = float("-inf")
        t_limit_c = float(comp.get("t_j_derated_max_c", therm_cfg["t_j_derated_max_c"]))
        t_rated_c = float(comp.get("t_j_max_rated_c", therm_cfg["t_j_max_rated_c"]))
        for t_amb in therm_cfg["ambient_corners_c"]:
            res = _foster_with_preheat(p_st, p_fn, comp["r_th"], comp["c_th"], float(t_amb), t_end)
            t_j_worst = max(t_j_worst, res["t_j_steady_dc_c"], res["t_j_peak_c"])
            if cid in ("Q1_HO1_HS", "Q4_LO2_BOOST", "S_MAIN_MOSFET", "D_FREE_SCHOTTKY"):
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
                "Peak Junction Temp (Steady + 545ms Fault)",
                t_j_worst,
                t_rated_c,
                t_limit_c / t_rated_c,
                "C",
            )
        )
        derating_table.append(
            evaluate_derating_item(
                cid,
                "Steady Continuous Loss",
                p_st,
                float(comp["p_rated_w"]),
                float(therm_cfg["power_derating_max"]),
                "W",
            )
        )

    comp_map = {str(c["id"]): c for c in therm_cfg["components"]}
    derating_table.append(
        evaluate_derating_item(
            "Q1_HO1_HS",
            "Peak Drain Voltage (4SBB)",
            float(therm_cfg["v_bus_peak_design_v"]),
            float(comp_map["Q1_HO1_HS"]["v_rated_v"]),
            float(therm_cfg["voltage_derating_max"]),
            "V",
        )
    )
    derating_table.append(
        evaluate_derating_item(
            "S_MAIN_MOSFET",
            "Peak Drain Voltage (Buck OCP)",
            float(therm_cfg["v_switch_peak_design_v"]),
            float(comp_map["S_MAIN_MOSFET"]["v_rated_v"]),
            float(therm_cfg["voltage_derating_max"]),
            "V",
        )
    )
    derating_table.append(
        evaluate_derating_item(
            "L1_MAIN",
            "4SBB Steady RMS Current",
            il_sbb_st,
            float(comp_map["L1_MAIN"]["i_rated_a"]),
            float(therm_cfg["current_derating_max"]),
            "A",
        )
    )

    cold_esr = float(p_extra["output_cap_esr_design_ohm"]) * float(wca_cfg["cold_esr_multiplier"])
    c_eff_cold = (
        float(spec.plant.bus_capacitance_f)
        * float(wca_cfg["mlcc_dc_bias_factor"])
        * float(wca_cfg["mlcc_temp_factor"])
    )
    i_cout_pp = i_nom * (v_bus_nom - v_bat_min) / max(v_bus_nom, 1.0)
    dv_cold = i_cout_pp * cold_esr + i_nom / (fsw_sbb * c_eff_cold)
    derating_table.append(
        evaluate_derating_item(
            "C_BUS_BANK",
            "Cold -40C Effective Ripple",
            dv_cold,
            float(wca_cfg["limits"]["vbus_ripple_cold_v"]["max"]),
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
            sig_key = next((k for k in ("inductor_current", "battery_current", "buck_inductor_current") if k in idx), None)
            if sig_key is not None:
                with np.load(npz_path) as arc:
                    t_arr = arc[idx[sig_key]["time_key"]]
                    y_arr = arc[idx[sig_key]["values_key"]]
                emi_fft = compute_conducted_emi_fft(
                    t_arr,
                    y_arr,
                    spec.analysis["emi_mask"]["points_hz_dbua"],
                )

    return {
        "project": bundle.name,
        "ok": all(item["passed"] for item in derating_table),
        "steady_losses_w": steady_map,
        "peak_losses_w": peak_losses,
        "cold_esr_ohm": cold_esr,
        "c_bus_derated_f": c_eff_cold,
        "vbus_ripple_cold_v": dv_cold,
        "derating_table": derating_table,
        "curves": curves,
        "emi_fft": emi_fft,
    }


def analyze_ups_sscb_wca(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    spec = bundle.spec
    elec = spec.electrical
    prot = spec.protection
    p_extra = spec.plant.extra
    c_extra = spec.control.extra
    wca_cfg = spec.analysis["wca"]
    targets = spec.analysis["control_targets"]
    therm_cfg = spec.analysis["thermal"]
    prof = spec.component_profiles["real_estimate"]
    emi_jbat = spec.analysis["emi_filter_jbat"]

    tol = wca_cfg["tolerances"]
    n_trials = int(options.get("n_trials", wca_cfg["n_trials"]))
    seed = int(options.get("seed", wca_cfg["seed"]))

    a_cs = float(c_extra.get("a_cs_v_per_v", 1.0))
    gm_ea_nom = float(targets["gm_ea_s"])
    if spec.datasheet_id:
        ds = load_datasheet(spec.datasheet_id, repo_root=Path(repo_root))
        a_cs = float(ds.functional_modes["control_loop_and_slope_comp"]["thresholds"]["a_cs_v_per_v"])
        for row in find_specs(ds, category="electrical_characteristics", symbol="gm(ea)"):
            if row.get("typ") is not None:
                val = float(row["typ"])
                unit = str(row.get("unit") or "").lower()
                gm_ea_nom = (
                    val / float(1000)
                    if "ms" in unit
                    else (val / float(1000000) if "us" in unit or "\u00b5s" in unit or "\u03bcs" in unit else val)
                )
                break

    l_nom = float(spec.plant.inductance_h)
    c_bus_nom = float(spec.plant.bus_capacitance_f)
    c_damp_nom = float(spec.plant.bus_damper_capacitance_f)
    r_damp_nom = float(spec.plant.bus_damper_resistance_ohm)
    r_fb_top_nom = float(c_extra["r_fb_top_ohm"])
    r_fb_bot_nom = float(c_extra["r_fb_bot_ohm"])
    r_c1_nom = float(c_extra["r_c1_ohm"])
    c_c1_nom = float(c_extra["c_c1_f"])
    c_c2_nom = float(c_extra["c_c2_f"])
    r_cs_nom = float(p_extra["r_cs_ohm"])
    r_rt_nom = float(c_extra["r_rt_ohm"])
    esr_nom = float(p_extra.get("output_cap_esr_design_ohm", 0.0))
    esr_cold = esr_nom * float(wca_cfg["cold_esr_multiplier"])
    buck_l_nom = float(prof.output_inductance_h)
    buck_c_nom = float(prof.output_capacitance_f)
    r_shunt_nom = float(prof.shunt_resistance_ohm)

    param_specs = {
        "l_h": {"nominal": l_nom, "min": l_nom * (1.0 - float(tol["l_h"])), "max": l_nom * (1.0 + float(tol["l_h"]))},
        "c_bus_f": {"nominal": c_bus_nom, "min": c_bus_nom * (1.0 - float(tol["c_out_f"])) * float(wca_cfg["mlcc_temp_factor"]), "max": c_bus_nom * (1.0 + float(tol["c_out_f"]))},
        "r_fb_top_ohm": {"nominal": r_fb_top_nom, "min": r_fb_top_nom * (1.0 - float(tol["r_fb_ohm"])), "max": r_fb_top_nom * (1.0 + float(tol["r_fb_ohm"]))},
        "r_fb_bot_ohm": {"nominal": r_fb_bot_nom, "min": r_fb_bot_nom * (1.0 - float(tol["r_fb_ohm"])), "max": r_fb_bot_nom * (1.0 + float(tol["r_fb_ohm"]))},
        "r_c1_ohm": {"nominal": r_c1_nom, "min": r_c1_nom * (1.0 - float(tol["r_c1_ohm"])), "max": r_c1_nom * (1.0 + float(tol["r_c1_ohm"]))},
        "c_c1_f": {"nominal": c_c1_nom, "min": c_c1_nom * (1.0 - float(tol["c_c1_f"])), "max": c_c1_nom * (1.0 + float(tol["c_c1_f"]))},
        "r_cs_ohm": {"nominal": r_cs_nom, "min": r_cs_nom * (1.0 - float(tol["r_cs_ohm"])), "max": r_cs_nom * (1.0 + float(tol["r_cs_ohm"]))},
        "r_rt_ohm": {"nominal": r_rt_nom, "min": r_rt_nom * (1.0 - float(tol["r_rt_ohm"])), "max": r_rt_nom * (1.0 + float(tol["r_rt_ohm"]))},
        "gm_ea_s": {"nominal": gm_ea_nom, "min": gm_ea_nom * (1.0 - float(tol["gm_ea_s"])), "max": gm_ea_nom * (1.0 + float(tol["gm_ea_s"]))},
        "esr_scale": {"nominal": 1.0, "min": 1.0 - float(tol["esr_scale"]), "max": float(wca_cfg["cold_esr_multiplier"])},
        "buck_l_h": {"nominal": buck_l_nom, "min": buck_l_nom * (1.0 - float(tol["buck_l_out_h"])), "max": buck_l_nom * (1.0 + float(tol["buck_l_out_h"]))},
        "buck_c_f": {"nominal": buck_c_nom, "min": buck_c_nom * (1.0 - float(tol["buck_c_out_f"])), "max": buck_c_nom * (1.0 + float(tol["buck_c_out_f"]))},
        "r_shunt_ohm": {"nominal": r_shunt_nom, "min": r_shunt_nom * (1.0 - float(tol["r_shunt_ohm"])), "max": r_shunt_nom * (1.0 + float(tol["r_shunt_ohm"]))},
    }

    freqs = log_frequency_grid(float(targets["f_min_hz"]), float(targets["f_max_hz"]), 100)
    jw = 1j * 2.0 * math.pi * freqs
    v_bat_min = float(elec.battery.min_voltage_v)
    v_bus_nom = float(elec.dc_bus.nominal_voltage_v)
    i_nom = float(elec.buck_nominal_output_current_a)
    r_load = float(elec.nominal_bus_load_ohm)
    r_out_ea = float(targets["r_out_ea_ohm"])
    v_ref = float(targets["vref_fb_v"])
    rt_base = float(elec.switching_frequency_hz) * r_rt_nom
    comp_map = {str(c["id"]): c for c in therm_cfg["components"]}
    rth_sbb_fet = float(sum(comp_map["Q1_HO1_HS"]["r_th"]))
    t_hot = float(wca_cfg["hot_temp_c"])
    rds_sbb_hot = float(p_extra["mosfet_rds_on_ohm"]) * (1.0 + float(tol["r_dson_scale"]))
    tr_tf_sbb = float(p_extra["mosfet_tr_s"]) + float(p_extra["mosfet_tf_s"])
    sbb_coss = float(p_extra["mosfet_coss_f"])
    eta_sbb = float(elec.extra["design_efficiency"])
    il_sbb_st = (v_bus_nom * i_nom + float(prot.aux_power_reserve_w)) / (eta_sbb * v_bat_min)
    d_boost = 1.0 - v_bat_min / v_bus_nom

    ts_s = 1.0 / float(elec.control_update_frequency_hz)
    pi_resp = digital_pi_delay_tf(
        float(spec.control.tuning.proportional_gain),
        float(spec.control.tuning.integral_gain),
        ts_s,
        float(targets["buck_delay_samples"]),
        freqs,
    )
    r_fault = float(targets["fault_test_resistance_ohm"])
    r_eq_b = (float(elec.buck_base_load_ohm) * r_fault) / (float(elec.buck_base_load_ohm) + r_fault)
    z_del = np.exp(-jw * ts_s)
    buck_r_series = float(prof.output_inductor_dcr_ohm) + float(prof.buck_switch_on_resistance_ohm)
    t_p1 = float(prot.phase_one_duration_s)
    i1 = float(prot.phase_one_current_a)
    zth_buck_fet = sum(
        float(r) * (1.0 - math.exp(-t_p1 / (float(r) * float(c))))
        for r, c in zip(comp_map["S_MAIN_MOSFET"]["r_th"], comp_map["S_MAIN_MOSFET"]["c_th"])
    )
    zth_buck_dio = sum(
        float(r) * (1.0 - math.exp(-t_p1 / (float(r) * float(c))))
        for r, c in zip(comp_map["D_FREE_SCHOTTKY"]["r_th"], comp_map["D_FREE_SCHOTTKY"]["c_th"])
    )
    buck_rds_hot = float(prof.buck_switch_on_resistance_ohm) * (1.0 + float(tol["r_dson_scale"]))
    d_fault_min = max(float(p_extra["buck_fault_min_duty"]), float(prot.classification_voltage_floor_v) / v_bus_nom)
    fsw_buck = float(elec.buck_switching_frequency_hz)
    buck_tr_tf = float(p_extra["buck_mosfet_tr_tf_s"])
    d_free_vf = float(prof.diode_forward_voltage_v)
    d_free_rd = float(prof.diode_resistance_ohm)
    z_in_vbus = np.full_like(freqs, (float(targets["cpl_vbus_min_v"]) ** 2) / float(targets["cpl_buck_power_w"]), dtype=complex)
    z_in_jbat = np.full_like(freqs, (v_bat_min ** 2) / float(emi_jbat["cpl_power_w"]), dtype=complex)

    def _eval(p: dict[str, float]) -> dict[str, float]:
        v_bus_act = v_ref * (1.0 + p["r_fb_top_ohm"] / p["r_fb_bot_ohm"])
        f_sw = rt_base / p["r_rt_ohm"]
        div = p["r_fb_bot_ohm"] / (p["r_fb_top_ohm"] + p["r_fb_bot_ohm"])
        comp = type2_compensator_tf(p["gm_ea_s"], p["r_c1_ohm"], p["c_c1_f"], c_c2_nom, r_out_ea, div)
        comp_resp = np.asarray(control.frequency_response(comp, 2.0 * math.pi * freqs).frdata).reshape(-1)

        esr_eff = esr_nom * p["esr_scale"]
        y_bus = (1.0 / r_load) + 1.0 / (esr_eff + 1.0 / (jw * p["c_bus_f"])) + 1.0 / (r_damp_nom + 1.0 / (jw * c_damp_nom))
        z_bus = 1.0 / y_bus
        g_sense = 1.0 / (a_cs * p["r_cs_ohm"])
        d_prime = v_bat_min / v_bus_nom
        tau_rhpz = p["l_h"] / (r_load * (d_prime ** 2))
        plant_sbb = g_sense * 0.5 * d_prime * z_bus * (1.0 - jw * tau_rhpz)
        t_sbb = plant_sbb * comp_resp
        bode_sbb = evaluate_complex_bode(freqs, t_sbb)
        m_sbb = bode_sbb["margins"]
        z_out_sbb = z_bus / (1.0 + t_sbb)
        mb_vbus = middlebrook_input_filter_check(freqs, z_out_sbb, z_in_vbus, float(targets["min_middlebrook_margin_db"]))

        z_l_jb = jw * float(emi_jbat["l_emi_h"]) + float(emi_jbat.get("l_dcr_ohm", 0.0))
        z_c_jb = float(emi_jbat["esr_emi_ohm"]) * p["esr_scale"] + 1.0 / (jw * float(emi_jbat["c_emi_f"]))
        z_d_jb = float(emi_jbat["r_damp_ohm"]) + 1.0 / (jw * float(emi_jbat["c_damp_f"]))
        z_out_jb = 1.0 / ((1.0 / z_l_jb) + (1.0 / z_c_jb) + (1.0 / z_d_jb))
        mb_jb = middlebrook_input_filter_check(freqs, z_out_jb, z_in_jbat, float(targets["min_port_middlebrook_margin_db"]))

        z_cap_b = float(prof.output_capacitor_esr_ohm) * p["esr_scale"] + 1.0 / (jw * p["buck_c_f"])
        z_out_b = 1.0 / (1.0 / r_eq_b + 1.0 / z_cap_b)
        plant_buck = v_bus_nom / (jw * p["buck_l_h"] + buck_r_series + p["r_shunt_ohm"] + z_out_b * (1.0 - z_del))
        bode_buck = evaluate_complex_bode(freqs, plant_buck * pi_resp)
        m_buck = bode_buck["margins"]

        p_q1 = (il_sbb_st ** 2) * rds_sbb_hot
        p_q4 = (il_sbb_st ** 2) * rds_sbb_hot * d_boost + 0.5 * v_bus_nom * il_sbb_st * tr_tf_sbb * f_sw + 0.5 * sbb_coss * (v_bus_nom ** 2) * f_sw
        t_j_sbb = t_hot + max(p_q1, p_q4) * rth_sbb_fet

        p_buck_fet = (i1 ** 2) * buck_rds_hot * d_fault_min + 0.5 * v_bus_nom * i1 * buck_tr_tf * fsw_buck
        p_buck_dio = (d_free_vf * i1 + (i1 ** 2) * d_free_rd) * (1.0 - d_fault_min)
        t_j_buck_fet = t_hot + (i_nom ** 2) * buck_rds_hot * float(sum(comp_map["S_MAIN_MOSFET"]["r_th"])) + p_buck_fet * zth_buck_fet
        t_j_buck_dio = t_hot + p_buck_dio * zth_buck_dio

        ripple_cold = i_nom * (v_bus_nom - v_bat_min) / v_bus_nom * esr_cold + i_nom / (f_sw * p["c_bus_f"])
        return {
            "v_bus_actual_v": float(v_bus_act),
            "f_sw_actual_hz": float(f_sw),
            "sbb_phase_margin_deg": float(m_sbb["phase_margin_deg"] or 0.0),
            "sbb_gain_margin_db": float(m_sbb["gain_margin_db"] or float(40)),
            "buck_phase_margin_deg": float(m_buck["phase_margin_deg"] or 0.0),
            "middlebrook_vbus_db": float(mb_vbus["min_margin_db"]),
            "middlebrook_j_bat_db": float(mb_jb["min_margin_db"]),
            "t_j_sbb_mosfet_max_c": float(t_j_sbb),
            "t_j_buck_mosfet_fault_c": float(t_j_buck_fet),
            "t_j_buck_diode_fault_c": float(t_j_buck_dio),
            "vbus_ripple_cold_v": float(ripple_cold),
        }

    summary = run_eva_and_mc(param_specs, _eval, wca_cfg["limits"], n_trials=n_trials, seed=seed)
    return {
        "project": bundle.name,
        "ok": bool(summary["eva_all_passed"]),
        "summary": summary,
    }
