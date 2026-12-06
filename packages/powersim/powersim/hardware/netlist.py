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


def diag(code: str, file_path: str, line: int, message: str, fix_hint: str) -> dict[str, Any]:
    return {
        "code": code,
        "file": file_path,
        "line": line,
        "message": message,
        "fix_hint": fix_hint,
    }


def ten_pow(exp: int) -> float:
    return float(10 ** exp) if exp >= 0 else 1.0 / float(10 ** (-exp))


def _format_number(scaled: float) -> str:
    rounded = round(scaled, 4)
    if abs(rounded - round(rounded)) < ten_pow(-6):
        return str(int(round(rounded)))
    return f"{rounded:.4f}".rstrip("0").rstrip(".")


def format_si(value: float, unit: str) -> str:
    val = float(value)
    if val == 0.0:
        return "0" + unit
    abs_val = abs(val)
    eps = 1.0 - ten_pow(-9)
    for prefix, exp in SI_TIERS:
        factor = ten_pow(exp)
        if abs_val >= factor * eps:
            return _format_number(val / factor) + prefix + unit
    prefix, exp = SI_TIERS[-1]
    return _format_number(val / ten_pow(exp)) + prefix + unit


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
        return float(text) * ten_pow(exp)
    except ValueError:
        return None


def nearest_e96(ohms: float) -> float:
    if ohms <= 0.0:
        return 0.0
    decade = int(math.floor(math.log10(ohms))) - 2
    scale = ten_pow(decade)
    best_val = float(E96_MANTISSAS[0]) * scale
    best_err = abs(best_val - ohms)
    for dec_shift in (-1, 0, 1):
        s = ten_pow(decade + dec_shift)
        for m in E96_MANTISSAS:
            cand = float(m) * s
            err = abs(cand - ohms)
            if err < best_err:
                best_err = err
                best_val = cand
    return best_val


def spec_sha256(spec_lock: dict[str, Any]) -> str:
    payload = json.dumps(spec_lock.get("spec", {}), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _zen_repr(value: Any) -> str:
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def render_bom_locked_zen(sha: str, bom: dict[str, Any], meta: dict[str, Any]) -> str:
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


def parse_sexp(text: str) -> Any:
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


def _parse_sexp(text: str) -> Any:
    return parse_sexp(text)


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


def lookup_comp(parsed: dict[str, Any], path_prefix: str) -> dict[str, Any] | None:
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


def comp_numeric_value(entry: dict[str, Any]) -> float | None:
    props = entry.get("props", {})
    for key in ("resistance", "capacitance", "inductance", "value"):
        if key in props:
            val = parse_si_value(props[key])
            if val is not None:
                return val
    return parse_si_value(entry.get("value", ""))


def comp_pin_net(parsed: dict[str, Any], entry: dict[str, Any], pin_key: str) -> str | None:
    return parsed["pin_to_net"].get((entry["ref"], pin_key))


def blueprint_device_value(blueprint: Any, key: str) -> float | None:
    for dev in blueprint.devices:
        if dev.key == key:
            raw = dev.parameters.get("Value")
            if raw is not None:
                return float(raw)
    return None


def blueprint_subsystem(blueprint: Any, key: str) -> Any | None:
    for sub in blueprint.subsystems:
        if sub.key == key:
            return sub
    return None


def blueprint_pin_net(blueprint: Any, endpoint: str) -> str | None:
    for net in blueprint.nets:
        if endpoint in net.endpoints:
            return net.key
    return None


def rel_close(actual: float, expected: float, rel_tol: float) -> bool:
    if expected == 0.0:
        return actual == 0.0
    return abs(actual - expected) <= abs(expected) * rel_tol
