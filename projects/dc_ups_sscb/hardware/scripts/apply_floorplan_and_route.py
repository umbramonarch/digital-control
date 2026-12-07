from __future__ import annotations

import heapq
import json
import math
import re
import uuid
from pathlib import Path
from typing import Any

import numpy as np

RE_MOD_FLUSH = True


def _box_dilate(mask: np.ndarray, r: int) -> np.ndarray:
    if r <= 0:
        return mask
    h, w = mask.shape
    pad = np.pad(mask.astype(np.int32), ((r + 1, r), (r + 1, r)), mode="constant")
    cs = pad.cumsum(axis=0).cumsum(axis=1)
    k = 2 * r + 1
    sums = cs[k : k + h, k : k + w] - cs[:h, k : k + w] - cs[k : k + h, :w] + cs[:h, :w]
    return sums > 0

REPO_ROOT = Path(__file__).resolve().parents[2]
EDA_DIR = REPO_ROOT / "hardware" / "eda"
PCB_PATH = EDA_DIR / "dc_ups_sscb.kicad_pcb"
PRO_PATH = EDA_DIR / "dc_ups_sscb.kicad_pro"
AUDIT_PATH = REPO_ROOT / "reports" / "hardware" / "stage9_drc_audit.json"
PREVIEW_PATH = REPO_ROOT / "reports" / "pcb_layout_preview.png"

OX = 40.0
OY = 35.0
BOARD_W = 150.0
BOARD_H = 100.0

GRID_STEP = 0.25
NX = int(round(BOARD_W / GRID_STEP)) + 1
NY = int(round(BOARD_H / GRID_STEP)) + 1

ROUTE_LAYERS = ("F.Cu", "In2.Cu", "B.Cu")


