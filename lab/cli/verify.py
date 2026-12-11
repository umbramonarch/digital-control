import argparse
import json
from pathlib import Path
from typing import Any
from lab.core.cache import code_fingerprint, make_cache_key, put_cached
from lab.core.lint import run_all_checks
from lab.features.verification.contract import VerificationRequest
from lab.features.verification.route import verification_code_paths
from lab.features.verification.service import run_verification
from lab.plugins.controller.c_firmware import run_conformance


def register(subparsers: Any) -> None:
    parser = subparsers.add_parser("verify")
    parser.add_argument("project")
    parser.add_argument("--sil", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    root = Path.cwd().resolve()
    project_dir = root / "projects" / args.project
    lint_violations = run_all_checks(root)
    if lint_violations:
        if args.json:
            print(json.dumps({"ok": False, "lint_violations": lint_violations}, indent=2))
        else:
            for item in lint_violations:
                print(item)
        return 1

    if args.sil:
        conf = run_conformance(project_dir, root / "build" / "sil")
        payload = {
            "ok": conf.ok,
            "project": args.project,
            "sil_only": True,
            "ticks_checked": conf.ticks_checked,
            "scenarios_checked": conf.scenarios_checked,
            "dll_path": conf.dll_path,
            "detail": conf.detail,
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            status = "PASS" if conf.ok else "FAIL"
            print(f"verify {args.project} (--sil=True): {status} | {conf.detail}")
        return 0 if conf.ok else 1

    req = VerificationRequest()
    res = run_verification(project_dir, req)
    payload = res.model_dump(mode="json")
    cache_params = {"parts": req.parts, "include_mission": req.include_mission, "force": False}
    c_key = make_cache_key(
        "verification",
        cache_params,
        code_fingerprint(verification_code_paths(root, project_dir)),
    )
    put_cached(root / ".cache" / project_dir.resolve().name, c_key, payload)
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        status = "PASS" if res.ok else "FAIL"
        print(
            f"verify {args.project}: {status} | gates={res.assertions_passed}/{res.assertions_total} "
            f"| PM={res.min_pm_deg:.2f} deg | GM={res.min_gm_db:.2f} dB "
            f"| simba_matrix={res.simba_matrix_worst_rx_ms:.3f} ms "
            f"| soft_start_short={res.soft_start_short_rx_ms:.3f} ms "
            f"| mission={res.mission_worst_rx_ms:.3f} ms | wall={res.wall_time_s:.1f} s"
        )
        for gate in res.gates:
            tag = "PASS" if gate.passed else "FAIL"
            print(f"  [{tag}] {gate.id}: {gate.metric} (target: {gate.target}) | {gate.detail}")
    return 0 if res.ok else 1
