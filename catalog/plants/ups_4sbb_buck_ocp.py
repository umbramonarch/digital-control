from __future__ import annotations

from typing import Any

from catalog.common import ORIENT_DOWN, ORIENT_HORIZ, ORIENT_UP, RailCursor, ShuntColumn
from powersim.ir import CircuitBuilder, PowerBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec

_RAIL_Y: int = 30
_STRESS_Y: int = 66
_IC_POS: tuple[int, int] = (46, 86)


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


def _buck_start_voltage(scenario: ScenarioSpec, init_vbus: float) -> float:
    if scenario.initial_buck_output_voltage_v is not None:
        return float(scenario.initial_buck_output_voltage_v)
    if scenario.initialize_from_operating_point and init_vbus > 0.0:
        return init_vbus * float(scenario.initial_buck_duty)
    return 0.0


def _buck_start_current(spec: ProjectSpec, scenario: ScenarioSpec, init_buck_vout: float) -> float:
    if float(scenario.initial_buck_inductor_current_a) != 0.0:
        return float(scenario.initial_buck_inductor_current_a)
    if not scenario.initialize_from_operating_point or init_buck_vout <= 0.0:
        return 0.0
    base_load = (
        float(scenario.base_load_ohm)
        if scenario.base_load_ohm is not None
        else float(spec.electrical.buck_base_load_ohm)
    )
    return init_buck_vout / base_load


