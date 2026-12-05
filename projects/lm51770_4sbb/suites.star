load("spec.star", "SPEC")

_E = SPEC["electrical"]
_BUS = _E["dc_bus"]
_BAT = _E["battery"]

_V_BUS_MIN = _BUS["min_voltage_v"]
_V_BUS_NOM = _BUS["nominal_voltage_v"]
_V_BUS_MAX = _BUS["max_voltage_v"]
_I_DIS_MAX = _BUS["max_discharge_current_a"]

_V_BAT_MIN = _BAT["min_voltage_v"]
_V_BAT_NOM = _BAT["nominal_voltage_v"]
_V_BAT_MAX = _BAT["max_voltage_v"]
_V_BAT_FLOAT = _BAT["float_voltage_v"]
_V_BAT_CHG_MAX = _BAT["max_charge_voltage_v"]
_I_CHG_MAX = _BAT["max_charge_current_a"]

_R_BUS_NOM = _E["nominal_bus_load_ohm"]


def _m_mean(mid, signal, start_s, end_s):
    return {"id": mid, "type": "mean", "signal": signal, "start_s": start_s, "end_s": end_s}


def _m_p2p(mid, signal, start_s, end_s):
    return {"id": mid, "type": "peak_to_peak", "signal": signal, "start_s": start_s, "end_s": end_s}


def _m_final(mid, signal, start_s, end_s):
    return {"id": mid, "type": "final", "signal": signal, "start_s": start_s, "end_s": end_s}


def _c_abs_lte(cid, metric, target, tol):
    return {"id": cid, "metric": metric, "op": "abs_lte", "target": target, "tolerance": tol}


def _c_between(cid, metric, lo, hi):
    return {"id": cid, "metric": metric, "op": "between", "min": lo, "max": hi}


def _c_gt(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "gt", "value": value}


def _c_eq(cid, metric, value):
    return {"id": cid, "metric": metric, "op": "eq", "value": value}


