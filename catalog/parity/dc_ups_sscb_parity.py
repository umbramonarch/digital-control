from __future__ import annotations

from typing import Any

from powersim.hardware.netlist import (
    blueprint_device_value,
    blueprint_pin_net,
    blueprint_subsystem,
    comp_numeric_value,
    comp_pin_net,
    diag,
    format_si,
    lookup_comp,
    nearest_e96,
    parse_kicad_netlist,
    rel_close,
    render_bom_locked_zen as render_bom_zen,
    spec_sha256,
    ten_pow,
)

LM51770_UNUSED_PINS: tuple[str, ...] = (
    "NC_2",
    "NC_5",
    "NC_21",
    "NC_24",
    "NC_28",
    "NC_33",
    "HO1_LL",
    "HO2_LL",
)

LM51770_ACTIVE_PINS: tuple[str, ...] = (
    "BIAS",
    "VIN",
    "EN/UVLO",
    "IMONOUT",
    "nFLT",
    "DTRK",
    "SYNC",
    "MODE",
    "CFG",
    "SLOPE",
    "RT",
    "SS/ATRK",
    "AGND",
    "COMP",
    "FB",
    "VOUT",
    "ISNSN",
    "ISNSP",
    "SW2",
    "HB2",
    "HO2",
    "LO2",
    "PGND",
    "VCC",
    "LO1",
    "HO1",
    "HB1",
    "SW1",
    "CSA",
    "CSB",
    "EP",
)

ONE_TO_ONE_PASSIVES: tuple[tuple[str, str], ...] = (
    ("L1", "PWR_4SBB.L1"),
    ("R_CS", "PWR_4SBB.R_CS"),
    ("R_ISNS", "PWR_4SBB.R_ISNS"),
    ("L_out", "PWR_BUCK.L_OCP"),
    ("R_shunt", "PWR_BUCK.R_SHUNT_OCP"),
    ("C_VCC", "CTRL.C_VCC"),
    ("C_BST1", "CTRL.C_BST1"),
    ("C_BST2", "CTRL.C_BST2"),
    ("R_FB_TOP", "CTRL.R_FB_TOP"),
    ("R_FB_BOT", "CTRL.R_FB_BOT"),
    ("R_C1", "CTRL.R_C1"),
    ("C_C1", "CTRL.C_C1"),
    ("C_C2", "CTRL.C_C2"),
    ("R_RT", "CTRL.R_RT"),
    ("R_SLOPE", "CTRL.R_SLOPE"),
    ("R_CFG", "CTRL.R_CFG"),
    ("R_UVLO_TOP", "CTRL.R_UVLO_TOP"),
    ("R_UVLO_BOT", "CTRL.R_UVLO_BOT"),
    ("C_SS", "CTRL.C_SS"),
    ("R_DIFF1", "CTRL.R_DIFF1"),
    ("R_DIFF2", "CTRL.R_DIFF2"),
    ("C_DIFF", "CTRL.C_DIFF"),
    ("R_NFLT_PU", "CTRL.R_NFLT_PU"),
    ("R_IMON", "CTRL.R_IMON"),
    ("C_IMON2", "CTRL.C_IMON2"),
    ("R_CC", "LOOP3_CC.R_CC"),
    ("C_CC1", "LOOP3_CC.C_CC1"),
    ("C_CC2", "LOOP3_CC.C_CC2"),
    ("R_CC_ISO", "LOOP3_CC.R_CC_ISO"),
    ("R_CV", "LOOP4_CV.R_CV"),
    ("C_CV1", "LOOP4_CV.C_CV1"),
    ("C_CV2", "LOOP4_CV.C_CV2"),
    ("R_CV_ISO", "LOOP4_CV.R_CV_ISO"),
    ("R_CV_TOP", "LOOP4_CV.R_CV_TOP"),
    ("R_CV_BOT", "LOOP4_CV.R_CV_BOT"),
)


