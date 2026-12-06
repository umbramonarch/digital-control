from __future__ import annotations

import heapq
import json
import math
import re
import uuid
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
EDA_DIR = REPO_ROOT / "hardware" / "eda"
PCB_PATH = EDA_DIR / "lm51770_4sbb.kicad_pcb"
PRO_PATH = EDA_DIR / "lm51770_4sbb.kicad_pro"

OX = 50.0
OY = 45.0
BOARD_W = 120.0
BOARD_H = 80.0

GRID_STEP = 0.25
NX = int(round(BOARD_W / GRID_STEP)) + 1
NY = int(round(BOARD_H / GRID_STEP)) + 1

ROUTE_LAYERS = ("F.Cu", "In2.Cu", "B.Cu")


def _uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"4sbb:lm51770_pcb:{seed}"))


def _rot_pt(lx: float, ly: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    c = math.cos(rad)
    s = math.sin(rad)
    return (lx * c + ly * s, -lx * s + ly * c)


def _rot_sz(w: float, h: float, deg: float) -> tuple[float, float]:
    d = int(round(deg)) % 180
    if d == 90:
        return (h, w)
    return (w, h)


def _find_matching_paren(text: str, start: int) -> int:
    depth = 0
    in_str = False
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if in_str:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    raise ValueError(f"Unmatched paren at {start}")


def _extract_top_blocks(text: str, tag: str) -> list[tuple[int, int, str]]:
    blocks: list[tuple[int, int, str]] = []
    pattern = re.compile(rf"(?m)^\t\({re.escape(tag)}(?=\s|\))")
    for m in pattern.finditer(text):
        start = m.start() + 1
        end = _find_matching_paren(text, start)
        blocks.append((start, end + 1, text[start : end + 1]))
    return blocks


def _fp_prop(block: str, prop_name: str) -> str:
    m = re.search(rf'\(property\s+"{re.escape(prop_name)}"\s+"([^"]*)"', block)
    return m.group(1) if m else ""


def _fp_current_angle(block: str) -> float:
    m = re.search(r'\n\t\t\(uuid "[^"]+"\)\n\t\t\(at\s+[-0-9.]+\s+[-0-9.]+(?:\s+([-0-9.]+))?\)', block)
    return float(m.group(1)) if (m and m.group(1)) else 0.0


def _parse_fp_pads(block: str) -> list[dict[str, Any]]:
    pads: list[dict[str, Any]] = []
    for m in re.finditer(r'\(pad\s+"([^"]+)"\s+(\S+)\s+(\S+)', block):
        start = m.start()
        end = _find_matching_paren(block, start)
        pblk = block[start : end + 1]
        pnum = m.group(1)
        ptype = m.group(2)
        at_m = re.search(r"\(at\s+([-0-9.]+)\s+([-0-9.]+)(?:\s+([-0-9.]+))?\)", pblk)
        sz_m = re.search(r"\(size\s+([-0-9.]+)\s+([-0-9.]+)\)", pblk)
        net_m = re.search(r'\(net\s+"([^"]+)"\)', pblk)
        dr_m = re.search(r"\(drill\s+([-0-9.]+)\)", pblk)
        ly_m = re.search(r"\(layers\s+([^\)]+)\)", pblk)
        if not (at_m and sz_m):
            continue
        layers_str = ly_m.group(1) if ly_m else ""
        is_tht = ptype == "thru_hole" or "*.Cu" in layers_str
        pads.append({
            "num": pnum,
            "type": ptype,
            "lx": float(at_m.group(1)),
            "ly": float(at_m.group(2)),
            "w": float(sz_m.group(1)),
            "h": float(sz_m.group(2)),
            "net": net_m.group(1) if net_m else "",
            "drill": float(dr_m.group(1)) if dr_m else 0.0,
            "is_tht": is_tht,
        })
    return pads


def _parse_fp_courtyard(block: str) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for m in re.finditer(r"\(fp_(?:rect|line|circle)\b", block):
        start = m.start()
        end = _find_matching_paren(block, start)
        gblk = block[start : end + 1]
        if '"F.CrtYd"' not in gblk:
            continue
        if gblk.startswith("(fp_circle"):
            cm = re.search(r"\(center\s+([-0-9.]+)\s+([-0-9.]+)\)", gblk)
            em = re.search(r"\(end\s+([-0-9.]+)\s+([-0-9.]+)\)", gblk)
            if cm and em:
                cx, cy = float(cm.group(1)), float(cm.group(2))
                r = math.hypot(float(em.group(1)) - cx, float(em.group(2)) - cy)
                xs.extend([cx - r, cx + r])
                ys.extend([cy - r, cy + r])
        else:
            sm = re.search(r"\(start\s+([-0-9.]+)\s+([-0-9.]+)\)", gblk)
            em = re.search(r"\(end\s+([-0-9.]+)\s+([-0-9.]+)\)", gblk)
            if sm and em:
                xs.extend([float(sm.group(1)), float(em.group(1))])
                ys.extend([float(sm.group(2)), float(em.group(2))])
    if not xs:
        return (-1.0, -1.0, 1.0, 1.0)
    return (min(xs), min(ys), max(xs), max(ys))


def build_placements() -> dict[str, tuple[float, float, float]]:
    p: dict[str, tuple[float, float, float]] = {}

    # 4x M3 corner mounting holes
    p["SUP.H_M3_TL"] = (6.0, 6.0, 0.0)
    p["SUP.H_M3_TR"] = (114.0, 6.0, 0.0)
    p["SUP.H_M3_BL"] = (6.0, 74.0, 0.0)
    p["SUP.H_M3_BR"] = (114.0, 74.0, 0.0)

    # Power connectors (30A dual-post M4 terminal blocks)
    p["PWR.J_BAT"] = (9.5, 26.0, 0.0)
    p["PWR.J_BUS"] = (111.5, 26.0, 0.0)

    # Power stage left: R_ISNS (2mOhm Kelvin), C_IN = 220uF bank, Q1_HO1 & Q2_LO1
    p["PWR.R_ISNS"] = (22.0, 14.0, 0.0)
    p["PWR.C_IN_BULK_1"] = (24.5, 28.0, 270.0)
    p["PWR.C_IN_HF_1.C"] = (32.0, 14.0, 270.0)
    p["PWR.C_IN_HF_2.C"] = (34.5, 14.0, 270.0)
    p["PWR.C_IN_HF_3.C"] = (37.0, 14.0, 270.0)
    p["PWR.C_IN_HF_4.C"] = (39.5, 14.0, 270.0)
    p["PWR.C_IN_MLCC_1.C"] = (33.5, 26.0, 270.0)
    p["PWR.C_IN_MLCC_2.C"] = (37.0, 26.0, 270.0)
    p["PWR.C_IN_MLCC_3.C"] = (40.5, 26.0, 270.0)

    p["PWR.Q1_HO1"] = (46.5, 14.0, 0.0)
    p["PWR.Q2_LO1"] = (46.5, 26.0, 0.0)

    # Power stage center: R_CS (1mOhm Kelvin) & L1 (4.7uH 13x13mm shielded)
    p["PWR.R_CS"] = (54.0, 20.0, 0.0)
    p["PWR.L1"] = (66.0, 20.0, 0.0)

    # Power stage right: Q3_HO2 & Q4_LO2, C_OUT = 660uF bank
    p["PWR.Q3_HO2"] = (77.5, 14.0, 0.0)
    p["PWR.Q4_LO2"] = (77.5, 26.0, 0.0)

    for idx in range(1, 6):
        p[f"PWR.C_OUT_HF_{idx}.C"] = (82.5 + (idx - 1) * 2.4, 13.0, 270.0)
    for idx in range(6, 11):
        p[f"PWR.C_OUT_HF_{idx}.C"] = (82.5 + (idx - 6) * 2.4, 19.5, 270.0)
    for idx in range(1, 6):
        p[f"PWR.C_OUT_MLCC_{idx}.C"] = (83.0 + (idx - 1) * 3.4, 27.0, 270.0)

    p["PWR.C_OUT_BULK_1"] = (99.5, 12.0, 270.0)
    p["PWR.C_OUT_BULK_2"] = (98.0, 38.0, 270.0)

    # Test points (5x 1.5mm SMD rails & ERC flags)
    p["SUP.TP_VBAT"] = (15.5, 9.0, 0.0)
    p["SUP.TP_VIN"] = (26.5, 9.0, 0.0)
    p["SUP.TP_PGND"] = (19.5, 39.0, 0.0)
    p["SUP.TP_VBUS"] = (105.0, 43.0, 0.0)
    p["SUP.TP_AGND"] = (86.0, 56.5, 0.0)

    # LM51770 Controller (TI Fig 9-20 orientation: 90 deg CCW -> Pins 38..20 UP, Pins 1..19 DOWN)
    p["CTRL.U_LM51770"] = (60.0, 46.5, 90.0)
    # rot=90 => pad 1 (AGND at -0.9,0) -> (0,+0.9) BOTTOM (AGND plane), pad 2 (PGND at +0.9,0) -> (0,-0.9) TOP (PGND plane)!
    p["CTRL.NT_GND"] = (74.0, 46.5, 90.0)

    # Top-side controller passives (y = 32..35 -> roomy 5.5mm staggered fanout corridor above U1!)
    p["CTRL.R_DIFF1.R"] = (47.5, 34.0, 270.0)
    p["CTRL.R_DIFF2.R"] = (50.5, 34.0, 270.0)
    p["CTRL.C_DIFF.C"] = (45.0, 38.0, 0.0)
    p["CTRL.C_BST1.C"] = (55.5, 33.5, 180.0)
    p["CTRL.C_VCC.C"] = (61.5, 33.0, 0.0)
    p["CTRL.C_BST2.C"] = (68.0, 33.5, 0.0)

    # Bottom-side quiet controller passives (y = 59..62.5 -> roomy 7mm 3-layer staggered fanout corridor below U1!)
    p["CTRL.R_UVLO_TOP.R"] = (43.0, 59.0, 0.0)
    p["CTRL.R_UVLO_BOT.R"] = (43.0, 62.5, 0.0)
    p["CTRL.R_IMON.R"] = (48.0, 59.0, 0.0)
    p["CTRL.C_IMON2.C"] = (48.0, 62.5, 0.0)
    p["CTRL.R_NFLT_PU.R"] = (53.0, 59.0, 0.0)
    p["CTRL.R_CFG.R"] = (58.0, 59.0, 0.0)
    p["CTRL.R_SLOPE.R"] = (58.0, 62.5, 0.0)
    p["CTRL.R_RT.R"] = (63.0, 59.0, 0.0)
    p["CTRL.C_SS.C"] = (63.0, 62.5, 0.0)
    p["CTRL.R_C1.R"] = (68.0, 59.0, 0.0)
    p["CTRL.C_C1.C"] = (68.0, 62.5, 0.0)
    p["CTRL.C_C2.C"] = (73.0, 59.0, 0.0)
    p["CTRL.R_FB_BOT.R"] = (78.0, 59.0, 0.0)
    p["CTRL.R_FB_TOP.R"] = (78.0, 62.5, 0.0)

    # Bottom-Left: Loop 3 CC (U_INA directly below R_ISNS)
    p["LOOP3_CC.U_INA"] = (22.5, 54.0, 0.0)
    p["LOOP3_CC.C_INA_BYP.C"] = (31.5, 54.0, 0.0)
    p["LOOP3_CC.R_CC_REF_TOP.R"] = (20.5, 65.0, 0.0)
    p["LOOP3_CC.R_CC_REF_BOT.R"] = (20.5, 68.5, 0.0)
    p["LOOP3_CC.R_CC_IN.R"] = (27.0, 65.0, 0.0)
    p["LOOP3_CC.R_CC.R"] = (32.5, 65.0, 0.0)
    p["LOOP3_CC.C_CC1.C"] = (32.5, 68.5, 0.0)
    p["LOOP3_CC.C_CC2.C"] = (37.5, 65.0, 0.0)
    p["LOOP3_CC.R_CC_ISO.R"] = (37.5, 68.5, 0.0)

    # Bottom-Center: U_VREF, U_OPAMP, D_OVERRIDE, Loop 4 CV
    p["LOOP4_CV.U_VREF"] = (44.5, 67.5, 0.0)
    p["LOOP4_CV.C_VREF_IN.C"] = (44.5, 72.5, 0.0)
    p["LOOP4_CV.C_VREF_OUT.C"] = (44.5, 76.0, 0.0)

    p["LOOP4_CV.U_OPAMP"] = (55.5, 72.0, 0.0)
    p["LOOP4_CV.C_OPAMP_BYP.C"] = (59.0, 66.5, 0.0)
    p["LOOP4_CV.D_OVERRIDE"] = (65.0, 66.5, 0.0)

    p["LOOP4_CV.R_CV_REF_TOP.R"] = (64.5, 72.0, 0.0)
    p["LOOP4_CV.R_CV_REF_BOT.R"] = (64.5, 75.5, 180.0)
    p["LOOP4_CV.R_CV_IN.R"] = (70.0, 71.0, 0.0)
    p["LOOP4_CV.R_CV.R"] = (70.0, 75.0, 0.0)
    p["LOOP4_CV.C_CV1.C"] = (75.0, 75.0, 0.0)
    p["LOOP4_CV.C_CV2.C"] = (75.0, 71.0, 0.0)
    p["LOOP4_CV.R_CV_ISO.R"] = (71.5, 66.5, 0.0)

    p["LOOP4_CV.R_CV_TOP.R"] = (81.0, 67.5, 0.0)
    p["LOOP4_CV.R_CV_BOT.R"] = (81.0, 71.0, 0.0)
    p["LOOP4_CV.R_CV_TRIM.R"] = (81.0, 74.5, 0.0)
    p["LOOP4_CV.Q_CV_SEL"] = (87.5, 72.5, 0.0)

    # Bottom-Right: Supervisory 2x5 MCU Header + strap resistors
    p["SUP.J_CTRL"] = (94.0, 64.5, 0.0)
    p["SUP.R_DTRK_PU.R"] = (91.5, 56.5, 0.0)
    p["SUP.R_MODE_PU.R"] = (96.0, 56.5, 0.0)
    p["SUP.R_SYNC_PU.R"] = (100.5, 56.5, 0.0)
    p["SUP.R_CVSEL_PD.R"] = (105.0, 56.5, 0.0)

    return p


def update_kicad_pro() -> None:
    pro = json.loads(PRO_PATH.read_text(encoding="utf-8"))
    rules = pro.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rules", {})
    rules.update({
        "min_clearance": 0.127,
        "min_copper_edge_clearance": 0.4,
        "min_hole_clearance": 0.2,
        "min_hole_to_hole": 0.25,
        "min_silk_clearance": 0.1,
        "min_text_height": 0.6,
        "min_through_hole_diameter": 0.2,
        "min_track_width": 0.127,
        "min_via_diameter": 0.4,
        "solder_mask_to_copper_clearance": 0.0,
    })
    pro["board"]["design_settings"]["defaults"] = {"zones": {"min_clearance": 0.25}}
    # 0.18 mm clearance meets IPC-2221B Table 6-1 for 30V coated (0.10 mm) and fits HTSSOP-38 0.50mm pitch (0.20 mm pad gap)
    pro["net_settings"] = {
        "classes": [
            {
                "bus_width": 12,
                "clearance": 0.15,
                "diff_pair_gap": 0.2,
                "diff_pair_width": 0.2,
                "line_style": 0,
                "name": "Default",
                "pcb_color": "rgba(0, 0, 0, 0.000)",
                "priority": 2147483647,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 0.25,
                "via_diameter": 0.45,
                "via_drill": 0.2,
                "wire_width": 6,
            },
            {
                "clearance": 0.18,
                "name": "Power_30A",
                "pcb_color": "rgb(200, 40, 40)",
                "priority": 1,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 2.0,
                "via_diameter": 0.6,
                "via_drill": 0.3,
            },
            {
                "clearance": 0.18,
                "name": "Switch_Node",
                "pcb_color": "rgb(210, 120, 0)",
                "priority": 2,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 1.5,
                "via_diameter": 0.6,
                "via_drill": 0.3,
            },
            {
                "clearance": 0.16,
                "name": "Gate_Drive",
                "pcb_color": "rgb(0, 140, 210)",
                "priority": 3,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 0.35,
                "via_diameter": 0.5,
                "via_drill": 0.25,
            },
            {
                "clearance": 0.15,
                "diff_pair_gap": 0.2,
                "diff_pair_width": 0.2,
                "name": "Kelvin_Diff",
                "pcb_color": "rgb(170, 0, 190)",
                "priority": 4,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 0.2,
                "via_diameter": 0.45,
                "via_drill": 0.2,
            },
            {
                "clearance": 0.15,
                "name": "Analog_Quiet",
                "pcb_color": "rgb(0, 160, 70)",
                "priority": 5,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 0.25,
                "via_diameter": 0.45,
                "via_drill": 0.2,
            },
        ],
        "netclass_patterns": [
            {"netclass": "Power_30A", "pattern": "VBAT"},
            {"netclass": "Power_30A", "pattern": "VIN"},
            {"netclass": "Power_30A", "pattern": "VBUS"},
            {"netclass": "Power_30A", "pattern": "PGND"},
            {"netclass": "Power_30A", "pattern": "CS_L"},
            {"netclass": "Switch_Node", "pattern": "SW1"},
            {"netclass": "Switch_Node", "pattern": "SW2"},
            {"netclass": "Gate_Drive", "pattern": "HO1"},
            {"netclass": "Gate_Drive", "pattern": "LO1"},
            {"netclass": "Gate_Drive", "pattern": "HO2"},
            {"netclass": "Gate_Drive", "pattern": "LO2"},
            {"netclass": "Gate_Drive", "pattern": "CTRL.HB*"},
            {"netclass": "Kelvin_Diff", "pattern": "SW1_K"},
            {"netclass": "Kelvin_Diff", "pattern": "CS_L_K"},
            {"netclass": "Kelvin_Diff", "pattern": "CTRL.CS*"},
            {"netclass": "Kelvin_Diff", "pattern": "ISNS*"},
            {"netclass": "Analog_Quiet", "pattern": "AGND"},
            {"netclass": "Analog_Quiet", "pattern": "VCC"},
            {"netclass": "Analog_Quiet", "pattern": "VREF_2V5"},
            {"netclass": "Analog_Quiet", "pattern": "COMP"},
            {"netclass": "Analog_Quiet", "pattern": "CTRL.*"},
            {"netclass": "Analog_Quiet", "pattern": "LOOP*"},
            {"netclass": "Analog_Quiet", "pattern": "CC_*"},
        ],
    }
    PRO_PATH.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")


def _update_stackup(pcb_text: str) -> str:
    pcb_text = re.sub(r"\(thickness\s+[0-9.]+\)", "(thickness 1.68)", pcb_text, count=1)
    repls = [
        (r'(\(layer\s+"F\.Cu"\s*\n\s*\(type\s+"copper"\)\s*\n\s*\(thickness\s+)[0-9.]+(\))', r"\g<1>0.07\g<2>"),
        (r'(\(layer\s+"In1\.Cu"\s*\n\s*\(type\s+"copper"\)\s*\n\s*\(thickness\s+)[0-9.]+(\))', r"\g<1>0.035\g<2>"),
        (r'(\(layer\s+"In2\.Cu"\s*\n\s*\(type\s+"copper"\)\s*\n\s*\(thickness\s+)[0-9.]+(\))', r"\g<1>0.035\g<2>"),
        (r'(\(layer\s+"B\.Cu"\s*\n\s*\(type\s+"copper"\)\s*\n\s*\(thickness\s+)[0-9.]+(\))', r"\g<1>0.07\g<2>"),
    ]
    for pat, rep in repls:
        pcb_text = re.sub(pat, rep, pcb_text)
    return pcb_text


def _zone_sexp(
    net_name: str,
    layer: str,
    pts_local: list[tuple[float, float]],
    priority: int = 0,
    clearance: float = 0.25,
    min_thickness: float = 0.2,
    pad_connect: str = "yes",
    seed: str = "",
) -> str:
    pts_str = " ".join(f"(xy {OX + x:.3f} {OY + y:.3f})" for x, y in pts_local)
    conn = f"(connect_pads {pad_connect} (clearance {clearance:.3f}))" if pad_connect in ("yes", "no") else f"(connect_pads (clearance {clearance:.3f}))"
    return (
        f'\t(zone\n'
        f'\t\t(net "{net_name}")\n'
        f'\t\t(layer "{layer}")\n'
        f'\t\t(uuid "{_uid("zone:" + seed + ":" + net_name + ":" + layer)}")\n'
        f'\t\t(hatch edge 0.5)\n'
        f'\t\t(priority {priority})\n'
        f'\t\t{conn}\n'
        f'\t\t(min_thickness {min_thickness:.3f})\n'
        f'\t\t(filled_areas_thickness no)\n'
        f'\t\t(fill\n'
        f'\t\t\t(thermal_gap 0.3)\n'
        f'\t\t\t(thermal_bridge_width 0.4)\n'
        f'\t\t)\n'
        f'\t\t(polygon\n'
        f'\t\t\t(pts {pts_str})\n'
        f'\t\t)\n'
        f'\t)'
    )


def _seg_sexp(x0: float, y0: float, x1: float, y1: float, width: float, layer: str, net_name: str, idx: int) -> str:
    return (
        f'\t(segment (start {OX + x0:.3f} {OY + y0:.3f}) (end {OX + x1:.3f} {OY + y1:.3f}) '
        f'(width {width:.3f}) (layer "{layer}") (net "{net_name}") '
        f'(uuid "{_uid(f"seg:{idx}:{net_name}:{layer}:{x0:.3f},{y0:.3f},{x1:.3f},{y1:.3f}")}"))'
    )


def _via_sexp(x: float, y: float, size: float, drill: float, net_name: str, idx: int) -> str:
    return (
        f'\t(via (at {OX + x:.3f} {OY + y:.3f}) (size {size:.3f}) (drill {drill:.3f}) '
        f'(layers "F.Cu" "B.Cu") (net "{net_name}") '
        f'(uuid "{_uid(f"via:{idx}:{net_name}:{x:.3f},{y:.3f}")}"))'
    )


def _gr_text_sexp(text: str, x: float, y: float, size: float, thick: float, layer: str, idx: int) -> str:
    return (
        f'\t(gr_text "{text}" (at {OX + x:.3f} {OY + y:.3f} 0) (layer "{layer}") '
        f'(uuid "{_uid(f"txt:{idx}:{text}")}") '
        f'(effects (font (size {size:.2f} {size:.2f}) (thickness {thick:.2f}))))'
    )


def _point_in_poly(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _is_nc_net(net: str) -> bool:
    return (not net) or net.startswith("NC_") or (".NC_" in net)


def _to_grid(v: float) -> int:
    return max(0, min(NX - 1, int(round(v / GRID_STEP))))


def _to_grid_y(v: float) -> int:
    return max(0, min(NY - 1, int(round(v / GRID_STEP))))


class MultiLayerRouter:
    def __init__(self) -> None:
        self.layers = ROUTE_LAYERS
        self.occ = np.zeros((len(self.layers), NY, NX), dtype=np.int32)
        self.in2_zone_occ = np.zeros((NY, NX), dtype=np.int32)
        self.via_occ = np.zeros((NY, NX), dtype=np.int32)
        self.holes: list[tuple[float, float, float]] = []
        self.net_id_map: dict[str, int] = {"": 0, "__BLOCK__": -1}
        self.segments: list[tuple[float, float, float, float, float, str, str]] = []
        self.vias: list[tuple[float, float, float, float, str]] = []

    def nid(self, net: str) -> int:
        if net not in self.net_id_map:
            self.net_id_map[net] = len(self.net_id_map)
        return self.net_id_map[net]

    def register_hole(self, x: float, y: float, drill: float) -> None:
        if drill > 0.0:
            self.holes.append((x, y, drill))

    def hole_clear(self, x: float, y: float, drill: float, min_gap: float = 0.32) -> bool:
        for hx, hy, hd in self.holes:
            if math.hypot(x - hx, y - hy) < (drill + hd) * 0.5 + min_gap:
                return False
        return True

    def mark_rect(
        self,
        layer_idxs: list[int],
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        net: str,
        pad_margin: float = 0.0,
        mark_via: bool = False,
    ) -> None:
        id_val = self.nid(net)
        ix0 = max(0, int(math.floor((x0 - pad_margin) / GRID_STEP)))
        ix1 = min(NX - 1, int(math.ceil((x1 + pad_margin) / GRID_STEP)))
        iy0 = max(0, int(math.floor((y0 - pad_margin) / GRID_STEP)))
        iy1 = min(NY - 1, int(math.ceil((y1 + pad_margin) / GRID_STEP)))
        for li in layer_idxs:
            sub = self.occ[li, iy0 : iy1 + 1, ix0 : ix1 + 1]
            if id_val == -1:
                sub[sub == 0] = -1
            else:
                sub[sub == 0] = id_val
        if mark_via:
            vsub = self.via_occ[iy0 : iy1 + 1, ix0 : ix1 + 1]
            if id_val == -1:
                vsub[vsub == 0] = -1
            else:
                vsub[vsub == 0] = id_val

    def mark_board_edge(self, margin: float = 0.75) -> None:
        m = int(math.ceil(margin / GRID_STEP))
        self.occ[:, :m, :] = -1
        self.occ[:, NY - m :, :] = -1
        self.occ[:, :, :m] = -1
        self.occ[:, :, NX - m :] = -1
        self.via_occ[:m, :] = -1
        self.via_occ[NY - m :, :] = -1
        self.via_occ[:, :m] = -1
        self.via_occ[:, NX - m :] = -1

    def add_segment(self, x0: float, y0: float, x1: float, y1: float, width: float, layer: str, net: str, clr: float = 0.20) -> None:
        if math.hypot(x1 - x0, y1 - y0) < 1e-4:
            return
        self.segments.append((x0, y0, x1, y1, width, layer, net))
        li = self.layers.index(layer)
        # Mark EXACT copper footprint only (half-width), never clearance halo!
        half_w = width * 0.5
        steps = max(1, int(math.ceil(math.hypot(x1 - x0, y1 - y0) / (GRID_STEP * 0.5))))
        for s in range(steps + 1):
            t = s / steps
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            self.mark_rect([li], px, py, px, py, net, pad_margin=half_w, mark_via=False)

    def add_via(self, x: float, y: float, size: float, drill: float, net: str, clr: float = 0.22) -> None:
        self.vias.append((x, y, size, drill, net))
        self.register_hole(x, y, drill)
        half_v = size * 0.5
        self.mark_rect([0, 1, 2], x, y, x, y, net, pad_margin=half_v, mark_via=True)

    def is_via_free(
        self,
        x: float,
        y: float,
        net: str,
        size: float = 0.45,
        drill: float = 0.20,
        clr: float = 0.22,
        allow_in2_zone: bool = True,
    ) -> bool:
        if not self.hole_clear(x, y, drill, min_gap=0.32):
            return False
        id_val = self.nid(net)
        rad = size * 0.5 + clr
        ix0 = max(0, int(math.floor((x - rad) / GRID_STEP)))
        ix1 = min(NX - 1, int(math.ceil((x + rad) / GRID_STEP)))
        iy0 = max(0, int(math.floor((y - rad) / GRID_STEP)))
        iy1 = min(NY - 1, int(math.ceil((y + rad) / GRID_STEP)))
        if ix0 <= 3 or ix1 >= NX - 4 or iy0 <= 3 or iy1 >= NY - 4:
            return False
        for li in (0, 1, 2):
            sub = self.occ[li, iy0 : iy1 + 1, ix0 : ix1 + 1]
            if np.any((sub != 0) & (sub != id_val)):
                return False
        if not allow_in2_zone:
            zsub = self.in2_zone_occ[iy0 : iy1 + 1, ix0 : ix1 + 1]
            if np.any((zsub != 0) & (zsub != id_val)):
                return False
        vsub = self.via_occ[iy0 : iy1 + 1, ix0 : ix1 + 1]
        if np.any((vsub != 0) & (vsub != id_val)):
            return False
        return True

    def route_pair(
        self,
        start: tuple[int, float, float],
        goal: tuple[int, float, float],
        net: str,
        width: float = 0.25,
        via_size: float = 0.45,
        via_drill: float = 0.20,
        allowed_layers: tuple[int, ...] = (0, 1, 2),
        clr: float = 0.20,
    ) -> bool:
        id_val = self.nid(net)
        sl, sx, sy = start
        gl, gx, gy = goal
        six, siy = _to_grid(sx), _to_grid_y(sy)
        gix, giy = _to_grid(gx), _to_grid_y(gy)

        if (sl, six, siy) == (gl, gix, giy):
            if math.hypot(gx - sx, gy - sy) > 1e-3:
                self.add_segment(sx, sy, gx, gy, width, self.layers[sl], net, clr=clr)
            return True

        # Exact copper-only occ => query radius = ceil((w/2 + clr) / GRID_STEP) enforces full DRC clearance!
        pad_r = max(1, int(math.ceil((width * 0.5 + clr) / GRID_STEP)))
        via_r = max(2, int(math.ceil((via_size * 0.5 + clr + 0.03) / GRID_STEP)))

        def cell_ok(li: int, ix: int, iy: int) -> bool:
            if ix < 2 or ix >= NX - 2 or iy < 2 or iy >= NY - 2:
                return False
            sub = self.occ[li, iy - pad_r : iy + pad_r + 1, ix - pad_r : ix + pad_r + 1]
            if np.any((sub != 0) & (sub != id_val)):
                return False
            if li == 1:
                zsub = self.in2_zone_occ[iy - pad_r : iy + pad_r + 1, ix - pad_r : ix + pad_r + 1]
                if np.any((zsub != 0) & (zsub != id_val)):
                    return False
            return True

        def via_ok(ix: int, iy: int) -> bool:
            if ix < 3 or ix >= NX - 3 or iy < 3 or iy >= NY - 3:
                return False
            px, py = ix * GRID_STEP, iy * GRID_STEP
            if not self.hole_clear(px, py, via_drill, min_gap=0.34):
                return False
            vsub = self.via_occ[iy - via_r : iy + via_r + 1, ix - via_r : ix + via_r + 1]
            if np.any((vsub != 0) & (vsub != id_val)):
                return False
            for li in (0, 1, 2):
                sub = self.occ[li, iy - via_r : iy + via_r + 1, ix - via_r : ix + via_r + 1]
                if np.any((sub != 0) & (sub != id_val)):
                    return False
            return True

        pq: list[tuple[float, float, int, int, int, int]] = []
        start_state = (sl, six, siy)
        g_cost: dict[tuple[int, int, int], float] = {start_state: 0.0}
        parent: dict[tuple[int, int, int], tuple[int, int, int]] = {}
        heapq.heappush(pq, (abs(gix - six) + abs(giy - siy), 0.0, sl, six, siy, -1))
        goal_state = (gl, gix, giy)

        dirs = ((1, 0), (-1, 0), (0, 1), (0, -1))
        expansions = 0
        max_expansions = 120000
        found = False

        while pq and expansions < max_expansions:
            _f, gc, li, ix, iy, prev_d = heapq.heappop(pq)
            st = (li, ix, iy)
            if gc > g_cost.get(st, 1e18) + 1e-6:
                continue
            if st == goal_state:
                found = True
                break
            expansions += 1

            for d_idx, (dx, dy) in enumerate(dirs):
                nx, ny = ix + dx, iy + dy
                nst = (li, nx, ny)
                step = 1.0
                if li == 1 and dy != 0:
                    step = 1.2
                elif li == 2 and dx != 0:
                    step = 1.2
                if prev_d >= 0 and prev_d != d_idx:
                    step += 0.35
                ng = gc + step
                if ng >= g_cost.get(nst, 1e18):
                    continue
                if nst != goal_state and not cell_ok(li, nx, ny):
                    continue
                g_cost[nst] = ng
                parent[nst] = st
                h = 1.35 * (abs(gix - nx) + abs(giy - ny)) + (6.0 if li != gl else 0.0)
                heapq.heappush(pq, (ng + h, ng, li, nx, ny, d_idx))

            if len(allowed_layers) > 1 and via_ok(ix, iy):
                for nli in allowed_layers:
                    if nli == li:
                        continue
                    nst = (nli, ix, iy)
                    ng = gc + 9.0
                    if ng >= g_cost.get(nst, 1e18):
                        continue
                    if nli == 1:
                        zv = self.in2_zone_occ[iy, ix]
                        if zv != 0 and zv != id_val:
                            continue
                    g_cost[nst] = ng
                    parent[nst] = st
                    h = 1.35 * (abs(gix - ix) + abs(giy - iy)) + (6.0 if nli != gl else 0.0)
                    heapq.heappush(pq, (ng + h, ng, nli, ix, iy, -1))

        if not found:
            return False

        path: list[tuple[int, int, int]] = []
        cur = goal_state
        while cur != start_state:
            path.append(cur)
            cur = parent[cur]
        path.append(start_state)
        path.reverse()

        fx0, fy0 = six * GRID_STEP, siy * GRID_STEP
        if math.hypot(fx0 - sx, fy0 - sy) > 1e-3:
            self.add_segment(sx, sy, fx0, fy0, width, self.layers[sl], net, clr=clr)

        seg_start = path[0]
        prev = path[0]
        prev_dir: tuple[int, int] | None = None
        for node in path[1:]:
            if node[0] != prev[0]:
                if seg_start != prev:
                    self.add_segment(
                        seg_start[1] * GRID_STEP,
                        seg_start[2] * GRID_STEP,
                        prev[1] * GRID_STEP,
                        prev[2] * GRID_STEP,
                        width,
                        self.layers[seg_start[0]],
                        net,
                        clr=clr,
                    )
                self.add_via(prev[1] * GRID_STEP, prev[2] * GRID_STEP, via_size, via_drill, net, clr=clr + 0.02)
                seg_start = node
                prev = node
                prev_dir = None
            else:
                d = (node[1] - prev[1], node[2] - prev[2])
                if prev_dir is not None and d != prev_dir:
                    self.add_segment(
                        seg_start[1] * GRID_STEP,
                        seg_start[2] * GRID_STEP,
                        prev[1] * GRID_STEP,
                        prev[2] * GRID_STEP,
                        width,
                        self.layers[seg_start[0]],
                        net,
                        clr=clr,
                    )
                    seg_start = prev
                prev = node
                prev_dir = d
        if seg_start != prev:
            self.add_segment(
                seg_start[1] * GRID_STEP,
                seg_start[2] * GRID_STEP,
                prev[1] * GRID_STEP,
                prev[2] * GRID_STEP,
                width,
                self.layers[seg_start[0]],
                net,
                clr=clr,
            )

        gx0, gy0 = gix * GRID_STEP, giy * GRID_STEP
        if math.hypot(gx - gx0, gy - gy0) > 1e-3:
            self.add_segment(gx0, gy0, gx, gy, width, self.layers[gl], net, clr=clr)
        return True


def _reposition_footprint_block(
    block: str,
    bx: float,
    by: float,
    deg: float,
    old_deg: float,
    ref_offset: tuple[float, float, float],
) -> str:
    # 1. Update footprint top-level (at X Y [deg])
    at_str = f"(at {OX + bx:.3f} {OY + by:.3f}" + (f" {deg:.1f})" if abs(deg) > 1e-6 else ")")
    block = re.sub(
        r'(\n\t\t\(uuid "[^"]+"\)\n\t\t)\(at\s+[-0-9.]+\s+[-0-9.]+(?:\s+[-0-9.]+)?\)',
        rf"\g<1>{at_str}",
        block,
        count=1,
    )

    # 2. Update EVERY pad's absolute board orientation in KiCad (at lx ly deg)!
    # All library footprints on this board have native pad angle 0, so absolute angle is always deg % 360.
    out: list[str] = []
    pos = 0
    target_a = deg % 360.0
    for m in re.finditer(r'\(pad\s+"[^"]+"\s+\S+\s+\S+', block):
        start = m.start()
        end = _find_matching_paren(block, start)
        out.append(block[pos:start])
        pblk = block[start : end + 1]

        def _rot_pad_at(am: re.Match[str]) -> str:
            px = am.group(1)
            py = am.group(2)
            if abs(target_a) < 1e-6:
                return f"(at {px} {py})"
            return f"(at {px} {py} {target_a:.1f})"

        pblk = re.sub(r"\(at\s+([-0-9.]+)\s+([-0-9.]+)(?:\s+([-0-9.]+))?\)", _rot_pad_at, pblk, count=1)
        out.append(pblk)
        pos = end + 1
    out.append(block[pos:])
    block = "".join(out)

    # 3. Position Reference silkscreen text cleanly (horizontal on board, zero pad overlap)
    rx, ry, rsz = ref_offset

    def _repl_ref(m: re.Match[str]) -> str:
        s = m.group(0)
        # Keep text upright/horizontal on board (angle = 0)
        s = re.sub(r"\(at\s+[-0-9.]+\s+[-0-9.]+(?:\s+[-0-9.]+)?\)", f"(at {rx:.2f} {ry:.2f} 0)", s, count=1)
        s = re.sub(r"\(size\s+[-0-9.]+\s+[-0-9.]+\)", f"(size {rsz:.2f} {rsz:.2f})", s, count=1)
        s = re.sub(r"\(thickness\s+[-0-9.]+\)", f"(thickness {max(0.12, rsz * 0.16):.2f})", s, count=1)
        return s

    block = re.sub(
        r'\(property\s+"Reference"\s+"[^"]+".*?\n\t\t\)',
        _repl_ref,
        block,
        count=1,
        flags=re.S,
    )
    return block


def main() -> None:
    update_kicad_pro()
    raw_pcb = PCB_PATH.read_text(encoding="utf-8")

    # Strip any prior segments/vias/zones/gr_* so script is 100% idempotent
    for tag in ("segment", "via", "zone", "gr_rect", "gr_text", "gr_line"):
        for start, end, _blk in reversed(_extract_top_blocks(raw_pcb, tag)):
            raw_pcb = raw_pcb[: start - 1] + raw_pcb[end:]

    raw_pcb = _update_stackup(raw_pcb)
    placements = build_placements()

    fp_blocks = _extract_top_blocks(raw_pcb, "footprint")
    fp_info: dict[str, dict[str, Any]] = {}
    missing_paths: list[str] = []

    for start, end, blk in fp_blocks:
        zpath = _fp_prop(blk, "Path")
        ref = _fp_prop(blk, "Reference")
        if zpath not in placements:
            missing_paths.append(f"{ref}:{zpath}")
            continue
        bx, by, deg = placements[zpath]
        old_deg = _fp_current_angle(blk)
        crtyd = _parse_fp_courtyard(blk)
        corners = [
            _rot_pt(crtyd[0], crtyd[1], deg),
            _rot_pt(crtyd[2], crtyd[1], deg),
            _rot_pt(crtyd[2], crtyd[3], deg),
            _rot_pt(crtyd[0], crtyd[3], deg),
        ]
        bbox = (
            bx + min(c[0] for c in corners),
            by + min(c[1] for c in corners),
            bx + max(c[0] for c in corners),
            by + max(c[1] for c in corners),
        )
        pads_raw = _parse_fp_pads(blk)
        pads_abs: list[dict[str, Any]] = []
        for pd in pads_raw:
            dx, dy = _rot_pt(pd["lx"], pd["ly"], deg)
            pw, ph = _rot_sz(pd["w"], pd["h"], deg)
            pads_abs.append({
                **pd,
                "x": bx + dx,
                "y": by + dy,
                "bw": pw,
                "bh": ph,
                "ref": ref,
                "zpath": zpath,
            })
        fp_info[zpath] = {
            "ref": ref,
            "zpath": zpath,
            "bx": bx,
            "by": by,
            "deg": deg,
            "old_deg": old_deg,
            "bbox": bbox,
            "crtyd": crtyd,
            "pads": pads_abs,
            "start": start,
            "end": end,
            "block": blk,
        }

    if missing_paths:
        raise RuntimeError(f"Missing placements for: {missing_paths}")

    # Verify ZERO courtyard overlaps and ALL footprints inside 120 x 80 mm outline
    overlaps: list[str] = []
    items = list(fp_info.values())
    for i, a in enumerate(items):
        ax0, ay0, ax1, ay1 = a["bbox"]
        if ax0 < 0.5 or ay0 < 0.5 or ax1 > BOARD_W - 0.5 or ay1 > BOARD_H - 0.5:
            overlaps.append(f"OUT_OF_BOUNDS {a['zpath']} ({a['ref']}): {a['bbox']}")
        for b in items[i + 1 :]:
            bx0, by0, bx1, by1 = b["bbox"]
            if ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0:
                overlaps.append(f"OVERLAP {a['zpath']}({a['ref']}) vs {b['zpath']}({b['ref']})")
    if overlaps:
        raise RuntimeError("Placement violations:\n" + "\n".join(overlaps))
    print(f"Placement verified: {len(items)}/96 footprints, 0 courtyard overlaps, all within 120x80mm.")

    # Auto-place F.SilkS Reference text cleanly with ZERO pad/silkscreen collisions
    all_pad_boxes = [
        (p["x"] - p["bw"] * 0.5 - 0.45, p["y"] - p["bh"] * 0.5 - 0.45, p["x"] + p["bw"] * 0.5 + 0.45, p["y"] + p["bh"] * 0.5 + 0.45)
        for it in items
        for p in it["pads"]
    ]
    body_boxes = [(it["bbox"][0] - 0.1, it["bbox"][1] - 0.1, it["bbox"][2] + 0.1, it["bbox"][3] + 0.1) for it in items]
    placed_text_boxes: list[tuple[float, float, float, float]] = []
    ref_offsets: dict[str, tuple[float, float, float]] = {}

    def _box_hits(box: tuple[float, float, float, float], others: list[tuple[float, float, float, float]]) -> bool:
        x0, y0, x1, y1 = box
        if x0 < 1.0 or y0 < 1.0 or x1 > BOARD_W - 1.0 or y1 > BOARD_H - 1.0:
            return True
        for ox0, oy0, ox1, oy1 in others:
            if x0 < ox1 and x1 > ox0 and y0 < oy1 and y1 > oy0:
                return True
        return False

    for it in items:
        ref = it["ref"]
        bx, by, deg = it["bx"], it["by"], it["deg"]
        x0, y0, x1, y1 = it["bbox"]
        is_big = ref.startswith(("U", "J", "L", "H", "Q")) and it["zpath"] != "LOOP4_CV.Q_CV_SEL"
        rsz = 0.80 if is_big else 0.62
        tw = max(1.3, len(ref) * rsz * 0.88)
        th = rsz * 1.25

        cands: list[tuple[float, float]] = []
        for gap in (0.45, 0.95, 1.55, 2.25):
            cands.extend([
                (bx, y0 - th * 0.5 - gap),
                (bx, y1 + th * 0.5 + gap),
                (x0 - tw * 0.5 - gap, by),
                (x1 + tw * 0.5 + gap, by),
                (x0 - tw * 0.5 - gap, y0 - th * 0.5 - 0.35),
                (x1 + tw * 0.5 + gap, y0 - th * 0.5 - 0.35),
                (x0 - tw * 0.5 - gap, y1 + th * 0.5 + 0.35),
                (x1 + tw * 0.5 + gap, y1 + th * 0.5 + 0.35),
            ])
        chosen_board = cands[0]
        found_slot = False
        for cx, cy in cands:
            tbox = (cx - tw * 0.5 - 0.15, cy - th * 0.5 - 0.15, cx + tw * 0.5 + 0.15, cy + th * 0.5 + 0.15)
            if not _box_hits(tbox, all_pad_boxes) and not _box_hits(tbox, body_boxes) and not _box_hits(tbox, placed_text_boxes):
                chosen_board = (cx, cy)
                placed_text_boxes.append(tbox)
                found_slot = True
                break
        if not found_slot:
            for cx, cy in cands:
                tbox = (cx - tw * 0.5 - 0.15, cy - th * 0.5 - 0.15, cx + tw * 0.5 + 0.15, cy + th * 0.5 + 0.15)
                if not _box_hits(tbox, all_pad_boxes) and not _box_hits(tbox, placed_text_boxes):
                    chosen_board = (cx, cy)
                    placed_text_boxes.append(tbox)
                    break

        lx, ly = _rot_pt(chosen_board[0] - bx, chosen_board[1] - by, -deg)
        ref_offsets[it["zpath"]] = (lx, ly, rsz)

    # Apply updated footprint blocks (reverse order so string offsets stay valid)
    for it in sorted(items, key=lambda x: x["start"], reverse=True):
        new_blk = _reposition_footprint_block(
            it["block"], it["bx"], it["by"], it["deg"], it["old_deg"], ref_offsets[it["zpath"]]
        )
        raw_pcb = raw_pcb[: it["start"]] + new_blk + raw_pcb[it["end"] :]

    # =========================================================================
    # 4-LAYER COPPER ZONES (TI Fig 9-20)
    # =========================================================================
    # NT_GND at (72.5, 46.5), rot=270 => pad 1 (AGND) at (72.5, 47.4), pad 2 (PGND) at (72.5, 45.6)
    pgnd_in1_poly = [
        (0.6, 0.6), (119.4, 0.6), (119.4, 79.4), (108.5, 79.4),
        (108.5, 46.0), (67.5, 46.0), (67.5, 42.2), (53.0, 42.2),
        (53.0, 46.0), (13.0, 46.0), (13.0, 79.4), (0.6, 79.4),
    ]
    agnd_in1_poly = [
        (14.5, 47.2), (54.2, 47.2), (54.2, 43.6), (66.5, 43.6),
        (66.5, 47.2), (107.0, 47.2), (107.0, 79.4), (14.5, 79.4),
    ]
    pgnd_bcu_poly = list(pgnd_in1_poly)
    agnd_bcu_poly = list(agnd_in1_poly)

    # High-current power pours (F.Cu 2oz + In2.Cu 1oz = 3oz copper on main 28A path!)
    # Carefully shaped to cover ONLY their own pads and leave clean gaps for PGND pads & traces
    power_zones: list[tuple[str, str, list[tuple[float, float]], int]] = [
        # VBAT: J_BAT.POS (9.5, 21.0), TP_VBAT (15.5, 9.0), R_ISNS.P1 (19.45, 13.45)
        ("VBAT", "F.Cu", [(5.2, 7.0), (20.8, 7.0), (20.8, 14.6), (14.2, 14.6), (14.2, 24.8), (5.2, 24.8)], 2),
        ("VBAT", "In2.Cu", [(5.5, 7.2), (20.8, 7.2), (20.8, 14.6), (14.2, 14.6), (14.2, 24.8), (5.5, 24.8)], 2),

        # VIN: R_ISNS.P2 (24.55, 13.45), TP_VIN (26.5, 9.0), C_IN_HF_1..4 top (y=13.05), C_IN_BULK_1.P (24.5, 23.9), C_IN_MLCC_1..3 top (y=24.52), Q1_HO1.D (46.5, 13.05)
        ("VIN", "F.Cu", [(23.2, 7.0), (49.2, 7.0), (49.2, 15.2), (42.5, 15.2), (42.5, 25.4), (21.5, 25.4), (21.5, 21.5), (27.5, 21.5), (27.5, 14.6), (23.2, 14.6)], 2),
        ("VIN", "In2.Cu", [(23.2, 7.2), (49.0, 7.2), (49.0, 15.0), (42.2, 15.0), (42.2, 25.2), (21.8, 25.2), (21.8, 21.5), (27.5, 21.5), (27.5, 14.6), (23.2, 14.6)], 2),

        # SW1: Q1_HO1.S (45.87, 16.55) -> Q2_LO1.D (46.5, 25.05) -> R_CS.P1 (51.45, 19.45)
        ("SW1", "F.Cu", [(43.8, 15.8), (47.5, 15.8), (47.5, 18.2), (52.7, 18.2), (52.7, 20.6), (49.0, 20.6), (49.0, 27.1), (43.8, 27.1)], 2),
        ("SW1", "In2.Cu", [(44.0, 16.0), (47.5, 16.0), (47.5, 18.4), (52.5, 18.4), (52.5, 20.5), (48.8, 20.5), (48.8, 26.9), (44.0, 26.9)], 2),

        # CS_L: R_CS.P2 (56.55, 19.45) -> L1.P1 (61.0, 20.0)
        ("CS_L", "F.Cu", [(55.2, 16.5), (63.2, 16.5), (63.2, 23.5), (58.2, 23.5), (58.2, 20.6), (55.2, 20.6)], 2),
        ("CS_L", "In2.Cu", [(55.2, 16.8), (63.0, 16.8), (63.0, 23.3), (58.2, 23.3), (58.2, 20.5), (55.2, 20.5)], 2),

        # SW2: L1.P2 (71.0, 20.0) -> Q3_HO2.S (76.87, 16.55) -> Q4_LO2.D (77.5, 25.05)
        ("SW2", "F.Cu", [(68.8, 15.8), (78.5, 15.8), (78.5, 18.2), (79.9, 18.2), (79.9, 27.1), (75.0, 27.1), (75.0, 23.5), (68.8, 23.5)], 2),
        ("SW2", "In2.Cu", [(69.0, 16.0), (78.5, 16.0), (78.5, 18.4), (79.6, 18.4), (79.6, 26.9), (75.2, 26.9), (75.2, 23.3), (69.0, 23.3)], 2),

        # VBUS: Q3_HO2.D (77.5, 13.05) -> C_OUT_HF top pads -> C_OUT_MLCC top pads -> C_OUT_BULK_1/2.P -> J_BUS.POS (111.5, 21.0) -> TP_VBUS (105.0, 43.0)
        ("VBUS", "F.Cu", [(75.0, 6.8), (115.5, 6.8), (115.5, 24.8), (106.5, 24.8), (106.5, 44.5), (102.5, 44.5), (102.5, 35.5), (95.5, 35.5), (95.5, 26.3), (81.5, 26.3), (81.5, 15.5), (75.0, 15.5)], 2),
        ("VBUS", "In2.Cu", [(75.2, 7.0), (115.2, 7.0), (115.2, 24.8), (106.2, 24.8), (106.2, 44.2), (102.8, 44.2), (102.8, 35.5), (95.5, 35.5), (95.5, 26.3), (81.6, 26.3), (81.6, 15.5), (75.2, 15.5)], 2),

        # F.Cu PGND return pours right at Q2.S/C_IN bottom and Q4.S/C_OUT bottom
        ("PGND", "F.Cu", [(5.2, 27.6), (47.4, 27.6), (47.4, 32.5), (21.5, 32.5), (21.5, 40.5), (17.5, 40.5), (17.5, 35.2), (5.2, 35.2)], 1),
        ("PGND", "F.Cu", [(74.8, 27.6), (101.5, 27.6), (101.5, 32.0), (115.5, 32.0), (115.5, 35.2), (106.8, 35.2), (106.8, 32.2), (101.5, 32.2), (101.5, 44.0), (95.5, 44.0), (95.5, 32.0), (74.8, 32.0)], 1),
    ]

    router = MultiLayerRouter()
    router.mark_board_edge(0.85)

    pads_by_net: dict[str, list[dict[str, Any]]] = {}
    for it in items:
        for pd in it["pads"]:
            if pd["net"]:
                pads_by_net.setdefault(pd["net"], []).append(pd)
            if pd["is_tht"] and pd["drill"] > 0.0:
                router.register_hole(pd["x"], pd["y"], pd["drill"])
            layers_hit = [0, 1, 2] if pd["is_tht"] else [0]
            router.mark_rect(
                layers_hit,
                pd["x"] - pd["bw"] * 0.5,
                pd["y"] - pd["bh"] * 0.5,
                pd["x"] + pd["bw"] * 0.5,
                pd["y"] + pd["bh"] * 0.5,
                pd["net"] if pd["net"] else "__BLOCK__",
                pad_margin=0.0,
                mark_via=pd["is_tht"],
            )

    # Protect U1 body from vias (via_occ only!) while keeping exact per-pad copper in occ[0]
    u1 = fp_info["CTRL.U_LM51770"]
    router.via_occ[
        _to_grid_y(u1["by"] - 3.6) : _to_grid_y(u1["by"] + 3.6) + 1,
        _to_grid(u1["bx"] - 5.0) : _to_grid(u1["bx"] + 5.0) + 1,
    ] = -1

    # Record In2.Cu power pours separately (signal traces route around them, while PGND/AGND vias pass cleanly with auto anti-pads!)
    for net_name, lyr, poly, _prio in power_zones:
        if lyr != "In2.Cu":
            continue
        xs = [pt[0] for pt in poly]
        ys = [pt[1] for pt in poly]
        ix0 = max(0, int(math.floor((min(xs) - 0.30) / GRID_STEP)))
        ix1 = min(NX - 1, int(math.ceil((max(xs) + 0.30) / GRID_STEP)))
        iy0 = max(0, int(math.floor((min(ys) - 0.30) / GRID_STEP)))
        iy1 = min(NY - 1, int(math.ceil((max(ys) + 0.30) / GRID_STEP)))
        nid = router.nid(net_name)
        for iy in range(iy0, iy1 + 1):
            py = iy * GRID_STEP
            for ix in range(ix0, ix1 + 1):
                px = ix * GRID_STEP
                if _point_in_poly(px, py, poly):
                    router.in2_zone_occ[iy, ix] = nid

    # =========================================================================
    # THERMAL VIA GRID UNDER U1 EP (3x4 = 12 vias, AGND) + POWER STITCHING VIAS
    # =========================================================================
    for vx in (58.2, 59.4, 60.6, 61.8):
        for vy in (45.6, 46.5, 47.4):
            router.add_via(vx, vy, 0.45, 0.20, "AGND", clr=0.14)

    stitch_specs: list[tuple[str, list[tuple[float, float]]]] = [
        ("VBAT", [(15.5, 12.2), (17.5, 12.2), (16.5, 10.6), (12.8, 17.5), (12.8, 19.5)]),
        ("VIN", [(28.5, 11.5), (31.0, 10.2), (34.5, 10.2), (38.0, 10.2), (41.5, 10.2), (46.5, 9.8), (35.0, 21.2), (38.5, 21.2)]),
        ("SW1", [(45.2, 19.0), (45.2, 21.0), (45.2, 22.8), (47.8, 21.0), (49.5, 19.5)]),
        ("CS_L", [(59.0, 18.5), (59.0, 21.5), (61.0, 17.8), (61.0, 22.5)]),
        ("SW2", [(73.5, 19.0), (73.5, 21.0), (76.0, 19.0), (76.0, 21.0), (76.0, 22.8)]),
        ("VBUS", [(77.5, 9.8), (82.0, 9.5), (86.0, 9.5), (90.0, 9.5), (94.0, 9.5), (105.0, 16.0), (105.0, 19.0), (105.0, 22.0), (104.5, 30.0), (104.5, 33.5), (86.0, 24.0), (90.0, 24.0)]),
        ("PGND", [
            (29.0, 30.8), (33.5, 30.8), (37.0, 30.8), (40.5, 30.8), (44.5, 30.8), (46.0, 30.8),
            (76.0, 30.8), (78.0, 30.8), (83.0, 30.8), (86.5, 30.8), (90.0, 30.8), (93.5, 30.8),
            (15.0, 32.5), (17.0, 32.5), (108.0, 33.5), (110.0, 33.5),
        ]),
    ]
    for net_name, pts in stitch_specs:
        for vx, vy in pts:
            if router.is_via_free(vx, vy, net_name, size=0.60, drill=0.30, clr=0.22, allow_in2_zone=True):
                router.add_via(vx, vy, 0.60, 0.30, net_name, clr=0.20)

    # =========================================================================
    # U1 (LM51770) MONOTONIC NON-CROSSING SPLAY FANOUT (0.50mm -> 1.25mm staggered pitch!)
    # =========================================================================
    u1_escape: dict[tuple[str, str], tuple[int, float, float]] = {}

    def _splay_row(pins: list[dict[str, Any]], direction: int, pad_edge_y: float, final_y: float) -> None:
        # direction = -1 (top row going UP), +1 (bottom row going DOWN)
        pins.sort(key=lambda d: d["x"])
        n = len(pins)
        # Spread target X evenly across 1.25 mm pitch (15 pins => 17.5 mm span: 51.25..68.75)
        x_start = 60.0 - 0.5 * (n - 1) * 1.25
        targets = [round((x_start + i * 1.25) / GRID_STEP) * GRID_STEP for i in range(n)]

        left_indices = [i for i in range(n) if targets[i] < pins[i]["x"] - 1e-4]
        right_indices = [i for i in range(n) if targets[i] > pins[i]["x"] + 1e-4]
        straight_indices = [i for i in range(n) if i not in left_indices and i not in right_indices]

        # Outermost pins turn earliest (closest to IC), inner pins step out by 0.40 mm per channel
        y_step = 0.40 * direction
        y_first = pad_edge_y + 0.40 * direction

        def _emit_pin(idx: int, ye: float | None) -> None:
            pd = pins[idx]
            px, py = pd["x"], pd["y"]
            tx = targets[idx]
            # Drop In2.Cu (tier 1) earliest, B.Cu (tier 2) middle, and extend F.Cu (tier 0) farthest past the vias!
            # That eliminates all cul-de-sacs and gives 3.75mm (bot) / 2.50mm (top) open pitch on every layer!
            if direction > 0:
                tier = idx % 3
                depth_slot = {1: 0, 2: 1, 0: 2}[tier]
            else:
                tier = idx % 2
                depth_slot = {1: 0, 0: 1}[tier]
            fy = final_y + (depth_slot * 1.25 * direction)
            if ye is not None:
                router.add_segment(px, py, px, ye, 0.18, "F.Cu", pd["net"], clr=0.14)
                router.add_segment(px, ye, tx, ye, 0.18, "F.Cu", pd["net"], clr=0.14)
                router.add_segment(tx, ye, tx, fy, 0.18, "F.Cu", pd["net"], clr=0.14)
            else:
                router.add_segment(px, py, tx, fy, 0.18, "F.Cu", pd["net"], clr=0.14)
            if tier > 0 and pd["net"] not in ("PGND", "AGND") and router.is_via_free(tx, fy, pd["net"], size=0.45, drill=0.20, clr=0.18, allow_in2_zone=False):
                router.add_via(tx, fy, 0.45, 0.20, pd["net"], clr=0.18)
                u1_escape[(pd["ref"], pd["num"])] = (tier, tx, fy)
            else:
                u1_escape[(pd["ref"], pd["num"])] = (0, tx, fy)

        for order, i in enumerate(left_indices):
            _emit_pin(i, y_first + order * y_step)

        for order, i in enumerate(reversed(right_indices)):
            _emit_pin(i, y_first + order * y_step)

        for i in straight_indices:
            _emit_pin(i, None)

    u1_top_pins = [pd for pd in u1["pads"] if pd["y"] < u1["by"] - 1.0 and not _is_nc_net(pd["net"])]
    u1_bot_pins = [pd for pd in u1["pads"] if pd["y"] > u1["by"] + 1.0 and not _is_nc_net(pd["net"])]
    _splay_row(u1_top_pins, direction=-1, pad_edge_y=42.85, final_y=39.00)
    _splay_row(u1_bot_pins, direction=+1, pad_edge_y=50.15, final_y=54.00)

    # Pre-connect U4 (REF3425): pin 3 (EN) <-> pin 4 (VIN) on VCC, direct drop U4.3 -> C15.1 (C_VREF_IN),
    # clean right-exit stub on pin 6 (VREF_2V5), and direct trace C_OPAMP_BYP.1 <-> U_OPAMP.8 (VCC)!
    u4 = fp_info["LOOP4_CV.U_VREF"]
    u4_p3 = next(pd for pd in u4["pads"] if pd["num"] == "3")
    u4_p4 = next(pd for pd in u4["pads"] if pd["num"] == "4")
    u4_p6 = next(pd for pd in u4["pads"] if pd["num"] == "6")
    c15 = fp_info["LOOP4_CV.C_VREF_IN.C"]
    c15_p1 = next(pd for pd in c15["pads"] if pd["num"] == "1")
    router.add_segment(u4_p3["x"], u4_p3["y"], u4_p4["x"], u4_p4["y"], 0.25, "F.Cu", "VCC", clr=0.16)
    router.add_segment(u4_p3["x"], u4_p3["y"], u4_p3["x"], c15_p1["y"], 0.25, "F.Cu", "VCC", clr=0.16)
    router.add_segment(u4_p3["x"], c15_p1["y"], c15_p1["x"], c15_p1["y"], 0.25, "F.Cu", "VCC", clr=0.16)
    u4_p6_ex = round((u4_p6["x"] + 1.50) / GRID_STEP) * GRID_STEP
    u4_p6_ey = round(u4_p6["y"] / GRID_STEP) * GRID_STEP
    router.add_segment(u4_p6["x"], u4_p6["y"], u4_p6_ex, u4_p6_ey, 0.22, "F.Cu", "VREF_2V5", clr=0.15)
    u1_escape[(u4_p6["ref"], u4_p6["num"])] = (0, u4_p6_ex, u4_p6_ey)
    u3 = fp_info["LOOP4_CV.U_OPAMP"]
    c14 = fp_info["LOOP4_CV.C_OPAMP_BYP.C"]
    u3_vp = next(pd for pd in u3["pads"] if pd["num"] == "8")
    c14_p1 = next(pd for pd in c14["pads"] if pd["num"] == "1")
    router.add_segment(c14_p1["x"], c14_p1["y"], u3_vp["x"], c14_p1["y"], 0.25, "F.Cu", "VCC", clr=0.16)
    router.add_segment(u3_vp["x"], c14_p1["y"], u3_vp["x"], u3_vp["y"], 0.25, "F.Cu", "VCC", clr=0.16)

    # Pre-route C_VCC (C8.1) directly to U1.31 (VCC) so LDO decoupling loop is ultra-tight!
    u1_vcc = next(pd for pd in u1["pads"] if pd["num"] == "31")
    c8 = fp_info["CTRL.C_VCC.C"]
    c8_p1 = next(pd for pd in c8["pads"] if pd["num"] == "1")
    router.route_pair(u1_escape[(u1_vcc["ref"], u1_vcc["num"])], (0, c8_p1["x"], c8_p1["y"]), "VCC", width=0.30, via_size=0.45, via_drill=0.20, clr=0.18)

    # Clean vertical escape stubs on J3 (2x5 2.54mm header): top row (odd pins) UP, bottom row (even pins) DOWN
    j3 = fp_info["SUP.J_CTRL"]
    for pd in j3["pads"]:
        if not pd["net"] or pd["net"] == "AGND":
            continue
        pno = int(pd["num"])
        ey = 62.50 if (pno % 2 == 1) else 69.25
        ex = round(pd["x"] / GRID_STEP) * GRID_STEP
        router.add_segment(pd["x"], pd["y"], ex, ey, 0.22, "F.Cu", pd["net"], clr=0.16)
        u1_escape[(pd["ref"], pd["num"])] = (0, ex, ey)

    # Pre-connect NT_GND directly to PGND plane (above) and AGND plane (below)
    nt = fp_info["CTRL.NT_GND"]
    nt_agnd = next(pd for pd in nt["pads"] if pd["net"] == "AGND")
    nt_pgnd = next(pd for pd in nt["pads"] if pd["net"] == "PGND")
    router.add_segment(nt_pgnd["x"], nt_pgnd["y"], nt_pgnd["x"], 44.5, 0.45, "F.Cu", "PGND", clr=0.18)
    router.add_via(nt_pgnd["x"], 44.5, 0.50, 0.25, "PGND", clr=0.20)
    router.add_segment(nt_agnd["x"], nt_agnd["y"], nt_agnd["x"], 48.5, 0.45, "F.Cu", "AGND", clr=0.18)
    router.add_via(nt_agnd["x"], 48.5, 0.50, 0.25, "AGND", clr=0.20)

    # =========================================================================
    # GROUND PAD VIA DROPS INTO SOLID In1.Cu / B.Cu PGND & AGND PLANES
    # =========================================================================
    def _drop_ground_via(pd: dict[str, Any], gnd_net: str, plane_poly: list[tuple[float, float]]) -> bool:
        if pd["is_tht"]:
            return True
        if pd["zpath"] == "CTRL.U_LM51770" and pd["num"] == "39":
            return True
        if pd["zpath"] == "CTRL.NT_GND":
            return True
        if (pd["ref"], pd["num"]) in u1_escape:
            _, sx, sy = u1_escape[(pd["ref"], pd["num"])]
        else:
            sx, sy = pd["x"], pd["y"]

        if gnd_net == "PGND":
            for zn, zly, zpoly, _ in power_zones:
                if zn == "PGND" and zly == "F.Cu" and _point_in_poly(sx, sy, zpoly):
                    return True

        best: tuple[float, float, float] | None = None
        for r_idx in range(1, 24):
            r = r_idx * 0.40
            for ang in range(0, 360, 20):
                vx = round((sx + r * math.cos(math.radians(ang))) / GRID_STEP) * GRID_STEP
                vy = round((sy + r * math.sin(math.radians(ang))) / GRID_STEP) * GRID_STEP
                if not _point_in_poly(vx, vy, plane_poly):
                    continue
                if router.is_via_free(vx, vy, gnd_net, size=0.45, drill=0.20, clr=0.20, allow_in2_zone=True):
                    ok = True
                    steps = max(2, int(math.ceil(math.hypot(vx - sx, vy - sy) / 0.15)))
                    nid = router.nid(gnd_net)
                    for s in range(1, steps):
                        px = sx + (vx - sx) * (s / steps)
                        py = sy + (vy - sy) * (s / steps)
                        gix, giy = _to_grid(px), _to_grid_y(py)
                        sub = router.occ[0, giy - 1 : giy + 2, gix - 1 : gix + 2]
                        if np.any((sub != 0) & (sub != nid)):
                            ok = False
                            break
                    if ok:
                        d = math.hypot(vx - sx, vy - sy)
                        if best is None or d < best[0]:
                            best = (d, vx, vy)
            if best is not None:
                break
        if best is None:
            return False
        _, vx, vy = best
        router.add_segment(sx, sy, vx, vy, 0.25, "F.Cu", gnd_net, clr=0.18)
        router.add_via(vx, vy, 0.45, 0.20, gnd_net, clr=0.20)
        return True

    gnd_failed: list[str] = []
    for pd in pads_by_net.get("PGND", []):
        if not _drop_ground_via(pd, "PGND", pgnd_in1_poly):
            gnd_failed.append(f"PGND:{pd['ref']}.{pd['num']}({pd['zpath']})")
    for pd in pads_by_net.get("AGND", []):
        if not _drop_ground_via(pd, "AGND", agnd_in1_poly):
            gnd_failed.append(f"AGND:{pd['ref']}.{pd['num']}({pd['zpath']})")
    if gnd_failed:
        print("Ground via fallback needed for:", gnd_failed)

    # =========================================================================
    # SIGNAL & POWER ROUTING (Ordered by Priority)
    # =========================================================================
    def _pad_anchor(pd: dict[str, Any]) -> tuple[int, float, float]:
        if (pd["ref"], pd["num"]) in u1_escape:
            return u1_escape[(pd["ref"], pd["num"])]
        return (0, pd["x"], pd["y"])

    def _net_in_fcu_zone(net: str, pd: dict[str, Any]) -> bool:
        for zn, zly, zpoly, _ in power_zones:
            if zn == net and zly == "F.Cu" and _point_in_poly(pd["x"], pd["y"], zpoly):
                return True
        return False

    def _net_style(net: str) -> tuple[float, float, float, float]:
        if net in ("HO1", "LO1", "HO2", "LO2", "CTRL.HB1", "CTRL.HB2"):
            return (0.30, 0.45, 0.20, 0.18)
        if net in ("SW1_K", "CS_L_K", "CTRL.CSA", "CTRL.CSB", "ISNSP", "ISNSN"):
            return (0.20, 0.45, 0.20, 0.18)
        if net in ("VCC", "VREF_2V5"):
            return (0.28, 0.45, 0.20, 0.18)
        if net in ("VBAT", "VIN", "VBUS", "SW1", "SW2", "CS_L"):
            return (0.30, 0.50, 0.25, 0.20)
        return (0.22, 0.45, 0.20, 0.18)

    priority_nets = [
        "SW1_K", "CS_L_K", "CTRL.CSA", "CTRL.CSB", "ISNSP", "ISNSN",
        "SW1", "SW2", "CTRL.HB1", "CTRL.HB2", "HO1", "LO1", "HO2", "LO2",
        "CTRL.FB", "COMP", "CTRL.COMP_MID", "CTRL.RT", "CTRL.SLOPE", "CTRL.CFG", "CTRL.SS_ATRK",
        "CC_ANO", "LOOP4_CV.CV_ANO", "CC_INN", "CC_OUT", "LOOP3_CC.CC_FB_MID", "CC_INP",
        "LOOP4_CV.CV_INN", "LOOP4_CV.CV_OUT", "LOOP4_CV.CV_FB_MID", "LOOP4_CV.CV_REF_1V",
        "LOOP4_CV.VBAT_DIV", "LOOP4_CV.CV_TRIM_D",
        "VBAT", "VREF_2V5", "VCC", "SYNC", "EN_UVLO", "IMONOUT", "INA_OUT", "NFLT", "DTRK", "MODE", "CV_SEL",
        "VIN", "VBUS", "CS_L",
    ]
    all_multi_nets = [n for n, pds in pads_by_net.items() if len(pds) > 1 and n not in ("PGND", "AGND")]
    for n in sorted(all_multi_nets):
        if n not in priority_nets:
            priority_nets.append(n)

    routed_ok = 0
    failed_routes: list[str] = []

    for net in priority_nets:
        pds = pads_by_net.get(net, [])
        if len(pds) < 2:
            continue
        width, vsize, vdrill, clr = _net_style(net)

        in_zone_idx = [i for i, pd in enumerate(pds) if _net_in_fcu_zone(net, pd)]
        out_zone_idx = [i for i in range(len(pds)) if i not in in_zone_idx]

        # Group pre-connected clusters (for VCC: U4.3/U4.4/C15.1, C14.1/U3.8, U1.31/C8.1)
        clusters: list[set[int]] = []
        if in_zone_idx:
            clusters.append(set(in_zone_idx))
            for i in out_zone_idx:
                clusters.append({i})
        elif net == "VCC":
            used: set[int] = set()
            def _find_i(zp: str, pnum: str) -> int | None:
                return next((i for i, pd in enumerate(pds) if pd["zpath"] == zp and pd["num"] == pnum), None)
            for grp in (
                [("LOOP4_CV.U_VREF", "3"), ("LOOP4_CV.U_VREF", "4"), ("LOOP4_CV.C_VREF_IN.C", "1")],
                [("LOOP4_CV.C_OPAMP_BYP.C", "1"), ("LOOP4_CV.U_OPAMP", "8")],
                [("CTRL.U_LM51770", "31"), ("CTRL.C_VCC.C", "1")],
            ):
                s = {idx for zp, pn in grp if (idx := _find_i(zp, pn)) is not None}
                if s:
                    clusters.append(s)
                    used.update(s)
            for i in range(len(pds)):
                if i not in used:
                    clusters.append({i})
        else:
            clusters = [{i} for i in range(len(pds))]

        # Kruskal/Prim merge across clusters with multi-anchor fallback if the closest pin is pinched!
        connected: set[int] = set(clusters[0])
        rem_clusters: list[set[int]] = list(clusters[1:])

        while rem_clusters:
            # Rank all (dist, cluster_idx, u, v) pairs so we connect nearest pair first and fall back cleanly
            cand_edges: list[tuple[float, int, int, int]] = []
            for c_idx, cl in enumerate(rem_clusters):
                for u in connected:
                    ax, ay = _pad_anchor(pds[u])[1:]
                    for v in cl:
                        bx, by = _pad_anchor(pds[v])[1:]
                        cand_edges.append((math.hypot(bx - ax, by - ay), c_idx, u, v))
            cand_edges.sort(key=lambda e: e[0])
            target_c_idx = cand_edges[0][1]
            # Try up to 6 closest pin pairs bridging connected <-> target cluster
            pair_tries = [e for e in cand_edges if e[1] == target_c_idx][:6]
            ok = False
            last_u, last_v = pair_tries[0][2], pair_tries[0][3]
            for _d, _ci, u, v in pair_tries:
                last_u, last_v = u, v
                start_a = _pad_anchor(pds[u])
                goal_a = _pad_anchor(pds[v])
                ok = router.route_pair(
                    start_a, goal_a, net, width=width, via_size=vsize, via_drill=vdrill, clr=clr
                )
                if not ok:
                    ok = router.route_pair(
                        start_a, goal_a, net, width=0.18, via_size=0.40, via_drill=0.20, clr=0.15
                    )
                if ok:
                    break
            if not ok:
                failed_routes.append(f"{net}: {pds[last_u]['ref']}.{pds[last_u]['num']} -> {pds[last_v]['ref']}.{pds[last_v]['num']}")
            else:
                routed_ok += 1
            connected.update(rem_clusters.pop(target_c_idx))

    print(f"Routing complete: {routed_ok} connections routed, {len(failed_routes)} failed.")
    if failed_routes:
        print("FAILED ROUTES:", failed_routes)

    # Post-routing zone-island stitching vias (never displace signal traces!)
    post_stitch: list[tuple[str, list[tuple[float, float]]]] = [
        ("VIN", [(28.5, 22.5), (30.5, 22.5), (33.5, 22.5), (37.0, 22.5), (40.5, 22.5), (27.5, 23.5)]),
        ("PGND", [(96.5, 30.8), (98.0, 40.0), (100.5, 31.2)]),
    ]
    for net_name, pts in post_stitch:
        for vx, vy in pts:
            if router.is_via_free(vx, vy, net_name, size=0.60, drill=0.30, clr=0.22, allow_in2_zone=True):
                router.add_via(vx, vy, 0.60, 0.30, net_name, clr=0.20)

    # =========================================================================
    # ASSEMBLE BOARD OUTLINE, SILKSCREEN, SEGMENTS, VIAS, AND ZONES
    # =========================================================================
    extra_lines: list[str] = []

    extra_lines.append(
        f'\t(gr_rect (start {OX:.3f} {OY:.3f}) (end {OX + BOARD_W:.3f} {OY + BOARD_H:.3f}) '
        f'(stroke (width 0.15) (type solid)) (fill none) (layer "Edge.Cuts") '
        f'(uuid "{_uid("board_outline")}"))'
    )

    board_labels = [
        ("4SBB LM51770 24V 20A/5A", 60.0, 3.0, 1.4, 0.22),
        ("BAT+", 9.5, 13.0, 1.1, 0.18),
        ("BAT-", 9.5, 39.2, 1.1, 0.18),
        ("BUS+", 111.5, 13.0, 1.1, 0.18),
        ("BUS-", 111.5, 39.2, 1.1, 0.18),
        ("MCU / DTRK", 99.0, 73.0, 1.0, 0.16),
    ]
    for idx, (txt, lx, ly, sz, th) in enumerate(board_labels):
        extra_lines.append(_gr_text_sexp(txt, lx, ly, sz, th, "F.SilkS", idx))

    for idx, (x0, y0, x1, y1, w, lyr, net) in enumerate(router.segments):
        extra_lines.append(_seg_sexp(x0, y0, x1, y1, w, lyr, net, idx))
    for idx, (vx, vy, vsz, vdr, net) in enumerate(router.vias):
        extra_lines.append(_via_sexp(vx, vy, vsz, vdr, net, idx))

    extra_lines.append(_zone_sexp("PGND", "In1.Cu", pgnd_in1_poly, priority=0, clearance=0.25, pad_connect="yes", seed="in1_pgnd"))
    extra_lines.append(_zone_sexp("AGND", "In1.Cu", agnd_in1_poly, priority=0, clearance=0.25, pad_connect="yes", seed="in1_agnd"))
    extra_lines.append(_zone_sexp("PGND", "B.Cu", pgnd_bcu_poly, priority=0, clearance=0.25, pad_connect="yes", seed="bcu_pgnd"))
    extra_lines.append(_zone_sexp("AGND", "B.Cu", agnd_bcu_poly, priority=0, clearance=0.25, pad_connect="yes", seed="bcu_agnd"))
    for idx, (znet, zlyr, zpoly, zprio) in enumerate(power_zones):
        extra_lines.append(
            _zone_sexp(znet, zlyr, zpoly, priority=zprio, clearance=0.25, min_thickness=0.25, pad_connect="yes", seed=f"pwr_{idx}")
        )

    emb_idx = raw_pcb.find("\n\t(embedded_files")
    if emb_idx < 0:
        emb_idx = raw_pcb.rfind("\n)")
    final_pcb = raw_pcb[:emb_idx] + "\n" + "\n".join(extra_lines) + raw_pcb[emb_idx:]
    PCB_PATH.write_text(final_pcb, encoding="utf-8")
    print(f"Wrote {PCB_PATH} ({len(router.segments)} segments, {len(router.vias)} vias, {4 + len(power_zones)} zones).")


if __name__ == "__main__":
    main()
