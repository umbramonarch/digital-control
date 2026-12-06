from __future__ import annotations

from catalog.common import fmt_c_double, piecewise_points
from powersim.ir import CircuitBuilder, GateBus, Net, PowerBus, SenseBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec

_OPT2_MODE = "ext_opt2_ina240_diode"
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
) -> None:
    builder.add_device(
        key,
        "differential_voltage_probe",
        {"Gain": gain, "SamplingTime": sampling_zero},
        pins={"P": positive, "N": negative, "Out": out},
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
) -> None:
    mid = builder.power(prefix.lower() + "_mid")
    buf = builder.power(prefix.lower() + "_buf")
    anode = builder.power(prefix.lower() + "_ano")
    builder.add_device(
        "CCS_" + prefix,
        "controlled_current_source",
        pins={"P": internal, "N": gnd, "In": current_cmd},
        section="afe",
    )
    builder.add_device(
        "R_" + prefix,
        "resistor",
        {"Value": r_loop_ohm},
        pins={"P": internal, "N": mid},
        section="afe",
    )
    builder.add_device(
        "C_" + prefix + "1",
        "capacitor",
        {"Value": c1_f, "Vinit": init_v},
        pins={"P": mid, "N": gnd},
        section="afe",
    )
    builder.add_device(
        "C_" + prefix + "2",
        "capacitor",
        {"Value": c2_f, "Vinit": init_v},
        pins={"P": internal, "N": gnd},
        section="afe",
    )
    builder.add_device(
        "BUF_" + prefix,
        "controlled_voltage_source",
        pins={"P": buf, "N": gnd, "In": internal_meas},
        section="afe",
    )
    builder.add_device(
        "R_" + prefix + "_ISO",
        "resistor",
        {"Value": r_iso_ohm},
        pins={"P": buf, "N": anode},
        section="afe",
    )
    builder.add_device(
        "D_" + prefix,
        "ideal_diode",
        {"Vf": diode_vf_v, "Rd": diode_rd_ohm},
        pins={"Anode": anode, "Cathode": comp},
        section="afe",
    )


