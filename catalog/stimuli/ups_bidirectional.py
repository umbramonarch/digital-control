from __future__ import annotations

from catalog.common import ORIENT_DOWN, ORIENT_HORIZ, ORIENT_LEFT, piecewise_points
from powersim.ir import CircuitBuilder, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _add_voltage_source_left(
    builder: CircuitBuilder,
    prefix: str,
    voltage_v: float,
    series_r_ohm: float,
    port_net,
    port_x: int,
    rail_y: int,
) -> None:
    src_ret = builder.ground(prefix + "_return")
    if series_r_ohm > 0.0:
        src_pos = builder.power(prefix + "_pos", style="rail", rail_y=rail_y)
        r_x = port_x - 6
        src_x = r_x - 6
        builder.add_device("V_" + prefix, "dc_voltage_source", {"Voltage": voltage_v}, pins={"P": src_pos, "N": src_ret}, position=(src_x, rail_y), rotation=ORIENT_HORIZ, anchor_pin="P", section="stimulus")
        builder.add_device("R_" + prefix, "resistor", {"Value": series_r_ohm}, pins={"P": src_pos, "N": port_net}, position=(r_x, rail_y), rotation=ORIENT_HORIZ, anchor_pin="P", section="stimulus")
    else:
        src_x = port_x - 6
        builder.add_device("V_" + prefix, "dc_voltage_source", {"Voltage": voltage_v}, pins={"P": port_net, "N": src_ret}, position=(src_x, rail_y), rotation=ORIENT_HORIZ, anchor_pin="P", section="stimulus")
    builder.add_device("GND_" + prefix, "ground", pins={"G": src_ret}, position=(src_x, rail_y + 10), anchor_pin="G", section="stimulus")


def _add_voltage_source_right(
    builder: CircuitBuilder,
    prefix: str,
    voltage_v: float,
    series_r_ohm: float,
    port_net,
    port_x: int,
    rail_y: int,
) -> None:
    src_ret = builder.ground(prefix + "_return")
    if series_r_ohm > 0.0:
        src_pos = builder.power(prefix + "_pos", style="rail", rail_y=rail_y)
        src_x = port_x + 12
        builder.add_device("V_" + prefix, "dc_voltage_source", {"Voltage": voltage_v}, pins={"P": src_pos, "N": src_ret}, position=(src_x, rail_y), rotation=ORIENT_HORIZ, anchor_pin="P", section="stimulus")
        builder.add_device("R_" + prefix, "resistor", {"Value": series_r_ohm}, pins={"P": src_pos, "N": port_net}, position=(port_x, rail_y), rotation=ORIENT_LEFT, anchor_pin="N", section="stimulus")
    else:
        src_x = port_x + 6
        builder.add_device("V_" + prefix, "dc_voltage_source", {"Voltage": voltage_v}, pins={"P": port_net, "N": src_ret}, position=(src_x, rail_y), rotation=ORIENT_HORIZ, anchor_pin="P", section="stimulus")
    builder.add_device("GND_" + prefix, "ground", pins={"G": src_ret}, position=(src_x, rail_y + 10), anchor_pin="G", section="stimulus")