def _uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"dc_ups_sscb:pcb:{seed}"))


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

    # Corner M3 mounting holes (CHASSIS_GND) + Chassis-to-PGND EMI/bleed tie
    p["H1"] = (5.0, 5.0, 0.0)
    p["H2"] = (145.0, 5.0, 0.0)
    p["H3"] = (5.0, 95.0, 0.0)
    p["H4"] = (145.0, 95.0, 0.0)
    p["C_CHASSIS_TIE.C"] = (5.0, 11.5, 0.0)
    p["R_CHASSIS_BLEED.R"] = (5.0, 15.0, 0.0)

    # =========================================================================
    # Z1: NW MAINS ENTRY (J_IN -> TVS -> L_CM_IN -> C_X/Y -> L_DM_IN -> ORING)
    # =========================================================================
    p["IN_PROT.J_IN"] = (15.5, 13.5, 0.0)
    p["IN_PROT.D_TVS_IN"] = (26.0, 13.5, 270.0)
    p["IN_PROT.L_CM_IN"] = (42.5, 13.5, 0.0)
    p["IN_PROT.C_Y_IN_1.C"] = (57.2, 4.8, 90.0)
    p["IN_PROT.C_Y_IN_2.C"] = (57.2, 9.6, 90.0)
    p["IN_PROT.C_X_IN_1.C"] = (57.2, 14.8, 90.0)
    p["IN_PROT.C_X_IN_2.C"] = (57.2, 20.0, 90.0)
    p["IN_PROT.L_DM_IN"] = (66.2, 11.5, 0.0)

    for idx in range(1, 6):
        p[f"IN_PROT.C_JIN_{idx}.C"] = (78.0 + (idx - 1) * 4.0, 4.5, 90.0)
    p["IN_PROT.R_JIN_DAMP_1.R"] = (78.0, 10.5, 0.0)
    p["IN_PROT.R_JIN_DAMP_2.R"] = (83.0, 10.5, 0.0)
    p["IN_PROT.C_JIN_DAMP_1"] = (80.3, 19.5, 0.0)
    p["IN_PROT.C_JIN_DAMP_2"] = (93.2, 19.5, 0.0)

    p["IN_PROT.Q_ORING"] = (102.5, 8.2, 270.0)
    p["IN_PROT.U_ORING"] = (104.5, 17.5, 0.0)
    p["IN_PROT.C_VCAP_IN.C"] = (104.5, 21.5, 0.0)
    p["IN_PROT.R_IN_EN_PU.R"] = (104.5, 24.5, 0.0)
    p["IN_PROT.R_MAINS_SNS_TOP.R"] = (88.5, 10.5, 0.0)
    p["IN_PROT.R_MAINS_SNS_BOT.R"] = (93.5, 10.5, 0.0)

    # =========================================================================
    # Z3b: NE INTERNAL VBUS BANK (4x330uF Bulk + 2x330uF RC Damper + MLCCs)
    # =========================================================================
    p["PWR_4SBB.C_BUS_BULK_1"] = (121.8, 9.5, 0.0)
    p["PWR_4SBB.C_BUS_BULK_2"] = (134.8, 9.5, 0.0)
    p["PWR_4SBB.C_BUS_BULK_3"] = (121.8, 21.2, 0.0)
    p["PWR_4SBB.C_BUS_BULK_4"] = (134.8, 21.2, 0.0)
    p["PWR_4SBB.C_DAMP_1"] = (121.8, 32.9, 0.0)
    p["PWR_4SBB.C_DAMP_2"] = (134.8, 32.9, 0.0)
    p["PWR_4SBB.R_DAMP_1.R"] = (121.0, 40.5, 0.0)
    p["PWR_4SBB.R_DAMP_2.R"] = (127.0, 40.5, 0.0)

    # 19x C_BUS_MLCC + 2x C_BUS_HF clustered right around Q3/C_BUS/S_MAIN
    for idx in range(1, 6):
        p[f"PWR_4SBB.C_BUS_MLCC_{idx}.C"] = (112.5, 4.5 + (idx - 1) * 3.8, 0.0)
    for idx in range(6, 13):
        p[f"PWR_4SBB.C_BUS_MLCC_{idx}.C"] = (145.5, 12.0 + (idx - 6) * 3.8, 0.0)
    for idx in range(13, 20):
        p[f"PWR_4SBB.C_BUS_MLCC_{idx}.C"] = (118.5 + (idx - 13) * 3.8, 44.5, 90.0)
    p["PWR_4SBB.C_BUS_HF_1.C"] = (110.5, 24.5, 90.0)
    p["PWR_4SBB.C_BUS_HF_2.C"] = (113.5, 24.5, 90.0)

    # =========================================================================
    # Z2: WEST-MID BATTERY ENTRY (J_BAT -> TVS -> L_CM_BAT -> L_DM_BAT -> BAT_RP)
    # =========================================================================
    p["IN_PROT.J_BAT"] = (11.5, 36.5, 0.0)
    p["IN_PROT.D_TVS_BAT"] = (22.0, 36.5, 270.0)
    p["IN_PROT.L_CM_BAT"] = (38.0, 36.5, 0.0)
    p["IN_PROT.C_Y_BAT_1.C"] = (24.5, 48.2, 0.0)
    p["IN_PROT.C_Y_BAT_2.C"] = (29.5, 48.2, 0.0)
    p["IN_PROT.C_X_BAT_1.C"] = (35.0, 48.2, 0.0)
    p["IN_PROT.C_X_BAT_2.C"] = (40.0, 48.2, 0.0)
    p["IN_PROT.L_DM_BAT"] = (57.5, 34.5, 0.0)
    p["IN_PROT.C_JBAT_DAMP_1"] = (11.5, 55.8, 0.0)
    p["IN_PROT.C_JBAT_DAMP_2"] = (24.5, 55.8, 0.0)
    p["IN_PROT.R_JBAT_DAMP_1.R"] = (11.5, 48.8, 0.0)
    p["IN_PROT.R_JBAT_DAMP_2.R"] = (17.5, 48.8, 0.0)

    p["IN_PROT.Q_BAT_RP"] = (57.0, 48.0, 270.0)
    p["IN_PROT.U_BAT_RP"] = (46.0, 51.0, 0.0)
    p["IN_PROT.C_VCAP_BAT.C"] = (46.0, 54.5, 0.0)
    p["IN_PROT.R_BAT_EN_PU.R"] = (46.0, 57.5, 0.0)

    # =========================================================================
    # Z3a: CENTER 4SBB POWER STAGE (TI Fig 9-20 inline flow)
    # =========================================================================
    p["PWR_4SBB.R_ISNS"] = (67.8, 45.5, 0.0)
    p["PWR_4SBB.C_IN_BULK_1"] = (71.5, 32.5, 0.0)
    p["PWR_4SBB.C_IN_MLCC_1.C"] = (67.5, 40.5, 90.0)
    p["PWR_4SBB.C_IN_MLCC_2.C"] = (71.5, 40.5, 90.0)
    p["PWR_4SBB.C_IN_MLCC_3.C"] = (75.5, 40.5, 90.0)
    for idx in range(1, 5):
        p[f"PWR_4SBB.C_IN_HF_{idx}.C"] = (79.5 + (idx - 1) * 2.5, 27.5, 90.0)

    p["PWR_4SBB.Q1_HO1"] = (82.0, 33.5, 0.0)
    p["PWR_4SBB.Q2_LO1"] = (82.0, 42.0, 0.0)
    p["PWR_4SBB.R_CS"] = (89.0, 38.0, 0.0)
    p["PWR_4SBB.L1"] = (100.5, 38.0, 0.0)
    p["PWR_4SBB.Q3_HO2"] = (111.5, 33.5, 0.0)
    p["PWR_4SBB.Q4_LO2"] = (111.5, 42.0, 0.0)

    # =========================================================================
    # Z4: CENTER-SOUTH LM51770 CONTROLLER + LOOP3_CC + LOOP4_CV (AGND island)
    # =========================================================================
    p["CTRL.U_LM51770"] = (75.5, 58.0, 90.0)
    p["CTRL.NT_GND_4SBB"] = (84.0, 52.0, 90.0)

    # Controller passives around U_LM51770
    p["CTRL.R_DIFF1.R"] = (65.2, 48.5, 0.0)
    p["CTRL.R_DIFF2.R"] = (68.6, 48.5, 0.0)
    p["CTRL.C_DIFF.C"] = (65.2, 50.8, 0.0)
    p["CTRL.C_BST1.C"] = (73.5, 48.8, 180.0)
    p["CTRL.C_VCC.C"] = (77.0, 48.8, 0.0)
    p["CTRL.C_BST2.C"] = (80.5, 48.8, 0.0)

    p["CTRL.R_UVLO_TOP.R"] = (63.5, 67.8, 0.0)
    p["CTRL.R_UVLO_BOT.R"] = (63.5, 71.0, 0.0)
    p["CTRL.R_IMON.R"] = (67.5, 67.8, 0.0)
    p["CTRL.C_IMON2.C"] = (67.5, 71.0, 0.0)
    p["CTRL.R_NFLT_PU.R"] = (71.5, 67.8, 0.0)
    p["CTRL.R_MODE_PU.R"] = (71.5, 71.0, 0.0)
    p["CTRL.R_CFG.R"] = (75.5, 67.8, 0.0)
    p["CTRL.R_SLOPE.R"] = (75.5, 71.0, 0.0)
    p["CTRL.R_RT.R"] = (79.5, 67.8, 0.0)
    p["CTRL.C_SS.C"] = (79.5, 71.0, 0.0)
    p["CTRL.R_C1.R"] = (83.0, 67.8, 0.0)
    p["CTRL.C_C1.C"] = (83.0, 71.0, 0.0)
    p["CTRL.C_C2.C"] = (82.5, 60.5, 90.0)
    p["CTRL.R_FB_BOT.R"] = (82.5, 56.5, 90.0)
    p["CTRL.R_FB_TOP.R"] = (85.2, 56.5, 90.0)

    # LOOP3_CC
    p["LOOP3_CC.U_INA"] = (57.5, 61.5, 0.0)
    p["LOOP3_CC.C_INA_BYP.C"] = (57.5, 66.5, 0.0)
    p["LOOP3_CC.U_CC_OA"] = (57.5, 74.0, 0.0)
    p["LOOP3_CC.C_CC_OA_BYP.C"] = (57.5, 79.0, 0.0)
    p["LOOP3_CC.D_CC"] = (64.5, 76.0, 0.0)
    p["LOOP3_CC.R_CC_REF_TOP.R"] = (56.5, 83.5, 0.0)
    p["LOOP3_CC.R_CC_REF_BOT.R"] = (56.5, 86.5, 0.0)
    p["LOOP3_CC.R_CC_IN.R"] = (61.0, 83.5, 0.0)
    p["LOOP3_CC.R_CC.R"] = (61.0, 86.5, 0.0)
    p["LOOP3_CC.C_CC1.C"] = (65.5, 83.5, 0.0)
    p["LOOP3_CC.C_CC2.C"] = (65.5, 86.5, 0.0)
    p["LOOP3_CC.R_CC_ISO.R"] = (64.5, 80.5, 0.0)

    # LOOP4_CV
    p["LOOP4_CV.U_CV_OA"] = (70.8, 76.5, 0.0)
    p["LOOP4_CV.C_CV_OA_BYP.C"] = (70.8, 81.5, 0.0)
    p["LOOP4_CV.D_CV"] = (77.0, 76.5, 0.0)
    p["LOOP4_CV.Q_CV_MODE"] = (77.0, 81.5, 0.0)
    p["LOOP4_CV.R_CV_REF_TOP.R"] = (70.0, 86.0, 0.0)
    p["LOOP4_CV.R_CV_REF_BOT.R"] = (70.0, 89.0, 0.0)
    p["LOOP4_CV.R_CV_IN.R"] = (74.5, 86.0, 0.0)
    p["LOOP4_CV.R_CV.R"] = (74.5, 89.0, 0.0)
    p["LOOP4_CV.C_CV1.C"] = (79.0, 86.0, 0.0)
    p["LOOP4_CV.C_CV2.C"] = (79.0, 89.0, 0.0)
    p["LOOP4_CV.R_CV_ISO.R"] = (83.5, 83.0, 0.0)
    p["LOOP4_CV.R_CV_TOP.R"] = (83.5, 86.5, 0.0)
    p["LOOP4_CV.R_CV_BOT.R"] = (83.5, 90.0, 0.0)
    p["LOOP4_CV.R_CV_TRIM.R"] = (83.5, 93.5, 0.0)

    # =========================================================================
    # Z5: SW AUXILIARY POWER (LMR51606 + REF3425) & MCU (TM4C123 + J_CTRL)
    # =========================================================================
    p["AUX.U_LDO_12V"] = (10.5, 65.5, 0.0)
    p["AUX.C_IN_12V.C"] = (5.0, 65.5, 90.0)
    p["AUX.C_CB_12V.C"] = (14.5, 64.0, 0.0)
    p["AUX.R_EN_12V.R"] = (5.0, 69.0, 0.0)
    p["AUX.L_12V"] = (19.5, 65.5, 0.0)
    p["AUX.R_FB_12V_TOP.R"] = (15.0, 70.5, 0.0)
    p["AUX.R_FB_12V_BOT.R"] = (15.0, 73.5, 0.0)
    p["AUX.C_OUT_12V_1.C"] = (20.5, 71.0, 0.0)
    p["AUX.C_OUT_12V_2.C"] = (20.5, 74.5, 0.0)

    p["AUX.U_LDO_3V3"] = (10.5, 77.5, 0.0)
    p["AUX.C_IN_3V3.C"] = (5.0, 77.5, 90.0)
    p["AUX.C_CB_3V3.C"] = (14.5, 77.0, 0.0)
    p["AUX.R_EN_3V3.R"] = (5.0, 81.5, 0.0)
    p["AUX.L_3V3"] = (19.5, 80.5, 0.0)
    p["AUX.R_FB_3V3_TOP.R"] = (15.0, 86.0, 0.0)
    p["AUX.R_FB_3V3_BOT.R"] = (15.0, 89.0, 0.0)
    p["AUX.C_OUT_3V3_1.C"] = (20.5, 86.0, 0.0)
    p["AUX.C_OUT_3V3_2.C"] = (20.5, 89.5, 0.0)

    p["AUX.U_VREF"] = (12.0, 94.0, 0.0)
    p["AUX.C_REF_IN.C"] = (17.0, 93.0, 0.0)
    p["AUX.C_REF_OUT.C"] = (17.0, 96.0, 0.0)

    p["MCU.U_MCU"] = (37.5, 76.5, 0.0)
    p["MCU.Y_MCU"] = (46.0, 76.5, 90.0)
    p["MCU.C_OSC_1.C"] = (49.3, 77.6, 0.0)
    p["MCU.C_OSC_2.C"] = (46.0, 73.3, 0.0)
    p["MCU.U_WDT"] = (49.8, 71.0, 0.0)
    p["MCU.C_WDT_BYP.C"] = (52.6, 70.2, 90.0)
    p["MCU.R_WDT_RST.R"] = (49.8, 67.2, 0.0)
    p["MCU.R_EXT_RST_PU.R"] = (50.5, 80.5, 0.0)

    p["MCU.FB_VDDA"] = (26.5, 71.5, 0.0)
    p["MCU.C_VDDA_1.C"] = (26.5, 74.5, 0.0)
    p["MCU.C_VDDA_2.C"] = (26.5, 77.5, 0.0)
    p["MCU.C_VDDC_1.C"] = (37.5, 66.5, 90.0)
    p["MCU.C_VDDC_2.C"] = (40.5, 66.5, 90.0)
    p["MCU.C_VDDC_3.C"] = (37.5, 86.5, 90.0)
    p["MCU.C_MCU_VDD_1.C"] = (26.5, 80.5, 0.0)
    p["MCU.C_MCU_VDD_2.C"] = (41.0, 86.5, 90.0)
    p["MCU.C_MCU_VDD_3.C"] = (44.0, 86.5, 90.0)
    p["MCU.C_MCU_VDD_4.C"] = (44.0, 66.5, 90.0)

    p["MCU.D_CLAMP_ADC_IL"] = (28.5, 63.2, 0.0)
    p["MCU.D_CLAMP_ADC_VOUT"] = (33.5, 63.2, 0.0)
    p["MCU.D_CLAMP_ADC_VBUS"] = (38.5, 63.2, 0.0)
    p["MCU.D_CLAMP_ADC_VBAT"] = (43.5, 63.2, 0.0)
    p["MCU.D_CLAMP_ADC_MAINS"] = (48.5, 63.2, 0.0)

    p["MCU.R_SWD_PU.R"] = (30.0, 89.5, 0.0)
    p["MCU.R_UART_PU.R"] = (34.5, 89.5, 0.0)
    p["MCU.R_LED_OK.R"] = (39.5, 89.5, 0.0)
    p["MCU.R_LED_FLT.R"] = (44.5, 89.5, 0.0)

    p["MCU.R_VBUS_TOP.R"] = (50.5, 83.2, 0.0)
    p["MCU.R_VBUS_BOT.R"] = (50.5, 86.0, 0.0)
    p["MCU.R_VBAT_TOP.R"] = (50.5, 89.0, 0.0)
    p["MCU.R_VBAT_BOT.R"] = (50.5, 92.0, 0.0)
    p["MCU.R_NTC_PU_4SBB.R"] = (56.5, 91.0, 0.0)
    p["MCU.RT_NTC_4SBB.R"] = (56.5, 94.0, 0.0)
    p["MCU.R_NTC_PU_OCP.R"] = (62.5, 91.0, 0.0)
    p["MCU.RT_NTC_OCP.R"] = (62.5, 94.0, 0.0)

    p["MCU.J_CTRL"] = (30.0, 94.0, 0.0)

    # =========================================================================
    # Z6: SE BUCK OCP + J_OUT (S_MAIN -> D_FREE / L_OCP -> R_SHUNT_OCP -> J_OUT)
    # =========================================================================
    p["PWR_BUCK.S_MAIN"] = (99.0, 52.5, 0.0)
    p["PWR_BUCK.U_GATE_DRV"] = (90.5, 57.5, 270.0)
    p["PWR_BUCK.R_GATE_OCP.R"] = (89.0, 62.0, 90.0)
    p["PWR_BUCK.C_BOOT_OCP.C"] = (91.5, 49.0, 0.0)
    p["PWR_BUCK.C_DRV_BYP.C"] = (90.5, 52.5, 0.0)
    p["PWR_BUCK.D_BLANK"] = (87.5, 66.0, 0.0)
    p["PWR_BUCK.R_DRV_INP_SER.R"] = (85.5, 61.5, 0.0)
    p["PWR_BUCK.R_BUCK_EN_PD.R"] = (87.5, 69.5, 0.0)

    p["PWR_BUCK.NT_GND_BUCK"] = (89.0, 72.5, 0.0)
    p["PWR_BUCK.U_HW_CMP"] = (87.2, 76.8, 0.0)
    p["PWR_BUCK.R_CMP_TOP.R"] = (81.5, 72.6, 0.0)
    p["PWR_BUCK.R_CMP_BOT.R"] = (81.5, 75.1, 0.0)
    p["PWR_BUCK.R_CMP_HYST.R"] = (81.5, 77.6, 0.0)
    p["PWR_BUCK.C_CMP_BYP.C"] = (87.8, 80.8, 0.0)
    p["PWR_BUCK.R_CMP_TO_DRV.R"] = (87.8, 83.2, 0.0)

    p["PWR_BUCK.D_FREE"] = (99.3, 74.0, 180.0)
    p["PWR_BUCK.R_SNUB.R"] = (105.7, 50.5, 90.0)
    p["PWR_BUCK.C_SNUB.C"] = (105.7, 55.8, 90.0)

    p["PWR_BUCK.L_OCP"] = (122.6, 64.0, 270.0)
    p["PWR_BUCK.J_OUT"] = (143.4, 68.5, 180.0)

    p["PWR_BUCK.R_SHUNT_OCP"] = (123.5, 83.4, 0.0)
    p["PWR_BUCK.R_OCP_DIFF1.R"] = (115.5, 82.5, 0.0)
    p["PWR_BUCK.R_OCP_DIFF2.R"] = (115.5, 85.0, 0.0)
    p["PWR_BUCK.U_INA_OCP"] = (72.0, 95.0, 0.0)
    p["PWR_BUCK.C_INA_OCP_BYP.C"] = (78.0, 95.0, 0.0)

    p["PWR_BUCK.D_CLAMP"] = (132.0, 92.0, 270.0)
    p["PWR_BUCK.D_TVS_OUT"] = (143.8, 84.5, 270.0)
    p["PWR_BUCK.C_OUT_BULK_1"] = (95.5, 92.0, 0.0)
    p["PWR_BUCK.C_OUT_BULK_2"] = (109.0, 92.0, 0.0)
    p["PWR_BUCK.C_OUT_MLCC_1.C"] = (118.0, 89.5, 90.0)
    p["PWR_BUCK.C_OUT_MLCC_2.C"] = (121.6, 89.5, 90.0)
    p["PWR_BUCK.C_OUT_MLCC_3.C"] = (118.0, 94.8, 90.0)
    p["PWR_BUCK.C_OUT_MLCC_4.C"] = (121.6, 94.8, 90.0)
    for idx in range(1, 7):
        p[f"PWR_BUCK.C_OUT_HF_{idx}.C"] = (141.5, 48.2 + (idx - 1) * 1.65, 0.0)
    for idx in range(7, 13):
        p[f"PWR_BUCK.C_OUT_HF_{idx}.C"] = (146.5, 48.2 + (idx - 7) * 1.65, 0.0)
    p["PWR_BUCK.R_VOUT_SNS_TOP.R"] = (83.5, 97.2, 0.0)
    p["PWR_BUCK.R_VOUT_SNS_BOT.R"] = (86.8, 97.2, 0.0)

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
                "track_width": 0.22,
                "via_diameter": 0.45,
                "via_drill": 0.2,
                "wire_width": 6,
            },
            {
                "clearance": 0.2,
                "name": "Power_40A",
                "pcb_color": "rgb(200, 40, 40)",
                "priority": 1,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 2.0,
                "via_diameter": 0.6,
                "via_drill": 0.3,
            },
            {
                "clearance": 0.2,
                "name": "Switch_Node_HV",
                "pcb_color": "rgb(210, 120, 0)",
                "priority": 2,
                "schematic_color": "rgba(0, 0, 0, 0.000)",
                "track_width": 1.5,
                "via_diameter": 0.6,
                "via_drill": 0.3,
            },
            {
                "clearance": 0.18,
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
                "track_width": 0.22,
                "via_diameter": 0.45,
                "via_drill": 0.2,
            },
        ],
        "netclass_patterns": [
            {"netclass": "Power_40A", "pattern": "*J_IN*"},
            {"netclass": "Power_40A", "pattern": "*J_BAT*"},
            {"netclass": "Power_40A", "pattern": "*J_OUT*"},
            {"netclass": "Power_40A", "pattern": "*MAINS_IN_FILT*"},
            {"netclass": "Power_40A", "pattern": "*BAT_RP_SOURCE*"},
            {"netclass": "Power_40A", "pattern": "VBAT_4SBB"},
            {"netclass": "Power_40A", "pattern": "VIN_4SBB"},
            {"netclass": "Power_40A", "pattern": "VBUS"},
            {"netclass": "Power_40A", "pattern": "PGND*"},
            {"netclass": "Power_40A", "pattern": "*BUCK_IND_OUT*"},
            {"netclass": "Switch_Node_HV", "pattern": "SW1"},
            {"netclass": "Switch_Node_HV", "pattern": "SW2"},
            {"netclass": "Switch_Node_HV", "pattern": "*SW_OCP*"},
            {"netclass": "Switch_Node_HV", "pattern": "*OCP_BST*"},
            {"netclass": "Gate_Drive", "pattern": "HO1"},
            {"netclass": "Gate_Drive", "pattern": "LO1"},
            {"netclass": "Gate_Drive", "pattern": "HO2"},
            {"netclass": "Gate_Drive", "pattern": "LO2"},
            {"netclass": "Gate_Drive", "pattern": "*OCP_GATE*"},
            {"netclass": "Gate_Drive", "pattern": "*HB*"},
            {"netclass": "Kelvin_Diff", "pattern": "CS_S*"},
            {"netclass": "Kelvin_Diff", "pattern": "ISNS_*"},
            {"netclass": "Kelvin_Diff", "pattern": "*OCP_S*"},
            {"netclass": "Kelvin_Diff", "pattern": "*OCP_INA*"},
            {"netclass": "Analog_Quiet", "pattern": "AGND"},
            {"netclass": "Analog_Quiet", "pattern": "VREF_2V5"},
            {"netclass": "Analog_Quiet", "pattern": "VDD_*"},
            {"netclass": "Analog_Quiet", "pattern": "VCC_5V"},
            {"netclass": "Analog_Quiet", "pattern": "COMP"},
        ],
    }
    PRO_PATH.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")


