from __future__ import annotations

from typing import Any

from catalog.common import ORIENT_DOWN, ORIENT_HORIZ, RailCursor, fmt_c_double, piecewise_points
from powersim.ir import CircuitBuilder, GateBus, Net, PowerBus, SenseBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec

_NATIVE_MODE = "native_imon"

_C_HEAD = "\n".join([
    '#include "simba_library.h"',
    "#include <math.h>",
])

_C_HELPERS = "\n".join([
    "static double clamp_d(double v, double lo, double hi) {",
    "    if (v < lo) return lo;",
    "    if (v > hi) return hi;",
    "    return v;",
    "}",
    "void initialize() {}",
])

_C_EPILOGUE = "\n".join([
    "void terminate() {}",
    "double next_discontinuity_event(double time, double time_step) {",
    "    (void)time;",
    "    (void)time_step;",
    "    return SIMBA_EVENT_TIME_UNDEFINED;",
    "}",
    "void* snapshot(snapshot_mode mode, void* p) {",
    "    (void)mode;",
    "    return p;",
    "}",
])


def _c_constants(items: list[tuple[str, float]]) -> str:
    return "\n".join(
        "static const double " + name + " = " + fmt_c_double(value) + ";" for name, value in items
    )


def _render_cc_ota(
    gm_s: float,
    i_max_a: float,
    threshold_v: float,
    clamp_hi_v: float,
    clamp_lo_v: float,
    rolloff_v: float,
    clamp_r_ohm: float,
) -> str:
    constants = _c_constants([
        ("GM", gm_s),
        ("I_MAX", i_max_a),
        ("THR", threshold_v),
        ("V_HI", clamp_hi_v),
        ("V_LO", clamp_lo_v),
        ("ROLL", rolloff_v),
        ("R_CL", clamp_r_ohm),
    ])
    body = "\n".join([
        "void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {",
        "    double v_isns = inputs[0];",
        "    double v_int = inputs[1];",
        "    double err = -v_isns - THR;",
        "    double i_o = I_MAX * tanh((GM * err) / I_MAX);",
        "    if (v_int > V_HI - ROLL && i_o > 0.0) i_o *= clamp_d((V_HI - v_int) / ROLL, 0.0, 1.0);",
        "    if (v_int < V_LO + ROLL && i_o < 0.0) i_o *= clamp_d((v_int - V_LO) / ROLL, 0.0, 1.0);",
        "    if (v_int > V_HI) i_o -= (v_int - V_HI) / R_CL;",
        "    else if (v_int < V_LO) i_o += (V_LO - v_int) / R_CL;",
        "    outputs[0] = i_o;",
        "    (void)time;",
        "    (void)time_step;",
        "}",
    ])
    return "\n".join([_C_HEAD, constants, _C_HELPERS, body, _C_EPILOGUE])


def _render_cv_ota(
    vref_v: float,
    gm_s: float,
    i_max_a: float,
    clamp_hi_v: float,
    clamp_lo_v: float,
    gate_v: float,
    offset_v: float,
    ceiling_v: float,
    floor_v: float,
    rolloff_v: float,
    clamp_r_ohm: float,
) -> str:
    constants = _c_constants([
        ("V_REF", vref_v),
        ("GM", gm_s),
        ("I_MAX", i_max_a),
        ("V_HI", clamp_hi_v),
        ("V_LO", clamp_lo_v),
        ("V_GATE", gate_v),
        ("V_OFS", offset_v),
        ("V_CEIL", ceiling_v),
        ("V_FLR", floor_v),
        ("ROLL", rolloff_v),
        ("R_CL", clamp_r_ohm),
    ])
    body = "\n".join([
        "void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {",
        "    double v_fb = inputs[0];",
        "    double v_int = inputs[1];",
        "    double v_comp = inputs[2];",
        "    double v_en = inputs[3];",
        "    double err = (v_en > 0.5) ? (v_fb - V_REF) : -V_REF;",
        "    double i_o = I_MAX * tanh((GM * err) / I_MAX);",
        "    double floor_v = (v_en > 0.5 && v_fb > V_GATE) ? fmin(V_CEIL, fmax(V_FLR, v_comp + V_OFS)) : V_LO;",
        "    if (v_int > V_HI - ROLL && i_o > 0.0) i_o *= clamp_d((V_HI - v_int) / ROLL, 0.0, 1.0);",
        "    if (v_int < floor_v + ROLL && i_o < 0.0) i_o *= clamp_d((v_int - floor_v) / ROLL, 0.0, 1.0);",
        "    if (v_int > V_HI) i_o -= (v_int - V_HI) / R_CL;",
        "    else if (v_int < floor_v) i_o += (floor_v - v_int) / R_CL;",
        "    outputs[0] = i_o;",
        "    (void)time;",
        "    (void)time_step;",
        "}",
    ])
    return "\n".join([_C_HEAD, constants, _C_HELPERS, body, _C_EPILOGUE])


def _pwl_vertex_matrix(
    events: tuple[Any, ...] | list[Any],
    initial_value: float,
    edge_s: float,
    end_time_s: float,
    hold_extension_s: float,
) -> list[list[float]]:
    if events and (hasattr(events[0], "time_s") or isinstance(events[0], dict)):
        return piecewise_points(initial_value, events, edge_s, end_time_s, hold_extension_s)
    points = [[float(item[0]), float(item[1])] for item in events]
    points.sort(key=lambda pt: pt[0])
    if not points:
        points = [[0.0, float(initial_value)]]
    elif points[0][0] > 0.0:
        points.insert(0, [0.0, float(initial_value)])
    ordered: list[list[float]] = [points[0]]
    for pt in points[1:]:
        t_val = pt[0]
        if t_val <= ordered[-1][0]:
            t_val = ordered[-1][0] + float(edge_s)
        ordered.append([t_val, pt[1]])
    last_time, last_value = ordered[-1]
    end_time = float(end_time_s) + float(hold_extension_s)
    if last_time < end_time:
        ordered.append([end_time, last_value])
    return ordered


def _foster_arrays(thermal_cfg: dict[str, Any], comp_id: str) -> tuple[list[float], list[float]]:
    for comp in thermal_cfg["components"]:
        if str(comp["id"]) == comp_id:
            r_vals = [float(v) for v in comp["r_th"]]
            c_vals = [float(v) for v in comp["c_th"]]
            return r_vals, [r * c for r, c in zip(r_vals, c_vals)]
    raise KeyError("missing thermal component " + comp_id)


def _c_array(name: str, values: list[float]) -> str:
    body = ", ".join(fmt_c_double(v) for v in values)
    return "static const double " + name + "[" + str(len(values)) + "] = {" + body + "};"


