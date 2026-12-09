from __future__ import annotations

from catalog.common import ORIENT_DOWN, ORIENT_HORIZ, ORIENT_LEFT, ShuntColumn
from powersim.ir import CircuitBuilder, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _initial_mode_is_charge(scenario: ScenarioSpec) -> bool:
    if scenario.mode == "charge":
        return True
    if scenario.mode == "bidirectional":
        return float(scenario.params.get("initial_mode_code", 1.0)) < (1.0 + 2.0) * 0.5
    return False


def _bus_start_voltage(spec: ProjectSpec, scenario: ScenarioSpec) -> float:
    if scenario.initial_bus_voltage_v is not None:
        return float(scenario.initial_bus_voltage_v)
    if scenario.bus_voltage_v is not None:
        return float(scenario.bus_voltage_v)
    return float(spec.electrical.dc_bus.nominal_voltage_v)


def _battery_start_voltage(spec: ProjectSpec, scenario: ScenarioSpec) -> float:
    if scenario.initial_battery_voltage_v is not None:
        return float(scenario.initial_battery_voltage_v)
    if scenario.battery_voltage_v is not None:
        return float(scenario.battery_voltage_v)
    return float(spec.electrical.battery.nominal_voltage_v)


def _inductor_start_current(
    spec: ProjectSpec,
    scenario: ScenarioSpec,
    init_vbus: float,
    init_vbat: float,
) -> float:
    if float(scenario.initial_inductor_current_a) != 0.0:
        return float(scenario.initial_inductor_current_a)
    if not scenario.initialize_from_operating_point or init_vbus <= 0.0 or init_vbat <= 0.0:
        return 0.0
    elec = spec.electrical
    if _initial_mode_is_charge(scenario):
        charge_a = (
            float(scenario.charge_current_limit_a)
            if scenario.charge_current_limit_a is not None
            else float(elec.battery.max_charge_current_a)
        )
        return -charge_a * max(1.0, init_vbat / init_vbus)
    load_ohm = (
        float(scenario.bus_load_ohm)
        if scenario.bus_load_ohm is not None
        else float(elec.nominal_bus_load_ohm)
    )
    return (init_vbus / load_ohm) * max(1.0, init_vbus / init_vbat)


