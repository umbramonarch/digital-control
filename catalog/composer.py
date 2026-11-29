from __future__ import annotations

from pathlib import Path
from typing import Any

from catalog.afe.buck_afe import build_buck_afe
from catalog.controllers.c_sil import build_c_sil
from catalog.controllers.open_loop import build_open_loop
from catalog.plants.buck_nonsync import build_buck_nonsync
from catalog.plants.buck_nonsync_detailed import build_buck_nonsync_detailed
from catalog.stimuli.fault_load import build_fault_load
from powersim.ir import CircuitBlueprint, CircuitBuilder
from powersim.schema import LayoutSpec, ProjectSpec, ScenarioSpec, StageSpec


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


def compile_scenario(
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    project_root: Path,
    layout: LayoutSpec | None = None,
) -> CircuitBlueprint:
    builder = CircuitBuilder()

    if stage.plant_plugin == "buck_nonsync":
        power_bus = build_buck_nonsync(builder, spec, stage, scenario)
    elif stage.plant_plugin == "buck_nonsync_detailed":
        power_bus = build_buck_nonsync_detailed(builder, spec, stage, scenario)
    else:
        raise ValueError("unsupported plant plugin " + stage.plant_plugin)

    if stage.afe_plugin == "buck_afe":
        sense_bus, gate_bus = build_buck_afe(builder, spec, stage, power_bus)
    else:
        raise ValueError("unsupported afe plugin " + stage.afe_plugin)

    if stage.stimulus_plugin == "fault_load":
        build_fault_load(builder, spec, stage, scenario, power_bus)
    else:
        raise ValueError("unsupported stimulus plugin " + stage.stimulus_plugin)

    if stage.controller_plugin == "open_loop":
        build_open_loop(builder, spec, stage, scenario, sense_bus, gate_bus)
    elif stage.controller_plugin == "c_sil":
        build_c_sil(builder, spec, stage, scenario, sense_bus, gate_bus, project_root)
    else:
        raise ValueError("unsupported controller plugin " + stage.controller_plugin)

    solver = _merge_solver(spec, stage, scenario)
    metadata = {
        "system_id": spec.id,
        "stage": stage.id,
        "scenario": scenario.id,
        "controller_plugin": stage.controller_plugin,
        "sil_tier": stage.sil_tier,
        "component_profile": stage.component_profile,
        "input_voltage_v": power_bus.vin_v,
        "initial_output_voltage_v": power_bus.initial_vout_v,
        "initial_inductor_current_a": power_bus.initial_il_a,
    }
    design_name = f"{scenario.id}_{stage.id}"
    return builder.build(design_name, solver=solver, metadata=metadata, layout=layout)
