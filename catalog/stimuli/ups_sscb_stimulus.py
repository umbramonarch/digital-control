from __future__ import annotations

from catalog.common import piecewise_points
from powersim.ir import CircuitBuilder, Net, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _dc_branch(
    builder: CircuitBuilder,
    source_key: str,
    series_key: str,
    volts: float,
    series_ohm: float,
    port: Net,
    gnd: Net,
) -> None:
    source_node = builder.power(source_key.lower() + "_node")
    builder.add_device(
        source_key,
        "dc_voltage_source",
        {"Voltage": volts},
        pins={"P": source_node, "N": gnd},
        section="stimulus",
    )
    builder.add_device(
        series_key,
        "resistor",
        {"Value": series_ohm},
        pins={"P": source_node, "N": port},
        section="stimulus",
    )


def _battery_pwl_matrix(scenario: ScenarioSpec, hold_extension_s: float) -> list[list[float]]:
    points = [[float(item[0]), float(item[1])] for item in scenario.params["vbat_pwl_events"]]
    last_time, last_value = points[-1]
    end_time = float(scenario.end_time_s) + float(hold_extension_s)
    if last_time < end_time:
        points.append([end_time, last_value])
    return points


def _battery_branch(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    scenario: ScenarioSpec,
    port: Net,
    gnd: Net,
    series_ohm: float,
    battery_v: float,
    init_vbat: float,
) -> None:
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    cap_test_f = scenario.params.get("battery_cap_test_f")
    if cap_test_f is not None:
        bat_mid = builder.power("bat_test_node")
        builder.add_device(
            "C_BAT_TEST",
            "capacitor",
            {"Value": float(cap_test_f), "Vinit": init_vbat},
            pins={"P": bat_mid, "N": gnd},
            section="stimulus",
        )
        builder.add_device(
            "R_BAT_INT",
            "resistor",
            {"Value": series_ohm},
            pins={"P": bat_mid, "N": port},
            section="stimulus",
        )
        return
    if "vbat_pwl_events" in scenario.params:
        bat_node = builder.power("v_bat_node")
        bat_cmd = builder.net("vbat_pwl_cmd")
        builder.add_device(
            "PWL_VBAT",
            "piecewise_linear",
            {
                "TimeValueMatrix": _battery_pwl_matrix(scenario, control.piecewise_hold_extension_s),
                "SamplingTime": sampling_zero,
            },
            pins={"Out": bat_cmd},
            section="stimulus",
        )
        builder.add_device(
            "V_BAT",
            "controlled_voltage_source",
            pins={"P": bat_node, "N": gnd, "In": bat_cmd},
            section="stimulus",
        )
        builder.add_device(
            "R_BAT_INT",
            "resistor",
            {"Value": series_ohm},
            pins={"P": bat_node, "N": port},
            section="stimulus",
        )
        return
    _dc_branch(builder, "V_BAT", "R_BAT_INT", battery_v, series_ohm, port, gnd)