def build_lm51770_board_afe(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    power_bus: PowerBus,
) -> tuple[SenseBus, GateBus]:
    elec = spec.electrical
    ctrl = spec.control
    x = ctrl.extra
    plant_extra = spec.plant.extra
    battery = elec.battery
    sampling_zero = float(ctrl.continuous_sampling_time)
    vcc_supply = float(x["ic_vcc_supply_v"])
    cold_start = bool(scenario.params.get("cold_start", False))
    init_vcomp = power_bus.initial("vcomp_v")
    init_vbat = power_bus.initial("vbat_v")
    diode_vf = float(x["override_diode_vf_v"])
    diode_rd = float(x["override_diode_rd_ohm"])
    rolloff = float(x["ota_rolloff_v"])
    clamp_r = float(x["ota_clamp_r_ohm"])
    cc_mode = str(scenario.params.get("cc_mode", x["cc_architecture"]))

    gnd = power_bus.gnd
    vbat = power_bus.port("vbat")
    vout = power_bus.port("vbus")
    vin = power_bus.node("vin")
    sw1 = power_bus.node("sw1")
    cs_l = power_bus.node("cs_l")
    sw2 = power_bus.node("sw2")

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
    bias = vout if bias_ok else vin

    builder.add_device("R_FB_TOP", "resistor", {"Value": x["r_fb_top_ohm"]}, pins={"P": vout, "N": fb}, section="afe")
    builder.add_device("R_FB_BOT", "resistor", {"Value": x["r_fb_bot_ohm"]}, pins={"P": fb, "N": gnd}, section="afe")

    builder.add_device("R_C1", "resistor", {"Value": x["r_c1_ohm"]}, pins={"P": comp, "N": comp_mid}, section="afe")
    builder.add_device("C_C1", "capacitor", {"Value": x["c_c1_f"], "Vinit": init_vcomp}, pins={"P": comp_mid, "N": gnd}, section="afe")
    builder.add_device("C_C2", "capacitor", {"Value": x["c_c2_f"], "Vinit": init_vcomp}, pins={"P": comp, "N": gnd}, section="afe")

    builder.add_device("R_RT", "resistor", {"Value": x["r_rt_ohm"]}, pins={"P": rt, "N": gnd}, section="afe")
    builder.add_device("R_SLOPE", "resistor", {"Value": x["r_slope_ohm"]}, pins={"P": slope, "N": gnd}, section="afe")
    r_cfg = float(scenario.params.get("r_cfg_ohm", x["r_cfg_ohm"]))
    builder.add_device("R_CFG", "resistor", {"Value": r_cfg}, pins={"P": cfg, "N": gnd}, section="afe")

    builder.add_device("R_UVLO_TOP", "resistor", {"Value": x["r_uvlo_top_ohm"]}, pins={"P": vin, "N": en_uvlo}, section="afe")
    builder.add_device("R_UVLO_BOT", "resistor", {"Value": x["r_uvlo_bot_ohm"]}, pins={"P": en_uvlo, "N": gnd}, section="afe")

    rail_init = 0.0 if cold_start else vcc_supply
    builder.add_device("C_SS", "capacitor", {"Value": x["c_ss_f"], "Vinit": rail_init}, pins={"P": ss_atrk, "N": gnd}, section="afe")
    builder.add_device("C_VCC", "capacitor", {"Value": plant_extra["c_vcc_f"], "Vinit": rail_init}, pins={"P": vcc, "N": gnd}, section="afe")
    bst_init = 0.0 if cold_start else vcc_supply - float(x["ic_bst_diode_vf_v"])
    builder.add_device("C_BST1", "capacitor", {"Value": plant_extra["c_bst_f"], "Vinit": bst_init}, pins={"P": hb1, "N": sw1}, section="afe")
    builder.add_device("C_BST2", "capacitor", {"Value": plant_extra["c_bst_f"], "Vinit": bst_init}, pins={"P": hb2, "N": sw2}, section="afe")

    builder.add_device("R_DIFF1", "resistor", {"Value": x["r_diff1_ohm"]}, pins={"P": sw1, "N": csa}, section="afe")
    builder.add_device("R_DIFF2", "resistor", {"Value": x["r_diff2_ohm"]}, pins={"P": cs_l, "N": csb}, section="afe")
    builder.add_device("C_DIFF", "capacitor", {"Value": x["c_diff_f"], "Vinit": 0.0}, pins={"P": csa, "N": csb}, section="afe")

    builder.add_device("R_NFLT_PU", "resistor", {"Value": x["r_nflt_pullup_ohm"]}, pins={"P": vcc, "N": nflt}, section="afe")
    nflt_meas = builder.net("nflt_meas")
    builder.add_device("VP_NFLT", "voltage_probe", {"Gain": ctrl.voltage_probe_gain, "SamplingTime": sampling_zero}, pins={"P": nflt, "Out": nflt_meas}, section="afe")
    builder.add_device("SCOPE_nflt", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": nflt_meas}, section="afe")

    builder.add_device("R_HO1_LL", "resistor", {"Value": elec.inactive_branch_resistance_ohm}, pins={"P": ho1_ll, "N": gnd}, section="afe")
    builder.add_device("R_HO2_LL", "resistor", {"Value": elec.inactive_branch_resistance_ohm}, pins={"P": ho2_ll, "N": gnd}, section="afe")

    ina_gain = float(scenario.params.get("ina_gain_v_per_v", x["ina_gain_v_per_v"]))
    ina_out = builder.net("ina_out")
    _probe(builder, "INA_GAIN", vbat, vin, ina_out, ina_gain, sampling_zero)

    if cc_mode == _NATIVE_MODE:
        isnsp = builder.power("isnsp")
        isnsn = builder.power("isnsn")
        cm_level = builder.net("isns_cm_level")
        builder.add_device(
            "K_ISNS_CM",
            "constant",
            {"Value": float(scenario.params.get("isns_cm_v", vcc_supply * 0.5)), "SamplingTime": sampling_zero},
            pins={"Out": cm_level},
            section="afe",
        )
        builder.add_device("V_ISNSN_CM", "controlled_voltage_source", pins={"P": isnsn, "N": gnd, "In": cm_level}, section="afe")
        builder.add_device("V_ISNSP_DIFF", "controlled_voltage_source", pins={"P": isnsp, "N": isnsn, "In": ina_out}, section="afe")
        imon_mid = builder.power("imon_mid")
        builder.add_device("R_IMON", "resistor", {"Value": x["r_imon_ohm"]}, pins={"P": imonout, "N": imon_mid}, section="afe")
        builder.add_device("C_IMON1", "capacitor", {"Value": x["c_imon1_f"], "Vinit": init_vcomp}, pins={"P": imon_mid, "N": gnd}, section="afe")
        builder.add_device("C_IMON2", "capacitor", {"Value": x["c_imon2_f"], "Vinit": init_vcomp}, pins={"P": imonout, "N": gnd}, section="afe")
    else:
        isnsp = vbat
        isnsn = vin
        builder.add_device("R_IMON", "resistor", {"Value": x["r_imon_mon_ohm"]}, pins={"P": imonout, "N": gnd}, section="afe")
        builder.add_device("C_IMON2", "capacitor", {"Value": x["c_imon2_f"], "Vinit": 0.0}, pins={"P": imonout, "N": gnd}, section="afe")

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
        _probe(builder, "VP_CCINT", cc_int, gnd, cc_int_meas, 1.0, sampling_zero)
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
    builder.add_device("R_CV_TOP", "resistor", {"Value": cv_top}, pins={"P": vbat, "N": vbat_div}, section="afe")
    builder.add_device("R_CV_BOT", "resistor", {"Value": cv_bot}, pins={"P": vbat_div, "N": gnd}, section="afe")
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
    builder.add_device(
        "PWL_CV_EN",
        "piecewise_linear",
        {"TimeValueMatrix": _cv_enable_matrix(spec, scenario), "SamplingTime": sampling_zero},
        pins={"Out": cv_enable},
        section="afe",
    )
    _probe(builder, "VP_CVFB", vbat_div, gnd, cv_fb_meas, 1.0, sampling_zero)
    _probe(builder, "VP_CVINT", cv_int, gnd, cv_int_meas, 1.0, sampling_zero)
    _probe(builder, "VP_COMP_TRK", comp, gnd, cv_comp_meas, 1.0, sampling_zero)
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
    )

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
        "vout": vout,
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
    }
    return (
        SenseBus(nets=pin_nets),
        GateBus(channels={"dtrk": dtrk, "mode": mode, "sync": sync}),
    )