def _update_stackup(pcb_text: str) -> str:
    pcb_text = re.sub(r"\(thickness\s+[0-9.]+\)", "(thickness 1.68)", pcb_text, count=1)
    for lyr in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"):
        pat = rf'(\(layer\s+"{re.escape(lyr)}"\s*\n\s*\(type\s+"copper"\)\s*\n\s*\(thickness\s+)[0-9.]+(\))'
        pcb_text = re.sub(pat, r"\g<1>0.07\g<2>", pcb_text)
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
    return (not net) or (".NC_" in net) or net.startswith("NC_")


def _to_grid(v: float) -> int:
    return max(0, min(NX - 1, int(round(v / GRID_STEP))))


def _to_grid_y(v: float) -> int:
    return max(0, min(NY - 1, int(round(v / GRID_STEP))))


class MultiLayerRouter:
    def __init__(self) -> None:
        self.layers = ROUTE_LAYERS
        self.occ = np.zeros((len(self.layers), NY, NX), dtype=np.int32)
        self.fcu_zone_occ = np.zeros((NY, NX), dtype=np.int32)
        self.in2_zone_occ = np.zeros((NY, NX), dtype=np.int32)
        self.via_occ = np.zeros((NY, NX), dtype=np.int32)
        self.hole_via_block = np.zeros((NY, NX), dtype=bool)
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
            rad = drill * 0.5 + 0.10 + 0.30
            ix0 = max(0, int(math.floor((x - rad) / GRID_STEP)))
            ix1 = min(NX - 1, int(math.ceil((x + rad) / GRID_STEP)))
            iy0 = max(0, int(math.floor((y - rad) / GRID_STEP)))
            iy1 = min(NY - 1, int(math.ceil((y + rad) / GRID_STEP)))
            rad2 = rad * rad
            for iy in range(iy0, iy1 + 1):
                dy2 = (iy * GRID_STEP - y) ** 2
                for ix in range(ix0, ix1 + 1):
                    if (ix * GRID_STEP - x) ** 2 + dy2 < rad2:
                        self.hole_via_block[iy, ix] = True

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
        tol: float = 0.09,
    ) -> None:
        id_val = self.nid(net)
        a0 = x0 - pad_margin - tol
        a1 = x1 + pad_margin + tol
        b0 = y0 - pad_margin - tol
        b1 = y1 + pad_margin + tol
        ix0 = max(0, int(math.ceil(a0 / GRID_STEP)))
        ix1 = min(NX - 1, int(math.floor(a1 / GRID_STEP)))
        iy0 = max(0, int(math.ceil(b0 / GRID_STEP)))
        iy1 = min(NY - 1, int(math.floor(b1 / GRID_STEP)))
        if ix0 > ix1:
            cx = _to_grid((x0 + x1) * 0.5)
            ix0 = ix1 = cx
        if iy0 > iy1:
            cy = _to_grid_y((y0 + y1) * 0.5)
            iy0 = iy1 = cy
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

    def mark_board_edge(self, margin: float = 0.65) -> None:
        m = int(math.ceil(margin / GRID_STEP))
        self.occ[:, :m, :] = -1
        self.occ[:, NY - m :, :] = -1
        self.occ[:, :, :m] = -1
        self.occ[:, :, NX - m :] = -1
        self.via_occ[:m, :] = -1
        self.via_occ[NY - m :, :] = -1
        self.via_occ[:, :m] = -1
        self.via_occ[:, NX - m :] = -1

    def add_segment(self, x0: float, y0: float, x1: float, y1: float, width: float, layer: str, net: str) -> None:
        if math.hypot(x1 - x0, y1 - y0) < 1e-4:
            return
        self.segments.append((x0, y0, x1, y1, width, layer, net))
        li = self.layers.index(layer)
        half_w = width * 0.5
        steps = max(1, int(math.ceil(math.hypot(x1 - x0, y1 - y0) / (GRID_STEP * 0.5))))
        for s in range(steps + 1):
            t = s / steps
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            self.mark_rect([li], px, py, px, py, net, pad_margin=half_w, mark_via=False)

    def add_via(self, x: float, y: float, size: float, drill: float, net: str) -> None:
        self.vias.append((x, y, size, drill, net))
        self.register_hole(x, y, drill)
        half_v = size * 0.5
        vtol = 0.04 if size <= 0.42 else 0.09
        self.mark_rect([0, 1, 2], x, y, x, y, net, pad_margin=half_v, mark_via=True, tol=vtol)

    def is_via_free(
        self,
        x: float,
        y: float,
        net: str,
        size: float = 0.45,
        drill: float = 0.20,
        clr: float = 0.20,
        allow_in2_zone: bool = True,
    ) -> bool:
        if not self.hole_clear(x, y, drill, min_gap=0.30):
            return False
        id_val = self.nid(net)
        rad = size * 0.5 + clr
        ix0 = max(0, int(math.floor((x - rad) / GRID_STEP)))
        ix1 = min(NX - 1, int(math.ceil((x + rad) / GRID_STEP)))
        iy0 = max(0, int(math.floor((y - rad) / GRID_STEP)))
        iy1 = min(NY - 1, int(math.ceil((y + rad) / GRID_STEP)))
        if ix0 <= 2 or ix1 >= NX - 3 or iy0 <= 2 or iy1 >= NY - 3:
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
        width: float = 0.22,
        via_size: float = 0.45,
        via_drill: float = 0.20,
        allowed_layers: tuple[int, ...] = (0, 1, 2),
        clr: float = 0.18,
    ) -> bool:
        id_val = self.nid(net)
        sl, sx, sy = start
        gl, gx, gy = goal
        six, siy = _to_grid(sx), _to_grid_y(sy)
        gix, giy = _to_grid(gx), _to_grid_y(gy)

        if (sl, six, siy) == (gl, gix, giy):
            if math.hypot(gx - sx, gy - sy) > 1e-3:
                self.add_segment(sx, sy, gx, gy, width, self.layers[sl], net)
            return True

        pad_r = max(1, int(math.ceil((width * 0.5 + clr) / GRID_STEP)))
        via_r = max(1, int(math.ceil((via_size * 0.5 + clr + 0.02) / GRID_STEP)))

        foreign0 = (self.occ[0] != 0) & (self.occ[0] != id_val)
        foreign0_full = foreign0 | ((self.fcu_zone_occ != 0) & (self.fcu_zone_occ != id_val))
        foreign1 = ((self.occ[1] != 0) & (self.occ[1] != id_val)) | (
            (self.in2_zone_occ != 0) & (self.in2_zone_occ != id_val)
        )
        foreign2 = (self.occ[2] != 0) & (self.occ[2] != id_val)

        cell_free = np.empty((3, NY, NX), dtype=bool)
        cell_free[0] = ~_box_dilate(foreign0_full, pad_r)
        cell_free[1] = ~_box_dilate(foreign1, pad_r)
        cell_free[2] = ~_box_dilate(foreign2, pad_r)

        # Fine-pitch escape halo (up to 10 cells = 2.5 mm around start/goal):
        # allow 1-cell clearance (0.25 mm from marked centers) to exit 0.50 mm pitch leads cleanly.
        tight0 = ~_box_dilate(foreign0_full, 1)
        tight1 = ~_box_dilate(foreign1, 1)
        tight2 = ~_box_dilate(foreign2, 1)
        for li_e, cix, ciy in ((sl, six, siy), (gl, gix, giy)):
            x0h, x1h = max(2, cix - 10), min(NX - 3, cix + 10)
            y0h, y1h = max(2, ciy - 10), min(NY - 3, ciy + 10)
            tight = (tight0, tight1, tight2)[li_e]
            cell_free[li_e, y0h : y1h + 1, x0h : x1h + 1] |= tight[y0h : y1h + 1, x0h : x1h + 1]

        cell_free[:, :2, :] = False
        cell_free[:, NY - 2 :, :] = False
        cell_free[:, :, :2] = False
        cell_free[:, :, NX - 2 :] = False
        cell_free[sl, siy, six] = True
        cell_free[gl, giy, gix] = True

        foreign_via = (
            ((self.occ[0] != 0) & (self.occ[0] != id_val))
            | ((self.occ[1] != 0) & (self.occ[1] != id_val))
            | ((self.occ[2] != 0) & (self.occ[2] != id_val))
            | ((self.via_occ != 0) & (self.via_occ != id_val))
        )
        via_free = (~_box_dilate(foreign_via, via_r)) & (~self.hole_via_block)
        via_free[:3, :] = False
        via_free[NY - 3 :, :] = False
        via_free[:, :3] = False
        via_free[:, NX - 3 :] = False

        pq: list[tuple[float, float, int, int, int, int]] = []
        start_state = (sl, six, siy)
        g_cost: dict[tuple[int, int, int], float] = {start_state: 0.0}
        parent: dict[tuple[int, int, int], tuple[int, int, int]] = {}
        heapq.heappush(pq, (abs(gix - six) + abs(giy - siy), 0.0, sl, six, siy, -1))
        goal_state = (gl, gix, giy)

        dirs = ((1, 0), (-1, 0), (0, 1), (0, -1))
        expansions = 0
        max_expansions = 350000 if clr <= 0.126 else (220000 if clr <= 0.135 else 65000)
        h_weight = 1.08 if clr <= 0.126 else (1.15 if clr <= 0.135 else 1.45)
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

            cf_layer = cell_free[li]
            for d_idx, (dx, dy) in enumerate(dirs):
                nx, ny = ix + dx, iy + dy
                if not cf_layer[ny, nx]:
                    continue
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
                g_cost[nst] = ng
                parent[nst] = st
                h = h_weight * (abs(gix - nx) + abs(giy - ny)) + (6.0 if li != gl else 0.0)
                heapq.heappush(pq, (ng + h, ng, li, nx, ny, d_idx))

            if len(allowed_layers) > 1 and via_free[iy, ix]:
                for nli in allowed_layers:
                    if nli == li:
                        continue
                    if not cell_free[nli, iy, ix]:
                        continue
                    nst = (nli, ix, iy)
                    ng = gc + 8.5
                    if ng >= g_cost.get(nst, 1e18):
                        continue
                    g_cost[nst] = ng
                    parent[nst] = st
                    h = h_weight * (abs(gix - ix) + abs(giy - iy)) + (6.0 if nli != gl else 0.0)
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
            self.add_segment(sx, sy, fx0, fy0, width, self.layers[sl], net)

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
                    )
                self.add_via(prev[1] * GRID_STEP, prev[2] * GRID_STEP, via_size, via_drill, net)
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
            )

        gx0, gy0 = gix * GRID_STEP, giy * GRID_STEP
        if math.hypot(gx - gx0, gy - gy0) > 1e-3:
            self.add_segment(gx0, gy0, gx, gy, width, self.layers[gl], net)
        return True