def _mains_switch(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    mains_in: Net,
    gnd: Net,
    mains_v: float,
    mains_ohm: float,
    bleed_ohm: float,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    mains_src = builder.power("mains_src")
    mains_sw = builder.power("mains_sw_in")
    mains_cmd = builder.net("mains_present_cmd")
    builder.add_device("V_MAINS", "dc_voltage_source", {"Voltage": mains_v}, pins={"P": mains_src, "N": gnd}, section="stimulus")
    builder.add_device("R_MAINS", "resistor", {"Value": mains_ohm}, pins={"P": mains_src, "N": mains_sw}, section="stimulus")
    builder.add_device(
        "S_MAINS",
        "controlled_switch_threshold",
        {
            "OnValue": profile.switch_control_on_threshold,
            "OffValue": profile.switch_control_off_threshold,
            "Ron": max(float(profile.load_switch_on_resistance_ohm), float(profile.switch_on_resistance_ohm)),
        },
        pins={"P": mains_sw, "N": mains_in, "In": mains_cmd},
        section="stimulus",
    )
    builder.add_device("R_MAINS_BLEED", "resistor", {"Value": bleed_ohm}, pins={"P": mains_in, "N": gnd}, section="stimulus")
    half_code = (1.0 + 2.0) * 0.5
    mains_events = [
        {"time_s": ev.time_s, "value": 1.0 if float(ev.value) < half_code else 0.0}
        for ev in scenario.mode_events
    ]
    mains_matrix = piecewise_points(
        float(scenario.params.get("initial_mains_present", 1.0)),
        mains_events,
        control.event_edge_s,
        scenario.end_time_s,
        control.piecewise_hold_extension_s,
    )
    builder.add_device(
        "PWL_MAINS",
        "piecewise_linear",
        {"TimeValueMatrix": mains_matrix, "SamplingTime": sampling_zero},
        pins={"Out": mains_cmd},
        section="stimulus",
    )


def _fault_load_branch(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    vout: Net,
    gnd: Net,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    fault_matrix = piecewise_points(
        0.0,
        scenario.fault_events,
        control.event_edge_s,
        scenario.end_time_s,
        control.piecewise_hold_extension_s,
    )
    fault_r = (
        float(scenario.fault_resistance_ohm)
        if scenario.fault_resistance_ohm is not None
        else float(spec.electrical.buck_inactive_fault_resistance_ohm)
    )
    fault_sw_out = builder.power("fault_switch_output")
    fault_cmd = builder.net("fault_command")
    builder.add_device(
        "S_fault",
        "controlled_switch_threshold",
        {
            "OnValue": profile.switch_control_on_threshold,
            "OffValue": profile.switch_control_off_threshold,
            "Ron": profile.fault_switch_on_resistance_ohm,
        },
        pins={"P": vout, "N": fault_sw_out, "In": fault_cmd},
        section="stimulus",
    )
    if scenario.fault_inductance_h is not None:
        fault_rl = builder.power("fault_resistor_inductor")
        builder.add_device("R_fault", "resistor", {"Value": fault_r}, pins={"P": fault_sw_out, "N": fault_rl}, section="stimulus")
        builder.add_device("L_fault", "inductor", {"Value": float(scenario.fault_inductance_h), "Iinit": 0.0}, pins={"P": fault_rl, "N": gnd}, section="stimulus")
    else:
        builder.add_device("R_fault", "resistor", {"Value": fault_r}, pins={"P": fault_sw_out, "N": gnd}, section="stimulus")
    builder.add_device("PWL_fault", "piecewise_linear", {"TimeValueMatrix": fault_matrix, "SamplingTime": sampling_zero}, pins={"Out": fault_cmd}, section="stimulus")
    if stage.include_power_diagnostics:
        builder.add_scope("R_fault", ("Current",))
        builder.add_signal("fault_current", "R_fault - Current", "A")
    if stage.include_stress_signals:
        builder.add_device("SCOPE_fault_cmd", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": fault_cmd}, section="stimulus")
        builder.add_signal("fault_activation", "SCOPE_fault_cmd - Value", "1")


def build_ups_sscb_stimulus(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    power_bus: PowerBus,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    elec = spec.electrical
    extra = spec.control.extra

    vbat = power_bus.port("vbat")
    mains_in = power_bus.port("mains_in")
    vout = power_bus.port("vout")
    gnd = power_bus.gnd

    bus_v = (
        float(scenario.bus_voltage_v)
        if scenario.bus_voltage_v is not None
        else float(elec.dc_bus.nominal_voltage_v)
    )
    bat_v = (
        float(scenario.battery_voltage_v)
        if scenario.battery_voltage_v is not None
        else float(elec.battery.nominal_voltage_v)
    )
    init_vbat = power_bus.initial("vbat_v")
    bleed_ohm = float(extra["r_mains_bleed_ohm"])

    if scenario.mode == "bidirectional":
        _mains_switch(builder, spec, stage, scenario, mains_in, gnd, bus_v, float(extra["s10_r_mains_ohm"]), bleed_ohm)
        _battery_branch(builder, spec, scenario, vbat, gnd, float(extra["s10_r_bat_ohm"]), bat_v, init_vbat)
    elif scenario.mode == "charge":
        _dc_branch(builder, "V_MAINS", "R_MAINS", bus_v, float(profile.bus_source_resistance_ohm), mains_in, gnd)
        bat_series = (
            float(extra["s07_r_bat_ohm"])
            if scenario.params.get("battery_cap_test_f") is not None
            else float(profile.battery_internal_resistance_ohm)
        )
        _battery_branch(builder, spec, scenario, vbat, gnd, bat_series, bat_v, init_vbat)
    else:
        builder.add_device("R_MAINS_OFF", "resistor", {"Value": bleed_ohm}, pins={"P": mains_in, "N": gnd}, section="stimulus")
        _battery_branch(builder, spec, scenario, vbat, gnd, float(profile.battery_internal_resistance_ohm), bat_v, init_vbat)

    _fault_load_branch(builder, spec, stage, scenario, vout, gnd)
