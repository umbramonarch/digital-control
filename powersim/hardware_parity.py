from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

E96_MANTISSAS: tuple[int, ...] = (
    100, 102, 105, 107, 110, 113, 115, 118, 121, 124, 127, 130,
    133, 137, 140, 143, 147, 150, 154, 158, 162, 165, 169, 174,
    178, 182, 187, 191, 196, 200, 205, 210, 215, 221, 226, 232,
    237, 243, 249, 255, 261, 267, 274, 280, 287, 294, 301, 309,
    316, 324, 332, 340, 348, 357, 365, 374, 383, 392, 402, 412,
    422, 432, 442, 453, 464, 475, 487, 499, 511, 523, 536, 549,
    562, 576, 590, 604, 619, 634, 649, 665, 681, 698, 715, 732,
    750, 768, 787, 806, 825, 845, 866, 887, 909, 931, 953, 976,
)

SI_TIERS: tuple[tuple[str, int], ...] = (
    ("G", 9),
    ("M", 6),
    ("k", 3),
    ("", 0),
    ("m", -3),
    ("u", -6),
    ("n", -9),
    ("p", -12),
)

SI_PREFIX_EXP: dict[str, int] = {
    "p": -12,
    "n": -9,
    "u": -6,
    "\u00b5": -6,
    "\u03bc": -6,
    "m": -3,
    "k": 3,
    "K": 3,
    "M": 6,
    "G": 9,
}

UNIT_SUFFIXES: tuple[str, ...] = ("Ohm", "ohm", "OHM", "\u03a9", "Hz", "F", "H", "V", "A")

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


def _diag(code: str, file_path: str, line: int, message: str, fix_hint: str) -> dict[str, Any]:
    return {
        "code": code,
        "file": file_path,
        "line": line,
        "message": message,
        "fix_hint": fix_hint,
    }


def _ten_pow(exp: int) -> float:
    return float(10 ** exp) if exp >= 0 else 1.0 / float(10 ** (-exp))


def _format_number(scaled: float) -> str:
    rounded = round(scaled, 4)
    if abs(rounded - round(rounded)) < _ten_pow(-6):
        return str(int(round(rounded)))
    text = f"{rounded:.4f}".rstrip("0").rstrip(".")
    return text


def format_si(value: float, unit: str) -> str:
    val = float(value)
    if val == 0.0:
        return "0" + unit
    abs_val = abs(val)
    eps = 1.0 - _ten_pow(-9)
    for prefix, exp in SI_TIERS:
        factor = _ten_pow(exp)
        if abs_val >= factor * eps:
            return _format_number(val / factor) + prefix + unit
    prefix, exp = SI_TIERS[-1]
    return _format_number(val / _ten_pow(exp)) + prefix + unit


def parse_si_value(raw: str) -> float | None:
    text = raw.strip()
    if not text:
        return None
    for suffix in UNIT_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[: -len(suffix)].strip()
            break
    exp = 0
    if text and text[-1] in SI_PREFIX_EXP:
        exp = SI_PREFIX_EXP[text[-1]]
        text = text[:-1].strip()
    try:
        return float(text) * _ten_pow(exp)
    except ValueError:
        return None


def _nearest_e96(ohms: float) -> float:
    if ohms <= 0.0:
        return 0.0
    decade = int(math.floor(math.log10(ohms))) - 2
    scale = _ten_pow(decade)
    best_val = float(E96_MANTISSAS[0]) * scale
    best_err = abs(best_val - ohms)
    for dec_shift in (-1, 0, 1):
        s = _ten_pow(decade + dec_shift)
        for m in E96_MANTISSAS:
            cand = float(m) * s
            err = abs(cand - ohms)
            if err < best_err:
                best_err = err
                best_val = cand
    return best_val


