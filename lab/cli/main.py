import argparse
import sys
from lab.cli import check, export, run, serve, verify


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lab")
    sub = parser.add_subparsers(dest="command", required=True)
    check.register(sub)
    run.register(sub)
    verify.register(sub)
    export.register(sub)
    serve.register(sub)
    args = parser.parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    sys.exit(main())
