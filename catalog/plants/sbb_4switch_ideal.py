from __future__ import annotations

from powersim.ir import CircuitBuilder, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _safe_boost_complement(duty_boost: float, floor_val: float) -> float:
    complement = 1.0 - float(duty_boost)
    if complement < floor_val:
        return floor_val
    return complement


def build_sbb_4switch_ideal(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
) -> PowerBus:
    profile = spec.component_profiles[stage.component_profile]
    elec = spec.electrical
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    v_gain = float(control.voltage_probe_gain)
    tol = float(control.duty_saturation_tolerance)

    vbus_nom = (
        float(scenario.bus_voltage_v)
        if scenario.bus_voltage_v is not None
        else float(elec.dc_bus.nominal_voltage_v)
    )
    vbat_nom = (
        float(scenario.battery_voltage_v)
        if scenario.battery_voltage_v is not None
        else float(elec.battery.nominal_voltage_v)
    )
    d_buck = float(scenario.initial_duty_buck)
    d_boost = float(scenario.initial_duty_boost)
    boost_comp = _safe_boost_complement(d_boost, tol)

    if scenario.initial_bus_voltage_v is not None:
        init_vbus = float(scenario.initial_bus_voltage_v)
    elif scenario.initialize_from_operating_point and scenario.mode == "discharge":
        init_vbus = vbat_nom * d_buck / boost_comp
    else:
        init_vbus = vbus_nom

    if scenario.initial_battery_voltage_v is not None:
        init_vbat = float(scenario.initial_battery_voltage_v)
    elif scenario.initialize_from_operating_point and scenario.mode == "charge" and scenario.battery_load_ohm is not None:
        init_vbat = vbus_nom * d_buck / boost_comp
    else:
        init_vbat = vbat_nom

    init_il = float(scenario.initial_inductor_current_a)
    if scenario.initialize_from_operating_point and init_il == 0.0:
        if scenario.mode == "discharge":
            r_bus = (
                float(scenario.bus_load_ohm)
                if scenario.bus_load_ohm is not None
                else float(elec.nominal_bus_load_ohm)
            )
            init_il = -(init_vbus / r_bus) / boost_comp
        elif scenario.mode == "charge" and scenario.battery_load_ohm is not None:
            r_bat = float(scenario.battery_load_ohm)
            init_il = (init_vbat / r_bat) / boost_comp

    vbus = builder.power("vbus")
    bus_bridge = builder.power("bus_bridge")
    sw1 = builder.power("sw1")
    inductor_out = builder.power("inductor_out")
    sw2 = builder.power("sw2")
    bat_bridge = builder.power("bat_bridge")
    vbat = builder.power("vbat")
    gnd = builder.ground("power_gnd")

    has_cbus_esr = float(profile.bus_capacitor_esr_ohm) > 0.0
    has_cbus_esl = float(profile.bus_capacitor_esl_h) > 0.0
    cbus_ret = builder.ground("bus_cap_return")
    cbus_top = bus_bridge
    if has_cbus_esr:
        cbus_esr_n = builder.power("bus_cap_esr")
        builder.add_device(
            "R_cbus_esr",
            "resistor",
            {"Value": profile.bus_capacitor_esr_ohm},
            pins={"P": cbus_top, "N": cbus_esr_n},
            position=(44, 34),
            section="power",
        )
        cbus_top = cbus_esr_n
    if has_cbus_esl:
        cbus_esl_n = builder.power("bus_cap_esl")
        builder.add_device(
            "L_cbus_esl",
            "inductor",
            {"Value": profile.bus_capacitor_esl_h, "Iinit": 0.0},
            pins={"P": cbus_top, "N": cbus_esl_n},
            position=(54, 34),
            section="power",
        )
        cbus_top = cbus_esl_n
    builder.add_device(
        "C_bus",
        "capacitor",
        {"Value": profile.bus_capacitance_f, "Vinit": init_vbus},
        pins={"P": cbus_top, "N": cbus_ret},
        position=(64, 34),
        section="power",
    )
    builder.add_device("GND_cbus", "ground", pins={"G": cbus_ret}, position=(72, 42), section="power")

    sw_params = {
        "OnValue": profile.switch_control_on_threshold,
        "OffValue": profile.switch_control_off_threshold,
        "Ron": profile.switch_on_resistance_ohm,
    }
    builder.add_device(
        "Q1",
        "controlled_switch_threshold",
        sw_params,
        pins={"P": bus_bridge, "N": sw1},
        position=(84, 16),
        section="power",
    )
    builder.add_device(
        "Q2",
        "controlled_switch_threshold",
        sw_params,
        pins={"P": sw1, "N": gnd},
        position=(96, 48),
        section="power",
    )

    has_dcr = float(profile.inductor_dcr_ohm) > 0.0
    if has_dcr:
        ind_mid = builder.power("inductor_dcr_node")
        builder.add_device(
            "L_main",
            "inductor",
            {"Value": profile.inductance_h, "Iinit": init_il},
            pins={"P": sw1, "N": ind_mid},
            position=(112, 16),
            section="power",
        )
        builder.add_device(
            "R_dcr",
            "resistor",
            {"Value": profile.inductor_dcr_ohm},
            pins={"P": ind_mid, "N": inductor_out},
            position=(126, 16),
            section="power",
        )
    else:
        builder.add_device(
            "L_main",
            "inductor",
            {"Value": profile.inductance_h, "Iinit": init_il},
            pins={"P": sw1, "N": inductor_out},
            position=(118, 16),
            section="power",
        )

    builder.add_device(
        "Q3",
        "controlled_switch_threshold",
        sw_params,
        pins={"P": sw2, "N": gnd},
        position=(164, 48),
        section="power",
    )
    builder.add_device(
        "Q4",
        "controlled_switch_threshold",
        sw_params,
        pins={"P": bat_bridge, "N": sw2},
        position=(176, 16),
        section="power",
    )
    builder.add_device("GND_power", "ground", pins={"G": gnd}, position=(130, 62), section="power")

    has_cbat_esr = float(profile.battery_capacitor_esr_ohm) > 0.0
    has_cbat_esl = float(profile.battery_capacitor_esl_h) > 0.0
    cbat_ret = builder.ground("bat_cap_return")
    cbat_top = bat_bridge
    if has_cbat_esr:
        cbat_esr_n = builder.power("bat_cap_esr")
        builder.add_device(
            "R_cbat_esr",
            "resistor",
            {"Value": profile.battery_capacitor_esr_ohm},
            pins={"P": cbat_top, "N": cbat_esr_n},
            position=(194, 34),
            section="power",
        )
        cbat_top = cbat_esr_n
    if has_cbat_esl:
        cbat_esl_n = builder.power("bat_cap_esl")
        builder.add_device(
            "L_cbat_esl",
            "inductor",
            {"Value": profile.battery_capacitor_esl_h, "Iinit": 0.0},
            pins={"P": cbat_top, "N": cbat_esl_n},
            position=(204, 34),
            section="power",
        )
        cbat_top = cbat_esl_n
    builder.add_device(
        "C_bat",
        "capacitor",
        {"Value": profile.battery_capacitance_f, "Vinit": init_vbat},
        pins={"P": cbat_top, "N": cbat_ret},
        position=(214, 34),
        section="power",
    )
    builder.add_device("GND_cbat", "ground", pins={"G": cbat_ret}, position=(222, 42), section="power")

    builder.add_scope("L_main", ("Current",))
    builder.add_scope("C_bus", ("Voltage",))
    builder.add_scope("C_bat", ("Voltage",))
    builder.add_signal("inductor_current", "L_main - Current", "A")
    builder.add_signal("bus_voltage", "C_bus - Voltage", "V")
    builder.add_signal("battery_voltage", "C_bat - Voltage", "V")

    if stage.include_power_diagnostics:
        builder.add_scope("C_bus", ("Current",))
        builder.add_scope("C_bat", ("Current",))
        builder.add_signal("bus_capacitor_current", "C_bus - Current", "A")
        builder.add_signal("battery_capacitor_current", "C_bat - Current", "A")

    if stage.include_stress_signals:
        sw1_meas = builder.net("sw1_voltage_meas")
        sw2_meas = builder.net("sw2_voltage_meas")
        builder.add_device("VP_sw1", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": sw1, "Out": sw1_meas}, position=(96, 72), section="power")
        builder.add_device("SCOPE_sw1", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw1_meas}, position=(108, 72), section="power")
        builder.add_device("VP_sw2", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": sw2, "Out": sw2_meas}, position=(164, 72), section="power")
        builder.add_device("SCOPE_sw2", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw2_meas}, position=(176, 72), section="power")
        builder.add_signal("sw1_voltage", "SCOPE_sw1 - Value", "V")
        builder.add_signal("sw2_voltage", "SCOPE_sw2 - Value", "V")
        for key, prefix in (("Q1", "q1"), ("Q2", "q2"), ("Q3", "q3"), ("Q4", "q4")):
            builder.add_scope(key, ("Current", "Voltage"))
            builder.add_signal(prefix + "_current", key + " - Current", "A")
            builder.add_signal(prefix + "_voltage", key + " - Voltage", "V")

    return PowerBus(
        ports={"vbus": vbus, "vbat": vbat},
        nodes={
            "bus_bridge": bus_bridge,
            "sw1": sw1,
            "inductor_out": inductor_out,
            "sw2": sw2,
            "bat_bridge": bat_bridge,
        },
        gnd=gnd,
        gate_targets={
            "ho1": ("Q1", "In"),
            "lo1": ("Q2", "In"),
            "lo2": ("Q3", "In"),
            "ho2": ("Q4", "In"),
        },
        initial_values={
            "vbus_v": init_vbus,
            "vbat_v": init_vbat,
            "il_a": init_il,
        },
        metadata={
            "topology": "sbb_4switch_ideal",
            "port_orientation": elec.port_orientation,
        },
    )
