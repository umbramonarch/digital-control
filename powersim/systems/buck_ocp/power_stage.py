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


def power_stage(system: dict[str, Any], stage: dict[str, Any], scenario: dict[str, Any]) -> tuple[list[DeviceSpec], list[NetSpec], list[ScopeSpec], dict[str, Any]]:
    profile = system["component_profiles"][stage["component_profile"]]
    electrical = system["electrical"]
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
        DeviceSpec("V_in", "dc_voltage_source", {"Voltage": vin}, position=(0, 18)),
        DeviceSpec("GND_in", "ground", position=(1, 34)),
        DeviceSpec("R_cable", "resistor", {"Value": profile["cable_resistance_ohm"]}, position=(12, 16)),
        DeviceSpec("L_cable", "inductor", {"Value": profile["cable_inductance_h"], "Iinit": initial_inductor_a}, position=(24, 16)),
        DeviceSpec("R_cin_esr", "resistor", {"Value": profile["input_capacitor_esr_ohm"]}, position=(36, 36)),
        DeviceSpec("L_cin_esl", "inductor", {"Value": profile["input_capacitor_esl_h"], "Iinit": 0.0}, position=(46, 36)),
        DeviceSpec("C_in", "capacitor", {"Value": profile["input_capacitance_f"], "Vinit": vin}, position=(56, 36)),
        DeviceSpec("GND_cin", "ground", position=(65, 42)),
        DeviceSpec("S_main", "controlled_switch_threshold", {
            "OnValue": profile["switch_control_on_threshold"],
            "OffValue": profile["switch_control_off_threshold"],
            "Ron": profile["switch_on_resistance_ohm"],
        }, position=(72, 15)),
        DeviceSpec("D_free", "ideal_diode", {"Rd": profile["diode_resistance_ohm"], "Vf": profile["diode_forward_voltage_v"]}, position=(82, 56)),
        DeviceSpec("L_diode", "inductor", {"Value": profile["diode_series_inductance_h"], "Iinit": 0.0}, position=(92, 56)),
        DeviceSpec("L_out", "inductor", {"Value": profile["output_inductance_h"], "Iinit": initial_inductor_a}, position=(124, 16)),
        DeviceSpec("R_dcr", "resistor", {"Value": profile["output_inductor_dcr_ohm"]}, position=(136, 16)),
        DeviceSpec("R_shunt", "resistor", {"Value": profile["shunt_resistance_ohm"]}, position=(148, 16)),
        DeviceSpec("L_shunt", "inductor", {"Value": profile["shunt_inductance_h"], "Iinit": initial_inductor_a}, position=(160, 16)),
        DeviceSpec("I_probe", "current_probe", {"Gain": control["current_probe_gain"], "SamplingTime": sampling_zero}, position=(172, 16)),
        DeviceSpec("R_cout_esr", "resistor", {"Value": profile["output_capacitor_esr_ohm"]}, position=(184, 36)),
        DeviceSpec("L_cout_esl", "inductor", {"Value": profile["output_capacitor_esl_h"], "Iinit": 0.0}, position=(194, 36)),
        DeviceSpec("C_out", "capacitor", {"Value": profile["output_capacitance_f"], "Vinit": initial_output_v}, position=(204, 36)),
        DeviceSpec("GND_cout", "ground", position=(213, 42)),
        DeviceSpec("R_base", "resistor", {"Value": base_load}, position=(184, 46)),
        DeviceSpec("GND_base", "ground", position=(193, 52)),
        DeviceSpec("S_fault", "controlled_switch_threshold", {
            "OnValue": profile["switch_control_on_threshold"],
            "OffValue": profile["switch_control_off_threshold"],
            "Ron": profile["fault_switch_on_resistance_ohm"],
        }, position=(184, 66)),
        DeviceSpec("R_fault", "resistor", {"Value": scenario.get("fault_resistance_ohm", electrical["inactive_fault_resistance_ohm"])}, position=(196, 66)),
        DeviceSpec("GND_fault", "ground", position=(219, 72)),
        DeviceSpec("VP_in", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}, position=(36, 26)),
        DeviceSpec("VP_out", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}, position=(184, 26)),
        DeviceSpec("PWL_fault", "piecewise_linear", {"TimeValueMatrix": fault_matrix, "SamplingTime": sampling_zero}, position=(166, 56)),
    ]
    if stage.get("include_stress_signals", False):
        devices.extend([
            DeviceSpec("VP_switch_node", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}, position=(82, 76)),
            DeviceSpec("SCOPE_switch_node", "control_scope", {"SamplingTime": sampling_zero}, position=(92, 76)),
            DeviceSpec("SCOPE_fault_cmd", "control_scope", {"SamplingTime": sampling_zero}, position=(174, 56)),
            DeviceSpec("VP_output_node", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}, position=(184, 78)),
            DeviceSpec("SCOPE_output_node", "control_scope", {"SamplingTime": sampling_zero}, position=(194, 78)),
            DeviceSpec("VP_diode_cathode", "voltage_probe", {"Gain": control["voltage_probe_gain"], "SamplingTime": sampling_zero}, position=(104, 76)),
            DeviceSpec("SCOPE_diode_cathode", "control_scope", {"SamplingTime": sampling_zero}, position=(114, 76)),
        ])
    if profile.get("include_output_reverse_clamp", False):
        devices.extend([
            DeviceSpec("D_clamp", "ideal_diode", {"Rd": profile["output_clamp_diode_resistance_ohm"], "Vf": profile["output_clamp_diode_forward_voltage_v"]}, position=(184, 56)),
            DeviceSpec("L_clamp", "inductor", {"Value": profile["output_clamp_series_inductance_h"], "Iinit": 0.0}, position=(194, 56)),
        ])
    if scenario.get("fault_inductance_h") is not None:
        devices.append(DeviceSpec("L_fault", "inductor", {"Value": scenario["fault_inductance_h"], "Iinit": 0.0}, position=(206, 66)))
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
            DeviceSpec("R_dec_esr", "resistor", {"Value": profile["local_decoupling_esr_ohm"]}, position=(36, 46)),
            DeviceSpec("L_dec_esl", "inductor", {"Value": profile["local_decoupling_esl_h"], "Iinit": 0.0}, position=(46, 46)),
            DeviceSpec("C_dec", "capacitor", {"Value": profile["local_decoupling_capacitance_f"], "Vinit": vin}, position=(56, 46)),
            DeviceSpec("GND_dec", "ground", position=(65, 52)),
        ])
        nets.extend([
            NetSpec("decoupling_top", (endpoint("L_cable", "N"), endpoint("R_dec_esr", "P"))),
            NetSpec("decoupling_esr", (endpoint("R_dec_esr", "N"), endpoint("L_dec_esl", "P"))),
            NetSpec("decoupling_series", (endpoint("L_dec_esl", "N"), endpoint("C_dec", "P"))),
            NetSpec("decoupling_return", (endpoint("C_dec", "N"), endpoint("GND_dec", "G"))),
        ])
    if profile["include_snubbers"]:
        devices.extend([
            DeviceSpec("R_sn_switch", "resistor", {"Value": profile["snubber_resistance_ohm"]}, position=(82, 36)),
            DeviceSpec("C_sn_switch", "capacitor", {"Value": profile["snubber_capacitance_f"], "Vinit": vin - initial_output_v}, position=(92, 36)),
            DeviceSpec("R_sn_diode", "resistor", {"Value": profile["snubber_resistance_ohm"]}, position=(82, 66)),
            DeviceSpec("C_sn_diode", "capacitor", {"Value": profile["snubber_capacitance_f"], "Vinit": 0.0}, position=(92, 66)),
            DeviceSpec("GND_sn_diode", "ground", position=(101, 72)),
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
        coss_vinit = vin - initial_output_v
        coss_esr = float(profile.get("switch_output_capacitance_esr_ohm", 0.0))
        if coss_esr > 0.0:
            devices.extend([
                DeviceSpec("R_switch_output_esr", "resistor", {"Value": coss_esr}, position=(82, 26)),
                DeviceSpec("C_switch_output", "capacitor", {"Value": profile["switch_output_capacitance_f"], "Vinit": coss_vinit}, position=(92, 26)),
            ])
            nets.extend([
                NetSpec("switch_output_capacitance_top", (endpoint("L_cable", "N"), endpoint("R_switch_output_esr", "P"))),
                NetSpec("switch_output_capacitance_series", (endpoint("R_switch_output_esr", "N"), endpoint("C_switch_output", "P"))),
                NetSpec("switch_output_capacitance_return", (endpoint("C_switch_output", "N"), endpoint("S_main", "N"))),
            ])
        else:
            devices.append(DeviceSpec("C_switch_output", "capacitor", {"Value": profile["switch_output_capacitance_f"], "Vinit": coss_vinit}, position=(86, 26)))
            nets.extend([
                NetSpec("switch_output_capacitance_top", (endpoint("L_cable", "N"), endpoint("C_switch_output", "P"))),
                NetSpec("switch_output_capacitance_return", (endpoint("C_switch_output", "N"), endpoint("S_main", "N"))),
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
