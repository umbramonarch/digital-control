load("spec.star", "SPEC")

_VIN_NOM = SPEC["input"]["nom_v"]
_VINS = [SPEC["input"]["min_v"], _VIN_NOM, SPEC["input"]["max_v"]]
_NOM_R = SPEC["output"]["nom_load_ohm"]
_SHORT_R = SPEC["protection"]["short_test_resistance_ohm"]
_R_85A = _VIN_NOM / 85.0
_R_45A = _VIN_NOM / 45.0
_DET = SPEC["protection"]["detection_window_s"]
_P1 = SPEC["protection"]["phase_one"]["duration_s"]
_P2 = SPEC["protection"]["phase_two"]["duration_s"]
_P3 = SPEC["protection"]["phase_three"]["duration_s"]
_LATCH = SPEC["protection"]["latch_off_s"]
_SS = SPEC["output"]["soft_start_s"]
_NOM_WINDOW = 0.200
_CLEAR_DELAY = 0.010
_END_TAIL = 0.050

_LOADS = [
    ("nominal", _NOM_R),
    ("85a", _R_85A),
    ("45a", _R_45A),
    ("short", _SHORT_R),
]
_SETPOINTS = [
    SPEC["protection"]["phase_one"]["current_a"],
    SPEC["protection"]["phase_two"]["current_a"],
    SPEC["protection"]["phase_three"]["current_a"],
]
_TEMPS = SPEC["thermal"]["temperatures_c"]

_CORNERS = [
    {
        "id": "v{}_l{}_i{}_t{}".format(int(vin), lbl, int(sp), int(temp)),
        "vin_v": vin,
        "load_ohm": r_load,
        "load_label": lbl,
        "setpoint_a": sp,
        "temp_c": temp,
    }
    for vin in _VINS
    for (lbl, r_load) in _LOADS
    for sp in _SETPOINTS
    for temp in _TEMPS
]

_T_SHORT_1 = _NOM_WINDOW
_T_LATCH_1 = _T_SHORT_1 + _DET + _P1 + _P2 + _P3
_T_CLEAR_1 = _T_LATCH_1 + _CLEAR_DELAY
_T_RECOVER_1 = _T_LATCH_1 + _LATCH
_T_45A = _T_RECOVER_1 + _SS + _NOM_WINDOW
_T_LATCH_2 = _T_45A + _DET + _P3
_T_CLEAR_2 = _T_LATCH_2 + _CLEAR_DELAY
_T_RECOVER_2 = _T_LATCH_2 + _LATCH
_T_85A = _T_RECOVER_2 + _SS
_T_LATCH_3 = _T_85A + _DET + _P2 + _P3
_T_CLEAR_3 = _T_LATCH_3 + _CLEAR_DELAY
_T_RECOVER_3 = _T_LATCH_3 + _LATCH
_T_SHORT_2 = _T_RECOVER_3 + _SS + _NOM_WINDOW
_T_LATCH_4 = _T_SHORT_2 + _DET + _P1 + _P2 + _P3
_T_MISSION_END = _T_LATCH_4 + _END_TAIL

_SS_SHORT_T = 0.001
_SS_SHORT_END = _SS_SHORT_T + _DET + _P1 + _P2 + _P3 + _CLEAR_DELAY

SCENARIOS = {
    "schema_version": 1,
    "corners": _CORNERS,
    "mission": {
        "id": "buck_ocp_mission",
        "vin_v": _VIN_NOM,
        "end_time_s": _T_MISSION_END,
        "events": [
            {"time_s": 0.0, "load_ohm": _NOM_R, "label": "nominal_start"},
            {"time_s": _T_SHORT_1, "load_ohm": _SHORT_R, "label": "short_1"},
            {"time_s": _T_CLEAR_1, "load_ohm": _NOM_R, "label": "clear_short_1"},
            {"time_s": _T_45A, "load_ohm": _R_45A, "label": "overload_45a"},
            {"time_s": _T_CLEAR_2, "load_ohm": _NOM_R, "label": "clear_45a"},
            {"time_s": _T_85A, "load_ohm": _R_85A, "label": "overload_85a"},
            {"time_s": _T_CLEAR_3, "load_ohm": _NOM_R, "label": "clear_85a"},
            {"time_s": _T_SHORT_2, "load_ohm": _SHORT_R, "label": "short_2"},
        ],
        "expected_phases": [
            "P1",
            "P2",
            "P3",
            "LATCH_60S",
            "SOFT_START",
            "P3",
            "LATCH_60S",
            "SOFT_START",
            "P2",
            "P3",
            "LATCH_60S",
            "SOFT_START",
            "P1",
            "P2",
            "P3",
            "LATCH",
        ],
    },
    "soft_start_short": {
        "id": "soft_start_short",
        "vin_v": _VIN_NOM,
        "end_time_s": _SS_SHORT_END,
        "events": [
            {"time_s": 0.0, "load_ohm": _NOM_R, "label": "soft_start"},
            {"time_s": _SS_SHORT_T, "load_ohm": _SHORT_R, "label": "short_during_ss"},
        ],
        "expected_phases": ["P1", "P2", "P3", "LATCH"],
    },
    "presets": {
        "open_loop_ideal": {
            "id": "open_loop_ideal",
            "vin_v": _VIN_NOM,
            "load_ohm": _NOM_R,
            "duty": 0.5,
            "temp_c": 25.0,
            "end_time_s": 0.002,
            "fault_start_s": None,
            "fault_ohm": None,
        },
        "closed_loop_ideal": {
            "id": "closed_loop_ideal",
            "vin_v": _VIN_NOM,
            "load_ohm": _NOM_R,
            "duty": SPEC["output"]["max_duty"],
            "temp_c": 25.0,
            "end_time_s": 0.060,
            "fault_start_s": 0.005,
            "fault_ohm": _SHORT_R,
        },
        "closed_loop_real": {
            "id": "closed_loop_real",
            "vin_v": _VIN_NOM,
            "load_ohm": _NOM_R,
            "duty": SPEC["output"]["max_duty"],
            "temp_c": 70.0,
            "end_time_s": 0.060,
            "fault_start_s": 0.005,
            "fault_ohm": _SHORT_R,
        },
    },
}
