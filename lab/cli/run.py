import argparse
import importlib
import json
from pathlib import Path
from typing import Any
from lab.core.registry import get_feature


def register(subparsers: Any) -> None:
    parser = subparsers.add_parser("run")
    parser.add_argument("project")
    parser.add_argument("--feature", required=True)
    parser.add_argument("--params", default="{}")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    root = Path.cwd().resolve()
    project_dir = root / "projects" / args.project
    importlib.import_module(f"lab.features.{args.feature}")
    entry = get_feature(args.feature)
    params = json.loads(args.params)
    result = entry["cli"](project_dir, params)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"run {args.project} --feature {args.feature}: ok={result.get('ok', True)}")
    return 0 if result.get("ok", True) else 1
