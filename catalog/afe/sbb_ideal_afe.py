from __future__ import annotations

from catalog.common import ORIENT_HORIZ
from powersim.ir import CircuitBuilder, GateBus, Net, PowerBus, SenseBus
from powersim.schema import ProjectSpec, StageSpec


def _connect_gate_channel(
    builder: CircuitBuilder,
    gate_key: str,
    raw_cmd: Net,
    power_bus: PowerBus,
    include_dynamics: bool,
    tau_s: float,
    sampling_zero: float,
    x_pos: int,
    y_pos: int,
) -> Net:
    target_dev, target_pin = power_bus.gate_target(gate_key)
    if include_dynamics and tau_s > 0.0:
        filtered = builder.net("gate_" + gate_key + "_filtered", style="auto")
        builder.add_device(
            "GATE_DRV_" + gate_key,
            "first_order_transfer_function",
            {"K": 1.0, "Tau": tau_s, "SamplingTime": sampling_zero},
            pins={"In": raw_cmd, "Out": filtered},
            position=(x_pos, y_pos),
            rotation=ORIENT_HORIZ,
            anchor_pin="In",
            section="afe",
        )
        final_net = filtered
    else:
        final_net = raw_cmd
    builder.connect(final_net, target_dev, target_pin)
    return final_net


