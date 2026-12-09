load("spec.star", "SPEC")

_E = SPEC["electrical"]
_BUS = _E["dc_bus"]
_BAT = _E["battery"]
_X = SPEC["control"]["extra"]

_V_BUS_NOM = _BUS["nominal_voltage_v"]
_V_BAT_MIN = _BAT["min_voltage_v"]
_V_BAT_NOM = _BAT["nominal_voltage_v"]
_V_BAT_MAX = _BAT["max_voltage_v"]
_V_BAT_FLOAT = _BAT["float_voltage_v"]
_V_BAT_BOOST = _BAT["max_charge_voltage_v"]
_V_BUS_MIN = _BUS["min_voltage_v"]
_V_BUS_MAX = _BUS["max_voltage_v"]
_I_CHG = _BAT["max_charge_current_a"]
_I_DIS = _BUS["max_discharge_current_a"]
_R_BUS_NOM = _E["nominal_bus_load_ohm"]
_F_SW = _E["switching_frequency_hz"]

_V_REF = _X["cv_vref_v"]
_V_BUS_REG = _V_REF * (1.0 + _X["r_fb_top_ohm"] / _X["r_fb_bot_ohm"])
_V_FLOAT_REG = _V_REF * (1.0 + _X["r_cv_top_float_ohm"] / _X["r_cv_bot_float_ohm"])
_V_BOOST_REG = _V_REF * (1.0 + _X["r_cv_top_boost_ohm"] / _X["r_cv_bot_boost_ohm"])

_T_DRSS = 1.0 / _X["drss_fmod_hz"]
_WIN = 2.0 * _T_DRSS
_T_SS_END = 0.003
_SS0 = _T_SS_END - _WIN

_OVERSHOOT_MAX = 0.15
_BUS_TOL = 0.25
_CC_TOL = 0.25
_NFLT_HIGH = 4.0
_NFLT_LOW = 0.5
_DROOP_MAX = 1.5

_STAGE = {
    "id": "lm51770_board",
    "plant_plugin": "sbb_4switch_lm51770",
    "afe_plugin": "lm51770_board_afe",
    "ic_plugin": "lm51770",
    "controller_plugin": "lm51770_supervisor",
    "stimulus_plugin": "ups_lm51770_stimulus",
    "component_profile": "ideal_numeric",
}


def _metric(mid, kind, signal, start_s, end_s, value = None, target = None, tolerance = None):
    item = {"id": mid, "type": kind, "signal": signal, "start_s": start_s, "end_s": end_s}
    if value != None:
        item["value"] = value
    if target != None:
        item["target"] = target
    if tolerance != None:
        item["tolerance"] = tolerance
    return item


def _abs(cid, metric, target, tol):
    return {"id": cid, "metric": metric, "op": "abs_lte", "target": target, "tolerance": tol}


def _between(cid, metric, lo, hi):
    return {"id": cid, "metric": metric, "op": "between", "min": lo, "max": hi}


def _lt(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "lt", "value": value}


def _gt(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "gt", "value": value}


def _gte(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "gte", "value": value}


def _eq(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "eq", "value": value}


def _discharge_corner(sid, vbat, vcomp, regime, il_target, ripple_target, with_subharmonic):
    metrics = [
        _metric("vbus_mean", "mean", "bus_voltage", _SS0, _T_SS_END),
        _metric("vbus_ripple", "peak_to_peak", "bus_voltage", _SS0, _T_SS_END),
        _metric("il_mean", "mean", "inductor_current", _SS0, _T_SS_END),
        _metric("il_ripple", "peak_to_peak", "inductor_current", _SS0, _T_SS_END),
        _metric("regime", "final", "ic_regime", _SS0, _T_SS_END),
        _metric("nflt_min", "min", "v_nflt", _SS0, _T_SS_END),
    ]
    checks = [
        _abs(sid + "_vbus", "vbus_mean", _V_BUS_REG, _BUS_TOL),
        _eq(sid + "_regime", "regime", regime),
        _gt(sid + "_nflt_high", "nflt_min", _NFLT_HIGH),
    ]
    if il_target == None:
        checks.append(_lt(sid + "_vbus_ripple", "vbus_ripple", _OVERSHOOT_MAX))
    else:
        checks.append(_abs(sid + "_il_mean", "il_mean", il_target, 0.8))
        checks.append(_abs(sid + "_il_ripple", "il_ripple", ripple_target, 0.8))
    if with_subharmonic:
        metrics.append(_metric("subharmonic_db", "subharmonic_ratio_db", "inductor_current", _SS0, _T_SS_END, value = _F_SW))
        checks.append(_lt(sid + "_no_subharmonic", "subharmonic_db", -30.0))
    return {
        "id": sid,
        "mode": "discharge",
        "battery_voltage_v": vbat,
        "bus_voltage_v": _V_BUS_NOM,
        "initial_bus_voltage_v": _V_BUS_REG,
        "bus_load_ohm": _R_BUS_NOM,
        "end_time_s": _T_SS_END,
        "params": {"init_vcomp_v": vcomp},
        "metrics": metrics,
        "checks": checks,
    }


