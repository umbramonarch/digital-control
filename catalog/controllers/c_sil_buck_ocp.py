from __future__ import annotations

from pathlib import Path

from catalog.common import fmt_c_double, strip_c_includes
from powersim.ir import CircuitBuilder, GateBus, SenseBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _render_c_sil_code(
    spec: ProjectSpec,
    stage: StageSpec,
    project_root: Path,
) -> str:
    firmware_dir = project_root / "firmware"
    header_text = (firmware_dir / "ocp_control.h").read_text(encoding="utf-8")
    source_text = strip_c_includes(
        (firmware_dir / "ocp_control.c").read_text(encoding="utf-8"),
        ('#include "ocp_control.h"', "#include <math.h>"),
    )

    profile = spec.component_profiles[stage.component_profile]
    protection = spec.protection
    electrical = spec.electrical
    control = spec.control
    tuning = control.tuning
    ts = 1.0 / float(electrical.control_update_frequency_hz)

    mcu_spec = control.mcu_quantization
    mcu_enabled = 1 if (stage.sil_tier == "mcu" or (mcu_spec is not None and mcu_spec.enabled)) else 0
    adc_bits = int(mcu_spec.adc_bits) if mcu_spec is not None else 12
    adc_i_fs = float(mcu_spec.adc_current_full_scale_a) if mcu_spec is not None else 0.0
    adc_v_fs = float(mcu_spec.adc_voltage_full_scale_v) if mcu_spec is not None else 0.0
    pwm_bits = int(mcu_spec.pwm_bits) if mcu_spec is not None else 11

    cfg_fields = ",\n    ".join([
        fmt_c_double(protection.trip_current_a),
        fmt_c_double(protection.release_current_a),
        fmt_c_double(protection.detection_window_s),
        fmt_c_double(protection.classification_class_one_current_a),
        fmt_c_double(protection.classification_class_two_current_a),
        fmt_c_double(protection.classification_voltage_floor_v),
        fmt_c_double(protection.phase_one_current_a),
        fmt_c_double(protection.phase_one_duration_s),
        fmt_c_double(protection.phase_two_current_a),
        fmt_c_double(protection.phase_two_duration_s),
        fmt_c_double(protection.phase_three_current_a),
        fmt_c_double(protection.phase_three_duration_s),
        fmt_c_double(protection.recovery_release_time_s),
        fmt_c_double(protection.recovery_off_duration_s),
        fmt_c_double(protection.soft_start_duration_s),
        fmt_c_double(protection.maximum_duty),
        fmt_c_double(ts),
        fmt_c_double(profile.output_capacitance_f),
        fmt_c_double(tuning.proportional_gain),
        fmt_c_double(tuning.integral_gain),
        fmt_c_double(electrical.nominal_input_voltage_v),
        fmt_c_double(electrical.minimum_input_voltage_v),
        fmt_c_double(control.duty_saturation_tolerance),
        str(mcu_enabled),
        str(adc_bits),
        fmt_c_double(adc_i_fs),
        fmt_c_double(adc_v_fs),
        str(pwm_bits),
    ])

    simba_glue = "\n".join([
        "static const OcpConfig CFG = {",
        "    " + cfg_fields,
        "};",
        "typedef struct {",
        "    OcpRegisters regs;",
        "} model_data;",
        "model_data data;",
        "void initialize() {",
        "    ocp_init(&data.regs);",
        "}",
        "void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {",
        "    OcpInputs in_vals;",
        "    OcpOutputs out_vals;",
        "    (void)time;",
        "    (void)time_step;",
        "    in_vals.i_meas_a = inputs[0];",
        "    in_vals.vin_meas_v = inputs[1];",
        "    in_vals.vout_meas_v = inputs[2];",
        "    out_vals = ocp_step(&CFG, &data.regs, in_vals);",
        "    outputs[0] = out_vals.duty;",
        "    outputs[1] = out_vals.enable;",
        "    outputs[2] = out_vals.state;",
        "    outputs[3] = out_vals.phase;",
        "    outputs[4] = out_vals.iref_a;",
        "    outputs[5] = out_vals.i_att_a;",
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


def build_c_sil_buck_ocp(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    sense_bus: SenseBus,
    gate_bus: GateBus,
    project_root: Path,
) -> None:
    _ = scenario
    ts = 1.0 / float(spec.electrical.control_update_frequency_hz)
    code_str = _render_c_sil_code(spec, stage, project_root)

    avg_il = sense_bus.net("avg_il")
    avg_vin = sense_bus.net("avg_vin")
    avg_vout = sense_bus.net("avg_vout")
    duty_net = gate_bus.channel("duty")
    enable_net = gate_bus.channel("enable")

    sampled_il = builder.net("sampled_current")
    sampled_vin = builder.net("sampled_vin")
    sampled_vout = builder.net("sampled_vout")
    state_net = builder.net("state_out")
    phase_net = builder.net("phase_out")
    iref_net = builder.net("iref_out")
    iatt_net = builder.net("iatt_out")

    ctrl_y = int(sense_bus.metadata.get("control_y", 80))

    builder.add_device("ZOH_iL", "zero_order_hold", {"SamplingTime": ts}, pins={"In": avg_il, "Out": sampled_il}, position=(40, ctrl_y), anchor_pin="In", section="control")
    builder.add_device("ZOH_vin", "zero_order_hold", {"SamplingTime": ts}, pins={"In": avg_vin, "Out": sampled_vin}, position=(40, ctrl_y + 12), anchor_pin="In", section="control")
    builder.add_device("ZOH_vout", "zero_order_hold", {"SamplingTime": ts}, pins={"In": avg_vout, "Out": sampled_vout}, position=(40, ctrl_y + 24), anchor_pin="In", section="control")

    builder.add_device("SCOPE_iL", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_il}, position=(54, ctrl_y), anchor_pin="In", section="control")
    builder.add_device("SCOPE_vin", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_vin}, position=(54, ctrl_y + 12), anchor_pin="In", section="control")
    builder.add_device("SCOPE_vout", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_vout}, position=(54, ctrl_y + 24), anchor_pin="In", section="control")

    builder.add_device(
        "CTRL_C",
        "c_code",
        {
            "NumberOfInputs": 3,
            "NumberOfOutputs": 6,
            "SamplingTime": ts,
            "Code": code_str,
        },
        pins={
            "inputs[0]": avg_il,
            "inputs[1]": avg_vin,
            "inputs[2]": avg_vout,
            "outputs[0]": duty_net,
            "outputs[1]": enable_net,
            "outputs[2]": state_net,
            "outputs[3]": phase_net,
            "outputs[4]": iref_net,
            "outputs[5]": iatt_net,
        },
        position=(88, ctrl_y + 8),
        section="control",
    )

    builder.add_device("SCOPE_duty", "control_scope", {"SamplingTime": ts}, pins={"In": duty_net}, position=(128, ctrl_y - 6), anchor_pin="In", section="control")
    builder.add_device("SCOPE_enable", "control_scope", {"SamplingTime": ts}, pins={"In": enable_net}, position=(128, ctrl_y + 2), anchor_pin="In", section="control")
    builder.add_device("SCOPE_state", "control_scope", {"SamplingTime": ts}, pins={"In": state_net}, position=(128, ctrl_y + 10), anchor_pin="In", section="control")
    builder.add_device("SCOPE_phase", "control_scope", {"SamplingTime": ts}, pins={"In": phase_net}, position=(128, ctrl_y + 18), anchor_pin="In", section="control")
    builder.add_device("SCOPE_iref", "control_scope", {"SamplingTime": ts}, pins={"In": iref_net}, position=(128, ctrl_y + 26), anchor_pin="In", section="control")
    builder.add_device("SCOPE_iatt", "control_scope", {"SamplingTime": ts}, pins={"In": iatt_net}, position=(128, ctrl_y + 34), anchor_pin="In", section="control")

    builder.add_signal("duty", "SCOPE_duty - Value", "1", ts)
    builder.add_signal("measured_current", "SCOPE_iL - Value", "A", ts)
    builder.add_signal("input_voltage", "SCOPE_vin - Value", "V", ts)
    builder.add_signal("measured_output_voltage", "SCOPE_vout - Value", "V", ts)
    builder.add_signal("attainable_current", "SCOPE_iatt - Value", "A", ts)
    builder.add_signal("state", "SCOPE_state - Value", "1", ts)
    builder.add_signal("phase", "SCOPE_phase - Value", "1", ts)
    builder.add_signal("current_reference", "SCOPE_iref - Value", "A", ts)
    builder.add_signal("enable", "SCOPE_enable - Value", "1", ts)
