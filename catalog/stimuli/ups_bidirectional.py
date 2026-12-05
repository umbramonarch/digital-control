from __future__ import annotations

from catalog.common import piecewise_points
from powersim.ir import CircuitBuilder, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _add_voltage_source_branch(
    builder: CircuitBuilder,
    prefix: str,
    voltage_v: float,
    series_r_ohm: float,
    port_net,
    x_pos: int,
    y_pos: int,
) -> None:
    src_ret = builder.ground(prefix + "_return")
    if series_r_ohm > 0.0:
        src_pos = builder.power(prefix + "_pos")
        builder.add_device("V_" + prefix, "dc_voltage_source", {"Voltage": voltage_v}, pins={"P": src_pos, "N": src_ret}, position=(x_pos, y_pos), section="stimulus")
        builder.add_device("R_" + prefix, "resistor", {"Value": series_r_ohm}, pins={"P": src_pos, "N": port_net}, position=(x_pos + 12, y_pos), section="stimulus")
    else:
        builder.add_device("V_" + prefix, "dc_voltage_source", {"Voltage": voltage_v}, pins={"P": port_net, "N": src_ret}, position=(x_pos, y_pos), section="stimulus")
    builder.add_device("GND_" + prefix, "ground", pins={"G": src_ret}, position=(x_pos, y_pos + 14), section="stimulus")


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
        _add_voltage_source_branch(builder, "bus_mains", bus_v, bus_r_src, vbus, 0, 16)
        if scenario.battery_load_ohm is not None:
            bat_load_ret = builder.ground("bat_load_return")
            builder.add_device("R_bat_load", "resistor", {"Value": float(scenario.battery_load_ohm)}, pins={"P": vbat, "N": bat_load_ret}, position=(244, 16), section="stimulus")
            builder.add_device("GND_bat_load", "ground", pins={"G": bat_load_ret}, position=(244, 30), section="stimulus")
            if stage.include_power_diagnostics:
                builder.add_scope("R_bat_load", ("Current",))
                builder.add_signal("battery_load_current", "R_bat_load - Current", "A")
        else:
            _add_voltage_source_branch(builder, "battery_emf", bat_v, bat_r_int, vbat, 244, 16)
    elif scenario.mode == "discharge":
        bus_load_ret = builder.ground("bus_load_return")
        builder.add_device("R_bus_load", "resistor", {"Value": bus_load_ohm}, pins={"P": vbus, "N": bus_load_ret}, position=(0, 16), section="stimulus")
        builder.add_device("GND_bus_load", "ground", pins={"G": bus_load_ret}, position=(0, 30), section="stimulus")
        if stage.include_power_diagnostics:
            builder.add_scope("R_bus_load", ("Current",))
            builder.add_signal("bus_load_current", "R_bus_load - Current", "A")
        _add_voltage_source_branch(builder, "battery_emf", bat_v, bat_r_int, vbat, 244, 16)
    elif scenario.mode == "bidirectional":
        bus_load_ret = builder.ground("bus_load_return")
        builder.add_device("R_bus_load", "resistor", {"Value": bus_load_ohm}, pins={"P": vbus, "N": bus_load_ret}, position=(0, 44), section="stimulus")
        builder.add_device("GND_bus_load", "ground", pins={"G": bus_load_ret}, position=(0, 58), section="stimulus")
        if stage.include_power_diagnostics:
            builder.add_scope("R_bus_load", ("Current",))
            builder.add_signal("bus_load_current", "R_bus_load - Current", "A")

        mains_ret = builder.ground("bus_mains_return")
        mains_src = builder.power("bus_mains_src")
        mains_sw_in = builder.power("bus_mains_sw_in") if bus_r_src > 0.0 else mains_src
        mains_cmd = builder.net("mains_present_cmd")
        builder.add_device("V_bus_mains", "dc_voltage_source", {"Voltage": bus_v}, pins={"P": mains_src, "N": mains_ret}, position=(-24, 16), section="stimulus")
        builder.add_device("GND_bus_mains", "ground", pins={"G": mains_ret}, position=(-24, 30), section="stimulus")
        if bus_r_src > 0.0:
            builder.add_device("R_bus_mains", "resistor", {"Value": bus_r_src}, pins={"P": mains_src, "N": mains_sw_in}, position=(-12, 16), section="stimulus")
        builder.add_device(
            "S_bus_mains",
            "controlled_switch_threshold",
            {
                "OnValue": profile.switch_control_on_threshold,
                "OffValue": profile.switch_control_off_threshold,
                "Ron": max(float(profile.load_switch_on_resistance_ohm), float(profile.switch_on_resistance_ohm)),
            },
            pins={"P": mains_sw_in, "N": vbus, "In": mains_cmd},
            position=(0, 16),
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
            position=(-12, 4),
            section="stimulus",
        )
        _add_voltage_source_branch(builder, "battery_emf", bat_v, bat_r_int, vbat, 244, 16)
    else:
        _add_voltage_source_branch(builder, "bus_idle", bus_v, bus_r_src, vbus, 0, 16)
        _add_voltage_source_branch(builder, "battery_idle", bat_v, bat_r_int, vbat, 244, 16)

    if scenario.load_events:
        step_r = float(scenario.params.get("step_load_ohm", elec.inactive_branch_resistance_ohm))
        step_sw_n = builder.power("bus_step_load_node")
        step_ret = builder.ground("bus_step_load_return")
        step_cmd = builder.net("bus_step_load_cmd")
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
            pins={"P": vbus, "N": step_sw_n, "In": step_cmd},
            position=(0, 72),
            section="stimulus",
        )
        builder.add_device("R_bus_step", "resistor", {"Value": step_r}, pins={"P": step_sw_n, "N": step_ret}, position=(12, 72), section="stimulus")
        builder.add_device("GND_bus_step", "ground", pins={"G": step_ret}, position=(12, 86), section="stimulus")
        builder.add_device("PWL_bus_step", "piecewise_linear", {"TimeValueMatrix": step_matrix, "SamplingTime": sampling_zero}, pins={"Out": step_cmd}, position=(-12, 72), section="stimulus")
        if stage.include_power_diagnostics:
            builder.add_scope("R_bus_step", ("Current",))
            builder.add_signal("bus_step_load_current", "R_bus_step - Current", "A")
