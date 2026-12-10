import argparse
import json
from pathlib import Path
from typing import Any
from lab.core.lint import run_all_checks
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

    conf = run_conformance(project_dir, root / "build" / "sil")
    payload = {
        "ok": conf.ok,
        "project": args.project,
        "sil_only": bool(args.sil),
        "ticks_checked": conf.ticks_checked,
        "scenarios_checked": conf.scenarios_checked,
        "dll_path": conf.dll_path,
        "detail": conf.detail,
    }
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        status = "PASS" if conf.ok else "FAIL"
        print(f"verify {args.project} (--sil={bool(args.sil)}): {status} | {conf.detail}")
    return 0 if conf.ok else 1
