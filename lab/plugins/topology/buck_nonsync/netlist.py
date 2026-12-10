from typing import Any
from lab.core.schema import ComponentProfile, SpecModel
from lab.core.simba import DevicePlacement, NetlistSpec, SignalBinding, WireConnection


def build_buck_netlist(
    spec: SpecModel,
    profile: ComponentProfile,
    vin_v: float,
    load_ohm: float,
    duty: float,
    temp_c: float,
    end_time_s: float,
    control_mode: str = "open_loop",
    firmware_code: str = "",
    fault_events: list[tuple[float, float]] | None = None,
    ac_sweep_cfg: dict[str, Any] | None = None,
    name: str = "buck_ocp",
) -> NetlistSpec:
    temps = spec.thermal.temperatures_c
    t_low = temps[0]
    t_high = temps[-1]
    r_dcr = profile.l_dcr_25c_ohm * (1.0 + profile.l_tempco_per_k * (temp_c - t_low))
    r_on = _interp(profile.rds_on_25c_ohm, profile.rds_on_70c_ohm, temp_c, t_low, t_high)
    v_f = _interp(profile.diode_vf_25c_v, profile.diode_vf_70c_v, temp_c, t_low, t_high)
    r_d = _interp(profile.diode_rd_25c_ohm, profile.diode_rd_70c_ohm, temp_c, t_low, t_high)
    cout_esr = _interp(profile.cout_esr_25c_ohm, profile.cout_esr_70c_ohm, temp_c, t_low, t_high)

    rail_y = 20
    gnd_y = 38
    vout_init = max(0.0, vin_v * duty)
    il_init = vout_init / max(load_ohm, profile.r_shunt_ohm) if control_mode == "open_loop" else 0.0
    if control_mode in ("firmware", "ac_sweep"):
        vout_init = 0.0
        il_init = 0.0

    devices: list[DevicePlacement] = [
        DevicePlacement("V_in", "DC Voltage Source", 8, 24, parameters={"Voltage": vin_v}),
        DevicePlacement("GND", "Ground", 9, gnd_y),
        DevicePlacement("R_cable", "Resistor", 16, rail_y - 1, parameters={"Value": profile.cable_r_ohm}),
        DevicePlacement("L_cable", "Inductor", 24, rail_y - 1, parameters={"Value": profile.cable_l_h, "Iinit": il_init}),
        DevicePlacement("R_cin_esr", "Resistor", 31, 24, rotation=90, parameters={"Value": profile.cin_esr_ohm}),
        DevicePlacement("C_in", "Capacitor", 31, 32, rotation=90, parameters={"Value": profile.cin_f, "Vinit": vin_v}),
        DevicePlacement(
            "Q_main",
            "Ideal MOSFET with Diode",
            44,
            17,
            rotation=270,
            parameters={"Ron": r_on, "Rdon": r_d, "Vdf": v_f},
            scopes=("Current", "Voltage"),
        ),
        DevicePlacement(
            "D_free",
            "Ideal Diode",
            51,
            24,
            rotation=270,
            parameters={"Vf": v_f, "Rd": r_d},
            scopes=("Current",),
        ),
        DevicePlacement(
            "L_out",
            "Inductor",
            58,
            rail_y - 1,
            parameters={"Value": profile.l_out_h, "Iinit": il_init},
            scopes=("Current",),
        ),
        DevicePlacement("R_dcr", "Resistor", 66, rail_y - 1, parameters={"Value": r_dcr}),
        DevicePlacement("R_shunt", "Resistor", 74, rail_y - 1, parameters={"Value": profile.r_shunt_ohm}),
        DevicePlacement("R_cout_esr", "Resistor", 83, 24, rotation=90, parameters={"Value": cout_esr}),
        DevicePlacement(
            "C_out",
            "Capacitor",
            83,
            32,
            rotation=90,
            parameters={"Value": profile.cout_f, "Vinit": vout_init},
            scopes=("Voltage", "Current"),
        ),
        DevicePlacement("R_load", "Resistor", 93, 28, rotation=90, parameters={"Value": load_ohm}, scopes=("Current",)),
        DevicePlacement("VP_vsw", "Voltage Probe", 56, 12, parameters={"SamplingTime": 0.0}),
        DevicePlacement("SCOPE_vsw", "Control Scope", 64, 12, parameters={"SamplingTime": 0.0}, scopes=("Value",)),
        DevicePlacement("VP_vout", "Voltage Probe", 88, 12, parameters={"SamplingTime": 0.0}),
        DevicePlacement("SCOPE_vout", "Control Scope", 96, 12, parameters={"SamplingTime": 0.0}, scopes=("Value",)),
    ]

    wires: list[WireConnection] = [
        WireConnection([("V_in", "P"), (10, rail_y), ("R_cable", "P")]),
        WireConnection([("R_cable", "N"), ("L_cable", "P")]),
        WireConnection([("L_cable", "N"), (34, rail_y), ("Q_main", "Drain")]),
        WireConnection([(34, rail_y), ("R_cin_esr", "P")]),
        WireConnection([("R_cin_esr", "N"), ("C_in", "P")]),
        WireConnection([("Q_main", "Source"), (54, rail_y), ("L_out", "P")]),
        WireConnection([(54, rail_y), ("D_free", "Cathode")]),
        WireConnection([(54, rail_y), (54, 13), ("VP_vsw", "P")]),
        WireConnection([("VP_vsw", "Out"), ("SCOPE_vsw", "In")]),
        WireConnection([("L_out", "N"), ("R_dcr", "P")]),
        WireConnection([("R_dcr", "N"), ("R_shunt", "P")]),
        WireConnection([("R_shunt", "N"), (86, rail_y), (96, rail_y), ("R_load", "P")]),
        WireConnection([(86, rail_y), ("R_cout_esr", "P")]),
        WireConnection([("R_cout_esr", "N"), ("C_out", "P")]),
        WireConnection([(86, rail_y), (86, 13), ("VP_vout", "P")]),
        WireConnection([("VP_vout", "Out"), ("SCOPE_vout", "In")]),
        WireConnection([("V_in", "N"), (10, gnd_y), ("GND", "G")]),
        WireConnection([(10, gnd_y), (34, gnd_y), (54, gnd_y), (86, gnd_y), (96, gnd_y)]),
        WireConnection([("C_in", "N"), (34, gnd_y)]),
        WireConnection([("D_free", "Anode"), (54, gnd_y)]),
        WireConnection([("C_out", "N"), (86, gnd_y)]),
        WireConnection([("R_load", "N"), (96, gnd_y)]),
    ]

    ctrl_y = 48
    devices.extend([
        DevicePlacement("C_fsw", "Constant", 24, ctrl_y - 5, parameters={"Value": spec.power_stage.fsw_hz}),
        DevicePlacement("C_phi", "Constant", 24, ctrl_y + 7, parameters={"Value": 0.0}),
        DevicePlacement(
            "PWM",
            "Controlled PWM Generator",
            36,
            ctrl_y,
            parameters={"MinimalFrequency": spec.power_stage.fsw_hz, "SamplingTime": 0.0},
            scopes=("Out", "Duty Cycle"),
        ),
    ])
    wires.extend([
        WireConnection([("C_fsw", "Out"), (32, ctrl_y - 3), (32, ctrl_y + 1), ("PWM", "Frequency")]),
        WireConnection([("C_phi", "Out"), (32, ctrl_y + 9), (32, ctrl_y + 5), ("PWM", "PhaseShift")]),
    ])

    if profile.gate_rise_s > 0.0:
        devices.append(
            DevicePlacement(
                "GATE_DRV",
                "First-Order Transfer Function",
                46,
                30,
                parameters={"K": 1.0, "Tau": profile.gate_rise_s, "SamplingTime": 0.0},
            )
        )
        wires.extend([
            WireConnection([("PWM", "Out"), (45, ctrl_y + 3), (45, 32), ("GATE_DRV", "In")]),
            WireConnection([("GATE_DRV", "Out"), (52, 32), (52, 24), (46, 24), ("Q_main", "Gate")]),
        ])
    else:
        wires.append(WireConnection([("PWM", "Out"), (46, ctrl_y + 3), ("Q_main", "Gate")]))

    signals: list[SignalBinding] = [
        SignalBinding("i_l", "L_out - Current", "A"),
        SignalBinding("v_out", "SCOPE_vout - Value", "V"),
        SignalBinding("v_sw", "SCOPE_vsw - Value", "V"),
        SignalBinding("i_q", "Q_main - Current", "A"),
        SignalBinding("i_d", "D_free - Current", "A"),
    ]

    if control_mode == "ac_sweep" and ac_sweep_cfg is not None:
        devices.extend([
            DevicePlacement("K_DUTY", "Constant", 12, ctrl_y, parameters={"Value": duty, "SamplingTime": 0.0}),
            DevicePlacement("AC_PERT", "AC Sweep Perturbation", 12, ctrl_y + 6, parameters={"SamplingTime": 0.0}),
            DevicePlacement(
                "SUM1",
                "Sum",
                24,
                ctrl_y + 1,
                parameters={"NumberOfInputs": 2, "Gains": "[1 1]", "SamplingTime": 0.0},
            ),
        ])
        wires.extend([
            WireConnection([("K_DUTY", "Out"), (20, ctrl_y + 2), (20, ctrl_y + 2), ("SUM1", "inputs[0]")]),
            WireConnection([("AC_PERT", "Out"), (20, ctrl_y + 8), (20, ctrl_y + 4), ("SUM1", "inputs[1]")]),
            WireConnection([("SUM1", "Out"), ("PWM", "DutyCycle")]),
        ])
    elif control_mode == "open_loop":
        devices.append(DevicePlacement("C_duty", "Constant", 24, ctrl_y + 1, parameters={"Value": duty}))
        devices.append(DevicePlacement("SCOPE_duty", "Control Scope", 44, ctrl_y + 13, parameters={"SamplingTime": 0.0}, scopes=("Value",)))
        wires.append(WireConnection([("C_duty", "Out"), ("PWM", "DutyCycle")]))
        wires.append(WireConnection([("C_duty", "Out"), (30, ctrl_y + 3), (30, ctrl_y + 14), ("SCOPE_duty", "In")]))
        signals.append(SignalBinding("duty", "SCOPE_duty - Value", "-"))

    if fault_events:
        _attach_fault_branch(devices, wires, fault_events, rail_y, gnd_y)

    ts_step = 1.0 / (spec.power_stage.fsw_hz * 100)
    return NetlistSpec(
        name=name,
        devices=devices,
        wires=wires,
        signals=signals,
        end_time_s=end_time_s,
        time_step_s=ts_step,
        fixed_time_step=False,
        ac_sweep=ac_sweep_cfg,
    )