def _sbb_inductor_start_current(
    spec: ProjectSpec,
    scenario: ScenarioSpec,
    init_vbus: float,
    init_vbat: float,
    init_buck_i: float,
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
    aux_i = float(spec.protection.aux_power_reserve_w) / init_vbus
    total_bus_i = init_buck_i * float(scenario.initial_buck_duty) + aux_i
    return total_bus_i * max(1.0, init_vbus / init_vbat)


def _is_dynamic_temp(scenario: ScenarioSpec) -> bool:
    return bool(
        getattr(scenario, "enable_dynamic_temperature", False)
        or scenario.params.get("enable_dynamic_temperature", False)
    )


def _resolve_battery_internal_resistance(
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    profile: Any,
) -> float:
    if scenario.battery_internal_resistance_ohm is not None:
        return float(scenario.battery_internal_resistance_ohm)
    if scenario.mode == "bidirectional":
        if stage.component_profile == "ideal_numeric":
            return float(spec.control.extra["s10_r_bat_ohm"])
        return float(profile.battery_internal_resistance_ohm)
    if scenario.mode == "charge" and scenario.params.get("battery_cap_test_f") is not None:
        return float(spec.control.extra["s07_r_bat_ohm"])
    return float(profile.battery_internal_resistance_ohm)


def _add_merged_vbus_bank(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    profile: Any,
    vbus: Any,
    gnd: Any,
    init_vbus: float,
    x_start: int,
    rail_y: int,
    thermal_nets: dict[str, Any] | None = None,
    esr_center_scale: float = 1.0,
) -> int:
    x_cur = int(x_start)
    col_cout = (
        ShuntColumn(x_cur, rail_y, drop=2, step_gap=1)
        if thermal_nets is not None
        else ShuntColumn(x_cur, rail_y)
    )
    cout_top = vbus
    if float(profile.bus_capacitor_esr_ohm) > 0.0:
        cout_esr = builder.power("cout_esr")
        col_cout.place_down(
            builder,
            "R_COUT_ESR",
            "resistor",
            {"Value": float(profile.bus_capacitor_esr_ohm) * float(esr_center_scale)},
            pins={"P": vbus, "N": cout_esr},
        )
        cout_top = cout_esr
    if thermal_nets is not None:
        ctrl = spec.control
        cout_th_ip = builder.power("cout_th_ip")
        cout_th_v = builder.power("cout_th_v")
        col_cout.place_down(
            builder,
            "IP_CBUS_TH",
            "current_probe",
            {"Gain": float(ctrl.current_probe_gain), "SamplingTime": float(ctrl.continuous_sampling_time)},
            pins={"P": cout_top, "N": cout_th_ip, "Out": thermal_nets["i_cbus"]},
            height=4,
            rotation=ORIENT_DOWN,
        )
        col_cout.place_down(
            builder,
            "V_TH_CBUS_ESR",
            "controlled_voltage_source",
            {},
            pins={"P": cout_th_ip, "N": cout_th_v, "In": thermal_nets["dv_cbus_esr"]},
            height=8,
            rotation=ORIENT_HORIZ,
        )
        cout_top = cout_th_v
    col_cout.place_down(
        builder,
        "C_OUT",
        "capacitor",
        {"Value": profile.bus_capacitance_f, "Vinit": init_vbus},
        pins={"P": cout_top, "N": gnd},
    )
    x_cur += 12 if thermal_nets is not None else 10
    if float(profile.bus_damper_capacitance_f) > 0.0 and float(profile.bus_damper_resistance_ohm) > 0.0:
        col_damp = ShuntColumn(x_cur, rail_y)
        damp_mid = builder.power("vbus_damp_mid")
        col_damp.place_down(
            builder,
            "R_BUS_DAMP",
            "resistor",
            {"Value": profile.bus_damper_resistance_ohm},
            pins={"P": vbus, "N": damp_mid},
        )
        col_damp.place_down(
            builder,
            "C_BUS_DAMP",
            "capacitor",
            {"Value": profile.bus_damper_capacitance_f, "Vinit": init_vbus},
            pins={"P": damp_mid, "N": gnd},
        )
        x_cur += 10
    vbus_nom = float(spec.electrical.dc_bus.nominal_voltage_v)
    aux_w = float(spec.protection.aux_power_reserve_w)
    r_aux = (vbus_nom * vbus_nom / aux_w) if aux_w > 0.0 else float(spec.electrical.inactive_branch_resistance_ohm)
    col_aux = ShuntColumn(x_cur, rail_y)
    col_aux.place_down(
        builder,
        "R_AUX",
        "resistor",
        {"Value": r_aux},
        pins={"P": vbus, "N": gnd},
    )
    return x_cur + 12


def _add_buck_ocp_stage(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    profile: Any,
    vbus: Any,
    gnd: Any,
    init_vbus: float,
    init_buck_vout: float,
    init_buck_i: float,
    x_start: int,
    rail_y: int,
    thermal_nets: dict[str, Any] | None = None,
    esr_center_scale: float = 1.0,
) -> tuple[Any, Any, Any, tuple[str, str], dict[str, int]]:
    ctrl = spec.control
    sampling_zero = float(ctrl.continuous_sampling_time)
    v_gain = float(ctrl.voltage_probe_gain)
    i_gain = float(ctrl.current_probe_gain)
    base_load = (
        float(scenario.base_load_ohm)
        if scenario.base_load_ohm is not None
        else float(spec.electrical.buck_base_load_ohm)
    )
    sw_ocp = builder.power("buck_switch_node", rail_y=rail_y)
    buck_ind_dcr = builder.power("buck_ind_dcr")
    buck_ind_out = builder.power("buck_inductor_out")
    buck_vout = builder.power("buck_vout", rail_y=rail_y)
    diode_series = builder.power("buck_diode_series") if float(profile.diode_series_inductance_h) > 0.0 else sw_ocp

    rail = RailCursor(x_start, rail_y, series_gap=4)
    has_snub = bool(profile.include_snubbers) and float(profile.snubber_capacitance_f) > 0.0

    if bool(profile.use_detailed_semiconductors):
        duty_init = float(scenario.initial_buck_duty)
        vgs_init = float(profile.gate_drive_high_voltage_v) if duty_init >= 0.5 else 0.0
        vds_init = (init_buck_i * float(profile.buck_switch_on_resistance_ohm)) if duty_init >= 0.5 else (init_vbus - init_buck_vout)
        if stage.include_stress_signals:
            mos_drain = builder.power("buck_mosfet_drain")
            sw_curr_meas = builder.net("buck_switch_current_meas")
            ip_x = rail.x
            rail.place_series(
                builder,
                "IP_switch",
                "current_probe",
                {"Gain": i_gain, "SamplingTime": sampling_zero},
                pins={"P": vbus, "N": mos_drain, "Out": sw_curr_meas},
                width=4,
            )
            builder.add_device(
                "SCOPE_switch_current",
                "control_scope",
                {"SamplingTime": sampling_zero},
                pins={"In": sw_curr_meas},
                position=(ip_x - 6, rail_y + 8),
                anchor_pin="In",
                section="power",
            )
        else:
            mos_drain = vbus

        mos_gate = builder.power("buck_mosfet_gate")
        gate_drv_pos = builder.power("buck_gate_driver_output")
        gate_cmd_v = builder.net("buck_gate_drive_v_cmd")
        smain_x = rail.x + 2
        rail.x = smain_x
        rail.place_series(
            builder,
            "S_main",
            "detailed_mosfet_datasheet",
            {
                "Rg": profile.mosfet_internal_gate_resistance_ohm,
                "VdsIdMatrix": profile.mosfet_vds_id_matrix,
                "VdsIdMatrix_Vgs": profile.mosfet_vds_id_matrix_vgs_v,
                "VgsIdMatrix": profile.mosfet_vgs_id_matrix,
                "VgsIdMatrix_Vds": profile.mosfet_vgs_id_matrix_vds_v,
                "Vsd_Is_BodyDiodeMatrix": profile.mosfet_body_diode_matrix,
                "Ciss": profile.mosfet_ciss,
                "Coss": profile.mosfet_coss,
                "Crss": profile.mosfet_crss,
                "VdsInit": vds_init,
                "VgsInit": vgs_init,
            },
            pins={"Drain": mos_drain, "Source": sw_ocp, "Gate": mos_gate},
            anchor_pin="Drain",
            width=6,
            rotation=ORIENT_UP,
            gap_after=10,
        )
        gate_x = smain_x + 3
        builder.add_device(
            "R_gate_ext",
            "resistor",
            {"Value": profile.gate_drive_external_resistance_ohm},
            pins={"P": gate_drv_pos, "N": mos_gate},
            position=(gate_x, rail_y + 6),
            rotation=ORIENT_UP,
            anchor_pin="N",
            section="power",
        )
        builder.add_device(
            "V_gate_drv",
            "controlled_voltage_source",
            {},
            pins={"In": gate_cmd_v, "P": gate_drv_pos, "N": sw_ocp},
            position=(gate_x, rail_y + 14),
            anchor_pin="P",
            section="power",
        )
        builder.add_device(
            "G_gate_scale",
            "gain",
            {"Value": profile.gate_drive_high_voltage_v, "SamplingTime": sampling_zero},
            pins={"Out": gate_cmd_v},
            position=(gate_x - 6, rail_y + 18),
            anchor_pin="Out",
            section="power",
        )

        x_diode = rail.x
        col_diode = ShuntColumn(x_diode, rail_y)
        if float(profile.diode_series_inductance_h) > 0.0:
            col_diode.place_down(
                builder,
                "L_diode",
                "inductor",
                {"Value": profile.diode_series_inductance_h, "Iinit": 0.0},
                pins={"P": sw_ocp, "N": diode_series},
            )
        if stage.include_stress_signals:
            diode_anode = builder.power("buck_diode_anode")
            diode_curr_meas = builder.net("buck_diode_current_meas")
        else:
            diode_anode = gnd
            diode_curr_meas = None
        if profile.diode_model_type == "detailed_diode":
            col_diode.place_diode_up(
                builder,
                "D_free",
                "detailed_diode",
                {
                    "Vf_If_Matrix": profile.diode_vf_if_matrix,
                    "C_Vr_Matrix": profile.diode_c_vr_matrix,
                    "Vinit": -init_vbus if duty_init >= 0.5 else profile.diode_forward_voltage_v,
                },
                pins={"Anode": diode_anode, "Cathode": diode_series},
            )
        else:
            col_diode.place_diode_up(
                builder,
                "D_free",
                "diode_reverse_recovery",
                {
                    "Vf": profile.diode_forward_voltage_v,
                    "Ron": profile.diode_resistance_ohm,
                    "Trr": profile.diode_rr_trr_s,
                    "Irrm": profile.diode_rr_irrm_a,
                    "Qrr": profile.diode_rr_qrr_c,
                    "DeltaIrOnDeltaT": profile.diode_rr_di_dt_a_per_s,
                    "Lrr": profile.diode_rr_lrr_h,
                },
                pins={"Anode": diode_anode, "Cathode": diode_series},
            )
        if stage.include_stress_signals and diode_curr_meas is not None:
            ipd_y = col_diode.y
            col_diode.place_down(
                builder,
                "IP_diode",
                "current_probe",
                {"Gain": i_gain, "SamplingTime": sampling_zero},
                pins={"P": gnd, "N": diode_anode, "Out": diode_curr_meas},
                anchor_pin="N",
                height=4,
                rotation=ORIENT_UP,
            )
            builder.add_device(
                "SCOPE_diode_current",
                "control_scope",
                {"SamplingTime": sampling_zero},
                pins={"In": diode_curr_meas},
                position=(x_diode + 6, ipd_y + 2),
                anchor_pin="In",
                section="power",
            )
        gate_target = ("G_gate_scale", "In")
        smain_drain_for_vds = mos_drain
        smain_gate_for_vgs = mos_gate
    else:
        smain_x = rail.x
        rail.place_series(
            builder,
            "S_main",
            "controlled_switch_threshold",
            {
                "OnValue": profile.switch_control_on_threshold,
                "OffValue": profile.switch_control_off_threshold,
                "Ron": profile.buck_switch_on_resistance_ohm,
            },
            pins={"P": vbus, "N": sw_ocp},
            flip_v=True,
            gap_after=8,
        )
        x_diode = rail.x
        col_diode = ShuntColumn(x_diode, rail_y)
        if float(profile.diode_series_inductance_h) > 0.0:
            col_diode.place_down(
                builder,
                "L_diode",
                "inductor",
                {"Value": profile.diode_series_inductance_h, "Iinit": 0.0},
                pins={"P": sw_ocp, "N": diode_series},
            )
        col_diode.place_diode_up(
            builder,
            "D_free",
            "ideal_diode",
            {"Rd": profile.diode_resistance_ohm, "Vf": profile.diode_forward_voltage_v},
            pins={"Anode": gnd, "Cathode": diode_series},
        )
        gate_target = ("S_main", "In")
        smain_drain_for_vds = vbus
        smain_gate_for_vgs = None

    if has_snub:
        sn_sw_mid = builder.power("buck_snubber_sw_mid")
        sn_d_mid = builder.power("buck_snubber_d_mid")
        sn_y = rail_y - 10
        builder.add_device(
            "R_sn_switch",
            "resistor",
            {"Value": profile.snubber_resistance_ohm},
            pins={"P": vbus, "N": sn_sw_mid},
            position=(smain_x - 4, sn_y),
            anchor_pin="P",
            section="power",
        )
        builder.add_device(
            "C_sn_switch",
            "capacitor",
            {"Value": profile.snubber_capacitance_f, "Vinit": init_vbus - init_buck_vout},
            pins={"P": sn_sw_mid, "N": sw_ocp},
            position=(smain_x + 4, sn_y),
            anchor_pin="P",
            section="power",
        )
        x_sn_d = x_diode + 10
        col_sn = ShuntColumn(x_sn_d, rail_y)
        col_sn.place_down(
            builder,
            "R_sn_diode",
            "resistor",
            {"Value": profile.snubber_resistance_ohm},
            pins={"P": sw_ocp, "N": sn_d_mid},
        )
        col_sn.place_down(
            builder,
            "C_sn_diode",
            "capacitor",
            {"Value": profile.snubber_capacitance_f, "Vinit": 0.0},
            pins={"P": sn_d_mid, "N": gnd},
        )
        rail.x = x_sn_d + 10
    else:
        rail.x = x_diode + 10

    if bool(profile.use_detailed_semiconductors) and str(profile.inductor_apparent_inductance_matrix).strip():
        rail.place_series(
            builder,
            "L_out",
            "saturable_inductor",
            {
                "ApparentInductance": profile.inductor_apparent_inductance_matrix,
                "Iinit": init_buck_i,
            },
            pins={"P": sw_ocp, "N": buck_ind_dcr},
        )
    else:
        rail.place_series(
            builder,
            "L_out",
            "inductor",
            {"Value": profile.output_inductance_h, "Iinit": init_buck_i},
            pins={"P": sw_ocp, "N": buck_ind_dcr},
        )
    if thermal_nets is not None:
        buck_dcr_th = builder.power("buck_dcr_th")
        rail.place_series(
            builder,
            "R_dcr",
            "resistor",
            {"Value": profile.output_inductor_dcr_ohm},
            pins={"P": buck_ind_dcr, "N": buck_dcr_th},
        )
        rail.place_series(
            builder,
            "V_TH_BUCK",
            "controlled_voltage_source",
            {},
            pins={"P": buck_dcr_th, "N": buck_ind_out, "In": thermal_nets["dv_buck"]},
            anchor_pin="P",
            width=8,
            rotation=ORIENT_UP,
        )
    else:
        rail.place_series(
            builder,
            "R_dcr",
            "resistor",
            {"Value": profile.output_inductor_dcr_ohm},
            pins={"P": buck_ind_dcr, "N": buck_ind_out},
        )

    x_shunt_start = rail.x
    has_shunt_l = float(profile.shunt_inductance_h) > 0.0
    shunt_span = 28 if has_shunt_l else 20
    rail.advance(shunt_span)
    if thermal_nets is not None:
        rail.advance(6)

    x_cout = rail.x
    col_cout = (
        ShuntColumn(x_cout, rail_y, drop=2, step_gap=1)
        if thermal_nets is not None
        else ShuntColumn(x_cout, rail_y)
    )
    cout_top = buck_vout
    if float(profile.output_capacitor_esr_ohm) > 0.0:
        cout_esr = builder.power("buck_cout_esr")
        col_cout.place_down(
            builder,
            "R_cout_esr",
            "resistor",
            {"Value": float(profile.output_capacitor_esr_ohm) * float(esr_center_scale)},
            pins={"P": cout_top, "N": cout_esr},
        )
        cout_top = cout_esr
    if float(profile.output_capacitor_esl_h) > 0.0:
        cout_esl = builder.power("buck_cout_esl")
        col_cout.place_down(
            builder,
            "L_cout_esl",
            "inductor",
            {"Value": profile.output_capacitor_esl_h, "Iinit": 0.0},
            pins={"P": cout_top, "N": cout_esl},
        )
        cout_top = cout_esl
    if thermal_nets is not None:
        buck_cout_ip = builder.power("buck_cout_th_ip")
        buck_cout_v = builder.power("buck_cout_th_v")
        col_cout.place_down(
            builder,
            "IP_COUT_TH",
            "current_probe",
            {"Gain": i_gain, "SamplingTime": sampling_zero},
            pins={"P": cout_top, "N": buck_cout_ip, "Out": thermal_nets["i_cout"]},
            height=4,
            rotation=ORIENT_DOWN,
        )
        col_cout.place_down(
            builder,
            "V_TH_COUT_ESR",
            "controlled_voltage_source",
            {},
            pins={"P": buck_cout_ip, "N": buck_cout_v, "In": thermal_nets["dv_cout_esr"]},
            height=8,
            rotation=ORIENT_HORIZ,
        )
        cout_top = buck_cout_v
    col_cout.place_down(
        builder,
        "C_out",
        "capacitor",
        {"Value": profile.output_capacitance_f, "Vinit": init_buck_vout},
        pins={"P": cout_top, "N": gnd},
    )

    x_rbase = x_cout + (12 if thermal_nets is not None else 10)
    col_base = ShuntColumn(x_rbase, rail_y)
    col_base.place_down(
        builder,
        "R_base",
        "resistor",
        {"Value": base_load},
        pins={"P": buck_vout, "N": gnd},
    )

    x_next = x_rbase + 10
    if bool(profile.include_output_reverse_clamp):
        has_clamp_l = float(profile.output_clamp_series_inductance_h) > 0.0
        clamp_series = builder.power("buck_clamp_series") if has_clamp_l else buck_vout
        col_clamp = ShuntColumn(x_next, rail_y)
        if has_clamp_l:
            col_clamp.place_down(
                builder,
                "L_clamp",
                "inductor",
                {"Value": profile.output_clamp_series_inductance_h, "Iinit": 0.0},
                pins={"P": clamp_series, "N": buck_vout},
                anchor_pin="N",
                rotation=ORIENT_UP,
            )
        col_clamp.place_diode_up(
            builder,
            "D_clamp",
            "ideal_diode",
            {"Rd": profile.output_clamp_diode_resistance_ohm, "Vf": profile.output_clamp_diode_forward_voltage_v},
            pins={"Anode": gnd, "Cathode": clamp_series},
        )
        x_next += 12

    if scenario.load_capacitance_f is not None and float(scenario.load_capacitance_f) > 0.0:
        cold_start = bool(scenario.params.get("cold_start", False))
        if scenario.initial_load_cap_voltage_v is not None:
            v_lcap_init = float(scenario.initial_load_cap_voltage_v)
        elif cold_start or not scenario.initialize_from_operating_point:
            v_lcap_init = 0.0
        else:
            v_lcap_init = init_buck_vout
        col_lcap = ShuntColumn(x_next, rail_y)
        lcap_top = buck_vout
        if float(scenario.load_capacitance_esr_ohm) > 0.0:
            lcap_esr = builder.power("load_cap_esr_mid")
            col_lcap.place_down(
                builder,
                "R_load_cap_esr",
                "resistor",
                {"Value": float(scenario.load_capacitance_esr_ohm)},
                pins={"P": buck_vout, "N": lcap_esr},
            )
            lcap_top = lcap_esr
        col_lcap.place_down(
            builder,
            "C_load_ext",
            "capacitor",
            {"Value": float(scenario.load_capacitance_f), "Vinit": v_lcap_init},
            pins={"P": lcap_top, "N": gnd},
        )
        if stage.include_power_diagnostics:
            builder.add_scope("C_load_ext", ("Current",))
            builder.add_signal("load_cap_current", "C_load_ext - Current", "A")
        x_next += 10

    x_fault = x_next

    builder.add_scope("L_out", ("Current",))
    builder.add_scope("C_out", ("Voltage",))
    builder.add_signal("buck_inductor_current", "L_out - Current", "A")
    builder.add_signal("output_voltage", "C_out - Voltage", "V")

    if stage.include_power_diagnostics:
        builder.add_scope("R_base", ("Current",))
        builder.add_scope("C_out", ("Current",))
        builder.add_signal("base_load_current", "R_base - Current", "A")
        builder.add_signal("output_capacitor_current", "C_out - Current", "A")

    if stage.include_stress_signals:
        sw_node_meas = builder.net("buck_sw_node_meas")
        out_node_meas = builder.net("buck_out_node_meas")
        diode_cath_meas = builder.net("buck_diode_cath_meas")
        sx = 138
        builder.add_device("VP_switch_node", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": sw_ocp, "Out": sw_node_meas}, position=(sx, _STRESS_Y), anchor_pin="P", section="power")
        builder.add_device("SCOPE_switch_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_node_meas}, position=(sx + 8, _STRESS_Y), anchor_pin="In", section="power")
        sx += 22
        builder.add_device("VP_output_node", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": buck_vout, "Out": out_node_meas}, position=(sx, _STRESS_Y), anchor_pin="P", section="power")
        builder.add_device("SCOPE_output_node", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": out_node_meas}, position=(sx + 8, _STRESS_Y), anchor_pin="In", section="power")
        sx += 22
        builder.add_device("VP_diode_cathode", "voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": diode_series, "Out": diode_cath_meas}, position=(sx, _STRESS_Y), anchor_pin="P", section="power")
        builder.add_device("SCOPE_diode_cathode", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": diode_cath_meas}, position=(sx + 8, _STRESS_Y), anchor_pin="In", section="power")
        builder.add_signal("switch_node_voltage", "SCOPE_switch_node - Value", "V")
        builder.add_signal("output_node_voltage", "SCOPE_output_node - Value", "V")
        builder.add_signal("diode_cathode_voltage", "SCOPE_diode_cathode - Value", "V")
        if bool(profile.use_detailed_semiconductors) and smain_gate_for_vgs is not None:
            sw_vds_meas = builder.net("buck_sw_vds_meas")
            sw_vgs_meas = builder.net("buck_sw_vgs_meas")
            sx += 24
            builder.add_device("VP_switch_vds", "differential_voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": smain_drain_for_vds, "N": sw_ocp, "Out": sw_vds_meas}, position=(sx, _STRESS_Y), anchor_pin="P", section="power")
            builder.add_device("SCOPE_switch_vds", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_vds_meas}, position=(sx + 8, _STRESS_Y + 3), anchor_pin="In", section="power")
            sx += 24
            builder.add_device("VP_switch_vgs", "differential_voltage_probe", {"Gain": v_gain, "SamplingTime": sampling_zero}, pins={"P": smain_gate_for_vgs, "N": sw_ocp, "Out": sw_vgs_meas}, position=(sx, _STRESS_Y), anchor_pin="P", section="power")
            builder.add_device("SCOPE_switch_vgs", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": sw_vgs_meas}, position=(sx + 8, _STRESS_Y + 3), anchor_pin="In", section="power")
            builder.add_signal("switch_current", "SCOPE_switch_current - Value", "A")
            builder.add_signal("switch_voltage", "SCOPE_switch_vds - Value", "V")
            builder.add_signal("switch_gate_voltage", "SCOPE_switch_vgs - Value", "V")
            builder.add_signal("diode_current", "SCOPE_diode_current - Value", "A")
        else:
            builder.add_scope("S_main", ("Current", "Voltage"))
            builder.add_scope("D_free", ("Current",))
            builder.add_signal("switch_current", "S_main - Current", "A")
            builder.add_signal("switch_voltage", "S_main - Voltage", "V")
            builder.add_signal("diode_current", "D_free - Current", "A")
        if bool(profile.include_output_reverse_clamp):
            builder.add_scope("D_clamp", ("Current",))
            builder.add_signal("output_clamp_current", "D_clamp - Current", "A")

    buck_layout = {
        "x_shunt_start": x_shunt_start,
        "x_fault": x_fault,
        "x_buck_cout": x_cout,
        "x_buck_sw": x_diode,
    }
    return sw_ocp, buck_ind_out, buck_vout, gate_target, buck_layout


def build_ups_4sbb_buck_ocp_ideal(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
) -> PowerBus:
    profile = spec.component_profiles[stage.component_profile]
    plant_extra = spec.plant.extra
    init_vbus = _bus_start_voltage(spec, scenario)
    init_vbat = _battery_start_voltage(spec, scenario)
    init_buck_vout = _buck_start_voltage(scenario, init_vbus)
    init_buck_i = _buck_start_current(spec, scenario, init_buck_vout)
    init_il = _sbb_inductor_start_current(spec, scenario, init_vbus, init_vbat, init_buck_i)

    rail_y = _RAIL_Y
    gnd = builder.ground("gnd")
    vbat = builder.power("vbat", rail_y=rail_y)
    vin = builder.power("vin", rail_y=rail_y)
    sw1 = builder.power("sw1", rail_y=rail_y)
    cs_l = builder.power("cs_l", rail_y=rail_y)
    sw2 = builder.power("sw2", rail_y=rail_y)
    vbus = builder.power("vbus", rail_y=rail_y)
    mains_in = builder.power("mains_in")

    builder.add_device("GND", "ground", pins={"G": gnd}, position=(4, rail_y + 18), anchor_pin="G", section="power")
    rail = RailCursor(20, rail_y, series_gap=4)
    rail.place_series(
        builder,
        "R_ISNS",
        "resistor",
        {"Value": profile.battery_shunt_resistance_ohm},
        pins={"P": vbat, "N": vin},
        gap_after=6,
    )
    x_cin = rail.x
    col_cin = ShuntColumn(x_cin, rail_y)
    col_cin.place_down(
        builder,
        "C_IN",
        "capacitor",
        {"Value": profile.battery_capacitance_f, "Vinit": init_vbat},
        pins={"P": vin, "N": gnd},
    )
    rail.advance(10)

    sw_params = {
        "OnValue": profile.switch_control_on_threshold,
        "OffValue": profile.switch_control_off_threshold,
        "Ron": profile.switch_on_resistance_ohm,
    }
    rail.place_series(
        builder,
        "Q1_HO1",
        "controlled_switch_threshold",
        sw_params,
        pins={"P": vin, "N": sw1},
        flip_v=True,
        gap_after=6,
    )
    x_sw1 = rail.x
    col_q2 = ShuntColumn(x_sw1, rail_y)
    col_q2.place_down(
        builder,
        "Q2_LO1",
        "controlled_switch_threshold",
        sw_params,
        pins={"P": sw1, "N": gnd},
    )
    rail.advance(10)
    rail.place_series(
        builder,
        "R_CS",
        "resistor",
        {"Value": plant_extra["r_cs_ohm"]},
        pins={"P": sw1, "N": cs_l},
    )
    rail.place_series(
        builder,
        "L1",
        "inductor",
        {"Value": profile.inductance_h, "Iinit": init_il},
        pins={"P": cs_l, "N": sw2},
        gap_after=8,
    )
    x_sw2 = rail.x
    col_q4 = ShuntColumn(x_sw2, rail_y)
    col_q4.place_down(
        builder,
        "Q4_LO2",
        "controlled_switch_threshold",
        sw_params,
        pins={"P": sw2, "N": gnd},
    )
    rail.advance(10)
    rail.place_series(
        builder,
        "Q3_HO2",
        "controlled_switch_threshold",
        sw_params,
        pins={"P": sw2, "N": vbus},
        flip_v=True,
        gap_after=8,
    )

    x_oring = rail.x
    oring_rd = max(float(profile.oring_on_resistance_ohm), float(profile.switch_on_resistance_ohm))
    builder.add_device(
        "D_ORING",
        "ideal_diode",
        {"Vf": 0.0, "Rd": oring_rd},
        pins={"Anode": mains_in, "Cathode": vbus},
        position=(x_oring, rail_y - 14),
        rotation=ORIENT_DOWN,
        anchor_pin="Anode",
        section="power",
    )

    x_after_bus = _add_merged_vbus_bank(builder, spec, profile, vbus, gnd, init_vbus, x_oring + 8, rail_y)

    sw_ocp, buck_ind_out, buck_vout, gate_target, buck_layout = _add_buck_ocp_stage(
        builder,
        spec,
        stage,
        scenario,
        profile,
        vbus,
        gnd,
        init_vbus,
        init_buck_vout,
        init_buck_i,
        x_after_bus,
        rail_y,
    )

    builder.add_scope("L1", ("Current",))
    builder.add_scope("R_ISNS", ("Current",))
    builder.add_scope("C_OUT", ("Voltage",))
    builder.add_scope("C_IN", ("Voltage",))
    builder.add_signal("inductor_current", "L1 - Current", "A")
    builder.add_signal("battery_current", "R_ISNS - Current", "A")
    builder.add_signal("bus_voltage", "C_OUT - Voltage", "V")
    builder.add_signal("battery_voltage", "C_IN - Voltage", "V")

    layout_meta = {
        "rail_y": rail_y,
        "x_bat_end": 18,
        "x_oring": x_oring,
        "y_mains": rail_y - 20,
        "x_sw1": x_sw1,
        "x_sw2": x_sw2,
        "ic_x": _IC_POS[0],
        "ic_y": _IC_POS[1],
    }
    layout_meta.update(buck_layout)

    return PowerBus(
        ports={"vbat": vbat, "vbus": vbus, "mains_in": mains_in, "vout": buck_vout},
        nodes={
            "vin": vin,
            "isns_p": vbat,
            "sw1": sw1,
            "cs_l": cs_l,
            "sw2": sw2,
            "buck_switch_node": sw_ocp,
            "buck_inductor_out": buck_ind_out,
        },
        gnd=gnd,
        gate_targets={
            "ho1": ("Q1_HO1", "In"),
            "lo1": ("Q2_LO1", "In"),
            "lo2": ("Q4_LO2", "In"),
            "ho2": ("Q3_HO2", "In"),
            "buck_main": gate_target,
        },
        initial_values={
            "vbus_v": init_vbus,
            "vbat_v": init_vbat,
            "il_a": init_il,
            "buck_vout_v": init_buck_vout,
            "buck_il_a": init_buck_i,
        },
        metadata={
            "topology": "ups_4sbb_buck_ocp_ideal",
            "port_orientation": spec.electrical.port_orientation,
            "bat_series_ohm": _resolve_battery_internal_resistance(spec, stage, scenario, profile),
            "layout": layout_meta,
        },
    )


def build_ups_4sbb_buck_ocp(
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
    init_buck_vout = _buck_start_voltage(scenario, init_vbus)
    init_buck_i = _buck_start_current(spec, scenario, init_buck_vout)
    init_il = _sbb_inductor_start_current(spec, scenario, init_vbus, init_vbat, init_buck_i)
    if "init_vcomp_v" in scenario.params:
        init_vcomp = float(scenario.params["init_vcomp_v"])
    elif init_vbus <= 0.0:
        init_vcomp = 0.0
    else:
        init_vcomp = float(control_extra["cv_vref_v"])

    rail_y = _RAIL_Y
    gnd = builder.ground("gnd")
    vbat = builder.power("vbat", rail_y=rail_y)
    vbat_rp = builder.power("vbat_rp", rail_y=rail_y) if float(profile.bat_rp_on_resistance_ohm) > 0.0 else vbat
    vin = builder.power("vin", rail_y=rail_y)
    sw1 = builder.power("sw1", rail_y=rail_y)
    cs_l = builder.power("cs_l", rail_y=rail_y)
    sw2 = builder.power("sw2", rail_y=rail_y)
    vbus = builder.power("vbus", rail_y=rail_y)
    mains_in = builder.power("mains_in")
    ho1 = builder.power("ho1")
    lo1 = builder.power("lo1")
    lo2 = builder.power("lo2")
    ho2 = builder.power("ho2")

    dyn_temp = _is_dynamic_temp(scenario)
    bat_series_ohm = _resolve_battery_internal_resistance(spec, stage, scenario, profile)
    thermal_nets: dict[str, Any] | None = None
    esr_center_scale = 1.0
    bat_center_scale = 1.0
    if dyn_temp:
        dm = spec.analysis["thermal"]["dynamic_model"]
        esr_center_scale = 0.5 * (float(dm["esr_min_scale"]) + float(dm["esr_max_scale"]))
        bat_center_scale = 0.5 * (float(dm["bat_min_scale"]) + float(dm["bat_max_scale"]))
        thermal_nets = {
            "dv_buck": builder.net("th_dv_buck"),
            "dv_cout_esr": builder.net("th_dv_cout_esr"),
            "dv_cbus_esr": builder.net("th_dv_cbus_esr"),
            "dv_sbb": builder.net("th_dv_sbb"),
            "dv_bat": builder.net("th_dv_bat"),
            "i_cout": builder.net("th_i_cout"),
            "i_cbus": builder.net("th_i_cbus"),
            "i_sbb": builder.net("th_i_sbb"),
            "i_bat": builder.net("th_i_bat"),
        }

    builder.add_device("GND", "ground", pins={"G": gnd}, position=(4, rail_y + 18), anchor_pin="G", section="power")

    rail = RailCursor(40 if dyn_temp else 20, rail_y, series_gap=4)
    if float(profile.bat_rp_on_resistance_ohm) > 0.0:
        rail.place_series(
            builder,
            "R_BAT_RP",
            "resistor",
            {"Value": profile.bat_rp_on_resistance_ohm},
            pins={"P": vbat, "N": vbat_rp},
        )
    rail.place_series(
        builder,
        "R_ISNS",
        "resistor",
        {"Value": profile.battery_shunt_resistance_ohm},
        pins={"P": vbat_rp, "N": vin},
        gap_after=6,
    )

    x_cin = rail.x
    col_cin = ShuntColumn(x_cin, rail_y)
    cin_top = vin
    if float(profile.battery_capacitor_esr_ohm) > 0.0:
        cin_esr = builder.power("cin_esr")
        col_cin.place_down(
            builder,
            "R_CIN_ESR",
            "resistor",
            {"Value": profile.battery_capacitor_esr_ohm},
            pins={"P": vin, "N": cin_esr},
        )
        cin_top = cin_esr
    col_cin.place_down(
        builder,
        "C_IN",
        "capacitor",
        {"Value": profile.battery_capacitance_f, "Vinit": init_vbat},
        pins={"P": cin_top, "N": gnd},
    )
    rail.advance(10)

    switch_params = {
        "OnResistance": profile.extra["vcs_on_resistance_ohm"],
        "OffResistance": profile.extra["vcs_off_resistance_ohm"],
        "Vt": profile.extra["vcs_threshold_v"],
        "Vh": profile.extra["vcs_hysteresis_v"],
    }
    rail.place_series(
        builder,
        "Q1_HO1",
        "voltage_controlled_switch",
        switch_params,
        pins={"P": vin, "N": sw1, "CP": ho1, "CN": sw1},
        flip_v=True,
        gap_after=8,
    )
    x_sw1 = rail.x
    col_q2 = ShuntColumn(x_sw1, rail_y)
    col_q2.place_down(
        builder,
        "Q2_LO1",
        "voltage_controlled_switch",
        switch_params,
        pins={"P": sw1, "N": gnd, "CP": lo1, "CN": gnd},
    )
    rail.advance(10)
    rail.place_series(
        builder,
        "R_CS",
        "resistor",
        {"Value": plant_extra["r_cs_ohm"]},
        pins={"P": sw1, "N": cs_l},
    )

    l_end = builder.power("l1_th_ip_in") if thermal_nets is not None else sw2
    l_bottom = l_end
    has_dcr = float(profile.inductor_dcr_ohm) > 0.0
    if has_dcr:
        l_mid = builder.power("l1_dcr_mid")
        l_bottom = l_mid
    rail.place_series(
        builder,
        "L1",
        "inductor",
        {"Value": profile.inductance_h, "Iinit": init_il},
        pins={"P": cs_l, "N": l_bottom},
        gap_after=4 if (has_dcr or thermal_nets is not None) else 8,
    )
    if has_dcr:
        rail.place_series(
            builder,
            "R_L1_DCR",
            "resistor",
            {"Value": profile.inductor_dcr_ohm},
            pins={"P": l_bottom, "N": l_end},
            gap_after=4 if thermal_nets is not None else 8,
        )
    if thermal_nets is not None:
        ctrl = spec.control
        sbb_th_v_in = builder.power("l1_th_v_in")
        rail.place_series(
            builder,
            "IP_SBB_TH",
            "current_probe",
            {"Gain": float(ctrl.current_probe_gain), "SamplingTime": float(ctrl.continuous_sampling_time)},
            pins={"P": l_end, "N": sbb_th_v_in, "Out": thermal_nets["i_sbb"]},
            width=4,
            gap_after=4,
        )
        rail.place_series(
            builder,
            "V_TH_SBB",
            "controlled_voltage_source",
            {},
            pins={"P": sbb_th_v_in, "N": sw2, "In": thermal_nets["dv_sbb"]},
            anchor_pin="P",
            width=8,
            rotation=ORIENT_UP,
            gap_after=8,
        )

    x_sw2 = rail.x
    col_q4 = ShuntColumn(x_sw2, rail_y)
    col_q4.place_down(
        builder,
        "Q4_LO2",
        "voltage_controlled_switch",
        switch_params,
        pins={"P": sw2, "N": gnd, "CP": lo2, "CN": gnd},
    )
    rail.advance(10)
    rail.place_series(
        builder,
        "Q3_HO2",
        "voltage_controlled_switch",
        switch_params,
        pins={"P": sw2, "N": vbus, "CP": ho2, "CN": sw2},
        flip_v=True,
        gap_after=8,
    )

    x_oring = rail.x
    oring_rd = max(float(profile.oring_on_resistance_ohm), float(profile.switch_on_resistance_ohm))
    builder.add_device(
        "D_ORING",
        "ideal_diode",
        {"Vf": 0.0, "Rd": oring_rd},
        pins={"Anode": mains_in, "Cathode": vbus},
        position=(x_oring, rail_y - 14),
        rotation=ORIENT_DOWN,
        anchor_pin="Anode",
        section="power",
    )

    x_after_bus = _add_merged_vbus_bank(
        builder,
        spec,
        profile,
        vbus,
        gnd,
        init_vbus,
        x_oring + (12 if thermal_nets is not None else 8),
        rail_y,
        thermal_nets=thermal_nets,
        esr_center_scale=esr_center_scale,
    )

    sw_ocp, buck_ind_out, buck_vout, gate_target, buck_layout = _add_buck_ocp_stage(
        builder,
        spec,
        stage,
        scenario,
        profile,
        vbus,
        gnd,
        init_vbus,
        init_buck_vout,
        init_buck_i,
        x_after_bus,
        rail_y,
        thermal_nets=thermal_nets,
        esr_center_scale=esr_center_scale,
    )

    builder.add_scope("L1", ("Current",))
    builder.add_scope("R_ISNS", ("Current",))
    builder.add_scope("C_OUT", ("Voltage",))
    builder.add_scope("C_IN", ("Voltage",))
    builder.add_signal("inductor_current", "L1 - Current", "A")
    builder.add_signal("battery_current", "R_ISNS - Current", "A")
    builder.add_signal("bus_voltage", "C_OUT - Voltage", "V")
    builder.add_signal("battery_voltage", "C_IN - Voltage", "V")

    layout_meta = {
        "rail_y": rail_y,
        "x_bat_end": 38 if dyn_temp else 18,
        "x_oring": x_oring,
        "y_mains": rail_y - 20,
        "x_sw1": x_sw1,
        "x_sw2": x_sw2,
        "ic_x": _IC_POS[0],
        "ic_y": _IC_POS[1],
    }
    layout_meta.update(buck_layout)

    bus_meta: dict[str, Any] = {
        "topology": "ups_4sbb_buck_ocp",
        "port_orientation": spec.electrical.port_orientation,
        "bat_series_ohm": bat_series_ohm,
        "layout": layout_meta,
    }
    if thermal_nets is not None:
        bus_meta["thermal_nets"] = thermal_nets
        bus_meta["thermal_esr_center"] = esr_center_scale
        bus_meta["thermal_bat_center"] = bat_center_scale

    return PowerBus(
        ports={"vbat": vbat, "vbus": vbus, "mains_in": mains_in, "vout": buck_vout},
        nodes={
            "vin": vin,
            "isns_p": vbat_rp,
            "sw1": sw1,
            "cs_l": cs_l,
            "sw2": sw2,
            "ho1": ho1,
            "lo1": lo1,
            "lo2": lo2,
            "ho2": ho2,
            "buck_switch_node": sw_ocp,
            "buck_inductor_out": buck_ind_out,
        },
        gnd=gnd,
        gate_targets={
            "ho1": ("Q1_HO1", "CP"),
            "lo1": ("Q2_LO1", "CP"),
            "lo2": ("Q4_LO2", "CP"),
            "ho2": ("Q3_HO2", "CP"),
            "buck_main": gate_target,
        },
        initial_values={
            "vbus_v": init_vbus,
            "vbat_v": init_vbat,
            "il_a": init_il,
            "vcomp_v": init_vcomp,
            "buck_vout_v": init_buck_vout,
            "buck_il_a": init_buck_i,
        },
        metadata=bus_meta,
    )