def _charge_corner(sid, vbus, vbat, vcomp, regime, il_target, nflt_low):
    metrics = [
        _metric("ibat_mean", "mean", "battery_current", _SS0, _T_SS_END),
        _metric("il_mean", "mean", "inductor_current", _SS0, _T_SS_END),
        _metric("regime", "final", "ic_regime", _SS0, _T_SS_END),
        _metric("nflt_max", "max", "v_nflt", _SS0, _T_SS_END),
    ]
    checks = [
        _abs(sid + "_ibat_cc", "ibat_mean", -_I_CHG, _CC_TOL),
        _eq(sid + "_regime", "regime", regime),
    ]
    if il_target != None:
        checks.append(_abs(sid + "_il_mean", "il_mean", il_target, 0.6))
    if nflt_low:
        checks.append(_lt(sid + "_ovp1_nflt_low", "nflt_max", _NFLT_LOW))
    return {
        "id": sid,
        "mode": "charge",
        "bus_voltage_v": vbus,
        "battery_voltage_v": vbat,
        "charge_voltage_target_v": _V_BAT_FLOAT,
        "charge_current_limit_a": _I_CHG,
        "end_time_s": _T_SS_END,
        "params": {"init_vcomp_v": vcomp},
        "metrics": metrics,
        "checks": checks,
    }


def _cc_cv_handover(sid, vbat0, v_target_cmd, v_reg, vcomp, vbat_tol):
    t_end = 0.0045
    return {
        "id": sid,
        "mode": "charge",
        "bus_voltage_v": _V_BUS_NOM,
        "battery_voltage_v": vbat0,
        "charge_voltage_target_v": v_target_cmd,
        "charge_current_limit_a": _I_CHG,
        "end_time_s": t_end,
        "params": {"battery_cap_test_f": _X["s07_c_bat_f"], "init_vcomp_v": vcomp},
        "metrics": [
            _metric("cc_ibat", "mean", "battery_current", 0.0003, 0.0008),
            _metric("vbat_peak", "max", "battery_voltage", 0.0004, t_end),
            _metric("vbat_final", "mean", "battery_voltage", 0.0035, t_end),
            _metric("ibat_final_abs", "mean_absolute", "battery_current", 0.0035, t_end),
        ],
        "checks": [
            _abs(sid + "_cc", "cc_ibat", -_I_CHG, _CC_TOL),
            _lt(sid + "_overshoot", "vbat_peak", v_reg + _OVERSHOOT_MAX),
            _abs(sid + "_vbat_final", "vbat_final", v_reg, vbat_tol),
            _lt(sid + "_ibat_taper", "ibat_final_abs", 0.3),
        ],
    }


