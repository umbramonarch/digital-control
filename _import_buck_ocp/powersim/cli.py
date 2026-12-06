from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from powersim.lint import run_all_checks


def _repo_root() -> Path:
    return Path.cwd().resolve()


def _select_scenarios(bundle: Any, suite_id: str, scenario_id: str | None, first_only: bool) -> tuple[Any, list[Any]]:
    if suite_id not in bundle.suites:
        available = ", ".join(sorted(bundle.suites.keys()))
        raise KeyError(f"Unknown suite '{suite_id}'. Available: {available}")
    suite = bundle.suites[suite_id]
    if scenario_id is not None:
        matched = [s for s in suite.scenarios if s.id == scenario_id]
        if not matched:
            raise KeyError(f"Unknown scenario '{scenario_id}' in suite '{suite_id}'.")
        return suite, matched
    if first_only:
        return suite, [suite.scenarios[0]]
    return suite, list(suite.scenarios)


def _cmd_check(args: argparse.Namespace, repo_root: Path) -> int:
    compile_fn = None
    try:
        from catalog.composer import compile_scenario

        compile_fn = compile_scenario
    except Exception:
        compile_fn = None
    result = run_all_checks(repo_root, fix_lock=args.fix_lock, compile_fn=compile_fn)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        status = "PASS" if result["ok"] else "FAIL"
        print(f"check: {status} ({result['error_count']} error(s))")
        for diag in result["diagnostics"]:
            print(f"  [{diag['code']}] {diag['file']}:{diag['line']} - {diag['message']} ({diag['fix_hint']})")
    return 0 if result["ok"] else 1


def _cmd_inspect(args: argparse.Namespace, repo_root: Path) -> int:
    from catalog.composer import compile_scenario
    from powersim.ir.inspector import inspect_blueprint
    from powersim.schema.loader import apply_overrides, load_project

    bundle = load_project(args.project, repo_root=repo_root)
    suite, scenarios = _select_scenarios(bundle, args.suite, args.scenario, first_only=args.scenario is None)
    reports: list[dict[str, Any]] = []
    has_errors = False
    for scenario in scenarios:
        eff_spec = apply_overrides(bundle.spec, suite.system_overrides, scenario.system_overrides)
        blueprint = compile_scenario(eff_spec, suite.stage, scenario, bundle.root, bundle.catalog.layout)
        report = inspect_blueprint(blueprint, bundle.catalog)
        if report.get("erc_errors"):
            has_errors = True
        reports.append({"suite": suite.id, "scenario": scenario.id, **report})
    if args.json:
        payload = reports[0] if len(reports) == 1 else {"scenarios": reports}
        print(json.dumps(payload, indent=2))
    else:
        for item in reports:
            print(f"=== {bundle.name}/{item['suite']}/{item['scenario']} ===")
            print(item["summary_text"])
            if item.get("erc_errors"):
                print("ERC ERRORS:")
                for err in item["erc_errors"]:
                    print(f"  - {err}")
    return 1 if has_errors else 0


def _cmd_verify_sil(args: argparse.Namespace, repo_root: Path) -> int:
    from powersim.engine.fast_sil import verify_sil_firmware
    from powersim.schema.loader import load_project

    bundle = load_project(args.project, repo_root=repo_root)
    result = verify_sil_firmware(bundle, repo_root / "scratch")
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        status = "PASS" if result.get("ok") else "FAIL"
        print(f"verify-sil: {status}")
        for chk in result.get("checks", []):
            mark = "OK" if chk.get("ok") else "FAIL"
            print(f"  [{mark}] {chk.get('name')}: {chk.get('detail', '')}")
        if not result.get("ok") and result.get("stderr"):
            print(result["stderr"])
    return 0 if result.get("ok") else 1


def _cmd_run(args: argparse.Namespace, repo_root: Path) -> int:
    from catalog.composer import compile_scenario
    from powersim.engine.runner import run_suite
    from powersim.schema.loader import load_project

    bundle = load_project(args.project, repo_root=repo_root)
    export_override = True if args.export_jsimba else None
    result = run_suite(
        bundle,
        args.suite,
        compile_fn=compile_scenario,
        scenario_filter=args.scenario,
        use_cache=not args.no_cache,
        export_jsimba_override=export_override,
        artifact_root=repo_root / "artifacts",
    )
    summary = {
        "project": result.get("project", bundle.name),
        "suite": result.get("suite", args.suite),
        "overall": result.get("overall"),
        "artifact_root": result.get("artifact_root"),
        "scenarios": [
            {"scenario": item.get("scenario"), "verdict": item.get("verdict")}
            for item in result.get("results", [])
        ],
    }
    print(json.dumps(summary, indent=2))
    return 0 if result.get("overall") == "pass" else 1


