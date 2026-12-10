from __future__ import annotations

from typing import Any

from catalog.common import ORIENT_DOWN, ORIENT_HORIZ, ORIENT_UP, ShuntColumn, piecewise_points
from powersim.ir import CircuitBuilder, Net, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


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


def _dc_branch(
    builder: CircuitBuilder,
    source_key: str,
    series_key: str,
    volts: float,
    series_ohm: float,
    port: Net,
    gnd: Net,
    x_source: int,
    rail_y: int,
) -> None:
    source_node = builder.power(source_key.lower() + "_node")
    builder.add_device(
        source_key,
        "dc_voltage_source",
        {"Voltage": volts},
        pins={"P": source_node, "N": gnd},
        position=(x_source, rail_y + 4),
        anchor_pin="P",
        section="stimulus",
    )
    builder.add_device(
        series_key,
        "resistor",
        {"Value": series_ohm},
        pins={"P": source_node, "N": port},
        position=(x_source + 6, rail_y),
        anchor_pin="P",
        section="stimulus",
    )


def _battery_pwl_matrix(scenario: ScenarioSpec, hold_extension_s: float) -> list[list[float]]:
    points = [[float(item[0]), float(item[1])] for item in scenario.params["vbat_pwl_events"]]
    last_time, last_value = points[-1]
    end_time = float(scenario.end_time_s) + float(hold_extension_s)
    if last_time < end_time:
        points.append([end_time, last_value])
    return points


def _attach_battery_thermal_series(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    port: Net,
    x_source: int,
    rail_y: int,
    thermal_nets: dict[str, Any] | None,
) -> Net:
    if thermal_nets is None:
        return port
    ctrl = spec.control
    bat_th_ip = builder.power("bat_th_ip_in")
    bat_th_v = builder.power("bat_th_v_in")
    builder.add_device(
        "IP_BAT_TH",
        "current_probe",
        {"Gain": float(ctrl.current_probe_gain), "SamplingTime": float(ctrl.continuous_sampling_time)},
        pins={"P": bat_th_ip, "N": bat_th_v, "Out": thermal_nets["i_bat"]},
        position=(x_source + 17, rail_y),
        anchor_pin="P",
        section="stimulus",
    )
    builder.add_device(
        "V_TH_BAT",
        "controlled_voltage_source",
        {},
        pins={"P": bat_th_v, "N": port, "In": thermal_nets["dv_bat"]},
        position=(x_source + 24, rail_y),
        rotation=ORIENT_UP,
        anchor_pin="P",
        section="stimulus",
    )
    return bat_th_ip


def _battery_branch(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    scenario: ScenarioSpec,
    port: Net,
    gnd: Net,
    series_ohm: float,
    battery_v: float,
    init_vbat: float,
    x_source: int,
    rail_y: int,
    thermal_nets: dict[str, Any] | None = None,
) -> None:
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    series_out = _attach_battery_thermal_series(builder, spec, port, x_source, rail_y, thermal_nets)
    cap_test_f = scenario.params.get("battery_cap_test_f")
    if cap_test_f is not None:
        bat_mid = builder.power("bat_test_node")
        builder.add_device(
            "C_BAT_TEST",
            "capacitor",
            {"Value": float(cap_test_f), "Vinit": init_vbat},
            pins={"P": bat_mid, "N": gnd},
            position=(x_source, rail_y + 6),
            rotation=ORIENT_DOWN,
            anchor_pin="P",
            section="stimulus",
        )
        builder.add_device(
            "R_BAT_INT",
            "resistor",
            {"Value": series_ohm},
            pins={"P": bat_mid, "N": series_out},
            position=(x_source + 6, rail_y),
            anchor_pin="P",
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
            position=(x_source - 8, rail_y + 8),
            anchor_pin="Out",
            section="stimulus",
        )
        builder.add_device(
            "V_BAT",
            "controlled_voltage_source",
            pins={"P": bat_node, "N": gnd, "In": bat_cmd},
            position=(x_source, rail_y + 4),
            anchor_pin="P",
            section="stimulus",
        )
        builder.add_device(
            "R_BAT_INT",
            "resistor",
            {"Value": series_ohm},
            pins={"P": bat_node, "N": series_out},
            position=(x_source + 6, rail_y),
            anchor_pin="P",
            section="stimulus",
        )
        return
    _dc_branch(builder, "V_BAT", "R_BAT_INT", battery_v, series_ohm, series_out, gnd, x_source, rail_y)


