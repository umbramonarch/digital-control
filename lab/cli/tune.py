import argparse
import json
import re
from pathlib import Path
from typing import Any
from lab.core.schema import load_project
from lab.plugins.analysis.margins import evaluate_margin_table
from lab.plugins.analysis.reaction_time import evaluate_averaged_reaction_suite
from lab.plugins.controller.c_firmware import OcpSilDriver, compile_firmware_dll
from lab.plugins.controller.digital_pi import build_regulating_corners, evaluate_loop_bode, quantisation_audit, tune_pi_grid


def register(subparsers: Any) -> None:
    parser = subparsers.add_parser("tune")
    parser.add_argument("project")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    root = Path.cwd().resolve()
    project_dir = root / "projects" / args.project
    bundle = load_project(project_dir)
    spec = bundle.spec

    dll_path, err = compile_firmware_dll(project_dir, root / "build" / "sil")
    if dll_path is None:
        print(f"tune failed: {err}")
        return 1

    profile_names = [name for name in ("ideal", "reference_real", "selected") if name in bundle.components.profiles]
    corners, _ = build_regulating_corners(spec, bundle.components.profiles, profile_names)

    def eval_rx(kp_val: float, ki_val: float) -> dict[str, Any]:
        return evaluate_averaged_reaction_suite(
            spec,
            bundle.components.profiles,
            lambda k_p, k_i, vf_ff, req_ff: OcpSilDriver(
                dll_path,
                bundle,
                quantize=False,
                kp=k_p,
                ki=k_i,
                vf_ff=vf_ff,
                req_ff=req_ff,
            ),
            kp_val,
            ki_val,
            profile_names=profile_names,
        )

    tuned = tune_pi_grid(spec, corners, eval_rx)
    if not tuned["ok"]:
        if args.json:
            print(json.dumps(tuned, indent=2))
        else:
            print("tune FAILED:", tuned.get("reason"))
            print("best candidate:", json.dumps(tuned.get("best_candidate"), indent=2))
        return 1

    winner = tuned["winner"]
    kp = float(winner["kp"])
    ki = float(winner["ki"])

    if args.write:
        _rewrite_spec_gains(project_dir / "spec.star", kp, ki)

    margins = evaluate_margin_table(spec, corners, lambda c: evaluate_loop_bode(spec, c, kp, ki))
    quant = quantisation_audit(spec, corners)
    summary = {
        "ok": bool(margins["ok"] and quant["passed"] and winner["reaction_ok"]),
        "kp": kp,
        "ki": ki,
        "feasible_grid_points": tuned["feasible_count"],
        "min_pm_deg": margins["min_pm_deg"],
        "min_gm_db": margins["min_gm_db"],
        "worst_reaction_ms": winner["worst_reaction_s"] * 1000.0,
        "binding_margin_corner": winner["binding_corner"],
        "binding_reaction_case": winner["reaction_binding"],
        "quant_worst_pct": quant["worst_pct_of_iref"],
        "wrote_spec": bool(args.write),
    }

    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"tune {args.project}: PASS | Kp={kp:.6g} Ki={ki:.6g} | "
            f"min_PM={summary['min_pm_deg']:.2f} deg | min_GM={summary['min_gm_db']:.2f} dB | "
            f"worst_reaction={summary['worst_reaction_ms']:.3f} ms ({summary['binding_reaction_case']}) | "
            f"quant={summary['quant_worst_pct']:.3f}%"
        )
    return 0 if summary["ok"] else 1


def _rewrite_spec_gains(spec_path: Path, kp: float, ki: float) -> None:
    text = spec_path.read_text(encoding="utf-8")
    updated = re.sub(
        r'("tuning":\s*\{\s*"kp":\s*)([0-9eE.+-]+)(,\s*"ki":\s*)([0-9eE.+-]+)',
        lambda m: f"{m.group(1)}{kp:.8g}{m.group(3)}{ki:.8g}",
        text,
        count=1,
    )
    if updated == text:
        raise RuntimeError("failed to locate tuning block in spec.star")
    spec_path.write_text(updated, encoding="utf-8")