def _black_start(sid):
    t_end = 0.0065
    t_step = 0.005
    t_final = 0.006
    load_5a = _V_BUS_REG / _I_CHG
    load_step_ohm = 1.0 / (1.0 / _R_BUS_NOM - 1.0 / load_5a)
    return {
        "id": sid,
        "mode": "discharge",
        "battery_voltage_v": _V_BAT_NOM,
        "bus_voltage_v": _V_BUS_NOM,
        "initial_bus_voltage_v": 0.0,
        "bus_load_ohm": load_5a,
        "load_events": [{"time_s": t_step, "value": 1.0}],
        "end_time_s": t_end,
        "params": {"cold_start": True, "step_load_ohm": load_step_ohm},
        "metrics": [
            _metric("vbus_peak", "max", "bus_voltage", 0.0, t_end),
            _metric("t_rise_23v", "first_gte_time", "bus_voltage", 0.0, t_end, value = _V_BUS_NOM - 1.0),
            _metric("vbus_final", "mean", "bus_voltage", t_final, t_end),
            _metric("nflt_final", "min", "v_nflt", t_final, t_end),
        ],
        "checks": [
            _lt(sid + "_overshoot", "vbus_peak", _V_BUS_REG * 1.02),
            _lt(sid + "_startup_time", "t_rise_23v", 0.0045),
            _abs(sid + "_vbus_final", "vbus_final", _V_BUS_REG, 0.3),
            _gt(sid + "_nflt_released", "nflt_final", _NFLT_HIGH),
        ],
    }


def _mains_drop(sid):
    t_event = 0.002
    t_end = 0.005
    return {
        "id": sid,
        "mode": "bidirectional",
        "bus_voltage_v": _V_BUS_NOM,
        "battery_voltage_v": _V_BAT_NOM,
        "bus_load_ohm": _R_BUS_NOM,
        "charge_voltage_target_v": _V_BAT_FLOAT,
        "charge_current_limit_a": _I_CHG,
        "initial_inductor_current_a": -5.15,
        "mode_events": [{"time_s": t_event, "value": 2.0}],
        "end_time_s": t_end,
        "params": {"initial_mode_code": 1.0, "init_vcomp_v": 0.72},
        "metrics": [
            _metric("pre_ibat", "mean", "battery_current", 0.0012, 0.0019),
            _metric("vbus_min", "min", "bus_voltage", t_event, t_end),
            _metric("vbus_settle", "settling_time_s", "bus_voltage", t_event, t_end, target = _V_BUS_REG, tolerance = _BUS_TOL),
            _metric("post_vbus", "mean", "bus_voltage", 0.0042, t_end),
            _metric("post_il", "mean", "inductor_current", 0.0042, t_end),
        ],
        "checks": [
            _abs(sid + "_pre_cc", "pre_ibat", -_I_CHG, _CC_TOL),
            _gt(sid + "_droop", "vbus_min", _V_BUS_REG - _DROOP_MAX),
            _lt(sid + "_recovery", "vbus_settle", 0.002),
            _abs(sid + "_post_vbus", "post_vbus", _V_BUS_REG, _BUS_TOL),
            _gt(sid + "_post_il", "post_il", _I_DIS),
        ],
    }


def _mains_return(sid):
    t_event = 0.002
    t_end = 0.005
    return {
        "id": sid,
        "mode": "bidirectional",
        "bus_voltage_v": _V_BUS_NOM + 2.0,
        "battery_voltage_v": _V_BAT_NOM,
        "initial_bus_voltage_v": _V_BUS_REG,
        "bus_load_ohm": _R_BUS_NOM,
        "charge_voltage_target_v": _V_BAT_FLOAT,
        "charge_current_limit_a": _I_CHG,
        "mode_events": [{"time_s": t_event, "value": 1.0}],
        "end_time_s": t_end,
        "params": {"initial_mode_code": 2.0, "initial_mains_present": 0.0, "init_vcomp_v": 1.06},
        "metrics": [
            _metric("pre_il", "mean", "inductor_current", 0.0012, 0.0019),
            _metric("post_ibat", "mean", "battery_current", 0.0042, t_end),
            _metric("vbus_max", "max", "bus_voltage", 0.0, t_end),
            _metric("il_max", "max", "inductor_current", 0.0, t_end),
            _metric("il_min", "min", "inductor_current", 0.0, t_end),
        ],
        "checks": [
            _gt(sid + "_pre_discharge", "pre_il", _I_DIS),
            _abs(sid + "_post_cc", "post_ibat", -_I_CHG, 0.3),
            _lt(sid + "_vbus_surge", "vbus_max", _V_BUS_MAX),
            _lt(sid + "_il_peak", "il_max", 50.0),
            _gt(sid + "_il_neg_ocp", "il_min", -55.0),
        ],
    }


