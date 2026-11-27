from __future__ import annotations

from typing import Any

from powersim.core.blueprint import DeviceSpec, NetSpec, SignalBinding, endpoint
from powersim.systems.buck_ocp.power_stage import piecewise_points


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
        DeviceSpec("K_PWM_FREQ", "constant", {"Value": electrical["switching_frequency_hz"], "SamplingTime": sampling_zero}, position=(40, 108)),
        DeviceSpec("PWL_duty", "piecewise_linear", {"TimeValueMatrix": duty_matrix, "SamplingTime": sampling_zero}, position=(40, 118)),
        DeviceSpec("K_PWM_PHASE", "constant", {"Value": control["pwm_carrier_phase_shift"], "SamplingTime": sampling_zero}, position=(40, 128)),
        DeviceSpec("PWM_gen", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, position=(62, 116)),
        DeviceSpec("SCOPE_duty", "control_scope", {"SamplingTime": sampling_zero}, position=(62, 108)),
        DeviceSpec("SCOPE_gate", "control_scope", {"SamplingTime": sampling_zero}, position=(84, 116)),
        DeviceSpec("SCOPE_iL", "control_scope", {"SamplingTime": sampling_zero}, position=(124, 108)),
        DeviceSpec("SCOPE_vin", "control_scope", {"SamplingTime": sampling_zero}, position=(124, 118)),
        DeviceSpec("SCOPE_vout", "control_scope", {"SamplingTime": sampling_zero}, position=(124, 128)),
    ]
    nets = [
        NetSpec("pwm_frequency", (endpoint("K_PWM_FREQ", "Out"), endpoint("PWM_gen", "Frequency"))),
        NetSpec("duty_command", (endpoint("PWL_duty", "Out"), endpoint("PWM_gen", "DutyCycle"), endpoint("SCOPE_duty", "In"))),
        NetSpec("pwm_phase_shift", (endpoint("K_PWM_PHASE", "Out"), endpoint("PWM_gen", "PhaseShift"))),
        NetSpec("gate_command", (endpoint("PWM_gen", "Out"), endpoint("S_main", "In"), endpoint("SCOPE_gate", "In"))),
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
