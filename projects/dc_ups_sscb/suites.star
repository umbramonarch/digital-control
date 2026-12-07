load("spec.star", "SPEC")

_E = SPEC["electrical"]
_BUS = _E["dc_bus"]
_BAT = _E["battery"]
_P = SPEC["protection"]

_V_BUS_NOM = _BUS["nominal_voltage_v"]
_V_BAT_MIN = _BAT["min_voltage_v"]
_V_BAT_NOM = _BAT["nominal_voltage_v"]
_V_BAT_MAX = _BAT["max_voltage_v"]
_I_CHG = _BAT["max_charge_current_a"]

_STAGE_IDEAL = {
    "id": "ups_sscb_ideal",
    "plant_plugin": "ups_4sbb_buck_ocp",
    "afe_plugin": "ups_4sbb_buck_ocp_afe",
    "ic_plugin": "lm51770",
    "controller_plugin": "ups_sscb_controller",
    "stimulus_plugin": "ups_sscb_stimulus",
    "component_profile": "ideal_numeric",
}

_STAGE_OL = {
    "id": "ups_sscb_ol",
    "plant_plugin": "ups_4sbb_buck_ocp_ideal",
    "afe_plugin": "ups_4sbb_buck_ocp_open_loop_afe",
    "controller_plugin": "open_loop_ups_sscb",
    "stimulus_plugin": "ups_sscb_stimulus",
    "component_profile": "ideal_numeric",
}

_STAGE_REAL_MCU = {
    "id": "ups_sscb_real_mcu",
    "plant_plugin": "ups_4sbb_buck_ocp",
    "afe_plugin": "ups_4sbb_buck_ocp_afe",
    "ic_plugin": "lm51770",
    "controller_plugin": "ups_sscb_controller",
    "stimulus_plugin": "ups_sscb_stimulus",
    "component_profile": "real_estimate",
    "sil_tier": "mcu",
}

_STAGE_DETAILED = {
    "id": "ups_sscb_detailed",
    "plant_plugin": "ups_4sbb_buck_ocp",
    "afe_plugin": "ups_4sbb_buck_ocp_afe",
    "ic_plugin": "lm51770",
    "controller_plugin": "ups_sscb_controller",
    "stimulus_plugin": "ups_sscb_stimulus",
    "component_profile": "detailed_semiconductors",
    "sil_tier": "mcu",
    "include_stress_signals": True,
    "solver": {"time_step_s": 0.000000002},
}


def _m(mid, kind, signal, start_s, end_s):
    return {"id": mid, "type": kind, "signal": signal, "start_s": start_s, "end_s": end_s}


def _abs(cid, metric, target, tol):
    return {"id": cid, "metric": metric, "op": "abs_lte", "target": target, "tolerance": tol}


def _between(cid, metric, lo, hi):
    return {"id": cid, "metric": metric, "op": "between", "min": lo, "max": hi}


def _gte(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "gte", "value": value}


def _lte(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "lte", "value": value}


def _eq(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "eq", "value": value}


