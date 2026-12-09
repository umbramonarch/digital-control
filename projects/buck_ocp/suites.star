load("spec.star", "SPEC")

_E = SPEC["electrical"]
_P = SPEC["protection"]
_BOM = SPEC["parameter_metadata"]["component_profiles"]["real_estimate"]

_BASE_LOAD = _E["base_load_ohm"]
_V_NOM = _E["nominal_input_voltage_v"]
_V_MIN = _E["minimum_input_voltage_v"]
_V_MAX = _E["maximum_input_voltage_v"]
_I_LIMIT_PEAK = _BOM["output_inductor"]["acceptance_derated_peak_a"]

_FAULT_A40_OHM = 1.18
_FAULT_50A_OHM = 0.788
_FAULT_B80_OHM = 0.3933
_FAULT_85A_OHM = 0.358
_FAULT_145A_OHM = 0.182
_FAULT_SHORT_OHM = 0.01
_FAULT_SHORT_L_H = 0.000001
_FAULT_130A_OHM = 0.22
_FAULT_50MOHM_OHM = 0.05
_MACRO_PWM_EDGE_STEP_S = 0.000000005


def _m_mean(mid, signal, start_s, end_s):
    return {"id": mid, "type": "mean", "signal": signal, "start_s": start_s, "end_s": end_s}


def _m_min(mid, signal, start_s, end_s):
    return {"id": mid, "type": "min", "signal": signal, "start_s": start_s, "end_s": end_s}


def _m_max(mid, signal, start_s, end_s):
    return {"id": mid, "type": "max", "signal": signal, "start_s": start_s, "end_s": end_s}


def _m_p2p(mid, signal, start_s, end_s):
    return {"id": mid, "type": "peak_to_peak", "signal": signal, "start_s": start_s, "end_s": end_s}


def _m_final(mid, signal, start_s, end_s):
    return {"id": mid, "type": "final", "signal": signal, "start_s": start_s, "end_s": end_s}


def _m_dur_eq(mid, signal, start_s, end_s, value):
    return {"id": mid, "type": "duration_eq", "signal": signal, "start_s": start_s, "end_s": end_s, "value": value}


def _m_tcount(mid, signal, value):
    return {"id": mid, "type": "transition_count", "signal": signal, "value": value}


def _m_settle(mid, signal, start_s, end_s, target, tol):
    return {
        "id": mid,
        "type": "settling_time_s",
        "signal": signal,
        "start_s": start_s,
        "end_s": end_s,
        "target": target,
        "tolerance": tol,
    }


def _c_eq(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "eq", "value": value}


def _c_lt(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "lt", "value": value}


def _c_lte(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "lte", "value": value}


def _c_gte(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "gte", "value": value}


def _c_between(cid, metric, lo, hi):
    return {"id": cid, "metric": metric, "op": "between", "min": lo, "max": hi}


def _c_abs_lte(cid, metric, target, tol):
    return {"id": cid, "metric": metric, "op": "abs_lte", "target": target, "tolerance": tol}


def _fault_scenario_cfg(fault_kind):
    if fault_kind == "normal":
        return {"r": None, "l": None, "solver": {}}
    if fault_kind == "a40":
        return {"r": _FAULT_A40_OHM, "l": None, "solver": {}}
    if fault_kind == "b80":
        return {"r": _FAULT_B80_OHM, "l": None, "solver": {}}
    if fault_kind == "short":
        return {"r": _FAULT_SHORT_OHM, "l": _FAULT_SHORT_L_H, "solver": {}}
    fail("unknown fault_kind: " + fault_kind)