def _render_thermal_env_code(
    spec: ProjectSpec,
    profile: Any,
    bat_series_ohm: float,
    ina_gain: float,
    inject_impedances: bool,
    esr_center_scale: float,
    bat_center_scale: float,
) -> str:
    thermal_cfg = spec.analysis["thermal"]
    dm = thermal_cfg["dynamic_model"]
    plant_extra = spec.plant.extra
    elec = spec.electrical
    mos_r, mos_tau = _foster_arrays(thermal_cfg, "S_MAIN_MOSFET")
    dio_r, dio_tau = _foster_arrays(thermal_cfg, "D_FREE_SCHOTTKY")
    sbb_r, sbb_tau = _foster_arrays(thermal_cfg, "Q1_HO1_HS")
    n_mos = len(mos_r)
    n_dio = len(dio_r)
    n_sbb = len(sbb_r)

    constants = _c_constants([
        ("T_REF", float(dm["t_ref_c"])),
        ("ESR_COLD_SLOPE", float(dm["esr_cold_slope_per_c"])),
        ("ESR_HOT_SLOPE", float(dm["esr_hot_slope_per_c"])),
        ("ESR_MIN_SCALE", float(dm["esr_min_scale"])),
        ("ESR_MAX_SCALE", float(dm["esr_max_scale"])),
        ("DSON_TEMPCO", float(dm["dson_tempco_per_c"])),
        ("DSON_MIN_SCALE", float(dm["dson_min_scale"])),
        ("DSON_MAX_SCALE", float(dm["dson_max_scale"])),
        ("CU_TEMPCO", float(dm["cu_tempco_per_c"])),
        ("BAT_COLD_SLOPE", float(dm["bat_cold_slope_per_c"])),
        ("BAT_HOT_SLOPE", float(dm["bat_hot_slope_per_c"])),
        ("BAT_MIN_SCALE", float(dm["bat_min_scale"])),
        ("BAT_MAX_SCALE", float(dm["bat_max_scale"])),
        ("ESR_CENTER_SCALE", float(esr_center_scale)),
        ("BAT_CENTER_SCALE", float(bat_center_scale)),
        ("DIODE_VF_TEMPCO", float(dm["diode_vf_tempco_v_per_c"])),
        ("R_BUCK_DSON_BASE", float(profile.buck_switch_on_resistance_ohm)),
        ("R_BUCK_DCR_BASE", float(profile.output_inductor_dcr_ohm)),
        ("R_COUT_ESR_BASE", float(profile.output_capacitor_esr_ohm)),
        ("R_CBUS_ESR_BASE", float(profile.bus_capacitor_esr_ohm)),
        ("R_SBB_DSON_BASE", float(profile.switch_on_resistance_ohm)),
        ("R_SBB_DCR_BASE", float(profile.inductor_dcr_ohm)),
        ("R_BAT_BASE", float(bat_series_ohm)),
        ("DIODE_VF_BASE", float(profile.diode_forward_voltage_v)),
        ("DIODE_RD_BASE", float(profile.diode_resistance_ohm)),
        ("BUCK_TRF_S", float(plant_extra["buck_mosfet_tr_tf_s"])),
        ("BUCK_FSW_HZ", float(elec.buck_switching_frequency_hz)),
        ("SBB_TRF_S", float(plant_extra["mosfet_tr_s"]) + float(plant_extra["mosfet_tf_s"])),
        ("SBB_FSW_HZ", float(elec.switching_frequency_hz)),
        ("INA_SCALE_INV", 1.0 / (float(ina_gain) * float(profile.battery_shunt_resistance_ohm))),
    ])

    arrays = "\n".join([
        "#define N_MOS " + str(n_mos),
        "#define N_DIO " + str(n_dio),
        "#define N_SBB " + str(n_sbb),
        _c_array("MOS_R", mos_r),
        _c_array("MOS_TAU", mos_tau),
        _c_array("DIO_R", dio_r),
        _c_array("DIO_TAU", dio_tau),
        _c_array("SBB_R", sbb_r),
        _c_array("SBB_TAU", sbb_tau),
    ])

    if inject_impedances:
        input_lines = [
            "    double t_amb = inputs[0];",
            "    double i_buck = inputs[1];",
            "    double gate_v = inputs[2];",
            "    double i_cout = inputs[3];",
            "    double i_cbus = inputs[4];",
            "    double i_sbb = inputs[5];",
            "    double i_bat = inputs[6];",
            "    double vbus_avg = inputs[7];",
            "    double vout_avg = inputs[8];",
        ]
        loss_scale_lines = [
            "        double mos_r_eff = R_BUCK_DSON_BASE * dson_scale_mos;",
            "        double sbb_r_eff = R_SBB_DSON_BASE * dson_scale_sbb;",
            "        double dio_vf_eff = fmax(0.0, DIODE_VF_BASE + DIODE_VF_TEMPCO * (tj_dio - T_REF));",
        ]
        output_lines = [
            "    double dvf_dio = DIODE_VF_TEMPCO * (tj_dio - T_REF) * clamp_d(i_buck, 0.0, 1.0);",
            "    double dv_buck = sw_on ? (((dson_scale_mos - 1.0) * R_BUCK_DSON_BASE + (cu_scale - 1.0) * R_BUCK_DCR_BASE) * i_buck) : ((cu_scale - 1.0) * R_BUCK_DCR_BASE * i_buck + dvf_dio);",
            "    double dv_cout_esr = (esr_scale - ESR_CENTER_SCALE) * R_COUT_ESR_BASE * i_cout;",
            "    double dv_cbus_esr = (esr_scale - ESR_CENTER_SCALE) * R_CBUS_ESR_BASE * i_cbus;",
            "    double dv_sbb = (2.0 * (dson_scale_sbb - 1.0) * R_SBB_DSON_BASE + (cu_scale - 1.0) * R_SBB_DCR_BASE) * i_sbb;",
            "    double dv_bat = (r_bat_scale - BAT_CENTER_SCALE) * R_BAT_BASE * i_bat;",
            "    outputs[0] = dv_buck;",
            "    outputs[1] = dv_cout_esr;",
            "    outputs[2] = dv_cbus_esr;",
            "    outputs[3] = dv_sbb;",
            "    outputs[4] = dv_bat;",
            "    outputs[5] = esr_scale;",
            "    outputs[6] = dson_scale_mos;",
            "    outputs[7] = r_bat_scale;",
            "    outputs[8] = tj_mos;",
            "    outputs[9] = tj_dio;",
            "    outputs[10] = tj_sbb;",
            "    outputs[11] = vbus_avg - vout_avg;",
        ]
    else:
        input_lines = [
            "    double t_amb = inputs[0];",
            "    double i_buck = inputs[1];",
            "    double gate_v = inputs[2];",
            "    double ina_v = inputs[3];",
            "    double vbus_avg = inputs[4];",
            "    double vout_avg = inputs[5];",
            "    double vbat_avg = inputs[6];",
            "    double i_sbb = fabs(ina_v * INA_SCALE_INV) * fmax(1.0, vbus_avg / fmax(vbat_avg, 1.0));",
        ]
        loss_scale_lines = [
            "        double mos_r_eff = R_BUCK_DSON_BASE * clamp_d(1.0 + DSON_TEMPCO * (tj_mos - t_amb), DSON_MIN_SCALE, DSON_MAX_SCALE);",
            "        double sbb_r_eff = R_SBB_DSON_BASE * clamp_d(1.0 + DSON_TEMPCO * (tj_sbb - t_amb), DSON_MIN_SCALE, DSON_MAX_SCALE);",
            "        double dio_vf_eff = fmax(0.0, DIODE_VF_BASE + DIODE_VF_TEMPCO * (tj_dio - t_amb));",
        ]
        output_lines = [
            "    outputs[0] = esr_scale;",
            "    outputs[1] = dson_scale_mos;",
            "    outputs[2] = r_bat_scale;",
            "    outputs[3] = tj_mos;",
            "    outputs[4] = tj_dio;",
            "    outputs[5] = tj_sbb;",
            "    outputs[6] = vbus_avg - vout_avg;",
        ]

    body = "\n".join(
        [
            '#include "simba_library.h"',
            "#include <stdlib.h>",
            "#include <math.h>",
            constants,
            arrays,
            "typedef struct {",
            "    int initialized;",
            "    int prev_sw_on;",
            "    double last_time;",
            "    double last_edge_time;",
            "    double dT_mos[N_MOS];",
            "    double dT_dio[N_DIO];",
            "    double dT_sbb[N_SBB];",
            "} model_data;",
            "model_data data;",
            "static double clamp_d(double v, double lo, double hi) {",
            "    if (v < lo) return lo;",
            "    if (v > hi) return hi;",
            "    return v;",
            "}",
            "static double sum_arr(const double* a, int n) {",
            "    int k;",
            "    double s = 0.0;",
            "    for (k = 0; k < n; ++k) s += a[k];",
            "    return s;",
            "}",
            "static void step_foster(double* state, const double* r, const double* tau, int n, double p_w, double dt) {",
            "    int k;",
            "    for (k = 0; k < n; ++k) {",
            "        if (tau[k] > 0.0) {",
            "            double alpha = 1.0 - exp(-dt / tau[k]);",
            "            state[k] += (p_w * r[k] - state[k]) * alpha;",
            "        }",
            "    }",
            "}",
            "void initialize() {",
            "    int k;",
            "    data.initialized = 0;",
            "    data.prev_sw_on = 0;",
            "    data.last_time = 0.0;",
            "    data.last_edge_time = -1.0;",
            "    for (k = 0; k < N_MOS; ++k) data.dT_mos[k] = 0.0;",
            "    for (k = 0; k < N_DIO; ++k) data.dT_dio[k] = 0.0;",
            "    for (k = 0; k < N_SBB; ++k) data.dT_sbb[k] = 0.0;",
            "}",
            "void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {",
            "    (void)time_step;",
        ]
        + input_lines
        + [
            "    int sw_on = (gate_v > 0.5) ? 1 : 0;",
            "    double tj_mos = t_amb + sum_arr(data.dT_mos, N_MOS);",
            "    double tj_dio = t_amb + sum_arr(data.dT_dio, N_DIO);",
            "    double tj_sbb = t_amb + sum_arr(data.dT_sbb, N_SBB);",
            "    double esr_raw = (t_amb < T_REF) ? (1.0 + ESR_COLD_SLOPE * (T_REF - t_amb)) : (1.0 + ESR_HOT_SLOPE * (t_amb - T_REF));",
            "    double esr_scale = clamp_d(esr_raw, ESR_MIN_SCALE, ESR_MAX_SCALE);",
            "    double bat_raw = (t_amb < T_REF) ? (1.0 + BAT_COLD_SLOPE * (T_REF - t_amb)) : (1.0 + BAT_HOT_SLOPE * (t_amb - T_REF));",
            "    double r_bat_scale = clamp_d(bat_raw, BAT_MIN_SCALE, BAT_MAX_SCALE);",
            "    double cu_scale = clamp_d(1.0 + CU_TEMPCO * (t_amb - T_REF), ESR_MIN_SCALE, DSON_MAX_SCALE);",
            "    double dson_scale_mos = clamp_d(1.0 + DSON_TEMPCO * (tj_mos - T_REF), DSON_MIN_SCALE, DSON_MAX_SCALE);",
            "    double dson_scale_sbb = clamp_d(1.0 + DSON_TEMPCO * (tj_sbb - T_REF), DSON_MIN_SCALE, DSON_MAX_SCALE);",
            "    if (!data.initialized) {",
            "        data.initialized = 1;",
            "        data.last_time = time;",
            "        data.prev_sw_on = sw_on;",
            "        data.last_edge_time = -1.0;",
            "    }",
            "    double dt = time - data.last_time;",
            "    if (dt > 0.0) {",
            "        if (sw_on != data.prev_sw_on) {",
            "            data.last_edge_time = time;",
            "            data.prev_sw_on = sw_on;",
            "        }",
            "        int buck_sw = (data.last_edge_time >= 0.0 && (time - data.last_edge_time) < (2.0 / BUCK_FSW_HZ)) ? 1 : 0;",
        ]
        + loss_scale_lines
        + [
            "        double p_mos = (sw_on ? (i_buck * i_buck * mos_r_eff) : 0.0) + (buck_sw ? (0.5 * fmax(vbus_avg, 0.0) * fabs(i_buck) * BUCK_TRF_S * BUCK_FSW_HZ) : 0.0);",
            "        double p_dio = (!sw_on && i_buck > 0.0) ? (dio_vf_eff * i_buck + i_buck * i_buck * DIODE_RD_BASE) : 0.0;",
            "        double p_sbb = (i_sbb * i_sbb * sbb_r_eff) + ((fabs(i_sbb) > 0.5) ? (0.5 * fmax(vbus_avg, 0.0) * fabs(i_sbb) * SBB_TRF_S * SBB_FSW_HZ) : 0.0);",
            "        step_foster(data.dT_mos, MOS_R, MOS_TAU, N_MOS, p_mos, dt);",
            "        step_foster(data.dT_dio, DIO_R, DIO_TAU, N_DIO, p_dio, dt);",
            "        step_foster(data.dT_sbb, SBB_R, SBB_TAU, N_SBB, p_sbb, dt);",
            "        data.last_time = time;",
            "        tj_mos = t_amb + sum_arr(data.dT_mos, N_MOS);",
            "        tj_dio = t_amb + sum_arr(data.dT_dio, N_DIO);",
            "        tj_sbb = t_amb + sum_arr(data.dT_sbb, N_SBB);",
            "        dson_scale_mos = clamp_d(1.0 + DSON_TEMPCO * (tj_mos - T_REF), DSON_MIN_SCALE, DSON_MAX_SCALE);",
            "        dson_scale_sbb = clamp_d(1.0 + DSON_TEMPCO * (tj_sbb - T_REF), DSON_MIN_SCALE, DSON_MAX_SCALE);",
            "    }",
        ]
        + output_lines
        + [
            "}",
            "void terminate() {}",
            "double next_discontinuity_event(double time, double time_step) {",
            "    (void)time;",
            "    (void)time_step;",
            "    return SIMBA_EVENT_TIME_UNDEFINED;",
            "}",
            "void* snapshot(snapshot_mode mode, void* snapshot_ptr) {",
            "    model_data* model_data_ptr;",
            "    switch (mode) {",
            "        case SNAPSHOT_CREATE:",
            "            model_data_ptr = (model_data*)malloc(sizeof(model_data));",
            "            if (model_data_ptr == 0) return 0;",
            "            *model_data_ptr = data;",
            "            return (void*)model_data_ptr;",
            "        case SNAPSHOT_UPDATE:",
            "            model_data_ptr = (model_data*)snapshot_ptr;",
            "            *model_data_ptr = data;",
            "            return snapshot_ptr;",
            "        case SNAPSHOT_LOAD:",
            "            model_data_ptr = (model_data*)snapshot_ptr;",
            "            data = *model_data_ptr;",
            "            return snapshot_ptr;",
            "        case SNAPSHOT_DELETE:",
            "            free(snapshot_ptr);",
            "            return 0;",
            "    }",
            "    return 0;",
            "}",
        ]
    )
    return body


