from __future__ import annotations

from catalog.common import ORIENT_DOWN, ORIENT_HORIZ, ORIENT_UP, RailCursor, ShuntColumn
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

    rail_y = 24
    input_pos = builder.power("input_source_positive", style="wire")
    gnd = builder.ground("input_source_return", style="local_ground")
    cable_series = builder.power("cable_series", style="wire")
    vbus = builder.power("vbus", style="rail", rail_y=rail_y)
    cin_a = builder.power("input_capacitor_series_a", style="wire")
    cin_b = builder.power("input_capacitor_series_b", style="wire")
    cin_ret = builder.ground("input_capacitor_return", style="local_ground")
    switch_node = builder.power("switch_node", style="rail", rail_y=rail_y)
    diode_series = builder.power("diode_series", style="auto")
    inductor_dcr = builder.power("inductor_dcr", style="wire")
    inductor_out = builder.power("inductor_out", style="wire")
    vout = builder.power("vout", style="rail", rail_y=rail_y)
    cout_esr = builder.power("output_capacitor_esr", style="wire")
    cout_series = builder.power("output_capacitor_series", style="wire")
    cout_ret = builder.ground("output_capacitor_return", style="local_ground")
    base_ret = builder.ground("base_load_return", style="local_ground")
    gate_drv_pos = builder.power("gate_driver_output", style="wire")
    mosfet_gate = builder.power("mosfet_gate", style="auto")
    gate_drive_v_cmd = builder.net("gate_drive_voltage_command")

    builder.add_device("V_in", "dc_voltage_source", {"Voltage": vin}, pins={"P": input_pos, "N": gnd}, position=(8, rail_y + 6), anchor_pin="P", section="power")
    builder.add_device("GND_in", "ground", pins={"G": gnd}, position=(8, rail_y + 18), anchor_pin="G", section="power")

    rail = RailCursor(16, rail_y, series_gap=4)
    rail.place_series(builder, "R_cable", "resistor", {"Value": profile.cable_resistance_ohm}, pins={"P": input_pos, "N": cable_series})
    rail.place_series(builder, "L_cable", "inductor", {"Value": profile.cable_inductance_h, "Iinit": initial_inductor_a}, pins={"P": cable_series, "N": vbus})

    x_cin = rail.x + 2
    cin_col = ShuntColumn(x_cin, rail_y, drop=6, step_gap=2)
    cin_col.place_down(builder, "R_cin_esr", "resistor", {"Value": profile.input_capacitor_esr_ohm}, pins={"P": vbus, "N": cin_a})
    cin_col.place_down(builder, "L_cin_esl", "inductor", {"Value": profile.input_capacitor_esl_h, "Iinit": 0.0}, pins={"P": cin_a, "N": cin_b})
    cin_end_y = cin_col.place_down(builder, "C_in", "capacitor", {"Value": profile.input_capacitance_f, "Vinit": vin}, pins={"P": cin_b, "N": cin_ret})
    builder.add_device("GND_cin", "ground", pins={"G": cin_ret}, position=(x_cin, cin_end_y + 2), anchor_pin="G", section="power")

    last_in_x = x_cin
    if profile.include_local_decoupling:
        x_dec = x_cin + 10
        dec_esr = builder.power("decoupling_esr", style="wire")
        dec_series = builder.power("decoupling_series", style="wire")
        dec_ret = builder.ground("decoupling_return", style="local_ground")
        dec_col = ShuntColumn(x_dec, rail_y, drop=6, step_gap=2)
        dec_col.place_down(builder, "R_dec_esr", "resistor", {"Value": profile.local_decoupling_esr_ohm}, pins={"P": vbus, "N": dec_esr})
        dec_col.place_down(builder, "L_dec_esl", "inductor", {"Value": profile.local_decoupling_esl_h, "Iinit": 0.0}, pins={"P": dec_esr, "N": dec_series})
        dec_end_y = dec_col.place_down(builder, "C_dec", "capacitor", {"Value": profile.local_decoupling_capacitance_f, "Vinit": vin}, pins={"P": dec_series, "N": dec_ret})
        builder.add_device("GND_dec", "ground", pins={"G": dec_ret}, position=(x_dec, dec_end_y + 2), anchor_pin="G", section="power")
        last_in_x = x_dec

    x_ip_start = last_in_x + 14
    rail.x = x_ip_start
    if stage.include_stress_signals:
        mosfet_drain = builder.power("mosfet_drain", style="auto")
        sw_curr_meas = builder.net("switch_current_measurement")
        rail.place_series(
            builder,
            "IP_switch",
            "current_probe",
            {"Gain": i_gain, "SamplingTime": sampling_zero},
            pins={"P": vbus, "N": mosfet_drain, "Out": sw_curr_meas},
            width=4,
            gap_after=6,
        )
    else:
        mosfet_drain = vbus
        sw_curr_meas = None

    x_sw_start = rail.x
    x_sw_end = rail.place_series(
        builder,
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
        anchor_pin="Drain",
        width=6,
        rotation=ORIENT_UP,
        gap_after=10,
    )

    x_gate = x_sw_start + 3
    builder.add_device(
        "R_gate_ext",
        "resistor",
        {"Value": profile.gate_drive_external_resistance_ohm},
        pins={"P": gate_drv_pos, "N": mosfet_gate},
        position=(x_gate, rail_y + 8),
        rotation=ORIENT_UP,
        anchor_pin="N",
        section="power",
    )
    builder.add_device(
        "V_gate_drv",
        "controlled_voltage_source",
        {},
        pins={"In": gate_drive_v_cmd, "P": gate_drv_pos, "N": switch_node},
        position=(x_gate, rail_y + 18),
        anchor_pin="P",
        section="power",
    )
    builder.add_device(
        "G_gate_scale",
        "gain",
        {"Value": profile.gate_drive_high_voltage_v, "SamplingTime": sampling_zero},
        pins={"Out": gate_drive_v_cmd},
        position=(x_gate - 10, rail_y + 22),
        anchor_pin="Out",
        section="power",
    )

    if profile.include_snubbers:
        sn_sw_series = builder.power("snubber_switch_series", style="wire")
        snub_y = rail_y - 10
        builder.add_device("R_sn_switch", "resistor", {"Value": profile.snubber_resistance_ohm}, pins={"P": vbus, "N": sn_sw_series}, position=(x_ip_start - 4, snub_y), rotation=ORIENT_HORIZ, anchor_pin="P", section="power")
        builder.add_device("C_sn_switch", "capacitor", {"Value": profile.snubber_capacitance_f, "Vinit": vin - initial_output_v}, pins={"P": sn_sw_series, "N": switch_node}, position=(x_sw_start + 2, snub_y), rotation=ORIENT_HORIZ, anchor_pin="P", section="power")

    x_dfree = x_sw_end + 10
    dfree_col = ShuntColumn(x_dfree, rail_y, drop=6, step_gap=2)
    dfree_col.place_down(builder, "L_diode", "inductor", {"Value": profile.diode_series_inductance_h, "Iinit": 0.0}, pins={"P": switch_node, "N": diode_series})

    if stage.include_stress_signals:
        diode_anode = builder.power("diode_anode", style="wire")
        diode_curr_meas = builder.net("diode_current_measurement")
    else:
        diode_anode = gnd
        diode_curr_meas = None

    if profile.diode_model_type == "detailed_diode":
        dfree_col.place_diode_up(
            builder,
            "D_free",
            "detailed_diode",
            {
                "Vf_If_Matrix": profile.diode_vf_if_matrix,
                "C_Vr_Matrix": profile.diode_c_vr_matrix,
                "Vinit": -vin if duty_initial >= 0.5 else profile.diode_forward_voltage_v,
            },
            pins={"Anode": diode_anode, "Cathode": diode_series},
        )
    else:
        dfree_col.place_diode_up(
            builder,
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
        )

    if stage.include_stress_signals and diode_curr_meas is not None:
        dfree_col.place_down(
            builder,
            "IP_diode",
            "current_probe",
            {"Gain": i_gain, "SamplingTime": sampling_zero},
            pins={"P": gnd, "N": diode_anode, "Out": diode_curr_meas},
            anchor_pin="N",
            height=4,
            rotation=ORIENT_UP,
        )

    last_sw_x = x_dfree
    if profile.include_snubbers:
        x_snd = x_dfree + 18
        sn_d_series = builder.power("snubber_diode_series", style="wire")
        sn_d_ret = builder.ground("snubber_diode_return", style="local_ground")
        snd_col = ShuntColumn(x_snd, rail_y, drop=6, step_gap=2)
        snd_col.place_down(builder, "R_sn_diode", "resistor", {"Value": profile.snubber_resistance_ohm}, pins={"P": switch_node, "N": sn_d_series})
        snd_end_y = snd_col.place_down(builder, "C_sn_diode", "capacitor", {"Value": profile.snubber_capacitance_f, "Vinit": 0.0}, pins={"P": sn_d_series, "N": sn_d_ret})
        builder.add_device("GND_sn_diode", "ground", pins={"G": sn_d_ret}, position=(x_snd, snd_end_y + 2), anchor_pin="G", section="power")
        last_sw_x = x_snd

    rail.x = last_sw_x + 10
    rail.place_series(
        builder,
        "L_out",
        "saturable_inductor",
        {
            "ApparentInductance": profile.inductor_apparent_inductance_matrix,
            "Iinit": initial_inductor_a,
        },
        pins={"P": switch_node, "N": inductor_dcr},
    )
    x_after_dcr = rail.place_series(builder, "R_dcr", "resistor", {"Value": profile.output_inductor_dcr_ohm}, pins={"P": inductor_dcr, "N": inductor_out})

    x_afe_start = x_after_dcr + 4
    afe_span = 30
    x_cout = x_afe_start + afe_span + 4

    cout_col = ShuntColumn(x_cout, rail_y, drop=6, step_gap=2)
    cout_col.place_down(builder, "R_cout_esr", "resistor", {"Value": profile.output_capacitor_esr_ohm}, pins={"P": vout, "N": cout_esr})
    cout_col.place_down(builder, "L_cout_esl", "inductor", {"Value": profile.output_capacitor_esl_h, "Iinit": 0.0}, pins={"P": cout_esr, "N": cout_series})
    cout_end_y = cout_col.place_down(builder, "C_out", "capacitor", {"Value": profile.output_capacitance_f, "Vinit": initial_output_v}, pins={"P": cout_series, "N": cout_ret})
    builder.add_device("GND_cout", "ground", pins={"G": cout_ret}, position=(x_cout, cout_end_y + 2), anchor_pin="G", section="power")

    next_vout_x = x_cout + 10
    if profile.include_output_reverse_clamp:
        clamp_series = builder.power("output_clamp_series", style="wire")
        clamp_col = ShuntColumn(next_vout_x, rail_y, drop=6, step_gap=2)
        clamp_col.place_down(
            builder,
            "L_clamp",
            "inductor",
            {"Value": profile.output_clamp_series_inductance_h, "Iinit": 0.0},
            pins={"P": vout, "N": clamp_series},
            anchor_pin="P",
            rotation=ORIENT_DOWN,
        )
        clamp_col.place_diode_up(
            builder,
            "D_clamp",
            "ideal_diode",
            {"Rd": profile.output_clamp_diode_resistance_ohm, "Vf": profile.output_clamp_diode_forward_voltage_v},
            pins={"Anode": gnd, "Cathode": clamp_series},
        )
        next_vout_x += 10

    x_base = next_vout_x
    base_col = ShuntColumn(x_base, rail_y, drop=6, step_gap=2)
    base_end_y = base_col.place_down(builder, "R_base", "resistor", {"Value": base_load}, pins={"P": vout, "N": base_ret})
    builder.add_device("GND_base", "ground", pins={"G": base_ret}, position=(x_base, base_end_y + 2), anchor_pin="G", section="power")

    x_fault_start = x_base + 12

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
        probe_y = 132
        builder.add_device("VP_switch_node", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": switch_node, "Out": sw_node_meas}, position=(18, probe_y), anchor_pin="P", section="power")
        builder.add_device("SCOPE_switch_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_node_meas}, position=(28, probe_y), anchor_pin="In", section="power")
        builder.add_device("VP_diode_cathode", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": diode_series, "Out": diode_cath_meas}, position=(52, probe_y), anchor_pin="P", section="power")
        builder.add_device("SCOPE_diode_cathode", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": diode_cath_meas}, position=(62, probe_y), anchor_pin="In", section="power")
        builder.add_device("VP_output_node", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": vout, "Out": out_node_meas}, position=(86, probe_y), anchor_pin="P", section="power")
        builder.add_device("SCOPE_output_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": out_node_meas}, position=(96, probe_y), anchor_pin="In", section="power")
        builder.add_device("VP_switch_vds", "differential_voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": mosfet_drain, "N": switch_node, "Out": sw_vds_meas}, position=(18, probe_y + 12), anchor_pin="P", section="power")
        builder.add_device("SCOPE_switch_vds", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_vds_meas}, position=(28, probe_y + 12), anchor_pin="In", section="power")
        builder.add_device("VP_switch_vgs", "differential_voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": mosfet_gate, "N": switch_node, "Out": sw_vgs_meas}, position=(52, probe_y + 12), anchor_pin="P", section="power")
        builder.add_device("SCOPE_switch_vgs", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_vgs_meas}, position=(62, probe_y + 12), anchor_pin="In", section="power")
        if sw_curr_meas is not None:
            builder.add_device("SCOPE_switch_current", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_curr_meas}, position=(96, probe_y + 12), anchor_pin="In", section="power")
        if diode_curr_meas is not None:
            builder.add_device("SCOPE_diode_current", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": diode_curr_meas}, position=(124, probe_y + 12), anchor_pin="In", section="power")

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
        metadata={
            "topology": "buck_nonsync_detailed",
            "layout": {
                "rail_y": rail_y,
                "x_vbus_probe": x_cin,
                "x_afe_start": x_afe_start,
                "x_vout_probe": x_cout,
                "x_fault_start": x_fault_start,
                "control_y": 80,
                "diag_y": 132,
            },
        },
    )
