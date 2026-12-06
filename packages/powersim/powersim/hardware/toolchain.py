from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from powersim.hardware.netlist import parse_sexp
from powersim.schema.models import ProjectBundle


def locate_pcb_cli() -> Path | None:
    found = shutil.which("pcb")
    if found:
        return Path(found)
    candidate = Path.home() / ".pcb" / "bin" / "pcb.exe"
    try:
        if candidate.is_file():
            return candidate
    except OSError:
        pass
    return None


def locate_kicad_cli() -> Path | None:
    found = shutil.which("kicad-cli")
    if found:
        return Path(found)
    candidates: list[Path] = []
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    kicad_base = Path(pf) / "KiCad"
    if kicad_base.is_dir():
        candidates.extend(sorted(kicad_base.glob("*/bin/kicad-cli.exe"), reverse=True))
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        tc_base = Path(local_app) / "pcb" / "toolchains"
        if tc_base.is_dir():
            candidates.extend(sorted(tc_base.rglob("kicad-cli.exe"), reverse=True))
    for cand in candidates:
        try:
            if cand.is_file():
                return cand
        except OSError:
            continue
    return None


def _run_tool(cmd: list[str], cwd: Path) -> dict[str, Any]:
    try:
        proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)
        return {
            "ok": proc.returncode == 0,
            "returncode": int(proc.returncode),
            "command": cmd,
            "stdout": (proc.stdout or "").strip(),
            "stderr": (proc.stderr or "").strip(),
        }
    except OSError as exc:
        return {
            "ok": False,
            "returncode": -1,
            "command": cmd,
            "stdout": "",
            "stderr": str(exc),
        }


def _find_hardware_files(bundle: ProjectBundle) -> dict[str, Path | None]:
    hw_dir = bundle.root / "hardware"
    eda_dir = hw_dir / "eda"
    pcb_files = sorted(eda_dir.glob("*.kicad_pcb")) if eda_dir.is_dir() else []
    sch_files = sorted(eda_dir.glob("*.kicad_sch")) if eda_dir.is_dir() else []
    board_zen = hw_dir / "board.zen"
    net_file = eda_dir / "default.net"
    bom_zen = hw_dir / "bom_locked.zen"
    return {
        "hw_dir": hw_dir if hw_dir.is_dir() else None,
        "board_zen": board_zen if board_zen.is_file() else None,
        "bom_zen": bom_zen if bom_zen.is_file() else None,
        "net_file": net_file if net_file.is_file() else None,
        "kicad_pcb": pcb_files[0] if pcb_files else None,
        "kicad_sch": sch_files[0] if sch_files else None,
    }


def hw_status(bundle: ProjectBundle) -> dict[str, Any]:
    pcb_bin = locate_pcb_cli()
    kicad_bin = locate_kicad_cli()
    files = _find_hardware_files(bundle)
    return {
        "ok": True,
        "project": bundle.name,
        "pcb_cli": str(pcb_bin) if pcb_bin else None,
        "kicad_cli": str(kicad_bin) if kicad_bin else None,
        "files": {k: (str(v) if v else None) for k, v in files.items()},
    }


def _extract_xy(node: list[Any], tag: str) -> tuple[float, float] | None:
    for item in node[1:]:
        if isinstance(item, list) and len(item) >= 3 and item[0] == tag:
            try:
                return float(item[1]), float(item[2])
            except (TypeError, ValueError):
                return None
    return None


def _collect_net_names(node: Any, net_names: set[str]) -> None:
    if not isinstance(node, list) or not node:
        return
    if str(node[0]) == "net" and len(node) == 2 and isinstance(node[1], str) and node[1].strip():
        net_names.add(str(node[1]))
    elif str(node[0]) == "net" and len(node) >= 3 and isinstance(node[2], str) and node[2].strip():
        net_names.add(str(node[2]))
    for item in node[1:]:
        if isinstance(item, list):
            _collect_net_names(item, net_names)


