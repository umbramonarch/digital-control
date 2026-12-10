import argparse
import json
from pathlib import Path
from typing import Any
from lab.features.transient.service import export_transient_slide


def register(subparsers: Any) -> None:
    parser = subparsers.add_parser("export")
    parser.add_argument("project")
    parser.add_argument("--slide", required=True)
    parser.add_argument("--out", default="")
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    root = Path.cwd().resolve()
    project_dir = root / "projects" / args.project
    out_dir = Path(args.out) if args.out else (root / "build" / "export" / args.project / args.slide)
    files = export_transient_slide(project_dir, args.slide, out_dir)
    print(json.dumps(files, indent=2))
    return 0
