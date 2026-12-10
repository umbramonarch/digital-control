from __future__ import annotations

from pathlib import Path

from catalog.common import fmt_c_double, piecewise_points, strip_c_includes
from powersim.ir import CircuitBuilder, GateBus, SenseBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _render_ups_sil_code(
    spec: ProjectSpec,
    stage: StageSpec,
    project_root: Path,
) -> str:
    firmware_dir = project_root / "firmware"
    header_text = (firmware_dir / "dc_ups_sscb_control.h").read_text(encoding="utf-8")
    source_text = strip_c_includes(
        (firmware_dir / "dc_ups_sscb_control.c").read_text(encoding="utf-8"),
        ('#include "dc_ups_sscb_control.h"', "#include <math.h>"),
    )

    profile = spec.component_profiles[stage.component_profile]
    prot = spec.protection
    elec = spec.electrical
    ctrl = spec.control
    tuning = ctrl.tuning
    ts = 1.0 / float(elec.control_update_frequency_hz)
    mq = ctrl.mcu_quantization
    mcu_enabled = 1 if (stage.sil_tier == "mcu" or (mq is not None and mq.enabled)) else 0
    adc_bits = int(mq.adc_bits) if mq is not None else 12
    adc_i_fs = float(mq.adc_current_full_scale_a) if mq is not None else float(elec.buck_nominal_output_current_a)
    adc_v_fs = float(mq.adc_voltage_full_scale_v) if mq is not None else float(elec.dc_bus.max_voltage_v)
    pwm_bits = int(mq.pwm_bits) if mq is not None else 11

    cfg_fields = ",\n    ".join([
        fmt_c_double(prot.trip_current_a),
        fmt_c_double(prot.release_current_a),
        fmt_c_double(prot.detection_window_s),
        fmt_c_double(prot.classification_class_one_current_a),
        fmt_c_double(prot.classification_class_two_current_a),
        fmt_c_double(prot.classification_voltage_floor_v),
        fmt_c_double(prot.phase_one_current_a),
        fmt_c_double(prot.phase_one_duration_s),
        fmt_c_double(prot.phase_two_current_a),
        fmt_c_double(prot.phase_two_duration_s),
        fmt_c_double(prot.phase_three_current_a),
        fmt_c_double(prot.phase_three_duration_s),
        fmt_c_double(prot.recovery_release_time_s),
        fmt_c_double(prot.recovery_off_duration_s),
        fmt_c_double(prot.soft_start_duration_s),
        fmt_c_double(prot.maximum_duty),
        fmt_c_double(ts),
        fmt_c_double(profile.output_capacitance_f),
        fmt_c_double(tuning.proportional_gain),
        fmt_c_double(tuning.integral_gain),
        fmt_c_double(elec.dc_bus.nominal_voltage_v),
        fmt_c_double(elec.dc_bus.min_voltage_v),
        fmt_c_double(ctrl.duty_saturation_tolerance),
        "1" if prot.battery_foldback_enabled else "0",
        fmt_c_double(prot.sbb_inductor_ocp_wca_a),
        fmt_c_double(prot.sbb_foldback_efficiency),
        fmt_c_double(prot.sbb_foldback_margin_factor),
        fmt_c_double(prot.aux_power_reserve_w),
        fmt_c_double(prot.vbus_droop_start_v),
        fmt_c_double(prot.vbus_droop_floor_v),
        fmt_c_double(prot.vbus_droop_min_scale),
        fmt_c_double(prot.buck_sync_loss_v),
        fmt_c_double(prot.vout_filter_alpha),
        fmt_c_double(prot.mains_present_threshold_v),
        str(mcu_enabled),
        str(adc_bits),
        fmt_c_double(adc_i_fs),
        fmt_c_double(adc_v_fs),
        str(pwm_bits),
        fmt_c_double(prot.mains_present_hysteresis_v),
        fmt_c_double(prot.recovery_pending_clear_time_s),
    ])

    simba_glue = "\n".join([
        "static const UpsOcpConfig CFG = {",
        "    " + cfg_fields,
        "};",
        "typedef struct {",
        "    UpsOcpRegisters regs;",
        "} model_data;",
        "model_data data;",
        "void initialize() {",
        "    ups_ocp_init(&data.regs);",
        "}",
        "void calculate_outputs(double* outputs, double* inputs, double time, double time_step) {",
        "    UpsOcpInputs in_vals;",
        "    UpsOcpOutputs out_vals;",
        "    (void)time;",
        "    (void)time_step;",
        "    in_vals.i_meas_a = inputs[0];",
        "    in_vals.vbus_meas_v = inputs[1];",
        "    in_vals.vout_meas_v = inputs[2];",
        "    in_vals.vbat_meas_v = inputs[3];",
        "    in_vals.v_mains_sense_v = inputs[4];",
        "    in_vals.v_imon_v = inputs[5];",
        "    in_vals.v_nflt_v = inputs[6];",
        "    out_vals = ups_ocp_step(&CFG, &data.regs, in_vals);",
        "    outputs[0] = out_vals.duty;",
        "    outputs[1] = out_vals.enable;",
        "    outputs[2] = out_vals.state;",
        "    outputs[3] = out_vals.phase;",
        "    outputs[4] = out_vals.iref_a;",
        "    outputs[5] = out_vals.i_att_a;",
        "    outputs[6] = out_vals.dtrk_sel;",
        "    outputs[7] = out_vals.sync_active;",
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


def build_open_loop_ups_sscb(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    sense_bus: SenseBus,
    gate_bus: GateBus,
    project_root: Path,
) -> None:
    _ = (stage, sense_bus, project_root)
    ctrl = spec.control
    elec = spec.electrical
    sampling_zero = float(ctrl.continuous_sampling_time)
    fsw_sbb = float(elec.switching_frequency_hz)
    fsw_buck = float(elec.buck_switching_frequency_hz)

    sbb_freq = builder.net("ol_sbb_freq")
    sbb_phase = builder.net("ol_sbb_phase")
    d_buck_net = builder.net("ol_sbb_d_buck")
    d_boost_net = builder.net("ol_sbb_d_boost")
    buck_freq = builder.net("ol_buck_freq")
    buck_phase = builder.net("ol_buck_phase")
    d_ocp_net = builder.net("ol_buck_duty")

    ho1 = gate_bus.channel("ho1")
    lo1 = gate_bus.channel("lo1")
    lo2 = gate_bus.channel("lo2")
    ho2 = gate_bus.channel("ho2")
    buck_main = gate_bus.channel("buck_main")

    builder.add_device("K_SBB_FREQ", "constant", {"Value": fsw_sbb, "SamplingTime": sampling_zero}, pins={"Out": sbb_freq}, position=(18, 74), anchor_pin="Out", section="control")
    builder.add_device("K_SBB_DBUCK", "constant", {"Value": float(scenario.initial_duty_buck), "SamplingTime": sampling_zero}, pins={"Out": d_buck_net}, position=(18, 80), anchor_pin="Out", section="control")
    builder.add_device("K_SBB_PHASE", "constant", {"Value": ctrl.pwm_carrier_phase_shift, "SamplingTime": sampling_zero}, pins={"Out": sbb_phase}, position=(18, 86), anchor_pin="Out", section="control")
    builder.add_device("PWM_SBB_BUCK", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, pins={"Frequency": sbb_freq, "PhaseShift": sbb_phase, "DutyCycle": d_buck_net, "Out": ho1}, position=(36, 78), anchor_pin="Frequency", section="control")
    builder.add_device("NOT_SBB_BUCK", "not_gate", {"SamplingTime": sampling_zero}, pins={"In": ho1, "Out": lo1}, position=(56, 80), anchor_pin="In", section="control")

    builder.add_device("K_SBB_DBOOST", "constant", {"Value": float(scenario.initial_duty_boost), "SamplingTime": sampling_zero}, pins={"Out": d_boost_net}, position=(18, 96), anchor_pin="Out", section="control")
    builder.add_device("PWM_SBB_BOOST", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, pins={"Frequency": sbb_freq, "PhaseShift": sbb_phase, "DutyCycle": d_boost_net, "Out": lo2}, position=(36, 94), anchor_pin="Frequency", section="control")
    builder.add_device("NOT_SBB_BOOST", "not_gate", {"SamplingTime": sampling_zero}, pins={"In": lo2, "Out": ho2}, position=(56, 96), anchor_pin="In", section="control")

    buck_matrix = piecewise_points(
        float(scenario.initial_buck_duty),
        scenario.buck_duty_events,
        ctrl.event_edge_s,
        scenario.end_time_s,
        ctrl.piecewise_hold_extension_s,
    )
    builder.add_device("K_BUCK_FREQ", "constant", {"Value": fsw_buck, "SamplingTime": sampling_zero}, pins={"Out": buck_freq}, position=(140, 74), anchor_pin="Out", section="control")
    builder.add_device("PWL_BUCK_DUTY", "piecewise_linear", {"TimeValueMatrix": buck_matrix, "SamplingTime": sampling_zero}, pins={"Out": d_ocp_net}, position=(140, 80), anchor_pin="Out", section="control")
    builder.add_device("K_BUCK_PHASE", "constant", {"Value": ctrl.pwm_carrier_phase_shift, "SamplingTime": sampling_zero}, pins={"Out": buck_phase}, position=(140, 86), anchor_pin="Out", section="control")
    builder.add_device("PWM_BUCK_OCP", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, pins={"Frequency": buck_freq, "PhaseShift": buck_phase, "DutyCycle": d_ocp_net, "Out": buck_main}, position=(154, 78), anchor_pin="Frequency", section="control")


def build_ups_sscb_controller(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    sense_bus: SenseBus,
    gate_bus: GateBus,
    project_root: Path,
) -> None:
    elec = spec.electrical
    ctrl = spec.control
    extra = ctrl.extra
    sampling_zero = float(ctrl.continuous_sampling_time)
    ts = 1.0 / float(elec.control_update_frequency_hz)
    vcc_supply = float(extra["ic_vcc_supply_v"])
    gnd = sense_bus.net("agnd")

    ic_pos = sense_bus.metadata.get("ic_position", (46, 86))
    ic_key = str(stage.plugin_params.get("ic_instance_key", "U_LM51770"))
    builder.reposition_subsystem(ic_key, (int(ic_pos[0]), int(ic_pos[1])))

    avg_il = sense_bus.net("avg_il")
    avg_vbus = sense_bus.net("avg_vbus")
    avg_vout = sense_bus.net("avg_vout")
    avg_vbat = sense_bus.net("avg_vbat")
    v_mains = sense_bus.net("v_mains_sense")
    v_imon = sense_bus.net("v_imon_ctrl")
    v_nflt = sense_bus.net("v_nflt_ctrl")

    buck_duty = gate_bus.channel("buck_duty")
    buck_enable = gate_bus.channel("buck_enable")
    dtrk = gate_bus.channel("dtrk")
    mode = gate_bus.channel("mode")
    sync = gate_bus.channel("sync")

    sampled_il = builder.net("mcu_sampled_il")
    sampled_vbus = builder.net("mcu_sampled_vbus")
    sampled_vout = builder.net("mcu_sampled_vout")
    sampled_vbat = builder.net("mcu_sampled_vbat")
    sampled_mains = builder.net("mcu_sampled_mains")
    state_net = builder.net("mcu_state")
    phase_net = builder.net("mcu_phase")
    iref_net = builder.net("mcu_iref")
    iatt_net = builder.net("mcu_iatt")
    dtrk_sel = builder.net("mcu_dtrk_sel")
    sync_active = builder.net("mcu_sync_active")

    builder.add_device("ZOH_iL", "zero_order_hold", {"SamplingTime": ts}, pins={"In": avg_il, "Out": sampled_il}, position=(180, 78), anchor_pin="In", section="control")
    builder.add_device("ZOH_vbus", "zero_order_hold", {"SamplingTime": ts}, pins={"In": avg_vbus, "Out": sampled_vbus}, position=(180, 90), anchor_pin="In", section="control")
    builder.add_device("ZOH_vout", "zero_order_hold", {"SamplingTime": ts}, pins={"In": avg_vout, "Out": sampled_vout}, position=(180, 102), anchor_pin="In", section="control")
    builder.add_device("ZOH_vbat", "zero_order_hold", {"SamplingTime": ts}, pins={"In": avg_vbat, "Out": sampled_vbat}, position=(180, 114), anchor_pin="In", section="control")
    builder.add_device("ZOH_mains", "zero_order_hold", {"SamplingTime": ts}, pins={"In": v_mains, "Out": sampled_mains}, position=(180, 126), anchor_pin="In", section="control")

    builder.add_device("SCOPE_iL", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_il}, position=(192, 78), anchor_pin="In", section="control")
    builder.add_device("SCOPE_vbus", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_vbus}, position=(192, 90), anchor_pin="In", section="control")
    builder.add_device("SCOPE_vout", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_vout}, position=(192, 102), anchor_pin="In", section="control")
    builder.add_device("SCOPE_vbat", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_vbat}, position=(192, 114), anchor_pin="In", section="control")
    builder.add_device("SCOPE_mains", "control_scope", {"SamplingTime": ts}, pins={"In": sampled_mains}, position=(192, 126), anchor_pin="In", section="control")

    code_str = _render_ups_sil_code(spec, stage, project_root)
    builder.add_device(
        "CTRL_MCU",
        "c_code",
        {
            "NumberOfInputs": 7,
            "NumberOfOutputs": 8,
            "SamplingTime": ts,
            "Code": code_str,
        },
        pins={
            "inputs[0]": avg_il,
            "inputs[1]": avg_vbus,
            "inputs[2]": avg_vout,
            "inputs[3]": avg_vbat,
            "inputs[4]": v_mains,
            "inputs[5]": v_imon,
            "inputs[6]": v_nflt,
            "outputs[0]": buck_duty,
            "outputs[1]": buck_enable,
            "outputs[2]": state_net,
            "outputs[3]": phase_net,
            "outputs[4]": iref_net,
            "outputs[5]": iatt_net,
            "outputs[6]": dtrk_sel,
            "outputs[7]": sync_active,
        },
        position=(158, 152),
        section="control",
    )

    builder.add_device("SCOPE_duty", "control_scope", {"SamplingTime": ts}, pins={"In": buck_duty}, position=(202, 152), anchor_pin="In", section="control")
    builder.add_device("SCOPE_enable", "control_scope", {"SamplingTime": ts}, pins={"In": buck_enable}, position=(202, 158), anchor_pin="In", section="control")
    builder.add_device("SCOPE_state", "control_scope", {"SamplingTime": ts}, pins={"In": state_net}, position=(202, 164), anchor_pin="In", section="control")
    builder.add_device("SCOPE_phase", "control_scope", {"SamplingTime": ts}, pins={"In": phase_net}, position=(202, 170), anchor_pin="In", section="control")
    builder.add_device("SCOPE_iref", "control_scope", {"SamplingTime": ts}, pins={"In": iref_net}, position=(226, 152), anchor_pin="In", section="control")
    builder.add_device("SCOPE_iatt", "control_scope", {"SamplingTime": ts}, pins={"In": iatt_net}, position=(226, 158), anchor_pin="In", section="control")
    builder.add_device("SCOPE_dtrk_sel", "control_scope", {"SamplingTime": ts}, pins={"In": dtrk_sel}, position=(226, 164), anchor_pin="In", section="control")
    builder.add_device("SCOPE_sync_act", "control_scope", {"SamplingTime": ts}, pins={"In": sync_active}, position=(226, 170), anchor_pin="In", section="control")

    builder.add_signal("duty", "SCOPE_duty - Value", "1", ts)
    builder.add_signal("measured_current", "SCOPE_iL - Value", "A", ts)
    builder.add_signal("measured_vbus", "SCOPE_vbus - Value", "V", ts)
    builder.add_signal("measured_output_voltage", "SCOPE_vout - Value", "V", ts)
    builder.add_signal("measured_vbat", "SCOPE_vbat - Value", "V", ts)
    builder.add_signal("measured_mains", "SCOPE_mains - Value", "V", ts)
    builder.add_signal("attainable_current", "SCOPE_iatt - Value", "A", ts)
    builder.add_signal("state", "SCOPE_state - Value", "1", ts)
    builder.add_signal("phase", "SCOPE_phase - Value", "1", ts)
    builder.add_signal("current_reference", "SCOPE_iref - Value", "A", ts)
    builder.add_signal("enable", "SCOPE_enable - Value", "1", ts)
    builder.add_signal("dtrk_select", "SCOPE_dtrk_sel - Value", "1", ts)
    builder.add_signal("sync_active", "SCOPE_sync_act - Value", "1", ts)

    dtrk_pwm = builder.net("sup_dtrk_pwm")
    dtrk_vcc = builder.net("sup_dtrk_vcc")
    dtrk_out = builder.net("sup_dtrk_out")
    builder.add_device(
        "SQ_DTRK",
        "square_wave",
        {
            "Amplitude": vcc_supply,
            "DutyCycle": extra["dtrk_charge_duty"],
            "Frequency": extra["dtrk_pwm_frequency_hz"],
            "Offset": 0.0,
            "PhaseShift": ctrl.pwm_carrier_phase_shift,
            "SamplingTime": sampling_zero,
        },
        pins={"Out": dtrk_pwm},
        position=(50, 146),
        anchor_pin="Out",
        section="control",
    )
    builder.add_device("K_DTRK_VCC", "constant", {"Value": extra["dtrk_discharge_level_v"], "SamplingTime": sampling_zero}, pins={"Out": dtrk_vcc}, position=(50, 152), anchor_pin="Out", section="control")
    builder.add_device("MUX_DTRK", "signal_selector", {"NumberOfInputs": 2, "SamplingTime": sampling_zero}, pins={"i1": dtrk_pwm, "i2": dtrk_vcc, "Selector": dtrk_sel, "Out": dtrk_out}, position=(62, 147), anchor_pin="i1", section="control")
    builder.add_device("V_DTRK_DRV", "controlled_voltage_source", pins={"P": dtrk, "N": gnd, "In": dtrk_out}, position=(78, 144), anchor_pin="P", section="control")

    mode_level = vcc_supply if str(extra["mode_strap"]) == "VCC" else 0.0
    builder.add_device("V_MODE_STRAP", "dc_voltage_source", {"Voltage": mode_level}, pins={"P": mode, "N": gnd}, position=(88, 144), anchor_pin="P", section="control")

    sync_strap = str(scenario.params.get("sync_strap", extra["sync_strap"])).upper()
    if sync_strap == "DYNAMIC":
        sync_hi = builder.net("sup_sync_hi")
        sync_clk = builder.net("sup_sync_clk")
        sync_one = builder.net("sup_sync_one")
        sync_sel = builder.net("sup_sync_sel")
        sync_out = builder.net("sup_sync_out")
        builder.add_device("K_SYNC_HI", "constant", {"Value": vcc_supply, "SamplingTime": sampling_zero}, pins={"Out": sync_hi}, position=(98, 144), anchor_pin="Out", section="control")
        builder.add_device(
            "SQ_SYNC",
            "square_wave",
            {
                "Amplitude": vcc_supply,
                "DutyCycle": 0.5,
                "Frequency": elec.switching_frequency_hz,
                "Offset": 0.0,
                "PhaseShift": 0.0,
                "SamplingTime": sampling_zero,
            },
            pins={"Out": sync_clk},
            position=(98, 150),
            anchor_pin="Out",
            section="control",
        )
        builder.add_device("K_SYNC_ONE", "constant", {"Value": 1.0, "SamplingTime": sampling_zero}, pins={"Out": sync_one}, position=(98, 158), anchor_pin="Out", section="control")
        builder.add_device("SUM_SYNC_SEL", "sum", {"NumberOfInputs": 2, "Gains": "[1 1]", "SamplingTime": sampling_zero}, pins={"inputs[0]": sync_one, "inputs[1]": sync_active, "Out": sync_sel}, position=(108, 157), anchor_pin="inputs[0]", section="control")
        builder.add_device("MUX_SYNC", "signal_selector", {"NumberOfInputs": 2, "SamplingTime": sampling_zero}, pins={"i1": sync_hi, "i2": sync_clk, "Selector": sync_sel, "Out": sync_out}, position=(112, 145), anchor_pin="i1", section="control")
        builder.add_device("V_SYNC_DRV", "controlled_voltage_source", pins={"P": sync, "N": gnd, "In": sync_out}, position=(128, 142), anchor_pin="P", section="control")
    else:
        sync_level = vcc_supply if sync_strap == "VCC" else 0.0
        builder.add_device("V_SYNC_STRAP", "dc_voltage_source", {"Voltage": sync_level}, pins={"P": sync, "N": gnd}, position=(98, 144), anchor_pin="P", section="control")