def _final_scenario(vin, fault_kind):
    vin_tag = str(int(vin)) + "v"
    sid = fault_kind + "_" + vin_tag
    tdet = _P["detection_window_s"]
    t1 = _P["phase_one_duration_s"]
    t2 = _P["phase_two_duration_s"]
    t3 = _P["phase_three_duration_s"]
    i1 = _P["phase_one_current_a"]
    i2 = _P["phase_two_current_a"]
    i3 = _P["phase_three_current_a"]
    t_fault = 0.005

    if fault_kind == "normal":
        end_t = 0.06
        return {
            "id": sid,
            "input_voltage_v": vin,
            "base_load_ohm": _BASE_LOAD,
            "initial_duty": 1.0,
            "initialize_from_duty": True,
            "end_time_s": end_t,
            "fault_events": [],
            "metrics": [
                _m_mean("mean_vout", "measured_output_voltage", end_t - 0.02, end_t),
                _m_max("max_state", "state", 0.0, end_t),
                _m_final("final_state", "state", end_t - 0.01, end_t),
            ],
            "checks": [
                _c_abs_lte("pass_through_voltage", "mean_vout", vin, 0.5),
                _c_eq("normal_never_trips", "max_state", 0.0),
                _c_eq("normal_remains_pass", "final_state", 0.0),
            ],
        }

    cfg = _fault_scenario_cfg(fault_kind)
    end_t = t_fault + t1 + t2 + t3 + 0.01
    det_tol = tdet * 0.5
    dur_tol = 0.0001
    common_metrics = [
        _m_final("final_state", "state", end_t - 0.01, end_t),
        _m_max("max_current", "inductor_current", 0.0, end_t),
        _m_dur_eq("state1_duration", "state", t_fault - 0.001, end_t, 1.0),
        _m_dur_eq("phase1_duration", "phase", t_fault - 0.001, end_t, 1.0),
        _m_dur_eq("phase2_duration", "phase", t_fault - 0.001, end_t, 2.0),
        _m_dur_eq("phase3_duration", "phase", t_fault - 0.001, end_t, 3.0),
    ]
    common_checks = [
        _c_eq("reaches_latch_off", "final_state", 4.0),
        _c_between("fault_current_bounded", "max_current", 0.0, _I_LIMIT_PEAK),
        _c_between("phase3_duration", "phase3_duration", t3 - dur_tol, t3 + dur_tol),
    ]

    if fault_kind == "a40":
        p3_start = t_fault + 0.0005
        p3_end = t_fault + t3
        metrics = common_metrics + [
            _m_mean("mean_phase3", "measured_current", t_fault + 0.115, p3_end - 0.005),
            _m_min("min_phase3", "measured_current", p3_start, p3_end),
            _m_settle("settling_phase3", "measured_current", p3_start, p3_end, i3, i3 * 0.05),
        ]
        checks = common_checks + [
            _c_abs_lte("phase3_current", "mean_phase3", i3, i3 * 0.05),
            _c_gte("phase3_undershoot", "min_phase3", 18.0),
            _c_lte("phase3_settling", "settling_phase3", 0.008),
            _c_between("classification_duration", "state1_duration", tdet - det_tol, tdet + det_tol),
            _c_between("phase1_detection_duration", "phase1_duration", tdet - det_tol, tdet + det_tol),
            _c_between("phase2_skipped", "phase2_duration", -0.00001, tdet),
        ]
    elif fault_kind == "b80":
        p2_start = t_fault + 0.0005
        p2_end = t_fault + t2
        p3_start = t_fault + t2 + 0.0005
        p3_end = t_fault + t2 + t3
        metrics = common_metrics + [
            _m_mean("mean_phase2", "measured_current", t_fault + 0.005, p2_end - 0.005),
            _m_settle("settling_phase2", "measured_current", p2_start, p2_end, i2, i2 * 0.05),
            _m_mean("mean_phase3", "measured_current", t_fault + t2 + 0.085, p3_end - 0.035),
            _m_min("min_phase3", "measured_current", p3_start, p3_end),
            _m_settle("settling_phase3", "measured_current", p3_start, p3_end, i3, i3 * 0.05),
        ]
        checks = common_checks + [
            _c_abs_lte("phase3_current", "mean_phase3", i3, i3 * 0.05),
            _c_gte("phase3_undershoot", "min_phase3", 14.0),
            _c_lte("phase3_settling", "settling_phase3", 0.006),
            _c_between("classification_duration", "state1_duration", tdet - det_tol, tdet + det_tol),
            _c_between("phase1_detection_duration", "phase1_duration", tdet - det_tol, tdet + det_tol),
            _c_between("phase2_duration", "phase2_duration", t2 - dur_tol, t2 + dur_tol),
            _c_abs_lte("phase2_current", "mean_phase2", i2, i2 * 0.05),
            _c_lte("phase2_settling", "settling_phase2", 0.006),
        ]
    else:
        p1_start = t_fault + 0.0005
        p1_end = t_fault + t1
        p2_start = p1_end + 0.0005
        p2_end = p1_end + t2
        p3_start = p2_end + 0.0005
        p3_end = p2_end + t3
        metrics = common_metrics + [
            _m_mean("mean_phase1", "measured_current", t_fault + 0.005, p1_end - 0.002),
            _m_min("min_phase1", "measured_current", p1_start, p1_end),
            _m_settle("settling_phase1", "measured_current", p1_start, p1_end, i1, i1 * 0.05),
            _m_mean("mean_phase2", "measured_current", p1_end + 0.005, p2_end - 0.005),
            _m_min("min_phase2", "measured_current", p2_start, p2_end),
            _m_settle("settling_phase2", "measured_current", p2_start, p2_end, i2, i2 * 0.05),
            _m_mean("mean_phase3", "measured_current", p2_end + 0.07, p3_end - 0.05),
            _m_min("min_phase3", "measured_current", p3_start, p3_end),
            _m_settle("settling_phase3", "measured_current", p3_start, p3_end, i3, i3 * 0.05),
        ]
        checks = common_checks + [
            _c_between("phase1_duration", "phase1_duration", t1 - dur_tol, t1 + dur_tol),
            _c_between("phase2_duration", "phase2_duration", t2 - dur_tol, t2 + dur_tol),
            _c_abs_lte("phase1_current", "mean_phase1", i1, i1 * 0.05),
            _c_gte("phase1_undershoot", "min_phase1", 80.0),
            _c_lte("phase1_settling", "settling_phase1", 0.0025),
            _c_abs_lte("phase2_current", "mean_phase2", i2, i2 * 0.05),
            _c_gte("phase2_undershoot", "min_phase2", 38.0),
            _c_lte("phase2_settling", "settling_phase2", 0.0025),
            _c_abs_lte("phase3_current", "mean_phase3", i3, i3 * 0.05),
            _c_gte("phase3_undershoot", "min_phase3", 13.0),
            _c_lte("phase3_settling", "settling_phase3", 0.0025),
        ]

    scenario = {
        "id": sid,
        "input_voltage_v": vin,
        "base_load_ohm": _BASE_LOAD,
        "initial_duty": 1.0,
        "initialize_from_duty": True,
        "end_time_s": end_t,
        "fault_resistance_ohm": cfg["r"],
        "fault_events": [{"time_s": t_fault, "value": 1.0}],
        "metrics": metrics,
        "checks": checks,
    }
    if cfg["l"] != None:
        scenario["fault_inductance_h"] = cfg["l"]
    if cfg["solver"]:
        scenario["solver"] = cfg["solver"]
    return scenario


def _class_one_scenario(sid, fault_r, fault_l):
    i1 = _P["phase_one_current_a"]
    scenario = {
        "id": sid,
        "input_voltage_v": _V_NOM,
        "base_load_ohm": _BASE_LOAD,
        "initial_duty": 1.0,
        "initialize_from_duty": True,
        "end_time_s": 0.01,
        "fault_resistance_ohm": fault_r,
        "fault_events": [{"time_s": 0.002, "value": 1.0}],
        "solver": {"time_step_s": 0.000000025},
        "metrics": [
            _m_final("final_state", "state", 0.009, 0.01),
            _m_mean("mean_phase_one_current", "measured_current", 0.005, 0.01),
            _m_max("max_current", "inductor_current", 0.0, 0.01),
        ],
        "checks": [
            _c_eq("class_one_final_state", "final_state", 1.0),
            _c_between("phase_one_current_near_reference", "mean_phase_one_current", i1 * 0.95, i1 * 1.05),
            _c_lt("hardware_peak_bounded", "max_current", _I_LIMIT_PEAK),
        ],
    }
    if fault_l != None:
        scenario["fault_inductance_h"] = fault_l
    return scenario


def _stress_scenario(sid, fault_r, fault_l):
    end_t = 0.005
    t0 = 0.0001
    sw_v_lim = _BOM["switch"]["acceptance_derated_voltage_v"]
    sw_i_lim = _BOM["switch"]["continuous_current_at_case_100c_a"]
    diode_v_lim = _BOM["freewheeling_diode"]["acceptance_derated_voltage_v"]
    diode_i_lim = _BOM["freewheeling_diode"]["module_average_current_a"]
    clamp_v_lim = _BOM["output_reverse_clamp"]["acceptance_derated_voltage_v"]
    clamp_i_lim = _BOM["output_reverse_clamp"]["single_pulse_current_per_diode_a"]
    cap_v_min = _BOM["output_capacitor"]["acceptance_min_voltage_v"]
    cap_v_max = _BOM["output_capacitor"]["acceptance_max_surge_v"]
    sw_node_min = _BOM["layout_limits"]["min_switch_node_voltage_v"]
    out_node_min = _BOM["layout_limits"]["min_output_terminal_voltage_v"]

    scenario = {
        "id": sid,
        "input_voltage_v": _V_MAX,
        "base_load_ohm": _BASE_LOAD,
        "initial_duty": 1.0,
        "initialize_from_duty": True,
        "end_time_s": end_t,
        "fault_resistance_ohm": fault_r,
        "fault_events": [{"time_s": 0.001, "value": 1.0}],
        "metrics": [
            _m_max("max_switch_voltage", "switch_voltage", t0, end_t),
            _m_max("max_switch_current", "switch_current", t0, end_t),
            _m_min("min_switch_current", "switch_current", t0, end_t),
            _m_max("max_diode_current", "diode_current", t0, end_t),
            _m_max("max_inductor_current", "inductor_current", t0, end_t),
            _m_min("min_inductor_current", "inductor_current", t0, end_t),
            _m_max("max_diode_reverse_voltage", "diode_cathode_voltage", t0, end_t),
            _m_min("min_switch_node_voltage", "switch_node_voltage", t0, end_t),
            _m_min("min_output_node_voltage", "output_node_voltage", t0, end_t),
            _m_max("max_output_node_voltage", "output_node_voltage", t0, end_t),
            _m_min("min_output_capacitor_voltage", "output_voltage", t0, end_t),
            _m_max("max_output_capacitor_voltage", "output_voltage", t0, end_t),
            _m_max("max_fault_current", "fault_current", t0, end_t),
            _m_max("max_output_clamp_current", "output_clamp_current", 0.0, end_t),
        ],
        "checks": [
            _c_lte("mosfet_voltage_derated_margin", "max_switch_voltage", sw_v_lim),
            _c_lte("mosfet_conservative_forward_current_screen", "max_switch_current", sw_i_lim),
            _c_gte("mosfet_conservative_reverse_current_screen", "min_switch_current", -sw_i_lim),
            _c_lte("diode_conservative_forward_current_screen", "max_diode_current", diode_i_lim),
            _c_lte("inductor_derated_positive_bias_limit", "max_inductor_current", _I_LIMIT_PEAK),
            _c_gte("inductor_derated_negative_bias_limit", "min_inductor_current", -_I_LIMIT_PEAK),
            _c_lte("diode_reverse_voltage_derated_margin", "max_diode_reverse_voltage", diode_v_lim),
            _c_gte("design_switch_node_negative_ring_limit", "min_switch_node_voltage", sw_node_min),
            _c_gte("design_output_terminal_reverse_limit", "min_output_node_voltage", out_node_min),
            _c_gte("output_capacitor_reverse_limit_unverified", "min_output_capacitor_voltage", cap_v_min),
            _c_lte("output_capacitor_surge_limit_unverified", "max_output_capacitor_voltage", cap_v_max),
            _c_lte("output_clamp_reverse_voltage_derated_margin", "max_output_node_voltage", clamp_v_lim),
            _c_lte("output_clamp_single_pulse_peak_screen", "max_output_clamp_current", clamp_i_lim),
        ],
    }
    if fault_l != None:
        scenario["fault_inductance_h"] = fault_l
    return scenario