def build_sbb_ideal_afe(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    power_bus: PowerBus,
) -> tuple[SenseBus, GateBus]:
    profile = spec.component_profiles[stage.component_profile]
    elec = spec.electrical
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    fsw = float(elec.switching_frequency_hz)
    i_gain = float(control.current_probe_gain)
    v_gain = float(control.voltage_probe_gain)

    layout = power_bus.metadata.get("layout", {})
    rail_y = int(layout.get("rail_y", 20))

    vbus = power_bus.port("vbus")
    vbat = power_bus.port("vbat")
    bus_bridge = power_bus.node("bus_bridge")
    inductor_out = power_bus.node("inductor_out")
    sw2 = power_bus.node("sw2")
    bat_bridge = power_bus.node("bat_bridge")

    raw_il = builder.net("raw_il", style="label")
    raw_ibus = builder.net("raw_ibus", style="label")
    raw_ibat = builder.net("raw_ibat", style="label")
    raw_vbus = builder.net("raw_vbus", style="label")
    raw_vbat = builder.net("raw_vbat", style="label")

    avg_il = builder.net("avg_il", style="auto")
    avg_ibus = builder.net("avg_ibus", style="auto")
    avg_ibat = builder.net("avg_ibat", style="auto")
    avg_vbus = builder.net("avg_vbus", style="auto")
    avg_vbat = builder.net("avg_vbat", style="auto")

    if float(profile.bus_shunt_resistance_ohm) > 0.0:
        shunt_bus_mid = builder.power("shunt_bus_mid", style="rail", rail_y=rail_y)
        builder.add_device(
            "R_shunt_bus",
            "resistor",
            {"Value": profile.bus_shunt_resistance_ohm},
            pins={"P": vbus, "N": shunt_bus_mid},
            position=(36, rail_y),
            rotation=ORIENT_HORIZ,
            anchor_pin="P",
            section="afe",
        )
        bus_probe_p = shunt_bus_mid
    else:
        bus_probe_p = vbus
    builder.add_device(
        "I_probe_bus",
        "current_probe",
        {"Gain": i_gain, "SamplingTime": sampling_zero},
        pins={"P": bus_probe_p, "N": bus_bridge, "Out": raw_ibus},
        position=(46, rail_y),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="afe",
    )

    if float(profile.inductor_shunt_resistance_ohm) > 0.0:
        shunt_l_mid = builder.power("shunt_inductor_mid", style="rail", rail_y=rail_y)
        builder.add_device(
            "R_shunt_L",
            "resistor",
            {"Value": profile.inductor_shunt_resistance_ohm},
            pins={"P": inductor_out, "N": shunt_l_mid},
            position=(106, rail_y),
            rotation=ORIENT_HORIZ,
            anchor_pin="P",
            section="afe",
        )
        l_probe_p = shunt_l_mid
    else:
        l_probe_p = inductor_out
    builder.add_device(
        "I_probe_L",
        "current_probe",
        {"Gain": i_gain, "SamplingTime": sampling_zero},
        pins={"P": l_probe_p, "N": sw2, "Out": raw_il},
        position=(116, rail_y),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="afe",
    )

    if float(profile.battery_shunt_resistance_ohm) > 0.0:
        shunt_bat_mid = builder.power("shunt_bat_mid", style="rail", rail_y=rail_y)
        builder.add_device(
            "R_shunt_bat",
            "resistor",
            {"Value": profile.battery_shunt_resistance_ohm},
            pins={"P": bat_bridge, "N": shunt_bat_mid},
            position=(160, rail_y),
            rotation=ORIENT_HORIZ,
            anchor_pin="P",
            section="afe",
        )
        bat_probe_p = shunt_bat_mid
    else:
        bat_probe_p = bat_bridge
    builder.add_device(
        "I_probe_bat",
        "current_probe",
        {"Gain": i_gain, "SamplingTime": sampling_zero},
        pins={"P": bat_probe_p, "N": vbat, "Out": raw_ibat},
        position=(170, rail_y),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="afe",
    )

    builder.add_device(
        "VP_vbus",
        "voltage_probe",
        {"Gain": v_gain, "SamplingTime": sampling_zero},
        pins={"P": vbus, "Out": raw_vbus},
        position=(36, rail_y - 10),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="afe",
    )
    builder.add_device(
        "VP_vbat",
        "voltage_probe",
        {"Gain": v_gain, "SamplingTime": sampling_zero},
        pins={"P": vbat, "Out": raw_vbat},
        position=(176, rail_y - 10),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="afe",
    )

    init_il = power_bus.initial("il_a")
    init_vbus = power_bus.initial("vbus_v")
    init_vbat = power_bus.initial("vbat_v")

    builder.add_device("AVG_vbus", "average", {"Frequency": fsw, "Initial": init_vbus, "SamplingTime": sampling_zero}, pins={"In": raw_vbus, "Out": avg_vbus}, position=(16, 62), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")
    builder.add_device("AVG_vbat", "average", {"Frequency": fsw, "Initial": init_vbat, "SamplingTime": sampling_zero}, pins={"In": raw_vbat, "Out": avg_vbat}, position=(16, 72), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")
    builder.add_device("AVG_iL", "average", {"Frequency": fsw, "Initial": init_il, "SamplingTime": sampling_zero}, pins={"In": raw_il, "Out": avg_il}, position=(16, 82), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")
    builder.add_device("AVG_ibus", "average", {"Frequency": fsw, "Initial": init_il, "SamplingTime": sampling_zero}, pins={"In": raw_ibus, "Out": avg_ibus}, position=(16, 92), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")
    builder.add_device("AVG_ibat", "average", {"Frequency": fsw, "Initial": init_il, "SamplingTime": sampling_zero}, pins={"In": raw_ibat, "Out": avg_ibat}, position=(16, 102), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")

    duty_buck = builder.net("duty_buck_command", style="label")
    duty_boost = builder.net("duty_boost_command", style="label")
    enable = builder.net("enable_command", style="label")
    mode = builder.net("mode_command", style="label")

    pwm_freq = builder.net("pwm_frequency", style="label")
    pwm_phase = builder.net("pwm_phase_shift", style="label")
    pwm_buck_raw = builder.net("pwm_buck_raw", style="auto")
    pwm_buck_inv = builder.net("pwm_buck_inv", style="auto")
    pwm_boost_raw = builder.net("pwm_boost_raw", style="auto")
    pwm_boost_inv = builder.net("pwm_boost_inv", style="auto")

    buck_hs = builder.net("pwm_buck_hs_en", style="label")
    buck_ls = builder.net("pwm_buck_ls_en", style="label")
    boost_ls = builder.net("pwm_boost_ls_en", style="label")
    boost_hs = builder.net("pwm_boost_hs_en", style="label")

    mode_thresh = builder.net("mode_discharge_threshold", style="wire")
    is_discharge = builder.net("mode_is_discharge", style="auto")
    is_charge = builder.net("mode_is_charge", style="label")

    builder.add_device("K_PWM_FREQ", "constant", {"Value": fsw, "SamplingTime": sampling_zero}, pins={"Out": pwm_freq}, position=(12, 128), rotation=ORIENT_HORIZ, anchor_pin="Out", section="afe")
    builder.add_device("K_PWM_PHASE", "constant", {"Value": control.pwm_carrier_phase_shift, "SamplingTime": sampling_zero}, pins={"Out": pwm_phase}, position=(12, 140), rotation=ORIENT_HORIZ, anchor_pin="Out", section="afe")

    builder.add_device(
        "PWM_buck",
        "controlled_pwm_generator",
        {"SamplingTime": sampling_zero},
        pins={"Frequency": pwm_freq, "PhaseShift": pwm_phase, "DutyCycle": duty_buck, "Out": pwm_buck_raw},
        position=(36, 126),
        rotation=ORIENT_HORIZ,
        anchor_pin="Frequency",
        section="afe",
    )
    builder.add_device(
        "PWM_boost",
        "controlled_pwm_generator",
        {"SamplingTime": sampling_zero},
        pins={"Frequency": pwm_freq, "PhaseShift": pwm_phase, "DutyCycle": duty_boost, "Out": pwm_boost_raw},
        position=(36, 144),
        rotation=ORIENT_HORIZ,
        anchor_pin="Frequency",
        section="afe",
    )
    builder.add_device("NOT_pwm_buck", "not_gate", {"SamplingTime": sampling_zero}, pins={"In": pwm_buck_raw, "Out": pwm_buck_inv}, position=(56, 134), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")
    builder.add_device("NOT_pwm_boost", "not_gate", {"SamplingTime": sampling_zero}, pins={"In": pwm_boost_raw, "Out": pwm_boost_inv}, position=(56, 152), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")

    builder.add_device("AND_buck_hs", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_buck_raw, "In2": enable, "Out": buck_hs}, position=(78, 126), rotation=ORIENT_HORIZ, anchor_pin="In1", section="afe")
    builder.add_device("AND_buck_ls", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_buck_inv, "In2": enable, "Out": buck_ls}, position=(78, 136), rotation=ORIENT_HORIZ, anchor_pin="In1", section="afe")
    builder.add_device("AND_boost_ls", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_boost_raw, "In2": enable, "Out": boost_ls}, position=(78, 146), rotation=ORIENT_HORIZ, anchor_pin="In1", section="afe")
    builder.add_device("AND_boost_hs", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_boost_inv, "In2": enable, "Out": boost_hs}, position=(78, 156), rotation=ORIENT_HORIZ, anchor_pin="In1", section="afe")

    discharge_threshold = (1.0 + 2.0) * 0.5
    builder.add_device("K_MODE_THRESH", "constant", {"Value": discharge_threshold, "SamplingTime": sampling_zero}, pins={"Out": mode_thresh}, position=(20, 168), rotation=ORIENT_HORIZ, anchor_pin="Out", section="afe")
    builder.add_device("CMP_discharge", "comparator", {"SamplingTime": sampling_zero}, pins={"In1": mode, "In2": mode_thresh, "Out": is_discharge}, position=(36, 166), rotation=ORIENT_HORIZ, anchor_pin="In1", section="afe")
    builder.add_device("NOT_discharge", "not_gate", {"SamplingTime": sampling_zero}, pins={"In": is_discharge, "Out": is_charge}, position=(56, 167), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")

    gate_routes = (
        ("ho1", buck_hs, boost_hs, 126),
        ("lo1", buck_ls, boost_ls, 142),
        ("lo2", boost_ls, buck_ls, 158),
        ("ho2", boost_hs, buck_hs, 174),
    )
    include_dyn = bool(profile.include_gate_drive_dynamics)
    tau_s = float(profile.gate_drive_time_constant_s)

    for gate_key, chg_sig, dis_sig, y_pos in gate_routes:
        chg_part = builder.net("gate_" + gate_key + "_chg", style="wire")
        dis_part = builder.net("gate_" + gate_key + "_dis", style="wire")
        raw_gate = builder.net("gate_" + gate_key + "_raw", style="auto")
        builder.add_device("AND_" + gate_key + "_chg", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": is_charge, "In2": chg_sig, "Out": chg_part}, position=(122, y_pos), rotation=ORIENT_HORIZ, anchor_pin="In1", section="afe")
        builder.add_device("AND_" + gate_key + "_dis", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": is_discharge, "In2": dis_sig, "Out": dis_part}, position=(122, y_pos + 7), rotation=ORIENT_HORIZ, anchor_pin="In1", section="afe")
        builder.add_device("OR_" + gate_key, "or_gate", {"SamplingTime": sampling_zero}, pins={"In1": chg_part, "In2": dis_part, "Out": raw_gate}, position=(140, y_pos + 3), rotation=ORIENT_HORIZ, anchor_pin="In1", section="afe")
        final_net = _connect_gate_channel(builder, gate_key, raw_gate, power_bus, include_dyn, tau_s, sampling_zero, 156, y_pos + 4)
        scope_x = 172 if (include_dyn and tau_s > 0.0) else 158
        scope_key = "SCOPE_gate_" + gate_key
        builder.add_device(scope_key, "control_scope", {"SamplingTime": sampling_zero}, pins={"In": final_net}, position=(scope_x, y_pos + 4), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")
        builder.add_signal("gate_" + gate_key, scope_key + " - Value", "1")

    if stage.include_stress_signals:
        builder.add_device("SCOPE_raw_iL", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": raw_il}, position=(16, 178), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")
        builder.add_device("SCOPE_raw_ibus", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": raw_ibus}, position=(36, 178), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")
        builder.add_device("SCOPE_raw_ibat", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": raw_ibat}, position=(56, 178), rotation=ORIENT_HORIZ, anchor_pin="In", section="afe")
        builder.add_signal("raw_inductor_current", "SCOPE_raw_iL - Value", "A")
        builder.add_signal("raw_bus_current", "SCOPE_raw_ibus - Value", "A")
        builder.add_signal("raw_battery_current", "SCOPE_raw_ibat - Value", "A")

    return (
        SenseBus(
            nets={
                "raw_il": raw_il,
                "raw_ibus": raw_ibus,
                "raw_ibat": raw_ibat,
                "raw_vbus": raw_vbus,
                "raw_vbat": raw_vbat,
                "avg_il": avg_il,
                "avg_ibus": avg_ibus,
                "avg_ibat": avg_ibat,
                "avg_vbus": avg_vbus,
                "avg_vbat": avg_vbat,
            }
        ),
        GateBus(
            channels={
                "duty_buck": duty_buck,
                "duty_boost": duty_boost,
                "enable": enable,
                "mode": mode,
            }
        ),
    )
