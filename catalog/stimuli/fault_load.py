from __future__ import annotations

from catalog.common import piecewise_points
from powersim.ir import CircuitBuilder, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def build_fault_load(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    power_bus: PowerBus,
) -> None:
    profile = spec.component_profiles[stage.component_profile]
    electrical = spec.electrical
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
        else float(electrical.inactive_fault_resistance_ohm)
    )
    fault_sw_out = builder.power("fault_switch_output")
    fault_ret = builder.ground("fault_return")
    fault_cmd = builder.net("fault_command")
    vout = power_bus.port("vout")

    builder.add_device(
        "S_fault",
        "controlled_switch_threshold",
        {
            "OnValue": profile.switch_control_on_threshold,
            "OffValue": profile.switch_control_off_threshold,
            "Ron": profile.fault_switch_on_resistance_ohm,
        },
        pins={"P": vout, "N": fault_sw_out, "In": fault_cmd},
        position=(184, 66),
        section="stimulus",
    )
    if scenario.fault_inductance_h is not None:
        fault_rl = builder.power("fault_resistor_inductor")
        builder.add_device("R_fault", "resistor", {"Value": fault_r}, pins={"P": fault_sw_out, "N": fault_rl}, position=(196, 66), section="stimulus")
        builder.add_device("L_fault", "inductor", {"Value": float(scenario.fault_inductance_h), "Iinit": 0.0}, pins={"P": fault_rl, "N": fault_ret}, position=(206, 66), section="stimulus")
    else:
        builder.add_device("R_fault", "resistor", {"Value": fault_r}, pins={"P": fault_sw_out, "N": fault_ret}, position=(196, 66), section="stimulus")

    builder.add_device("GND_fault", "ground", pins={"G": fault_ret}, position=(219, 72), section="stimulus")
    builder.add_device("PWL_fault", "piecewise_linear", {"TimeValueMatrix": fault_matrix, "SamplingTime": sampling_zero}, pins={"Out": fault_cmd}, position=(166, 56), section="stimulus")

    if stage.include_power_diagnostics:
        builder.add_scope("R_fault", ("Current",))
        builder.add_signal("fault_current", "R_fault - Current", "A")

    if stage.include_stress_signals:
        builder.add_device("SCOPE_fault_cmd", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": fault_cmd}, position=(174, 56), section="stimulus")
        builder.add_signal("fault_activation", "SCOPE_fault_cmd - Value", "1")