def _stress_detailed_scenario(sid, fault_r, fault_l):
    end_t = 0.003
    t0 = 0.0001
    sw_v_lim = _BOM["switch"]["acceptance_derated_voltage_v"]
    sw_i_lim = _BOM["switch"]["continuous_current_at_case_100c_a"]
    diode_v_lim = _BOM["freewheeling_diode"]["acceptance_derated_voltage_v"]
    diode_i_lim = _BOM["freewheeling_diode"]["module_average_current_a"]
    clamp_v_lim = _BOM["output_reverse_clamp"]["acceptance_derated_voltage_v"]
    clamp_i_lim = _BOM["output_reverse_clamp"]["single_pulse_current_per_diode_a"]
    cap_v_min = _BOM["output_capacitor"]["acceptance_min_voltage_v"]
    cap_v_max = _BOM["output_capacitor"]["acceptance_max_surge_v"]
    sw_node_min = _BOM["layout_limits"]["min_switch_node_voltage_v"]
    out_node_min = _BOM["layout_limits"]["min_output_terminal_voltage_v"]

    scenario = {
        "id": sid,
        "input_voltage_v": _V_MAX,
        "base_load_ohm": _BASE_LOAD,
        "initial_duty": 1.0,
        "initialize_from_duty": True,
        "end_time_s": end_t,
        "fault_resistance_ohm": fault_r,
        "fault_events": [{"time_s": 0.001, "value": 1.0}],
        "metrics": [
            _m_max("max_switch_voltage", "switch_voltage", t0, end_t),
            _m_max("max_switch_current", "switch_current", t0, end_t),
            _m_min("min_switch_current", "switch_current", t0, end_t),
            _m_max("max_diode_current", "diode_current", t0, end_t),
            _m_min("min_diode_current", "diode_current", t0, end_t),
            _m_max("max_inductor_current", "inductor_current", t0, end_t),
            _m_min("min_inductor_current", "inductor_current", t0, end_t),
            _m_max("max_diode_reverse_voltage", "diode_cathode_voltage", t0, end_t),
            _m_min("min_switch_node_voltage", "switch_node_voltage", t0, end_t),
            _m_min("min_output_node_voltage", "output_node_voltage", t0, end_t),
            _m_max("max_output_node_voltage", "output_node_voltage", t0, end_t),
            _m_min("min_output_capacitor_voltage", "output_voltage", t0, end_t),
            _m_max("max_output_capacitor_voltage", "output_voltage", t0, end_t),
            _m_max("max_fault_current", "fault_current", t0, end_t),
            _m_max("max_output_clamp_current", "output_clamp_current", 0.0, end_t),
        ],
        "checks": [
            _c_lte("mosfet_voltage_derated_margin", "max_switch_voltage", sw_v_lim),
            _c_lte("mosfet_conservative_forward_current_screen", "max_switch_current", sw_i_lim),
            _c_gte("mosfet_conservative_reverse_current_screen", "min_switch_current", -sw_i_lim),
            _c_lte("diode_conservative_forward_current_screen", "max_diode_current", diode_i_lim),
            _c_lte("inductor_derated_positive_bias_limit", "max_inductor_current", _I_LIMIT_PEAK),
            _c_gte("inductor_derated_negative_bias_limit", "min_inductor_current", -_I_LIMIT_PEAK),
            _c_lte("diode_reverse_voltage_derated_margin", "max_diode_reverse_voltage", diode_v_lim),
            _c_gte("design_switch_node_negative_ring_limit", "min_switch_node_voltage", sw_node_min),
            _c_gte("design_output_terminal_reverse_limit", "min_output_node_voltage", out_node_min),
            _c_gte("output_capacitor_reverse_limit_unverified", "min_output_capacitor_voltage", cap_v_min),
            _c_lte("output_capacitor_surge_limit_unverified", "max_output_capacitor_voltage", cap_v_max),
            _c_lte("output_clamp_reverse_voltage_derated_margin", "max_output_node_voltage", clamp_v_lim),
            _c_lte("output_clamp_single_pulse_peak_screen", "max_output_clamp_current", clamp_i_lim),
        ],
    }
    if fault_l != None:
        scenario["fault_inductance_h"] = fault_l
    return scenario


def _stress_detailed_schottky_scenario(sid, fault_r, fault_l):
    scenario = _stress_detailed_scenario(sid, fault_r, fault_l)
    scenario["solver"] = {"time_step_s": 0.000000005}
    scenario["system_overrides"] = {
        "component_profiles": {
            "real_detailed": {
                "diode_model_type": "detailed_diode",
            },
        },
    }
    return scenario