def _spec_sha256(spec_lock: dict[str, Any]) -> str:
    payload = json.dumps(spec_lock.get("spec", {}), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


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
    r_cv_trim = _nearest_e96(1.0 / (1.0 / r_eq_boost - 1.0 / r_cv_bot))

    vref_2v5 = float(c_extra["ic_vcc_supply_v"]) * 0.5
    v_cc_ref = vref_2v5 - float(c_extra["cc_vref_v"])
    r_cc_ref_top = float(1000)
    r_cc_ref_bot = _nearest_e96(r_cc_ref_top * v_cc_ref / (vref_2v5 - v_cc_ref))
    r_cv_ref_bot = float(10000)
    r_cv_ref_top = _nearest_e96(r_cv_ref_bot * (vref_2v5 - v_cv_ref) / v_cv_ref)

    bom: dict[str, Any] = {
        "L1": format_si(float(plant["inductance_h"]), "H"),
        "R_CS": format_si(float(p_extra["r_cs_ohm"]), "Ohm"),
        "R_ISNS": format_si(float(p_extra["r_isns_ohm"]), "Ohm"),
        "C_IN_TOTAL": format_si(float(plant["battery_capacitance_f"]), "F"),
        "C_IN_BULK": format_si(float(c_in_bulk_uf) * _ten_pow(-6), "F"),
        "C_IN_BULK_QTY": c_in_bulk_qty,
        "C_IN_MLCC": format_si(float(c_in_mlcc_uf) * _ten_pow(-6), "F"),
        "C_IN_MLCC_QTY": c_in_mlcc_qty,
        "C_IN_HF": format_si(float(c_in_hf_uf) * _ten_pow(-6), "F"),
        "C_IN_HF_QTY": c_in_hf_qty,
        "C_OUT_TOTAL": format_si(float(plant["bus_capacitance_f"]), "F"),
        "C_OUT_BULK": format_si(float(c_out_bulk_uf) * _ten_pow(-6), "F"),
        "C_OUT_BULK_QTY": c_out_bulk_qty,
        "C_OUT_MLCC": format_si(float(c_out_mlcc_uf) * _ten_pow(-6), "F"),
        "C_OUT_MLCC_QTY": c_out_mlcc_qty,
        "C_OUT_HF": format_si(float(c_out_hf_uf) * _ten_pow(-6), "F"),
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
        "C_BYPASS_IC": format_si(float(100) * _ten_pow(-9), "F"),
        "C_VREF_BYP": format_si(float(1) * _ten_pow(-6), "F"),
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

    return _spec_sha256(spec_lock), bom, meta


def _zen_repr(value: Any) -> str:
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def render_bom_locked_zen(spec_lock: dict[str, Any]) -> str:
    sha, bom, meta = compute_locked_bom(spec_lock)
    lines = [
        f"SPEC_LOCK_SHA256 = {_zen_repr(sha)}",
        "",
        "BOARD_META = {",
    ]
    for key, val in meta.items():
        lines.append(f"    {_zen_repr(key)}: {_zen_repr(val)},")
    lines.extend(["}", "", "BOM = {"])
    for key, val in bom.items():
        lines.append(f"    {_zen_repr(key)}: {_zen_repr(val)},")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _tokenize_sexp(text: str) -> list[str]:
    tokens: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch in ("(", ")"):
            tokens.append(ch)
            i += 1
        elif ch == '"':
            buf: list[str] = []
            i += 1
            while i < n:
                c = text[i]
                if c == "\\" and i + 1 < n:
                    buf.append(text[i + 1])
                    i += 2
                elif c == '"':
                    i += 1
                    break
                else:
                    buf.append(c)
                    i += 1
            tokens.append('"' + "".join(buf) + '"')
        else:
            start = i
            while i < n and not text[i].isspace() and text[i] not in ("(", ")"):
                i += 1
            tokens.append(text[start:i])
    return tokens


def _parse_sexp(text: str) -> Any:
    tokens = _tokenize_sexp(text)
    stack: list[list[Any]] = [[]]
    for tok in tokens:
        if tok == "(":
            node: list[Any] = []
            stack[-1].append(node)
            stack.append(node)
        elif tok == ")":
            if len(stack) > 1:
                stack.pop()
        elif len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
            stack[-1].append(tok[1:-1])
        else:
            stack[-1].append(tok)
    return stack[0][0] if stack[0] else []


def _find_child(node: list[Any], tag: str) -> list[Any] | None:
    for item in node[1:]:
        if isinstance(item, list) and item and item[0] == tag:
            return item
    return None


def _find_children(node: list[Any], tag: str) -> list[list[Any]]:
    return [item for item in node[1:] if isinstance(item, list) and item and item[0] == tag]


def parse_kicad_netlist(net_path: Path) -> dict[str, Any]:
    root = _parse_sexp(net_path.read_text(encoding="utf-8"))
    components_node = _find_child(root, "components") or []
    libparts_node = _find_child(root, "libparts") or []
    nets_node = _find_child(root, "nets") or []

    libpart_pins: dict[str, dict[str, str]] = {}
    for lp in _find_children(libparts_node, "libpart"):
        part_node = _find_child(lp, "part")
        part_name = str(part_node[1]) if part_node and len(part_node) > 1 else ""
        pins_node = _find_child(lp, "pins") or []
        pin_map: dict[str, str] = {}
        for pin in _find_children(pins_node, "pin"):
            num_node = _find_child(pin, "num")
            name_node = _find_child(pin, "name")
            if num_node and name_node and len(num_node) > 1 and len(name_node) > 1:
                pin_map[str(num_node[1])] = str(name_node[1])
        libpart_pins[part_name] = pin_map

    comps_by_ref: dict[str, dict[str, Any]] = {}
    comps_by_path: dict[str, dict[str, Any]] = {}
    for comp in _find_children(components_node, "comp"):
        ref_node = _find_child(comp, "ref")
        val_node = _find_child(comp, "value")
        fp_node = _find_child(comp, "footprint")
        ls_node = _find_child(comp, "libsource")
        sp_node = _find_child(comp, "sheetpath")
        ref = str(ref_node[1]) if ref_node and len(ref_node) > 1 else ""
        value = str(val_node[1]) if val_node and len(val_node) > 1 else ""
        footprint = str(fp_node[1]) if fp_node and len(fp_node) > 1 else ""
        part = ""
        if ls_node:
            p_child = _find_child(ls_node, "part")
            if p_child and len(p_child) > 1:
                part = str(p_child[1])
        sheet_path = ""
        if sp_node:
            n_child = _find_child(sp_node, "names")
            if n_child and len(n_child) > 1:
                sheet_path = str(n_child[1])
        props: dict[str, str] = {}
        for prop in _find_children(comp, "property"):
            pn = _find_child(prop, "name")
            pv = _find_child(prop, "value")
            if pn and pv and len(pn) > 1 and len(pv) > 1:
                props[str(pn[1])] = str(pv[1])
        entry = {
            "ref": ref,
            "value": value,
            "footprint": footprint,
            "part": part,
            "path": sheet_path,
            "props": props,
            "pin_names": libpart_pins.get(part, {}),
        }
        comps_by_ref[ref] = entry
        if sheet_path:
            comps_by_path[sheet_path] = entry

    nets_by_name: dict[str, list[tuple[str, str, str]]] = {}
    pin_to_net: dict[tuple[str, str], str] = {}
    for net in _find_children(nets_node, "net"):
        name_node = _find_child(net, "name")
        net_name = str(name_node[1]) if name_node and len(name_node) > 1 else ""
        nodes: list[tuple[str, str, str]] = []
        for nd in _find_children(net, "node"):
            r_node = _find_child(nd, "ref")
            p_node = _find_child(nd, "pin")
            if r_node and p_node and len(r_node) > 1 and len(p_node) > 1:
                ref = str(r_node[1])
                pnum = str(p_node[1])
                comp_entry = comps_by_ref.get(ref, {})
                pname = comp_entry.get("pin_names", {}).get(pnum, pnum)
                nodes.append((ref, pnum, pname))
                pin_to_net[(ref, pnum)] = net_name
                pin_to_net[(ref, pname)] = net_name
        nets_by_name[net_name] = nodes

    return {
        "comps_by_ref": comps_by_ref,
        "comps_by_path": comps_by_path,
        "nets_by_name": nets_by_name,
        "pin_to_net": pin_to_net,
    }


def _lookup_comp(parsed: dict[str, Any], path_prefix: str) -> dict[str, Any] | None:
    by_path = parsed["comps_by_path"]
    if path_prefix in by_path:
        return by_path[path_prefix]
    for suffix in (".R", ".C", ".L"):
        if (path_prefix + suffix) in by_path:
            return by_path[path_prefix + suffix]
    for path, entry in by_path.items():
        if path.startswith(path_prefix + "."):
            return entry
    return None


def _comp_numeric_value(entry: dict[str, Any]) -> float | None:
    props = entry.get("props", {})
    for key in ("resistance", "capacitance", "inductance", "value"):
        if key in props:
            val = parse_si_value(props[key])
            if val is not None:
                return val
    return parse_si_value(entry.get("value", ""))


def _comp_pin_net(parsed: dict[str, Any], entry: dict[str, Any], pin_key: str) -> str | None:
    return parsed["pin_to_net"].get((entry["ref"], pin_key))


def _blueprint_device_value(blueprint: Any, key: str) -> float | None:
    for dev in blueprint.devices:
        if dev.key == key:
            raw = dev.parameters.get("Value")
            if raw is not None:
                return float(raw)
    return None


def _blueprint_subsystem(blueprint: Any, key: str) -> Any | None:
    for sub in blueprint.subsystems:
        if sub.key == key:
            return sub
    return None


def _blueprint_pin_net(blueprint: Any, endpoint: str) -> str | None:
    for net in blueprint.nets:
        if endpoint in net.endpoints:
            return net.key
    return None


def _rel_close(actual: float, expected: float, rel_tol: float) -> bool:
    if expected == 0.0:
        return actual == 0.0
    return abs(actual - expected) <= abs(expected) * rel_tol


def audit_hardware_parity(
    repo_root: Path,
    spec_lock: dict[str, Any],
    blueprint: Any,
    fix_lock: bool = False,
) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    hw_dir = repo_root / "hardware"
    bom_path = hw_dir / "bom_locked.zen"
    board_path = hw_dir / "board.zen"
    net_path = hw_dir / "eda" / "default.net"

    expected_bom_text = render_bom_locked_zen(spec_lock)
    if fix_lock and hw_dir.is_dir():
        bom_path.write_text(expected_bom_text, encoding="utf-8")

    if not board_path.is_file():
        return {"ok": True, "bom_checked": 0, "pins_checked": 0, "diagnostics": []}

    if not bom_path.is_file() or bom_path.read_text(encoding="utf-8") != expected_bom_text:
        errors.append(
            _diag(
                "HARDWARE_BOM_STALE",
                "hardware/bom_locked.zen",
                1,
                "hardware/bom_locked.zen is missing or out of sync with projects/lm51770_4sbb/lock/spec.lock.json.",
                "Run 'powersim check --fix-lock' to regenerate hardware/bom_locked.zen.",
            )
        )

    if not net_path.is_file():
        errors.append(
            _diag(
                "HARDWARE_NETLIST_MISSING",
                "hardware/eda/default.net",
                1,
                "Zener netlist hardware/eda/default.net is missing.",
                "Run 'pcb apply --no-open hardware/board.zen' to generate hardware/eda/default.net.",
            )
        )
        return {"ok": False, "bom_checked": 0, "pins_checked": 0, "diagnostics": errors}

    parsed = parse_kicad_netlist(net_path)
    tol = 1.0 / float(100)
    bom_checked = 0

    for simba_key, zener_path in ONE_TO_ONE_PASSIVES:
        simba_val = _blueprint_device_value(blueprint, simba_key)
        if simba_val is None:
            errors.append(
                _diag(
                    "HARDWARE_PARITY_SIMBA_MISSING",
                    "hardware/eda/default.net",
                    1,
                    f"SIMBA-IR blueprint missing expected device '{simba_key}'.",
                    "Check catalog plant/AFE builder against ONE_TO_ONE_PASSIVES.",
                )
            )
            continue
        comp = _lookup_comp(parsed, zener_path)
        if comp is None:
            errors.append(
                _diag(
                    "HARDWARE_PARITY_BOM_MISSING",
                    "hardware/eda/default.net",
                    1,
                    f"Zener netlist missing component '{zener_path}' (SIMBA '{simba_key}').",
                    f"Add component '{zener_path}' in hardware/*.zen and rebuild.",
                )
            )
            continue
        zener_val = _comp_numeric_value(comp)
        if zener_val is None or not _rel_close(zener_val, simba_val, tol):
            errors.append(
                _diag(
                    "HARDWARE_PARITY_VALUE_MISMATCH",
                    "hardware/eda/default.net",
                    1,
                    f"Value mismatch on '{zener_path}' ({comp['ref']}): Zener={comp['value']} ({zener_val}) vs SIMBA '{simba_key}'={simba_val}.",
                    "Bind component value to BOM in hardware/bom_locked.zen.",
                )
            )
        bom_checked += 1

    for simba_key, prefix in (("C_IN", "PWR.C_IN_"), ("C_OUT", "PWR.C_OUT_")):
        simba_val = _blueprint_device_value(blueprint, simba_key)
        bank_comps = [
            entry for path, entry in parsed["comps_by_path"].items() if path.startswith(prefix)
        ]
        if not bank_comps or simba_val is None:
            errors.append(
                _diag(
                    "HARDWARE_PARITY_CAP_BANK",
                    "hardware/eda/default.net",
                    1,
                    f"Missing capacitor bank '{prefix}*' for SIMBA '{simba_key}'.",
                    "Instantiate bulk, MLCC, and HF decoupling banks summing to locked capacitance.",
                )
            )
        else:
            total_f = 0.0
            for item in bank_comps:
                val = _comp_numeric_value(item)
                if val is not None:
                    total_f += val
            if not _rel_close(total_f, simba_val, tol):
                errors.append(
                    _diag(
                        "HARDWARE_PARITY_CAP_SUM",
                        "hardware/eda/default.net",
                        1,
                        f"Capacitor bank '{prefix}*' sum={total_f} F disagrees with SIMBA '{simba_key}'={simba_val} F.",
                        "Adjust bank counts in bom_locked.zen / PowerStage.zen.",
                    )
                )
        bom_checked += 1

    ic_comp = _lookup_comp(parsed, "CTRL.U_LM51770")
    ic_sub = _blueprint_subsystem(blueprint, "U_LM51770")
    pins_checked = 0
    if ic_comp is None or ic_sub is None:
        errors.append(
            _diag(
                "HARDWARE_PARITY_IC_MISSING",
                "hardware/eda/default.net",
                1,
                "Missing U_LM51770 in Zener netlist ('CTRL.U_LM51770') or SIMBA-IR blueprint.",
                "Ensure LM51770_Controller.zen instantiates U_LM51770.",
            )
        )
        return {"ok": False, "bom_checked": bom_checked, "pins_checked": 0, "diagnostics": errors}

    nets_by_name = parsed["nets_by_name"]

    for unused_pin in LM51770_UNUSED_PINS:
        net_name = _comp_pin_net(parsed, ic_comp, unused_pin)
        if net_name is not None and len(nets_by_name.get(net_name, [])) > 1:
            errors.append(
                _diag(
                    "HARDWARE_PARITY_UNUSED_PIN",
                    "hardware/eda/default.net",
                    1,
                    f"LM51770 unused/NC pin '{unused_pin}' must not be shared on net '{net_name}'.",
                    "Leave NC pins omitted and tie HO1_LL/HO2_LL to NotConnected().",
                )
            )
        pins_checked += 1

    ic_pin_nets: dict[str, str] = {}
    for pin_name in LM51770_ACTIVE_PINS:
        net_name = _comp_pin_net(parsed, ic_comp, pin_name)
        if not net_name or len(nets_by_name.get(net_name, [])) < 2:
            errors.append(
                _diag(
                    "HARDWARE_PARITY_PIN_FLOATING",
                    "hardware/eda/default.net",
                    1,
                    f"LM51770 active pin '{pin_name}' is floating or missing in hardware/eda/default.net.",
                    f"Connect '{pin_name}' in hardware/LM51770_Controller.zen.",
                )
            )
        else:
            ic_pin_nets[pin_name] = net_name
        pins_checked += 1

    simba_bias = _blueprint_pin_net(blueprint, "U_LM51770.BIAS")
    simba_vout = _blueprint_pin_net(blueprint, "U_LM51770.VOUT")
    if simba_bias == simba_vout and ic_pin_nets.get("BIAS") != ic_pin_nets.get("VOUT"):
        errors.append(
            _diag(
                "HARDWARE_PARITY_D01_BIAS",
                "hardware/eda/default.net",
                1,
                f"D-01 mismatch: SIMBA ties BIAS==VOUT, Zener has BIAS='{ic_pin_nets.get('BIAS')}' vs VOUT='{ic_pin_nets.get('VOUT')}'.",
                "Connect U_LM51770.BIAS and U_LM51770.VOUT to VBUS.",
            )
        )

    if ic_pin_nets.get("EP") != ic_pin_nets.get("AGND"):
        errors.append(
            _diag(
                "HARDWARE_PARITY_EP_GROUND",
                "hardware/eda/default.net",
                1,
                f"LM51770 PowerPAD EP ('{ic_pin_nets.get('EP')}') must tie to AGND ('{ic_pin_nets.get('AGND')}').",
                "Connect U_LM51770 Pin 39 EP to AGND per TI SNVSCL2A p.5.",
            )
        )

    if ic_pin_nets.get("AGND") == ic_pin_nets.get("PGND"):
        errors.append(
            _diag(
                "HARDWARE_PARITY_STAR_GND",
                "hardware/eda/default.net",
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
        comp = _lookup_comp(parsed, comp_path)
        if comp is None:
            errors.append(
                _diag(
                    "HARDWARE_PARITY_COMP_MISSING",
                    "hardware/eda/default.net",
                    1,
                    f"Missing required board component '{comp_path}'.",
                    f"Add '{comp_path}' in hardware/*.zen.",
                )
            )
            continue
        actual_net = _comp_pin_net(parsed, comp, pin_key)
        if actual_net != expected_net:
            errors.append(
                _diag(
                    "HARDWARE_PARITY_PIN_NET",
                    "hardware/eda/default.net",
                    1,
                    f"Connectivity mismatch on {comp_path}.{pin_key} ({comp['ref']}): net='{actual_net}', expected='{expected_net}'.",
                    "Fix pin wiring in hardware/*.zen to match SIMBA-IR netlist.",
                )
            )

    r_cs = _lookup_comp(parsed, "PWR.R_CS")
    l1 = _lookup_comp(parsed, "PWR.L1")
    r_d1 = _lookup_comp(parsed, "CTRL.R_DIFF1")
    r_d2 = _lookup_comp(parsed, "CTRL.R_DIFF2")
    if r_cs and l1 and _comp_pin_net(parsed, r_cs, "P2") != _comp_pin_net(parsed, l1, "P1"):
        errors.append(
            _diag(
                "HARDWARE_PARITY_PIN_NET",
                "hardware/eda/default.net",
                1,
                "R_CS.P2 must connect to L1.P1 (CS_L node).",
                "Connect R_CS.P2 and L1.P1 to CS_L in PowerStage.zen.",
            )
        )
    if r_cs and r_d1 and _comp_pin_net(parsed, r_cs, "S1") != _comp_pin_net(parsed, r_d1, "1"):
        errors.append(
            _diag(
                "HARDWARE_PARITY_KELVIN_CS",
                "hardware/eda/default.net",
                1,
                "R_CS.S1 Kelvin tap must connect exclusively to R_DIFF1.1.",
                "Wire R_CS.S1 to SW1_K and feed R_DIFF1.P1 from SW1_K.",
            )
        )
    if r_cs and r_d2 and _comp_pin_net(parsed, r_cs, "S2") != _comp_pin_net(parsed, r_d2, "1"):
        errors.append(
            _diag(
                "HARDWARE_PARITY_KELVIN_CS",
                "hardware/eda/default.net",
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