def _reposition_footprint_block(
    block: str,
    bx: float,
    by: float,
    deg: float,
    ref_offset: tuple[float, float, float],
) -> str:
    at_str = f"(at {OX + bx:.3f} {OY + by:.3f}" + (f" {deg:.1f})" if abs(deg) > 1e-6 else ")")
    block = re.sub(
        r'(\n\t\t\(uuid "[^"]+"\)\n\t\t)\(at\s+[-0-9.]+\s+[-0-9.]+(?:\s+[-0-9.]+)?\)',
        rf"\g<1>{at_str}",
        block,
        count=1,
    )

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

    rx, ry, rsz = ref_offset

    def _repl_ref(m: re.Match[str]) -> str:
        s = m.group(0)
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
            "bbox": bbox,
            "crtyd": crtyd,
            "pads": pads_abs,
            "start": start,
            "end": end,
            "block": blk,
        }

    if missing_paths:
        raise RuntimeError(f"Missing placements ({len(missing_paths)}): {missing_paths}")

    overlaps: list[str] = []
    items = list(fp_info.values())
    for i, a in enumerate(items):
        ax0, ay0, ax1, ay1 = a["bbox"]
        if ax0 < 0.3 or ay0 < 0.3 or ax1 > BOARD_W - 0.3 or ay1 > BOARD_H - 0.3:
            overlaps.append(f"OUT_OF_BOUNDS {a['zpath']} ({a['ref']}): ({ax0:.2f},{ay0:.2f})..({ax1:.2f},{ay1:.2f})")
        for b in items[i + 1 :]:
            bx0, by0, bx1, by1 = b["bbox"]
            if ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0:
                overlaps.append(
                    f"COURTYARD_OVERLAP {a['zpath']}({a['ref']} {ax0:.1f}..{ax1:.1f},{ay0:.1f}..{ay1:.1f}) vs "
                    f"{b['zpath']}({b['ref']} {bx0:.1f}..{bx1:.1f},{by0:.1f}..{by1:.1f})"
                )
    if overlaps:
        raise RuntimeError(f"Placement violations ({len(overlaps)}):\n" + "\n".join(overlaps[:30]))
    print(f"Placement verified: {len(items)}/242 footprints, 0 courtyard overlaps, all inside 150x100mm.")

    # Auto-place F.SilkS Reference text
    all_pad_boxes = [
        (p["x"] - p["bw"] * 0.5 - 0.35, p["y"] - p["bh"] * 0.5 - 0.35, p["x"] + p["bw"] * 0.5 + 0.35, p["y"] + p["bh"] * 0.5 + 0.35)
        for it in items
        for p in it["pads"]
    ]
    body_boxes = [(it["bbox"][0] - 0.05, it["bbox"][1] - 0.05, it["bbox"][2] + 0.05, it["bbox"][3] + 0.05) for it in items]
    placed_text_boxes: list[tuple[float, float, float, float]] = []
    ref_offsets: dict[str, tuple[float, float, float]] = {}

    def _box_hits(box: tuple[float, float, float, float], others: list[tuple[float, float, float, float]]) -> bool:
        x0, y0, x1, y1 = box
        if x0 < 0.8 or y0 < 0.8 or x1 > BOARD_W - 0.8 or y1 > BOARD_H - 0.8:
            return True
        for ox0, oy0, ox1, oy1 in others:
            if x0 < ox1 and x1 > ox0 and y0 < oy1 and y1 > oy0:
                return True
        return False

    for it in items:
        ref = it["ref"]
        bx, by, deg = it["bx"], it["by"], it["deg"]
        x0, y0, x1, y1 = it["bbox"]
        is_big = ref.startswith(("U", "J", "L", "H", "Q"))
        rsz = 0.78 if is_big else 0.58
        tw = max(1.2, len(ref) * rsz * 0.85)
        th = rsz * 1.25
        cands: list[tuple[float, float]] = []
        for gap in (0.4, 0.9, 1.5, 2.2):
            cands.extend([
                (bx, y0 - th * 0.5 - gap),
                (bx, y1 + th * 0.5 + gap),
                (x0 - tw * 0.5 - gap, by),
                (x1 + tw * 0.5 + gap, by),
                (x0 - tw * 0.5 - gap, y0 - th * 0.5 - 0.3),
                (x1 + tw * 0.5 + gap, y0 - th * 0.5 - 0.3),
            ])
        chosen_board = cands[0]
        for pass_body in (True, False):
            found_slot = False
            for cx, cy in cands:
                tbox = (cx - tw * 0.5 - 0.1, cy - th * 0.5 - 0.1, cx + tw * 0.5 + 0.1, cy + th * 0.5 + 0.1)
                if not _box_hits(tbox, all_pad_boxes) and not _box_hits(tbox, placed_text_boxes):
                    if not pass_body or not _box_hits(tbox, body_boxes):
                        chosen_board = (cx, cy)
                        placed_text_boxes.append(tbox)
                        found_slot = True
                        break
            if found_slot:
                break
        lx, ly = _rot_pt(chosen_board[0] - bx, chosen_board[1] - by, -deg)
        ref_offsets[it["zpath"]] = (lx, ly, rsz)

    for it in sorted(items, key=lambda x: x["start"], reverse=True):
        new_blk = _reposition_footprint_block(it["block"], it["bx"], it["by"], it["deg"], ref_offsets[it["zpath"]])
        raw_pcb = raw_pcb[: it["start"]] + new_blk + raw_pcb[it["end"] :]

    # =========================================================================
    # 4-LAYER 2 OZ COPPER ZONES (Ground splits with Pre-CMC & Star-Ground isolation)
    # =========================================================================
    pgnd_4sbb_poly = [
        (46.8, 1.0), (54.8, 1.0), (54.8, 9.8), (59.5, 9.8), (59.5, 1.0),
        (140.5, 1.0), (140.5, 9.8), (149.0, 9.8), (149.0, 46.6),
        (88.0, 46.6), (88.0, 51.8), (60.0, 51.8), (60.0, 58.6),
        (42.8, 58.6), (42.8, 25.0), (46.8, 25.0),
    ]
    agnd_poly = [
        (2.0, 60.2), (42.0, 60.2), (42.0, 59.5), (60.8, 59.5), (60.8, 52.5),
        (93.4, 52.5), (93.4, 61.3), (89.4, 61.3), (89.4, 71.5), (88.5, 71.5),
        (88.5, 73.5), (89.4, 73.5), (89.4, 83.6), (88.8, 83.6), (88.8, 98.8),
        (10.0, 98.8), (10.0, 89.5), (2.0, 89.5),
    ]
    pgnd_buck_poly = [
        (94.2, 47.4), (149.0, 47.4), (149.0, 90.0), (140.0, 90.0),
        (140.0, 98.8), (89.8, 98.8), (89.8, 84.4), (90.2, 84.4),
        (90.2, 74.0), (89.5, 74.0), (89.5, 71.0), (90.2, 71.0),
        (90.2, 62.3), (94.2, 62.3),
    ]

    # High-current F.Cu (2 oz) + In2.Cu (2 oz) power polygons (all mutually disjoint per layer)
    power_zones: list[tuple[str, str, list[tuple[float, float]], int]] = [
        ("IN_PROT.J_IN_POS", "F.Cu", [(11.5, 4.2), (37.5, 4.2), (37.5, 12.2), (11.5, 12.2)], 2),
        ("IN_PROT.J_IN_NEG_EXT", "F.Cu", [(11.5, 14.8), (37.5, 14.8), (37.5, 22.8), (11.5, 22.8)], 2),
        ("IN_PROT.J_IN_POST_CMC", "F.Cu", [(47.5, 5.2), (63.2, 5.2), (63.2, 14.5), (59.0, 14.5), (59.0, 9.6), (47.5, 9.6)], 2),
        ("IN_PROT.MAINS_IN_FILT", "F.Cu", [(69.2, 2.5), (99.0, 2.5), (99.0, 3.6), (95.4, 3.6), (95.4, 8.8), (74.5, 8.8), (74.5, 14.5), (69.2, 14.5)], 2),

        ("IN_PROT.J_BAT_POS", "F.Cu", [(7.5, 27.5), (33.0, 27.5), (33.0, 35.0), (7.5, 35.0)], 2),
        ("IN_PROT.J_BAT_NEG_EXT", "F.Cu", [(7.5, 38.0), (33.0, 38.0), (33.0, 45.8), (7.5, 45.8)], 2),
        ("IN_PROT.J_BAT_POST_CMC", "F.Cu", [(43.2, 27.5), (54.8, 27.5), (54.8, 38.0), (43.2, 38.0)], 2),
        ("IN_PROT.BAT_RP_SOURCE", "F.Cu", [(60.0, 31.5), (64.8, 31.5), (64.8, 42.8), (54.5, 42.8), (54.5, 52.2), (50.4, 52.2), (50.4, 45.6), (53.8, 45.6), (53.8, 41.8), (60.0, 41.8)], 2),
        ("VBAT_4SBB", "F.Cu", [(56.0, 43.5), (66.6, 43.5), (66.6, 46.0), (63.5, 46.0), (63.5, 52.5), (56.0, 52.5)], 2),

        ("VIN_4SBB", "F.Cu", [(65.5, 28.5), (84.8, 28.5), (84.8, 34.2), (72.5, 34.2), (72.5, 45.9), (68.8, 45.9), (68.8, 34.2), (65.5, 34.2)], 2),
        ("VIN_4SBB", "In2.Cu", [(67.0, 28.5), (84.5, 28.5), (84.5, 34.0), (74.5, 34.0), (74.5, 45.8), (68.8, 45.8), (68.8, 34.0), (67.0, 34.0)], 2),
        ("SW1", "F.Cu", [(79.5, 34.8), (82.9, 34.8), (82.9, 37.3), (87.8, 37.3), (87.8, 38.6), (84.5, 38.6), (84.5, 42.5), (79.5, 42.5)], 2),
        ("PWR_4SBB.CS_L", "F.Cu", [(90.2, 34.8), (97.8, 34.8), (97.8, 41.8), (93.0, 41.8), (93.0, 38.6), (90.2, 38.6)], 2),
        ("SW2", "F.Cu", [(103.5, 34.8), (112.4, 34.8), (112.4, 39.2), (113.6, 39.2), (113.6, 42.5), (103.5, 42.5)], 2),

        ("VBUS", "F.Cu", [(100.5, 3.2), (108.2, 3.2), (108.2, 13.8), (100.5, 13.8)], 1),
        ("VBUS", "F.Cu", [(109.0, 29.8), (114.2, 29.8), (114.2, 34.4), (109.0, 34.4)], 1),
        ("VBUS", "F.Cu", [(115.8, 7.0), (120.2, 7.0), (120.2, 24.0), (115.8, 24.0)], 1),
        ("VBUS", "F.Cu", [(128.2, 7.0), (133.2, 7.0), (133.2, 24.0), (128.2, 24.0)], 1),
        ("VBUS", "F.Cu", [(94.2, 47.2), (103.8, 47.2), (103.8, 54.8), (94.2, 54.8)], 1),
        ("VBUS", "In2.Cu", [(100.5, 4.0), (139.5, 4.0), (139.5, 45.5), (108.0, 45.5), (108.0, 54.5), (96.0, 54.5), (96.0, 45.5), (100.5, 45.5)], 1),

        ("PWR_BUCK.SW_OCP", "F.Cu", [(97.0, 56.2), (108.5, 56.2), (108.5, 48.5), (126.0, 48.5), (126.0, 55.8), (111.5, 55.8), (111.5, 61.2), (102.0, 61.2), (102.0, 67.5), (97.0, 67.5)], 2),
        ("PWR_BUCK.BUCK_IND_OUT", "F.Cu", [(119.0, 72.5), (126.0, 72.5), (126.0, 79.5), (122.6, 79.5), (122.6, 84.0), (119.0, 84.0)], 2),
        ("PWR_BUCK.J_OUT_POS", "F.Cu", [(127.0, 70.0), (147.8, 70.0), (147.8, 82.5), (138.8, 82.5), (138.8, 97.8), (128.5, 97.8), (128.5, 84.0), (124.8, 84.0), (124.8, 81.5), (127.0, 81.5)], 2),
        ("PWR_BUCK.J_OUT_POS", "In2.Cu", [(103.5, 71.5), (147.5, 71.5), (147.5, 82.5), (138.5, 82.5), (138.5, 97.5), (103.5, 97.5)], 2),

        ("PGND_4SBB", "F.Cu", [(79.5, 43.8), (83.0, 43.8), (83.0, 46.8), (79.5, 46.8)], 1),
        ("PGND_4SBB", "F.Cu", [(109.0, 43.8), (112.2, 43.8), (112.2, 46.8), (109.0, 46.8)], 1),
        ("PGND_BUCK", "F.Cu", [(139.2, 60.0), (147.8, 60.0), (147.8, 66.8), (139.2, 66.8)], 1),
    ]

    router = MultiLayerRouter()
    router.mark_board_edge(0.60)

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

    # Protect U_LM51770, U_MCU, U_GATE_DRV exposed/body regions from stray signal vias
    for zp_ic, hw, hh in (("CTRL.U_LM51770", 4.8, 3.4), ("MCU.U_MCU", 4.6, 4.6), ("PWR_BUCK.U_GATE_DRV", 2.0, 1.5)):
        ic = fp_info[zp_ic]
        router.via_occ[
            _to_grid_y(ic["by"] - hh) : _to_grid_y(ic["by"] + hh) + 1,
            _to_grid(ic["bx"] - hw) : _to_grid(ic["bx"] + hw) + 1,
        ] = -1

    # Register F.Cu & In2.Cu power pours so non-matching nets route cleanly around them
    for net_name, lyr, poly, _prio in power_zones:
        if lyr not in ("F.Cu", "In2.Cu"):
            continue
        xs = [pt[0] for pt in poly]
        ys = [pt[1] for pt in poly]
        ix0 = max(0, int(math.floor((min(xs) - 0.30) / GRID_STEP)))
        ix1 = min(NX - 1, int(math.ceil((max(xs) + 0.30) / GRID_STEP)))
        iy0 = max(0, int(math.floor((min(ys) - 0.30) / GRID_STEP)))
        iy1 = min(NY - 1, int(math.ceil((max(ys) + 0.30) / GRID_STEP)))
        nid = router.nid(net_name)
        target_occ = router.fcu_zone_occ if lyr == "F.Cu" else router.in2_zone_occ
        for iy in range(iy0, iy1 + 1):
            py = iy * GRID_STEP
            for ix in range(ix0, ix1 + 1):
                px = ix * GRID_STEP
                if _point_in_poly(px, py, poly):
                    target_occ[iy, ix] = nid

    # Thermal via arrays (U_LM51770 EP 3x4, U_GATE_DRV EP 2x2) + power stitching vias
    u1 = fp_info["CTRL.U_LM51770"]
    for dx in (-1.6, -0.5, 0.6, 1.7):
        for dy in (-0.8, 0.0, 0.8):
            router.add_via(u1["bx"] + dx, u1["by"] + dy, 0.45, 0.20, "AGND")

    ug = fp_info["PWR_BUCK.U_GATE_DRV"]
    for dx in (-0.4, 0.4):
        for dy in (-0.4, 0.4):
            router.add_via(ug["bx"] + dx, ug["by"] + dy, 0.45, 0.20, "AGND")

    stitch_specs: list[tuple[str, list[tuple[float, float]]]] = [
        ("VBUS", [(106.0, 7.5), (106.0, 10.5), (112.0, 31.0), (118.0, 15.0), (128.0, 15.0), (138.0, 15.0), (102.0, 51.0), (104.0, 51.0)]),
        ("VIN_4SBB", [(72.5, 31.0), (80.5, 31.0), (83.5, 31.0)]),
        ("PGND_4SBB", [(81.5, 45.5), (111.0, 45.5)]),
        ("PGND_BUCK", [(141.0, 61.5), (144.0, 61.5)]),
        ("PWR_BUCK.J_OUT_POS", [(130.0, 86.0), (134.0, 86.0), (140.0, 74.0)]),
    ]
    for net_name, pts in stitch_specs:
        for vx, vy in pts:
            if router.is_via_free(vx, vy, net_name, size=0.60, drill=0.30, clr=0.20, allow_in2_zone=True):
                router.add_via(vx, vy, 0.60, 0.30, net_name)

    # =========================================================================
    # U_LM51770 (rot=90) MONOTONIC SPLAY FANOUT
    # =========================================================================
    u1_escape: dict[tuple[str, str], tuple[int, float, float]] = {}

    def _splay_u1(pins: list[dict[str, Any]], direction: int, pad_edge_y: float, final_y: float) -> None:
        pins.sort(key=lambda d: d["x"])
        n = len(pins)
        if n == 0:
            return
        x_start = u1["bx"] - 0.5 * (n - 1) * 1.00
        targets = [round((x_start + i * 1.00) / GRID_STEP) * GRID_STEP for i in range(n)]
        left_i = [i for i in range(n) if targets[i] < pins[i]["x"] - 1e-4]
        right_i = [i for i in range(n) if targets[i] > pins[i]["x"] + 1e-4]
        straight_i = [i for i in range(n) if i not in left_i and i not in right_i]
        y_step = 0.28 * direction
        y_first = pad_edge_y + 0.28 * direction

        def _emit(idx: int, ye: float | None) -> None:
            pd = pins[idx]
            px, py = pd["x"], pd["y"]
            tx = targets[idx]
            tier = idx % 2
            fy = final_y + (0.0 if tier == 1 else 1.00 * direction)
            if ye is not None:
                router.add_segment(px, py, px, ye, 0.14, "F.Cu", pd["net"])
                router.add_segment(px, ye, tx, ye, 0.14, "F.Cu", pd["net"])
                router.add_segment(tx, ye, tx, fy, 0.14, "F.Cu", pd["net"])
            else:
                router.add_segment(px, py, tx, fy, 0.14, "F.Cu", pd["net"])
            if pd["net"] not in ("PGND_4SBB", "AGND") and router.is_via_free(tx, fy, pd["net"], size=0.38, drill=0.20, clr=0.14, allow_in2_zone=False):
                router.add_via(tx, fy, 0.38, 0.20, pd["net"])
                u1_escape[(pd["ref"], pd["num"])] = (2, tx, fy)
            else:
                u1_escape[(pd["ref"], pd["num"])] = (0, tx, fy)

        for order, i in enumerate(left_i):
            _emit(i, y_first + order * y_step)
        for order, i in enumerate(reversed(right_i)):
            _emit(i, y_first + order * y_step)
        for i in straight_i:
            _emit(i, None)

    u1_top = [pd for pd in u1["pads"] if pd["y"] < u1["by"] - 1.0 and not _is_nc_net(pd["net"])]
    u1_bot = [pd for pd in u1["pads"] if pd["y"] > u1["by"] + 1.0 and not _is_nc_net(pd["net"])]
    _splay_u1(u1_top, direction=-1, pad_edge_y=u1["by"] - 3.65, final_y=u1["by"] - 6.30)
    _splay_u1(u1_bot, direction=+1, pad_edge_y=u1["by"] + 3.65, final_y=u1["by"] + 6.75)

    # U_MCU (LQFP-64) two-pass escape:
    # - ALL 6 AGND pins (3, 12, 27, 35, 39, 55) + NRST(38)/VDD(42) route cleanly inward under empty U_MCU belly
    # - Other EVEN pins -> B.Cu vias at reach=7.00mm FIRST (exact 0.25mm grid, clearing 6.275mm pads)
    # - Other ODD pins -> F.Cu tips at reach=8.00mm (1.00mm pitch)
    mcu = fp_info["MCU.U_MCU"]
    mcu_active = [pd for pd in mcu["pads"] if not _is_nc_net(pd["net"])]
    for pass_even in (True, False):
        for pd in mcu_active:
            pnum = int(pd["num"])
            is_even = pnum % 2 == 0
            if is_even != pass_even:
                continue
            if pd["net"] in ("MCU.MCU_OSC0", "MCU.MCU_OSC1"):
                u1_escape[(pd["ref"], pd["num"])] = (0, pd["x"], pd["y"])
                continue
            dx, dy = pd["x"] - mcu["bx"], pd["y"] - mcu["by"]
            if pd["net"] == "AGND" or pnum in (20, 37, 38, 42, 51, 57):
                inward = 2.35 if pnum in (37, 39, 57) else 1.35
                if abs(dx) > abs(dy):
                    vx = round((pd["x"] + (-inward if dx > 0 else inward)) / GRID_STEP) * GRID_STEP
                    vy = pd["y"]
                else:
                    vx = pd["x"]
                    vy = round((pd["y"] + (-inward if dy > 0 else inward)) / GRID_STEP) * GRID_STEP
                router.add_segment(pd["x"], pd["y"], vx, vy, 0.14, "F.Cu", pd["net"])
                router.add_via(vx, vy, 0.40, 0.20, pd["net"])
                belly_lyr = 1 if pnum in (20, 37, 57) else 2
                u1_escape[(pd["ref"], pd["num"])] = (belly_lyr, vx, vy)
                continue
            if pnum in (43, 45):
                reach = 6.75
            elif is_even:
                reach = 7.00
            else:
                reach = 8.00
            if abs(dx) > abs(dy):
                sx = mcu["bx"] + (reach if dx > 0 else -reach)
                sy = pd["y"]
            else:
                sx = pd["x"]
                sy = mcu["by"] + (reach if dy > 0 else -reach)
            router.add_segment(pd["x"], pd["y"], sx, sy, 0.14, "F.Cu", pd["net"])
            if is_even and router.is_via_free(sx, sy, pd["net"], size=0.38, drill=0.20, clr=0.13, allow_in2_zone=True):
                router.add_via(sx, sy, 0.38, 0.20, pd["net"])
                esc_lyr = 1 if (pnum % 4 == 0) else 2
                u1_escape[(pd["ref"], pd["num"])] = (esc_lyr, sx, sy)
            else:
                u1_escape[(pd["ref"], pd["num"])] = (0, sx, sy)

    # Explicit SPMA059 crystal pre-routing (MCU_OSC0 & MCU_OSC1 <= 6.0 mm total length)
    ym = fp_info["MCU.Y_MCU"]
    co1 = fp_info["MCU.C_OSC_1.C"]
    co2 = fp_info["MCU.C_OSC_2.C"]
    u40 = next(pd for pd in mcu["pads"] if pd["num"] == "40")
    u41 = next(pd for pd in mcu["pads"] if pd["num"] == "41")
    y_p1 = next(pd for pd in ym["pads"] if pd["num"] == "1")
    y_p3 = next(pd for pd in ym["pads"] if pd["num"] == "3")
    c1_p1 = next(pd for pd in co1["pads"] if pd["num"] == "1")
    c2_p1 = next(pd for pd in co2["pads"] if pd["num"] == "1")
    # OSC1: U_MCU.41 -> (y_p3.x - 1.15, u41.y) -> (y_p3.x - 1.15, y_p3.y) -> Y_MCU.3 -> C_OSC_2.1
    mid1_x = y_p3["x"] - 1.05
    router.add_segment(u41["x"], u41["y"], mid1_x, u41["y"], 0.14, "F.Cu", "MCU.MCU_OSC1")
    router.add_segment(mid1_x, u41["y"], mid1_x, y_p3["y"], 0.14, "F.Cu", "MCU.MCU_OSC1")
    router.add_segment(mid1_x, y_p3["y"], y_p3["x"], y_p3["y"], 0.14, "F.Cu", "MCU.MCU_OSC1")
    router.add_segment(y_p3["x"], y_p3["y"], c2_p1["x"], c2_p1["y"], 0.14, "F.Cu", "MCU.MCU_OSC1")
    # OSC0: U_MCU.40 -> straight East at u40.y (76.75) through Y_MCU center gap -> 45-deg -> Y_MCU.1 -> C_OSC_1.1
    gap_y = u40["y"]
    turn_x = y_p1["x"] - abs(y_p1["y"] - gap_y)
    router.add_segment(u40["x"], u40["y"], turn_x, gap_y, 0.14, "F.Cu", "MCU.MCU_OSC0")
    router.add_segment(turn_x, gap_y, y_p1["x"], y_p1["y"], 0.14, "F.Cu", "MCU.MCU_OSC0")
    router.add_segment(y_p1["x"], y_p1["y"], c1_p1["x"], c1_p1["y"], 0.14, "F.Cu", "MCU.MCU_OSC0")

    # Fine-pitch 0.5mm/0.65mm IC orthogonal fanout stubs (MSOP-10 / WSON-8 / SOT-23-6 / TSSOP-8)
    for fp_path in ("IN_PROT.U_ORING", "IN_PROT.U_BAT_RP", "PWR_BUCK.U_GATE_DRV", "PWR_BUCK.U_HW_CMP", "AUX.U_LDO_12V", "AUX.U_LDO_3V3"):
        fp = fp_info[fp_path]
        for pd in fp["pads"]:
            if _is_nc_net(pd["net"]) or (pd["num"] == "11" and fp_path == "PWR_BUCK.U_GATE_DRV"):
                continue
            dx, dy = pd["x"] - fp["bx"], pd["y"] - fp["by"]
            if abs(dx) >= abs(dy):
                sx = pd["x"] + (0.75 if dx > 0 else -0.75)
                sy = pd["y"]
            else:
                sx = pd["x"]
                sy = pd["y"] + (0.75 if dy > 0 else -0.75)
            sx = round(sx / GRID_STEP) * GRID_STEP
            sy = round(sy / GRID_STEP) * GRID_STEP
            if math.hypot(sx - pd["x"], sy - pd["y"]) > 1e-3:
                router.add_segment(pd["x"], pd["y"], sx, sy, 0.16, "F.Cu", pd["net"])
            u1_escape[(pd["ref"], pd["num"])] = (0, sx, sy)

    # Star Net-Ties direct bridges to their respective ground planes
    for nt_path, pgnd_net in (("CTRL.NT_GND_4SBB", "PGND_4SBB"), ("PWR_BUCK.NT_GND_BUCK", "PGND_BUCK")):
        nt = fp_info[nt_path]
        pa = next(pd for pd in nt["pads"] if pd["net"] == "AGND")
        pp = next(pd for pd in nt["pads"] if pd["net"] == pgnd_net)
        if router.is_via_free(pa["x"], pa["y"], "AGND", size=0.50, drill=0.25, clr=0.15):
            router.add_via(pa["x"], pa["y"], 0.50, 0.25, "AGND")
        if router.is_via_free(pp["x"], pp["y"], pgnd_net, size=0.50, drill=0.25, clr=0.15):
            router.add_via(pp["x"], pp["y"], 0.50, 0.25, pgnd_net)

    # Drop ground vias for all SMD PGND/AGND/CHASSIS_GND pads into In1.Cu/B.Cu planes
    gnd_planes = [
        ("PGND_4SBB", pgnd_4sbb_poly),
        ("PGND_BUCK", pgnd_buck_poly),
        ("AGND", agnd_poly),
    ]

    def _drop_gnd_via(pd: dict[str, Any], net: str, poly: list[tuple[float, float]]) -> bool:
        if pd["is_tht"]:
            return True
        if pd["zpath"] in ("CTRL.U_LM51770", "PWR_BUCK.U_GATE_DRV") and pd["num"] in ("39", "11"):
            return True
        if pd["zpath"] in ("CTRL.NT_GND_4SBB", "PWR_BUCK.NT_GND_BUCK"):
            return True
        if pd["zpath"] == "MCU.U_MCU" and pd["net"] == "AGND":
            return True
        for zn, zly, zpoly, _ in power_zones:
            if zn == net and zly == "F.Cu" and _point_in_poly(pd["x"], pd["y"], zpoly):
                return True
        if (pd["ref"], pd["num"]) in u1_escape:
            _, sx, sy = u1_escape[(pd["ref"], pd["num"])]
        else:
            sx, sy = pd["x"], pd["y"]

        if _point_in_poly(sx, sy, poly) and router.is_via_free(sx, sy, net, size=0.42, drill=0.20, clr=0.26, allow_in2_zone=True):
            router.add_via(sx, sy, 0.42, 0.20, net)
            return True

        best: tuple[float, float, float] | None = None
        for r_idx in range(1, 3):
            r = r_idx * 0.45
            for ang in range(0, 360, 45):
                vx = round((sx + r * math.cos(math.radians(ang))) / GRID_STEP) * GRID_STEP
                vy = round((sy + r * math.sin(math.radians(ang))) / GRID_STEP) * GRID_STEP
                if not _point_in_poly(vx, vy, poly):
                    continue
                if router.is_via_free(vx, vy, net, size=0.42, drill=0.20, clr=0.26, allow_in2_zone=True):
                    d = math.hypot(vx - sx, vy - sy)
                    if best is None or d < best[0]:
                        best = (d, vx, vy)
            if best is not None:
                break
        if best is None:
            return False
        _, vx, vy = best
        if math.hypot(vx - sx, vy - sy) > 1e-3:
            router.add_segment(sx, sy, vx, vy, 0.22, "F.Cu", net)
        router.add_via(vx, vy, 0.42, 0.20, net)
        return True

    gnd_failed: list[str] = []
    for net_name, poly in gnd_planes:
        for pd in pads_by_net.get(net_name, []):
            if not _drop_gnd_via(pd, net_name, poly):
                gnd_failed.append(f"{net_name}:{pd['zpath']}.{pd['num']}")
    if gnd_failed:
        print(f"Note: {len(gnd_failed)} ground pads will be connected by A* trace:", gnd_failed[:8], flush=True)

    # Connect SMD pads inside In2.Cu power pours (VBUS / PWR_BUCK.J_OUT_POS / VIN_4SBB) with real vias
    in2_via_connected: set[tuple[str, str]] = set()
    for zn, zly, zpoly, _ in power_zones:
        if zly != "In2.Cu":
            continue
        for pd in pads_by_net.get(zn, []):
            if pd["is_tht"]:
                in2_via_connected.add((pd["ref"], pd["num"]))
                continue
            sx, sy = pd["x"], pd["y"]
            for r_off in ((0.0, 0.0), (0.8, 0.0), (-0.8, 0.0), (0.0, 0.8), (0.0, -0.8), (0.0, 1.5), (0.0, -1.5)):
                vx = round((sx + r_off[0]) / GRID_STEP) * GRID_STEP
                vy = round((sy + r_off[1]) / GRID_STEP) * GRID_STEP
                if _point_in_poly(vx, vy, zpoly) and router.is_via_free(vx, vy, zn, size=0.50, drill=0.25, clr=0.16, allow_in2_zone=True):
                    if math.hypot(vx - sx, vy - sy) > 1e-3:
                        router.add_segment(sx, sy, vx, vy, 0.35, "F.Cu", zn)
                    router.add_via(vx, vy, 0.50, 0.25, zn)
                    in2_via_connected.add((pd["ref"], pd["num"]))
                    break

    # Reserve 3x3 exit halo around B.Cu / In2.Cu escape vias so earlier traces cannot box them in
    for it in items:
        for pd in it["pads"]:
            key = (pd["ref"], pd["num"])
            if key in u1_escape and pd["net"] and not _is_nc_net(pd["net"]):
                eli, ex, ey = u1_escape[key]
                if eli in (1, 2):
                    router.mark_rect([eli], ex, ey, ex, ey, pd["net"], pad_margin=0.25, mark_via=False)

    # =========================================================================
    # PRIORITY MULTI-LAYER SIGNAL & POWER ROUTING
    # =========================================================================
    def _pad_anchor(pd: dict[str, Any]) -> tuple[int, float, float]:
        if (pd["ref"], pd["num"]) in u1_escape:
            return u1_escape[(pd["ref"], pd["num"])]
        return (0, pd["x"], pd["y"])

    def _net_in_zone(net: str, pd: dict[str, Any]) -> bool:
        for zn, zly, zpoly, _ in power_zones:
            if zn == net and zly == "F.Cu" and _point_in_poly(pd["x"], pd["y"], zpoly):
                return True
        if (pd["ref"], pd["num"]) in in2_via_connected:
            return True
        return False

    def _net_style(net: str) -> tuple[float, float, float, float]:
        if net in ("HO1", "LO1", "HO2", "LO2", "PWR_BUCK.OCP_GATE", "PWR_BUCK.OCP_GATE_RAW", "PWR_BUCK.OCP_BST", "CTRL.HB1", "CTRL.HB2"):
            return (0.30, 0.45, 0.20, 0.16)
        if "KELVIN" in net or net in ("CS_S1", "CS_S2", "CTRL.CSA", "CTRL.CSB", "PWR_BUCK.OCP_S1_KELVIN", "PWR_BUCK.OCP_S2_KELVIN"):
            return (0.20, 0.42, 0.20, 0.15)
        if net in ("MCU.MCU_OSC0", "MCU.MCU_OSC1"):
            return (0.20, 0.42, 0.20, 0.15)
        if net.startswith("VDD") or net in ("VCC_5V", "VREF_2V5", "VBUS", "VIN_4SBB", "VBAT_4SBB", "PGND_4SBB", "PGND_BUCK", "AGND"):
            return (0.28, 0.45, 0.20, 0.16)
        return (0.22, 0.42, 0.20, 0.15)

    priority_nets = [
        "MCU.MCU_OSC0", "MCU.MCU_OSC1",
        "CS_S1", "CS_S2", "CTRL.CSA", "CTRL.CSB", "ISNS_P_KELVIN", "ISNS_N_KELVIN",
        "PWR_BUCK.OCP_S1_KELVIN", "PWR_BUCK.OCP_S2_KELVIN", "PWR_BUCK.OCP_INA_INP", "PWR_BUCK.OCP_INA_INN",
        "CTRL.HB1", "CTRL.HB2", "HO1", "LO1", "HO2", "LO2",
        "PWR_BUCK.OCP_BST", "PWR_BUCK.OCP_GATE_RAW", "PWR_BUCK.OCP_GATE", "PWR_BUCK.DRV_INP_GATED", "PWR_BUCK.CMP_BLANK_OUT",
        "MCU.MCU_VDDA", "MCU.MCU_VDDC", "VREF_2V5", "VCC_5V", "VDD_12V", "VDD_3V3",
        "COMP", "CTRL.FB_NET", "LOOP3_CC.CC_INV_NODE", "LOOP3_CC.CC_MID", "LOOP3_CC.CC_OUT",
        "LOOP4_CV.CV_INV_NODE", "LOOP4_CV.CV_MID", "LOOP4_CV.CV_OUT", "LOOP4_CV.CV_REF_NODE",
        "DTRK", "SYNC", "MODE", "CV_SEL", "IMONOUT", "MAINS_SENSE", "NFLT", "HW_FLT_IN",
        "MCU.MCU_WDT_RST_OUT", "MCU.MCU_SWDIO", "MCU.MCU_SWCLK",
        "MCU.MCU_NRST", "MCU.STAT_FAULT_OUT", "BUCK_EN", "MCU.MCU_EXT_RESET", "MCU.MCU_UART_TX",
        "MCU.MCU_UART_RX", "MCU.MCU_WDI", "MCU.STAT_BAT_LOW", "MCU.STAT_MAINS_OK",
        "MCU.ADC_NTC_4SBB", "MCU.ADC_NTC_OCP", "MCU.ADC_VBUS", "MCU.ADC_VBAT", "ADC_VOUT", "ADC_IL_OCP",
        "MCU.LED_OK_DRV", "MCU.LED_FLT_DRV", "IN_PROT.IN_ORING_GATE", "IN_PROT.BAT_RP_GATE",
        "PWR_BUCK.SW_OCP", "SW1", "SW2", "VIN_4SBB", "VBAT_4SBB", "VBUS", "PWR_BUCK.BUCK_IND_OUT", "PWR_BUCK.J_OUT_POS",
    ]
    all_multi_nets = [
        n for n, pds in pads_by_net.items()
        if len(pds) > 1 and not _is_nc_net(n) and n not in ("PGND_4SBB", "PGND_BUCK", "AGND")
    ]
    for n in sorted(all_multi_nets):
        if n not in priority_nets:
            priority_nets.append(n)
    for g in ("AGND", "PGND_4SBB", "PGND_BUCK"):
        if g in pads_by_net and len(pads_by_net[g]) > 1:
            priority_nets.append(g)

    snap_occ = router.occ.copy()
    snap_via_occ = router.via_occ.copy()
    snap_hole_block = router.hole_via_block.copy()
    snap_holes = list(router.holes)
    snap_segments = list(router.segments)
    snap_vias = list(router.vias)
    snap_net_id = dict(router.net_id_map)

    routed_ok = 0
    failed_routes: list[str] = []
    cum_boost: list[str] = []

    for rip_pass in range(4):
        if rip_pass > 0:
            for f in failed_routes:
                fn = f.split(": ", 1)[0]
                if fn not in cum_boost and fn not in ("MCU.MCU_OSC0", "MCU.MCU_OSC1"):
                    cum_boost.append(fn)
            print(f"Rip-up retry pass {rip_pass}: cumulative boost {cum_boost}", flush=True)
            router.occ = snap_occ.copy()
            router.via_occ = snap_via_occ.copy()
            router.hole_via_block = snap_hole_block.copy()
            router.holes = list(snap_holes)
            router.segments = list(snap_segments)
            router.vias = list(snap_vias)
            router.net_id_map = dict(snap_net_id)
            priority_nets = (
                ["MCU.MCU_OSC0", "MCU.MCU_OSC1"]
                + cum_boost
                + [n for n in priority_nets if n not in ("MCU.MCU_OSC0", "MCU.MCU_OSC1") and n not in cum_boost]
            )

        routed_ok = 0
        failed_routes = []

        for net_idx, net in enumerate(priority_nets, start=1):
            if net in ("MCU.MCU_OSC0", "MCU.MCU_OSC1"):
                routed_ok += 2
                continue
            pds = pads_by_net.get(net, [])
            if len(pds) < 2:
                continue
            if net_idx % 20 == 0:
                print(f"Routing progress: {net_idx}/{len(priority_nets)} nets ({routed_ok} ok, {len(failed_routes)} fail)", flush=True)
            width, vsize, vdrill, clr = _net_style(net)

            if net in ("AGND", "PGND_4SBB", "PGND_BUCK"):
                # Only route ground pads that failed direct via drop!
                rem = [pd for pd in pds if f"{net}:{pd['zpath']}.{pd['num']}" in gnd_failed]
                if not rem:
                    continue
                good = [pd for pd in pds if pd not in rem]
                if not good:
                    continue
                for pd in rem:
                    # Route to nearest ground pad or drop onto target_poly via A* on F.Cu/B.Cu
                    good_sorted = sorted(good, key=lambda gpd: math.hypot(gpd["x"] - pd["x"], gpd["y"] - pd["y"]))
                    ok = False
                    for gpd in good_sorted[:6]:
                        if router.route_pair(_pad_anchor(pd), _pad_anchor(gpd), net, width=0.25, via_size=0.42, via_drill=0.20, clr=0.14):
                            ok = True
                            routed_ok += 1
                            break
                    if not ok:
                        failed_routes.append(f"{net}: {pd['zpath']}.{pd['num']}")
                continue

            in_zone_idx = [i for i, pd in enumerate(pds) if _net_in_zone(net, pd)]
            out_zone_idx = [i for i in range(len(pds)) if i not in in_zone_idx]

            clusters: list[set[int]] = []
            if in_zone_idx:
                clusters.append(set(in_zone_idx))
                for i in out_zone_idx:
                    clusters.append({i})
            else:
                clusters = [{i} for i in range(len(pds))]

            connected: set[int] = set(clusters[0])
            rem_clusters: list[set[int]] = list(clusters[1:])

            while rem_clusters:
                cand_edges: list[tuple[float, int, int, int]] = []
                for c_idx, cl in enumerate(rem_clusters):
                    for u in connected:
                        ax, ay = _pad_anchor(pds[u])[1:]
                        for v in cl:
                            bx, by = _pad_anchor(pds[v])[1:]
                            cand_edges.append((math.hypot(bx - ax, by - ay), c_idx, u, v))
                cand_edges.sort(key=lambda e: e[0])
                target_c_idx = cand_edges[0][1]
                pair_tries = [e for e in cand_edges if e[1] == target_c_idx][:8]
                ok = False
                last_u, last_v = pair_tries[0][2], pair_tries[0][3]
                for _d, _ci, u, v in pair_tries:
                    last_u, last_v = u, v
                    sa = _pad_anchor(pds[u])
                    ga = _pad_anchor(pds[v])
                    ok = router.route_pair(sa, ga, net, width=width, via_size=vsize, via_drill=vdrill, clr=clr)
                    if not ok:
                        ok = router.route_pair(sa, ga, net, width=0.16, via_size=0.40, via_drill=0.20, clr=0.13)
                    if not ok:
                        ok = router.route_pair(sa, ga, net, width=0.14, via_size=0.38, via_drill=0.20, clr=0.125)
                    if ok:
                        break
                if not ok:
                    failed_routes.append(f"{net}: {pds[last_u]['zpath']}.{pds[last_u]['num']} -> {pds[last_v]['zpath']}.{pds[last_v]['num']}")
                else:
                    routed_ok += 1
                connected.update(rem_clusters.pop(target_c_idx))

        if not failed_routes:
            break

    print(f"Routing complete: {routed_ok} connections routed, {len(failed_routes)} failed.", flush=True)
    if failed_routes:
        print("FAILED ROUTES:", failed_routes)

    # Assemble Board Edge.Cuts, Silkscreen Labels, Segments, Vias, Zones
    extra_lines: list[str] = []
    extra_lines.append(
        f'\t(gr_rect (start {OX:.3f} {OY:.3f}) (end {OX + BOARD_W:.3f} {OY + BOARD_H:.3f}) '
        f'(stroke (width 0.15) (type solid)) (fill none) (layer "Edge.Cuts") '
        f'(uuid "{_uid("board_outline")}"))'
    )

    labels = [
        ("DC-UPS 24V (LM51770) + BUCK SSCB 100kHz", 75.0, 2.2, 1.3, 0.20),
        ("J_IN 24V (EXT 30A FUSE)", 15.5, 25.4, 0.95, 0.16),
        ("J_BAT 18-30V (EXT 45A FUSE)", 15.5, 50.8, 0.95, 0.16),
        ("J_OUT 24V OCP", 136.0, 56.5, 0.95, 0.16),
        ("J_CTRL SWD/STAT", 43.0, 96.5, 0.90, 0.15),
    ]
    for idx, (txt, lx, ly, sz, th) in enumerate(labels):
        extra_lines.append(_gr_text_sexp(txt, lx, ly, sz, th, "F.SilkS", idx))

    for idx, (x0, y0, x1, y1, w, lyr, net) in enumerate(router.segments):
        extra_lines.append(_seg_sexp(x0, y0, x1, y1, w, lyr, net, idx))
    for idx, (vx, vy, vsz, vdr, net) in enumerate(router.vias):
        extra_lines.append(_via_sexp(vx, vy, vsz, vdr, net, idx))

    extra_lines.append(_zone_sexp("PGND_4SBB", "In1.Cu", pgnd_4sbb_poly, priority=0, clearance=0.25, pad_connect="yes", seed="in1_pgnd4"))
    extra_lines.append(_zone_sexp("AGND", "In1.Cu", agnd_poly, priority=0, clearance=0.25, pad_connect="yes", seed="in1_agnd"))
    extra_lines.append(_zone_sexp("PGND_BUCK", "In1.Cu", pgnd_buck_poly, priority=0, clearance=0.25, pad_connect="yes", seed="in1_pgndb"))

    extra_lines.append(_zone_sexp("PGND_4SBB", "B.Cu", pgnd_4sbb_poly, priority=0, clearance=0.25, pad_connect="yes", seed="bcu_pgnd4"))
    extra_lines.append(_zone_sexp("AGND", "B.Cu", agnd_poly, priority=0, clearance=0.25, pad_connect="yes", seed="bcu_agnd"))
    extra_lines.append(_zone_sexp("PGND_BUCK", "B.Cu", pgnd_buck_poly, priority=0, clearance=0.25, pad_connect="yes", seed="bcu_pgndb"))

    for idx, (znet, zlyr, zpoly, zprio) in enumerate(power_zones):
        extra_lines.append(
            _zone_sexp(znet, zlyr, zpoly, priority=zprio, clearance=0.25, min_thickness=0.25, pad_connect="yes", seed=f"pwr_{idx}")
        )

    emb_idx = raw_pcb.find("\n\t(embedded_files")
    if emb_idx < 0:
        emb_idx = raw_pcb.rfind("\n)")
    final_pcb = raw_pcb[:emb_idx] + "\n" + "\n".join(extra_lines) + raw_pcb[emb_idx:]
    PCB_PATH.write_text(final_pcb, encoding="utf-8")
    print(f"Wrote {PCB_PATH} ({len(router.segments)} segments, {len(router.vias)} vias, {6 + len(power_zones)} zones).", flush=True)

    # Crystal trace length audit (SPMA059 <= 6.0 mm target)
    osc_len: dict[str, float] = {}
    for x0, y0, x1, y1, _w, _l, net in router.segments:
        if net in ("MCU.MCU_OSC0", "MCU.MCU_OSC1"):
            osc_len[net] = osc_len.get(net, 0.0) + math.hypot(x1 - x0, y1 - y0)

    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    audit = {
        "ok": len(failed_routes) == 0 and len(overlaps) == 0,
        "footprint_count": len(items),
        "board_width_mm": BOARD_W,
        "board_height_mm": BOARD_H,
        "courtyard_overlaps": len(overlaps),
        "segment_count": len(router.segments),
        "via_count": len(router.vias),
        "zone_count": 6 + len(power_zones),
        "routed_connections": routed_ok,
        "failed_routes_count": len(failed_routes),
        "failed_routes": failed_routes,
        "crystal_trace_lengths_mm": {k: round(v, 2) for k, v in osc_len.items()},
    }
    AUDIT_PATH.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")

    if failed_routes:
        raise RuntimeError(f"Routing had {len(failed_routes)} failed connections: {failed_routes[:10]}")


if __name__ == "__main__":
    main()