def build_ups_bidirectional(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    power_bus: PowerBus,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    elec = spec.electrical
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)

    layout = power_bus.metadata.get("layout", {})
    rail_y = int(layout.get("rail_y", 20))
    bus_x = int(layout.get("bus_port_x", 32))
    bat_x = int(layout.get("bat_port_x", 182))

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
    bus_load_ohm = (
        float(scenario.bus_load_ohm)
        if scenario.bus_load_ohm is not None
        else float(elec.nominal_bus_load_ohm)
    )
    bus_r_src = float(profile.bus_source_resistance_ohm)
    bat_r_int = float(profile.battery_internal_resistance_ohm)

    vbus = power_bus.port("vbus")
    vbat = power_bus.port("vbat")

    if scenario.mode == "charge":
        _add_voltage_source_left(builder, "bus_mains", bus_v, bus_r_src, vbus, bus_x, rail_y)
        if scenario.battery_load_ohm is not None:
            bat_load_ret = builder.ground("bat_load_return")
            builder.add_device("R_bat_load", "resistor", {"Value": float(scenario.battery_load_ohm)}, pins={"P": vbat, "N": bat_load_ret}, position=(bat_x, rail_y + 6), rotation=ORIENT_DOWN, anchor_pin="P", section="stimulus")
            builder.add_device("GND_bat_load", "ground", pins={"G": bat_load_ret}, position=(bat_x, rail_y + 14), anchor_pin="G", section="stimulus")
            if stage.include_power_diagnostics:
                builder.add_scope("R_bat_load", ("Current",))
                builder.add_signal("battery_load_current", "R_bat_load - Current", "A")
        else:
            _add_voltage_source_right(builder, "battery_emf", bat_v, bat_r_int, vbat, bat_x, rail_y)
    elif scenario.mode == "discharge":
        bus_load_ret = builder.ground("bus_load_return")
        builder.add_device("R_bus_load", "resistor", {"Value": bus_load_ohm}, pins={"P": vbus, "N": bus_load_ret}, position=(bus_x - 8, rail_y + 6), rotation=ORIENT_DOWN, anchor_pin="P", section="stimulus")
        builder.add_device("GND_bus_load", "ground", pins={"G": bus_load_ret}, position=(bus_x - 8, rail_y + 14), anchor_pin="G", section="stimulus")
        if stage.include_power_diagnostics:
            builder.add_scope("R_bus_load", ("Current",))
            builder.add_signal("bus_load_current", "R_bus_load - Current", "A")
        _add_voltage_source_right(builder, "battery_emf", bat_v, bat_r_int, vbat, bat_x, rail_y)
    elif scenario.mode == "bidirectional":
        bus_load_ret = builder.ground("bus_load_return")
        builder.add_device("R_bus_load", "resistor", {"Value": bus_load_ohm}, pins={"P": vbus, "N": bus_load_ret}, position=(bus_x, rail_y + 6), rotation=ORIENT_DOWN, anchor_pin="P", section="stimulus")
        builder.add_device("GND_bus_load", "ground", pins={"G": bus_load_ret}, position=(bus_x, rail_y + 14), anchor_pin="G", section="stimulus")
        if stage.include_power_diagnostics:
            builder.add_scope("R_bus_load", ("Current",))
            builder.add_signal("bus_load_current", "R_bus_load - Current", "A")

        mains_ret = builder.ground("bus_mains_return")
        mains_src = builder.power("bus_mains_src", style="rail", rail_y=rail_y)
        mains_sw_in = builder.power("bus_mains_sw_in", style="rail", rail_y=rail_y) if bus_r_src > 0.0 else mains_src
        mains_cmd = builder.net("mains_present_cmd", style="wire")
        sw_x = bus_x - 10
        r_x = sw_x - 10
        src_x = (r_x - 6) if bus_r_src > 0.0 else (sw_x - 6)
        builder.add_device("V_bus_mains", "dc_voltage_source", {"Voltage": bus_v}, pins={"P": mains_src, "N": mains_ret}, position=(src_x, rail_y), rotation=ORIENT_HORIZ, anchor_pin="P", section="stimulus")
        builder.add_device("GND_bus_mains", "ground", pins={"G": mains_ret}, position=(src_x, rail_y + 10), anchor_pin="G", section="stimulus")
        if bus_r_src > 0.0:
            builder.add_device("R_bus_mains", "resistor", {"Value": bus_r_src}, pins={"P": mains_src, "N": mains_sw_in}, position=(r_x, rail_y), rotation=ORIENT_HORIZ, anchor_pin="P", section="stimulus")
        builder.add_device(
            "S_bus_mains",
            "controlled_switch_threshold",
            {
                "OnValue": profile.switch_control_on_threshold,
                "OffValue": profile.switch_control_off_threshold,
                "Ron": max(float(profile.load_switch_on_resistance_ohm), float(profile.switch_on_resistance_ohm)),
            },
            pins={"P": mains_sw_in, "N": vbus, "In": mains_cmd},
            position=(sw_x, rail_y),
            rotation=ORIENT_HORIZ,
            anchor_pin="P",
            section="stimulus",
        )
        mains_events = [
            {"time_s": ev.time_s, "value": 1.0 if float(ev.value) < (1.0 + 2.0) * 0.5 else 0.0}
            for ev in scenario.mode_events
        ]
        initial_mains = float(scenario.params.get("initial_mains_present", 1.0))
        mains_matrix = piecewise_points(
            initial_mains,
            mains_events,
            control.event_edge_s,
            scenario.end_time_s,
            control.piecewise_hold_extension_s,
        )
        builder.add_device(
            "PWL_mains_present",
            "piecewise_linear",
            {"TimeValueMatrix": mains_matrix, "SamplingTime": sampling_zero},
            pins={"Out": mains_cmd},
            position=(sw_x - 3, rail_y - 8),
            rotation=ORIENT_HORIZ,
            anchor_pin="Out",
            section="stimulus",
        )
        _add_voltage_source_right(builder, "battery_emf", bat_v, bat_r_int, vbat, bat_x, rail_y)
    else:
        _add_voltage_source_left(builder, "bus_idle", bus_v, bus_r_src, vbus, bus_x, rail_y)
        _add_voltage_source_right(builder, "battery_idle", bat_v, bat_r_int, vbat, bat_x, rail_y)

    if scenario.load_events:
        step_r = float(scenario.params.get("step_load_ohm", elec.inactive_branch_resistance_ohm))
        step_sw_n = builder.power("bus_step_load_node", style="wire")
        step_ret = builder.ground("bus_step_load_return")
        step_cmd = builder.net("bus_step_load_cmd", style="wire")
        step_matrix = piecewise_points(
            0.0,
            scenario.load_events,
            control.event_edge_s,
            scenario.end_time_s,
            control.piecewise_hold_extension_s,
        )
        step_x = bus_x - 20
        builder.add_device(
            "S_bus_step",
            "controlled_switch_threshold",
            {
                "OnValue": profile.switch_control_on_threshold,
                "OffValue": profile.switch_control_off_threshold,
                "Ron": max(float(profile.load_switch_on_resistance_ohm), float(profile.switch_on_resistance_ohm)),
            },
            pins={"P": vbus, "N": step_sw_n, "In": step_cmd},
            position=(step_x, rail_y + 6),
            rotation=ORIENT_DOWN,
            flip_v=True,
            anchor_pin="P",
            section="stimulus",
        )
        builder.add_device("R_bus_step", "resistor", {"Value": step_r}, pins={"P": step_sw_n, "N": step_ret}, position=(step_x, rail_y + 14), rotation=ORIENT_DOWN, anchor_pin="P", section="stimulus")
        builder.add_device("GND_bus_step", "ground", pins={"G": step_ret}, position=(step_x, rail_y + 22), anchor_pin="G", section="stimulus")
        builder.add_device("PWL_bus_step", "piecewise_linear", {"TimeValueMatrix": step_matrix, "SamplingTime": sampling_zero}, pins={"Out": step_cmd}, position=(step_x - 8, rail_y + 9), rotation=ORIENT_HORIZ, anchor_pin="Out", section="stimulus")
        if stage.include_power_diagnostics:
            builder.add_scope("R_bus_step", ("Current",))
            builder.add_signal("bus_step_load_current", "R_bus_step - Current", "A")