def hw_inspect_kicad(bundle: ProjectBundle) -> dict[str, Any]:
    files = _find_hardware_files(bundle)
    pcb_path = files["kicad_pcb"]
    if pcb_path is None:
        return {
            "ok": False,
            "project": bundle.name,
            "error": "No .kicad_pcb file found under projects/" + bundle.name + "/hardware/eda/",
        }
    tree = parse_sexp(pcb_path.read_text(encoding="utf-8"))
    if not isinstance(tree, list):
        return {"ok": False, "project": bundle.name, "error": "Invalid S-expression in " + str(pcb_path)}

    copper_layers: list[str] = []
    footprints = 0
    net_names: set[str] = set()
    segments = 0
    vias = 0
    zones = 0
    xs: list[float] = []
    ys: list[float] = []
    _collect_net_names(tree, net_names)

    for child in tree[1:]:
        if not isinstance(child, list) or not child:
            continue
        tag = str(child[0])
        if tag == "layers":
            for layer in child[1:]:
                if isinstance(layer, list) and len(layer) >= 3 and str(layer[2]) in ("signal", "power", "mixed"):
                    copper_layers.append(str(layer[1]))
        elif tag == "footprint":
            footprints += 1
        elif tag == "segment":
            segments += 1
        elif tag == "via":
            vias += 1
        elif tag == "zone":
            zones += 1
        elif tag in ("gr_rect", "gr_line"):
            is_edge = any(
                isinstance(sub, list) and sub and sub[0] == "layer" and len(sub) > 1 and str(sub[1]) == "Edge.Cuts"
                for sub in child[1:]
            )
            if is_edge:
                for key in ("start", "end"):
                    pt = _extract_xy(child, key)
                    if pt is not None:
                        xs.append(pt[0])
                        ys.append(pt[1])

    width_mm = (max(xs) - min(xs)) if len(xs) >= 2 else None
    height_mm = (max(ys) - min(ys)) if len(ys) >= 2 else None
    return {
        "ok": True,
        "project": bundle.name,
        "kicad_pcb": str(pcb_path),
        "copper_layers": copper_layers,
        "copper_layer_count": len(copper_layers),
        "footprint_count": footprints,
        "net_count": len(net_names),
        "segment_count": segments,
        "via_count": vias,
        "zone_count": zones,
        "board_width_mm": width_mm,
        "board_height_mm": height_mm,
    }


def hw_build(bundle: ProjectBundle) -> dict[str, Any]:
    files = _find_hardware_files(bundle)
    if files["board_zen"] is None or files["hw_dir"] is None:
        return {"ok": False, "error": "Missing hardware/board.zen for project " + bundle.name}
    pcb_bin = locate_pcb_cli()
    if pcb_bin is None:
        return {"ok": False, "error": "pcb CLI binary not found"}
    return _run_tool([str(pcb_bin), "build", str(files["board_zen"])], cwd=files["hw_dir"])


def hw_erc(bundle: ProjectBundle, out_dir: Path | None = None) -> dict[str, Any]:
    files = _find_hardware_files(bundle)
    if files["kicad_sch"] is None or files["hw_dir"] is None:
        return {"ok": False, "error": "Missing .kicad_sch file for project " + bundle.name}
    kicad_bin = locate_kicad_cli()
    if kicad_bin is None:
        return {"ok": False, "error": "kicad-cli binary not found"}
    target_dir = Path(out_dir).resolve() if out_dir else (bundle.root / "reports" / "hardware")
    target_dir.mkdir(parents=True, exist_ok=True)
    report_path = target_dir / "erc_report.json"
    res = _run_tool(
        [str(kicad_bin), "sch", "erc", "--format", "json", "--output", str(report_path), str(files["kicad_sch"])],
        cwd=files["hw_dir"],
    )
    if report_path.is_file():
        res["report_path"] = str(report_path)
        res["report"] = json.loads(report_path.read_text(encoding="utf-8"))
    return res