def _cmd_optimize(args: argparse.Namespace, repo_root: Path) -> int:
    from catalog.composer import compile_scenario
    from powersim.engine.optimizer import run_optimization_suite
    from powersim.schema.loader import load_project

    bundle = load_project(args.project, repo_root=repo_root)
    result = run_optimization_suite(
        bundle,
        args.suite,
        compile_fn=compile_scenario,
        use_cache=not args.no_cache,
        artifact_root=repo_root / "artifacts",
    )
    print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("best") is not None and result.get("ok", True) else 1


def _cmd_export(args: argparse.Namespace, repo_root: Path) -> int:
    from catalog.composer import compile_scenario
    from powersim.engine.simba_runner import SimbaBackend
    from powersim.schema.loader import apply_overrides, load_project

    bundle = load_project(args.project, repo_root=repo_root)
    suite, scenarios = _select_scenarios(bundle, args.suite, args.scenario, first_only=False)
    base_out = Path(args.out).resolve() if args.out else (repo_root / "artifacts" / "exports" / bundle.name / suite.id)
    backend = SimbaBackend(bundle.catalog)
    exported: list[dict[str, str]] = []
    for scenario in scenarios:
        eff_spec = apply_overrides(bundle.spec, suite.system_overrides, scenario.system_overrides)
        blueprint = compile_scenario(eff_spec, suite.stage, scenario, bundle.root, bundle.catalog.layout)
        target_dir = base_out if len(scenarios) == 1 else (base_out / scenario.id)
        files = backend.export_design(blueprint, target_dir, export_svg=True, export_jsimba=True)
        exported.append({"scenario": scenario.id, **files})
    print(json.dumps({"suite": suite.id, "exports": exported}, indent=2))
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="powersim")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_check = subparsers.add_parser("check")
    p_check.add_argument("--json", action="store_true")
    p_check.add_argument("--fix-lock", action="store_true")

    p_inspect = subparsers.add_parser("inspect")
    p_inspect.add_argument("project", nargs="?", default="buck_ocp")
    p_inspect.add_argument("--suite", default="smoke")
    p_inspect.add_argument("--scenario", default=None)
    p_inspect.add_argument("--json", action="store_true")

    p_sil = subparsers.add_parser("verify-sil")
    p_sil.add_argument("project", nargs="?", default="buck_ocp")
    p_sil.add_argument("--json", action="store_true")

    p_run = subparsers.add_parser("run")
    p_run.add_argument("project", nargs="?", default="buck_ocp")
    p_run.add_argument("--suite", required=True)
    p_run.add_argument("--scenario", default=None)
    p_run.add_argument("--no-cache", action="store_true")
    p_run.add_argument("--export-jsimba", action="store_true")

    p_opt = subparsers.add_parser("optimize")
    p_opt.add_argument("project", nargs="?", default="buck_ocp")
    p_opt.add_argument("--suite", required=True)
    p_opt.add_argument("--no-cache", action="store_true")

    p_exp = subparsers.add_parser("export")
    p_exp.add_argument("project", nargs="?", default="buck_ocp")
    p_exp.add_argument("--suite", required=True)
    p_exp.add_argument("--scenario", default=None)
    p_exp.add_argument("--out", default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    repo_root = _repo_root()
    if args.command == "check":
        return _cmd_check(args, repo_root)
    if args.command == "inspect":
        return _cmd_inspect(args, repo_root)
    if args.command == "verify-sil":
        return _cmd_verify_sil(args, repo_root)
    if args.command == "run":
        return _cmd_run(args, repo_root)
    if args.command == "optimize":
        return _cmd_optimize(args, repo_root)
    if args.command == "export":
        return _cmd_export(args, repo_root)
    parser.error(f"Unsupported command: {args.command}")
    return 2