def build_sbb_4switch_lm51770(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
) -> PowerBus:
    profile = spec.component_profiles[stage.component_profile]
    plant_extra = spec.plant.extra
    control_extra = spec.control.extra

    init_vbus = _bus_start_voltage(spec, scenario)
    init_vbat = _battery_start_voltage(spec, scenario)
    init_il = _inductor_start_current(spec, scenario, init_vbus, init_vbat)
    if "init_vcomp_v" in scenario.params:
        init_vcomp = float(scenario.params["init_vcomp_v"])
    elif init_vbus <= 0.0:
        init_vcomp = 0.0
    else:
        init_vcomp = float(control_extra["cv_vref_v"])

    rail_y = 20

    gnd = builder.ground("gnd")
    vbat = builder.power("vbat", style="rail", rail_y=rail_y)
    vin = builder.power("vin", style="rail", rail_y=rail_y)
    sw1 = builder.power("sw1", style="rail", rail_y=rail_y)
    cs_l = builder.power("cs_l", style="rail", rail_y=rail_y)
    sw2 = builder.power("sw2", style="rail", rail_y=rail_y)
    vout = builder.power("vout", style="rail", rail_y=rail_y)
    ho1 = builder.power("ho1", style="label")
    lo1 = builder.power("lo1", style="label")
    lo2 = builder.power("lo2", style="label")
    ho2 = builder.power("ho2", style="label")

    builder.add_device("GND", "ground", pins={"G": gnd}, position=(10, 42), section="power")

    builder.add_device(
        "R_ISNS",
        "resistor",
        {"Value": profile.battery_shunt_resistance_ohm},
        pins={"P": vbat, "N": vin},
        position=(28, rail_y),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="power",
    )

    cin_col = ShuntColumn(42, rail_y, drop=4, step_gap=2)
    cin_top = vin
    if float(profile.battery_capacitor_esr_ohm) > 0.0:
        cin_esr = builder.power("cin_esr", style="wire")
        cin_col.place_down(
            builder,
            "R_CIN_ESR",
            "resistor",
            {"Value": profile.battery_capacitor_esr_ohm},
            pins={"P": vin, "N": cin_esr},
            section="power",
        )
        cin_top = cin_esr
    else:
        cin_col.y = rail_y + 6
    cin_col.place_down(
        builder,
        "C_IN",
        "capacitor",
        {"Value": profile.battery_capacitance_f, "Vinit": init_vbat},
        pins={"P": cin_top, "N": gnd},
        section="power",
    )

    switch_params = {
        "OnResistance": profile.extra["vcs_on_resistance_ohm"],
        "OffResistance": profile.extra["vcs_off_resistance_ohm"],
        "Vt": profile.extra["vcs_threshold_v"],
        "Vh": profile.extra["vcs_hysteresis_v"],
    }
    builder.add_device(
        "Q1_HO1",
        "voltage_controlled_switch",
        switch_params,
        pins={"P": vin, "N": sw1, "CP": ho1, "CN": sw1},
        position=(52, rail_y),
        rotation=ORIENT_HORIZ,
        flip_v=True,
        anchor_pin="P",
        section="power",
    )
    builder.add_device(
        "Q2_LO1",
        "voltage_controlled_switch",
        switch_params,
        pins={"P": sw1, "N": gnd, "CP": lo1, "CN": gnd},
        position=(64, rail_y + 6),
        rotation=ORIENT_DOWN,
        flip_v=False,
        anchor_pin="P",
        section="power",
    )
    builder.add_device(
        "R_CS",
        "resistor",
        {"Value": plant_extra["r_cs_ohm"]},
        pins={"P": sw1, "N": cs_l},
        position=(72, rail_y),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="power",
    )

    l_bottom = sw2
    if float(profile.inductor_dcr_ohm) > 0.0:
        l_mid = builder.power("l1_dcr_mid", style="rail", rail_y=rail_y)
        builder.add_device(
            "R_L1_DCR",
            "resistor",
            {"Value": profile.inductor_dcr_ohm},
            pins={"P": l_mid, "N": sw2},
            position=(96, rail_y),
            rotation=ORIENT_HORIZ,
            anchor_pin="P",
            section="power",
        )
        l_bottom = l_mid
        l_x = 84
    else:
        l_x = 90
    builder.add_device(
        "L1",
        "inductor",
        {"Value": profile.inductance_h, "Iinit": init_il},
        pins={"P": cs_l, "N": l_bottom},
        position=(l_x, rail_y),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="power",
    )

    builder.add_device(
        "Q4_LO2",
        "voltage_controlled_switch",
        switch_params,
        pins={"P": sw2, "N": gnd, "CP": lo2, "CN": gnd},
        position=(110, rail_y + 6),
        rotation=ORIENT_DOWN,
        flip_v=True,
        anchor_pin="P",
        section="power",
    )
    builder.add_device(
        "Q3_HO2",
        "voltage_controlled_switch",
        switch_params,
        pins={"P": vout, "N": sw2, "CP": ho2, "CN": sw2},
        position=(118, rail_y),
        rotation=ORIENT_LEFT,
        flip_v=False,
        anchor_pin="N",
        section="power",
    )

    cout_col = ShuntColumn(136, rail_y, drop=4, step_gap=2)
    cout_top = vout
    if float(profile.bus_capacitor_esr_ohm) > 0.0:
        cout_esr = builder.power("cout_esr", style="wire")
        cout_col.place_down(
            builder,
            "R_COUT_ESR",
            "resistor",
            {"Value": profile.bus_capacitor_esr_ohm},
            pins={"P": vout, "N": cout_esr},
            section="power",
        )
        cout_top = cout_esr
    else:
        cout_col.y = rail_y + 6
    cout_col.place_down(
        builder,
        "C_OUT",
        "capacitor",
        {"Value": profile.bus_capacitance_f, "Vinit": init_vbus},
        pins={"P": cout_top, "N": gnd},
        section="power",
    )

    builder.add_scope("L1", ("Current",))
    builder.add_scope("R_ISNS", ("Current",))
    builder.add_scope("C_OUT", ("Voltage",))
    builder.add_scope("C_IN", ("Voltage",))
    builder.add_signal("inductor_current", "L1 - Current", "A")
    builder.add_signal("battery_current", "R_ISNS - Current", "A")
    builder.add_signal("bus_voltage", "C_OUT - Voltage", "V")
    builder.add_signal("battery_voltage", "C_IN - Voltage", "V")

    return PowerBus(
        ports={"vbat": vbat, "vbus": vout},
        nodes={
            "vin": vin,
            "sw1": sw1,
            "cs_l": cs_l,
            "sw2": sw2,
            "vout": vout,
            "ho1": ho1,
            "lo1": lo1,
            "lo2": lo2,
            "ho2": ho2,
        },
        gnd=gnd,
        gate_targets={
            "ho1": ("Q1_HO1", "CP"),
            "lo1": ("Q2_LO1", "CP"),
            "lo2": ("Q4_LO2", "CP"),
            "ho2": ("Q3_HO2", "CP"),
        },
        initial_values={
            "vbus_v": init_vbus,
            "vbat_v": init_vbat,
            "il_a": init_il,
            "vcomp_v": init_vcomp,
        },
        metadata={
            "topology": "sbb_4switch_lm51770",
            "port_orientation": spec.electrical.port_orientation,
            "layout": {
                "rail_y": rail_y,
                "bat_port_x": 22,
                "bus_port_x": 150,
                "hbridge_center_x": 94,
                "ic_x": 80,
                "ic_y": 56,
            },
        },
    )
