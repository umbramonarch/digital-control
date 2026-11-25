from __future__ import annotations

from typing import Any

from powersim.core.blueprint import CircuitBlueprint, DeviceSpec, NetSpec, ScopeSpec, SignalBinding, endpoint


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


class BuckOcpSystem:
    type_name = "buck_ocp"

    def compile(self, system: dict[str, Any], stage: dict[str, Any], scenario: dict[str, Any]) -> CircuitBlueprint:
        mode = stage["control_mode"]
        if mode == "open_loop":
            return self._compile_open_loop(system, stage, scenario)
        raise ValueError("unsupported control mode " + mode)

    def _compile_open_loop(self, system: dict[str, Any], stage: dict[str, Any], scenario: dict[str, Any]) -> CircuitBlueprint:
        profile = system["component_profiles"][stage["component_profile"]]
        electrical = system["electrical"]
        plant = system["plant"]
        control = system["control"]
        solver_cfg = system["solver"]
        vin = float(scenario.get("input_voltage_v", electrical["nominal_input_voltage_v"]))
        base_load = float(scenario.get("base_load_ohm", electrical["base_load_ohm"]))
        end_s = float(scenario["end_time_s"])
        duty_events = [dict(item) for item in scenario.get("duty_events", [])]
        duty_initial = float(scenario["initial_duty"])
        fault_events = [dict(item) for item in scenario.get("fault_events", [])]
        edge_s = float(control["event_edge_s"])
        hold_s = float(control["piecewise_hold_extension_s"])
        duty_matrix = piecewise_points(duty_initial, duty_events, edge_s, end_s, hold_s)
        fault_matrix = piecewise_points(0.0, fault_events, edge_s, end_s, hold_s)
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
            DeviceSpec("C_in", "capacitor", {"Value": plant["input_capacitance_f"], "Vinit": vin}),
            DeviceSpec("GND_cin", "ground"),
            DeviceSpec("S_main", "controlled_switch_threshold", {
                "OnValue": profile["switch_control_on_threshold"],
                "OffValue": profile["switch_control_off_threshold"],
                "Ron": profile["switch_on_resistance_ohm"],
            }),
            DeviceSpec("D_free", "ideal_diode", {"Rd": profile["diode_resistance_ohm"], "Vf": profile["diode_forward_voltage_v"]}),
            DeviceSpec("L_out", "inductor", {"Value": plant["output_inductance_h"], "Iinit": initial_inductor_a}),
            DeviceSpec("R_dcr", "resistor", {"Value": profile["output_inductor_dcr_ohm"]}),
            DeviceSpec("I_probe", "current_probe", {"Gain": control["current_probe_gain"], "SamplingTime": sampling_zero}),
            DeviceSpec("R_cout_esr", "resistor", {"Value": profile["output_capacitor_esr_ohm"]}),
            DeviceSpec("C_out", "capacitor", {"Value": plant["output_capacitance_f"], "Vinit": initial_output_v}),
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
            DeviceSpec("PWL_fault", "piecewise_linear", {"TimeValueMatrix": fault_matrix, "SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_duty", "control_scope", {"SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_gate", "control_scope", {"SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_iL", "control_scope", {"SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_vin", "control_scope", {"SamplingTime": sampling_zero}),
            DeviceSpec("SCOPE_vout", "control_scope", {"SamplingTime": sampling_zero}),
        ]
        if scenario.get("fault_inductance_h") is not None:
            devices.append(DeviceSpec("L_fault", "inductor", {"Value": scenario["fault_inductance_h"], "Iinit": 0.0}))
        nets = [
            NetSpec("input_source_positive", (endpoint("V_in", "P"), endpoint("R_cable", "P"))),
            NetSpec("input_source_return", (endpoint("V_in", "N"), endpoint("GND_in", "G"), endpoint("D_free", "Anode"))),
            NetSpec("cable_series", (endpoint("R_cable", "N"), endpoint("L_cable", "P"))),
            NetSpec("vbus", (endpoint("L_cable", "N"), endpoint("R_cin_esr", "P"), endpoint("S_main", "P"), endpoint("VP_in", "P"))),
            NetSpec("input_capacitor_series_a", (endpoint("R_cin_esr", "N"), endpoint("L_cin_esl", "P"))),
            NetSpec("input_capacitor_series_b", (endpoint("L_cin_esl", "N"), endpoint("C_in", "P"))),
            NetSpec("input_capacitor_return", (endpoint("C_in", "N"), endpoint("GND_cin", "G"))),
            NetSpec("switch_node", (endpoint("S_main", "N"), endpoint("D_free", "Cathode"), endpoint("L_out", "P"))),
            NetSpec("inductor_dcr", (endpoint("L_out", "N"), endpoint("R_dcr", "P"))),
            NetSpec("dcr_probe", (endpoint("R_dcr", "N"), endpoint("I_probe", "P"))),
            NetSpec("vout", (endpoint("I_probe", "N"), endpoint("R_cout_esr", "P"), endpoint("R_base", "P"), endpoint("S_fault", "P"), endpoint("VP_out", "P"))),
            NetSpec("output_capacitor_series", (endpoint("R_cout_esr", "N"), endpoint("C_out", "P"))),
            NetSpec("output_capacitor_return", (endpoint("C_out", "N"), endpoint("GND_cout", "G"))),
            NetSpec("base_load_return", (endpoint("R_base", "N"), endpoint("GND_base", "G"))),
            NetSpec("fault_switch_output", (endpoint("S_fault", "N"), endpoint("R_fault", "P"))),
            NetSpec("duty_command", (endpoint("PWL_duty", "Out"), endpoint("CMP_pwm", "In1"), endpoint("SCOPE_duty", "In"))),
            NetSpec("pwm_carrier", (endpoint("TRI_pwm", "Out"), endpoint("CMP_pwm", "In2"))),
            NetSpec("gate_command", (endpoint("CMP_pwm", "Out"), endpoint("S_main", "In"), endpoint("SCOPE_gate", "In"))),
            NetSpec("fault_command", (endpoint("PWL_fault", "Out"), endpoint("S_fault", "In"))),
            NetSpec("measure_current", (endpoint("I_probe", "Out"), endpoint("SCOPE_iL", "In"))),
            NetSpec("measure_vin", (endpoint("VP_in", "Out"), endpoint("SCOPE_vin", "In"))),
            NetSpec("measure_vout", (endpoint("VP_out", "Out"), endpoint("SCOPE_vout", "In"))),
        ]
        if scenario.get("fault_inductance_h") is not None:
            nets.append(NetSpec("fault_resistor_inductor", (endpoint("R_fault", "N"), endpoint("L_fault", "P"))))
            nets.append(NetSpec("fault_return", (endpoint("L_fault", "N"), endpoint("GND_fault", "G"))))
        else:
            nets.append(NetSpec("fault_return", (endpoint("R_fault", "N"), endpoint("GND_fault", "G"))))
        scopes = [
            ScopeSpec("L_out", ("Current",)),
            ScopeSpec("C_out", ("Voltage",)),
            ScopeSpec("R_base", ("Current",)),
            ScopeSpec("R_fault", ("Current",)),
            ScopeSpec("S_main", ("Current", "Voltage", "In")),
            ScopeSpec("D_free", ("Current", "Voltage")),
        ]
        signals = (
            SignalBinding("inductor_current", "L_out - Current", "A"),
            SignalBinding("output_voltage", "C_out - Voltage", "V"),
            SignalBinding("base_load_current", "R_base - Current", "A"),
            SignalBinding("fault_current", "R_fault - Current", "A"),
            SignalBinding("duty", "SCOPE_duty - Value", "1"),
            SignalBinding("gate", "SCOPE_gate - Value", "1"),
            SignalBinding("measured_current", "SCOPE_iL - Value", "A"),
            SignalBinding("input_voltage", "SCOPE_vin - Value", "V"),
            SignalBinding("measured_output_voltage", "SCOPE_vout - Value", "V"),
        )
        solver = dict(solver_cfg)
        solver.update(stage.get("solver", {}))
        solver["end_time_s"] = end_s
        metadata = {
            "system_type": self.type_name,
            "control_mode": "open_loop",
            "stage": stage["id"],
            "scenario": scenario["id"],
            "input_voltage_v": vin,
            "base_load_ohm": base_load,
            "initial_duty": duty_initial,
        }
        return CircuitBlueprint(scenario["id"] + "_" + stage["id"], tuple(devices), tuple(nets), tuple(scopes), signals, solver, metadata)


def plugin() -> BuckOcpSystem:
    return BuckOcpSystem()