def _start_in_charge(scenario: ScenarioSpec) -> bool:
    if scenario.mode == "charge":
        return True
    if scenario.mode == "bidirectional":
        return float(scenario.params.get("initial_mode_code", 1.0)) < (1.0 + 2.0) * 0.5
    return False


def _cv_enable_matrix(spec: ProjectSpec, scenario: ScenarioSpec) -> list[list[float]]:
    half_code = (1.0 + 2.0) * 0.5
    events = [
        {"time_s": ev.time_s, "value": 1.0 if float(ev.value) < half_code else 0.0}
        for ev in scenario.mode_events
    ]
    return piecewise_points(
        1.0 if _start_in_charge(scenario) else 0.0,
        events,
        spec.control.event_edge_s,
        scenario.end_time_s,
        spec.control.piecewise_hold_extension_s,
    )


def _probe(
    builder: CircuitBuilder,
    key: str,
    positive: Net,
    negative: Net,
    out: Net,
    gain: float,
    sampling_zero: float,
    position: tuple[int, int] | None = None,
) -> None:
    builder.add_device(
        key,
        "differential_voltage_probe",
        {"Gain": gain, "SamplingTime": sampling_zero},
        pins={"P": positive, "N": negative, "Out": out},
        position=position,
        anchor_pin="P" if position is not None else None,
        section="afe",
    )


