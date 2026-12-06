from __future__ import annotations

from powersim.ir import CircuitBuilder, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def build_buck_nonsync_detailed(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
) -> PowerBus:
    profile = spec.component_profiles[stage.component_profile]
    electrical = spec.electrical
    control = spec.control
    vin = (
        float(scenario.input_voltage_v)
        if scenario.input_voltage_v is not None
        else float(electrical.nominal_input_voltage_v)
    )
    base_load = (
        float(scenario.base_load_ohm)
        if scenario.base_load_ohm is not None
        else float(electrical.base_load_ohm)
    )
    duty_initial = float(scenario.initial_duty)
    initial_output_v = (
        vin * duty_initial
        if scenario.initialize_from_duty
        else float(scenario.initial_output_voltage_v)
    )
    initial_inductor_a = (
        initial_output_v / base_load
        if scenario.initialize_from_duty
        else float(scenario.initial_inductor_current_a)
    )
    sampling_zero = float(control.continuous_sampling_time)
    v_gain = float(control.voltage_probe_gain)
    i_gain = float(control.current_probe_gain)

    if duty_initial >= 0.5:
        vgs_init = float(profile.gate_drive_high_voltage_v)
        vds_init = initial_inductor_a * float(profile.switch_on_resistance_ohm)
    else:
        vgs_init = 0.0
        vds_init = vin - initial_output_v

    input_pos = builder.power("input_source_positive")
    gnd = builder.ground("input_source_return")
    cable_series = builder.power("cable_series")
    vbus = builder.power("vbus")
    cin_a = builder.power("input_capacitor_series_a")
    cin_b = builder.power("input_capacitor_series_b")
    cin_ret = builder.ground("input_capacitor_return")
    switch_node = builder.power("switch_node")
    diode_series = builder.power("diode_series")
    inductor_dcr = builder.power("inductor_dcr")
    inductor_out = builder.power("inductor_out")
    vout = builder.power("vout")
    cout_esr = builder.power("output_capacitor_esr")
    cout_series = builder.power("output_capacitor_series")
    cout_ret = builder.ground("output_capacitor_return")
    base_ret = builder.ground("base_load_return")
    gate_drv_pos = builder.power("gate_driver_output")
    mosfet_gate = builder.power("mosfet_gate")
    gate_drive_v_cmd = builder.net("gate_drive_voltage_command")

    builder.add_device("V_in", "dc_voltage_source", {"Voltage": vin}, pins={"P": input_pos, "N": gnd}, position=(0, 18), section="power")
    builder.add_device("GND_in", "ground", pins={"G": gnd}, position=(1, 34), section="power")
    builder.add_device("R_cable", "resistor", {"Value": profile.cable_resistance_ohm}, pins={"P": input_pos, "N": cable_series}, position=(12, 16), section="power")
    builder.add_device("L_cable", "inductor", {"Value": profile.cable_inductance_h, "Iinit": initial_inductor_a}, pins={"P": cable_series, "N": vbus}, position=(24, 16), section="power")
    builder.add_device("R_cin_esr", "resistor", {"Value": profile.input_capacitor_esr_ohm}, pins={"P": vbus, "N": cin_a}, position=(36, 36), section="power")
    builder.add_device("L_cin_esl", "inductor", {"Value": profile.input_capacitor_esl_h, "Iinit": 0.0}, pins={"P": cin_a, "N": cin_b}, position=(46, 36), section="power")
    builder.add_device("C_in", "capacitor", {"Value": profile.input_capacitance_f, "Vinit": vin}, pins={"P": cin_b, "N": cin_ret}, position=(56, 36), section="power")
    builder.add_device("GND_cin", "ground", pins={"G": cin_ret}, position=(65, 42), section="power")

    if stage.include_stress_signals:
        mosfet_drain = builder.power("mosfet_drain")
        sw_curr_meas = builder.net("switch_current_measurement")
        builder.add_device(
            "IP_switch",
            "current_probe",
            {"Gain": i_gain, "SamplingTime": sampling_zero},
            pins={"P": vbus, "N": mosfet_drain, "Out": sw_curr_meas},
            position=(58, 16),
            section="power",
        )
        builder.add_device(
            "SCOPE_switch_current",
            "control_scope",
            {"SamplingTime": sampling_zero},
            pins={"In": sw_curr_meas},
            position=(58, 4),
            section="power",
        )
    else:
        mosfet_drain = vbus

    builder.add_device(
        "S_main",
        "detailed_mosfet_datasheet",
        {
            "Rg": profile.mosfet_internal_gate_resistance_ohm,
            "VdsIdMatrix": profile.mosfet_vds_id_matrix,
            "VdsIdMatrix_Vgs": profile.mosfet_vds_id_matrix_vgs_v,
            "VgsIdMatrix": profile.mosfet_vgs_id_matrix,
            "VgsIdMatrix_Vds": profile.mosfet_vgs_id_matrix_vds_v,
            "Vsd_Is_BodyDiodeMatrix": profile.mosfet_body_diode_matrix,
            "Ciss": profile.mosfet_ciss,
            "Coss": profile.mosfet_coss,
            "Crss": profile.mosfet_crss,
            "VdsInit": vds_init,
            "VgsInit": vgs_init,
        },
        pins={"Drain": mosfet_drain, "Source": switch_node, "Gate": mosfet_gate},
        position=(74, 15),
        section="power",
    )

    builder.add_device(
        "G_gate_scale",
        "gain",
        {"Value": profile.gate_drive_high_voltage_v, "SamplingTime": sampling_zero},
        pins={"Out": gate_drive_v_cmd},
        position=(42, 68),
        section="power",
    )
    builder.add_device(
        "V_gate_drv",
        "controlled_voltage_source",
        {},
        pins={"In": gate_drive_v_cmd, "P": gate_drv_pos, "N": switch_node},
        position=(56, 68),
        section="power",
    )
    builder.add_device(
        "R_gate_ext",
        "resistor",
        {"Value": profile.gate_drive_external_resistance_ohm},
        pins={"P": gate_drv_pos, "N": mosfet_gate},
        position=(66, 26),
        section="power",
    )

    if stage.include_stress_signals:
        diode_anode = builder.power("diode_anode")
        diode_curr_meas = builder.net("diode_current_measurement")
        builder.add_device(
            "IP_diode",
            "current_probe",
            {"Gain": i_gain, "SamplingTime": sampling_zero},
            pins={"P": gnd, "N": diode_anode, "Out": diode_curr_meas},
            position=(72, 56),
            section="power",
        )
        builder.add_device(
            "SCOPE_diode_current",
            "control_scope",
            {"SamplingTime": sampling_zero},
            pins={"In": diode_curr_meas},
            position=(72, 86),
            section="power",
        )
    else:
        diode_anode = gnd

    if profile.diode_model_type == "detailed_diode":
        builder.add_device(
            "D_free",
            "detailed_diode",
            {
                "Vf_If_Matrix": profile.diode_vf_if_matrix,
                "C_Vr_Matrix": profile.diode_c_vr_matrix,
                "Vinit": -vin if duty_initial >= 0.5 else profile.diode_forward_voltage_v,
            },
            pins={"Anode": diode_anode, "Cathode": diode_series},
            position=(86, 56),
            section="power",
        )
    else:
        builder.add_device(
            "D_free",
            "diode_reverse_recovery",
            {
                "Vf": profile.diode_forward_voltage_v,
                "Ron": profile.diode_resistance_ohm,
                "Trr": profile.diode_rr_trr_s,
                "Irrm": profile.diode_rr_irrm_a,
                "Qrr": profile.diode_rr_qrr_c,
                "DeltaIrOnDeltaT": profile.diode_rr_di_dt_a_per_s,
                "Lrr": profile.diode_rr_lrr_h,
            },
            pins={"Anode": diode_anode, "Cathode": diode_series},
            position=(86, 56),
            section="power",
        )
    builder.add_device("L_diode", "inductor", {"Value": profile.diode_series_inductance_h, "Iinit": 0.0}, pins={"P": switch_node, "N": diode_series}, position=(98, 56), section="power")

    builder.add_device(
        "L_out",
        "saturable_inductor",
        {
            "ApparentInductance": profile.inductor_apparent_inductance_matrix,
            "Iinit": initial_inductor_a,
        },
        pins={"P": switch_node, "N": inductor_dcr},
        position=(124, 16),
        section="power",
    )
    builder.add_device("R_dcr", "resistor", {"Value": profile.output_inductor_dcr_ohm}, pins={"P": inductor_dcr, "N": inductor_out}, position=(136, 16), section="power")
    builder.add_device("R_cout_esr", "resistor", {"Value": profile.output_capacitor_esr_ohm}, pins={"P": vout, "N": cout_esr}, position=(184, 36), section="power")
    builder.add_device("L_cout_esl", "inductor", {"Value": profile.output_capacitor_esl_h, "Iinit": 0.0}, pins={"P": cout_esr, "N": cout_series}, position=(194, 36), section="power")
    builder.add_device("C_out", "capacitor", {"Value": profile.output_capacitance_f, "Vinit": initial_output_v}, pins={"P": cout_series, "N": cout_ret}, position=(204, 36), section="power")
    builder.add_device("GND_cout", "ground", pins={"G": cout_ret}, position=(213, 42), section="power")
    builder.add_device("R_base", "resistor", {"Value": base_load}, pins={"P": vout, "N": base_ret}, position=(184, 46), section="power")
    builder.add_device("GND_base", "ground", pins={"G": base_ret}, position=(193, 52), section="power")

    if profile.include_output_reverse_clamp:
        clamp_series = builder.power("output_clamp_series")
        builder.add_device(
            "D_clamp",
            "ideal_diode",
            {"Rd": profile.output_clamp_diode_resistance_ohm, "Vf": profile.output_clamp_diode_forward_voltage_v},
            pins={"Anode": gnd, "Cathode": clamp_series},
            position=(184, 56),
            section="power",
        )
        builder.add_device(
            "L_clamp",
            "inductor",
            {"Value": profile.output_clamp_series_inductance_h, "Iinit": 0.0},
            pins={"P": clamp_series, "N": vout},
            position=(194, 56),
            section="power",
        )

    if profile.include_local_decoupling:
        dec_esr = builder.power("decoupling_esr")
        dec_series = builder.power("decoupling_series")
        dec_ret = builder.ground("decoupling_return")
        builder.add_device("R_dec_esr", "resistor", {"Value": profile.local_decoupling_esr_ohm}, pins={"P": vbus, "N": dec_esr}, position=(36, 46), section="power")
        builder.add_device("L_dec_esl", "inductor", {"Value": profile.local_decoupling_esl_h, "Iinit": 0.0}, pins={"P": dec_esr, "N": dec_series}, position=(46, 46), section="power")
        builder.add_device("C_dec", "capacitor", {"Value": profile.local_decoupling_capacitance_f, "Vinit": vin}, pins={"P": dec_series, "N": dec_ret}, position=(56, 46), section="power")
        builder.add_device("GND_dec", "ground", pins={"G": dec_ret}, position=(65, 52), section="power")

    if profile.include_snubbers:
        sn_sw_series = builder.power("snubber_switch_series")
        sn_d_series = builder.power("snubber_diode_series")
        sn_d_ret = builder.ground("snubber_diode_return")
        builder.add_device("R_sn_switch", "resistor", {"Value": profile.snubber_resistance_ohm}, pins={"P": vbus, "N": sn_sw_series}, position=(86, 36), section="power")
        builder.add_device("C_sn_switch", "capacitor", {"Value": profile.snubber_capacitance_f, "Vinit": vin - initial_output_v}, pins={"P": sn_sw_series, "N": switch_node}, position=(96, 36), section="power")
        builder.add_device("R_sn_diode", "resistor", {"Value": profile.snubber_resistance_ohm}, pins={"P": switch_node, "N": sn_d_series}, position=(86, 66), section="power")
        builder.add_device("C_sn_diode", "capacitor", {"Value": profile.snubber_capacitance_f, "Vinit": 0.0}, pins={"P": sn_d_series, "N": sn_d_ret}, position=(96, 66), section="power")
        builder.add_device("GND_sn_diode", "ground", pins={"G": sn_d_ret}, position=(105, 72), section="power")

    builder.add_scope("L_out", ("Current",))
    builder.add_scope("C_out", ("Voltage",))
    builder.add_signal("inductor_current", "L_out - Current", "A")
    builder.add_signal("output_voltage", "C_out - Voltage", "V")

    if stage.include_power_diagnostics:
        builder.add_scope("R_base", ("Current",))
        builder.add_scope("C_out", ("Current",))
        builder.add_signal("base_load_current", "R_base - Current", "A")
        builder.add_signal("output_capacitor_current", "C_out - Current", "A")

    if stage.include_stress_signals:
        sw_node_meas = builder.net("switch_node_measurement")
        out_node_meas = builder.net("output_node_measurement")
        diode_cath_meas = builder.net("diode_cathode_measurement")
        sw_vds_meas = builder.net("switch_vds_measurement")
        sw_vgs_meas = builder.net("switch_vgs_measurement")
        builder.add_device("VP_switch_node", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": switch_node, "Out": sw_node_meas}, position=(86, 76), section="power")
        builder.add_device("SCOPE_switch_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_node_meas}, position=(96, 76), section="power")
        builder.add_device("VP_output_node", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": vout, "Out": out_node_meas}, position=(184, 78), section="power")
        builder.add_device("SCOPE_output_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": out_node_meas}, position=(194, 78), section="power")
        builder.add_device("VP_diode_cathode", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": diode_series, "Out": diode_cath_meas}, position=(108, 76), section="power")
        builder.add_device("SCOPE_diode_cathode", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": diode_cath_meas}, position=(118, 76), section="power")
        builder.add_device("VP_switch_vds", "differential_voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": mosfet_drain, "N": switch_node, "Out": sw_vds_meas}, position=(74, 4), section="power")
        builder.add_device("SCOPE_switch_vds", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_vds_meas}, position=(86, 4), section="power")
        builder.add_device("VP_switch_vgs", "differential_voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": mosfet_gate, "N": switch_node, "Out": sw_vgs_meas}, position=(98, 4), section="power")
        builder.add_device("SCOPE_switch_vgs", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_vgs_meas}, position=(110, 4), section="power")

        builder.add_signal("switch_current", "SCOPE_switch_current - Value", "A")
        builder.add_signal("switch_voltage", "SCOPE_switch_vds - Value", "V")
        builder.add_signal("switch_gate_voltage", "SCOPE_switch_vgs - Value", "V")
        builder.add_signal("diode_current", "SCOPE_diode_current - Value", "A")
        builder.add_signal("switch_node_voltage", "SCOPE_switch_node - Value", "V")
        builder.add_signal("output_node_voltage", "SCOPE_output_node - Value", "V")
        builder.add_signal("diode_cathode_voltage", "SCOPE_diode_cathode - Value", "V")
        if profile.include_output_reverse_clamp:
            builder.add_scope("D_clamp", ("Current",))
            builder.add_signal("output_clamp_current", "D_clamp - Current", "A")

    return PowerBus(
        ports={"vbus": vbus, "vout": vout},
        nodes={"switch_node": switch_node, "inductor_out": inductor_out},
        gnd=gnd,
        gate_targets={"main": ("G_gate_scale", "In")},
        initial_values={
            "vin_v": vin,
            "vout_v": initial_output_v,
            "il_a": initial_inductor_a,
        },
        metadata={"topology": "buck_nonsync_detailed"},
    )