def _mains_pwl_branch(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    scenario: ScenarioSpec,
    mains_in: Net,
    gnd: Net,
    mains_v: float,
    mains_ohm: float,
    bleed_ohm: float,
    x_oring: int,
    y_mains: int,
    vmains_events: tuple[Any, ...] | list[Any],
) -> None:
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    mains_src = builder.power("mains_src")
    vmains_cmd = builder.net("vmains_pwl_cmd")
    builder.set_net_style(mains_in, "rail", rail_y=y_mains)
    x_src = x_oring - 32
    matrix = _pwl_vertex_matrix(
        vmains_events,
        mains_v,
        control.event_edge_s,
        scenario.end_time_s,
        control.piecewise_hold_extension_s,
    )
    builder.add_device(
        "PWL_VMAINS",
        "piecewise_linear",
        {"TimeValueMatrix": matrix, "SamplingTime": sampling_zero},
        pins={"Out": vmains_cmd},
        position=(x_src - 10, y_mains + 6),
        anchor_pin="Out",
        section="stimulus",
    )
    builder.add_device(
        "V_MAINS",
        "controlled_voltage_source",
        {},
        pins={"P": mains_src, "N": gnd, "In": vmains_cmd},
        position=(x_src, y_mains + 2),
        anchor_pin="P",
        section="stimulus",
    )
    builder.add_device(
        "R_MAINS",
        "resistor",
        {"Value": mains_ohm},
        pins={"P": mains_src, "N": mains_in},
        position=(x_src + 6, y_mains),
        anchor_pin="P",
        section="stimulus",
    )
    builder.add_device(
        "R_MAINS_BLEED",
        "resistor",
        {"Value": bleed_ohm},
        pins={"P": mains_in, "N": gnd},
        position=(x_oring - 10, y_mains + 4),
        rotation=ORIENT_DOWN,
        anchor_pin="P",
        section="stimulus",
    )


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
    x_oring: int,
    y_mains: int,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    mains_src = builder.power("mains_src")
    mains_sw = builder.power("mains_sw_in")
    mains_cmd = builder.net("mains_present_cmd")
    builder.set_net_style(mains_in, "rail", rail_y=y_mains)
    x_src = x_oring - 38
    builder.add_device(
        "V_MAINS",
        "dc_voltage_source",
        {"Voltage": mains_v},
        pins={"P": mains_src, "N": gnd},
        position=(x_src, y_mains + 2),
        anchor_pin="P",
        section="stimulus",
    )
    builder.add_device(
        "R_MAINS",
        "resistor",
        {"Value": mains_ohm},
        pins={"P": mains_src, "N": mains_sw},
        position=(x_src + 6, y_mains),
        anchor_pin="P",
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
        pins={"P": mains_sw, "N": mains_in, "In": mains_cmd},
        position=(x_src + 16, y_mains),
        anchor_pin="P",
        section="stimulus",
    )
    builder.add_device(
        "R_MAINS_BLEED",
        "resistor",
        {"Value": bleed_ohm},
        pins={"P": mains_in, "N": gnd},
        position=(x_oring - 10, y_mains + 4),
        rotation=ORIENT_DOWN,
        anchor_pin="P",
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
        position=(x_src + 12, y_mains - 6),
        anchor_pin="Out",
        section="stimulus",
    )


