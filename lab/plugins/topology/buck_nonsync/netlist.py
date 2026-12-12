import math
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
    fault_events: list[dict[str, Any]] | None = None,
    ac_sweep_cfg: dict[str, Any] | None = None,
    resolved_params: dict[str, float] | None = None,
    time_step_s: float | None = None,
    name: str = "buck_ocp",
) -> NetlistSpec:
    rp = resolved_params or {}
    temps = spec.thermal.temperatures_c
    t_low = temps[0]
    t_high = temps[-1]
    r_dcr = rp.get("r_dcr_ohm", profile.l_dcr_25c_ohm * (1.0 + profile.l_tempco_per_k * (temp_c - t_low)))
    r_on = rp.get("rds_on_ohm", _interp(profile.rds_on_25c_ohm, profile.rds_on_70c_ohm, temp_c, t_low, t_high))
    v_f = rp.get("vf_v", _interp(profile.diode_vf_25c_v, profile.diode_vf_70c_v, temp_c, t_low, t_high))
    r_d = rp.get("rd_ohm", _interp(profile.diode_rd_25c_ohm, profile.diode_rd_70c_ohm, temp_c, t_low, t_high))
    cout_esr = rp.get("cout_esr_ohm", _interp(profile.cout_esr_25c_ohm, profile.cout_esr_70c_ohm, temp_c, t_low, t_high))
    cin_f = rp.get("cin_f", profile.cin_f)
    cin_esr = rp.get("cin_esr_ohm", profile.cin_esr_ohm)
    l_out_h = rp.get("l_out_h", profile.l_out_h)
    cout_f = rp.get("cout_f", profile.cout_f)
    r_shunt = rp.get("r_shunt_ohm", profile.r_shunt_ohm)
    gate_rise_s = rp.get("gate_rise_s", profile.gate_rise_s)

    rail_y = 20
    gnd_y = 38
    vout_init = max(0.0, vin_v * duty)
    il_init = vout_init / max(load_ohm, r_shunt) if control_mode == "open_loop" else 0.0
    if control_mode in ("firmware", "ac_sweep"):
        vout_init = 0.0
        il_init = 0.0

    devices: list[DevicePlacement] = [
        DevicePlacement("V_in", "DC Voltage Source", 8, 24, parameters={"Voltage": vin_v}),
        DevicePlacement("GND", "Ground", 9, gnd_y),
        DevicePlacement("R_cable", "Resistor", 16, rail_y - 1, parameters={"Value": profile.cable_r_ohm}),
        DevicePlacement("L_cable", "Inductor", 24, rail_y - 1, parameters={"Value": profile.cable_l_h, "Iinit": il_init}),
        DevicePlacement("R_cin_esr", "Resistor", 31, 24, rotation=90, parameters={"Value": cin_esr}),
        DevicePlacement("C_in", "Capacitor", 31, 32, rotation=90, parameters={"Value": cin_f, "Vinit": vin_v}),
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
            parameters={"Value": l_out_h, "Iinit": il_init},
            scopes=("Current",),
        ),
        DevicePlacement("R_dcr", "Resistor", 65, rail_y - 1, parameters={"Value": r_dcr}),
        DevicePlacement("R_shunt", "Resistor", 72, rail_y - 1, parameters={"Value": r_shunt}),
        DevicePlacement("R_cout_esr", "Resistor", 83, 24, rotation=90, parameters={"Value": cout_esr}),
        DevicePlacement(
            "C_out",
            "Capacitor",
            83,
            32,
            rotation=90,
            parameters={"Value": cout_f, "Vinit": vout_init},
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
    phi_deg = spec.control.pwm_carrier_phase_deg if control_mode == "firmware" else 0.0
    is_fw = control_mode == "firmware"
    pwm_off_f = spec.power_stage.fsw_hz / 100
    pwm_min_f = pwm_off_f if is_fw else spec.power_stage.fsw_hz
    c_fsw_val = (spec.power_stage.fsw_hz - pwm_off_f) if is_fw else spec.power_stage.fsw_hz
    c_fsw_x = 10 if is_fw else 24
    c_fsw_y = 44 if is_fw else ctrl_y - 5
    devices.extend([
        DevicePlacement("C_fsw", "Constant", c_fsw_x, c_fsw_y, parameters={"Value": c_fsw_val}),
        DevicePlacement("C_phi", "Constant", 24, ctrl_y + 7, parameters={"Value": phi_deg}),
        DevicePlacement(
            "PWM",
            "Controlled PWM Generator",
            36,
            ctrl_y,
            parameters={
                "MinimalFrequency": pwm_min_f,
                "RiseTime": gate_rise_s,
                "FallTime": gate_rise_s,
                "SamplingTime": 0.0,
            },
            scopes=("Out", "Duty Cycle"),
        ),
    ])
    wires.append(WireConnection([("C_phi", "Out"), (32, ctrl_y + 9), (32, ctrl_y + 5), ("PWM", "PhaseShift")]))
    if is_fw:
        devices.extend([
            DevicePlacement("RX_EN_F", "Control Output Connector Label", 10, 40, parameters={"Name": "sig_en"}),
            DevicePlacement("PROD_F", "Product", 18, 41, parameters={"SamplingTime": 0.0}),
            DevicePlacement("C_FOFF", "Constant", 18, 46, parameters={"Value": pwm_off_f}),
            DevicePlacement(
                "SUM_F",
                "Sum",
                26,
                42,
                parameters={"NumberOfInputs": 2, "Gains": "[1 1]", "SamplingTime": 0.0},
            ),
        ])
        wires.extend([
            WireConnection([("C_fsw", "Out"), ("PROD_F", "In1")]),
            WireConnection([("RX_EN_F", "P"), ("PROD_F", "In2")]),
            WireConnection([("PROD_F", "Out"), ("SUM_F", "inputs[0]")]),
            WireConnection([("C_FOFF", "Out"), ("SUM_F", "inputs[1]")]),
            WireConnection([("SUM_F", "Out"), (32, 43), (32, ctrl_y + 1), ("PWM", "Frequency")]),
        ])
    else:
        wires.append(WireConnection([("C_fsw", "Out"), (32, ctrl_y - 3), (32, ctrl_y + 1), ("PWM", "Frequency")]))

    signals: list[SignalBinding] = [
        SignalBinding("i_l", "L_out - Current", "A"),
        SignalBinding("v_out", "SCOPE_vout - Value", "V"),
        SignalBinding("v_sw", "SCOPE_vsw - Value", "V"),
        SignalBinding("i_q", "Q_main - Current", "A"),
        SignalBinding("i_d", "D_free - Current", "A"),
    ]

    if control_mode == "firmware":
        wires.extend([
            WireConnection([("R_shunt", "N"), ("CP_il", "P")]),
            WireConnection([("CP_il", "N"), (86, rail_y), (96, rail_y), ("R_load", "P")]),
        ])
        _attach_firmware_control(devices, wires, signals, spec, firmware_code)
    else:
        wires.append(WireConnection([("R_shunt", "N"), (86, rail_y), (96, rail_y), ("R_load", "P")]))
        wires.append(WireConnection([("PWM", "Out"), (46, ctrl_y + 3), ("Q_main", "Gate")]))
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
        _attach_fault_branches(devices, wires, fault_events, load_ohm, rail_y, gnd_y)

    divisor = 500 if control_mode == "firmware" else 100
    ts_step = time_step_s if time_step_s is not None else 1.0 / (spec.power_stage.fsw_hz * divisor)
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


def _attach_firmware_control(
    devices: list[DevicePlacement],
    wires: list[WireConnection],
    signals: list[SignalBinding],
    spec: SpecModel,
    firmware_code: str,
) -> None:
    ts = 1.0 / spec.control.control_hz
    tau_aa = 1.0 / (2 * math.pi * spec.control.anti_alias_hz)
    devices.extend([
        DevicePlacement("CP_il", "Current Probe", 79, 19, parameters={"Gain": 1.0, "SamplingTime": 0.0}),
        DevicePlacement("VP_vin", "Voltage Probe", 12, 12, parameters={"SamplingTime": 0.0}),
        DevicePlacement("TX_IL", "Control Input Connector Label", 84, 24, parameters={"Name": "sig_il"}),
        DevicePlacement("TX_VIN", "Control Input Connector Label", 20, 12, parameters={"Name": "sig_vin"}),
        DevicePlacement("TX_VOUT", "Control Input Connector Label", 96, 12, parameters={"Name": "sig_vout"}),
        DevicePlacement("RX_GATE", "Control Output Connector Label", 38, 25, parameters={"Name": "sig_gate"}),
        DevicePlacement("RX_IL", "Control Output Connector Label", 48, 47, parameters={"Name": "sig_il"}),
        DevicePlacement("H_aa", "First-Order Transfer Function", 56, 46, parameters={"K": 1.0, "Tau": tau_aa, "SamplingTime": 0.0}),
        DevicePlacement("RX_VIN", "Control Output Connector Label", 58, 50, parameters={"Name": "sig_vin"}),
        DevicePlacement("RX_VOUT", "Control Output Connector Label", 58, 53, parameters={"Name": "sig_vout"}),
        DevicePlacement(
            "MCU",
            "C Code",
            78,
            44,
            parameters={"NumberOfInputs": 3, "NumberOfOutputs": 6, "SamplingTime": ts, "Code": firmware_code},
        ),
        DevicePlacement("D_comp", "Memory", 98, 46, parameters={"InitialValue": 0.0, "SamplingTime": ts}),
        DevicePlacement("D_en", "Memory", 98, 50, parameters={"InitialValue": 1.0, "SamplingTime": ts}),
        DevicePlacement("TX_DUTY", "Control Input Connector Label", 108, 47, parameters={"Name": "sig_duty"}),
        DevicePlacement("TX_EN", "Control Input Connector Label", 108, 51, parameters={"Name": "sig_en"}),
        DevicePlacement("SCOPE_duty", "Control Scope", 108, 43, parameters={"SamplingTime": ts}, scopes=("Value",)),
        DevicePlacement("SCOPE_enable", "Control Scope", 114, 51, parameters={"SamplingTime": ts}, scopes=("Value",)),
        DevicePlacement("SCOPE_state", "Control Scope", 108, 55, parameters={"SamplingTime": ts}, scopes=("Value",)),
        DevicePlacement("SCOPE_iref", "Control Scope", 108, 59, parameters={"SamplingTime": ts}, scopes=("Value",)),
        DevicePlacement("RX_DUTY", "Control Output Connector Label", 26, 50, parameters={"Name": "sig_duty"}),
        DevicePlacement("RX_EN", "Control Output Connector Label", 42, 60, parameters={"Name": "sig_en"}),
        DevicePlacement("GATE_EN", "Product", 50, 58, parameters={"SamplingTime": 0.0}),
        DevicePlacement("TX_GATE", "Control Input Connector Label", 58, 60, parameters={"Name": "sig_gate"}),
    ])

    wires.extend([
        WireConnection([("V_in", "P"), (10, 20), (10, 12), ("VP_vin", "P")]),
        WireConnection([("CP_il", "Out"), (81, 25), ("TX_IL", "P")]),
        WireConnection([("VP_vin", "Out"), ("TX_VIN", "P")]),
        WireConnection([("VP_vout", "Out"), (94, 13), ("TX_VOUT", "P")]),
        WireConnection([("RX_IL", "P"), ("H_aa", "In")]),
        WireConnection([("H_aa", "Out"), ("MCU", "inputs[0]")]),
        WireConnection([("RX_VIN", "P"), ("MCU", "inputs[1]")]),
        WireConnection([("RX_VOUT", "P"), ("MCU", "inputs[2]")]),
        WireConnection([("MCU", "outputs[0]"), ("D_comp", "In")]),
        WireConnection([("D_comp", "Out"), (104, 48), ("TX_DUTY", "P")]),
        WireConnection([(104, 48), (104, 44), ("SCOPE_duty", "In")]),
        WireConnection([("MCU", "outputs[1]"), (94, 49), (94, 52), ("D_en", "In")]),
        WireConnection([("D_en", "Out"), (104, 52), ("TX_EN", "P")]),
        WireConnection([(104, 52), (104, 54), (112, 54), (112, 52), ("SCOPE_enable", "In")]),
        WireConnection([("MCU", "outputs[2]"), (95, 50), (95, 56), ("SCOPE_state", "In")]),
        WireConnection([("MCU", "outputs[4]"), (93, 52), (93, 60), ("SCOPE_iref", "In")]),
        WireConnection([("RX_DUTY", "P"), ("PWM", "DutyCycle")]),
        WireConnection([("PWM", "Out"), (46, 51), (46, 59), ("GATE_EN", "In1")]),
        WireConnection([("RX_EN", "P"), ("GATE_EN", "In2")]),
        WireConnection([("GATE_EN", "Out"), ("TX_GATE", "P")]),
        WireConnection([("RX_GATE", "P"), (46, 26), ("Q_main", "Gate")]),
    ])

    signals.extend([
        SignalBinding("duty", "SCOPE_duty - Value", "-", uniform_ts_s=ts),
        SignalBinding("enable", "SCOPE_enable - Value", "-", uniform_ts_s=ts),
        SignalBinding("state", "SCOPE_state - Value", "-", uniform_ts_s=ts),
        SignalBinding("iref", "SCOPE_iref - Value", "A", uniform_ts_s=ts),
    ])


def _attach_fault_branches(
    devices: list[DevicePlacement],
    wires: list[WireConnection],
    fault_branches: list[dict[str, Any]],
    load_ohm: float,
    rail_y: int,
    gnd_y: int,
) -> None:
    prev_x = 96
    for idx, br in enumerate(fault_branches):
        sw_name = f"S_{br['name']}"
        pwl_name = f"PWL_{br['name']}"
        r_target = float(br["r_target_ohm"])
        r_branch = (load_ohm * r_target) / (load_ohm - r_target) if 0.0 < r_target < load_ohm else max(r_target, _profile_floor())
        events = list(br["events"])
        matrix_rows = "; ".join(f"{t:.9g} {2.0 if v > 0.5 else 0.0:.9g}" for t, v in events)
        sw_x = 103 + idx * 18
        pin_x = sw_x + 3
        pwl_x = sw_x + 11
        wire_x = sw_x + 9
        devices.extend([
            DevicePlacement(
                sw_name,
                "Controlled Switch with Threshold",
                sw_x,
                23,
                rotation=90,
                parameters={"Ron": r_branch, "OnValue": 1.0, "OffValue": 0.5},
            ),
            DevicePlacement(
                pwl_name,
                "Piecewise Linear",
                pwl_x,
                24,
                parameters={"TimeValueMatrix": f"[{matrix_rows}]", "SamplingTime": 0.0},
            ),
        ])
        wires.extend([
            WireConnection([(prev_x, rail_y), (pin_x, rail_y), (sw_name, "P")]),
            WireConnection([(sw_name, "N"), (pin_x, gnd_y), (prev_x, gnd_y)]),
            WireConnection([(pwl_name, "Out"), (wire_x, 26), (wire_x, 25), (sw_name, "In")]),
        ])
        prev_x = pin_x


def _profile_floor() -> float:
    return 1.0 / (1000 * 1000)


def _interp(val_low: float, val_high: float, temp_c: float, t_low: float, t_high: float) -> float:
    if t_high <= t_low:
        return val_low
    frac = (temp_c - t_low) / (t_high - t_low)
    return val_low + frac * (val_high - val_low)
