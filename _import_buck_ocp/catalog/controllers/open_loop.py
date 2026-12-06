from __future__ import annotations

from catalog.common import piecewise_points
from powersim.ir import CircuitBuilder, GateBus, SenseBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def build_open_loop(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    sense_bus: SenseBus,
    gate_bus: GateBus,
) -> None:
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    duty_matrix = piecewise_points(
        float(scenario.initial_duty),
        scenario.duty_events,
        control.event_edge_s,
        scenario.end_time_s,
        control.piecewise_hold_extension_s,
    )
    builder.add_device("PWL_duty", "piecewise_linear", {"TimeValueMatrix": duty_matrix, "SamplingTime": sampling_zero}, pins={"Out": gate_bus.duty}, position=(40, 118), section="control")
    builder.add_device("K_ENABLE", "constant", {"Value": 1.0, "SamplingTime": sampling_zero}, pins={"Out": gate_bus.enable}, position=(40, 130), section="control")
    builder.add_device("SCOPE_duty", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": gate_bus.duty}, position=(62, 108), section="control")
    builder.add_device("SCOPE_iL", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sense_bus.avg_il}, position=(124, 108), section="control")
    builder.add_device("SCOPE_vin", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sense_bus.avg_vin}, position=(124, 118), section="control")
    builder.add_device("SCOPE_vout", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sense_bus.avg_vout}, position=(124, 128), section="control")

    builder.add_signal("duty", "SCOPE_duty - Value", "1")
    builder.add_signal("measured_current", "SCOPE_iL - Value", "A")
    builder.add_signal("input_voltage", "SCOPE_vin - Value", "V")
    builder.add_signal("measured_output_voltage", "SCOPE_vout - Value", "V")