SUITES = {
    "open_loop": {
        "id": "open_loop",
        "max_workers": 2,
        "stage": {
            "id": "sbb_ideal_open_loop",
            "plant_plugin": "sbb_4switch_ideal",
            "afe_plugin": "sbb_ideal_afe",
            "controller_plugin": "open_loop",
            "stimulus_plugin": "ups_bidirectional",
            "component_profile": "ideal_numeric",
            "include_power_diagnostics": True,
        },
        "scenarios": [
            {
                "id": "charge_buck_30v_to_18v",
                "mode": "charge",
                "bus_voltage_v": _V_BUS_MAX,
                "battery_voltage_v": _V_BAT_MIN,
                "battery_load_ohm": _V_BAT_MIN / _I_CHG_MAX,
                "initial_duty_buck": _V_BAT_MIN / _V_BUS_MAX,
                "initial_duty_boost": 0.0,
                "initialize_from_operating_point": True,
                "end_time_s": 0.002,
                "metrics": [
                    _m_mean("mean_vbat", "battery_voltage", 0.0015, 0.002),
                    _m_mean("mean_il", "inductor_current", 0.0015, 0.002),
                    _m_p2p("il_ripple", "inductor_current", 0.0015, 0.002),
                ],
                "checks": [
                    _c_abs_lte("charge_buck_vbat_target", "mean_vbat", _V_BAT_MIN, 0.6),
                    _c_abs_lte("charge_buck_il_target", "mean_il", _I_CHG_MAX, 0.5),
                    _c_gt("charge_buck_ripple_present", "il_ripple", 0.1),
                ],
            },
            {
                "id": "charge_buck_boost_24v_to_24v",
                "mode": "charge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_NOM,
                "battery_load_ohm": _V_BAT_NOM / _I_CHG_MAX,
                "initial_duty_buck": 0.8,
                "initial_duty_boost": 0.2,
                "initialize_from_operating_point": True,
                "end_time_s": 0.002,
                "metrics": [
                    _m_mean("mean_vbat", "battery_voltage", 0.0015, 0.002),
                    _m_mean("mean_il", "inductor_current", 0.0015, 0.002),
                ],
                "checks": [
                    _c_abs_lte("charge_bb_vbat_target", "mean_vbat", _V_BAT_NOM, 0.8),
                    _c_between("charge_bb_il_positive", "mean_il", 4.0, 8.0),
                ],
            },
            {
                "id": "charge_boost_18v_to_28p8v",
                "mode": "charge",
                "bus_voltage_v": _V_BUS_MIN,
                "battery_voltage_v": _V_BAT_CHG_MAX,
                "battery_load_ohm": _V_BAT_CHG_MAX / _I_CHG_MAX,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 1.0 - (_V_BUS_MIN / _V_BAT_CHG_MAX),
                "initialize_from_operating_point": True,
                "end_time_s": 0.002,
                "metrics": [
                    _m_mean("mean_vbat", "battery_voltage", 0.0015, 0.002),
                    _m_mean("mean_il", "inductor_current", 0.0015, 0.002),
                ],
                "checks": [
                    _c_abs_lte("charge_boost_vbat_target", "mean_vbat", _V_BAT_CHG_MAX, 1.0),
                    _c_between("charge_boost_il_target", "mean_il", 6.5, 9.5),
                ],
            },
            {
                "id": "discharge_buck_30v_to_24v",
                "mode": "discharge",
                "battery_voltage_v": _V_BAT_MAX,
                "bus_voltage_v": _V_BUS_NOM,
                "bus_load_ohm": _R_BUS_NOM,
                "initial_duty_buck": _V_BUS_NOM / _V_BAT_MAX,
                "initial_duty_boost": 0.0,
                "initialize_from_operating_point": True,
                "end_time_s": 0.002,
                "metrics": [
                    _m_mean("mean_vbus", "bus_voltage", 0.0015, 0.002),
                    _m_mean("mean_il", "inductor_current", 0.0015, 0.002),
                ],
                "checks": [
                    _c_abs_lte("discharge_buck_vbus_target", "mean_vbus", _V_BUS_NOM, 0.8),
                    _c_abs_lte("discharge_buck_il_target", "mean_il", -_I_DIS_MAX, 1.5),
                ],
            },
            {
                "id": "discharge_buck_boost_24v_to_24v",
                "mode": "discharge",
                "battery_voltage_v": _V_BAT_NOM,
                "bus_voltage_v": _V_BUS_NOM,
                "bus_load_ohm": _R_BUS_NOM,
                "initial_duty_buck": 0.8,
                "initial_duty_boost": 0.2,
                "initialize_from_operating_point": True,
                "end_time_s": 0.002,
                "metrics": [
                    _m_mean("mean_vbus", "bus_voltage", 0.0015, 0.002),
                    _m_mean("mean_il", "inductor_current", 0.0015, 0.002),
                ],
                "checks": [
                    _c_abs_lte("discharge_bb_vbus_target", "mean_vbus", _V_BUS_NOM, 1.0),
                    _c_between("discharge_bb_il_negative", "mean_il", -28.0, -20.0),
                ],
            },
            {
                "id": "discharge_boost_18v_to_24v",
                "mode": "discharge",
                "battery_voltage_v": _V_BAT_MIN,
                "bus_voltage_v": _V_BUS_NOM,
                "bus_load_ohm": _R_BUS_NOM,
                "initial_duty_buck": 1.0,
                "initial_duty_boost": 1.0 - (_V_BAT_MIN / _V_BUS_NOM),
                "initialize_from_operating_point": True,
                "end_time_s": 0.002,
                "metrics": [
                    _m_mean("mean_vbus", "bus_voltage", 0.0015, 0.002),
                    _m_mean("mean_il", "inductor_current", 0.0015, 0.002),
                ],
                "checks": [
                    _c_abs_lte("discharge_boost_vbus_target", "mean_vbus", _V_BUS_NOM, 1.2),
                    _c_between("discharge_boost_il_target", "mean_il", -29.0, -24.0),
                ],
            },
        ],
    },
    "smoke": {
        "id": "smoke",
        "max_workers": 2,
        "stage": {
            "id": "sbb_c_sil_smoke",
            "plant_plugin": "sbb_4switch_ideal",
            "afe_plugin": "sbb_ideal_afe",
            "controller_plugin": "c_sil",
            "stimulus_plugin": "ups_bidirectional",
            "component_profile": "ideal_numeric",
            "sil_tier": "float",
            "include_power_diagnostics": True,
        },
        "scenarios": [
            {
                "id": "smoke_discharge_24v_20a",
                "mode": "discharge",
                "battery_voltage_v": _V_BAT_NOM,
                "bus_voltage_v": _V_BUS_NOM,
                "bus_load_ohm": _R_BUS_NOM,
                "discharge_voltage_target_v": _V_BUS_NOM,
                "discharge_current_limit_a": _I_DIS_MAX,
                "initial_duty_buck": 0.85,
                "initial_duty_boost": 0.15,
                "initialize_from_operating_point": True,
                "end_time_s": 0.002,
                "metrics": [
                    _m_mean("mean_vbus", "bus_voltage", 0.0015, 0.002),
                    _m_final("final_mode", "mode", 0.0015, 0.002),
                    _m_final("final_enable", "enable", 0.0015, 0.002),
                ],
                "checks": [
                    _c_eq("smoke_discharge_mode", "final_mode", 2.0),
                    _c_eq("smoke_discharge_enabled", "final_enable", 1.0),
                    _c_between("smoke_discharge_vbus_bounded", "mean_vbus", _V_BUS_MIN, _V_BUS_MAX),
                ],
            },
            {
                "id": "smoke_charge_24v_float",
                "mode": "charge",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_NOM,
                "charge_voltage_target_v": _V_BAT_FLOAT,
                "charge_current_limit_a": _I_CHG_MAX,
                "initial_duty_buck": 0.85,
                "initial_duty_boost": 0.15,
                "initialize_from_operating_point": True,
                "end_time_s": 0.002,
                "metrics": [
                    _m_mean("mean_vbat", "battery_voltage", 0.0015, 0.002),
                    _m_final("final_mode", "mode", 0.0015, 0.002),
                    _m_final("final_enable", "enable", 0.0015, 0.002),
                ],
                "checks": [
                    _c_eq("smoke_charge_mode", "final_mode", 1.0),
                    _c_eq("smoke_charge_enabled", "final_enable", 1.0),
                    _c_between("smoke_charge_vbat_bounded", "mean_vbat", _V_BAT_MIN, _V_BAT_MAX),
                ],
            },
            {
                "id": "smoke_bidirectional_mains_drop",
                "mode": "bidirectional",
                "bus_voltage_v": _V_BUS_NOM,
                "battery_voltage_v": _V_BAT_NOM,
                "bus_load_ohm": _R_BUS_NOM,
                "charge_voltage_target_v": _V_BAT_FLOAT,
                "charge_current_limit_a": _I_CHG_MAX,
                "discharge_voltage_target_v": _V_BUS_NOM,
                "discharge_current_limit_a": _I_DIS_MAX,
                "initial_duty_buck": 0.85,
                "initial_duty_boost": 0.15,
                "initialize_from_operating_point": True,
                "mode_events": [{"time_s": 0.001, "value": 2.0}],
                "end_time_s": 0.002,
                "metrics": [
                    _m_final("final_mode", "mode", 0.0015, 0.002),
                    _m_mean("mean_vbus_after_drop", "bus_voltage", 0.0015, 0.002),
                ],
                "checks": [
                    _c_eq("smoke_bidir_switches_to_discharge", "final_mode", 2.0),
                    _c_between("smoke_bidir_vbus_supported", "mean_vbus_after_drop", _V_BUS_MIN, _V_BUS_MAX),
                ],
            },
        ],
    },
}