def _build_override_chain(
    builder: CircuitBuilder,
    prefix: str,
    internal: Net,
    comp: Net,
    gnd: Net,
    current_cmd: Net,
    internal_meas: Net,
    r_loop_ohm: float,
    c1_f: float,
    c2_f: float,
    r_iso_ohm: float,
    diode_vf_v: float,
    diode_rd_ohm: float,
    init_v: float,
    x_start: int,
    y_rail: int,
) -> None:
    mid = builder.power(prefix.lower() + "_mid")
    buf = builder.power(prefix.lower() + "_buf")
    anode = builder.power(prefix.lower() + "_ano")
    builder.add_device(
        "CCS_" + prefix,
        "controlled_current_source",
        pins={"P": internal, "N": gnd, "In": current_cmd},
        position=(x_start, y_rail),
        anchor_pin="P",
        section="afe",
    )
    builder.add_device(
        "C_" + prefix + "2",
        "capacitor",
        {"Value": c2_f, "Vinit": init_v},
        position=(x_start + 8, y_rail + 4),
        rotation=ORIENT_DOWN,
        anchor_pin="P",
        pins={"P": internal, "N": gnd},
        section="afe",
    )
    builder.add_device(
        "R_" + prefix,
        "resistor",
        {"Value": r_loop_ohm},
        pins={"P": internal, "N": mid},
        position=(x_start + 12, y_rail),
        anchor_pin="P",
        section="afe",
    )
    builder.add_device(
        "C_" + prefix + "1",
        "capacitor",
        {"Value": c1_f, "Vinit": init_v},
        pins={"P": mid, "N": gnd},
        position=(x_start + 22, y_rail + 4),
        rotation=ORIENT_DOWN,
        anchor_pin="P",
        section="afe",
    )
    builder.add_device(
        "BUF_" + prefix,
        "controlled_voltage_source",
        pins={"P": buf, "N": gnd, "In": internal_meas},
        position=(x_start + 34, y_rail),
        anchor_pin="P",
        section="afe",
    )
    builder.add_device(
        "R_" + prefix + "_ISO",
        "resistor",
        {"Value": r_iso_ohm},
        pins={"P": buf, "N": anode},
        position=(x_start + 40, y_rail),
        anchor_pin="P",
        section="afe",
    )
    builder.add_device(
        "D_" + prefix,
        "ideal_diode",
        {"Vf": diode_vf_v, "Rd": diode_rd_ohm},
        pins={"Anode": anode, "Cathode": comp},
        position=(x_start + 50, y_rail),
        anchor_pin="Anode",
        section="afe",
    )


def build_ups_4sbb_buck_ocp_open_loop_afe(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    power_bus: PowerBus,
) -> tuple[SenseBus, GateBus]:
    _ = scenario
    profile = spec.component_profiles[stage.component_profile]
    layout = power_bus.metadata.get("layout", {})
    rail_y = int(layout.get("rail_y", 30))
    x_shunt = int(layout.get("x_shunt_start", 190))
    buck_ind_out = power_bus.node("buck_inductor_out")
    buck_vout = power_bus.port("vout")
    builder.add_device(
        "R_shunt",
        "resistor",
        {"Value": profile.shunt_resistance_ohm},
        pins={"P": buck_ind_out, "N": buck_vout},
        position=(x_shunt, rail_y),
        anchor_pin="P",
        section="power",
    )
    ho1 = builder.net("ol_ho1")
    lo1 = builder.net("ol_lo1")
    lo2 = builder.net("ol_lo2")
    ho2 = builder.net("ol_ho2")
    buck_gate = builder.net("ol_buck_gate")
    for ch, gate_net in (("ho1", ho1), ("lo1", lo1), ("lo2", lo2), ("ho2", ho2), ("buck_main", buck_gate)):
        dev_key, pin_name = power_bus.gate_target(ch)
        builder.connect(gate_net, dev_key, pin_name)
    return (
        SenseBus(nets={"gnd": power_bus.gnd}, metadata={"layout": dict(layout)}),
        GateBus(channels={"ho1": ho1, "lo1": lo1, "lo2": lo2, "ho2": ho2, "buck_main": buck_gate}),
    )


