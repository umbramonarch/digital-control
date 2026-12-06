from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import control
import numpy as np

from powersim.analysis.control_math import evaluate_tf_bode, log_frequency_grid, type2_compensator_tf
from powersim.analysis.thermal_math import (
    compute_conducted_emi_fft,
    evaluate_derating_item,
    solve_foster_thermal_transient,
)
from powersim.analysis.wca_math import run_eva_and_mc
from powersim.datasheets.loader import load_datasheet
from powersim.datasheets.query import find_specs


def _steady_sbb_losses(
    vin_v: float,
    vout_v: float,
    iout_a: float,
    fsw_hz: float,
    rds_on_ohm: float,
    tr_s: float,
    tf_s: float,
    dcr_ohm: float,
    r_cs_ohm: float,
    r_isns_ohm: float,
    v_cc_v: float,
    i_cc_a: float,
    qg_c: float,
) -> dict[str, float]:
    i_in = (vout_v * iout_a) / max(vin_v, 1.0)
    duty_buck = min(1.0, vout_v / max(vin_v, 1.0)) if vin_v > vout_v else 1.0
    duty_boost = max(0.0, 1.0 - vin_v / max(vout_v, 1.0)) if vin_v < vout_v else 0.0
    i_rms = max(i_in, iout_a)
    p_q1 = (i_rms ** 2) * rds_on_ohm * duty_buck + 0.5 * vin_v * i_rms * (tr_s + tf_s) * fsw_hz
    p_q2 = (i_rms ** 2) * rds_on_ohm * max(duty_boost, 1.0 - duty_buck) + 0.5 * vout_v * i_rms * (tr_s + tf_s) * fsw_hz
    p_l1 = (i_rms ** 2) * dcr_ohm
    p_rcs = (i_rms ** 2) * r_cs_ohm
    p_risns = (i_in ** 2) * r_isns_ohm
    i_drv = float(4) * qg_c * fsw_hz + i_cc_a
    p_ic = max(0.0, vout_v - v_cc_v) * i_drv
    return {
        "Q1_HO1_HS": p_q1,
        "Q2_LO1_LS": p_q2,
        "L1_MAIN": p_l1,
        "U_LM51770": p_ic,
        "R_CS": p_rcs,
        "R_ISNS": p_risns,
        "C_OUT_BANK": 0.5,
        "i_rms_a": i_rms,
    }


def analyze_lm51770_thermal(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    spec = bundle.spec
    elec = spec.electrical
    p_extra = spec.plant.extra
    therm_cfg = spec.analysis["thermal"]
    wca_cfg = spec.analysis["wca"]

    vin_min = float(elec.battery.min_voltage_v)
    vout_nom = float(elec.dc_bus.nominal_voltage_v)
    iout_max = float(elec.dc_bus.max_discharge_current_a)
    fsw = float(elec.switching_frequency_hz)
    rds_hot = float(p_extra["mosfet_rds_on_ohm"]) * (1.0 + float(wca_cfg["tolerances"]["r_dson_scale"]))
    prof = spec.component_profiles["ideal_numeric"]
    losses = _steady_sbb_losses(
        vin_v=vin_min,
        vout_v=vout_nom,
        iout_a=iout_max,
        fsw_hz=fsw,
        rds_on_ohm=rds_hot,
        tr_s=float(p_extra["mosfet_tr_s"]),
        tf_s=float(p_extra["mosfet_tf_s"]),
        dcr_ohm=max(float(prof.inductor_dcr_ohm), float(1) / float(1000)),
        r_cs_ohm=float(p_extra["r_cs_ohm"]),
        r_isns_ohm=float(p_extra["r_isns_ohm"]),
        v_cc_v=float(spec.control.extra["ic_vcc_supply_v"]),
        i_cc_a=float(1) / float(500),
        qg_c=float(p_extra["mosfet_qg_c"]),
    )

    t_j_limit = float(therm_cfg["t_j_derated_max_c"])
    t_end = float(therm_cfg["pulse_duration_s"])
    curves: list[dict[str, Any]] = []
    derating_table: list[dict[str, Any]] = []

    for comp in therm_cfg["components"]:
        cid = str(comp["id"])
        p_loss = float(losses.get(cid, 1.0))
        t_j_worst = float("-inf")
        for t_amb in therm_cfg["ambient_corners_c"]:
            res = solve_foster_thermal_transient(
                lambda _t, p=p_loss: p,
                comp["r_th"],
                comp["c_th"],
                float(t_amb),
                t_end,
            )
            t_j_worst = max(t_j_worst, res["t_j_steady_dc_c"], res["t_j_peak_c"])
            if cid in ("Q1_HO1_HS", "L1_MAIN"):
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
                "Junction Temp (65C steady)",
                t_j_worst,
                float(therm_cfg["t_j_max_rated_c"]),
                t_j_limit / float(therm_cfg["t_j_max_rated_c"]),
                "C",
            )
        )
        derating_table.append(
            evaluate_derating_item(
                cid,
                "Power Dissipation",
                p_loss,
                float(comp["p_rated_w"]),
                float(therm_cfg["power_derating_max"]),
                "W",
            )
        )

    derating_table.append(
        evaluate_derating_item(
            "Q1/Q2/Q3/Q4",
            "Peak Drain Voltage",
            float(therm_cfg["v_bus_peak_design_v"]),
            float(therm_cfg["components"][0]["v_rated_v"]),
            float(therm_cfg["voltage_derating_max"]),
            "V",
        )
    )
    derating_table.append(
        evaluate_derating_item(
            "L1_MAIN",
            "Inductor RMS Current",
            float(losses["i_rms_a"]),
            float(therm_cfg["components"][2]["i_rated_a"]),
            float(therm_cfg["current_derating_max"]),
            "A",
        )
    )

    cold_esr = float(p_extra["output_cap_esr_design_ohm"]) * float(wca_cfg["cold_esr_multiplier"])
    c_eff_cold = float(spec.plant.bus_capacitance_f) * float(wca_cfg["mlcc_dc_bias_factor"]) * float(wca_cfg["mlcc_temp_factor"])
    i_cout_pp = iout_max * (vout_nom - vin_min) / max(vout_nom, 1.0)
    dv_cold = i_cout_pp * cold_esr + iout_max / (fsw * c_eff_cold)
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
            sig_key = next((k for k in ("inductor_current", "battery_current", "bus_current") if k in idx), None)
            if sig_key is not None:
                with np.load(npz_path) as arc:
                    t_arr = arc[idx[sig_key]["time_key"]]
                    y_arr = arc[idx[sig_key]["values_key"]]
                emi_fft = compute_conducted_emi_fft(
                    t_arr,
                    y_arr,
                    spec.analysis["emi_mask"]["points_hz_dbua"],
                )

    all_passed = all(item["passed"] for item in derating_table)
    return {
        "project": bundle.name,
        "ok": all_passed,
        "losses_w": losses,
        "cold_esr_ohm": cold_esr,
        "c_out_derated_f": c_eff_cold,
        "vout_ripple_cold_v": dv_cold,
        "derating_table": derating_table,
        "curves": curves,
        "emi_fft": emi_fft,
    }


