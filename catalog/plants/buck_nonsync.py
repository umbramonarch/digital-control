from __future__ import annotations

from powersim.ir import CircuitBuilder, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def build_buck_nonsync(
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

    has_cable_l = float(profile.cable_inductance_h) > 0.0
    has_cin_esl = float(profile.input_capacitor_esl_h) > 0.0
    has_diode_l = float(profile.diode_series_inductance_h) > 0.0
    has_cout_esl = float(profile.output_capacitor_esl_h) > 0.0
    has_clamp_l = float(profile.output_clamp_series_inductance_h) > 0.0

    input_pos = builder.power("input_source_positive")
    gnd = builder.ground("input_source_return")
    cable_series = builder.power("cable_series") if has_cable_l else None
    vbus = builder.power("vbus")
    cin_a = builder.power("input_capacitor_series_a")
    cin_b = builder.power("input_capacitor_series_b") if has_cin_esl else cin_a
    cin_ret = builder.ground("input_capacitor_return")
    switch_node = builder.power("switch_node")
    diode_series = builder.power("diode_series") if has_diode_l else switch_node
    inductor_dcr = builder.power("inductor_dcr")
    inductor_out = builder.power("inductor_out")
    vout = builder.power("vout")
    cout_esr = builder.power("output_capacitor_esr")
    cout_series = builder.power("output_capacitor_series") if has_cout_esl else cout_esr
    cout_ret = builder.ground("output_capacitor_return")
    base_ret = builder.ground("base_load_return")
    if cable_series is None:
        cable_series = vbus

    builder.add_device("V_in", "dc_voltage_source", {"Voltage": vin}, pins={"P": input_pos, "N": gnd}, position=(0, 18), section="power")
    builder.add_device("GND_in", "ground", pins={"G": gnd}, position=(1, 34), section="power")
    builder.add_device("R_cable", "resistor", {"Value": profile.cable_resistance_ohm}, pins={"P": input_pos, "N": cable_series}, position=(12, 16), section="power")
    if has_cable_l:
        builder.add_device("L_cable", "inductor", {"Value": profile.cable_inductance_h, "Iinit": initial_inductor_a}, pins={"P": cable_series, "N": vbus}, position=(24, 16), section="power")
    builder.add_device("R_cin_esr", "resistor", {"Value": profile.input_capacitor_esr_ohm}, pins={"P": vbus, "N": cin_a}, position=(36, 36), section="power")
    if has_cin_esl:
        builder.add_device("L_cin_esl", "inductor", {"Value": profile.input_capacitor_esl_h, "Iinit": 0.0}, pins={"P": cin_a, "N": cin_b}, position=(46, 36), section="power")
    builder.add_device("C_in", "capacitor", {"Value": profile.input_capacitance_f, "Vinit": vin}, pins={"P": cin_b, "N": cin_ret}, position=(56, 36), section="power")
    builder.add_device("GND_cin", "ground", pins={"G": cin_ret}, position=(65, 42), section="power")

    builder.add_device(
        "S_main",
        "controlled_switch_threshold",
        {
            "OnValue": profile.switch_control_on_threshold,
            "OffValue": profile.switch_control_off_threshold,
            "Ron": profile.switch_on_resistance_ohm,
        },
        pins={"P": vbus, "N": switch_node},
        position=(72, 15),
        section="power",
    )
    builder.add_device("D_free", "ideal_diode", {"Rd": profile.diode_resistance_ohm, "Vf": profile.diode_forward_voltage_v}, pins={"Anode": gnd, "Cathode": diode_series}, position=(82, 56), section="power")
    if has_diode_l:
        builder.add_device("L_diode", "inductor", {"Value": profile.diode_series_inductance_h, "Iinit": 0.0}, pins={"P": switch_node, "N": diode_series}, position=(92, 56), section="power")
    builder.add_device("L_out", "inductor", {"Value": profile.output_inductance_h, "Iinit": initial_inductor_a}, pins={"P": switch_node, "N": inductor_dcr}, position=(124, 16), section="power")
    builder.add_device("R_dcr", "resistor", {"Value": profile.output_inductor_dcr_ohm}, pins={"P": inductor_dcr, "N": inductor_out}, position=(136, 16), section="power")
    builder.add_device("R_cout_esr", "resistor", {"Value": profile.output_capacitor_esr_ohm}, pins={"P": vout, "N": cout_esr}, position=(184, 36), section="power")
    if has_cout_esl:
        builder.add_device("L_cout_esl", "inductor", {"Value": profile.output_capacitor_esl_h, "Iinit": 0.0}, pins={"P": cout_esr, "N": cout_series}, position=(194, 36), section="power")
    builder.add_device("C_out", "capacitor", {"Value": profile.output_capacitance_f, "Vinit": initial_output_v}, pins={"P": cout_series, "N": cout_ret}, position=(204, 36), section="power")
    builder.add_device("GND_cout", "ground", pins={"G": cout_ret}, position=(213, 42), section="power")
    builder.add_device("R_base", "resistor", {"Value": base_load}, pins={"P": vout, "N": base_ret}, position=(184, 46), section="power")
    builder.add_device("GND_base", "ground", pins={"G": base_ret}, position=(193, 52), section="power")

    if profile.include_output_reverse_clamp:
        clamp_series = builder.power("output_clamp_series") if has_clamp_l else vout
        builder.add_device(
            "D_clamp",
            "ideal_diode",
            {"Rd": profile.output_clamp_diode_resistance_ohm, "Vf": profile.output_clamp_diode_forward_voltage_v},
            pins={"Anode": gnd, "Cathode": clamp_series},
            position=(184, 56),
            section="power",
        )
        if has_clamp_l:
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
        builder.add_device("R_sn_switch", "resistor", {"Value": profile.snubber_resistance_ohm}, pins={"P": vbus, "N": sn_sw_series}, position=(82, 36), section="power")
        builder.add_device("C_sn_switch", "capacitor", {"Value": profile.snubber_capacitance_f, "Vinit": vin - initial_output_v}, pins={"P": sn_sw_series, "N": switch_node}, position=(92, 36), section="power")
        builder.add_device("R_sn_diode", "resistor", {"Value": profile.snubber_resistance_ohm}, pins={"P": switch_node, "N": sn_d_series}, position=(82, 66), section="power")
        builder.add_device("C_sn_diode", "capacitor", {"Value": profile.snubber_capacitance_f, "Vinit": 0.0}, pins={"P": sn_d_series, "N": sn_d_ret}, position=(92, 66), section="power")
        builder.add_device("GND_sn_diode", "ground", pins={"G": sn_d_ret}, position=(101, 72), section="power")

    if profile.include_switch_output_capacitance:
        coss_vinit = vin - initial_output_v
        coss_esr = float(profile.switch_output_capacitance_esr_ohm)
        if coss_esr > 0.0:
            coss_series = builder.power("switch_output_capacitance_series")
            builder.add_device("R_switch_output_esr", "resistor", {"Value": coss_esr}, pins={"P": vbus, "N": coss_series}, position=(82, 26), section="power")
            builder.add_device("C_switch_output", "capacitor", {"Value": profile.switch_output_capacitance_f, "Vinit": coss_vinit}, pins={"P": coss_series, "N": switch_node}, position=(92, 26), section="power")
        else:
            builder.add_device("C_switch_output", "capacitor", {"Value": profile.switch_output_capacitance_f, "Vinit": coss_vinit}, pins={"P": vbus, "N": switch_node}, position=(86, 26), section="power")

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
        builder.add_device("VP_switch_node", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": switch_node, "Out": sw_node_meas}, position=(82, 76), section="power")
        builder.add_device("SCOPE_switch_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_node_meas}, position=(92, 76), section="power")
        builder.add_device("VP_output_node", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": vout, "Out": out_node_meas}, position=(184, 78), section="power")
        builder.add_device("SCOPE_output_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": out_node_meas}, position=(194, 78), section="power")
        builder.add_device("VP_diode_cathode", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": diode_series, "Out": diode_cath_meas}, position=(104, 76), section="power")
        builder.add_device("SCOPE_diode_cathode", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": diode_cath_meas}, position=(114, 76), section="power")

        builder.add_scope("S_main", ("Current", "Voltage", "In"))
        builder.add_scope("D_free", ("Current",))
        builder.add_signal("switch_current", "S_main - Current", "A")
        builder.add_signal("switch_voltage", "S_main - Voltage", "V")
        builder.add_signal("diode_current", "D_free - Current", "A")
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
        gate_targets={"main": ("S_main", "In")},
        initial_values={
            "vin_v": vin,
            "vout_v": initial_output_v,
            "il_a": initial_inductor_a,
        },
        metadata={"topology": "buck_nonsync"},
    )
