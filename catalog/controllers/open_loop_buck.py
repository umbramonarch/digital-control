from __future__ import annotations

from pathlib import Path

from catalog.common import piecewise_points
from powersim.ir import CircuitBuilder, GateBus, SenseBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def build_open_loop_buck(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    sense_bus: SenseBus,
    gate_bus: GateBus,
    project_root: Path,
) -> None:
    _ = (stage, project_root)
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    duty_matrix = piecewise_points(
        float(scenario.initial_duty),
        scenario.duty_events,
        control.event_edge_s,
        scenario.end_time_s,
        control.piecewise_hold_extension_s,
    )
    duty_net = gate_bus.channel("duty")
    enable_net = gate_bus.channel("enable")
    avg_il = sense_bus.net("avg_il")
    avg_vin = sense_bus.net("avg_vin")
    avg_vout = sense_bus.net("avg_vout")

    ctrl_y = int(sense_bus.metadata.get("control_y", 80))

    builder.add_device("SCOPE_iL", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": avg_il}, position=(34, ctrl_y), anchor_pin="In", section="control")
    builder.add_device("SCOPE_vin", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": avg_vin}, position=(34, ctrl_y + 12), anchor_pin="In", section="control")
    builder.add_device("SCOPE_vout", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": avg_vout}, position=(34, ctrl_y + 24), anchor_pin="In", section="control")

    builder.add_device("PWL_duty", "piecewise_linear", {"TimeValueMatrix": duty_matrix, "SamplingTime": sampling_zero}, pins={"Out": duty_net}, position=(84, ctrl_y), anchor_pin="Out", section="control")
    builder.add_device("SCOPE_duty", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": duty_net}, position=(108, ctrl_y), anchor_pin="In", section="control")
    builder.add_device("K_ENABLE", "constant", {"Value": 1.0, "SamplingTime": sampling_zero}, pins={"Out": enable_net}, position=(84, ctrl_y + 14), anchor_pin="Out", section="control")

    builder.add_signal("duty", "SCOPE_duty - Value", "1")
    builder.add_signal("measured_current", "SCOPE_iL - Value", "A")
    builder.add_signal("input_voltage", "SCOPE_vin - Value", "V")
    builder.add_signal("measured_output_voltage", "SCOPE_vout - Value", "V")
