from __future__ import annotations

from typing import Any

from powersim.core.blueprint import CircuitBlueprint, DeviceSpec, NetSpec, ScopeSpec, SignalBinding, endpoint


def fmt(value: Any) -> str:
    return format(float(value), ".12g")


def piecewise_points(initial: float, events: list[dict[str, Any]], edge_s: float, end_s: float, hold_extension_s: float) -> list[list[float]]:
    points = [[0.0, float(initial)]]
    current = float(initial)
    for event in sorted(events, key=lambda item: item["time_s"]):
        at = float(event["time_s"])
        value = float(event["value"])
        points.append([at, current])
        points.append([at + edge_s, value])
        current = value
    points.append([end_s + hold_extension_s, current])
    return points


def expression_device(key: str, inputs: int, expression: str, sampling_time: float) -> DeviceSpec:
    return DeviceSpec(key, "user_defined_expression", {
        "NumberOfInputs": inputs,
        "Expression": expression,
        "SamplingTime": sampling_time,
    })


def memory_device(key: str, initial: float, sampling_time: float) -> DeviceSpec:
    return DeviceSpec(key, "memory", {
        "InitialValue": initial,
        "SamplingTime": sampling_time,
    })


def power_stage(system: dict[str, Any], stage: dict[str, Any], scenario: dict[str, Any]) -> tuple[list[DeviceSpec], list[NetSpec], list[ScopeSpec], dict[str, Any]]:
    profile = system["component_profiles"][stage["component_profile"]]
    electrical = system["electrical"]
    plant = system["plant"]
    control = system["control"]
    vin = float(scenario.get("input_voltage_v", electrical["nominal_input_voltage_v"]))
    base_load = float(scenario.get("base_load_ohm", electrical["base_load_ohm"]))
    end_s = float(scenario["end_time_s"])
    edge_s = float(control["event_edge_s"])
    hold_s = float(control["piecewise_hold_extension_s"])
    fault_events = [dict(item) for item in scenario.get("fault_events", [])]
    fault_matrix = piecewise_points(0.0, fault_events, edge_s, end_s, hold_s)
    duty_initial = float(scenario.get("initial_duty", 1.0))
    initial_output_v = vin * duty_initial if scenario.get("initialize_from_duty", False) else float(scenario.get("initial_output_voltage_v", 0.0))
    initial_inductor_a = initial_output_v / base_load if scenario.get("initialize_from_duty", False) else float(scenario.get("initial_inductor_current_a", 0.0))
    sampling_zero = control["continuous_sampling_time"]
    devices = [
        DeviceSpec("V_in", "dc_voltage_source", {"Voltage": vin}),
        DeviceSpec("GND_in", "ground"),
        DeviceSpec("R_cable", "resistor", {"Value": profile["cable_resistance_ohm"]}),
        DeviceSpec("L_cable", "inductor", {"Value": profile["cable_inductance_h"], "Iinit": initial_inductor_a}),
        DeviceSpec("R_cin_esr", "resistor", {"Value": profile["input_capacitor_esr_ohm"]}),
        DeviceSpec("L_cin_esl", "inductor", {"Value": profile["input_capacitor_esl_h"], "Iinit": 0.0}),
        DeviceSpec("C_in", "capacitor", {"Value": profile["input_capacitance_f"], "Vinit": vin}),
        DeviceSpec("GND_cin", "ground"),
        DeviceSpec("S_main", "controlled_switch_threshold", {
            "OnValue": profile["switch_control_on_threshold"],
            "OffValue": profile["switch_control_off_threshold"],
            "Ron": profile["switch_on_resistance_ohm"],
        }),
        DeviceSpec("D_free", "ideal_diode", {"Rd": profile["diode_resistance_ohm"], "Vf": profile["diode_forward_voltage_v"]}),
        DeviceSpec("L_diode", "inductor", {"Value": profile["diode_series_inductance_h"], "Iinit": 0.0}),
        DeviceSpec("L_out", "inductor", {"Value": profile["output_inductance_h"], "Iinit": initial_inductor_a}),
        DeviceSpec("R_dcr", "resistor", {"Value": profile["output_inductor_dcr_ohm"]}),
        DeviceSpec("R_shunt", "resistor", {"Value": profile["shunt_resistance_ohm"]}),
        DeviceSpec("L_shunt", "inductor", {"Value": profile["shunt_inductance_h"], "Iinit": initial_inductor_a}),
        DeviceSpec("I_probe", "current_probe", {"Gain": control["current_probe_gain"], "SamplingTime": sampling_zero}),
        DeviceSpec("R_cout_esr", "resistor", {"Value": profile["output_capacitor_esr_ohm"]}),
        DeviceSpec("L_cout_esl", "inductor", {"Value": profile["output_capacitor_esl_h"], "Iinit": 0.0}),
        DeviceSpec("C_out", "capacitor", {"Value": profile["output_capacitance_f"], "Vinit": initial_output_v}),
        DeviceSpec("GND_cout", "ground"),
        DeviceSpec("R_base", "resistor", {"Value": base_load}),
        DeviceSpec("GND_base", "ground"),
        DeviceSpec("S_fault", "controlled_switch_threshold", {
            "OnValue": profile["switch_control_on_threshold"],
            "OffValue": profile["switch_control_off_threshold"],
            "Ron": profile["fault_switch_on_resistance_ohm"],
        }),
        DeviceSpec("R_fault", "resistor", {"Value": scenario.get("fault_resistance_ohm", electrical["inactive_fault_resistance_ohm"])}),
        DeviceSpec("GND_fault", "ground"),
        DeviceSpec("VP_in", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}),
        DeviceSpec("VP_out", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}),
        DeviceSpec("PWL_fault", "piecewise_linear", {"TimeValueMatrix": fault_matrix, "SamplingTime": sampling_zero}),
    ]
    if stage.get("include_stress_signals", False):
        devices.extend([
            DeviceSpec("VP_switch_node", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_switch_node", "control_scope", {"SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_fault_cmd", "control_scope", {"SamplingTime": sampling_zero}),
            DeviceSpec("VP_output_node", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_output_node", "control_scope", {"SamplingTime": sampling_zero}),
            DeviceSpec("VP_diode_cathode", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_diode_cathode", "control_scope", {"SamplingTime": sampling_zero}),
        ])
    if profile.get("include_output_reverse_clamp", False):
        devices.extend([
            DeviceSpec("D_clamp", "ideal_diode", {"Rd": profile["output_clamp_diode_resistance_ohm"], "Vf": profile["output_clamp_diode_forward_voltage_v"]}),
            DeviceSpec("L_clamp", "inductor", {"Value": profile["output_clamp_series_inductance_h"], "Iinit": 0.0}),
        ])
    if scenario.get("fault_inductance_h") is not None:
        devices.append(DeviceSpec("L_fault", "inductor", {"Value": scenario["fault_inductance_h"], "Iinit": 0.0}))
    nets = [
        NetSpec("input_source_positive", (endpoint("V_in", "P"), endpoint("R_cable", "P"))),
        NetSpec("input_source_return", (endpoint("V_in", "N"), endpoint("GND_in", "G"), endpoint("D_free", "Anode")) + ((endpoint("D_clamp", "Anode"),) if profile.get("include_output_reverse_clamp", False) else ())),
        NetSpec("cable_series", (endpoint("R_cable", "N"), endpoint("L_cable", "P"))),
        NetSpec("vbus", (endpoint("L_cable", "N"), endpoint("R_cin_esr", "P"), endpoint("S_main", "P"), endpoint("VP_in", "P"))),
        NetSpec("input_capacitor_series_a", (endpoint("R_cin_esr", "N"), endpoint("L_cin_esl", "P"))),
        NetSpec("input_capacitor_series_b", (endpoint("L_cin_esl", "N"), endpoint("C_in", "P"))),
        NetSpec("input_capacitor_return", (endpoint("C_in", "N"), endpoint("GND_cin", "G"))),
        NetSpec("switch_node", (endpoint("S_main", "N"), endpoint("L_diode", "P"), endpoint("L_out", "P"))),
        NetSpec("diode_series", (endpoint("L_diode", "N"), endpoint("D_free", "Cathode")) + ((endpoint("VP_diode_cathode", "P"),) if stage.get("include_stress_signals", False) else ())),
        NetSpec("inductor_dcr", (endpoint("L_out", "N"), endpoint("R_dcr", "P"))),
        NetSpec("dcr_shunt", (endpoint("R_dcr", "N"), endpoint("R_shunt", "P"))),
        NetSpec("shunt_series", (endpoint("R_shunt", "N"), endpoint("L_shunt", "P"))),
        NetSpec("shunt_probe", (endpoint("L_shunt", "N"), endpoint("I_probe", "P"))),
        NetSpec("vout", (endpoint("I_probe", "N"), endpoint("R_cout_esr", "P"), endpoint("R_base", "P"), endpoint("S_fault", "P"), endpoint("VP_out", "P")) + ((endpoint("VP_output_node", "P"),) if stage.get("include_stress_signals", False) else ()) + ((endpoint("L_clamp", "N"),) if profile.get("include_output_reverse_clamp", False) else ())),
        NetSpec("output_capacitor_esr", (endpoint("R_cout_esr", "N"), endpoint("L_cout_esl", "P"))),
        NetSpec("output_capacitor_series", (endpoint("L_cout_esl", "N"), endpoint("C_out", "P"))),
        NetSpec("output_capacitor_return", (endpoint("C_out", "N"), endpoint("GND_cout", "G"))),
        NetSpec("base_load_return", (endpoint("R_base", "N"), endpoint("GND_base", "G"))),
        NetSpec("fault_switch_output", (endpoint("S_fault", "N"), endpoint("R_fault", "P"))),
        NetSpec("fault_command", (endpoint("PWL_fault", "Out"), endpoint("S_fault", "In")) + ((endpoint("SCOPE_fault_cmd", "In"),) if stage.get("include_stress_signals", False) else ())),
    ]
    if profile.get("include_output_reverse_clamp", False):
        nets.append(NetSpec("output_clamp_series", (endpoint("D_clamp", "Cathode"), endpoint("L_clamp", "P"))))
    if stage.get("include_stress_signals", False):
        nets.extend([
            NetSpec("switch_node_sense", (endpoint("S_main", "N"), endpoint("VP_switch_node", "P"))),
            NetSpec("switch_node_measurement", (endpoint("VP_switch_node", "Out"), endpoint("SCOPE_switch_node", "In"))),
            NetSpec("output_node_measurement", (endpoint("VP_output_node", "Out"), endpoint("SCOPE_output_node", "In"))),
            NetSpec("diode_cathode_measurement", (endpoint("VP_diode_cathode", "Out"), endpoint("SCOPE_diode_cathode", "In"))),
        ])
    if profile["include_local_decoupling"]:
        devices.extend([
            DeviceSpec("R_dec_esr", "resistor", {"Value": profile["local_decoupling_esr_ohm"]}),
            DeviceSpec("L_dec_esl", "inductor", {"Value": profile["local_decoupling_esl_h"], "Iinit": 0.0}),
            DeviceSpec("C_dec", "capacitor", {"Value": profile["local_decoupling_capacitance_f"], "Vinit": vin}),
            DeviceSpec("GND_dec", "ground"),
        ])
        nets.extend([
            NetSpec("decoupling_top", (endpoint("L_cable", "N"), endpoint("R_dec_esr", "P"))),
            NetSpec("decoupling_esr", (endpoint("R_dec_esr", "N"), endpoint("L_dec_esl", "P"))),
            NetSpec("decoupling_series", (endpoint("L_dec_esl", "N"), endpoint("C_dec", "P"))),
            NetSpec("decoupling_return", (endpoint("C_dec", "N"), endpoint("GND_dec", "G"))),
        ])
    if profile["include_snubbers"]:
        devices.extend([
            DeviceSpec("R_sn_switch", "resistor", {"Value": profile["snubber_resistance_ohm"]}),
            DeviceSpec("C_sn_switch", "capacitor", {"Value": profile["snubber_capacitance_f"], "Vinit": 0.0}),
            DeviceSpec("R_sn_diode", "resistor", {"Value": profile["snubber_resistance_ohm"]}),
            DeviceSpec("C_sn_diode", "capacitor", {"Value": profile["snubber_capacitance_f"], "Vinit": 0.0}),
            DeviceSpec("GND_sn_diode", "ground"),
        ])
        nets.extend([
            NetSpec("snubber_switch_top", (endpoint("L_cable", "N"), endpoint("R_sn_switch", "P"))),
            NetSpec("snubber_switch_series", (endpoint("R_sn_switch", "N"), endpoint("C_sn_switch", "P"))),
            NetSpec("snubber_switch_bottom", (endpoint("C_sn_switch", "N"), endpoint("S_main", "N"))),
            NetSpec("snubber_diode_top", (endpoint("S_main", "N"), endpoint("R_sn_diode", "P"))),
            NetSpec("snubber_diode_series", (endpoint("R_sn_diode", "N"), endpoint("C_sn_diode", "P"))),
            NetSpec("snubber_diode_return", (endpoint("C_sn_diode", "N"), endpoint("GND_sn_diode", "G"))),
        ])
    if profile["include_switch_output_capacitance"]:
        devices.extend([
            DeviceSpec("C_switch_output", "capacitor", {"Value": profile["switch_output_capacitance_f"], "Vinit": initial_output_v}),
            DeviceSpec("GND_switch_output", "ground"),
        ])
        nets.extend([
            NetSpec("switch_output_capacitance_top", (endpoint("S_main", "N"), endpoint("C_switch_output", "P"))),
            NetSpec("switch_output_capacitance_return", (endpoint("C_switch_output", "N"), endpoint("GND_switch_output", "G"))),
        ])
    if scenario.get("fault_inductance_h") is not None:
        nets.append(NetSpec("fault_resistor_inductor", (endpoint("R_fault", "N"), endpoint("L_fault", "P"))))
        nets.append(NetSpec("fault_return", (endpoint("L_fault", "N"), endpoint("GND_fault", "G"))))
    else:
        nets.append(NetSpec("fault_return", (endpoint("R_fault", "N"), endpoint("GND_fault", "G"))))
    scopes = [
        ScopeSpec("L_out", ("Current",)),
        ScopeSpec("C_out", ("Voltage",)),
    ]
    if stage.get("include_power_diagnostics", False):
        scopes.extend([
            ScopeSpec("R_base", ("Current",)),
            ScopeSpec("R_fault", ("Current",)),
            ScopeSpec("C_out", ("Current",)),
        ])
    if stage.get("include_stress_signals", False):
        scopes.extend([
            ScopeSpec("S_main", ("Current", "Voltage", "In")),
            ScopeSpec("D_free", ("Current",)),
        ])
        if profile.get("include_output_reverse_clamp", False):
            scopes.append(ScopeSpec("D_clamp", ("Current",)))
    values = {
        "vin": vin,
        "base_load": base_load,
        "initial_output_v": initial_output_v,
        "initial_inductor_a": initial_inductor_a,
    }
    return devices, nets, scopes, values


def open_loop_control(system: dict[str, Any], scenario: dict[str, Any], end_s: float) -> tuple[list[DeviceSpec], list[NetSpec], tuple[SignalBinding, ...]]:
    control = system["control"]
    electrical = system["electrical"]
    sampling_zero = control["continuous_sampling_time"]
    edge_s = float(control["event_edge_s"])
    hold_s = float(control["piecewise_hold_extension_s"])
    duty_events = [dict(item) for item in scenario.get("duty_events", [])]
    duty_initial = float(scenario["initial_duty"])
    duty_matrix = piecewise_points(duty_initial, duty_events, edge_s, end_s, hold_s)
    devices = [
        DeviceSpec("PWL_duty", "piecewise_linear", {"TimeValueMatrix": duty_matrix, "SamplingTime": sampling_zero}),
        DeviceSpec("TRI_pwm", "triangular_wave", {
            "Amplitude": control["pwm_carrier_amplitude"],
            "Frequency": electrical["switching_frequency_hz"],
            "DutyCycle": control["pwm_carrier_symmetry"],
            "Offset": control["pwm_carrier_offset"],
            "PhaseShift": control["pwm_carrier_phase_shift"],
            "SamplingTime": sampling_zero,
        }),
        DeviceSpec("CMP_pwm", "comparator", {"SamplingTime": sampling_zero}),
        DeviceSpec("SCOPE_duty", "control_scope", {"SamplingTime": sampling_zero}),
        DeviceSpec("SCOPE_gate", "control_scope", {"SamplingTime": sampling_zero}),
        DeviceSpec("SCOPE_iL", "control_scope", {"SamplingTime": sampling_zero}),
        DeviceSpec("SCOPE_vin", "control_scope", {"SamplingTime": sampling_zero}),
        DeviceSpec("SCOPE_vout", "control_scope", {"SamplingTime": sampling_zero}),
    ]
    nets = [
        NetSpec("duty_command", (endpoint("PWL_duty", "Out"), endpoint("CMP_pwm", "In1"), endpoint("SCOPE_duty", "In"))),
        NetSpec("pwm_carrier", (endpoint("TRI_pwm", "Out"), endpoint("CMP_pwm", "In2"))),
        NetSpec("gate_command", (endpoint("CMP_pwm", "Out"), endpoint("S_main", "In"), endpoint("SCOPE_gate", "In"))),
        NetSpec("measure_current", (endpoint("I_probe", "Out"), endpoint("SCOPE_iL", "In"))),
        NetSpec("measure_vin", (endpoint("VP_in", "Out"), endpoint("SCOPE_vin", "In"))),
        NetSpec("measure_vout", (endpoint("VP_out", "Out"), endpoint("SCOPE_vout", "In"))),
    ]
    signals = (
        SignalBinding("duty", "SCOPE_duty - Value", "1"),
        SignalBinding("gate", "SCOPE_gate - Value", "1"),
        SignalBinding("measured_current", "SCOPE_iL - Value", "A"),
        SignalBinding("input_voltage", "SCOPE_vin - Value", "V"),
        SignalBinding("measured_output_voltage", "SCOPE_vout - Value", "V"),
    )
    return devices, nets, signals


def closed_loop_control(system: dict[str, Any], profile: dict[str, Any], include_stress_signals: bool = False) -> tuple[list[DeviceSpec], list[NetSpec], tuple[SignalBinding, ...]]:
    control = system["control"]
    electrical = system["electrical"]
    protection = system["protection"]
    tuning = control["tuning"]
    ts = 1.0 / float(electrical["control_update_frequency_hz"])
    fsw = float(electrical["switching_frequency_hz"])
    sampling_zero = control["continuous_sampling_time"]
    trip = protection["trip_current_a"]
    release = protection["release_current_a"]
    class1_peak = protection["classification_class_one_peak_current_a"]
    class2_peak = protection["classification_class_two_peak_current_a"]
    collapsed_v = protection["classification_collapsed_voltage_v"]
    tdet = protection["detection_window_s"]
    tdet_eval = max(tdet - ts, 0.0)
    tph1 = protection["phase_one_duration_s"]
    tph2 = protection["phase_two_duration_s"]
    tph3 = protection["phase_three_duration_s"]
    iref1 = protection["phase_one_current_a"]
    iref2 = protection["phase_two_current_a"]
    iref3 = protection["phase_three_current_a"]
    trec = protection["recovery_release_time_s"]
    toff = protection["recovery_off_duration_s"]
    tss = protection["soft_start_duration_s"]
    dmax = protection["maximum_duty"]
    kp = tuning["proportional_gain"]
    ki = tuning["integral_gain"]
    vin_nom = electrical["nominal_input_voltage_v"]
    vin_min = electrical["minimum_input_voltage_v"]
    duty_eps = control["duty_saturation_tolerance"]
    oc_on = protection["hardware_comparator_on_current_a"]
    oc_release = protection["hardware_comparator_release_current_a"]
    oc_center = (oc_on + oc_release) / 2.0
    oc_width = oc_on - oc_release
    total1 = tph1 + tph2 + tph3
    total2 = tdet + tph2 + tph3
    total3 = tdet + tph3
    devices = [
        DeviceSpec("AVG_iL", "average", {"Frequency": fsw, "Initial": 0.0, "SamplingTime": sampling_zero}),
        DeviceSpec("AVG_vin", "average", {"Frequency": fsw, "Initial": vin_nom, "SamplingTime": sampling_zero}),
        DeviceSpec("AVG_vout", "average", {"Frequency": fsw, "Initial": vin_nom, "SamplingTime": sampling_zero}),
        DeviceSpec("ZOH_iL", "zero_order_hold", {"SamplingTime": ts}),
        DeviceSpec("ZOH_vin", "zero_order_hold", {"SamplingTime": ts}),
        DeviceSpec("ZOH_vout", "zero_order_hold", {"SamplingTime": ts}),
        DeviceSpec("TRI_pwm", "triangular_wave", {
            "Amplitude": control["pwm_carrier_amplitude"],
            "Frequency": fsw,
            "DutyCycle": control["pwm_carrier_symmetry"],
            "Offset": control["pwm_carrier_offset"],
            "PhaseShift": control["pwm_carrier_phase_shift"],
            "SamplingTime": sampling_zero,
        }),
        DeviceSpec("CMP_pwm", "comparator", {"SamplingTime": sampling_zero}),
        DeviceSpec("K_OC", "constant", {"Value": oc_center, "SamplingTime": sampling_zero}),
        DeviceSpec("CMP_oc", "hysteresis_comparator", {"Hysteresis": oc_width, "SamplingTime": sampling_zero}),
        DeviceSpec("NOT_oc", "not_gate", {"SamplingTime": sampling_zero}),
        DeviceSpec("AND_pwm_enable", "and_gate", {"SamplingTime": sampling_zero}),
        DeviceSpec("AND_gate_oc", "and_gate", {"SamplingTime": sampling_zero}),
        memory_device("M_state", 0.0, ts),
        memory_device("M_phase", 0.0, ts),
        memory_device("M_class", 0.0, ts),
        memory_device("M_trip_t", 0.0, ts),
        memory_device("M_state_t", 0.0, ts),
        memory_device("M_rec_t", 0.0, ts),
        memory_device("M_integ", 0.0, ts),
        memory_device("M_duty", 1.0, ts),
        expression_device("X_trip", 1, "i1>=" + fmt(trip), ts),
        expression_device("X_fresh", 2, "((i1==0)+(i1==6))*i2", ts),
        expression_device("X_active", 1, "((i1==1)+(i1==2)+(i1==3)+(i1==5))", ts),
        expression_device("X_limiting", 1, "((i1==1)+(i1==2)+(i1==3))", ts),
        expression_device("X_classify_now", 3, "(i1==1)*(i2==0)*(i3>=" + fmt(tdet_eval) + ")", ts),
        expression_device("X_class_meas", 2, "if(i1>0,1,if(i2>0,2,3))", ts),
        expression_device("X_class_next", 4, "if(i4>0,0,if(i2>0,i3,i1))", ts),
        expression_device("X_class_eff", 3, "if(i2>0,i3,i1)", ts),
        expression_device("X_phase_calc", 4,
            "if(i3>0,"
            "if(i2==1,if(i1>=" + fmt(total1) + ",4,if(i1<" + fmt(tph1) + ",1,if(i1<" + fmt(tph1 + tph2) + ",2,3))),"
            "if(i2==2,if(i1>=" + fmt(total2) + ",4,if(i1<" + fmt(tdet) + ",1,if(i1<" + fmt(tdet + tph2) + ",2,3))),"
            "if(i2==3,if(i1>=" + fmt(total3) + ",4,if(i1<" + fmt(tdet) + ",1,3)),1))),"
            "if(i4==4,4,0))", ts),
        expression_device("X_state_next", 11,
            "if(i5>0,1,"
            "if(i1==4,if(i9>=" + fmt(toff) + ",6,4),"
            "if(i1==6,if(i4>0,1,if(i9>=" + fmt(tss) + ",0,6)),"
            "if(i6>0,if(i2==4,4,"
            "if(i1==5,if(i4>0,i2,5),"
            "if((i7>0)*(i8>=" + fmt(trec) + "),5,"
            "if(i11>0,if(i3==1,1,if(i3==2,2,3)),i2)))),i1))))", ts),
        expression_device("X_trip_t_next", 3, "if(i1>0,0,if(i2>0,i3+" + fmt(ts) + ",i3))", ts),
        expression_device("X_state_t_next", 3, "if(i1==i2,i3+" + fmt(ts) + ",0)", ts),
        expression_device("X_rec_t_next", 4, "if(i1>0,if((i2>=" + fmt(dmax - duty_eps) + ")*(i3<" + fmt(release) + "),i4+" + fmt(ts) + ",0),0)", ts),
        expression_device("X_iref", 2, "if((i2==1)+(i2==2)+(i2==3)+(i2==5),if(i1==1," + fmt(iref1) + ",if(i1==2," + fmt(iref2) + "," + fmt(iref3) + "))," + fmt(iref3) + ")", ts),
        expression_device("X_error", 2, "i1-i2", ts),
        expression_device("X_ff", 2, "i1/max(i2," + fmt(vin_min) + ")", ts),
        expression_device("X_unsat", 4, "i1+(" + fmt(kp) + "*i2+" + fmt(ki) + "*i3)*" + fmt(vin_nom) + "/max(i4," + fmt(vin_min) + ")", ts),
        expression_device("X_freeze", 2, "((i1>" + fmt(dmax) + ")*(i2>0))+((i1<0)*(i2<0))", ts),
        expression_device("X_integ_next", 4, "if(i4>0,if(i3>0,i1,i1+i2*" + fmt(ts) + "),0)", ts),
        expression_device("X_pi_clamped", 1, "min(max(i1,0)," + fmt(dmax) + ")", ts),
        expression_device("X_softduty", 1, "min(" + fmt(dmax) + "," + fmt(dmax) + "*i1/" + fmt(tss) + ")", ts),
        expression_device("X_duty_target", 3, "if(i1==4,0,if(i1==6,i3,if((i1==1)+(i1==2)+(i1==3),i2,1)))", ts),
        expression_device("X_enable", 1, "if(i1==4,0,1)", ts),
        DeviceSpec("K_CLASS1_PEAK", "constant", {"Value": class1_peak, "SamplingTime": sampling_zero}),
        DeviceSpec("K_CLASS2_PEAK", "constant", {"Value": class2_peak, "SamplingTime": sampling_zero}),
        DeviceSpec("K_COLLAPSE", "constant", {"Value": collapsed_v, "SamplingTime": sampling_zero}),
        DeviceSpec("CMP_class1_peak", "comparator", {"SamplingTime": sampling_zero}),
        DeviceSpec("CMP_class2_peak", "comparator", {"SamplingTime": sampling_zero}),
        DeviceSpec("CMP_vout_collapse", "comparator", {"SamplingTime": sampling_zero}),
        DeviceSpec("SR_class1_peak", "sr_flipflop", {"SamplingTime": sampling_zero}),
        DeviceSpec("SR_class2_peak", "sr_flipflop", {"SamplingTime": sampling_zero}),
        DeviceSpec("SR_vout_collapse", "sr_flipflop", {"SamplingTime": sampling_zero}),
        DeviceSpec("AND_class1_condition", "and_gate", {"SamplingTime": sampling_zero}),
        DeviceSpec("OR_class_reset", "or_gate", {"SamplingTime": sampling_zero}),
        expression_device("X_off_state", 1, "(i1==4)", ts),
        DeviceSpec("SCOPE_duty", "control_scope", {"SamplingTime": ts}),
        DeviceSpec("SCOPE_gate", "control_scope", {"SamplingTime": sampling_zero}),
        DeviceSpec("SCOPE_iL", "control_scope", {"SamplingTime": ts}),
        DeviceSpec("SCOPE_vin", "control_scope", {"SamplingTime": ts}),
        DeviceSpec("SCOPE_vout", "control_scope", {"SamplingTime": ts}),
        DeviceSpec("SCOPE_state", "control_scope", {"SamplingTime": ts}),
        DeviceSpec("SCOPE_phase", "control_scope", {"SamplingTime": ts}),
        DeviceSpec("SCOPE_iref", "control_scope", {"SamplingTime": ts}),
        DeviceSpec("SCOPE_enable", "control_scope", {"SamplingTime": ts}),
    ]
    if include_stress_signals:
        devices.extend([
            DeviceSpec("SCOPE_raw_iL", "control_scope", {"SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_oc_trip", "control_scope", {"SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_oc_release", "control_scope", {"SamplingTime": sampling_zero}),
        ])
    gate_dynamics = bool(profile.get("include_gate_drive_dynamics", False))
    if gate_dynamics:
        devices.append(DeviceSpec("GATE_DRIVE", "first_order_transfer_function", {"K": 1.0, "Tau": profile["gate_drive_time_constant_s"], "SamplingTime": sampling_zero}))
    nets = [
        NetSpec("raw_current", (endpoint("I_probe", "Out"), endpoint("AVG_iL", "In"), endpoint("CMP_oc", "In1"), endpoint("CMP_class1_peak", "In1"), endpoint("CMP_class2_peak", "In1")) + ((endpoint("SCOPE_raw_iL", "In"),) if include_stress_signals else ())),
        NetSpec("raw_vin", (endpoint("VP_in", "Out"), endpoint("AVG_vin", "In"))),
        NetSpec("raw_vout", (endpoint("VP_out", "Out"), endpoint("AVG_vout", "In"), endpoint("CMP_vout_collapse", "In2"))),
        NetSpec("avg_current", (endpoint("AVG_iL", "Out"), endpoint("ZOH_iL", "In"))),
        NetSpec("avg_vin", (endpoint("AVG_vin", "Out"), endpoint("ZOH_vin", "In"))),
        NetSpec("avg_vout", (endpoint("AVG_vout", "Out"), endpoint("ZOH_vout", "In"))),
        NetSpec("sampled_current", (endpoint("ZOH_iL", "Out"), endpoint("X_trip", "i1"), endpoint("X_error", "i2"), endpoint("X_rec_t_next", "i3"), endpoint("SCOPE_iL", "In"))),
        NetSpec("sampled_vin", (endpoint("ZOH_vin", "Out"), endpoint("X_ff", "i2"), endpoint("X_unsat", "i4"), endpoint("SCOPE_vin", "In"))),
        NetSpec("sampled_vout", (endpoint("ZOH_vout", "Out"), endpoint("X_ff", "i1"), endpoint("SCOPE_vout", "In"))),
        NetSpec("state_memory", (endpoint("M_state", "Out"), endpoint("X_fresh", "i1"), endpoint("X_active", "i1"), endpoint("X_limiting", "i1"), endpoint("X_state_next", "i1"), endpoint("X_state_t_next", "i1"), endpoint("X_duty_target", "i1"), endpoint("X_enable", "i1"), endpoint("X_phase_calc", "i4"), endpoint("X_classify_now", "i1"), endpoint("X_iref", "i2"), endpoint("X_off_state", "i1"), endpoint("SCOPE_state", "In"))),
        NetSpec("phase_memory", (endpoint("M_phase", "Out"), endpoint("X_iref", "i1"), endpoint("SCOPE_phase", "In"))),
        NetSpec("class_memory", (endpoint("M_class", "Out"), endpoint("X_classify_now", "i2"), endpoint("X_class_next", "i1"), endpoint("X_class_eff", "i1"))),
        NetSpec("trip_timer_memory", (endpoint("M_trip_t", "Out"), endpoint("X_phase_calc", "i1"), endpoint("X_trip_t_next", "i3"), endpoint("X_state_next", "i10"))),
        NetSpec("state_timer_memory", (endpoint("M_state_t", "Out"), endpoint("X_classify_now", "i3"), endpoint("X_state_next", "i9"), endpoint("X_state_t_next", "i3"), endpoint("X_softduty", "i1"))),
        NetSpec("recovery_timer_memory", (endpoint("M_rec_t", "Out"), endpoint("X_state_next", "i8"), endpoint("X_rec_t_next", "i4"))),
        NetSpec("integrator_memory", (endpoint("M_integ", "Out"), endpoint("X_unsat", "i3"), endpoint("X_integ_next", "i1"))),
        NetSpec("duty_memory", (endpoint("M_duty", "Out"), endpoint("X_rec_t_next", "i2"), endpoint("CMP_pwm", "In1"), endpoint("SCOPE_duty", "In"))),
        NetSpec("trip_condition", (endpoint("X_trip", "Out"), endpoint("X_fresh", "i2"), endpoint("X_state_next", "i4"))),
        NetSpec("fresh_trip", (endpoint("X_fresh", "Out"), endpoint("X_class_next", "i4"), endpoint("X_trip_t_next", "i1"), endpoint("X_state_next", "i5"), endpoint("OR_class_reset", "In1"))),
        NetSpec("active_state", (endpoint("X_active", "Out"), endpoint("X_phase_calc", "i3"), endpoint("X_trip_t_next", "i2"), endpoint("X_state_next", "i6"))),
        NetSpec("limiting_state", (endpoint("X_limiting", "Out"), endpoint("X_state_next", "i7"), endpoint("X_rec_t_next", "i1"), endpoint("X_integ_next", "i4"))),
        NetSpec("classify_now", (endpoint("X_classify_now", "Out"), endpoint("X_class_next", "i2"), endpoint("X_class_eff", "i2"), endpoint("X_state_next", "i11"))),
        NetSpec("class_measured", (endpoint("X_class_meas", "Out"), endpoint("X_class_next", "i3"), endpoint("X_class_eff", "i3"))),
        NetSpec("class_effective", (endpoint("X_class_eff", "Out"), endpoint("X_state_next", "i3"), endpoint("X_phase_calc", "i2"))),
        NetSpec("class_next", (endpoint("X_class_next", "Out"), endpoint("M_class", "In"))),
        NetSpec("phase_next", (endpoint("X_phase_calc", "Out"), endpoint("M_phase", "In"), endpoint("X_state_next", "i2"))),
        NetSpec("state_next", (endpoint("X_state_next", "Out"), endpoint("M_state", "In"), endpoint("X_state_t_next", "i2"))),
        NetSpec("trip_timer_next", (endpoint("X_trip_t_next", "Out"), endpoint("M_trip_t", "In"))),
        NetSpec("state_timer_next", (endpoint("X_state_t_next", "Out"), endpoint("M_state_t", "In"))),
        NetSpec("recovery_timer_next", (endpoint("X_rec_t_next", "Out"), endpoint("M_rec_t", "In"))),
        NetSpec("class1_threshold", (endpoint("K_CLASS1_PEAK", "Out"), endpoint("CMP_class1_peak", "In2"))),
        NetSpec("class2_threshold", (endpoint("K_CLASS2_PEAK", "Out"), endpoint("CMP_class2_peak", "In2"))),
        NetSpec("collapse_threshold", (endpoint("K_COLLAPSE", "Out"), endpoint("CMP_vout_collapse", "In1"))),
        NetSpec("class1_crossing", (endpoint("CMP_class1_peak", "Out"), endpoint("SR_class1_peak", "S"))),
        NetSpec("class2_crossing", (endpoint("CMP_class2_peak", "Out"), endpoint("SR_class2_peak", "S"))),
        NetSpec("collapse_crossing", (endpoint("CMP_vout_collapse", "Out"), endpoint("SR_vout_collapse", "S"))),
        NetSpec("off_reset", (endpoint("X_off_state", "Out"), endpoint("OR_class_reset", "In2"))),
        NetSpec("class_evidence_reset", (endpoint("OR_class_reset", "Out"), endpoint("SR_class1_peak", "R"), endpoint("SR_class2_peak", "R"), endpoint("SR_vout_collapse", "R"))),
        NetSpec("class1_overcurrent_latch", (endpoint("SR_class1_peak", "Q"), endpoint("AND_class1_condition", "In1"))),
        NetSpec("vout_collapse_latch", (endpoint("SR_vout_collapse", "Q"), endpoint("AND_class1_condition", "In2"))),
        NetSpec("class1_latch", (endpoint("AND_class1_condition", "Out"), endpoint("X_class_meas", "i1"))),
        NetSpec("class2_latch", (endpoint("SR_class2_peak", "Q"), endpoint("X_class_meas", "i2"))),
        NetSpec("current_reference", (endpoint("X_iref", "Out"), endpoint("X_error", "i1"), endpoint("SCOPE_iref", "In"))),
        NetSpec("current_error", (endpoint("X_error", "Out"), endpoint("X_unsat", "i2"), endpoint("X_freeze", "i2"), endpoint("X_integ_next", "i2"))),
        NetSpec("feedforward_duty", (endpoint("X_ff", "Out"), endpoint("X_unsat", "i1"))),
        NetSpec("unsaturated_pi", (endpoint("X_unsat", "Out"), endpoint("X_pi_clamped", "i1"), endpoint("X_freeze", "i1"))),
        NetSpec("integrator_freeze", (endpoint("X_freeze", "Out"), endpoint("X_integ_next", "i3"))),
        NetSpec("integrator_next", (endpoint("X_integ_next", "Out"), endpoint("M_integ", "In"))),
        NetSpec("pi_duty", (endpoint("X_pi_clamped", "Out"), endpoint("X_duty_target", "i2"))),
        NetSpec("softstart_duty", (endpoint("X_softduty", "Out"), endpoint("X_duty_target", "i3"))),
        NetSpec("duty_next", (endpoint("X_duty_target", "Out"), endpoint("M_duty", "In"))),
        NetSpec("enable_command", (endpoint("X_enable", "Out"), endpoint("AND_pwm_enable", "In2"), endpoint("SCOPE_enable", "In"))),
        NetSpec("pwm_carrier", (endpoint("TRI_pwm", "Out"), endpoint("CMP_pwm", "In2"))),
        NetSpec("pwm_raw", (endpoint("CMP_pwm", "Out"), endpoint("AND_pwm_enable", "In1"))),
        NetSpec("oc_threshold", (endpoint("K_OC", "Out"), endpoint("CMP_oc", "In2"))),
        NetSpec("oc_trip", (endpoint("CMP_oc", "Out"), endpoint("NOT_oc", "In")) + ((endpoint("SCOPE_oc_trip", "In"),) if include_stress_signals else ())),
        NetSpec("oc_release", (endpoint("NOT_oc", "Out"), endpoint("AND_gate_oc", "In2")) + ((endpoint("SCOPE_oc_release", "In"),) if include_stress_signals else ())),
        NetSpec("pwm_enabled", (endpoint("AND_pwm_enable", "Out"), endpoint("AND_gate_oc", "In1"))),
        NetSpec("gate_command", (endpoint("AND_gate_oc", "Out"), endpoint("S_main", "In"), endpoint("SCOPE_gate", "In"))),
    ]
    if gate_dynamics:
        nets = nets[:-1]
        nets.extend([
            NetSpec("gate_command_unfiltered", (endpoint("AND_gate_oc", "Out"), endpoint("GATE_DRIVE", "In"))),
            NetSpec("gate_command", (endpoint("GATE_DRIVE", "Out"), endpoint("S_main", "In"), endpoint("SCOPE_gate", "In"))),
        ])
    signals = (
        SignalBinding("duty", "SCOPE_duty - Value", "1", ts),
        SignalBinding("gate", "SCOPE_gate - Value", "1"),
        SignalBinding("measured_current", "SCOPE_iL - Value", "A", ts),
        SignalBinding("input_voltage", "SCOPE_vin - Value", "V", ts),
        SignalBinding("measured_output_voltage", "SCOPE_vout - Value", "V", ts),
        SignalBinding("state", "SCOPE_state - Value", "1", ts),
        SignalBinding("phase", "SCOPE_phase - Value", "1", ts),
        SignalBinding("current_reference", "SCOPE_iref - Value", "A", ts),
        SignalBinding("enable", "SCOPE_enable - Value", "1", ts),
    )
    if include_stress_signals:
        signals = signals + (
            SignalBinding("raw_current", "SCOPE_raw_iL - Value", "A"),
            SignalBinding("hardware_oc_trip", "SCOPE_oc_trip - Value", "1"),
            SignalBinding("hardware_oc_release", "SCOPE_oc_release - Value", "1"),
        )
    return devices, nets, signals


class BuckOcpSystem:
    type_name = "buck_ocp"

    def compile(self, system: dict[str, Any], stage: dict[str, Any], scenario: dict[str, Any]) -> CircuitBlueprint:
        end_s = float(scenario["end_time_s"])
        power_devices, power_nets, power_scopes, values = power_stage(system, stage, scenario)
        mode = stage["control_mode"]
        if mode == "open_loop":
            control_devices, control_nets, control_signals = open_loop_control(system, scenario, end_s)
        elif mode == "mil_closed_loop":
            control_devices, control_nets, control_signals = closed_loop_control(system, system["component_profiles"][stage["component_profile"]], stage.get("include_stress_signals", False))
        else:
            raise ValueError("unsupported control mode " + mode)
        solver = dict(system["solver"])
        solver.update(stage.get("solver", {}))
        solver["end_time_s"] = end_s
        power_signals = [
            SignalBinding("inductor_current", "L_out - Current", "A"),
            SignalBinding("output_voltage", "C_out - Voltage", "V"),
        ]
        if stage.get("include_power_diagnostics", False):
            power_signals.extend([
                SignalBinding("base_load_current", "R_base - Current", "A"),
                SignalBinding("fault_current", "R_fault - Current", "A"),
                SignalBinding("output_capacitor_current", "C_out - Current", "A"),
            ])
        if stage.get("include_stress_signals", False):
            power_signals.extend([
                SignalBinding("switch_current", "S_main - Current", "A"),
                SignalBinding("switch_voltage", "S_main - Voltage", "V"),
                SignalBinding("diode_current", "D_free - Current", "A"),
                SignalBinding("switch_node_voltage", "SCOPE_switch_node - Value", "V"),
                SignalBinding("output_node_voltage", "SCOPE_output_node - Value", "V"),
                SignalBinding("diode_cathode_voltage", "SCOPE_diode_cathode - Value", "V"),
                SignalBinding("fault_activation", "SCOPE_fault_cmd - Value", "1"),
            ])
            if system["component_profiles"][stage["component_profile"]].get("include_output_reverse_clamp", False):
                power_signals.append(SignalBinding("output_clamp_current", "D_clamp - Current", "A"))
        signals = tuple(power_signals) + control_signals
        metadata = {
            "system_type": self.type_name,
            "control_mode": mode,
            "stage": stage["id"],
            "scenario": scenario["id"],
            "input_voltage_v": values["vin"],
            "base_load_ohm": values["base_load"],
            "initial_output_voltage_v": values["initial_output_v"],
            "initial_inductor_current_a": values["initial_inductor_a"],
        }
        return CircuitBlueprint(scenario["id"] + "_" + stage["id"], tuple(power_devices + control_devices), tuple(power_nets + control_nets), tuple(power_scopes), signals, solver, metadata)


def plugin() -> BuckOcpSystem:
    return BuckOcpSystem()