def _load_step_d1(sid):
    t_on = 0.002
    t_off = 0.0035
    t_end = 0.005
    light_ohm = _V_BUS_REG / 2.0
    step_ohm = 1.0 / (1.0 / _R_BUS_NOM - 1.0 / light_ohm)
    return {
        "id": sid,
        "mode": "discharge",
        "battery_voltage_v": _V_BAT_MIN,
        "bus_voltage_v": _V_BUS_NOM,
        "initial_bus_voltage_v": _V_BUS_REG,
        "bus_load_ohm": light_ohm,
        "load_events": [{"time_s": t_on, "value": 1.0}, {"time_s": t_off, "value": 0.0}],
        "end_time_s": t_end,
        "params": {"step_load_ohm": step_ohm, "init_vcomp_v": 0.88},
        "metrics": [
            _metric("vbus_min", "min", "bus_voltage", t_on, t_off),
            _metric("vbus_settle", "settling_time_s", "bus_voltage", t_on, t_off, target = _V_BUS_REG, tolerance = _BUS_TOL),
            _metric("vbus_max_release", "max", "bus_voltage", t_off, t_end),
            _metric("vbus_final", "mean", "bus_voltage", 0.0045, t_end),
        ],
        "checks": [
            _gt(sid + "_droop", "vbus_min", _V_BUS_REG * 0.95),
            _lt(sid + "_settle", "vbus_settle", 0.001),
            _lt(sid + "_release_overshoot", "vbus_max_release", _V_BUS_REG * 1.05),
            _abs(sid + "_recovered", "vbus_final", _V_BUS_REG, _BUS_TOL),
        ],
    }


def _uvlo_hysteresis(sid):
    t_end = 0.008
    t_final = 0.007
    return {
        "id": sid,
        "mode": "discharge",
        "battery_voltage_v": _V_BAT_MIN,
        "bus_voltage_v": _V_BUS_NOM,
        "initial_bus_voltage_v": _V_BUS_REG,
        "bus_load_ohm": _R_BUS_NOM,
        "end_time_s": t_end,
        "params": {
            "init_vcomp_v": 1.12,
            "vbat_pwl_events": [
                [0.0, _V_BAT_MIN],
                [0.001, _V_BAT_MIN],
                [0.0015, 15.5],
                [0.0025, 15.5],
                [0.003, 18.5],
            ],
        },
        "metrics": [
            _metric("t_shutdown", "first_lte_time", "bus_voltage", 0.001, 0.003, value = 12.0),
            _metric("fault_peak", "max", "ic_fault_mask", 0.001, 0.003),
            _metric("vbus_final", "mean", "bus_voltage", t_final, t_end),
        ],
        "checks": [
            _lt(sid + "_cutoff", "t_shutdown", 0.0026),
            _gte(sid + "_uvlo_flag", "fault_peak", 1.0),
            _abs(sid + "_restart", "vbus_final", _V_BUS_REG, 0.5),
        ],
    }


def _peak_ocp(sid):
    t_on = 0.002
    t_end = 0.004
    overload_ohm = 0.4
    return {
        "id": sid,
        "mode": "discharge",
        "battery_voltage_v": _V_BAT_NOM,
        "bus_voltage_v": _V_BUS_NOM,
        "initial_bus_voltage_v": _V_BUS_REG,
        "bus_load_ohm": _R_BUS_NOM,
        "load_events": [{"time_s": t_on, "value": 1.0}],
        "end_time_s": t_end,
        "params": {"step_load_ohm": overload_ohm, "init_vcomp_v": 1.06},
        "metrics": [
            _metric("il_peak", "max", "inductor_current", t_on, t_end),
            _metric("fault_peak", "max", "ic_fault_mask", t_on, t_end),
        ],
        "checks": [
            _between(sid + "_peak_clamped", "il_peak", 45.0, 56.0),
            _gte(sid + "_ocp_flag", "fault_peak", 16.0),
        ],
    }