SUITES = {
    "open_loop": {
        "id": "open_loop",
        "stage": _STAGE_OL,
        "max_workers": 2,
        "scenarios": [
            {
                "id": "ol_boost_pass",
                "mode": "discharge",
                "battery_voltage_v": _V_BAT_MIN,
                "bus_voltage_v": _V_BUS_NOM,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.25,
                "initial_buck_duty": 1.0,
                "end_time_s": 0.002,
                "metrics": [
                    _m("vbus_mean", "mean", "bus_voltage", 0.0012, 0.002),
                    _m("vout_mean", "mean", "output_voltage", 0.0012, 0.002),
                ],
                "checks": [
                    _between("chk_vbus", "vbus_mean", 20.0, 27.5),
                    _between("chk_vout", "vout_mean", 19.5, 27.5),
                ],
            },
            {
                "id": "ol_buck_chop",
                "mode": "discharge",
                "battery_voltage_v": _V_BAT_NOM,
                "bus_voltage_v": _V_BUS_NOM,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.0,
                "initial_buck_duty": 0.5,
                "end_time_s": 0.002,
                "metrics": [
                    _m("vout_mean", "mean", "output_voltage", 0.0012, 0.002),
                    _m("il_ocp_mean", "mean", "buck_inductor_current", 0.0012, 0.002),
                ],
                "checks": [
                    _between("chk_vout_half", "vout_mean", 10.5, 13.5),
                    _between("chk_il_half", "il_ocp_mean", 8.0, 12.5),
                ],
            },
        ],
    },
    "smoke": {
        "id": "smoke",
        "stage": _STAGE_IDEAL,
        "max_workers": 2,
        "scenarios": [
            {
                "id": "s1_passthrough_charge",
                "mode": "charge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_NOM,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.0,
                "initial_buck_duty": 1.0,
                "end_time_s": 0.003,
                "metrics": [
                    _m("vbus_mean", "mean", "bus_voltage", 0.002, 0.003),
                    _m("vout_mean", "mean", "output_voltage", 0.002, 0.003),
                    _m("ibat_mean", "mean", "battery_current", 0.002, 0.003),
                    _m("dtrk_final", "final", "dtrk_select", 0.002, 0.003),
                    _m("sync_final", "final", "sync_active", 0.002, 0.003),
                ],
                "checks": [
                    _abs("chk_vbus", "vbus_mean", _V_BUS_NOM, 0.6),
                    _abs("chk_vout", "vout_mean", _V_BUS_NOM, 0.8),
                    _abs("chk_ichg", "ibat_mean", -_I_CHG, 0.5),
                    _eq("chk_dtrk", "dtrk_final", 1.0),
                    _eq("chk_sync", "sync_final", 0.0),
                ],
            },
            {
                "id": "s2_bat18_boost_discharge",
                "mode": "discharge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_MIN,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.25,
                "initial_buck_duty": 1.0,
                "end_time_s": 0.003,
                "metrics": [
                    _m("vbus_mean", "mean", "bus_voltage", 0.002, 0.003),
                    _m("vout_mean", "mean", "output_voltage", 0.002, 0.003),
                    _m("dtrk_final", "final", "dtrk_select", 0.002, 0.003),
                ],
                "checks": [
                    _abs("chk_vbus", "vbus_mean", _V_BUS_NOM, 0.6),
                    _abs("chk_vout", "vout_mean", _V_BUS_NOM, 0.8),
                    _eq("chk_dtrk", "dtrk_final", 2.0),
                ],
            },
            {
                "id": "s3_bat30_buck_discharge",
                "mode": "discharge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_MAX,
                "initial_duty_buck": 0.8,
                "initial_duty_boost": 0.0,
                "initial_buck_duty": 1.0,
                "end_time_s": 0.003,
                "metrics": [
                    _m("vbus_mean", "mean", "bus_voltage", 0.002, 0.003),
                    _m("vout_mean", "mean", "output_voltage", 0.002, 0.003),
                ],
                "checks": [
                    _abs("chk_vbus", "vbus_mean", _V_BUS_NOM, 0.6),
                    _abs("chk_vout", "vout_mean", _V_BUS_NOM, 0.8),
                ],
            },
            {
                "id": "s4_mains_bolted_short",
                "mode": "charge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_NOM,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.0,
                "initial_buck_duty": 1.0,
                "fault_resistance_ohm": 0.01,
                "fault_inductance_h": 0.000001,
                "fault_events": [{"time_s": 0.0005, "value": 1.0}],
                "end_time_s": 0.008,
                "metrics": [
                    _m("i_p1_mean", "mean", "buck_inductor_current", 0.003, 0.0075),
                    _m("i_peak_reg", "max", "buck_inductor_current", 0.001, 0.008),
                    _m("vbus_min", "min", "bus_voltage", 0.0004, 0.008),
                    _m("sync_fault", "final", "sync_active", 0.004, 0.0075),
                ],
                "checks": [
                    _abs("chk_ip1", "i_p1_mean", _P["phase_one_current_a"], 10.0),
                    _lte("chk_ipeak_reg", "i_peak_reg", 155.0),
                    _gte("chk_vbus_min", "vbus_min", 21.0),
                    _eq("chk_sync_on", "sync_fault", 1.0),
                ],
            },
            {
                "id": "s5_bat18_bolted_short",
                "mode": "discharge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_MIN,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.25,
                "initial_buck_duty": 1.0,
                "fault_resistance_ohm": 0.01,
                "fault_inductance_h": 0.000001,
                "fault_events": [{"time_s": 0.0005, "value": 1.0}],
                "end_time_s": 0.008,
                "metrics": [
                    _m("i_p1_mean", "mean", "buck_inductor_current", 0.003, 0.0075),
                    _m("iref_p1", "final", "current_reference", 0.003, 0.0075),
                    _m("vbus_min", "min", "bus_voltage", 0.0004, 0.008),
                ],
                "checks": [
                    _abs("chk_ip1", "i_p1_mean", _P["phase_one_current_a"], 12.0),
                    _gte("chk_iref_bolted", "iref_p1", 110.0),
                    _gte("chk_vbus_min", "vbus_min", 19.0),
                ],
            },
            {
                "id": "s6_bat18_50mohm_foldback",
                "mode": "discharge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_MIN,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.25,
                "initial_buck_duty": 1.0,
                "fault_resistance_ohm": 0.05,
                "fault_events": [{"time_s": 0.0005, "value": 1.0}],
                "end_time_s": 0.008,
                "metrics": [
                    _m("iref_fold", "final", "current_reference", 0.004, 0.0075),
                    _m("i_fold_mean", "mean", "buck_inductor_current", 0.004, 0.0075),
                    _m("vbus_min", "min", "bus_voltage", 0.0004, 0.008),
                ],
                "checks": [
                    _between("chk_fold_ref", "iref_fold", 40.0, 118.0),
                    _between("chk_fold_cur", "i_fold_mean", 38.0, 118.0),
                    _gte("chk_vbus_min", "vbus_min", 19.5),
                ],
            },
            {
                "id": "s7_compound_mains_drop_short",
                "mode": "bidirectional",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_MIN,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.25,
                "initial_buck_duty": 1.0,
                "fault_resistance_ohm": 0.05,
                "params": {"initial_mains_present": 1.0, "initial_mode_code": 1.0},
                "fault_events": [{"time_s": 0.0005, "value": 1.0}],
                "mode_events": [{"time_s": 0.003, "value": 2.0}],
                "end_time_s": 0.010,
                "metrics": [
                    _m("iref_pre_drop", "final", "current_reference", 0.002, 0.0028),
                    _m("iref_post_drop", "final", "current_reference", 0.007, 0.0095),
                    _m("vbus_min", "min", "bus_voltage", 0.0004, 0.010),
                ],
                "checks": [
                    _abs("chk_iref_mains", "iref_pre_drop", _P["phase_one_current_a"], 5.0),
                    _between("chk_iref_fold", "iref_post_drop", 38.0, 118.0),
                    _gte("chk_vbus_guard", "vbus_min", 18.0),
                ],
            },
        ],
    },
    "nonideal_smoke": {
        "id": "nonideal_smoke",
        "stage": _STAGE_REAL_MCU,
        "max_workers": 2,
        "scenarios": [
            {
                "id": "ni_cc_to_cv_float",
                "mode": "charge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": 27.55,
                "initial_duty_buck": 0.87,
                "initial_duty_boost": 0.0,
                "initial_buck_duty": 1.0,
                "params": {"battery_cap_test_f": 0.015},
                "end_time_s": 0.004,
                "metrics": [
                    _m("vbus_mean", "mean", "bus_voltage", 0.003, 0.004),
                    _m("vbat_end", "final", "battery_voltage", 0.003, 0.004),
                    _m("ibat_end", "mean", "battery_current", 0.0032, 0.004),
                ],
                "checks": [
                    _abs("chk_vbus", "vbus_mean", _V_BUS_NOM, 0.8),
                    _between("chk_vbat_cv", "vbat_end", 27.4, 27.85),
                    _between("chk_ibat_taper", "ibat_end", -5.5, 0.5),
                ],
            },
            {
                "id": "ni_compound_mains_drop_short_mcu",
                "mode": "bidirectional",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_MIN,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.25,
                "initial_buck_duty": 1.0,
                "fault_resistance_ohm": 0.05,
                "params": {"initial_mains_present": 1.0, "initial_mode_code": 1.0},
                "fault_events": [{"time_s": 0.0005, "value": 1.0}],
                "mode_events": [{"time_s": 0.003, "value": 2.0}],
                "end_time_s": 0.010,
                "metrics": [
                    _m("iref_post_drop", "final", "current_reference", 0.007, 0.0095),
                    _m("vbus_min", "min", "bus_voltage", 0.0004, 0.010),
                    _m("i_peak", "max", "buck_inductor_current", 0.0004, 0.010),
                ],
                "checks": [
                    _between("chk_iref_fold", "iref_post_drop", 38.0, 118.0),
                    _gte("chk_vbus_guard", "vbus_min", 18.0),
                    _lte("chk_ipeak", "i_peak", 155.0),
                ],
            },
            {
                "id": "ni_fault_clear_recovery",
                "mode": "charge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_NOM,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.0,
                "initial_buck_duty": 1.0,
                "fault_resistance_ohm": 0.05,
                "fault_events": [
                    {"time_s": 0.0005, "value": 1.0},
                    {"time_s": 0.005, "value": 0.0},
                ],
                "end_time_s": 0.010,
                "metrics": [
                    _m("vout_rec", "mean", "output_voltage", 0.0085, 0.010),
                    _m("state_end", "final", "state", 0.0085, 0.010),
                    _m("enable_end", "final", "enable", 0.0085, 0.010),
                ],
                "checks": [
                    _abs("chk_vout_rec", "vout_rec", _V_BUS_NOM, 1.0),
                    _eq("chk_state_rec", "state_end", 5.0),
                    _eq("chk_en", "enable_end", 1.0),
                ],
            },
        ],
    },
    "stress_detailed": {
        "id": "stress_detailed",
        "stage": _STAGE_DETAILED,
        "max_workers": 1,
        "artifact_max_points": 20000,
        "scenarios": [
            {
                "id": "sd_bolted_short_18v_bat",
                "mode": "discharge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_MIN,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.25,
                "initial_buck_duty": 1.0,
                "fault_resistance_ohm": 0.01,
                "fault_inductance_h": 0.000001,
                "fault_events": [{"time_s": 0.0004, "value": 1.0}],
                "end_time_s": 0.0025,
                "metrics": [
                    _m("vds_max", "max", "switch_voltage", 0.0003, 0.0025),
                    _m("vout_min", "min", "output_node_voltage", 0.0003, 0.0025),
                    _m("i_peak", "max", "buck_inductor_current", 0.0003, 0.0025),
                    _m("vbus_min", "min", "bus_voltage", 0.0003, 0.0025),
                ],
                "checks": [
                    _lte("chk_vds_80v", "vds_max", 80.0),
                    _gte("chk_vout_clamp", "vout_min", -1.5),
                    _lte("chk_ipeak_155", "i_peak", 155.0),
                    _gte("chk_vbus_min", "vbus_min", 18.0),
                ],
            },
            {
                "id": "sd_class2_overload_24v",
                "mode": "charge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_NOM,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 0.0,
                "initial_buck_duty": 1.0,
                "fault_resistance_ohm": 0.3933,
                "fault_events": [{"time_s": 0.0004, "value": 1.0}],
                "end_time_s": 0.006,
                "metrics": [
                    _m("vds_max", "max", "switch_voltage", 0.0003, 0.006),
                    _m("vout_min", "min", "output_node_voltage", 0.0003, 0.006),
                    _m("i_c2_mean", "mean", "buck_inductor_current", 0.0045, 0.0058),
                ],
                "checks": [
                    _lte("chk_vds_80v", "vds_max", 80.0),
                    _gte("chk_vout_clamp", "vout_min", -1.5),
                    _between("chk_i_c2", "i_c2_mean", 52.0, 68.0),
                ],
            },
        ],
    },
}
