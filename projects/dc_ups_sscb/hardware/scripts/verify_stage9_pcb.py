from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon, Rectangle, Circle

REPO_ROOT = Path(__file__).resolve().parents[2]
PCB_PATH = REPO_ROOT / "hardware" / "eda" / "dc_ups_sscb.kicad_pcb"
AUDIT_PATH = REPO_ROOT / "reports" / "hardware" / "stage9_drc_audit.json"
PREVIEW_PATH = REPO_ROOT / "reports" / "pcb_layout_preview.png"

OX = 40.0
OY = 35.0
BOARD_W = 150.0
BOARD_H = 100.0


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


def _extract_top_blocks(text: str, tag: str) -> list[str]:
    blocks: list[str] = []
    pat = re.compile(rf"(?m)^\t\({re.escape(tag)}(?=\s|\))")
    for m in pat.finditer(text):
        start = m.start() + 1
        end = _find_matching_paren(text, start)
        blocks.append(text[start : end + 1])
    return blocks


def _rot_pt(lx: float, ly: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    c = math.cos(rad)
    s = math.sin(rad)
    return (lx * c + ly * s, -lx * s + ly * c)


def _rot_sz(w: float, h: float, deg: float) -> tuple[float, float]:
    d = int(round(deg)) % 180
    return (h, w) if d == 90 else (w, h)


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


def _seg_seg_dist(
    ax0: float, ay0: float, ax1: float, ay1: float,
    bx0: float, by0: float, bx1: float, by1: float,
) -> float:
    def _pt_seg(px: float, py: float, x0: float, y0: float, x1: float, y1: float) -> float:
        vx, vy = x1 - x0, y1 - y0
        l2 = vx * vx + vy * vy
        if l2 < 1e-12:
            return math.hypot(px - x0, py - y0)
        t = max(0.0, min(1.0, ((px - x0) * vx + (py - y0) * vy) / l2))
        return math.hypot(px - (x0 + t * vx), py - (y0 + t * vy))

    def _orient(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def _on_seg(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> bool:
        return (
            min(p[0], r[0]) - 1e-9 <= q[0] <= max(p[0], r[0]) + 1e-9
            and min(p[1], r[1]) - 1e-9 <= q[1] <= max(p[1], r[1]) + 1e-9
        )

    p1, q1 = (ax0, ay0), (ax1, ay1)
    p2, q2 = (bx0, by0), (bx1, by1)
    o1 = _orient(p1, q1, p2)
    o2 = _orient(p1, q1, q2)
    o3 = _orient(p2, q2, p1)
    o4 = _orient(p2, q2, q1)
    if (o1 * o2 < -1e-12) and (o3 * o4 < -1e-12):
        return 0.0
    if abs(o1) < 1e-9 and _on_seg(p1, p2, q1):
        return 0.0
    if abs(o2) < 1e-9 and _on_seg(p1, q2, q1):
        return 0.0
    if abs(o3) < 1e-9 and _on_seg(p2, p1, q2):
        return 0.0
    if abs(o4) < 1e-9 and _on_seg(p2, q1, q2):
        return 0.0
    return min(
        _pt_seg(ax0, ay0, bx0, by0, bx1, by1),
        _pt_seg(ax1, ay1, bx0, by0, bx1, by1),
        _pt_seg(bx0, by0, ax0, ay0, ax1, ay1),
        _pt_seg(bx1, by1, ax0, ay0, ax1, ay1),
    )


def _pt_rect_dist(px: float, py: float, rx0: float, ry0: float, rx1: float, ry1: float) -> float:
    dx = max(rx0 - px, 0.0, px - rx1)
    dy = max(ry0 - py, 0.0, py - ry1)
    return math.hypot(dx, dy)


def _seg_rect_dist(x0: float, y0: float, x1: float, y1: float, rx0: float, ry0: float, rx1: float, ry1: float) -> float:
    if max(x0, x1) < rx0 - 2.0 or min(x0, x1) > rx1 + 2.0 or max(y0, y1) < ry0 - 2.0 or min(y0, y1) > ry1 + 2.0:
        # Fast coarse lower bound still compute exact if close, wait just check exact segments of rect:
        pass
    if (rx0 <= x0 <= rx1 and ry0 <= y0 <= ry1) or (rx0 <= x1 <= rx1 and ry0 <= y1 <= ry1):
        return 0.0
    edges = [
        (rx0, ry0, rx1, ry0),
        (rx1, ry0, rx1, ry1),
        (rx1, ry1, rx0, ry1),
        (rx0, ry1, rx0, ry0),
    ]
    d = min(_pt_rect_dist(x0, y0, rx0, ry0, rx1, ry1), _pt_rect_dist(x1, y1, rx0, ry0, rx1, ry1))
    for ex0, ey0, ex1, ey1 in edges:
        d = min(d, _seg_seg_dist(x0, y0, x1, y1, ex0, ey0, ex1, ey1))
        if d <= 0.0:
            return 0.0
    return d


def _poly_poly_overlap(p1: list[tuple[float, float]], p2: list[tuple[float, float]]) -> bool:
    xs1 = [p[0] for p in p1]
    ys1 = [p[1] for p in p1]
    xs2 = [p[0] for p in p2]
    ys2 = [p[1] for p in p2]
    if max(xs1) < min(xs2) - 1e-6 or max(xs2) < min(xs1) - 1e-6:
        return False
    if max(ys1) < min(ys2) - 1e-6 or max(ys2) < min(ys1) - 1e-6:
        return False
    for x, y in p1:
        if _point_in_poly(x, y, p2):
            return True
    for x, y in p2:
        if _point_in_poly(x, y, p1):
            return True
    n1, n2 = len(p1), len(p2)
    for i in range(n1):
        ax0, ay0 = p1[i]
        ax1, ay1 = p1[(i + 1) % n1]
        for j in range(n2):
            bx0, by0 = p2[j]
            bx1, by1 = p2[(j + 1) % n2]
            if _seg_seg_dist(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1) < 1e-6:
                return True
    return False


def _is_nc_net(net: str) -> bool:
    return (not net) or (".NC_" in net) or net.startswith("NC_")


def run_audit() -> dict[str, Any]:
    raw = PCB_PATH.read_text(encoding="utf-8")

    thick_m = re.search(r"\(thickness\s+([0-9.]+)\)", raw)
    board_thick = float(thick_m.group(1)) if thick_m else 0.0
    copper_thickness: dict[str, float] = {}
    for lyr in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu"):
        lm = re.search(rf'\(layer\s+"{re.escape(lyr)}"\s*\n\s*\(type\s+"copper"\)\s*\n\s*\(thickness\s+([0-9.]+)\)', raw)
        if lm:
            copper_thickness[lyr] = float(lm.group(1))

    # Parse footprints + pads + courtyards directly from saved .kicad_pcb
    fp_blocks = _extract_top_blocks(raw, "footprint")
    footprints: list[dict[str, Any]] = []
    pads: list[dict[str, Any]] = []

    for blk in fp_blocks:
        ref_m = re.search(r'\(property\s+"Reference"\s+"([^"]*)"', blk)
        path_m = re.search(r'\(property\s+"Path"\s+"([^"]*)"', blk)
        at_m = re.search(r'\n\t\t\(uuid "[^"]+"\)\n\t\t\(at\s+([-0-9.]+)\s+([-0-9.]+)(?:\s+([-0-9.]+))?\)', blk)
        if not at_m:
            continue
        ref = ref_m.group(1) if ref_m else "?"
        zpath = path_m.group(1) if path_m else ref
        bx = float(at_m.group(1)) - OX
        by = float(at_m.group(2)) - OY
        deg = float(at_m.group(3)) if at_m.group(3) else 0.0

        cxs, cys = [], []
        for gm in re.finditer(r"\(fp_(?:rect|line|circle)\b", blk):
            gs = gm.start()
            ge = _find_matching_paren(blk, gs)
            gb = blk[gs : ge + 1]
            if '"F.CrtYd"' not in gb:
                continue
            if gb.startswith("(fp_circle"):
                cm = re.search(r"\(center\s+([-0-9.]+)\s+([-0-9.]+)\)", gb)
                em = re.search(r"\(end\s+([-0-9.]+)\s+([-0-9.]+)\)", gb)
                if cm and em:
                    cx, cy = float(cm.group(1)), float(cm.group(2))
                    r = math.hypot(float(em.group(1)) - cx, float(em.group(2)) - cy)
                    cxs.extend([cx - r, cx + r])
                    cys.extend([cy - r, cy + r])
            else:
                sm = re.search(r"\(start\s+([-0-9.]+)\s+([-0-9.]+)\)", gb)
                em = re.search(r"\(end\s+([-0-9.]+)\s+([-0-9.]+)\)", gb)
                if sm and em:
                    cxs.extend([float(sm.group(1)), float(em.group(1))])
                    cys.extend([float(sm.group(2)), float(em.group(2))])
        if cxs:
            crtyd = (min(cxs), min(cys), max(cxs), max(cys))
        else:
            crtyd = (-1.0, -1.0, 1.0, 1.0)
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
        footprints.append({"ref": ref, "zpath": zpath, "bx": bx, "by": by, "deg": deg, "bbox": bbox})

        for pm in re.finditer(r'\(pad\s+"([^"]+)"\s+(\S+)\s+(\S+)', blk):
            ps = pm.start()
            pe = _find_matching_paren(blk, ps)
            pb = blk[ps : pe + 1]
            pnum = pm.group(1)
            ptype = pm.group(2)
            pat_m = re.search(r"\(at\s+([-0-9.]+)\s+([-0-9.]+)", pb)
            sz_m = re.search(r"\(size\s+([-0-9.]+)\s+([-0-9.]+)\)", pb)
            net_m = re.search(r'\(net\s+"([^"]+)"\)', pb)
            dr_m = re.search(r"\(drill\s+([-0-9.]+)\)", pb)
            ly_m = re.search(r"\(layers\s+([^\)]+)\)", pb)
            if not (pat_m and sz_m):
                continue
            lx, ly = float(pat_m.group(1)), float(pat_m.group(2))
            dx, dy = _rot_pt(lx, ly, deg)
            pw, ph = _rot_sz(float(sz_m.group(1)), float(sz_m.group(2)), deg)
            lyrs = ly_m.group(1) if ly_m else ""
            is_tht = ptype == "thru_hole" or "*.Cu" in lyrs
            pad_layers = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"] if is_tht else ["F.Cu"]
            pads.append({
                "ref": ref,
                "zpath": zpath,
                "num": pnum,
                "x": bx + dx,
                "y": by + dy,
                "bw": pw,
                "bh": ph,
                "net": net_m.group(1) if net_m else "",
                "drill": float(dr_m.group(1)) if dr_m else 0.0,
                "is_tht": is_tht,
                "layers": pad_layers,
            })

    # Parse segments, vias, zones
    segments: list[dict[str, Any]] = []
    for blk in _extract_top_blocks(raw, "segment"):
        m = re.search(
            r'\(segment \(start ([-0-9.]+) ([-0-9.]+)\) \(end ([-0-9.]+) ([-0-9.]+)\) \(width ([-0-9.]+)\) \(layer "([^"]+)"\) \(net "([^"]*)"\)',
            blk,
        )
        if m:
            segments.append({
                "x0": float(m.group(1)) - OX,
                "y0": float(m.group(2)) - OY,
                "x1": float(m.group(3)) - OX,
                "y1": float(m.group(4)) - OY,
                "w": float(m.group(5)),
                "layer": m.group(6),
                "net": m.group(7),
            })

    vias: list[dict[str, Any]] = []
    for blk in _extract_top_blocks(raw, "via"):
        m = re.search(
            r'\(via \(at ([-0-9.]+) ([-0-9.]+)\) \(size ([-0-9.]+)\) \(drill ([-0-9.]+)\) .*?\(net "([^"]*)"\)',
            blk,
        )
        if m:
            vias.append({
                "x": float(m.group(1)) - OX,
                "y": float(m.group(2)) - OY,
                "size": float(m.group(3)),
                "drill": float(m.group(4)),
                "net": m.group(5),
            })

    zones: list[dict[str, Any]] = []
    for blk in _extract_top_blocks(raw, "zone"):
        nm = re.search(r'\(net\s+"([^"]*)"\)', blk)
        lm = re.search(r'\(layer\s+"([^"]+)"\)', blk)
        pm = re.search(r'\(polygon\s*\n\s*\(pts\s+(.*?)\)\s*\n\s*\)', blk, flags=re.S)
        if not (nm and lm and pm):
            continue
        pts = [(float(x) - OX, float(y) - OY) for x, y in re.findall(r"\(xy\s+([-0-9.]+)\s+([-0-9.]+)\)", pm.group(1))]
        if pts:
            zones.append({"net": nm.group(1), "layer": lm.group(1), "pts": pts})

    # 1. Placement / courtyard check
    courtyard_violations: list[str] = []
    for i, a in enumerate(footprints):
        ax0, ay0, ax1, ay1 = a["bbox"]
        if ax0 < 0.25 or ay0 < 0.25 or ax1 > BOARD_W - 0.25 or ay1 > BOARD_H - 0.25:
            courtyard_violations.append(f"OOB {a['zpath']} ({ax0:.2f},{ay0:.2f}..{ax1:.2f},{ay1:.2f})")
        for b in footprints[i + 1 :]:
            bx0, by0, bx1, by1 = b["bbox"]
            if ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0:
                courtyard_violations.append(f"OVERLAP {a['zpath']} vs {b['zpath']}")

    # 2. Geometric DRC checks (clearance 0.120 mm)
    MIN_CLR = 0.120
    MIN_DRILL_CLR = 0.250
    drc_violations: list[str] = []
    min_obs_clr = 999.0

    # Zone vs Zone on same layer
    for i, z1 in enumerate(zones):
        for z2 in zones[i + 1 :]:
            if z1["layer"] == z2["layer"] and z1["net"] != z2["net"]:
                if _poly_poly_overlap(z1["pts"], z2["pts"]):
                    drc_violations.append(f"ZONE_OVERLAP {z1['layer']}: {z1['net']} vs {z2['net']}")

    # Seg vs Seg
    segs_by_layer: dict[str, list[dict[str, Any]]] = {}
    for s in segments:
        segs_by_layer.setdefault(s["layer"], []).append(s)

    for lyr, slist in segs_by_layer.items():
        n = len(slist)
        for i in range(n):
            a = slist[i]
            ax0, ax1 = min(a["x0"], a["x1"]), max(a["x0"], a["x1"])
            ay0, ay1 = min(a["y0"], a["y1"]), max(a["y0"], a["y1"])
            for j in range(i + 1, n):
                b = slist[j]
                if a["net"] == b["net"] or not a["net"] or not b["net"]:
                    continue
                bx0, bx1 = min(b["x0"], b["x1"]), max(b["x0"], b["x1"])
                by0, by1 = min(b["y0"], b["y1"]), max(b["y0"], b["y1"])
                req = (a["w"] + b["w"]) * 0.5 + MIN_CLR
                if ax1 + req < bx0 or bx1 + req < ax0 or ay1 + req < by0 or by1 + req < ay0:
                    continue
                d = _seg_seg_dist(a["x0"], a["y0"], a["x1"], a["y1"], b["x0"], b["y0"], b["x1"], b["y1"])
                gap = d - (a["w"] + b["w"]) * 0.5
                min_obs_clr = min(min_obs_clr, gap)
                if gap < MIN_CLR - 1e-4:
                    drc_violations.append(f"SEG_CLR {lyr} gap={gap:.3f}mm: {a['net']} vs {b['net']} near ({a['x0']:.2f},{a['y0']:.2f})")

    # Seg vs Pad
    for pd in pads:
        rx0, rx1 = pd["x"] - pd["bw"] * 0.5, pd["x"] + pd["bw"] * 0.5
        ry0, ry1 = pd["y"] - pd["bh"] * 0.5, pd["y"] + pd["bh"] * 0.5
        for lyr in pd["layers"]:
            for s in segs_by_layer.get(lyr, []):
                if s["net"] == pd["net"] and pd["net"]:
                    continue
                if pd["net"] == "" and not s["net"]:
                    continue
                req = s["w"] * 0.5 + MIN_CLR
                if max(s["x0"], s["x1"]) + req < rx0 or min(s["x0"], s["x1"]) - req > rx1:
                    continue
                if max(s["y0"], s["y1"]) + req < ry0 or min(s["y0"], s["y1"]) - req > ry1:
                    continue
                d = _seg_rect_dist(s["x0"], s["y0"], s["x1"], s["y1"], rx0, ry0, rx1, ry1)
                gap = d - s["w"] * 0.5
                min_obs_clr = min(min_obs_clr, gap)
                if gap < MIN_CLR - 1e-4:
                    drc_violations.append(
                        f"SEG_PAD_CLR {lyr} gap={gap:.3f}mm: seg({s['net']}) vs {pd['zpath']}.{pd['num']}({pd['net']})"
                    )

    # Via vs Via & Via vs THT Hole
    for i, v1 in enumerate(vias):
        for j in range(i + 1, len(vias)):
            v2 = vias[j]
            d = math.hypot(v1["x"] - v2["x"], v1["y"] - v2["y"])
            if d > 2.0:
                continue
            dgap = d - (v1["drill"] + v2["drill"]) * 0.5
            if dgap < MIN_DRILL_CLR - 1e-4:
                drc_violations.append(f"VIA_DRILL_CLR gap={dgap:.3f}mm: {v1['net']} vs {v2['net']} at ({v1['x']:.2f},{v1['y']:.2f})")
            if v1["net"] != v2["net"]:
                cgap = d - (v1["size"] + v2["size"]) * 0.5
                min_obs_clr = min(min_obs_clr, cgap)
                if cgap < MIN_CLR - 1e-4:
                    drc_violations.append(f"VIA_VIA_CLR gap={cgap:.3f}mm: {v1['net']} vs {v2['net']} at ({v1['x']:.2f},{v1['y']:.2f})")

    # Via vs Pad & Via vs Seg
    for v in vias:
        vr = v["size"] * 0.5
        for pd in pads:
            if pd["is_tht"] and pd["drill"] > 0.0:
                d = math.hypot(v["x"] - pd["x"], v["y"] - pd["y"])
                dgap = d - (v["drill"] + pd["drill"]) * 0.5
                if dgap < MIN_DRILL_CLR - 1e-4:
                    drc_violations.append(f"VIA_THT_DRILL gap={dgap:.3f}mm: {v['net']} vs {pd['zpath']}.{pd['num']}")
            if v["net"] == pd["net"] and v["net"]:
                continue
            d = _pt_rect_dist(v["x"], v["y"], pd["x"] - pd["bw"] * 0.5, pd["y"] - pd["bh"] * 0.5, pd["x"] + pd["bw"] * 0.5, pd["y"] + pd["bh"] * 0.5)
            gap = d - vr
            if gap < MIN_CLR - 1e-4:
                drc_violations.append(f"VIA_PAD_CLR gap={gap:.3f}mm: via({v['net']}) at ({v['x']:.2f},{v['y']:.2f}) vs {pd['zpath']}.{pd['num']}({pd['net']})")
        for s in segments:
            if s["net"] == v["net"] or not v["net"]:
                continue
            vx, vy = v["x"], v["y"]
            sx0, sx1 = min(s["x0"], s["x1"]), max(s["x0"], s["x1"])
            sy0, sy1 = min(s["y0"], s["y1"]), max(s["y0"], s["y1"])
            req = vr + s["w"] * 0.5 + MIN_CLR
            if vx + req < sx0 or vx - req > sx1 or vy + req < sy0 or vy - req > sy1:
                continue
            vx2, vy2 = s["x1"] - s["x0"], s["y1"] - s["y0"]
            l2 = vx2 * vx2 + vy2 * vy2
            t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((vx - s["x0"]) * vx2 + (vy - s["y0"]) * vy2) / l2))
            d = math.hypot(vx - (s["x0"] + t * vx2), vy - (s["y0"] + t * vy2))
            gap = d - vr - s["w"] * 0.5
            min_obs_clr = min(min_obs_clr, gap)
            if gap < MIN_CLR - 1e-4:
                drc_violations.append(f"VIA_SEG_CLR {s['layer']} gap={gap:.3f}mm: via({v['net']}) vs seg({s['net']}) at ({vx:.2f},{vy:.2f})")

    # 3. Full multi-layer Union-Find net connectivity
    pads_by_net: dict[str, list[int]] = {}
    for idx, pd in enumerate(pads):
        if pd["net"] and not _is_nc_net(pd["net"]):
            pads_by_net.setdefault(pd["net"], []).append(idx)

    segs_by_net: dict[str, list[int]] = {}
    for idx, s in enumerate(segments):
        if s["net"] and not _is_nc_net(s["net"]):
            segs_by_net.setdefault(s["net"], []).append(idx)

    vias_by_net: dict[str, list[int]] = {}
    for idx, v in enumerate(vias):
        if v["net"] and not _is_nc_net(v["net"]):
            vias_by_net.setdefault(v["net"], []).append(idx)

    zones_by_net: dict[str, list[int]] = {}
    for idx, z in enumerate(zones):
        if z["net"] and not _is_nc_net(z["net"]):
            zones_by_net.setdefault(z["net"], []).append(idx)

    unconnected_nets: list[dict[str, Any]] = []
    for net, pids in sorted(pads_by_net.items()):
        if len(pids) < 2:
            continue
        sids = segs_by_net.get(net, [])
        vids = vias_by_net.get(net, [])
        zids = zones_by_net.get(net, [])
        nodes: list[tuple[str, int]] = (
            [("P", i) for i in pids]
            + [("S", i) for i in sids]
            + [("V", i) for i in vids]
            + [("Z", i) for i in zids]
        )
        parent_uf = list(range(len(nodes)))

        def _find(x: int) -> int:
            while parent_uf[x] != x:
                parent_uf[x] = parent_uf[parent_uf[x]]
                x = parent_uf[x]
            return x

        def _union(a: int, b: int) -> None:
            ra, rb = _find(a), _find(b)
            if ra != rb:
                parent_uf[rb] = ra

        np_, ns_, nv_ = len(pids), len(sids), len(vids)
        # Pad <-> Seg
        for ip, pi in enumerate(pids):
            pd = pads[pi]
            rx0, rx1 = pd["x"] - pd["bw"] * 0.5 - 0.04, pd["x"] + pd["bw"] * 0.5 + 0.04
            ry0, ry1 = pd["y"] - pd["bh"] * 0.5 - 0.04, pd["y"] + pd["bh"] * 0.5 + 0.04
            for iseg, si in enumerate(sids):
                s = segments[si]
                if s["layer"] not in pd["layers"]:
                    continue
                if _seg_rect_dist(s["x0"], s["y0"], s["x1"], s["y1"], rx0, ry0, rx1, ry1) <= s["w"] * 0.5 + 0.05:
                    _union(ip, np_ + iseg)
        # Pad <-> Via
        for ip, pi in enumerate(pids):
            pd = pads[pi]
            for iv, vi in enumerate(vids):
                v = vias[vi]
                if _pt_rect_dist(v["x"], v["y"], pd["x"] - pd["bw"] * 0.5, pd["y"] - pd["bh"] * 0.5, pd["x"] + pd["bw"] * 0.5, pd["y"] + pd["bh"] * 0.5) <= v["size"] * 0.5 + 0.05:
                    _union(ip, np_ + ns_ + iv)
        # Seg <-> Seg
        for i in range(ns_):
            a = segments[sids[i]]
            for j in range(i + 1, ns_):
                b = segments[sids[j]]
                if a["layer"] != b["layer"]:
                    continue
                if _seg_seg_dist(a["x0"], a["y0"], a["x1"], a["y1"], b["x0"], b["y0"], b["x1"], b["y1"]) <= (a["w"] + b["w"]) * 0.5 + 0.04:
                    _union(np_ + i, np_ + j)
        # Via <-> Seg
        for iv, vi in enumerate(vids):
            v = vias[vi]
            for iseg, si in enumerate(sids):
                s = segments[si]
                vx2, vy2 = s["x1"] - s["x0"], s["y1"] - s["y0"]
                l2 = vx2 * vx2 + vy2 * vy2
                t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((v["x"] - s["x0"]) * vx2 + (v["y"] - s["y0"]) * vy2) / l2))
                d = math.hypot(v["x"] - (s["x0"] + t * vx2), v["y"] - (s["y0"] + t * vy2))
                if d <= v["size"] * 0.5 + s["w"] * 0.5 + 0.05:
                    _union(np_ + ns_ + iv, np_ + iseg)
        # Pad / Seg / Via <-> Zone (SAME LAYER ONLY!)
        for iz, zi in enumerate(zids):
            z = zones[zi]
            z_node = np_ + ns_ + nv_ + iz
            for ip, pi in enumerate(pids):
                pd = pads[pi]
                if z["layer"] in pd["layers"] and _point_in_poly(pd["x"], pd["y"], z["pts"]):
                    _union(ip, z_node)
            for iv, vi in enumerate(vids):
                v = vias[vi]
                if _point_in_poly(v["x"], v["y"], z["pts"]):
                    _union(np_ + ns_ + iv, z_node)
            for iseg, si in enumerate(sids):
                s = segments[si]
                if s["layer"] != z["layer"]:
                    continue
                if _point_in_poly(s["x0"], s["y0"], z["pts"]) or _point_in_poly(s["x1"], s["y1"], z["pts"]) or _point_in_poly((s["x0"] + s["x1"]) * 0.5, (s["y0"] + s["y1"]) * 0.5, z["pts"]):
                    _union(np_ + iseg, z_node)

        pad_roots: dict[int, list[str]] = {}
        for ip, pi in enumerate(pids):
            r = _find(ip)
            pad_roots.setdefault(r, []).append(f"{pads[pi]['zpath']}.{pads[pi]['num']}")
        if len(pad_roots) > 1:
            comps = sorted(pad_roots.values(), key=len, reverse=True)
            unconnected_nets.append({"net": net, "components": comps})

    # 4. Pre-CMC ground keepout + Crystal trace length + Star ground checks
    pre_cmc_pads = [
        pd for pd in pads
        if pd["net"] in ("IN_PROT.J_IN_POS", "IN_PROT.J_IN_NEG_EXT", "IN_PROT.J_BAT_POS", "IN_PROT.J_BAT_NEG_EXT")
    ]
    gnd_zones = [z for z in zones if z["net"] in ("PGND_4SBB", "AGND", "PGND_BUCK")]
    pre_cmc_keepout_ok = True
    for pd in pre_cmc_pads:
        for gz in gnd_zones:
            if _point_in_poly(pd["x"], pd["y"], gz["pts"]):
                pre_cmc_keepout_ok = False

    osc_len = {"MCU.MCU_OSC0": 0.0, "MCU.MCU_OSC1": 0.0}
    for s in segments:
        if s["net"] in osc_len:
            osc_len[s["net"]] += math.hypot(s["x1"] - s["x0"], s["y1"] - s["y0"])

    # 5. Render 4-panel PCB preview PNG
    fig, axes = plt.subplots(2, 2, figsize=(18, 12), dpi=160)
    layer_cfg = [
        (axes[0, 0], "F.Cu", "Top Layer (F.Cu) + Courtyards + 3-Port Flow"),
        (axes[0, 1], "In1.Cu", "Inner Layer 1 (In1.Cu) — Star Ground Splits"),
        (axes[1, 0], "In2.Cu", "Inner Layer 2 (In2.Cu) — VBUS / J_OUT_POS / Signals"),
        (axes[1, 1], "B.Cu", "Bottom Layer (B.Cu) — Shield Ground + Signal Routing"),
    ]
    zone_colors = {
        "PGND_4SBB": "#1f77b4",
        "AGND": "#2ca02c",
        "PGND_BUCK": "#17becf",
        "VBUS": "#d62728",
        "PWR_BUCK.J_OUT_POS": "#ff7f0e",
        "PWR_BUCK.SW_OCP": "#9467bd",
        "PWR_BUCK.BUCK_IND_OUT": "#8c564b",
        "VIN_4SBB": "#e377c2",
        "VBAT_4SBB": "#bcbd22",
    }
    for ax, lyr, title in layer_cfg:
        ax.set_xlim(-2, BOARD_W + 2)
        ax.set_ylim(BOARD_H + 2, -2)
        ax.set_aspect("equal")
        ax.set_facecolor("#111418")
        ax.add_patch(Rectangle((0, 0), BOARD_W, BOARD_H, fill=False, edgecolor="#f0c808", linewidth=1.5))
        for z in zones:
            if z["layer"] == lyr:
                col = zone_colors.get(z["net"], "#7f7f7f")
                ax.add_patch(MplPolygon(z["pts"], closed=True, facecolor=col, edgecolor=col, alpha=0.28, linewidth=0.8))
        if lyr == "F.Cu":
            for fp in footprints:
                bx0, by0, bx1, by1 = fp["bbox"]
                ax.add_patch(Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fill=False, edgecolor="#8899aa", linewidth=0.5, alpha=0.65))
        for pd in pads:
            if lyr in pd["layers"]:
                col = "#d4af37" if pd["is_tht"] else "#e66101"
                ax.add_patch(Rectangle((pd["x"] - pd["bw"] * 0.5, pd["y"] - pd["bh"] * 0.5), pd["bw"], pd["bh"], facecolor=col, edgecolor="none", alpha=0.85))
        for s in segments:
            if s["layer"] == lyr:
                ax.plot([s["x0"], s["x1"]], [s["y0"], s["y1"]], color="#5eead4" if lyr != "F.Cu" else "#ff5555", linewidth=max(0.5, s["w"] * 2.2), solid_capstyle="round", alpha=0.9)
        for v in vias:
            ax.add_patch(Circle((v["x"], v["y"]), v["size"] * 0.5, facecolor="#ffffff", edgecolor="#333333", linewidth=0.3, zorder=5))
        ax.set_title(title, fontsize=10, fontweight="bold")
        ax.set_xlabel("X (mm)")
        ax.set_ylabel("Y (mm)")

    plt.tight_layout()
    PREVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(PREVIEW_PATH, dpi=160)
    plt.close(fig)

    audit = {
        "ok": (
            len(footprints) == 242
            and len(courtyard_violations) == 0
            and len(drc_violations) == 0
            and len(unconnected_nets) == 0
            and pre_cmc_keepout_ok
            and all(v <= 6.0 for v in osc_len.values())
            and board_thick == 1.68
            and all(v == 0.07 for v in copper_thickness.values())
        ),
        "footprint_count": len(footprints),
        "board_thickness_mm": board_thick,
        "copper_thickness_mm": copper_thickness,
        "segment_count": len(segments),
        "via_count": len(vias),
        "zone_count": len(zones),
        "courtyard_violations_count": len(courtyard_violations),
        "courtyard_violations": courtyard_violations[:20],
        "drc_violations_count": len(drc_violations),
        "drc_violations": drc_violations[:30],
        "min_observed_clearance_mm": round(min_obs_clr, 4),
        "unconnected_nets_count": len(unconnected_nets),
        "unconnected_nets": unconnected_nets[:20],
        "pre_cmc_keepout_ok": pre_cmc_keepout_ok,
        "crystal_trace_lengths_mm": {k: round(v, 3) for k, v in osc_len.items()},
    }
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_PATH.write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit, indent=2))
    return audit


if __name__ == "__main__":
    res = run_audit()
    if not res["ok"]:
        raise SystemExit(1)
