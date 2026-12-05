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


def _bus_load(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    scenario: ScenarioSpec,
    vbus: Net,
    gnd: Net,
) -> None:
    load_ohm = (
        float(scenario.bus_load_ohm)
        if scenario.bus_load_ohm is not None
        else float(spec.electrical.nominal_bus_load_ohm)
    )
    builder.add_device(
        "R_LOAD",
        "resistor",
        {"Value": load_ohm},
        pins={"P": vbus, "N": gnd},
        section="stimulus",
    )


def _load_step(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    vbus: Net,
    gnd: Net,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    step_ohm = float(
        scenario.params.get("step_load_ohm", spec.electrical.inactive_branch_resistance_ohm)
    )
    step_node = builder.power("bus_step_node")
    step_cmd = builder.net("bus_step_cmd")
    step_matrix = piecewise_points(
        0.0,
        scenario.load_events,
        control.event_edge_s,
        scenario.end_time_s,
        control.piecewise_hold_extension_s,
    )
    builder.add_device(
        "S_bus_step",
        "controlled_switch_threshold",
        {
            "OnValue": profile.switch_control_on_threshold,
            "OffValue": profile.switch_control_off_threshold,
            "Ron": max(float(profile.load_switch_on_resistance_ohm), float(profile.switch_on_resistance_ohm)),
        },
        pins={"P": vbus, "N": step_node, "In": step_cmd},
        section="stimulus",
    )
    builder.add_device(
        "R_bus_step",
        "resistor",
        {"Value": step_ohm},
        pins={"P": step_node, "N": gnd},
        section="stimulus",
    )
    builder.add_device(
        "PWL_bus_step",
        "piecewise_linear",
        {"TimeValueMatrix": step_matrix, "SamplingTime": sampling_zero},
        pins={"Out": step_cmd},
        section="stimulus",
    )
    if stage.include_power_diagnostics:
        builder.add_scope("R_bus_step", ("Current",))
        builder.add_signal("bus_step_load_current", "R_bus_step - Current", "A")


def _mains_switch(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    vbus: Net,
    gnd: Net,
    mains_v: float,
    mains_ohm: float,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    mains_src = builder.power("mains_src")
    mains_sw = builder.power("mains_sw_in")
    mains_cmd = builder.net("mains_present_cmd")
    builder.add_device(
        "V_MAINS",
        "dc_voltage_source",
        {"Voltage": mains_v},
        pins={"P": mains_src, "N": gnd},
        section="stimulus",
    )
    builder.add_device(
        "R_MAINS",
        "resistor",
        {"Value": mains_ohm},
        pins={"P": mains_src, "N": mains_sw},
        section="stimulus",
    )
    builder.add_device(
        "S_MAINS",
        "controlled_switch_threshold",
        {
            "OnValue": profile.switch_control_on_threshold,
            "OffValue": profile.switch_control_off_threshold,
            "Ron": max(float(profile.load_switch_on_resistance_ohm), float(profile.switch_on_resistance_ohm)),
        },
        pins={"P": mains_sw, "N": vbus, "In": mains_cmd},
        section="stimulus",
    )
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


def build_ups_lm51770_stimulus(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    power_bus: PowerBus,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    elec = spec.electrical
    extra = spec.control.extra

    vbus = power_bus.port("vbus")
    vbat = power_bus.port("vbat")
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

    if scenario.mode == "bidirectional":
        _bus_load(builder, spec, scenario, vbus, gnd)
        _mains_switch(
            builder,
            spec,
            stage,
            scenario,
            vbus,
            gnd,
            bus_v,
            float(extra["s10_r_mains_ohm"]),
        )
        _battery_branch(builder, spec, scenario, vbat, gnd, float(extra["s10_r_bat_ohm"]), bat_v, init_vbat)
    elif scenario.mode == "charge":
        _dc_branch(
            builder,
            "V_MAINS",
            "R_MAINS",
            bus_v,
            float(profile.bus_source_resistance_ohm),
            vbus,
            gnd,
        )
        bat_series = (
            float(extra["s07_r_bat_ohm"])
            if scenario.params.get("battery_cap_test_f") is not None
            else float(profile.battery_internal_resistance_ohm)
        )
        _battery_branch(builder, spec, scenario, vbat, gnd, bat_series, bat_v, init_vbat)
    else:
        _bus_load(builder, spec, scenario, vbus, gnd)
        _battery_branch(
            builder,
            spec,
            scenario,
            vbat,
            gnd,
            float(profile.battery_internal_resistance_ohm),
            bat_v,
            init_vbat,
        )

    if scenario.load_events:
        _load_step(builder, spec, stage, scenario, vbus, gnd)