def _fault_timing_scenarios():
    offsets = [
        ("m1us", -0.000001),
        ("0us", 0.0),
        ("1us", 0.000001),
        ("3us", 0.000003),
        ("7us", 0.000007),
        ("13us", 0.000013),
        ("29us", 0.000029),
        ("49us", 0.000049),
    ]
    tdet = _P["detection_window_s"]
    t1 = _P["phase_one_duration_s"]
    i1 = _P["phase_one_current_a"]
    i2 = _P["phase_two_current_a"]
    i3 = _P["phase_three_current_a"]
    out = []
    for tag, dt in offsets:
        tf = 0.002 + dt
        out.append({
            "id": "a40_offset_" + tag,
            "input_voltage_v": _V_NOM,
            "base_load_ohm": _BASE_LOAD,
            "initial_duty": 1.0,
            "initialize_from_duty": True,
            "end_time_s": 0.02,
            "fault_resistance_ohm": _FAULT_A40_OHM,
            "fault_events": [{"time_s": tf, "value": 1.0}],
            "metrics": [
                _m_final("final_state", "state", 0.019, 0.02),
                _m_dur_eq("phase1_duration", "phase", 0.001, 0.02, 1.0),
                _m_mean("mean_phase3", "measured_current", 0.01, 0.019),
            ],
            "checks": [
                _c_eq("expected_class_final_state", "final_state", 3.0),
                _c_between("classification_detection_duration", "phase1_duration", tdet * 0.5, tdet * 1.5),
                _c_abs_lte("phase3_current", "mean_phase3", i3, i3 * 0.05),
            ],
        })
        out.append({
            "id": "b80_offset_" + tag,
            "input_voltage_v": _V_NOM,
            "base_load_ohm": _BASE_LOAD,
            "initial_duty": 1.0,
            "initialize_from_duty": True,
            "end_time_s": 0.02,
            "fault_resistance_ohm": _FAULT_B80_OHM,
            "fault_events": [{"time_s": tf, "value": 1.0}],
            "metrics": [
                _m_final("final_state", "state", 0.019, 0.02),
                _m_dur_eq("phase1_duration", "phase", 0.001, 0.02, 1.0),
                _m_mean("mean_phase2", "measured_current", 0.01, 0.019),
            ],
            "checks": [
                _c_eq("expected_class_final_state", "final_state", 2.0),
                _c_between("classification_detection_duration", "phase1_duration", tdet * 0.5, tdet * 1.5),
                _c_abs_lte("phase2_current", "mean_phase2", i2, i2 * 0.05),
            ],
        })
        out.append({
            "id": "short_offset_" + tag,
            "input_voltage_v": _V_NOM,
            "base_load_ohm": _BASE_LOAD,
            "initial_duty": 1.0,
            "initialize_from_duty": True,
            "end_time_s": 0.02,
            "fault_resistance_ohm": _FAULT_SHORT_OHM,
            "fault_inductance_h": _FAULT_SHORT_L_H,
            "fault_events": [{"time_s": tf, "value": 1.0}],
            "solver": {"time_step_s": 0.000000025},
            "metrics": [
                _m_final("final_state", "state", 0.019, 0.02),
                _m_dur_eq("phase1_duration", "phase", 0.001, 0.02, 1.0),
                _m_mean("mean_phase1", "measured_current", 0.006, 0.016),
            ],
            "checks": [
                _c_eq("expected_class_final_state", "final_state", 2.0),
                _c_between("phase1_duration", "phase1_duration", t1 - 0.0001, t1 + 0.0001),
                _c_abs_lte("phase1_current", "mean_phase1", i1, i1 * 0.05),
            ],
        })
    return out


def _sensitivity_scenario(sid, profile_overrides, with_clamp):
    end_t = 0.002
    metrics = [
        _m_max("max_switch_voltage", "switch_voltage", 0.0, end_t),
        _m_min("min_switch_node_voltage", "switch_node_voltage", 0.0, end_t),
        _m_max("max_switch_node_voltage", "switch_node_voltage", 0.0, end_t),
        _m_max("max_inductor_current", "inductor_current", 0.0, end_t),
        _m_max("max_diode_current", "diode_current", 0.0, end_t),
        _m_max("max_switch_current", "switch_current", 0.0, end_t),
        _m_min("min_output_node_voltage", "output_node_voltage", 0.0, end_t),
        _m_max("max_output_node_voltage", "output_node_voltage", 0.0, end_t),
        _m_max("max_diode_cathode_voltage", "diode_cathode_voltage", 0.0, end_t),
        _m_min("min_diode_cathode_voltage", "diode_cathode_voltage", 0.0, end_t),
        _m_min("min_output_capacitor_voltage", "output_voltage", 0.0, end_t),
        _m_max("max_fault_current", "fault_current", 0.0, end_t),
        _m_max("max_output_capacitor_current", "output_capacitor_current", 0.0, end_t),
        _m_min("min_output_capacitor_current", "output_capacitor_current", 0.0, end_t),
    ]
    if with_clamp:
        metrics.append(_m_max("max_output_clamp_current", "output_clamp_current", 0.0, end_t))
    scenario = {
        "id": sid,
        "input_voltage_v": _V_MAX,
        "base_load_ohm": _BASE_LOAD,
        "initial_duty": 1.0,
        "initialize_from_duty": True,
        "end_time_s": end_t,
        "fault_resistance_ohm": _FAULT_SHORT_OHM,
        "fault_inductance_h": _FAULT_SHORT_L_H,
        "fault_events": [{"time_s": 0.001, "value": 1.0}],
        "metrics": metrics,
        "checks": [
            _c_lte("mosfet_voltage_derated_margin", "max_switch_voltage", _BOM["switch"]["acceptance_derated_voltage_v"]),
            _c_lte("inductor_peak_bounded", "max_inductor_current", _I_LIMIT_PEAK),
        ],
    }
    if profile_overrides:
        scenario["system_overrides"] = {"component_profiles": {"real_estimate": profile_overrides}}
    return scenario


def _sensitivity_scenarios():
    cases = [
        ("baseline", {}, True),
        ("no_snubber", {"include_snubbers": False}, True),
        ("snubber_r047", {"snubber_resistance_ohm": 0.47}, True),
        ("snubber_r22", {"snubber_resistance_ohm": 2.2}, True),
        ("snubber_c22n", {"snubber_capacitance_f": 0.0000000022}, True),
        ("snubber_c10n", {"snubber_capacitance_f": 0.00000001}, True),
        ("diode_l25n", {"diode_series_inductance_h": 0.0000000025}, True),
        ("diode_l10n", {"diode_series_inductance_h": 0.00000001}, True),
        ("coss_energy_equiv", {"include_switch_output_capacitance": True, "switch_output_capacitance_f": 0.0000000034}, True),
        ("no_clamp", {"include_output_reverse_clamp": False}, False),
        ("combined_sn_c68", {"snubber_capacitance_f": 0.0000000068, "include_switch_output_capacitance": True, "switch_output_capacitance_f": 0.0000000034}, True),
    ]
    return [_sensitivity_scenario(cid, ov, clamp) for cid, ov, clamp in cases]


