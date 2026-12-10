import argparse
import json
from pathlib import Path
from typing import Any
from lab.core.lint import run_all_checks


def register(subparsers: Any) -> None:
    parser = subparsers.add_parser("check")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    root = Path.cwd().resolve()
    violations = run_all_checks(root)
    if args.json:
        print(json.dumps({"ok": len(violations) == 0, "violations": violations}, indent=2))
    elif violations:
        for item in violations:
            print(item)
    else:
        print("check: PASS")
    return 0 if not violations else 1