_S01 = _discharge_corner("S01_discharge_d2_bb_24v", _V_BAT_NOM, 1.06, 2.0, None, None, False)
_S02 = _discharge_corner("S02_discharge_d1_boost_18v", _V_BAT_MIN, 1.12, 3.0, 26.9, 4.8, True)
_S03 = _discharge_corner("S03_discharge_d4_buck_30v", _V_BAT_MAX, 0.95, 1.0, 20.0, 5.1, False)
_S04 = _charge_corner("S04_charge_c5_nom_24v", _V_BUS_NOM, _V_BAT_NOM, 0.72, 2.0, None, False)
_S05 = _charge_corner("S05_charge_c2_low_mains_float", _V_BUS_MIN, _V_BAT_FLOAT, 0.64, 1.0, -7.67, False)
_S06 = _charge_corner("S06_charge_c8_high_mains_low_bat", _V_BUS_MAX, _V_BAT_MIN, 0.7, 3.0, None, True)
_S07 = _cc_cv_handover("S07_cc_cv_float_27p6v", 27.15, _V_BAT_FLOAT, _V_FLOAT_REG, 0.69, 0.1)
_S08 = _cc_cv_handover("S08_cc_cv_boost_28p8v", 28.45, _V_BAT_BOOST, _V_BOOST_REG, 0.685, 0.15)
_S09 = _black_start("S09_black_start_dead_bus")
_S10 = _mains_drop("S10_mains_drop_charge_to_discharge")
_S11 = _mains_return("S11_mains_return_discharge_to_charge")
_S12A = _load_step_d1("S12a_load_step_d1")
_S12B = _uvlo_hysteresis("S12b_uvlo_hysteresis")
_S12C = _peak_ocp("S12c_peak_ocp_50a")


_STAGE_OPEN_LOOP = {
    "id": "ol_ideal_stage",
    "plant_plugin": "sbb_4switch_ideal",
    "afe_plugin": "sbb_ideal_afe",
    "controller_plugin": "open_loop_sbb",
    "stimulus_plugin": "ups_bidirectional",
    "component_profile": "ideal_numeric",
    "solver": {"fixed_time_step": False, "time_step_s": 0.00000005},
}

_STAGE_NONIDEAL = {
    "id": "lm51770_board_nonideal",
    "plant_plugin": "sbb_4switch_lm51770",
    "afe_plugin": "lm51770_board_afe",
    "ic_plugin": "lm51770",
    "controller_plugin": "lm51770_supervisor",
    "stimulus_plugin": "ups_lm51770_stimulus",
    "component_profile": "real_estimate",
}

_OL01 = {
    "id": "OL01_buck_discharge_30v_to_24v",
    "mode": "discharge",
    "battery_voltage_v": 30.0,
    "bus_voltage_v": 24.0,
    "bus_load_ohm": _R_BUS_NOM,
    "initial_duty_buck": 0.8,
    "initial_duty_boost": 0.0,
    "initialize_from_operating_point": True,
    "end_time_s": 0.0015,
    "metrics": [
        _metric("vbus_mean", "mean", "bus_voltage", 0.001, 0.0015),
        _metric("vbus_ripple", "peak_to_peak", "bus_voltage", 0.001, 0.0015),
    ],
    "checks": [
        _abs("OL01_vbus", "vbus_mean", 24.0, 0.6),
        _lt("OL01_vbus_ripple", "vbus_ripple", 0.5),
    ],
}

_OL02 = {
    "id": "OL02_boost_discharge_18v_to_24v",
    "mode": "discharge",
    "battery_voltage_v": 18.0,
    "bus_voltage_v": 24.0,
    "bus_load_ohm": _R_BUS_NOM,
    "initial_duty_buck": 1.0,
    "initial_duty_boost": 0.25,
    "initialize_from_operating_point": True,
    "end_time_s": 0.0015,
    "metrics": [
        _metric("vbus_mean", "mean", "bus_voltage", 0.001, 0.0015),
        _metric("vbus_ripple", "peak_to_peak", "bus_voltage", 0.001, 0.0015),
    ],
    "checks": [
        _abs("OL02_vbus", "vbus_mean", 24.0, 0.8),
        _lt("OL02_vbus_ripple", "vbus_ripple", 0.8),
    ],
}

_NI01 = _discharge_corner("NI01_nonideal_bb_24v", _V_BAT_NOM, 1.06, 2.0, None, None, False)
_NI02 = _discharge_corner("NI02_nonideal_buck_30v", _V_BAT_MAX, 0.95, 1.0, None, None, False)


