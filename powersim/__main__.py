from __future__ import annotations

import argparse
import json

from powersim.core.experiment import run_experiment


def main() -> None:
    parser = argparse.ArgumentParser(prog="powersim")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("config")
    args = parser.parse_args()
    if args.command == "run":
        result = run_experiment(args.config)
        print(json.dumps({"overall": result["overall"], "artifact_root": result["artifact_root"]}, indent=2))


if __name__ == "__main__":
    main()