def _opt_suite(suite_id, stage_id, profile):
    i1 = _P["phase_one_current_a"]
    i2 = _P["phase_two_current_a"]
    i3 = _P["phase_three_current_a"]
    return {
        "id": suite_id,
        "kind": "optimization",
        "max_workers": 3,
        "signal_keys": ["measured_current"],
        "stage": {
            "id": stage_id,
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "component_profile": profile,
            "solver": {"time_step_s": 0.000000025},
        },
        "system_overrides": {
            "protection": {
                "phase_one_duration_s": 0.006,
                "phase_two_duration_s": 0.007,
                "phase_three_duration_s": 0.01,
            },
        },
        "optimization": {
            "failed_cost": 1000.0,
            "parameters": [
                {"path": "control.tuning.proportional_gain", "values": [0.0012, 0.0014, 0.0016]},
                {"path": "control.tuning.integral_gain", "values": [4.0, 5.0, 6.0, 8.0]},
            ],
        },
        "scenarios": [
            {
                "id": "opt_short_3phase_24v",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.025,
                "fault_resistance_ohm": _FAULT_SHORT_OHM,
                "fault_inductance_h": _FAULT_SHORT_L_H,
                "fault_events": [{"time_s": 0.002, "value": 1.0}],
                "solver": {"time_step_s": 0.000000025},
                "metrics": [
                    _m_mean("mean_p1", "measured_current", 0.004, 0.008),
                    _m_min("min_p1", "measured_current", 0.0022, 0.008),
                    _m_p2p("ripple_p1", "measured_current", 0.004, 0.008),
                    _m_mean("mean_p2", "measured_current", 0.010, 0.015),
                    _m_min("min_p2", "measured_current", 0.0082, 0.015),
                    _m_p2p("ripple_p2", "measured_current", 0.010, 0.015),
                    _m_mean("mean_p3", "measured_current", 0.018, 0.0245),
                    _m_min("min_p3", "measured_current", 0.0152, 0.0245),
                    _m_p2p("ripple_p3", "measured_current", 0.018, 0.0245),
                ],
                "cost_terms": [
                    {"metric": "mean_p1", "target": i1, "scale": i1, "weight": 5.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "min_p1", "target": i1, "scale": i1, "weight": 2.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "ripple_p1", "target": 0.0, "scale": i1, "weight": 3.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "mean_p2", "target": i2, "scale": i2, "weight": 5.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "min_p2", "target": i2, "scale": i2, "weight": 3.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "ripple_p2", "target": 0.0, "scale": i2, "weight": 3.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "mean_p3", "target": i3, "scale": i3, "weight": 5.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "min_p3", "target": i3, "scale": i3, "weight": 3.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "ripple_p3", "target": 0.0, "scale": i3, "weight": 3.0, "power": 2.0, "missing_cost": 100.0},
                ],
            },
            {
                "id": "opt_overload80_24v",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.02,
                "fault_resistance_ohm": _FAULT_B80_OHM,
                "fault_events": [{"time_s": 0.002, "value": 1.0}],
                "metrics": [
                    _m_mean("mean_feedback", "measured_current", 0.005, 0.0085),
                    _m_p2p("ripple_feedback", "measured_current", 0.005, 0.0085),
                    _m_min("min_p3", "measured_current", 0.0115, 0.0195),
                    _m_mean("mean_p3", "measured_current", 0.014, 0.0195),
                ],
                "cost_terms": [
                    {"metric": "mean_feedback", "target": i2, "scale": i2, "weight": 4.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "ripple_feedback", "target": 0.0, "scale": i2, "weight": 2.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "mean_p3", "target": i3, "scale": i3, "weight": 4.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "min_p3", "target": i3, "scale": i3, "weight": 2.0, "power": 2.0, "missing_cost": 100.0},
                ],
            },
            {
                "id": "opt_overload40_24v",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.02,
                "fault_resistance_ohm": _FAULT_A40_OHM,
                "fault_events": [{"time_s": 0.002, "value": 1.0}],
                "metrics": [
                    _m_mean("mean_feedback", "measured_current", 0.008, 0.012),
                    _m_final("final_feedback", "measured_current", 0.011, 0.012),
                    _m_p2p("ripple_feedback", "measured_current", 0.008, 0.012),
                ],
                "cost_terms": [
                    {"metric": "mean_feedback", "target": i3, "scale": i3, "weight": 5.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "final_feedback", "target": i3, "scale": i3, "weight": 4.0, "power": 2.0, "missing_cost": 100.0},
                    {"metric": "ripple_feedback", "target": 0.0, "scale": i3, "weight": 4.0, "power": 2.0, "missing_cost": 100.0},
                ],
            },
        ],
    }


_FINAL_VOLTAGES = [_V_MIN, _V_NOM, _V_MAX]
_FINAL_FAULTS = ["normal", "a40", "b80", "short"]

_PROD_OFF = _P["recovery_off_duration_s"]
_PROD_END = _PROD_OFF + _P["phase_one_duration_s"] + _P["phase_two_duration_s"] + _P["phase_three_duration_s"] + 0.085