def compute_locked_bom(spec_lock: dict[str, Any]) -> tuple[str, dict[str, Any], dict[str, Any]]:
    spec = spec_lock["spec"]
    elec = spec["electrical"]
    plant = spec["plant"]
    p_extra = plant["extra"]
    c_extra = spec["control"]["extra"]
    bat = elec["battery"]
    bus = elec["dc_bus"]
    emi_jbat = spec["analysis"]["emi_filter_jbat"]
    emi_jin = spec["analysis"]["emi_filter_jin"]
    prof = spec["component_profiles"]["real_estimate"]

    c_in_uf = int(round(float(plant["battery_capacitance_f"]) * float(10 ** 6)))
    c_in_mlcc_uf = 22
    c_in_mlcc_qty = 3
    c_in_hf_uf = 1
    c_in_hf_qty = 4
    c_in_bulk_qty = 1
    c_in_bulk_uf = c_in_uf - c_in_mlcc_uf * c_in_mlcc_qty - c_in_hf_uf * c_in_hf_qty

    c_bus_uf = int(round(float(plant["bus_capacitance_f"]) * float(10 ** 6)))
    c_bus_bulk_each_uf = 330
    c_bus_bulk_qty = 4
    c_bus_mlcc_each_uf = 22
    c_bus_mlcc_qty = 19
    c_bus_hf_each_uf = 1
    c_bus_hf_qty = c_bus_uf - c_bus_bulk_each_uf * c_bus_bulk_qty - c_bus_mlcc_each_uf * c_bus_mlcc_qty

    c_damp_total_uf = int(round(float(plant["bus_damper_capacitance_f"]) * float(10 ** 6)))
    c_damp_qty = 2
    c_damp_each_uf = c_damp_total_uf // c_damp_qty
    r_damp_each_ohm = float(plant["bus_damper_resistance_ohm"]) * float(c_damp_qty)

    c_buck_out_uf = int(round(float(plant["buck_output_capacitance_f"]) * float(10 ** 6)))
    c_buck_bulk_each_uf = 220
    c_buck_bulk_qty = 2
    c_buck_mlcc_each_uf = 22
    c_buck_mlcc_qty = 4
    c_buck_hf_each_uf = 1
    c_buck_hf_qty = c_buck_out_uf - c_buck_bulk_each_uf * c_buck_bulk_qty - c_buck_mlcc_each_uf * c_buck_mlcc_qty

    r_cv_top = float(c_extra["r_cv_top_float_ohm"])
    r_cv_bot = float(c_extra["r_cv_bot_float_ohm"])
    v_cv_ref = float(c_extra["cv_vref_v"])
    v_boost = float(bat["max_charge_voltage_v"])
    r_eq_boost = r_cv_top / (v_boost / v_cv_ref - 1.0)
    r_cv_trim = nearest_e96(1.0 / (1.0 / r_eq_boost - 1.0 / r_cv_bot))

    vref_2v5 = float(c_extra["ic_vcc_supply_v"]) * 0.5
    v_cc_ref = vref_2v5 - float(c_extra["cc_vref_v"])
    r_cc_ref_top = float(1000)
    r_cc_ref_bot = nearest_e96(r_cc_ref_top * v_cc_ref / (vref_2v5 - v_cc_ref))
    r_cv_ref_bot = float(10000)
    r_cv_ref_top = nearest_e96(r_cv_ref_bot * (vref_2v5 - v_cv_ref) / v_cv_ref)

    bom: dict[str, Any] = {
        "L1": format_si(float(plant["inductance_h"]), "H"),
        "R_CS": format_si(float(p_extra["r_cs_ohm"]), "Ohm"),
        "R_ISNS": format_si(float(p_extra["r_isns_ohm"]), "Ohm"),
        "L_OCP": format_si(float(plant["buck_inductance_h"]), "H"),
        "R_SHUNT_OCP": format_si(float(prof["shunt_resistance_ohm"]), "Ohm"),
        "C_IN_TOTAL": format_si(float(plant["battery_capacitance_f"]), "F"),
        "C_IN_BULK": format_si(float(c_in_bulk_uf) * ten_pow(-6), "F"),
        "C_IN_BULK_QTY": c_in_bulk_qty,
        "C_IN_MLCC": format_si(float(c_in_mlcc_uf) * ten_pow(-6), "F"),
        "C_IN_MLCC_QTY": c_in_mlcc_qty,
        "C_IN_HF": format_si(float(c_in_hf_uf) * ten_pow(-6), "F"),
        "C_IN_HF_QTY": c_in_hf_qty,
        "C_BUS_TOTAL": format_si(float(plant["bus_capacitance_f"]), "F"),
        "C_BUS_BULK": format_si(float(c_bus_bulk_each_uf) * ten_pow(-6), "F"),
        "C_BUS_BULK_QTY": c_bus_bulk_qty,
        "C_BUS_MLCC": format_si(float(c_bus_mlcc_each_uf) * ten_pow(-6), "F"),
        "C_BUS_MLCC_QTY": c_bus_mlcc_qty,
        "C_BUS_HF": format_si(float(c_bus_hf_each_uf) * ten_pow(-6), "F"),
        "C_BUS_HF_QTY": c_bus_hf_qty,
        "C_BUS_DAMP_TOTAL": format_si(float(plant["bus_damper_capacitance_f"]), "F"),
        "C_BUS_DAMP": format_si(float(c_damp_each_uf) * ten_pow(-6), "F"),
        "C_BUS_DAMP_QTY": c_damp_qty,
        "R_BUS_DAMP_EACH": format_si(r_damp_each_ohm, "Ohm"),
        "C_OUT_OCP_TOTAL": format_si(float(plant["buck_output_capacitance_f"]), "F"),
        "C_OUT_OCP_BULK": format_si(float(c_buck_bulk_each_uf) * ten_pow(-6), "F"),
        "C_OUT_OCP_BULK_QTY": c_buck_bulk_qty,
        "C_OUT_OCP_MLCC": format_si(float(c_buck_mlcc_each_uf) * ten_pow(-6), "F"),
        "C_OUT_OCP_MLCC_QTY": c_buck_mlcc_qty,
        "C_OUT_OCP_HF": format_si(float(c_buck_hf_each_uf) * ten_pow(-6), "F"),
        "C_OUT_OCP_HF_QTY": c_buck_hf_qty,
        "C_VCC": format_si(float(p_extra["c_vcc_f"]), "F"),
        "C_BST": format_si(float(p_extra["c_bst_f"]), "F"),
        "R_FB_TOP": format_si(float(c_extra["r_fb_top_ohm"]), "Ohm"),
        "R_FB_BOT": format_si(float(c_extra["r_fb_bot_ohm"]), "Ohm"),
        "R_C1": format_si(float(c_extra["r_c1_ohm"]), "Ohm"),
        "C_C1": format_si(float(c_extra["c_c1_f"]), "F"),
        "C_C2": format_si(float(c_extra["c_c2_f"]), "F"),
        "R_RT": format_si(float(c_extra["r_rt_ohm"]), "Ohm"),
        "R_SLOPE": format_si(float(c_extra["r_slope_ohm"]), "Ohm"),
        "R_CFG": format_si(float(c_extra["r_cfg_ohm"]), "Ohm"),
        "R_UVLO_TOP": format_si(float(c_extra["r_uvlo_top_ohm"]), "Ohm"),
        "R_UVLO_BOT": format_si(float(c_extra["r_uvlo_bot_ohm"]), "Ohm"),
        "C_SS": format_si(float(c_extra["c_ss_f"]), "F"),
        "R_DIFF1": format_si(float(c_extra["r_diff1_ohm"]), "Ohm"),
        "R_DIFF2": format_si(float(c_extra["r_diff2_ohm"]), "Ohm"),
        "C_DIFF": format_si(float(c_extra["c_diff_f"]), "F"),
        "R_NFLT_PU": format_si(float(c_extra["r_nflt_pullup_ohm"]), "Ohm"),
        "R_IMON_MON": format_si(float(c_extra["r_imon_mon_ohm"]), "Ohm"),
        "C_IMON2": format_si(float(c_extra["c_imon2_f"]), "F"),
        "R_CC": format_si(float(c_extra["r_cc_ohm"]), "Ohm"),
        "C_CC1": format_si(float(c_extra["c_cc1_f"]), "F"),
        "C_CC2": format_si(float(c_extra["c_cc2_f"]), "F"),
        "R_CC_ISO": format_si(float(c_extra["r_cc_iso_ohm"]), "Ohm"),
        "R_CC_IN": format_si(float(10000), "Ohm"),
        "R_CC_REF_TOP": format_si(r_cc_ref_top, "Ohm"),
        "R_CC_REF_BOT": format_si(r_cc_ref_bot, "Ohm"),
        "R_CV": format_si(float(c_extra["r_cv_ohm"]), "Ohm"),
        "C_CV1": format_si(float(c_extra["c_cv1_f"]), "F"),
        "C_CV2": format_si(float(c_extra["c_cv2_f"]), "F"),
        "R_CV_ISO": format_si(float(c_extra["r_cv_iso_ohm"]), "Ohm"),
        "R_CV_IN": format_si(float(10000), "Ohm"),
        "R_CV_TOP_FLOAT": format_si(r_cv_top, "Ohm"),
        "R_CV_BOT_FLOAT": format_si(r_cv_bot, "Ohm"),
        "R_CV_TRIM_BOOST": format_si(r_cv_trim, "Ohm"),
        "R_CV_REF_TOP": format_si(r_cv_ref_top, "Ohm"),
        "R_CV_REF_BOT": format_si(r_cv_ref_bot, "Ohm"),
        "R_SNUB_OCP": format_si(float(prof["snubber_resistance_ohm"]), "Ohm"),
        "C_SNUB_OCP": format_si(float(prof["snubber_capacitance_f"]), "F"),
        "L_CM_PORT": format_si(float(emi_jbat["l_cm_h"]), "H"),
        "C_Y_PORT": format_si(float(emi_jbat["c_y_each_f"]), "F"),
        "L_DM_PORT": format_si(float(emi_jbat["l_emi_h"]), "H"),
        "C_X_PORT": format_si(float(emi_jbat["c_x_each_f"]), "F"),
        "C_JIN_FILT": format_si(float(emi_jin["c_emi_each_f"]), "F"),
        "C_JIN_DAMP": format_si(float(emi_jin["c_damp_each_f"]), "F"),
        "R_JIN_DAMP": format_si(float(emi_jin["r_damp_each_ohm"]), "Ohm"),
        "C_JBAT_DAMP": format_si(float(emi_jbat["c_damp_each_f"]), "F"),
        "R_JBAT_DAMP": format_si(float(emi_jbat["r_damp_each_ohm"]), "Ohm"),
        "C_VCAP_PROT": format_si(float(c_extra["c_vcap_prot_f"]), "F"),
        "C_BOOT_LTC": format_si(float(c_extra["c_boot_ltc_f"]), "F"),
        "R_GATE_OCP": format_si(float(c_extra["r_gate_ocp_ohm"]), "Ohm"),
        "R_PULLUP_LOGIC": format_si(float(10000), "Ohm"),
        "C_BYPASS_IC": format_si(float(100) * ten_pow(-9), "F"),
        "C_VREF_BYP": format_si(float(1) * ten_pow(-6), "F"),
    }

    meta: dict[str, Any] = {
        "PROJECT_ID": str(spec["id"]),
        "TOPOLOGY": str(spec["topology"]),
        "SILICON_VARIANT": str(elec["extra"]["silicon_variant"]),
        "Q_4SBB_MPN": "NTMFS5C604NL",
        "Q_OCP_MPN": "IPT015N10N5",
        "D_FREE_MPN": "VS-80CPQ100PBF",
        "MCU_MPN": "TM4C123GH6PM",
        "F_SW_4SBB": format_si(float(elec["switching_frequency_hz"]), "Hz"),
        "F_SW_BUCK": format_si(float(elec["buck_switching_frequency_hz"]), "Hz"),
        "V_BAT_FLOAT": format_si(float(bat["float_voltage_v"]), "V"),
        "V_BAT_BOOST": format_si(float(bat["max_charge_voltage_v"]), "V"),
        "I_CHG_MAX": format_si(float(bat["max_charge_current_a"]), "A"),
        "I_DIS_MAX": format_si(float(bus["max_discharge_current_a"]), "A"),
    }

    return spec_sha256(spec_lock), bom, meta


