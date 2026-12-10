import argparse
from pathlib import Path
from typing import Any
import uvicorn
from lab.core.server import create_app


def register(subparsers: Any) -> None:
    parser = subparsers.add_parser("serve")
    parser.add_argument("--project", default="buck_ocp")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    root = Path.cwd().resolve()
    app = create_app(root, args.project)
    uvicorn.run(app, host=args.host, port=int(args.port), log_level="info")
    return 0