def build_ups_4sbb_buck_ocp_afe(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    power_bus: PowerBus,
) -> tuple[SenseBus, GateBus]:
    elec = spec.electrical
    ctrl = spec.control
    prot = spec.protection
    x = ctrl.extra
    plant_extra = spec.plant.extra
    profile = spec.component_profiles[stage.component_profile]
    battery = elec.battery
    layout = power_bus.metadata.get("layout", {})
    rail_y = int(layout.get("rail_y", 30))
    x_shunt = int(layout.get("x_shunt_start", 190))
    ic_x = int(layout.get("ic_x", 46))
    ic_y = int(layout.get("ic_y", 86))
    sampling_zero = float(ctrl.continuous_sampling_time)
    vcc_supply = float(x["ic_vcc_supply_v"])
    cold_start = bool(scenario.params.get("cold_start", False))
    init_vcomp = power_bus.initial("vcomp_v")
    init_vbat = power_bus.initial("vbat_v")
    init_vbus = power_bus.initial("vbus_v")
    init_buck_vout = power_bus.initial("buck_vout_v")
    init_buck_il = power_bus.initial("buck_il_a")
    diode_vf = float(x["override_diode_vf_v"])
    diode_rd = float(x["override_diode_rd_ohm"])
    rolloff = float(x["ota_rolloff_v"])
    clamp_r = float(x["ota_clamp_r_ohm"])
    cc_mode = str(scenario.params.get("cc_mode", x["cc_architecture"]))

    gnd = power_bus.gnd
    vbat = power_bus.port("vbat")
    vbus = power_bus.port("vbus")
    mains_in = power_bus.port("mains_in")
    buck_vout = power_bus.port("vout")
    isns_p = power_bus.node("isns_p")
    vin = power_bus.node("vin")
    sw1 = power_bus.node("sw1")
    cs_l = power_bus.node("cs_l")
    sw2 = power_bus.node("sw2")
    buck_ind_out = power_bus.node("buck_inductor_out")

    bias_ok = str(elec.extra.get("bias_connection", "vout_bus")) == "vout_bus"
    en_uvlo = builder.power("en_uvlo")
    ss_atrk = builder.power("ss_atrk")
    dtrk = builder.power("dtrk")
    fb = builder.power("fb")
    comp = builder.power("comp")
    comp_mid = builder.power("comp_mid")
    imonout = builder.power("imonout")
    rt = builder.power("rt")
    slope = builder.power("slope")
    cfg = builder.power("cfg")
    mode = builder.power("mode")
    sync = builder.power("sync")
    nflt = builder.power("nflt")
    vcc = builder.power("vcc")
    csa = builder.power("csa")
    csb = builder.power("csb")
    hb1 = builder.power("hb1")
    hb2 = builder.power("hb2")
    ho1_ll = builder.power("ho1_ll")
    ho2_ll = builder.power("ho2_ll")
    bias = vbus if bias_ok else vin

    builder.add_device("R_UVLO_TOP", "resistor", {"Value": x["r_uvlo_top_ohm"]}, pins={"P": vin, "N": en_uvlo}, position=(8, 86), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    builder.add_device("R_UVLO_BOT", "resistor", {"Value": x["r_uvlo_bot_ohm"]}, pins={"P": en_uvlo, "N": gnd}, position=(8, 94), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")

    builder.add_device("R_FB_TOP", "resistor", {"Value": x["r_fb_top_ohm"]}, pins={"P": vbus, "N": fb}, position=(18, 86), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    builder.add_device("R_FB_BOT", "resistor", {"Value": x["r_fb_bot_ohm"]}, pins={"P": fb, "N": gnd}, position=(18, 94), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")

    builder.add_device("R_C1", "resistor", {"Value": x["r_c1_ohm"]}, pins={"P": comp, "N": comp_mid}, position=(28, 86), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    builder.add_device("C_C1", "capacitor", {"Value": x["c_c1_f"], "Vinit": init_vcomp}, pins={"P": comp_mid, "N": gnd}, position=(28, 94), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    builder.add_device("C_C2", "capacitor", {"Value": x["c_c2_f"], "Vinit": init_vcomp}, pins={"P": comp, "N": gnd}, position=(34, 94), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")

    rail_init = 0.0 if cold_start else vcc_supply
    builder.add_device("C_SS", "capacitor", {"Value": x["c_ss_f"], "Vinit": rail_init}, pins={"P": ss_atrk, "N": gnd}, position=(8, 114), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    builder.add_device("C_VCC", "capacitor", {"Value": plant_extra["c_vcc_f"], "Vinit": rail_init}, pins={"P": vcc, "N": gnd}, position=(16, 114), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    builder.add_device("R_RT", "resistor", {"Value": x["r_rt_ohm"]}, pins={"P": rt, "N": gnd}, position=(24, 114), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    builder.add_device("R_SLOPE", "resistor", {"Value": x["r_slope_ohm"]}, pins={"P": slope, "N": gnd}, position=(32, 114), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    r_cfg = float(scenario.params.get("r_cfg_ohm", x["r_cfg_ohm"]))
    builder.add_device("R_CFG", "resistor", {"Value": r_cfg}, pins={"P": cfg, "N": gnd}, position=(8, 134), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")

    builder.add_device("R_NFLT_PU", "resistor", {"Value": x["r_nflt_pullup_ohm"]}, pins={"P": vcc, "N": nflt}, position=(18, 134), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    nflt_meas = builder.net("nflt_meas")
    builder.add_device("VP_NFLT", "voltage_probe", {"Gain": ctrl.voltage_probe_gain, "SamplingTime": sampling_zero}, pins={"P": nflt, "Out": nflt_meas}, position=(24, 140), anchor_pin="P", section="afe")
    builder.add_device("SCOPE_nflt", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": nflt_meas}, position=(32, 140), anchor_pin="In", section="afe")

    bst_init = 0.0 if cold_start else vcc_supply - float(x["ic_bst_diode_vf_v"])
    builder.add_device("C_BST1", "capacitor", {"Value": plant_extra["c_bst_f"], "Vinit": bst_init}, pins={"P": hb1, "N": sw1}, position=(92, 88), anchor_pin="P", section="afe")
    builder.add_device("C_BST2", "capacitor", {"Value": plant_extra["c_bst_f"], "Vinit": bst_init}, pins={"P": hb2, "N": sw2}, position=(112, 88), anchor_pin="P", section="afe")

    builder.add_device("R_DIFF1", "resistor", {"Value": x["r_diff1_ohm"]}, pins={"P": sw1, "N": csa}, position=(92, 98), anchor_pin="P", section="afe")
    builder.add_device("C_DIFF", "capacitor", {"Value": x["c_diff_f"], "Vinit": 0.0}, pins={"P": csa, "N": csb}, position=(102, 98), anchor_pin="P", section="afe")
    builder.add_device("R_DIFF2", "resistor", {"Value": x["r_diff2_ohm"]}, pins={"P": cs_l, "N": csb}, position=(112, 98), flip_h=True, anchor_pin="N", section="afe")

    builder.add_device("R_HO1_LL", "resistor", {"Value": elec.inactive_branch_resistance_ohm}, pins={"P": ho1_ll, "N": gnd}, position=(94, 108), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    builder.add_device("R_HO2_LL", "resistor", {"Value": elec.inactive_branch_resistance_ohm}, pins={"P": ho2_ll, "N": gnd}, position=(104, 108), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")

    ina_gain = float(scenario.params.get("ina_gain_v_per_v", x["ina_gain_v_per_v"]))
    ina_out = builder.net("ina_out")
    _probe(builder, "INA_GAIN", isns_p, vin, ina_out, ina_gain, sampling_zero, position=(114, 118))

    if cc_mode == _NATIVE_MODE:
        isnsp = builder.power("isnsp")
        isnsn = builder.power("isnsn")
        cm_level = builder.net("isns_cm_level")
        builder.add_device(
            "K_ISNS_CM",
            "constant",
            {"Value": float(scenario.params.get("isns_cm_v", vcc_supply * 0.5)), "SamplingTime": sampling_zero},
            pins={"Out": cm_level},
            position=(92, 128),
            anchor_pin="Out",
            section="afe",
        )
        builder.add_device("V_ISNSN_CM", "controlled_voltage_source", pins={"P": isnsn, "N": gnd, "In": cm_level}, position=(102, 124), anchor_pin="P", section="afe")
        builder.add_device("V_ISNSP_DIFF", "controlled_voltage_source", pins={"P": isnsp, "N": isnsn, "In": ina_out}, position=(116, 124), anchor_pin="P", section="afe")
        imon_mid = builder.power("imon_mid")
        builder.add_device("R_IMON", "resistor", {"Value": x["r_imon_ohm"]}, pins={"P": imonout, "N": imon_mid}, position=(8, 152), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
        builder.add_device("C_IMON1", "capacitor", {"Value": x["c_imon1_f"], "Vinit": init_vcomp}, pins={"P": imon_mid, "N": gnd}, position=(8, 160), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
        builder.add_device("C_IMON2", "capacitor", {"Value": x["c_imon2_f"], "Vinit": init_vcomp}, pins={"P": imonout, "N": gnd}, position=(16, 160), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    else:
        isnsp = isns_p
        isnsn = vin
        builder.add_device("R_IMON", "resistor", {"Value": x["r_imon_mon_ohm"]}, pins={"P": imonout, "N": gnd}, position=(8, 152), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
        builder.add_device("C_IMON2", "capacitor", {"Value": x["c_imon2_f"], "Vinit": 0.0}, pins={"P": imonout, "N": gnd}, position=(16, 152), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")

        charge_limit_a = (
            float(scenario.charge_current_limit_a)
            if scenario.charge_current_limit_a is not None
            else float(battery.max_charge_current_a)
        )
        cc_threshold = float(x["cc_vref_v"]) * charge_limit_a / float(battery.max_charge_current_a)
        cc_int = builder.power("cc_int")
        cc_int_meas = builder.net("cc_int_meas")
        cc_current = builder.net("cc_current")
        cc_init = (init_vcomp + diode_vf) if _start_in_charge(scenario) else float(x["cc_clamp_lo_v"])
        _probe(builder, "VP_CCINT", cc_int, gnd, cc_int_meas, 1.0, sampling_zero, position=(20, 206))
        builder.add_device(
            "CC_OTA",
            "c_code",
            {
                "NumberOfInputs": 2,
                "NumberOfOutputs": 1,
                "SamplingTime": sampling_zero,
                "Code": _render_cc_ota(
                    float(x["cc_gm_s"]),
                    float(x["cc_i_max_a"]),
                    cc_threshold,
                    float(x["cc_clamp_hi_v"]),
                    float(x["cc_clamp_lo_v"]),
                    rolloff,
                    clamp_r,
                ),
            },
            pins={"inputs[0]": ina_out, "inputs[1]": cc_int_meas, "outputs[0]": cc_current},
            position=(42, 202),
            section="afe",
        )
        _build_override_chain(
            builder,
            "CC",
            cc_int,
            comp,
            gnd,
            cc_current,
            cc_int_meas,
            float(x["r_cc_ohm"]),
            float(x["c_cc1_f"]),
            float(x["c_cc2_f"]),
            float(x["r_cc_iso_ohm"]),
            diode_vf,
            diode_rd,
            cc_init,
            x_start=64,
            y_rail=204,
        )

    boost_select = scenario.charge_voltage_target_v is not None and float(scenario.charge_voltage_target_v) > (
        float(battery.float_voltage_v) + float(battery.max_charge_voltage_v)
    ) * 0.5
    cv_top = float(x["r_cv_top_boost_ohm"] if boost_select else x["r_cv_top_float_ohm"])
    cv_bot = float(x["r_cv_bot_boost_ohm"] if boost_select else x["r_cv_bot_float_ohm"])
    vbat_div = builder.power("vbat_div")
    cv_int = builder.power("cv_int")
    cv_fb_meas = builder.net("cv_fb_meas")
    cv_int_meas = builder.net("cv_int_meas")
    cv_comp_meas = builder.net("cv_comp_meas")
    cv_enable = builder.net("cv_enable")
    cv_current = builder.net("cv_current")
    builder.add_device("R_CV_TOP", "resistor", {"Value": cv_top}, pins={"P": vbat, "N": vbat_div}, position=(8, 174), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    builder.add_device("R_CV_BOT", "resistor", {"Value": cv_bot}, pins={"P": vbat_div, "N": gnd}, position=(8, 182), rotation=ORIENT_DOWN, anchor_pin="P", section="afe")
    cv_vref = float(x["cv_vref_v"])
    cv_gate = float(x["cv_aw_gate_frac"]) * cv_vref
    fb_start = init_vbat * cv_bot / (cv_top + cv_bot)
    if _start_in_charge(scenario) and fb_start > cv_gate:
        cv_init = min(
            float(x["cv_aw_ceiling_v"]),
            max(float(x["cv_aw_floor_v"]), init_vcomp + float(x["cv_aw_offset_v"])),
        )
    else:
        cv_init = float(x["cv_clamp_lo_v"])
    _probe(builder, "VP_CVFB", vbat_div, gnd, cv_fb_meas, 1.0, sampling_zero, position=(20, 174))
    _probe(builder, "VP_CVINT", cv_int, gnd, cv_int_meas, 1.0, sampling_zero, position=(20, 180))
    _probe(builder, "VP_COMP_TRK", comp, gnd, cv_comp_meas, 1.0, sampling_zero, position=(20, 186))
    builder.add_device(
        "PWL_CV_EN",
        "piecewise_linear",
        {"TimeValueMatrix": _cv_enable_matrix(spec, scenario), "SamplingTime": sampling_zero},
        pins={"Out": cv_enable},
        position=(28, 192),
        anchor_pin="Out",
        section="afe",
    )
    builder.add_device(
        "CV_OTA",
        "c_code",
        {
            "NumberOfInputs": 4,
            "NumberOfOutputs": 1,
            "SamplingTime": sampling_zero,
            "Code": _render_cv_ota(
                cv_vref,
                float(x["cv_gm_s"]),
                float(x["cv_i_max_a"]),
                float(x["cv_clamp_hi_v"]),
                float(x["cv_clamp_lo_v"]),
                cv_gate,
                float(x["cv_aw_offset_v"]),
                float(x["cv_aw_ceiling_v"]),
                float(x["cv_aw_floor_v"]),
                rolloff,
                clamp_r,
            ),
        },
        pins={
            "inputs[0]": cv_fb_meas,
            "inputs[1]": cv_int_meas,
            "inputs[2]": cv_comp_meas,
            "inputs[3]": cv_enable,
            "outputs[0]": cv_current,
        },
        position=(42, 174),
        section="afe",
    )
    _build_override_chain(
        builder,
        "CV",
        cv_int,
        comp,
        gnd,
        cv_current,
        cv_int_meas,
        float(x["r_cv_ohm"]),
        float(x["c_cv1_f"]),
        float(x["c_cv2_f"]),
        float(x["r_cv_iso_ohm"]),
        diode_vf,
        diode_rd,
        cv_init,
        x_start=64,
        y_rail=176,
    )

    fsw_buck = float(elec.buck_switching_frequency_hz)
    fsw_sbb = float(elec.switching_frequency_hz)
    has_shunt_l = float(profile.shunt_inductance_h) > 0.0
    shunt_series = builder.power("buck_shunt_series")
    shunt_probe = builder.power("buck_shunt_probe") if has_shunt_l else shunt_series
    raw_il = builder.net("buck_raw_current")
    raw_vbus = builder.net("buck_raw_vbus")
    raw_vout = builder.net("buck_raw_vout")
    raw_vbat = builder.net("ups_raw_vbat")
    v_mains_sense = builder.net("ups_v_mains_sense")
    v_imon_ctrl = builder.net("ups_v_imon_ctrl")
    avg_il = builder.net("buck_avg_current")
    avg_vbus = builder.net("buck_avg_vbus")
    avg_vout = builder.net("buck_avg_vout")
    avg_vbat = builder.net("ups_avg_vbat")

    shunt_rail = RailCursor(x_shunt, rail_y, series_gap=4)
    shunt_rail.place_series(
        builder,
        "R_shunt",
        "resistor",
        {"Value": profile.shunt_resistance_ohm},
        pins={"P": buck_ind_out, "N": shunt_series},
        section="power",
    )
    if has_shunt_l:
        shunt_rail.place_series(
            builder,
            "L_shunt",
            "inductor",
            {"Value": profile.shunt_inductance_h, "Iinit": init_buck_il},
            pins={"P": shunt_series, "N": shunt_probe},
            section="power",
        )
    shunt_rail.place_series(
        builder,
        "I_probe",
        "current_probe",
        {"Gain": ctrl.current_probe_gain, "SamplingTime": sampling_zero},
        pins={"P": shunt_probe, "N": buck_vout, "Out": raw_il},
        width=4,
        section="power",
    )

    builder.add_device("AVG_iL", "average", {"Frequency": fsw_buck, "Initial": init_buck_il, "SamplingTime": sampling_zero}, pins={"In": raw_il, "Out": avg_il}, position=(162, 78), anchor_pin="In", section="afe")
    builder.add_device("VP_in", "voltage_probe", {"Gain": ctrl.voltage_probe_gain, "SamplingTime": sampling_zero}, pins={"P": vbus, "Out": raw_vbus}, position=(148, 90), anchor_pin="P", section="afe")
    builder.add_device("AVG_vbus", "average", {"Frequency": fsw_buck, "Initial": init_vbus, "SamplingTime": sampling_zero}, pins={"In": raw_vbus, "Out": avg_vbus}, position=(162, 90), anchor_pin="In", section="afe")
    builder.add_device("VP_out", "voltage_probe", {"Gain": ctrl.voltage_probe_gain, "SamplingTime": sampling_zero}, pins={"P": buck_vout, "Out": raw_vout}, position=(148, 102), anchor_pin="P", section="afe")
    builder.add_device("AVG_vout", "average", {"Frequency": fsw_buck, "Initial": init_buck_vout, "SamplingTime": sampling_zero}, pins={"In": raw_vout, "Out": avg_vout}, position=(162, 102), anchor_pin="In", section="afe")
    builder.add_device("VP_bat", "voltage_probe", {"Gain": ctrl.voltage_probe_gain, "SamplingTime": sampling_zero}, pins={"P": vbat, "Out": raw_vbat}, position=(148, 114), anchor_pin="P", section="afe")
    builder.add_device("AVG_vbat", "average", {"Frequency": fsw_sbb, "Initial": init_vbat, "SamplingTime": sampling_zero}, pins={"In": raw_vbat, "Out": avg_vbat}, position=(162, 114), anchor_pin="In", section="afe")
    builder.add_device("VP_mains", "voltage_probe", {"Gain": ctrl.voltage_probe_gain, "SamplingTime": sampling_zero}, pins={"P": mains_in, "Out": v_mains_sense}, position=(148, 126), anchor_pin="P", section="afe")
    builder.add_device("VP_imon_ctrl", "voltage_probe", {"Gain": ctrl.voltage_probe_gain, "SamplingTime": sampling_zero}, pins={"P": imonout, "Out": v_imon_ctrl}, position=(148, 138), anchor_pin="P", section="afe")

    buck_duty = builder.net("buck_duty_cmd")
    buck_enable = builder.net("buck_enable_cmd")
    pwm_freq = builder.net("buck_pwm_freq")
    pwm_phase = builder.net("buck_pwm_phase")
    pwm_raw = builder.net("buck_pwm_raw")
    pwm_enabled = builder.net("buck_pwm_enabled")
    oc_thresh = builder.net("buck_oc_thresh")
    oc_trip = builder.net("buck_oc_trip")
    oc_release_net = builder.net("buck_oc_release")
    oc_on = float(prot.hardware_comparator_on_current_a)
    oc_release = float(prot.hardware_comparator_release_current_a)

    builder.add_device("K_PWM_FREQ", "constant", {"Value": fsw_buck, "SamplingTime": sampling_zero}, pins={"Out": pwm_freq}, position=(142, 187), anchor_pin="Out", section="afe")
    builder.add_device("K_PWM_PHASE", "constant", {"Value": ctrl.pwm_carrier_phase_shift, "SamplingTime": sampling_zero}, pins={"Out": pwm_phase}, position=(142, 193), anchor_pin="Out", section="afe")
    builder.add_device("PWM_gen", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, pins={"Frequency": pwm_freq, "PhaseShift": pwm_phase, "DutyCycle": buck_duty, "Out": pwm_raw}, position=(154, 187), anchor_pin="Frequency", section="afe")
    builder.add_device("AND_pwm_enable", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_raw, "In2": buck_enable, "Out": pwm_enabled}, position=(174, 189), anchor_pin="In1", section="afe")
    builder.add_device("K_OC", "constant", {"Value": (oc_on + oc_release) * 0.5, "SamplingTime": sampling_zero}, pins={"Out": oc_thresh}, position=(158, 206), anchor_pin="Out", section="afe")
    builder.add_device("CMP_oc", "hysteresis_comparator", {"Hysteresis": oc_on - oc_release, "SamplingTime": sampling_zero}, pins={"In1": raw_il, "In2": oc_thresh, "Out": oc_trip}, position=(168, 204), anchor_pin="In1", section="afe")
    builder.add_device("NOT_oc", "not_gate", {"SamplingTime": sampling_zero}, pins={"In": oc_trip, "Out": oc_release_net}, position=(180, 205), anchor_pin="In", section="afe")

    gate_cmd = builder.net("buck_gate_command")
    if bool(profile.include_gate_drive_dynamics):
        gate_unfiltered = builder.net("buck_gate_unfiltered")
        builder.add_device("AND_gate_oc", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_enabled, "In2": oc_release_net, "Out": gate_unfiltered}, position=(192, 190), anchor_pin="In1", section="afe")
        builder.add_device("GATE_DRIVE", "first_order_transfer_function", {"K": 1.0, "Tau": profile.gate_drive_time_constant_s, "SamplingTime": sampling_zero}, pins={"In": gate_unfiltered, "Out": gate_cmd}, position=(204, 191), anchor_pin="In", section="afe")
        gate_scope_x = 216
    else:
        builder.add_device("AND_gate_oc", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_enabled, "In2": oc_release_net, "Out": gate_cmd}, position=(192, 190), anchor_pin="In1", section="afe")
        gate_scope_x = 206

    gate_target_device, gate_target_pin = power_bus.gate_target("buck_main")
    builder.connect(gate_cmd, gate_target_device, gate_target_pin)
    builder.add_device("SCOPE_gate", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": gate_cmd}, position=(gate_scope_x, 191), anchor_pin="In", section="afe")
    builder.add_signal("gate", "SCOPE_gate - Value", "1")

    if stage.include_stress_signals:
        builder.add_device("SCOPE_raw_iL", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": raw_il}, position=(236, 188), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_oc_trip", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": oc_trip}, position=(236, 196), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_oc_release", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": oc_release_net}, position=(236, 204), anchor_pin="In", section="afe")
        builder.add_signal("raw_current", "SCOPE_raw_iL - Value", "A")
        builder.add_signal("hardware_oc_trip", "SCOPE_oc_trip - Value", "1")
        builder.add_signal("hardware_oc_release", "SCOPE_oc_release - Value", "1")

    thermal_nets = power_bus.metadata.get("thermal_nets")
    dyn_temp = thermal_nets is not None
    therm_telem = bool(
        getattr(scenario, "enable_thermal_telemetry", False)
        or scenario.params.get("enable_thermal_telemetry", False)
    )
    if stage.include_power_diagnostics or dyn_temp or therm_telem:
        builder.add_device("SCOPE_vbus_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": raw_vbus}, position=(216, 90), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_vout_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": raw_vout}, position=(216, 102), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_vbat_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": raw_vbat}, position=(216, 114), anchor_pin="In", section="afe")
        builder.add_signal("vbus_node_voltage", "SCOPE_vbus_node - Value", "V")
        builder.add_signal("vout_node_voltage", "SCOPE_vout_node - Value", "V")
        builder.add_signal("vbat_node_voltage", "SCOPE_vbat_node - Value", "V")

    if dyn_temp or therm_telem:
        ts_telem = 1.0 / float(elec.control_update_frequency_hz)
        dm = spec.analysis["thermal"]["dynamic_model"]
        t_amb_init = float(scenario.ambient_temp_c) if scenario.ambient_temp_c is not None else float(dm["t_ref_c"])
        t_amb_events = scenario.ambient_temp_pwl_events or scenario.params.get("ambient_temp_pwl_events", ())
        t_amb_net = builder.net("th_t_amb")
        if t_amb_events:
            t_amb_matrix = _pwl_vertex_matrix(
                t_amb_events,
                t_amb_init,
                ctrl.event_edge_s,
                scenario.end_time_s,
                ctrl.piecewise_hold_extension_s,
            )
            builder.add_device(
                "PWL_TAMB",
                "piecewise_linear",
                {"TimeValueMatrix": t_amb_matrix, "SamplingTime": sampling_zero},
                pins={"Out": t_amb_net},
                position=(138, 228),
                anchor_pin="Out",
                section="afe",
            )
        else:
            builder.add_device(
                "K_TAMB",
                "constant",
                {"Value": t_amb_init, "SamplingTime": sampling_zero},
                pins={"Out": t_amb_net},
                position=(138, 228),
                anchor_pin="Out",
                section="afe",
            )

        esr_scale_net = builder.net("th_esr_scale")
        rdson_scale_net = builder.net("th_rdson_scale")
        rbat_scale_net = builder.net("th_rbat_scale")
        tj_mos_net = builder.net("th_tj_mosfet")
        tj_dio_net = builder.net("th_tj_diode")
        tj_sbb_net = builder.net("th_tj_sbb")
        bus_drop_net = builder.net("th_bus_out_drop")
        bat_series_ohm = float(power_bus.metadata.get("bat_series_ohm", profile.battery_internal_resistance_ohm))
        esr_center = float(power_bus.metadata.get("thermal_esr_center", 1.0))
        bat_center = float(power_bus.metadata.get("thermal_bat_center", 1.0))
        therm_code = _render_thermal_env_code(
            spec,
            profile,
            bat_series_ohm,
            ina_gain,
            inject_impedances=dyn_temp,
            esr_center_scale=esr_center,
            bat_center_scale=bat_center,
        )

        if dyn_temp:
            therm_pins = {
                "inputs[0]": t_amb_net,
                "inputs[1]": raw_il,
                "inputs[2]": gate_cmd,
                "inputs[3]": thermal_nets["i_cout"],
                "inputs[4]": thermal_nets["i_cbus"],
                "inputs[5]": thermal_nets["i_sbb"],
                "inputs[6]": thermal_nets["i_bat"],
                "inputs[7]": avg_vbus,
                "inputs[8]": avg_vout,
                "outputs[0]": thermal_nets["dv_buck"],
                "outputs[1]": thermal_nets["dv_cout_esr"],
                "outputs[2]": thermal_nets["dv_cbus_esr"],
                "outputs[3]": thermal_nets["dv_sbb"],
                "outputs[4]": thermal_nets["dv_bat"],
                "outputs[5]": esr_scale_net,
                "outputs[6]": rdson_scale_net,
                "outputs[7]": rbat_scale_net,
                "outputs[8]": tj_mos_net,
                "outputs[9]": tj_dio_net,
                "outputs[10]": tj_sbb_net,
                "outputs[11]": bus_drop_net,
            }
            n_in, n_out = 9, 12
        else:
            therm_pins = {
                "inputs[0]": t_amb_net,
                "inputs[1]": raw_il,
                "inputs[2]": gate_cmd,
                "inputs[3]": ina_out,
                "inputs[4]": avg_vbus,
                "inputs[5]": avg_vout,
                "inputs[6]": avg_vbat,
                "outputs[0]": esr_scale_net,
                "outputs[1]": rdson_scale_net,
                "outputs[2]": rbat_scale_net,
                "outputs[3]": tj_mos_net,
                "outputs[4]": tj_dio_net,
                "outputs[5]": tj_sbb_net,
                "outputs[6]": bus_drop_net,
            }
            n_in, n_out = 7, 7

        builder.add_device(
            "THERM_ENV",
            "c_code",
            {
                "NumberOfInputs": n_in,
                "NumberOfOutputs": n_out,
                "SamplingTime": sampling_zero,
                "Code": therm_code,
            },
            pins=therm_pins,
            position=(162, 228),
            section="afe",
        )
        builder.add_device("SCOPE_tamb", "control_scope", {"SamplingTime": ts_telem}, pins={"In": t_amb_net}, position=(208, 224), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_esr_scale", "control_scope", {"SamplingTime": ts_telem}, pins={"In": esr_scale_net}, position=(208, 230), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_rdson_scale", "control_scope", {"SamplingTime": ts_telem}, pins={"In": rdson_scale_net}, position=(208, 236), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_rbat_scale", "control_scope", {"SamplingTime": ts_telem}, pins={"In": rbat_scale_net}, position=(208, 242), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_tj_mosfet", "control_scope", {"SamplingTime": ts_telem}, pins={"In": tj_mos_net}, position=(234, 224), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_tj_diode", "control_scope", {"SamplingTime": ts_telem}, pins={"In": tj_dio_net}, position=(234, 230), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_tj_sbb", "control_scope", {"SamplingTime": ts_telem}, pins={"In": tj_sbb_net}, position=(234, 236), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_bus_out_drop", "control_scope", {"SamplingTime": ts_telem}, pins={"In": bus_drop_net}, position=(234, 242), anchor_pin="In", section="afe")
        builder.add_signal("ambient_temp_c", "SCOPE_tamb - Value", "C", ts_telem)
        builder.add_signal("esr_scale", "SCOPE_esr_scale - Value", "1", ts_telem)
        builder.add_signal("r_dson_scale", "SCOPE_rdson_scale - Value", "1", ts_telem)
        builder.add_signal("r_bat_scale", "SCOPE_rbat_scale - Value", "1", ts_telem)
        builder.add_signal("tj_mosfet_c", "SCOPE_tj_mosfet - Value", "C", ts_telem)
        builder.add_signal("tj_diode_c", "SCOPE_tj_diode - Value", "C", ts_telem)
        builder.add_signal("tj_sbb_c", "SCOPE_tj_sbb - Value", "C", ts_telem)
        builder.add_signal("bus_to_out_drop_v", "SCOPE_bus_out_drop - Value", "V", ts_telem)

    builder.add_scope("C_C2", ("Voltage",))
    builder.add_scope("R_FB_BOT", ("Voltage",))
    builder.add_scope("C_SS", ("Voltage",))
    builder.add_scope("C_VCC", ("Voltage",))
    builder.add_scope("C_IMON2", ("Voltage",))
    builder.add_signal("v_comp", "C_C2 - Voltage", "V")
    builder.add_signal("v_fb", "R_FB_BOT - Voltage", "V")
    builder.add_signal("v_ss", "C_SS - Voltage", "V")
    builder.add_signal("v_vcc", "C_VCC - Voltage", "V")
    builder.add_signal("v_imon", "C_IMON2 - Voltage", "V")
    builder.add_signal("v_nflt", "SCOPE_nflt - Value", "V")

    pin_nets: dict[str, Net] = {
        "vin": vin,
        "bias": bias,
        "vout": vbus,
        "vcc": vcc,
        "en_uvlo": en_uvlo,
        "ss_atrk": ss_atrk,
        "dtrk": dtrk,
        "fb": fb,
        "comp": comp,
        "imonout": imonout,
        "rt": rt,
        "slope": slope,
        "cfg": cfg,
        "mode": mode,
        "sync": sync,
        "nflt": nflt,
        "csa": csa,
        "csb": csb,
        "hb1": hb1,
        "ho1": power_bus.node("ho1"),
        "sw1": sw1,
        "lo1": power_bus.node("lo1"),
        "hb2": hb2,
        "ho2": power_bus.node("ho2"),
        "sw2": sw2,
        "lo2": power_bus.node("lo2"),
        "isnsp": isnsp,
        "isnsn": isnsn,
        "ho1_ll": ho1_ll,
        "ho2_ll": ho2_ll,
        "agnd": gnd,
        "pgnd": gnd,
        "avg_il": avg_il,
        "avg_vbus": avg_vbus,
        "avg_vout": avg_vout,
        "avg_vbat": avg_vbat,
        "v_mains_sense": v_mains_sense,
        "v_imon_ctrl": v_imon_ctrl,
        "v_nflt_ctrl": nflt_meas,
    }
    return (
        SenseBus(nets=pin_nets, metadata={"ic_position": (ic_x, ic_y), "layout": dict(layout)}),
        GateBus(channels={"dtrk": dtrk, "mode": mode, "sync": sync, "buck_duty": buck_duty, "buck_enable": buck_enable}),
    )
