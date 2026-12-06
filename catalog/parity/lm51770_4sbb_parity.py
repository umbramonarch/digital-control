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
    ("L1", "PWR.L1"),
    ("R_CS", "PWR.R_CS"),
    ("R_ISNS", "PWR.R_ISNS"),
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

    c_in_uf = int(round(float(plant["battery_capacitance_f"]) * float(10 ** 6)))
    c_out_uf = int(round(float(plant["bus_capacitance_f"]) * float(10 ** 6)))

    c_in_mlcc_uf = 22
    c_in_mlcc_qty = 3
    c_in_hf_uf = 1
    c_in_hf_qty = 4
    c_in_bulk_qty = 1
    c_in_bulk_uf = c_in_uf - c_in_mlcc_uf * c_in_mlcc_qty - c_in_hf_uf * c_in_hf_qty

    c_out_mlcc_uf = 22
    c_out_mlcc_qty = 5
    c_out_hf_uf = 1
    c_out_hf_qty = 10
    c_out_bulk_qty = 2
    c_out_bulk_uf = (c_out_uf - c_out_mlcc_uf * c_out_mlcc_qty - c_out_hf_uf * c_out_hf_qty) // c_out_bulk_qty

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
        "C_IN_TOTAL": format_si(float(plant["battery_capacitance_f"]), "F"),
        "C_IN_BULK": format_si(float(c_in_bulk_uf) * ten_pow(-6), "F"),
        "C_IN_BULK_QTY": c_in_bulk_qty,
        "C_IN_MLCC": format_si(float(c_in_mlcc_uf) * ten_pow(-6), "F"),
        "C_IN_MLCC_QTY": c_in_mlcc_qty,
        "C_IN_HF": format_si(float(c_in_hf_uf) * ten_pow(-6), "F"),
        "C_IN_HF_QTY": c_in_hf_qty,
        "C_OUT_TOTAL": format_si(float(plant["bus_capacitance_f"]), "F"),
        "C_OUT_BULK": format_si(float(c_out_bulk_uf) * ten_pow(-6), "F"),
        "C_OUT_BULK_QTY": c_out_bulk_qty,
        "C_OUT_MLCC": format_si(float(c_out_mlcc_uf) * ten_pow(-6), "F"),
        "C_OUT_MLCC_QTY": c_out_mlcc_qty,
        "C_OUT_HF": format_si(float(c_out_hf_uf) * ten_pow(-6), "F"),
        "C_OUT_HF_QTY": c_out_hf_qty,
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
        "R_PULLUP_LOGIC": format_si(float(10000), "Ohm"),
        "C_BYPASS_IC": format_si(float(100) * ten_pow(-9), "F"),
        "C_VREF_BYP": format_si(float(1) * ten_pow(-6), "F"),
    }

    meta: dict[str, Any] = {
        "PROJECT_ID": str(spec["id"]),
        "SILICON_VARIANT": str(elec["extra"]["silicon_variant"]),
        "PORT_ORIENTATION": str(elec["port_orientation"]),
        "BIAS_CONNECTION": str(elec["extra"]["bias_connection"]),
        "CC_ARCHITECTURE": str(c_extra["cc_architecture"]),
        "MODE_STRAP": str(c_extra["mode_strap"]),
        "SYNC_STRAP": str(c_extra["sync_strap"]),
        "F_SW": format_si(float(elec["switching_frequency_hz"]), "Hz"),
        "V_BAT_FLOAT": format_si(float(bat["float_voltage_v"]), "V"),
        "V_BAT_BOOST": format_si(float(bat["max_charge_voltage_v"]), "V"),
        "I_CHG_MAX": format_si(float(bat["max_charge_current_a"]), "A"),
        "I_DIS_MAX": format_si(float(bus["max_discharge_current_a"]), "A"),
        "INA_GAIN_V_PER_V": int(round(float(c_extra["ina_gain_v_per_v"]))),
    }

    return spec_sha256(spec_lock), bom, meta


def render_lm51770_bom_locked_zen(spec_lock: dict[str, Any]) -> str:
    sha, bom, meta = compute_locked_bom(spec_lock)
    return render_bom_zen(sha, bom, meta)