def hw_drc(bundle: ProjectBundle, out_dir: Path | None = None) -> dict[str, Any]:
    files = _find_hardware_files(bundle)
    if files["kicad_pcb"] is None or files["hw_dir"] is None:
        return {"ok": False, "error": "Missing .kicad_pcb file for project " + bundle.name}
    kicad_bin = locate_kicad_cli()
    if kicad_bin is None:
        return {"ok": False, "error": "kicad-cli binary not found"}
    target_dir = Path(out_dir).resolve() if out_dir else (bundle.root / "reports" / "hardware")
    target_dir.mkdir(parents=True, exist_ok=True)
    report_path = target_dir / "drc_report.json"
    res = _run_tool(
        [str(kicad_bin), "pcb", "drc", "--format", "json", "--output", str(report_path), str(files["kicad_pcb"])],
        cwd=files["hw_dir"],
    )
    if report_path.is_file():
        res["report_path"] = str(report_path)
        res["report"] = json.loads(report_path.read_text(encoding="utf-8"))
    return res


def hw_layout(bundle: ProjectBundle, approve_stage9: bool = False) -> dict[str, Any]:
    if not approve_stage9:
        return {
            "ok": False,
            "blocked": True,
            "stage": 9,
            "project": bundle.name,
            "message": "Stage 9 (physical PCB layout) requires explicit human approval (--approve-stage9 / approve_stage9=True).",
        }
    files = _find_hardware_files(bundle)
    if files["board_zen"] is None or files["hw_dir"] is None:
        return {"ok": False, "error": "Missing hardware/board.zen for project " + bundle.name}
    pcb_bin = locate_pcb_cli()
    if pcb_bin is None:
        return {"ok": False, "error": "pcb CLI binary not found"}
    return _run_tool([str(pcb_bin), "layout", "--no-open", str(files["board_zen"])], cwd=files["hw_dir"])


def hw_export_fab(
    bundle: ProjectBundle,
    out_dir: Path | None = None,
    approve_stage10: bool = False,
) -> dict[str, Any]:
    if not approve_stage10:
        return {
            "ok": False,
            "blocked": True,
            "stage": 10,
            "project": bundle.name,
            "message": "Stage 10 (manufacturing Gerber/drill/3D export) requires explicit human approval (--approve-stage10 / approve_stage10=True).",
        }
    files = _find_hardware_files(bundle)
    if files["kicad_pcb"] is None or files["hw_dir"] is None:
        return {"ok": False, "error": "Missing .kicad_pcb file for project " + bundle.name}
    kicad_bin = locate_kicad_cli()
    if kicad_bin is None:
        return {"ok": False, "error": "kicad-cli binary not found"}
    target_dir = Path(out_dir).resolve() if out_dir else (bundle.root / "reports" / "fab")
    gerber_dir = target_dir / "gerbers"
    gerber_dir.mkdir(parents=True, exist_ok=True)
    pcb_str = str(files["kicad_pcb"])
    steps = [
        _run_tool([str(kicad_bin), "pcb", "export", "gerbers", "--output", str(gerber_dir) + os.sep, pcb_str], cwd=files["hw_dir"]),
        _run_tool([str(kicad_bin), "pcb", "export", "drill", "--output", str(gerber_dir) + os.sep, pcb_str], cwd=files["hw_dir"]),
        _run_tool([str(kicad_bin), "pcb", "export", "pos", "--output", str(target_dir / f"{bundle.name}.pos"), pcb_str], cwd=files["hw_dir"]),
        _run_tool([str(kicad_bin), "pcb", "export", "step", "--output", str(target_dir / f"{bundle.name}.step"), pcb_str], cwd=files["hw_dir"]),
    ]
    return {
        "ok": all(step["ok"] for step in steps),
        "project": bundle.name,
        "out_dir": str(target_dir),
        "steps": steps,
    }