def render_dc_ups_sscb_bom_locked_zen(spec_lock: dict[str, Any]) -> str:
    sha, bom, meta = compute_locked_bom(spec_lock)
    return render_bom_zen(sha, bom, meta)


def audit_dc_ups_sscb_parity(
    bundle: Any,
    spec_lock: dict[str, Any],
    blueprint: Any,
    fix_lock: bool = False,
) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    hw_dir = bundle.root / "hardware"
    hw_rel = f"projects/{bundle.name}/hardware"
    bom_rel = f"{hw_rel}/bom_locked.zen"
    net_rel = f"{hw_rel}/eda/default.net"
    bom_path = hw_dir / "bom_locked.zen"
    board_path = hw_dir / "board.zen"
    net_path = hw_dir / "eda" / "default.net"

    expected_bom_text = render_dc_ups_sscb_bom_locked_zen(spec_lock)
    if fix_lock and hw_dir.is_dir():
        bom_path.write_text(expected_bom_text, encoding="utf-8")

    if not board_path.is_file():
        return {"ok": True, "bom_checked": 0, "pins_checked": 0, "diagnostics": []}

    if not bom_path.is_file() or bom_path.read_text(encoding="utf-8") != expected_bom_text:
        errors.append(
            diag(
                "HARDWARE_BOM_STALE",
                bom_rel,
                1,
                f"{bom_rel} is missing or out of sync with projects/{bundle.name}/lock/spec.lock.json.",
                "Run 'powersim check --fix-lock' to regenerate bom_locked.zen.",
            )
        )

    if not net_path.is_file():
        errors.append(
            diag(
                "HARDWARE_NETLIST_MISSING",
                net_rel,
                1,
                f"Zener netlist {net_rel} is missing.",
                f"Run 'pcb apply --no-open {hw_rel}/board.zen' to generate {net_rel}.",
            )
        )
        return {"ok": False, "bom_checked": 0, "pins_checked": 0, "diagnostics": errors}

    parsed = parse_kicad_netlist(net_path)
    tol = 1.0 / float(100)
    bom_checked = 0

    for comp_path, entry in parsed["comps_by_path"].items():
        val_u = str(entry.get("value", "")).upper()
        mpn_u = str(entry.get("props", {}).get("mpn", "")).upper()
        if "PLACEHOLDER" in val_u or "TBD" in val_u or "PLACEHOLDER" in mpn_u or "TBD" in mpn_u:
            errors.append(
                diag(
                    "HARDWARE_PARITY_PLACEHOLDER",
                    net_rel,
                    1,
                    f"Component '{comp_path}' ({entry['ref']}) contains PLACEHOLDER/TBD string.",
                    "Replace with qualified MPN verified in models/ or datasheets/.",
                )
            )

    for simba_key, zener_path in ONE_TO_ONE_PASSIVES:
        simba_val = blueprint_device_value(blueprint, simba_key)
        if simba_val is None:
            errors.append(
                diag(
                    "HARDWARE_PARITY_SIMBA_MISSING",
                    net_rel,
                    1,
                    f"SIMBA-IR blueprint missing expected device '{simba_key}'.",
                    "Check ups_4sbb_buck_ocp plant/AFE builder against ONE_TO_ONE_PASSIVES.",
                )
            )
            continue
        comp = lookup_comp(parsed, zener_path)
        if comp is None:
            errors.append(
                diag(
                    "HARDWARE_PARITY_BOM_MISSING",
                    net_rel,
                    1,
                    f"Zener netlist missing component '{zener_path}' (SIMBA '{simba_key}').",
                    f"Add '{zener_path}' in {hw_rel}/*.zen.",
                )
            )
            continue
        zener_val = comp_numeric_value(comp)
        if zener_val is None or not rel_close(zener_val, simba_val, tol):
            errors.append(
                diag(
                    "HARDWARE_PARITY_VALUE_MISMATCH",
                    net_rel,
                    1,
                    f"Value mismatch on '{zener_path}': Zener={comp['value']} ({zener_val}) vs SIMBA '{simba_key}'={simba_val}.",
                    f"Bind value to BOM in {bom_rel}.",
                )
            )
        bom_checked += 1

    bank_specs = (
        ("C_IN", "PWR_4SBB.C_IN_"),
        ("C_OUT", "PWR_4SBB.C_BUS_"),
        ("C_BUS_DAMP", "PWR_4SBB.C_DAMP_"),
        ("C_out", "PWR_BUCK.C_OUT_"),
    )
    for simba_key, prefix in bank_specs:
        simba_val = blueprint_device_value(blueprint, simba_key)
        bank_comps = [entry for path, entry in parsed["comps_by_path"].items() if path.startswith(prefix)]
        if not bank_comps or simba_val is None:
            errors.append(
                diag(
                    "HARDWARE_PARITY_CAP_BANK",
                    net_rel,
                    1,
                    f"Missing capacitor bank '{prefix}*' for SIMBA '{simba_key}'.",
                    "Instantiate bulk, MLCC, and HF banks summing to locked capacitance.",
                )
            )
        else:
            total_f = sum(val for item in bank_comps if (val := comp_numeric_value(item)) is not None)
            if not rel_close(total_f, simba_val, tol):
                errors.append(
                    diag(
                        "HARDWARE_PARITY_CAP_SUM",
                        net_rel,
                        1,
                        f"Capacitor bank '{prefix}*' sum={total_f} F disagrees with SIMBA '{simba_key}'={simba_val} F.",
                        "Adjust bank counts in bom_locked.zen.",
                    )
                )
        bom_checked += 1

    ic_comp = lookup_comp(parsed, "CTRL.U_LM51770")
    ic_sub = blueprint_subsystem(blueprint, "U_LM51770")
    pins_checked = 0
    if ic_comp is None or ic_sub is None:
        errors.append(
            diag(
                "HARDWARE_PARITY_IC_MISSING",
                net_rel,
                1,
                "Missing U_LM51770 in Zener netlist ('CTRL.U_LM51770') or SIMBA-IR blueprint.",
                "Ensure LM51770_Controller.zen instantiates U_LM51770.",
            )
        )
        return {"ok": False, "bom_checked": bom_checked, "pins_checked": 0, "diagnostics": errors}

    nets_by_name = parsed["nets_by_name"]
    for unused_pin in LM51770_UNUSED_PINS:
        net_name = comp_pin_net(parsed, ic_comp, unused_pin)
        if net_name is not None and len(nets_by_name.get(net_name, [])) > 1:
            errors.append(
                diag(
                    "HARDWARE_PARITY_UNUSED_PIN",
                    net_rel,
                    1,
                    f"LM51770 unused pin '{unused_pin}' must not be shared on net '{net_name}'.",
                    "Leave NC pins omitted and tie HO1_LL/HO2_LL to NotConnected().",
                )
            )
        pins_checked += 1

    ic_pin_nets: dict[str, str] = {}
    for pin_name in LM51770_ACTIVE_PINS:
        net_name = comp_pin_net(parsed, ic_comp, pin_name)
        if not net_name or len(nets_by_name.get(net_name, [])) < 2:
            errors.append(
                diag(
                    "HARDWARE_PARITY_PIN_FLOATING",
                    net_rel,
                    1,
                    f"LM51770 active pin '{pin_name}' is floating or missing.",
                    f"Connect '{pin_name}' in {hw_rel}/LM51770_Controller.zen.",
                )
            )
        else:
            ic_pin_nets[pin_name] = net_name
        pins_checked += 1

    simba_bias = blueprint_pin_net(blueprint, "U_LM51770.BIAS")
    simba_vout = blueprint_pin_net(blueprint, "U_LM51770.VOUT")
    if simba_bias == simba_vout and ic_pin_nets.get("BIAS") != ic_pin_nets.get("VOUT"):
        errors.append(
            diag(
                "HARDWARE_PARITY_D01_BIAS",
                net_rel,
                1,
                "D-01 mismatch: SIMBA ties BIAS==VOUT, Zener differs.",
                "Connect U_LM51770.BIAS and U_LM51770.VOUT to internal VBUS.",
            )
        )

    if ic_pin_nets.get("EP") != ic_pin_nets.get("AGND"):
        errors.append(
            diag(
                "HARDWARE_PARITY_EP_GROUND",
                net_rel,
                1,
                "LM51770 PowerPAD EP must tie to AGND.",
                "Connect U_LM51770 EP to AGND.",
            )
        )

    if ic_pin_nets.get("AGND") == ic_pin_nets.get("PGND"):
        errors.append(
            diag(
                "HARDWARE_PARITY_STAR_GND",
                net_rel,
                1,
                "AGND and PGND_4SBB are shorted instead of split via NT_GND_4SBB.",
                "Separate AGND and PGND_4SBB and join via NT_GND_4SBB.",
            )
        )

    required_blocks = (
        "IN_PROT.J_IN",
        "IN_PROT.J_BAT",
        "IN_PROT.U_ORING",
        "IN_PROT.Q_ORING",
        "IN_PROT.U_BAT_RP",
        "IN_PROT.Q_BAT_RP",
        "PWR_4SBB.Q1_HO1",
        "PWR_4SBB.Q2_LO1",
        "PWR_4SBB.Q3_HO2",
        "PWR_4SBB.Q4_LO2",
        "PWR_BUCK.S_MAIN",
        "PWR_BUCK.U_GATE_DRV",
        "PWR_BUCK.D_FREE",
        "PWR_BUCK.D_CLAMP",
        "PWR_BUCK.U_INA_OCP",
        "PWR_BUCK.U_HW_CMP",
        "PWR_BUCK.J_OUT",
        "PWR_BUCK.NT_GND_BUCK",
        "CTRL.NT_GND_4SBB",
        "AUX.U_LDO_12V",
        "AUX.U_LDO_3V3",
        "MCU.U_MCU",
        "MCU.U_WDT",
        "MCU.J_CTRL",
    )
    for comp_path in required_blocks:
        if lookup_comp(parsed, comp_path) is None:
            errors.append(
                diag(
                    "HARDWARE_PARITY_COMP_MISSING",
                    net_rel,
                    1,
                    f"Missing required board component '{comp_path}'.",
                    f"Add '{comp_path}' in {hw_rel}/*.zen.",
                )
            )

    kelvin_checks = (
        ("PWR_4SBB.R_CS", "CTRL.R_DIFF1", "CTRL.R_DIFF2"),
        ("PWR_4SBB.R_ISNS", "LOOP3_CC.U_INA", "LOOP3_CC.U_INA"),
        ("PWR_BUCK.R_SHUNT_OCP", "PWR_BUCK.R_OCP_DIFF1", "PWR_BUCK.R_OCP_DIFF2"),
    )
    for shunt_path, tap1_path, tap2_path in kelvin_checks:
        shunt = lookup_comp(parsed, shunt_path)
        t1 = lookup_comp(parsed, tap1_path)
        t2 = lookup_comp(parsed, tap2_path)
        if shunt and t1 and t2:
            s1_net = comp_pin_net(parsed, shunt, "S1")
            s2_net = comp_pin_net(parsed, shunt, "S2")
            p1_net = comp_pin_net(parsed, shunt, "P1")
            p2_net = comp_pin_net(parsed, shunt, "P2")
            if not s1_net or not s2_net or s1_net == p1_net or s2_net == p2_net:
                errors.append(
                    diag(
                        "HARDWARE_PARITY_KELVIN_SHUNT",
                        net_rel,
                        1,
                        f"Kelvin shunt '{shunt_path}' shares sense pins with power pads.",
                        "Route S1/S2 as isolated Kelvin sense nets.",
                    )
                )

    nt_buck = lookup_comp(parsed, "PWR_BUCK.NT_GND_BUCK")
    if nt_buck:
        if comp_pin_net(parsed, nt_buck, "AGND") == comp_pin_net(parsed, nt_buck, "PGND"):
            errors.append(
                diag(
                    "HARDWARE_PARITY_STAR_GND_BUCK",
                    net_rel,
                    1,
                    "AGND and PGND_BUCK are shorted instead of split via NT_GND_BUCK.",
                    "Separate AGND and PGND_BUCK and join via NT_GND_BUCK.",
                )
            )

    return {
        "ok": len(errors) == 0,
        "bom_checked": bom_checked,
        "pins_checked": pins_checked,
        "diagnostics": errors,
    }