SUITES = {
    "open_loop": {
        "id": "open_loop",
        "max_workers": 2,
        "stage": {
            "id": "ideal_open_loop",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "open_loop_buck",
            "stimulus_plugin": "fault_load",
            "component_profile": "ideal_numeric",
            "include_power_diagnostics": True,
        },
        "scenarios": [
            {
                "id": "pass_through_24v",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.005,
                "metrics": [
                    _m_mean("mean_inductor_current_final", "inductor_current", 0.0045, 0.005),
                    _m_mean("mean_output_voltage_final", "output_voltage", 0.0045, 0.005),
                ],
                "checks": [
                    _c_between("pass_through_current", "mean_inductor_current_final", 19.9, 20.8),
                    _c_between("pass_through_voltage", "mean_output_voltage_final", 23.5, 24.1),
                ],
            },
            {
                "id": "half_duty_24v",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 0.5,
                "initialize_from_duty": True,
                "end_time_s": 0.005,
                "metrics": [
                    _m_mean("mean_inductor_current_final", "inductor_current", 0.0045, 0.005),
                    _m_mean("mean_output_voltage_final", "output_voltage", 0.0045, 0.005),
                    _m_p2p("inductor_current_ripple", "inductor_current", 0.0045, 0.005),
                ],
                "checks": [
                    _c_between("half_duty_current", "mean_inductor_current_final", 9.0, 11.4),
                    _c_between("half_duty_voltage", "mean_output_voltage_final", 10.5, 13.5),
                    {"id": "half_duty_ripple_present", "metric": "inductor_current_ripple", "op": "gt", "value": 1.0},
                ],
            },
            {
                "id": "overload_40a_open_loop",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.005,
                "fault_resistance_ohm": _FAULT_A40_OHM,
                "fault_events": [{"time_s": 0.002, "value": 1.0}],
                "metrics": [
                    _m_mean("mean_inductor_current_final", "inductor_current", 0.0045, 0.005),
                    _m_mean("mean_fault_current_final", "fault_current", 0.0045, 0.005),
                ],
                "checks": [
                    _c_between("overload_total_current", "mean_inductor_current_final", 35.0, 45.0),
                    _c_between("overload_branch_current", "mean_fault_current_final", 16.0, 23.0),
                ],
            },
        ],
    },
    "smoke": {
        "id": "smoke",
        "max_workers": 2,
        "stage": {
            "id": "c_sil_smoke",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "ideal_numeric",
            "solver": {"time_step_s": 0.0000001},
        },
        "scenarios": [
            {
                "id": "normal_20a_closed",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.02,
                "metrics": [
                    _m_final("final_state", "state", 0.019, 0.02),
                    _m_max("max_state", "state", 0.0, 0.02),
                ],
                "checks": [
                    _c_eq("normal_remains_normal", "final_state", 0.0),
                    _c_eq("normal_never_trips", "max_state", 0.0),
                ],
            },
            {
                "id": "short_24v_smoke",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.02,
                "fault_resistance_ohm": _FAULT_SHORT_OHM,
                "fault_inductance_h": _FAULT_SHORT_L_H,
                "fault_events": [{"time_s": 0.002, "value": 1.0}],
                "solver": {"time_step_s": 0.000000025},
                "metrics": [
                    _m_final("final_state", "state", 0.019, 0.02),
                    _m_max("max_state", "state", 0.0, 0.02),
                    _m_mean("mean_phase1", "measured_current", 0.006, 0.016),
                    _m_max("max_current", "inductor_current", 0.0, 0.02),
                ],
                "checks": [
                    _c_gte("short_trips", "max_state", 1.0),
                    _c_eq("short_enters_phase_two", "final_state", 2.0),
                    _c_between("phase_one_current_near_reference", "mean_phase1", _P["phase_one_current_a"] * 0.95, _P["phase_one_current_a"] * 1.05),
                    _c_lt("hardware_peak_bounded", "max_current", _I_LIMIT_PEAK),
                ],
            },
        ],
    },
    "classification": {
        "id": "classification",
        "max_workers": 3,
        "stage": {
            "id": "nonideal_classification",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "real_estimate",
            "solver": {"time_step_s": 0.0000001},
        },
        "scenarios": [
            {
                "id": "overload_40a_class",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.02,
                "fault_resistance_ohm": _FAULT_A40_OHM,
                "fault_events": [{"time_s": 0.002, "value": 1.0}],
                "metrics": [
                    _m_final("final_state", "state", 0.019, 0.02),
                    _m_max("classification_value", "phase", 0.002, 0.02),
                ],
                "checks": [_c_eq("class_three_final_state", "final_state", 3.0)],
            },
            {
                "id": "overload_80a_class",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.02,
                "fault_resistance_ohm": _FAULT_B80_OHM,
                "fault_events": [{"time_s": 0.002, "value": 1.0}],
                "metrics": [
                    _m_final("final_state", "state", 0.019, 0.02),
                    _m_mean("mean_phase_two_current", "measured_current", 0.01, 0.02),
                ],
                "checks": [
                    _c_eq("class_two_final_state", "final_state", 2.0),
                    _c_between("phase_two_current_near_reference", "mean_phase_two_current", _P["phase_two_current_a"] * 0.95, _P["phase_two_current_a"] * 1.05),
                ],
            },
            _class_one_scenario("short_circuit_class", _FAULT_SHORT_OHM, _FAULT_SHORT_L_H),
            _class_one_scenario("heavy_overload_130a_class", _FAULT_130A_OHM, None),
            _class_one_scenario("soft_short_50mohm_class", _FAULT_50MOHM_OHM, None),
            _class_one_scenario("dead_short_zero_inductance_class", _FAULT_SHORT_OHM, None),
        ],
    },
    "stress": {
        "id": "stress",
        "max_workers": 3,
        "artifact_max_points": 20000,
        "stage": {
            "id": "nonideal_stress_audit",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "real_estimate",
            "include_stress_signals": True,
            "include_power_diagnostics": True,
            "solver": {"time_step_s": 0.000000005},
        },
        "scenarios": [
            _stress_scenario("a40_30v_stress", _FAULT_A40_OHM, None),
            _stress_scenario("b80_30v_stress", _FAULT_B80_OHM, None),
            _stress_scenario("short_30v_stress", _FAULT_SHORT_OHM, _FAULT_SHORT_L_H),
        ],
    },
    "stress_detailed": {
        "id": "stress_detailed",
        "max_workers": 1,
        "artifact_max_points": 20000,
        "stage": {
            "id": "detailed_semi_stress_audit",
            "plant_plugin": "buck_nonsync_detailed",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "real_detailed",
            "include_stress_signals": True,
            "include_power_diagnostics": True,
            "solver": {"time_step_s": 0.000000002},
        },
        "scenarios": [
            _stress_detailed_scenario("a40_30v_stress_detailed", _FAULT_A40_OHM, None),
            _stress_detailed_scenario("b80_30v_stress_detailed", _FAULT_B80_OHM, None),
            _stress_detailed_scenario("short_30v_stress_detailed", _FAULT_SHORT_OHM, _FAULT_SHORT_L_H),
            _stress_detailed_schottky_scenario("short_30v_schottky_detailed", _FAULT_SHORT_OHM, _FAULT_SHORT_L_H),
        ],
    },
    "recovery": {
        "id": "recovery",
        "max_workers": 2,
        "artifact_max_points": 20000,
        "stage": {
            "id": "ideal_recovery",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "ideal_numeric",
            "solver": {"time_step_s": 0.0000001},
        },
        "system_overrides": {
            "protection": {
                "phase_one_duration_s": 0.005,
                "phase_two_duration_s": 0.01,
                "phase_three_duration_s": 0.02,
                "recovery_release_time_s": 0.001,
                "recovery_off_duration_s": 0.02,
            },
        },
        "scenarios": [
            {
                "id": "clear_during_limiting_pass",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.12,
                "fault_resistance_ohm": _FAULT_SHORT_OHM,
                "fault_inductance_h": _FAULT_SHORT_L_H,
                "fault_events": [{"time_s": 0.005, "value": 1.0}, {"time_s": 0.015, "value": 0.0}],
                "solver": {"time_step_s": 0.000000025},
                "metrics": [
                    _m_final("final_state", "state", 0.11, 0.12),
                    _m_max("max_state", "state", 0.0, 0.12),
                    _m_tcount("state1_entries", "state", 1.0),
                    _m_tcount("state4_entries", "state", 4.0),
                    _m_tcount("state5_entries", "state", 5.0),
                ],
                "checks": [
                    _c_eq("state5_entries", "state5_entries", 1.0),
                    _c_eq("off_entered", "state4_entries", 1.0),
                    _c_eq("final_normal", "final_state", 0.0),
                ],
            },
            {
                "id": "clear_during_off_recovers",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.12,
                "fault_resistance_ohm": _FAULT_SHORT_OHM,
                "fault_inductance_h": _FAULT_SHORT_L_H,
                "fault_events": [{"time_s": 0.005, "value": 1.0}, {"time_s": 0.05, "value": 0.0}],
                "solver": {"time_step_s": 0.000000025},
                "metrics": [
                    _m_final("final_state", "state", 0.11, 0.12),
                    _m_max("max_state", "state", 0.0, 0.12),
                    _m_tcount("state1_entries", "state", 1.0),
                    _m_tcount("state4_entries", "state", 4.0),
                    _m_tcount("state5_entries", "state", 5.0),
                ],
                "checks": [
                    _c_eq("off_entered", "state4_entries", 1.0),
                    _c_eq("final_normal", "final_state", 0.0),
                ],
            },
            {
                "id": "persistent_fault_reentry",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.12,
                "fault_resistance_ohm": _FAULT_SHORT_OHM,
                "fault_inductance_h": _FAULT_SHORT_L_H,
                "fault_events": [{"time_s": 0.005, "value": 1.0}],
                "solver": {"time_step_s": 0.000000025},
                "metrics": [
                    _m_final("final_state", "state", 0.11, 0.12),
                    _m_max("max_state", "state", 0.0, 0.12),
                    _m_tcount("state1_entries", "state", 1.0),
                    _m_tcount("state4_entries", "state", 4.0),
                    _m_tcount("state5_entries", "state", 5.0),
                    _m_dur_eq("reentry_phase1_duration", "phase", 0.06, 0.075, 1.0),
                ],
                "checks": [
                    _c_gte("off_entered", "state4_entries", 1.0),
                    _c_gte("state1_entries", "state1_entries", 2.0),
                    _c_between("reentry_phase1_enters_class_one", "reentry_phase1_duration", 0.0048, 0.0052),
                    _c_between("final_fault_state", "final_state", 1.0, 4.0),
                ],
            },
        ],
    },
    "recovery_production": {
        "id": "recovery_production",
        "max_workers": 2,
        "artifact_max_points": 20000,
        "signal_keys": ["state", "phase", "duty", "enable", "measured_current", "measured_output_voltage"],
        "stage": {
            "id": "ideal_recovery_production",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "ideal_numeric",
            "solver": {"time_step_s": 0.00000025},
        },
        "scenarios": [
            {
                "id": "cleared_fault_return",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": _PROD_END,
                "fault_resistance_ohm": _FAULT_A40_OHM,
                "fault_events": [{"time_s": 0.005, "value": 1.0}, {"time_s": 0.02, "value": 0.0}],
                "metrics": [
                    _m_final("final_state", "state", _PROD_END - 0.01, _PROD_END),
                    _m_dur_eq("state4_duration", "state", 0.0, _PROD_END, 4.0),
                    _m_max("max_state", "state", 0.0, _PROD_END),
                ],
                "checks": [
                    _c_between("production_off_duration", "state4_duration", _PROD_OFF - 0.0001, _PROD_OFF + 0.0001),
                    _c_gte("entered_recovery_path", "max_state", 5.0),
                    _c_eq("cleared_fault_returns_normal", "final_state", 0.0),
                ],
            },
            {
                "id": "persistent_fault_reentry",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": _PROD_END,
                "fault_resistance_ohm": _FAULT_A40_OHM,
                "fault_events": [{"time_s": 0.005, "value": 1.0}],
                "metrics": [
                    _m_final("final_state", "state", _PROD_END - 0.01, _PROD_END),
                    _m_dur_eq("state4_duration", "state", 0.0, _PROD_END, 4.0),
                    _m_max("max_state", "state", 0.0, _PROD_END),
                ],
                "checks": [
                    _c_between("production_off_duration", "state4_duration", _PROD_OFF - 0.0001, _PROD_OFF + 0.0001),
                    _c_gte("entered_recovery_path", "max_state", 5.0),
                    _c_between("persistent_fault_reenters_limiting", "final_state", 1.0, 4.0),
                ],
            },
        ],
    },
    "fault_timing": {
        "id": "fault_timing",
        "max_workers": 3,
        "artifact_max_points": 20000,
        "signal_keys": ["state", "phase", "measured_current"],
        "stage": {
            "id": "nonideal_fault_timing",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "real_estimate",
            "solver": {"time_step_s": 0.0000001},
        },
        "scenarios": _fault_timing_scenarios(),
    },
    "sensitivity": {
        "id": "sensitivity",
        "max_workers": 3,
        "artifact_max_points": 20000,
        "stage": {
            "id": "nonideal_sensitivity",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "real_estimate",
            "include_stress_signals": True,
            "include_power_diagnostics": True,
            "solver": {"time_step_s": 0.000000005},
        },
        "scenarios": _sensitivity_scenarios(),
    },
    "final_validation": {
        "id": "final_validation",
        "max_workers": 2,
        "artifact_max_points": 20000,
        "signal_keys": ["state", "phase", "measured_current", "measured_output_voltage", "inductor_current"],
        "stage": {
            "id": "nonideal_final_validation",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "real_macro",
            "solver": {"time_step_s": _MACRO_PWM_EDGE_STEP_S},
        },
        "scenarios": [_final_scenario(vin, fk) for vin in _FINAL_VOLTAGES for fk in _FINAL_FAULTS],
    },
    "sil_mcu_validation": {
        "id": "sil_mcu_validation",
        "max_workers": 2,
        "artifact_max_points": 20000,
        "signal_keys": ["state", "phase", "measured_current", "measured_output_voltage", "inductor_current"],
        "stage": {
            "id": "sil_mcu_quantized",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "mcu",
            "component_profile": "real_macro",
            "solver": {"time_step_s": _MACRO_PWM_EDGE_STEP_S},
        },
        "scenarios": [_final_scenario(_V_NOM, fk) for fk in _FINAL_FAULTS],
    },
    "optimize_ideal": _opt_suite("optimize_ideal", "ideal_closed_loop_optimization", "ideal_numeric"),
    "optimize_nonideal": _opt_suite("optimize_nonideal", "nonideal_closed_loop_optimization", "real_estimate"),
    "complete_nonideal_ocp": {
        "id": "complete_nonideal_ocp",
        "max_workers": 1,
        "artifact_max_points": 40000,
        "signal_keys": [
            "inductor_current",
            "output_voltage",
            "measured_current",
            "measured_output_voltage",
            "current_reference",
            "attainable_current",
            "state",
            "phase",
            "duty",
            "enable",
            "fault_current_short",
            "fault_current_145a",
            "fault_current_85a",
            "fault_current_50a",
        ],
        "stage": {
            "id": "nonideal_complete_ocp",
            "plant_plugin": "buck_nonsync",
            "afe_plugin": "buck_afe",
            "controller_plugin": "c_sil_buck_ocp",
            "stimulus_plugin": "fault_load",
            "sil_tier": "float",
            "component_profile": "real_macro",
            "include_power_diagnostics": True,
            "solver": {
                "time_step_s": _MACRO_PWM_EDGE_STEP_S,
                "extra": {"CompressScopes": True},
            },
        },
        "scenarios": [
            {
                "id": "multi_fault_active_24v",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": 0.60,
                "fault_branches": [
                    {
                        "id": "short",
                        "resistance_ohm": _FAULT_SHORT_OHM,
                        "inductance_h": _FAULT_SHORT_L_H,
                        "events": [{"time_s": 0.005, "value": 1.0}, {"time_s": 0.009, "value": 0.0}],
                    },
                    {
                        "id": "145a",
                        "resistance_ohm": _FAULT_145A_OHM,
                        "events": [{"time_s": 0.013, "value": 1.0}, {"time_s": 0.018, "value": 0.0}],
                    },
                    {
                        "id": "85a",
                        "resistance_ohm": _FAULT_85A_OHM,
                        "events": [{"time_s": 0.025, "value": 1.0}, {"time_s": 0.042, "value": 0.0}],
                    },
                    {
                        "id": "50a",
                        "resistance_ohm": _FAULT_50A_OHM,
                        "events": [{"time_s": 0.080, "value": 1.0}, {"time_s": 0.560, "value": 0.0}],
                    },
                ],
                "metrics": [
                    _m_mean("pre_fault_current", "measured_current", 0.001, 0.0045),
                    _m_mean("pre_fault_vout", "measured_output_voltage", 0.001, 0.0045),
                    _m_max("short_peak_il", "inductor_current", 0.005, 0.009),
                    _m_mean("short_reg_current", "measured_current", 0.006, 0.0085),
                    _m_max("short_branch_peak", "fault_current_short", 0.005, 0.009),
                    _m_max("fault_145a_peak_il", "inductor_current", 0.013, 0.018),
                    _m_mean("fault_145a_reg_current", "measured_current", 0.0145, 0.0175),
                    _m_max("fault_145a_branch_peak", "fault_current_145a", 0.013, 0.018),
                    _m_max("fault_85a_peak_il", "inductor_current", 0.025, 0.042),
                    _m_mean("fault_85a_reg_current", "measured_current", 0.030, 0.041),
                    _m_max("fault_85a_branch_peak", "fault_current_85a", 0.025, 0.042),
                    _m_max("fault_50a_peak_il", "inductor_current", 0.080, 0.550),
                    _m_mean("fault_50a_reg_current", "measured_current", 0.150, 0.540),
                    _m_max("fault_50a_branch_peak", "fault_current_50a", 0.080, 0.550),
                    _m_final("final_state", "state", 0.580, 0.600),
                    _m_max("max_inductor_current", "inductor_current", 0.0, 0.600),
                ],
                "checks": [
                    _c_abs_lte("pre_fault_normal_current", "pre_fault_current", 20.2, 1.0),
                    _c_abs_lte("short_phase1_120a", "short_reg_current", _P["phase_one_current_a"], _P["phase_one_current_a"] * 0.05),
                    _c_abs_lte("fault_145a_phase1_120a", "fault_145a_reg_current", _P["phase_one_current_a"], _P["phase_one_current_a"] * 0.05),
                    _c_abs_lte("fault_85a_phase2_60a", "fault_85a_reg_current", _P["phase_two_current_a"], _P["phase_two_current_a"] * 0.05),
                    _c_abs_lte("fault_50a_phase3_30a", "fault_50a_reg_current", _P["phase_three_current_a"], _P["phase_three_current_a"] * 0.05),
                    _c_eq("reaches_latchoff", "final_state", 4.0),
                    _c_lte("peak_il_bounded", "max_inductor_current", _I_LIMIT_PEAK),
                ],
            },
            {
                "id": "multi_fault_60s_recovery_24v",
                "input_voltage_v": _V_NOM,
                "base_load_ohm": _BASE_LOAD,
                "initial_duty": 1.0,
                "initialize_from_duty": True,
                "end_time_s": _PROD_END,
                "fault_branches": [
                    {
                        "id": "short",
                        "resistance_ohm": _FAULT_SHORT_OHM,
                        "inductance_h": _FAULT_SHORT_L_H,
                        "events": [{"time_s": 0.005, "value": 1.0}, {"time_s": 0.009, "value": 0.0}],
                    },
                    {
                        "id": "145a",
                        "resistance_ohm": _FAULT_145A_OHM,
                        "events": [{"time_s": 0.013, "value": 1.0}, {"time_s": 0.018, "value": 0.0}],
                    },
                    {
                        "id": "85a",
                        "resistance_ohm": _FAULT_85A_OHM,
                        "events": [{"time_s": 0.025, "value": 1.0}, {"time_s": 0.042, "value": 0.0}],
                    },
                    {
                        "id": "50a",
                        "resistance_ohm": _FAULT_50A_OHM,
                        "events": [{"time_s": 0.080, "value": 1.0}, {"time_s": 0.560, "value": 0.0}],
                    },
                ],
                "metrics": [
                    _m_mean("pre_fault_current", "measured_current", 0.001, 0.0045),
                    _m_mean("pre_fault_vout", "measured_output_voltage", 0.001, 0.0045),
                    _m_max("short_peak_il", "inductor_current", 0.005, 0.009),
                    _m_mean("short_reg_current", "measured_current", 0.006, 0.0085),
                    _m_max("short_branch_peak", "fault_current_short", 0.005, 0.009),
                    _m_max("fault_145a_peak_il", "inductor_current", 0.013, 0.018),
                    _m_mean("fault_145a_reg_current", "measured_current", 0.0145, 0.0175),
                    _m_max("fault_145a_branch_peak", "fault_current_145a", 0.013, 0.018),
                    _m_max("fault_85a_peak_il", "inductor_current", 0.025, 0.042),
                    _m_mean("fault_85a_reg_current", "measured_current", 0.030, 0.041),
                    _m_max("fault_85a_branch_peak", "fault_current_85a", 0.025, 0.042),
                    _m_max("fault_50a_peak_il", "inductor_current", 0.080, 0.550),
                    _m_mean("fault_50a_reg_current", "measured_current", 0.150, 0.540),
                    _m_max("fault_50a_branch_peak", "fault_current_50a", 0.080, 0.550),
                    _m_dur_eq("latchoff_duration_s", "state", 0.0, _PROD_END, 4.0),
                    _m_mean("latchoff_current", "measured_current", 1.0, 60.0),
                    _m_mean("latchoff_vout", "measured_output_voltage", 1.0, 60.0),
                    _m_tcount("softstart_entries", "state", 6.0),
                    _m_final("final_state", "state", _PROD_END - 0.01, _PROD_END),
                    _m_mean("recovered_current", "measured_current", _PROD_END - 0.03, _PROD_END),
                    _m_mean("recovered_vout", "measured_output_voltage", _PROD_END - 0.03, _PROD_END),
                    _m_max("max_inductor_current", "inductor_current", 0.0, _PROD_END),
                ],
                "checks": [
                    _c_abs_lte("pre_fault_normal_current", "pre_fault_current", 20.2, 1.0),
                    _c_gte("short_branch_engaged", "short_branch_peak", 200.0),
                    _c_abs_lte("short_phase1_120a", "short_reg_current", _P["phase_one_current_a"], _P["phase_one_current_a"] * 0.05),
                    _c_gte("fault_145a_branch_engaged", "fault_145a_branch_peak", 115.0),
                    _c_abs_lte("fault_145a_phase1_120a", "fault_145a_reg_current", _P["phase_one_current_a"], _P["phase_one_current_a"] * 0.05),
                    _c_gte("fault_85a_branch_engaged", "fault_85a_branch_peak", 55.0),
                    _c_abs_lte("fault_85a_phase2_60a", "fault_85a_reg_current", _P["phase_two_current_a"], _P["phase_two_current_a"] * 0.05),
                    _c_gte("fault_50a_branch_engaged", "fault_50a_branch_peak", 25.0),
                    _c_abs_lte("fault_50a_phase3_30a", "fault_50a_reg_current", _P["phase_three_current_a"], _P["phase_three_current_a"] * 0.05),
                    _c_between("full_60s_latchoff_dwell", "latchoff_duration_s", _PROD_OFF - 0.001, _PROD_OFF + 0.001),
                    _c_lte("latchoff_output_zero_current", "latchoff_current", 0.1),
                    _c_lte("latchoff_output_zero_voltage", "latchoff_vout", 0.1),
                    _c_eq("entered_softstart_recovery", "softstart_entries", 1.0),
                    _c_eq("returned_to_normal_state", "final_state", 0.0),
                    _c_abs_lte("recovered_normal_current", "recovered_current", 20.2, 1.0),
                    _c_abs_lte("recovered_normal_vout", "recovered_vout", 23.85, 0.5),
                    _c_lte("peak_il_bounded", "max_inductor_current", _I_LIMIT_PEAK),
                ],
            },
        ],
    },
}