def analyze_lm51770_wca(
    bundle: Any,
    repo_root: Path,
    options: dict[str, Any],
) -> dict[str, Any]:
    spec = bundle.spec
    elec = spec.electrical
    p_extra = spec.plant.extra
    c_extra = spec.control.extra
    wca_cfg = spec.analysis["wca"]
    targets = spec.analysis["control_targets"]
    therm_cfg = spec.analysis["thermal"]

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
    c_out_nom = float(spec.plant.bus_capacitance_f)
    r_fb_top_nom = float(c_extra["r_fb_top_ohm"])
    r_fb_bot_nom = float(c_extra["r_fb_bot_ohm"])
    r_c1_nom = float(c_extra["r_c1_ohm"])
    c_c1_nom = float(c_extra["c_c1_f"])
    c_c2_nom = float(c_c2) if (c_c2 := c_extra.get("c_c2_f")) is not None else 0.0
    r_cs_nom = float(p_extra["r_cs_ohm"])
    r_rt_nom = float(c_extra["r_rt_ohm"])
    esr_nom = float(p_extra.get("output_cap_esr_design_ohm", 0.0))
    esr_cold = esr_nom * float(wca_cfg["cold_esr_multiplier"])

    param_specs = {
        "l_h": {"nominal": l_nom, "min": l_nom * (1.0 - float(tol["l_h"])), "max": l_nom * (1.0 + float(tol["l_h"]))},
        "c_out_f": {
            "nominal": c_out_nom,
            "min": c_out_nom * (1.0 - float(tol["c_out_f"])) * float(wca_cfg["mlcc_temp_factor"]),
            "max": c_out_nom * (1.0 + float(tol["c_out_f"])),
        },
        "r_fb_top_ohm": {"nominal": r_fb_top_nom, "min": r_fb_top_nom * (1.0 - float(tol["r_fb_ohm"])), "max": r_fb_top_nom * (1.0 + float(tol["r_fb_ohm"]))},
        "r_fb_bot_ohm": {"nominal": r_fb_bot_nom, "min": r_fb_bot_nom * (1.0 - float(tol["r_fb_ohm"])), "max": r_fb_bot_nom * (1.0 + float(tol["r_fb_ohm"]))},
        "r_c1_ohm": {"nominal": r_c1_nom, "min": r_c1_nom * (1.0 - float(tol["r_c1_ohm"])), "max": r_c1_nom * (1.0 + float(tol["r_c1_ohm"]))},
        "c_c1_f": {"nominal": c_c1_nom, "min": c_c1_nom * (1.0 - float(tol["c_c1_f"])), "max": c_c1_nom * (1.0 + float(tol["c_c1_f"]))},
        "r_cs_ohm": {"nominal": r_cs_nom, "min": r_cs_nom * (1.0 - float(tol["r_cs_ohm"])), "max": r_cs_nom * (1.0 + float(tol["r_cs_ohm"]))},
        "r_rt_ohm": {"nominal": r_rt_nom, "min": r_rt_nom * (1.0 - float(tol["r_rt_ohm"])), "max": r_rt_nom * (1.0 + float(tol["r_rt_ohm"]))},
        "gm_ea_s": {"nominal": gm_ea_nom, "min": gm_ea_nom * (1.0 - float(tol["gm_ea_s"])), "max": gm_ea_nom * (1.0 + float(tol["gm_ea_s"]))},
        "esr_scale": {"nominal": 1.0, "min": 1.0 - float(tol["esr_scale"]), "max": float(wca_cfg["cold_esr_multiplier"])},
    }

    freqs = log_frequency_grid(float(targets["f_min_hz"]), float(targets["f_max_hz"]), 100)
    vin_min = float(elec.battery.min_voltage_v)
    vout_nom = float(elec.dc_bus.nominal_voltage_v)
    iout_max = float(elec.dc_bus.max_discharge_current_a)
    r_load = float(elec.nominal_bus_load_ohm)
    r_out_ea = float(targets["r_out_ea_ohm"])
    v_ref = float(targets["vref_fb_v"])
    rt_base = float(elec.switching_frequency_hz) * r_rt_nom
    v_th_cs = float(1) / float(20)
    rth_q1 = float(sum(therm_cfg["components"][0]["r_th"]))
    t_hot = float(wca_cfg["hot_temp_c"])
    rds_nom = float(p_extra["mosfet_rds_on_ohm"])
    rds_hot_scale = 1.0 + float(tol["r_dson_scale"])
    tr_tf = float(p_extra["mosfet_tr_s"]) + float(p_extra["mosfet_tf_s"])

    def _eval(p: dict[str, float]) -> dict[str, float]:
        v_out_act = v_ref * (1.0 + p["r_fb_top_ohm"] / p["r_fb_bot_ohm"])
        f_sw = rt_base / p["r_rt_ohm"]
        div = p["r_fb_bot_ohm"] / (p["r_fb_top_ohm"] + p["r_fb_bot_ohm"])
        comp = type2_compensator_tf(p["gm_ea_s"], p["r_c1_ohm"], p["c_c1_f"], c_c2_nom, r_out_ea, div)

        esr_eff = esr_nom * p["esr_scale"]
        g_dc = (1.0 / (a_cs * p["r_cs_ohm"])) * 0.5 * r_load * (vin_min / vout_nom)
        tau_p1 = 0.5 * r_load * p["c_out_f"]
        d_prime = vin_min / vout_nom
        tau_rhpz = p["l_h"] / (r_load * (d_prime ** 2))
        tau_esr = esr_eff * p["c_out_f"]
        num_poly = np.convolve([g_dc * tau_esr, g_dc], [-tau_rhpz, 1.0])
        plant = control.TransferFunction(num_poly, [tau_p1, 1.0])
        bode = evaluate_tf_bode(plant * comp, freqs)
        margins = bode["margins"]
        pm = float(margins["phase_margin_deg"]) if margins["phase_margin_deg"] is not None else 0.0
        gm = float(margins["gain_margin_db"]) if margins["gain_margin_db"] is not None else float(40)

        ocp_a = v_th_cs / p["r_cs_ohm"]
        i_rms = (vout_nom * iout_max) / vin_min
        p_q1 = (i_rms ** 2) * (rds_nom * rds_hot_scale) * 0.5 + 0.5 * vout_nom * i_rms * tr_tf * f_sw
        t_j = t_hot + p_q1 * rth_q1
        ripple_cold = iout_max * (vout_nom - vin_min) / vout_nom * esr_cold + iout_max / (f_sw * p["c_out_f"])

        return {
            "v_out_actual_v": v_out_act,
            "f_sw_actual_hz": f_sw,
            "phase_margin_deg": pm,
            "gain_margin_db": gm,
            "ocp_pos_typ_a": ocp_a,
            "t_j_mosfet_max_c": t_j,
            "vout_ripple_cold_v": ripple_cold,
        }

    summary = run_eva_and_mc(param_specs, _eval, wca_cfg["limits"], n_trials=n_trials, seed=seed)
    return {
        "project": bundle.name,
        "ok": bool(summary["eva_all_passed"]),
        "summary": summary,
    }