def _cd_discharge(sid, vbat, vcomp, regime, il_lo, il_hi, ripple_max, with_subharmonic):
    metrics = [
        _metric("vbus_mean", "mean", "bus_voltage", _SS0, _T_SS_END),
        _metric("vbus_ripple", "peak_to_peak", "bus_voltage", _SS0, _T_SS_END),
        _metric("vbat_mean", "mean", "battery_voltage", _SS0, _T_SS_END),
        _metric("ibat_mean", "mean", "battery_current", _SS0, _T_SS_END),
        _metric("il_mean", "mean", "inductor_current", _SS0, _T_SS_END),
        _metric("il_ripple", "peak_to_peak", "inductor_current", _SS0, _T_SS_END),
        _metric("regime", "final", "ic_regime", _SS0, _T_SS_END),
        _metric("nflt_min", "min", "v_nflt", _SS0, _T_SS_END),
    ]
    checks = [
        _abs(sid + "_vbus", "vbus_mean", _V_BUS_REG, _BUS_TOL),
        _lt(sid + "_vbus_ripple", "vbus_ripple", ripple_max),
        _between(sid + "_il_mean", "il_mean", il_lo, il_hi),
        _eq(sid + "_regime", "regime", regime),
        _gt(sid + "_nflt_high", "nflt_min", _NFLT_HIGH),
    ]
    if with_subharmonic:
        metrics.append(_metric("subharmonic_db", "subharmonic_ratio_db", "inductor_current", _SS0, _T_SS_END, value = _F_SW))
        checks.append(_lt(sid + "_no_subharmonic", "subharmonic_db", -30.0))
    return {
        "id": sid,
        "mode": "discharge",
        "battery_voltage_v": vbat,
        "bus_voltage_v": _V_BUS_NOM,
        "initial_bus_voltage_v": _V_BUS_REG,
        "bus_load_ohm": _R_BUS_NOM,
        "end_time_s": _T_SS_END,
        "params": {"init_vcomp_v": vcomp},
        "metrics": metrics,
        "checks": checks,
    }


def _cd_charge(sid, vbus, vbat, vcomp, regime, il_lo, il_hi, nflt_low):
    metrics = [
        _metric("vbus_mean", "mean", "bus_voltage", _SS0, _T_SS_END),
        _metric("vbat_mean", "mean", "battery_voltage", _SS0, _T_SS_END),
        _metric("ibat_mean", "mean", "battery_current", _SS0, _T_SS_END),
        _metric("il_mean", "mean", "inductor_current", _SS0, _T_SS_END),
        _metric("il_ripple", "peak_to_peak", "inductor_current", _SS0, _T_SS_END),
        _metric("regime", "final", "ic_regime", _SS0, _T_SS_END),
        _metric("nflt_max", "max", "v_nflt", _SS0, _T_SS_END),
    ]
    checks = [
        _abs(sid + "_ibat_cc", "ibat_mean", -_I_CHG, _CC_TOL),
        _between(sid + "_il_mean", "il_mean", il_lo, il_hi),
        _eq(sid + "_regime", "regime", regime),
    ]
    if nflt_low:
        checks.append(_lt(sid + "_ovp1_nflt_low", "nflt_max", _NFLT_LOW))
    return {
        "id": sid,
        "mode": "charge",
        "bus_voltage_v": vbus,
        "battery_voltage_v": vbat,
        "charge_voltage_target_v": _V_BAT_FLOAT,
        "charge_current_limit_a": _I_CHG,
        "end_time_s": _T_SS_END,
        "params": {"init_vcomp_v": vcomp},
        "metrics": metrics,
        "checks": checks,
    }


