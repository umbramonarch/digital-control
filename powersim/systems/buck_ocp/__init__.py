from __future__ import annotations

from typing import Any

from powersim.core.blueprint import CircuitBlueprint, SignalBinding
from powersim.systems.buck_ocp.mil_control import closed_loop_control
from powersim.systems.buck_ocp.open_loop import open_loop_control
from powersim.systems.buck_ocp.power_stage import power_stage


class BuckOcpSystem:
    type_name = "buck_ocp"

    def compile(self, system: dict[str, Any], stage: dict[str, Any], scenario: dict[str, Any]) -> CircuitBlueprint:
        end_s = float(scenario["end_time_s"])
        power_devices, power_nets, power_scopes, values = power_stage(system, stage, scenario)
        mode = stage["control_mode"]
        if mode == "open_loop":
            control_devices, control_nets, control_signals = open_loop_control(system, scenario, end_s)
        elif mode == "mil_closed_loop":
            control_devices, control_nets, control_signals = closed_loop_control(
                system,
                system["component_profiles"][stage["component_profile"]],
                values,
                stage.get("include_stress_signals", False),
            )
        else:
            raise ValueError("unsupported control mode " + mode)
        solver = dict(system["solver"])
        solver.update(stage.get("solver", {}))
        solver.update(scenario.get("solver", {}))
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
        return CircuitBlueprint(
            scenario["id"] + "_" + stage["id"],
            tuple(power_devices + control_devices),
            tuple(power_nets + control_nets),
            tuple(power_scopes),
            signals,
            solver,
            metadata,
        )


def plugin() -> BuckOcpSystem:
    return BuckOcpSystem()
