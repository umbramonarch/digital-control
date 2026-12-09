from __future__ import annotations

from pathlib import Path

from catalog.common import ORIENT_HORIZ, fmt_c_double, piecewise_points, strip_c_includes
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


def _render_c_sil_code(
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    project_root: Path,
) -> str:
    firmware_dir = project_root / "firmware"
    header_text = (firmware_dir / "sbb_control.h").read_text(encoding="utf-8")
    source_raw = (firmware_dir / "sbb_control.c").read_text(encoding="utf-8")
    source_text = strip_c_includes(source_raw, ('#include "sbb_control.h"', "#include <math.h>"))

    elec = spec.electrical
    bus = elec.dc_bus
    bat = elec.battery
    ctrl = spec.control
    tuning = ctrl.tuning
    ts = 1.0 / float(elec.control_update_frequency_hz)

    charge_v = float(
        scenario.charge_voltage_target_v
        if scenario.charge_voltage_target_v is not None
        else (bat.float_voltage_v if bat.float_voltage_v is not None else bat.nominal_voltage_v)
    )
    charge_i = float(
        scenario.charge_current_limit_a
        if scenario.charge_current_limit_a is not None
        else (bat.max_charge_current_a if bat.max_charge_current_a is not None else (bat.nominal_current_a or 1.0))
    )
    discharge_v = float(
        scenario.discharge_voltage_target_v
        if scenario.discharge_voltage_target_v is not None
        else bus.nominal_voltage_v
    )
    discharge_i = float(
        scenario.discharge_current_limit_a
        if scenario.discharge_current_limit_a is not None
        else (bus.max_discharge_current_a if bus.max_discharge_current_a is not None else (bus.nominal_current_a or 1.0))
    )

    mcu_spec = ctrl.mcu_quantization
    mcu_enabled = 1 if (stage.sil_tier == "mcu" or (mcu_spec is not None and mcu_spec.enabled)) else 0
    adc_bits = int(mcu_spec.adc_bits) if mcu_spec is not None else 12
    adc_i_fs = float(mcu_spec.adc_current_full_scale_a) if mcu_spec is not None else max(charge_i, discharge_i) * 2.0
    adc_v_fs = float(mcu_spec.adc_voltage_full_scale_v) if mcu_spec is not None else max(float(bus.max_voltage_v), float(bat.max_voltage_v)) * 2.0
    pwm_bits = int(mcu_spec.pwm_bits) if mcu_spec is not None else 11

    cfg_fields = ",\n    ".join([
        fmt_c_double(elec.switching_frequency_hz),
        fmt_c_double(ts),
        fmt_c_double(bus.nominal_voltage_v),
        fmt_c_double(bus.min_voltage_v),
        fmt_c_double(bus.max_voltage_v),
        fmt_c_double(bat.nominal_voltage_v),
        fmt_c_double(bat.min_voltage_v),
        fmt_c_double(bat.max_voltage_v),
        fmt_c_double(charge_v),
        fmt_c_double(charge_i),
        fmt_c_double(discharge_v),
        fmt_c_double(discharge_i),
        fmt_c_double(ctrl.minimum_duty),
        fmt_c_double(ctrl.maximum_duty),
        fmt_c_double(ctrl.buck_boost_transition_margin),
        fmt_c_double(tuning.voltage_kp),
        fmt_c_double(tuning.voltage_ki),
        fmt_c_double(tuning.current_kp),
        fmt_c_double(tuning.current_ki),
        fmt_c_double(ctrl.duty_saturation_tolerance),
        str(mcu_enabled),
        str(adc_bits),
        fmt_c_double(adc_i_fs),
        fmt_c_double(adc_v_fs),
        str(pwm_bits),
    ])

    simba_glue = "\n".join([
        "static const SbbConfig CFG = {",
        "    " + cfg_fields,
        "};",
        "typedef struct {",
        "    SbbRegisters regs;",
        "} model_data;",
        "model_data data;",
        "void initialize() {",
        "    sbb_init(&data.regs);",
        "}",
        "void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {",
        "    SbbInputs in_vals;",
        "    SbbOutputs out_vals;",
        "    (void)time;",
        "    (void)time_step;",
        "    in_vals.vbus_v = inputs[0];",
        "    in_vals.vbat_v = inputs[1];",
        "    in_vals.il_a = inputs[2];",
        "    in_vals.ibus_a = inputs[3];",
        "    in_vals.ibat_a = inputs[4];",
        "    in_vals.mode_cmd = inputs[5];",
        "    in_vals.enable_cmd = inputs[6];",
        "    out_vals = sbb_step(&CFG, &data.regs, in_vals);",
        "    outputs[0] = out_vals.duty_buck;",
        "    outputs[1] = out_vals.duty_boost;",
        "    outputs[2] = out_vals.enable;",
        "    outputs[3] = out_vals.mode;",
        "    outputs[4] = out_vals.region;",
        "    outputs[5] = out_vals.iref_a;",
        "}",
        "void terminate() {",
        "}",
        "double next_discontinuity_event(double time, double time_step) {",
        "    (void)time;",
        "    (void)time_step;",
        "    return SIMBA_EVENT_TIME_UNDEFINED;",
        "}",
        "void* snapshot(snapshot_mode mode, void* snapshot_ptr) {",
        "    model_data* model_data_ptr;",
        "    switch (mode) {",
        "        case SNAPSHOT_CREATE:",
        "            model_data_ptr = (model_data*)malloc(sizeof(model_data));",
        "            if (model_data_ptr == 0) return 0;",
        "            *model_data_ptr = data;",
        "            return (void*)model_data_ptr;",
        "        case SNAPSHOT_UPDATE:",
        "            model_data_ptr = (model_data*)snapshot_ptr;",
        "            *model_data_ptr = data;",
        "            return snapshot_ptr;",
        "        case SNAPSHOT_LOAD:",
        "            model_data_ptr = (model_data*)snapshot_ptr;",
        "            data = *model_data_ptr;",
        "            return snapshot_ptr;",
        "        case SNAPSHOT_DELETE:",
        "            free(snapshot_ptr);",
        "            return 0;",
        "    }",
        "    return 0;",
        "}",
    ])

    return "\n".join([
        '#include "simba_library.h"',
        "#include <stdlib.h>",
        "#include <math.h>",
        header_text,
        source_text,
        simba_glue,
    ])