_CD01 = _cd_discharge("CD01_discharge_boost_18v", _V_BAT_MIN, 1.12, 3.0, 26.0, 30.0, 0.25, True)
_CD02 = _cd_discharge("CD02_discharge_bb_24v", _V_BAT_NOM, 1.06, 2.0, 20.0, 24.0, _OVERSHOOT_MAX, False)
_CD03 = _cd_discharge("CD03_discharge_buck_30v", _V_BAT_MAX, 0.95, 1.0, 19.0, 21.5, _OVERSHOOT_MAX, False)
_CD04 = _cd_charge("CD04_charge_cc_nom_24v", _V_BUS_NOM, _V_BAT_NOM, 0.72, 2.0, -6.5, -4.5, False)
_CD05 = _cd_charge("CD05_charge_cc_low_mains_18v", _V_BUS_MIN, _V_BAT_FLOAT, 0.64, 1.0, -9.0, -6.8, False)
_CD06 = _cd_charge("CD06_charge_cc_high_mains_30v", _V_BUS_MAX, _V_BAT_MIN, 0.7, 3.0, -6.0, -4.5, True)
_CD07 = _cc_cv_handover("CD07_charge_cc_cv_float_27p6v", 27.15, _V_BAT_FLOAT, _V_FLOAT_REG, 0.69, 0.1)
_CD08 = _mains_drop("CD08_bidir_mains_drop_chg_to_dis")
_CD09 = _mains_return("CD09_bidir_mains_return_dis_to_chg")
_CD10 = {
    "id": "CD10_bidir_full_chg_dis_chg_cycle",
    "mode": "bidirectional",
    "bus_voltage_v": _V_BUS_NOM,
    "battery_voltage_v": _V_BAT_NOM,
    "bus_load_ohm": _R_BUS_NOM,
    "charge_voltage_target_v": _V_BAT_FLOAT,
    "charge_current_limit_a": _I_CHG,
    "initial_inductor_current_a": -5.15,
    "mode_events": [
        {"time_s": 0.002, "value": 2.0},
        {"time_s": 0.005, "value": 1.0},
    ],
    "end_time_s": 0.008,
    "params": {"initial_mode_code": 1.0, "init_vcomp_v": 0.72},
    "metrics": [
        _metric("chg1_ibat", "mean", "battery_current", 0.0012, 0.0019),
        _metric("dis_vbus_min", "min", "bus_voltage", 0.002, 0.005),
        _metric("dis_vbus_settle", "settling_time_s", "bus_voltage", 0.002, 0.005, target = _V_BUS_REG, tolerance = _BUS_TOL),
        _metric("dis_vbus_mean", "mean", "bus_voltage", 0.0042, 0.0049),
        _metric("dis_il_mean", "mean", "inductor_current", 0.0042, 0.0049),
        _metric("chg2_ibat", "mean", "battery_current", 0.0072, 0.008),
        _metric("vbus_max", "max", "bus_voltage", 0.0, 0.008),
        _metric("il_max", "max", "inductor_current", 0.0, 0.008),
        _metric("il_min", "min", "inductor_current", 0.0, 0.008),
    ],
    "checks": [
        _abs("CD10_chg1_cc", "chg1_ibat", -_I_CHG, _CC_TOL),
        _gt("CD10_dis_droop", "dis_vbus_min", _V_BUS_REG - _DROOP_MAX),
        _lt("CD10_dis_recovery", "dis_vbus_settle", 0.002),
        _abs("CD10_dis_vbus", "dis_vbus_mean", _V_BUS_REG, _BUS_TOL),
        _gt("CD10_dis_il", "dis_il_mean", _I_DIS),
        _abs("CD10_chg2_cc", "chg2_ibat", -_I_CHG, 0.3),
        _lt("CD10_vbus_surge", "vbus_max", _V_BUS_MAX),
        _lt("CD10_il_peak", "il_max", 50.0),
        _gt("CD10_il_neg_ocp", "il_min", -55.0),
    ],
}


def _suite(sid, workers, scenarios, stage = None):
    return {
        "id": sid,
        "max_workers": workers,
        "stage": _STAGE if stage == None else stage,
        "scenarios": scenarios,
    }


SUITES = {
    "open_loop": _suite("open_loop", 2, [_OL01, _OL02], _STAGE_OPEN_LOOP),
    "smoke": _suite("smoke", 1, [_S01]),
    "nonideal_smoke": _suite("nonideal_smoke", 2, [_NI01, _NI02], _STAGE_NONIDEAL),
    "charge_discharge_nonideal": _suite(
        "charge_discharge_nonideal",
        1,
        [_CD01, _CD02, _CD03, _CD04, _CD05, _CD06, _CD07, _CD08, _CD09, _CD10],
        _STAGE_NONIDEAL,
    ),
    "lm51770_core": _suite("lm51770_core", 2, [_S01, _S02, _S07, _S10]),
    "lm51770_full": _suite(
        "lm51770_full",
        2,
        [_S01, _S02, _S03, _S04, _S05, _S06, _S07, _S08, _S09, _S10, _S11, _S12A, _S12B, _S12C],
    ),
}