def _attach_fault_branch(
    devices: list[DevicePlacement],
    wires: list[WireConnection],
    fault_events: list[tuple[float, float]],
    rail_y: int,
    gnd_y: int,
) -> None:
    matrix_rows = "; ".join(f"{t:.9g} {v:.9g}" for t, v in fault_events)
    r_fault = min(r for _, r in fault_events if r > 0.0)
    devices.extend([
        DevicePlacement(
            "S_fault",
            "Controlled Switch with Threshold",
            103,
            23,
            rotation=90,
            parameters={"Ron": r_fault, "OnValue": 0.5, "OffValue": 0.5},
        ),
        DevicePlacement(
            "FAULT_CMD",
            "Piecewise Linear",
            114,
            24,
            parameters={"TimeValueMatrix": f"[{matrix_rows}]", "SamplingTime": 0.0},
        ),
    ])
    wires.extend([
        WireConnection([(96, rail_y), (106, rail_y), ("S_fault", "P")]),
        WireConnection([("S_fault", "N"), (106, gnd_y), (96, gnd_y)]),
        WireConnection([("FAULT_CMD", "Out"), (110, 26), (110, 25), ("S_fault", "In")]),
    ])


def _interp(val_low: float, val_high: float, temp_c: float, t_low: float, t_high: float) -> float:
    if t_high <= t_low:
        return val_low
    frac = (temp_c - t_low) / (t_high - t_low)
    return val_low + frac * (val_high - val_low)