def build_c_sil(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    sense_bus: SenseBus,
    gate_bus: GateBus,
    project_root: Path,
) -> None:
    ctrl = spec.control
    sampling_zero = float(ctrl.continuous_sampling_time)
    ts = 1.0 / float(spec.electrical.control_update_frequency_hz)
    code_str = _render_c_sil_code(spec, stage, scenario, project_root)

    sampled_vbus = builder.net("sampled_vbus", style="wire")
    sampled_vbat = builder.net("sampled_vbat", style="wire")
    sampled_il = builder.net("sampled_il", style="wire")
    sampled_ibus = builder.net("sampled_ibus", style="wire")
    sampled_ibat = builder.net("sampled_ibat", style="wire")

    mode_cmd = builder.net("c_sil_mode_cmd", style="label")
    enable_cmd = builder.net("c_sil_enable_cmd", style="label")
    region_out = builder.net("c_sil_region_out", style="label")
    iref_out = builder.net("c_sil_iref_out", style="label")

    mode_matrix = piecewise_points(
        _initial_mode_code(scenario),
        scenario.mode_events,
        ctrl.event_edge_s,
        scenario.end_time_s,
        ctrl.piecewise_hold_extension_s,
    )
    enable_val = 0.0 if scenario.mode == "idle" else 1.0

    builder.add_device("PWL_mode_cmd", "piecewise_linear", {"TimeValueMatrix": mode_matrix, "SamplingTime": sampling_zero}, pins={"Out": mode_cmd}, position=(74, 102), rotation=ORIENT_HORIZ, anchor_pin="Out", section="control")
    builder.add_device("K_ENABLE_CMD", "constant", {"Value": enable_val, "SamplingTime": sampling_zero}, pins={"Out": enable_cmd}, position=(74, 112), rotation=ORIENT_HORIZ, anchor_pin="Out", section="control")

    builder.add_device("ZOH_vbus", "zero_order_hold", {"SamplingTime": ts}, pins={"In": sense_bus.net("avg_vbus"), "Out": sampled_vbus}, position=(32, 62), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("ZOH_vbat", "zero_order_hold", {"SamplingTime": ts}, pins={"In": sense_bus.net("avg_vbat"), "Out": sampled_vbat}, position=(32, 72), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("ZOH_iL", "zero_order_hold", {"SamplingTime": ts}, pins={"In": sense_bus.net("avg_il"), "Out": sampled_il}, position=(32, 82), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("ZOH_ibus", "zero_order_hold", {"SamplingTime": ts}, pins={"In": sense_bus.net("avg_ibus"), "Out": sampled_ibus}, position=(32, 92), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("ZOH_ibat", "zero_order_hold", {"SamplingTime": ts}, pins={"In": sense_bus.net("avg_ibat"), "Out": sampled_ibat}, position=(32, 102), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")

    builder.add_device("SCOPE_vbus", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_vbus}, position=(46, 62), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_vbat", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_vbat}, position=(46, 72), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_iL", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_il}, position=(46, 82), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_ibus", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_ibus}, position=(46, 92), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_ibat", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_ibat}, position=(46, 102), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")

    duty_buck = gate_bus.channel("duty_buck")
    duty_boost = gate_bus.channel("duty_boost")
    enable = gate_bus.channel("enable")
    mode = gate_bus.channel("mode")

    builder.add_device(
        "CTRL_C",
        "c_code",
        {
            "NumberOfInputs": 7,
            "NumberOfOutputs": 6,
            "SamplingTime": ts,
            "Code": code_str,
        },
        pins={
            "inputs[0]": sense_bus.net("avg_vbus"),
            "inputs[1]": sense_bus.net("avg_vbat"),
            "inputs[2]": sense_bus.net("avg_il"),
            "inputs[3]": sense_bus.net("avg_ibus"),
            "inputs[4]": sense_bus.net("avg_ibat"),
            "inputs[5]": mode_cmd,
            "inputs[6]": enable_cmd,
            "outputs[0]": duty_buck,
            "outputs[1]": duty_boost,
            "outputs[2]": enable,
            "outputs[3]": mode,
            "outputs[4]": region_out,
            "outputs[5]": iref_out,
        },
        position=(104, 68),
        section="control",
    )

    builder.add_device("SCOPE_duty_buck", "control_scope", {"SamplingTime": ts}, pins={"In": duty_buck}, position=(146, 62), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_duty_boost", "control_scope", {"SamplingTime": ts}, pins={"In": duty_boost}, position=(146, 70), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_enable", "control_scope", {"SamplingTime": ts}, pins={"In": enable}, position=(146, 78), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_mode", "control_scope", {"SamplingTime": ts}, pins={"In": mode}, position=(146, 86), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_region", "control_scope", {"SamplingTime": ts}, pins={"In": region_out}, position=(146, 94), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")
    builder.add_device("SCOPE_iref", "control_scope", {"SamplingTime": ts}, pins={"In": iref_out}, position=(146, 102), rotation=ORIENT_HORIZ, anchor_pin="In", section="control")

    builder.add_signal("duty_buck", "SCOPE_duty_buck - Value", "1", ts)
    builder.add_signal("duty_boost", "SCOPE_duty_boost - Value", "1", ts)
    builder.add_signal("enable", "SCOPE_enable - Value", "1", ts)
    builder.add_signal("mode", "SCOPE_mode - Value", "1", ts)
    builder.add_signal("region", "SCOPE_region - Value", "1", ts)
    builder.add_signal("current_reference", "SCOPE_iref - Value", "A", ts)
    builder.add_signal("measured_bus_voltage", "SCOPE_vbus - Value", "V", ts)
    builder.add_signal("measured_battery_voltage", "SCOPE_vbat - Value", "V", ts)
    builder.add_signal("measured_inductor_current", "SCOPE_iL - Value", "A", ts)
    builder.add_signal("measured_bus_current", "SCOPE_ibus - Value", "A", ts)
    builder.add_signal("measured_battery_current", "SCOPE_ibat - Value", "A", ts)