def _multi_fault_branches(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    vout: Net,
    gnd: Net,
    x_fault: int,
    rail_y: int,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    for idx, branch in enumerate(scenario.fault_branches):
        bx = x_fault + idx * 16
        sw_key = "S_fault_" + branch.id
        r_key = "R_fault_" + branch.id
        l_key = "L_fault_" + branch.id
        pwl_key = "PWL_fault_" + branch.id
        fault_sw_out = builder.power("fault_sw_" + branch.id)
        fault_cmd = builder.net("fault_cmd_" + branch.id)
        fault_matrix = piecewise_points(
            0.0,
            branch.events,
            control.event_edge_s,
            scenario.end_time_s,
            control.piecewise_hold_extension_s,
        )
        col = ShuntColumn(bx, rail_y)
        col.place_down(
            builder,
            sw_key,
            "controlled_switch_threshold",
            {
                "OnValue": profile.switch_control_on_threshold,
                "OffValue": profile.switch_control_off_threshold,
                "Ron": profile.fault_switch_on_resistance_ohm,
            },
            pins={"P": vout, "N": fault_sw_out, "In": fault_cmd},
            section="stimulus",
        )
        if branch.inductance_h is not None and float(branch.inductance_h) > 0.0:
            fault_rl = builder.power("fault_rl_" + branch.id)
            col.place_down(
                builder,
                r_key,
                "resistor",
                {"Value": float(branch.resistance_ohm)},
                pins={"P": fault_sw_out, "N": fault_rl},
                section="stimulus",
            )
            col.place_down(
                builder,
                l_key,
                "inductor",
                {"Value": float(branch.inductance_h), "Iinit": 0.0},
                pins={"P": fault_rl, "N": gnd},
                section="stimulus",
            )
        else:
            col.place_down(
                builder,
                r_key,
                "resistor",
                {"Value": float(branch.resistance_ohm)},
                pins={"P": fault_sw_out, "N": gnd},
                section="stimulus",
            )
        pwl_y = 68 + idx * 8
        builder.add_device(
            pwl_key,
            "piecewise_linear",
            {"TimeValueMatrix": fault_matrix, "SamplingTime": sampling_zero},
            pins={"Out": fault_cmd},
            position=(x_fault + 4, pwl_y),
            anchor_pin="Out",
            section="stimulus",
        )
        if stage.include_power_diagnostics:
            builder.add_scope(r_key, ("Current",))
            builder.add_signal("fault_current_" + branch.id, r_key + " - Current", "A")
        if stage.include_stress_signals:
            scope_key = "SCOPE_fault_cmd_" + branch.id
            builder.add_device(
                scope_key,
                "control_scope",
                {"SamplingTime": sampling_zero},
                pins={"In": fault_cmd},
                position=(x_fault + 14, pwl_y),
                anchor_pin="In",
                section="stimulus",
            )
            builder.add_signal("fault_activation_" + branch.id, scope_key + " - Value", "1")


def _fault_load_branch(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    vout: Net,
    gnd: Net,
    x_fault: int,
    rail_y: int,
) -> None:
    if scenario.fault_branches:
        _multi_fault_branches(builder, spec, stage, scenario, vout, gnd, x_fault, rail_y)
        return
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
    col = ShuntColumn(x_fault, rail_y)
    col.place_down(
        builder,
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
        col.place_down(
            builder,
            "R_fault",
            "resistor",
            {"Value": fault_r},
            pins={"P": fault_sw_out, "N": fault_rl},
            section="stimulus",
        )
        col.place_down(
            builder,
            "L_fault",
            "inductor",
            {"Value": float(scenario.fault_inductance_h), "Iinit": 0.0},
            pins={"P": fault_rl, "N": gnd},
            section="stimulus",
        )
    else:
        col.place_down(
            builder,
            "R_fault",
            "resistor",
            {"Value": fault_r},
            pins={"P": fault_sw_out, "N": gnd},
            section="stimulus",
        )
    builder.add_device(
        "PWL_fault",
        "piecewise_linear",
        {"TimeValueMatrix": fault_matrix, "SamplingTime": sampling_zero},
        pins={"Out": fault_cmd},
        position=(x_fault + 10, rail_y + 9),
        rotation=ORIENT_HORIZ,
        flip_h=True,
        anchor_pin="Out",
        section="stimulus",
    )
    if stage.include_power_diagnostics:
        builder.add_scope("R_fault", ("Current",))
        builder.add_signal("fault_current", "R_fault - Current", "A")
    if stage.include_stress_signals:
        builder.add_device(
            "SCOPE_fault_cmd",
            "control_scope",
            {"SamplingTime": sampling_zero},
            pins={"In": fault_cmd},
            position=(x_fault + 10, rail_y + 15),
            anchor_pin="In",
            section="stimulus",
        )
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
    layout = power_bus.metadata.get("layout", {})
    rail_y = int(layout.get("rail_y", 30))
    x_oring = int(layout.get("x_oring", 104))
    y_mains = int(layout.get("y_mains", 10))
    x_fault = int(layout.get("x_fault", 240))
    x_bat_src = 4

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
    thermal_nets = power_bus.metadata.get("thermal_nets")
    bat_series_base = float(power_bus.metadata.get("bat_series_ohm", profile.battery_internal_resistance_ohm))
    bat_center = float(power_bus.metadata.get("thermal_bat_center", 1.0)) if thermal_nets is not None else 1.0
    bat_series = bat_series_base * bat_center
    vmains_events = scenario.vmains_pwl_events or scenario.params.get("vmains_pwl_events", ())

    if scenario.mode == "bidirectional":
        if vmains_events:
            _mains_pwl_branch(
                builder,
                spec,
                scenario,
                mains_in,
                gnd,
                bus_v,
                float(extra["s10_r_mains_ohm"]),
                bleed_ohm,
                x_oring,
                y_mains,
                vmains_events,
            )
        else:
            _mains_switch(builder, spec, stage, scenario, mains_in, gnd, bus_v, float(extra["s10_r_mains_ohm"]), bleed_ohm, x_oring, y_mains)
        _battery_branch(builder, spec, scenario, vbat, gnd, bat_series, bat_v, init_vbat, x_bat_src, rail_y, thermal_nets=thermal_nets)
    elif scenario.mode == "charge":
        if vmains_events:
            _mains_pwl_branch(
                builder,
                spec,
                scenario,
                mains_in,
                gnd,
                bus_v,
                float(profile.bus_source_resistance_ohm),
                bleed_ohm,
                x_oring,
                y_mains,
                vmains_events,
            )
        else:
            builder.set_net_style(mains_in, "rail", rail_y=y_mains)
            _dc_branch(builder, "V_MAINS", "R_MAINS", bus_v, float(profile.bus_source_resistance_ohm), mains_in, gnd, x_oring - 20, y_mains)
        _battery_branch(builder, spec, scenario, vbat, gnd, bat_series, bat_v, init_vbat, x_bat_src, rail_y, thermal_nets=thermal_nets)
    else:
        if vmains_events:
            _mains_pwl_branch(
                builder,
                spec,
                scenario,
                mains_in,
                gnd,
                bus_v,
                float(profile.bus_source_resistance_ohm),
                bleed_ohm,
                x_oring,
                y_mains,
                vmains_events,
            )
        else:
            builder.add_device(
                "R_MAINS_OFF",
                "resistor",
                {"Value": bleed_ohm},
                pins={"P": mains_in, "N": gnd},
                position=(x_oring - 10, y_mains + 4),
                rotation=ORIENT_DOWN,
                anchor_pin="P",
                section="stimulus",
            )
        _battery_branch(builder, spec, scenario, vbat, gnd, bat_series, bat_v, init_vbat, x_bat_src, rail_y, thermal_nets=thermal_nets)

    _fault_load_branch(builder, spec, stage, scenario, vout, gnd, x_fault, rail_y)
