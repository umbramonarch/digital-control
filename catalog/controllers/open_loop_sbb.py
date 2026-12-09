from __future__ import annotations

from pathlib import Path

from catalog.common import ORIENT_HORIZ, piecewise_points
from powersim.ir import CircuitBuilder, GateBus, SenseBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _initial_mode_code(scenario: ScenarioSpec) -> float:
    if "initial_mode_code" in scenario.params:
        return float(scenario.params["initial_mode_code"])
    if scenario.mode == "idle":
        return 0.0
    if scenario.mode == "charge" or scenario.mode == "bidirectional":
        return 1.0
    return 2.0


def build_open_loop(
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
    edge_s = float(control.event_edge_s)
    hold_s = float(control.piecewise_hold_extension_s)
    end_s = float(scenario.end_time_s)

    buck_matrix = piecewise_points(float(scenario.initial_duty_buck), scenario.duty_buck_events, edge_s, end_s, hold_s)
    boost_matrix = piecewise_points(float(scenario.initial_duty_boost), scenario.duty_boost_events, edge_s, end_s, hold_s)
    mode_matrix = piecewise_points(_initial_mode_code(scenario), scenario.mode_events, edge_s, end_s, hold_s)
    enable_val = 0.0 if scenario.mode == "idle" else 1.0

    duty_buck = gate_bus.channel("duty_buck")
    duty_boost = gate_bus.channel("duty_boost")
    enable = gate_bus.channel("enable")
    mode = gate_bus.channel("mode")

    builder.add_device("PWL_duty_buck", "piecewise_linear", {"TimeValueMatrix": buck_matrix, "SamplingTime": sampling_zero}, pins={"Out": duty_buck}, position=(84, 62), rotation=ORIENT_HORIZ, anchor_pin="Out", section="control")
    builder.add_device("PWL_duty_boost", "piecewise_linear", {"TimeValueMatrix": boost_matrix, "SamplingTime": sampling_zero}, pins={"Out": duty_boost}, position=(84, 72), rotation=ORIENT_HORIZ, anchor_pin="Out", section="control")
    builder.add_device("K_ENABLE", "constant", {"Value": enable_val, "SamplingTime": sampling_zero}, pins={"Out": enable}, position=(84, 82), rotation=ORIENT_HORIZ, anchor_pin="Out", section="control")
    builder.add_device("PWL_mode", "piecewise_linear", {"TimeValueMatrix": mode_matrix, "SamplingTime": sampling_zero}, pins={"Out": mode}, position=(84, 92), rotation=ORIENT_HORIZ, anchor_pin="Out", section="control")

    builder.add_device("SCOPE_duty_buck", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": duty_buck}, position=(104, 62), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_duty_boost", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": duty_boost}, position=(104, 72), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_enable", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": enable}, position=(104, 82), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_mode", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": mode}, position=(104, 92), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")

    builder.add_device("SCOPE_vbus", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sense_bus.net("avg_vbus")}, position=(34, 62), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_vbat", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sense_bus.net("avg_vbat")}, position=(34, 72), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_iL", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sense_bus.net("avg_il")}, position=(34, 82), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_ibus", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sense_bus.net("avg_ibus")}, position=(34, 92), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_ibat", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sense_bus.net("avg_ibat")}, position=(34, 102), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")

    builder.add_signal("duty_buck", "SCOPE_duty_buck - Value", "1")
    builder.add_signal("duty_boost", "SCOPE_duty_boost - Value", "1")
    builder.add_signal("enable", "SCOPE_enable - Value", "1")
    builder.add_signal("mode", "SCOPE_mode - Value", "1")
    builder.add_signal("measured_inductor_current", "SCOPE_iL - Value", "A")
    builder.add_signal("measured_bus_current", "SCOPE_ibus - Value", "A")
    builder.add_signal("measured_battery_current", "SCOPE_ibat - Value", "A")
    builder.add_signal("measured_bus_voltage", "SCOPE_vbus - Value", "V")
    builder.add_signal("measured_battery_voltage", "SCOPE_vbat - Value", "V")