def audit_lm51770_4sbb_parity(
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

    expected_bom_text = render_lm51770_bom_locked_zen(spec_lock)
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

    for simba_key, zener_path in ONE_TO_ONE_PASSIVES:
        simba_val = blueprint_device_value(blueprint, simba_key)
        if simba_val is None:
            errors.append(
                diag(
                    "HARDWARE_PARITY_SIMBA_MISSING",
                    net_rel,
                    1,
                    f"SIMBA-IR blueprint missing expected device '{simba_key}'.",
                    "Check catalog plant/AFE builder against ONE_TO_ONE_PASSIVES.",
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
                    f"Add component '{zener_path}' in {hw_rel}/*.zen and rebuild.",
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
                    f"Value mismatch on '{zener_path}' ({comp['ref']}): Zener={comp['value']} ({zener_val}) vs SIMBA '{simba_key}'={simba_val}.",
                    f"Bind component value to BOM in {bom_rel}.",
                )
            )
        bom_checked += 1

    for simba_key, prefix in (("C_IN", "PWR.C_IN_"), ("C_OUT", "PWR.C_OUT_")):
        simba_val = blueprint_device_value(blueprint, simba_key)
        bank_comps = [
            entry for path, entry in parsed["comps_by_path"].items() if path.startswith(prefix)
        ]
        if not bank_comps or simba_val is None:
            errors.append(
                diag(
                    "HARDWARE_PARITY_CAP_BANK",
                    net_rel,
                    1,
                    f"Missing capacitor bank '{prefix}*' for SIMBA '{simba_key}'.",
                    "Instantiate bulk, MLCC, and HF decoupling banks summing to locked capacitance.",
                )
            )
        else:
            total_f = 0.0
            for item in bank_comps:
                val = comp_numeric_value(item)
                if val is not None:
                    total_f += val
            if not rel_close(total_f, simba_val, tol):
                errors.append(
                    diag(
                        "HARDWARE_PARITY_CAP_SUM",
                        net_rel,
                        1,
                        f"Capacitor bank '{prefix}*' sum={total_f} F disagrees with SIMBA '{simba_key}'={simba_val} F.",
                        "Adjust bank counts in bom_locked.zen / PowerStage.zen.",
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
                    f"LM51770 unused/NC pin '{unused_pin}' must not be shared on net '{net_name}'.",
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
                    f"LM51770 active pin '{pin_name}' is floating or missing in {net_rel}.",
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
                f"D-01 mismatch: SIMBA ties BIAS==VOUT, Zener has BIAS='{ic_pin_nets.get('BIAS')}' vs VOUT='{ic_pin_nets.get('VOUT')}'.",
                "Connect U_LM51770.BIAS and U_LM51770.VOUT to VBUS.",
            )
        )

    if ic_pin_nets.get("EP") != ic_pin_nets.get("AGND"):
        errors.append(
            diag(
                "HARDWARE_PARITY_EP_GROUND",
                net_rel,
                1,
                f"LM51770 PowerPAD EP ('{ic_pin_nets.get('EP')}') must tie to AGND ('{ic_pin_nets.get('AGND')}').",
                "Connect U_LM51770 Pin 39 EP to AGND per TI SNVSCL2A p.5.",
            )
        )

    if ic_pin_nets.get("AGND") == ic_pin_nets.get("PGND"):
        errors.append(
            diag(
                "HARDWARE_PARITY_STAR_GND",
                net_rel,
                1,
                "AGND and PGND are shorted into one net instead of split via single-point star net-tie.",
                "Separate AGND and PGND and join them exclusively via NT_GND.",
            )
        )

    connectivity_checks: tuple[tuple[str, str, str], ...] = (
        ("CTRL.NT_GND", "AGND", ic_pin_nets.get("AGND", "")),
        ("CTRL.NT_GND", "PGND", ic_pin_nets.get("PGND", "")),
        ("PWR.Q1_HO1", "G", ic_pin_nets.get("HO1", "")),
        ("PWR.Q1_HO1", "D", ic_pin_nets.get("VIN", "")),
        ("PWR.Q1_HO1", "S", ic_pin_nets.get("SW1", "")),
        ("PWR.Q2_LO1", "G", ic_pin_nets.get("LO1", "")),
        ("PWR.Q2_LO1", "D", ic_pin_nets.get("SW1", "")),
        ("PWR.Q2_LO1", "S", ic_pin_nets.get("PGND", "")),
        ("PWR.Q3_HO2", "G", ic_pin_nets.get("HO2", "")),
        ("PWR.Q3_HO2", "D", ic_pin_nets.get("VOUT", "")),
        ("PWR.Q3_HO2", "S", ic_pin_nets.get("SW2", "")),
        ("PWR.Q4_LO2", "G", ic_pin_nets.get("LO2", "")),
        ("PWR.Q4_LO2", "D", ic_pin_nets.get("SW2", "")),
        ("PWR.Q4_LO2", "S", ic_pin_nets.get("PGND", "")),
        ("PWR.R_CS", "P1", ic_pin_nets.get("SW1", "")),
        ("PWR.L1", "P2", ic_pin_nets.get("SW2", "")),
        ("PWR.R_ISNS", "P2", ic_pin_nets.get("VIN", "")),
        ("PWR.R_ISNS", "S1", ic_pin_nets.get("ISNSP", "")),
        ("PWR.R_ISNS", "S2", ic_pin_nets.get("ISNSN", "")),
        ("LOOP3_CC.U_INA", "INP", ic_pin_nets.get("ISNSP", "")),
        ("LOOP3_CC.U_INA", "INN", ic_pin_nets.get("ISNSN", "")),
        ("LOOP4_CV.D_OVERRIDE", "K", ic_pin_nets.get("COMP", "")),
        ("CTRL.C_VCC", "1", ic_pin_nets.get("VCC", "")),
        ("CTRL.C_VCC", "2", ic_pin_nets.get("PGND", "")),
        ("CTRL.C_BST1", "1", ic_pin_nets.get("HB1", "")),
        ("CTRL.C_BST1", "2", ic_pin_nets.get("SW1", "")),
        ("CTRL.C_BST2", "1", ic_pin_nets.get("HB2", "")),
        ("CTRL.C_BST2", "2", ic_pin_nets.get("SW2", "")),
        ("CTRL.R_FB_TOP", "1", ic_pin_nets.get("VOUT", "")),
        ("CTRL.R_FB_TOP", "2", ic_pin_nets.get("FB", "")),
        ("CTRL.R_FB_BOT", "1", ic_pin_nets.get("FB", "")),
        ("CTRL.R_FB_BOT", "2", ic_pin_nets.get("AGND", "")),
        ("CTRL.R_C1", "1", ic_pin_nets.get("COMP", "")),
        ("CTRL.C_C2", "1", ic_pin_nets.get("COMP", "")),
        ("CTRL.C_C2", "2", ic_pin_nets.get("AGND", "")),
        ("CTRL.R_RT", "1", ic_pin_nets.get("RT", "")),
        ("CTRL.R_SLOPE", "1", ic_pin_nets.get("SLOPE", "")),
        ("CTRL.R_CFG", "1", ic_pin_nets.get("CFG", "")),
        ("CTRL.C_SS", "1", ic_pin_nets.get("SS/ATRK", "")),
        ("CTRL.R_UVLO_TOP", "1", ic_pin_nets.get("VIN", "")),
        ("CTRL.R_UVLO_TOP", "2", ic_pin_nets.get("EN/UVLO", "")),
        ("CTRL.R_UVLO_BOT", "1", ic_pin_nets.get("EN/UVLO", "")),
        ("CTRL.R_DIFF1", "2", ic_pin_nets.get("CSA", "")),
        ("CTRL.R_DIFF2", "2", ic_pin_nets.get("CSB", "")),
        ("CTRL.C_DIFF", "1", ic_pin_nets.get("CSA", "")),
        ("CTRL.C_DIFF", "2", ic_pin_nets.get("CSB", "")),
        ("CTRL.R_NFLT_PU", "1", ic_pin_nets.get("VCC", "")),
        ("CTRL.R_NFLT_PU", "2", ic_pin_nets.get("nFLT", "")),
        ("CTRL.R_IMON", "1", ic_pin_nets.get("IMONOUT", "")),
        ("CTRL.C_IMON2", "1", ic_pin_nets.get("IMONOUT", "")),
    )

    for comp_path, pin_key, expected_net in connectivity_checks:
        comp = lookup_comp(parsed, comp_path)
        if comp is None:
            errors.append(
                diag(
                    "HARDWARE_PARITY_COMP_MISSING",
                    net_rel,
                    1,
                    f"Missing required board component '{comp_path}'.",
                    f"Add '{comp_path}' in {hw_rel}/*.zen.",
                )
            )
            continue
        actual_net = comp_pin_net(parsed, comp, pin_key)
        if actual_net != expected_net:
            errors.append(
                diag(
                    "HARDWARE_PARITY_PIN_NET",
                    net_rel,
                    1,
                    f"Connectivity mismatch on {comp_path}.{pin_key} ({comp['ref']}): net='{actual_net}', expected='{expected_net}'.",
                    f"Fix pin wiring in {hw_rel}/*.zen to match SIMBA-IR netlist.",
                )
            )

    r_cs = lookup_comp(parsed, "PWR.R_CS")
    l1 = lookup_comp(parsed, "PWR.L1")
    r_d1 = lookup_comp(parsed, "CTRL.R_DIFF1")
    r_d2 = lookup_comp(parsed, "CTRL.R_DIFF2")
    if r_cs and l1 and comp_pin_net(parsed, r_cs, "P2") != comp_pin_net(parsed, l1, "P1"):
        errors.append(
            diag(
                "HARDWARE_PARITY_PIN_NET",
                net_rel,
                1,
                "R_CS.P2 must connect to L1.P1 (CS_L node).",
                "Connect R_CS.P2 and L1.P1 to CS_L in PowerStage.zen.",
            )
        )
    if r_cs and r_d1 and comp_pin_net(parsed, r_cs, "S1") != comp_pin_net(parsed, r_d1, "1"):
        errors.append(
            diag(
                "HARDWARE_PARITY_KELVIN_CS",
                net_rel,
                1,
                "R_CS.S1 Kelvin tap must connect exclusively to R_DIFF1.1.",
                "Wire R_CS.S1 to SW1_K and feed R_DIFF1.P1 from SW1_K.",
            )
        )
    if r_cs and r_d2 and comp_pin_net(parsed, r_cs, "S2") != comp_pin_net(parsed, r_d2, "1"):
        errors.append(
            diag(
                "HARDWARE_PARITY_KELVIN_CS",
                net_rel,
                1,
                "R_CS.S2 Kelvin tap must connect exclusively to R_DIFF2.1.",
                "Wire R_CS.S2 to CS_L_K and feed R_DIFF2.P1 from CS_L_K.",
            )
        )

    return {
        "ok": len(errors) == 0,
        "bom_checked": bom_checked,
        "pins_checked": pins_checked,
        "connectivity_checked": len(connectivity_checks) + 3,
        "diagnostics": errors,
    }
