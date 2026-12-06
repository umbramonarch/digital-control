from __future__ import annotations

import inspect
from collections.abc import Callable
from pathlib import Path
from typing import Any

from catalog.registry import get as get_plugin
from catalog.registry import register_builtin_plugins
from powersim.datasheets import DatasheetPackage
from powersim.ir import CircuitBlueprint, CircuitBuilder
from powersim.schema import LayoutSpec, ProjectSpec, ScenarioSpec, StageSpec

register_builtin_plugins()


def _merge_solver(spec: ProjectSpec, stage: StageSpec, scenario: ScenarioSpec) -> dict[str, Any]:
    solver: dict[str, Any] = {
        "fixed_time_step": bool(spec.solver.fixed_time_step),
        "time_step_s": float(spec.solver.time_step_s),
        "end_time_s": float(spec.solver.end_time_s),
        "extra": dict(spec.solver.extra),
    }
    for overlay in (stage.solver, scenario.solver):
        for key, value in overlay.items():
            if key == "extra" and isinstance(value, dict):
                solver["extra"].update(value)
            else:
                solver[key] = value
    solver["end_time_s"] = float(scenario.end_time_s)
    return solver


def _positional_arity(fn: Callable[..., Any]) -> int:
    params = inspect.signature(fn).parameters.values()
    if any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params):
        return len(tuple(params)) + 1
    return sum(
        1
        for p in params
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    )


def compile_scenario(
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    project_root: Path,
    layout: LayoutSpec | None = None,
) -> CircuitBlueprint:
    builder = CircuitBuilder()

    plant_fn = get_plugin("plant", stage.plant_plugin)
    power_bus = plant_fn(builder, spec, stage, scenario)

    afe_fn = get_plugin("afe", stage.afe_plugin)
    if _positional_arity(afe_fn) >= 5:
        sense_bus, gate_bus = afe_fn(builder, spec, stage, scenario, power_bus)
    else:
        sense_bus, gate_bus = afe_fn(builder, spec, stage, power_bus)

    stimulus_fn = get_plugin("stimulus", stage.stimulus_plugin)
    stimulus_fn(builder, spec, stage, scenario, power_bus)

    if stage.ic_plugin is not None:
        ic_fn = get_plugin("ic", stage.ic_plugin)
        ic_fn(builder, spec, stage, scenario, sense_bus, project_root)

    controller_fn = get_plugin("controller", stage.controller_plugin)
    controller_fn(builder, spec, stage, scenario, sense_bus, gate_bus, project_root)

    solver = _merge_solver(spec, stage, scenario)
    metadata: dict[str, Any] = {
        "system_id": spec.id,
        "topology": spec.topology,
        "stage": stage.id,
        "scenario": scenario.id,
        "plant_plugin": stage.plant_plugin,
        "afe_plugin": stage.afe_plugin,
        "controller_plugin": stage.controller_plugin,
        "stimulus_plugin": stage.stimulus_plugin,
        "ic_plugin": stage.ic_plugin,
        "sil_tier": stage.sil_tier,
        "component_profile": stage.component_profile,
        "initial_values": dict(power_bus.initial_values),
    }
    port_orientation = getattr(spec.electrical, "port_orientation", None)
    if port_orientation is not None:
        metadata["port_orientation"] = port_orientation
    mode = getattr(scenario, "mode", None)
    if mode is not None:
        metadata["mode"] = mode
    if "vbus_v" in power_bus.initial_values:
        metadata["initial_bus_voltage_v"] = power_bus.initial("vbus_v")
    if "vbat_v" in power_bus.initial_values:
        metadata["initial_battery_voltage_v"] = power_bus.initial("vbat_v")
    if "il_a" in power_bus.initial_values:
        metadata["initial_inductor_current_a"] = power_bus.initial("il_a")

    design_name = f"{scenario.id}_{stage.id}"
    return builder.build(design_name, solver=solver, metadata=metadata, layout=layout)


def calculate_design(
    spec: ProjectSpec,
    datasheet: DatasheetPackage | None = None,
    plugin_name: str | None = None,
) -> dict[str, Any]:
    resolved_name = plugin_name if plugin_name is not None else spec.calculator_plugin
    if not resolved_name:
        raise ValueError("calculator plugin name is required")
    calc_fn = get_plugin("calculator", resolved_name)
    return calc_fn(spec, datasheet)
