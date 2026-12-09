from __future__ import annotations

from typing import Any

from catalog.common import ORIENT_DOWN, ShuntColumn, piecewise_points
from powersim.ir import CircuitBuilder, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _build_single_branch(
    builder: CircuitBuilder,
    profile: Any,
    control: Any,
    stage: StageSpec,
    scenario: ScenarioSpec,
    vout: Any,
    suffix: str,
    fault_r: float,
    fault_l: float | None,
    events: tuple[Any, ...],
    col_x: int,
    rail_y: int,
    pwl_x: int,
    pwl_y: int,
) -> None:
    sampling_zero = float(control.continuous_sampling_time)
    fault_matrix = piecewise_points(
        0.0,
        events,
        control.event_edge_s,
        scenario.end_time_s,
        control.piecewise_hold_extension_s,
    )
    tag = "_" + suffix if suffix else ""
    sw_name = "S_fault" + tag
    r_name = "R_fault" + tag
    l_name = "L_fault" + tag
    gnd_name = "GND_fault" + tag
    pwl_name = "PWL_fault" + tag
    scope_name = "SCOPE_fault_cmd" + tag
    fault_sw_out = builder.power("fault_switch_output" + tag, style="wire")
    fault_ret = builder.ground("fault_return" + tag, style="local_ground")
    fault_cmd = builder.net("fault_command" + tag)

    col = ShuntColumn(col_x, rail_y, drop=6, step_gap=2)
    col.place_down(
        builder,
        sw_name,
        "controlled_switch_threshold",
        {
            "OnValue": profile.switch_control_on_threshold,
            "OffValue": profile.switch_control_off_threshold,
            "Ron": profile.fault_switch_on_resistance_ohm,
        },
        pins={"P": vout, "N": fault_sw_out, "In": fault_cmd},
        anchor_pin="P",
        height=6,
        rotation=ORIENT_DOWN,
        section="stimulus",
    )
    if fault_l is not None and float(fault_l) > 0.0:
        fault_rl = builder.power("fault_resistor_inductor" + tag, style="wire")
        col.place_down(builder, r_name, "resistor", {"Value": fault_r}, pins={"P": fault_sw_out, "N": fault_rl}, section="stimulus")
        end_y = col.place_down(builder, l_name, "inductor", {"Value": float(fault_l), "Iinit": 0.0}, pins={"P": fault_rl, "N": fault_ret}, section="stimulus")
    else:
        end_y = col.place_down(builder, r_name, "resistor", {"Value": fault_r}, pins={"P": fault_sw_out, "N": fault_ret}, section="stimulus")

    builder.add_device(gnd_name, "ground", pins={"G": fault_ret}, position=(col_x, end_y + 2), anchor_pin="G", section="stimulus")
    builder.add_device(pwl_name, "piecewise_linear", {"TimeValueMatrix": fault_matrix, "SamplingTime": sampling_zero}, pins={"Out": fault_cmd}, position=(pwl_x, pwl_y), anchor_pin="Out", section="stimulus")

    if stage.include_power_diagnostics:
        builder.add_scope(r_name, ("Current",))
        builder.add_signal("fault_current" + tag, r_name + " - Current", "A")

    if stage.include_stress_signals:
        builder.add_device(scope_name, "control_scope", {"SamplingTime": sampling_zero}, pins={"In": fault_cmd}, position=(pwl_x + 22, pwl_y), anchor_pin="In", section="stimulus")
        builder.add_signal("fault_activation" + tag, scope_name + " - Value", "1")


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
    vout = power_bus.port("vout")
    layout = power_bus.metadata.get("layout", {})
    rail_y = int(layout.get("rail_y", 24))
    x_fault_start = int(layout.get("x_fault_start", 174))
    pwl_base_y = int(layout.get("control_y", 80)) + 48

    branches = getattr(scenario, "fault_branches", ())
    if branches:
        for idx, branch in enumerate(branches):
            col_x = x_fault_start + idx * 20
            pwl_x = x_fault_start + (idx % 2) * 38
            pwl_y = pwl_base_y + (idx // 2) * 12
            _build_single_branch(
                builder,
                profile,
                control,
                stage,
                scenario,
                vout,
                branch.id,
                float(branch.resistance_ohm),
                branch.inductance_h,
                branch.events,
                col_x,
                rail_y,
                pwl_x,
                pwl_y,
            )
        return

    fault_r = (
        float(scenario.fault_resistance_ohm)
        if scenario.fault_resistance_ohm is not None
        else float(electrical.inactive_fault_resistance_ohm)
    )
    single_pwl_x = max(x_fault_start, 206) if stage.include_stress_signals else x_fault_start
    single_pwl_y = int(layout.get("diag_y", 132)) if stage.include_stress_signals else pwl_base_y
    _build_single_branch(
        builder,
        profile,
        control,
        stage,
        scenario,
        vout,
        "",
        fault_r,
        scenario.fault_inductance_h,
        scenario.fault_events,
        x_fault_start,
        rail_y,
        single_pwl_x,
        single_pwl_y,
    )
