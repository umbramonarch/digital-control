from __future__ import annotations

import argparse
import json
from pathlib import Path

from powersim import api


def _repo_root() -> Path:
    return Path.cwd().resolve()


def _cmd_projects(args: argparse.Namespace, repo_root: Path) -> int:
    items = api.list_projects(repo_root)
    if args.json:
        print(json.dumps({"projects": items}, indent=2))
    else:
        for item in items:
            print(item)
    return 0


def _cmd_check(args: argparse.Namespace, repo_root: Path) -> int:
    result = api.check_repo(repo_root, fix_lock=args.fix_lock)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        status = "PASS" if result["ok"] else "FAIL"
        print(f"check: {status} ({result['error_count']} error(s))")
        for diag in result["diagnostics"]:
            print(f"  [{diag['code']}] {diag['file']}:{diag['line']} - {diag['message']} ({diag['fix_hint']})")
    return 0 if result["ok"] else 1


def _cmd_inspect(args: argparse.Namespace, repo_root: Path) -> int:
    result = api.inspect_project(args.project, repo_root, suite_id=args.suite, scenario_id=args.scenario)
    reports = result["scenarios"]
    if args.json:
        payload = reports[0] if len(reports) == 1 else {"project": result["project"], "scenarios": reports}
        print(json.dumps(payload, indent=2))
    else:
        for item in reports:
            print(f"=== {result['project']}/{item['suite']}/{item['scenario']} ===")
            print(item["summary_text"])
            if item.get("erc_errors"):
                print("ERC ERRORS:")
                for err in item["erc_errors"]:
                    print(f"  - {err}")
    return 1 if result["has_errors"] else 0


def _cmd_verify_sil(args: argparse.Namespace, repo_root: Path) -> int:
    result = api.verify_sil(args.project, repo_root)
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
    result = api.run_project_suite(
        args.project,
        args.suite,
        repo_root,
        scenario_id=args.scenario,
        use_cache=not args.no_cache,
        export_jsimba=args.export_jsimba,
    )
    summary = {
        "project": result.get("project", args.project),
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
    result = api.optimize_project_suite(
        args.project,
        args.suite,
        repo_root,
        use_cache=not args.no_cache,
        strategy=args.strategy,
        n_trials=args.trials,
        seed=args.seed,
    )
    print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("best") is not None and result.get("ok", True) else 1


def _cmd_export(args: argparse.Namespace, repo_root: Path) -> int:
    out_dir = Path(args.out) if args.out else None
    lib_out_dir = Path(args.lib_out) if args.lib_out else None
    payload = api.export_project(
        args.project,
        args.suite,
        repo_root,
        scenario_id=args.scenario,
        out_dir=out_dir,
        lib_out_dir=lib_out_dir,
    )
    print(json.dumps(payload, indent=2))
    return 0


def _cmd_calculate(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = Path(args.out) if args.out else None
    result = api.calculate_project(
        args.project,
        repo_root,
        plugin_name=args.plugin,
        out_path=out_path,
    )
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(
            f"calculate: {result.get('calculator')} status={result.get('status')} "
            f"datasheet_loaded={result.get('datasheet_loaded')}"
        )
        for key, value in result.get("components", {}).items():
            print(f"  {key}: {value}")
    return 0 if result.get("status") != "error" else 1


def _cmd_datasheet(args: argparse.Namespace, repo_root: Path) -> int:
    from powersim.datasheets.loader import discover_datasheets, load_datasheet, validate_datasheet_dir
    from powersim.datasheets.query import (
        datasheet_summary,
        find_equations,
        find_pins,
        find_specs,
        get_equation,
        search_datasheet,
    )

    action = args.ds_command
    if action == "list":
        parts = discover_datasheets(repo_root)
        if args.json:
            print(json.dumps({"datasheets": parts}, indent=2))
        else:
            for item in parts:
                print(item)
        return 0

    if action == "validate":
        ds_dir = repo_root / "datasheets" / args.part
        issues = validate_datasheet_dir(ds_dir, verify_sha256=not args.skip_sha256)
        payload = {"part": args.part, "ok": len(issues) == 0, "issue_count": len(issues), "issues": issues}
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            status = "PASS" if payload["ok"] else "FAIL"
            print(f"datasheet validate ({args.part}): {status} ({len(issues)} issue(s))")
            for issue in issues:
                print(f"  [{issue['code']}] {issue['file']}: {issue['message']}")
        return 0 if payload["ok"] else 1

    ds = load_datasheet(args.part, repo_root=repo_root)
    if action == "info":
        summary = datasheet_summary(ds)
        if args.json:
            print(json.dumps(summary, indent=2))
        else:
            print(f"{summary['part_number']} ({summary['manufacturer']}) rev={summary['revision']} pages={summary['page_count']}")
            print(f"  counts={summary['counts']}")
        return 0

    if action == "pins":
        pins = find_pins(ds, query=args.query, domain=args.domain, io_type=args.io_type)
        payload = [p.model_dump(mode="json") for p in pins]
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            for p in pins:
                print(f"  Pin {p.pin_number}: {p.name} ({p.io_type}) - {p.description}")
        return 0

    if action == "specs":
        specs = find_specs(ds, query=args.query, category=args.category, symbol=args.symbol)
        if args.json:
            print(json.dumps(specs, indent=2))
        else:
            for row in specs:
                print(
                    f"  [{row['category']}] {row['parameter']} ({row.get('symbol') or '-'}): "
                    f"min={row.get('min')} typ={row.get('typ')} max={row.get('max')} {row.get('unit') or ''}"
                )
        return 0

    if action == "equations":
        if args.id is not None:
            eq = get_equation(ds, args.id)
            matched = [eq] if eq is not None else []
        else:
            matched = find_equations(ds, query=args.query, section=args.section)
        payload = [e.model_dump(mode="json") for e in matched]
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            for e in matched:
                print(f"  [{e.id}] ({e.ti_equation_number}) {e.name} [p.{e.page}]: {e.latex}")
        return 0 if matched or args.id is None else 1

    if action == "search":
        hits = search_datasheet(ds, args.query, limit=args.limit)
        if args.json:
            print(json.dumps(hits, indent=2, default=str))
        else:
            print(
                f"search '{args.query}': pins={len(hits['pins'])} specs={len(hits['specs'])} "
                f"equations={len(hits['equations'])} tables={len(hits['tables'])} "
                f"modes={len(hits['functional_modes'])} sections={len(hits['sections'])}"
            )
        return 0

    return 2


def _cmd_control(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = Path(args.out) if args.out else None
    result = api.analyze_control(args.project, repo_root, out_path=out_path)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        status = "PASS" if result.get("ok") else "FAIL"
        print(f"control ({result.get('project')}): {status}")
        for case in result.get("cases", []):
            m = case.get("margins", {})
            print(
                f"  [{('OK' if case.get('passed') else 'FAIL')}] {case.get('name')}: "
                f"fc={m.get('crossover_hz')} Hz PM={m.get('phase_margin_deg')} deg "
                f"GM={m.get('gain_margin_db')} dB Ms={m.get('sensitivity_peak_ms')}"
            )
        mb = result.get("middlebrook")
        if mb:
            print(f"  middlebrook margin={mb.get('min_margin_db'):.2f} dB @ {mb.get('worst_frequency_hz'):.1f} Hz passed={mb.get('passed')}")
    return 0 if result.get("ok") else 1


def _cmd_ac_sweep(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = Path(args.out) if args.out else None
    result = api.run_ac_sweep(
        args.project,
        repo_root,
        mode=args.mode,
        use_cache=not args.no_cache,
        out_path=out_path,
    )
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        status = "PASS" if result.get("ok") else "FAIL"
        print(f"ac-sweep ({result.get('project')}, mode={result.get('mode')}): {status}")
        simba_res = result.get("simba")
        if simba_res:
            m = simba_res.get("margins", {})
            print(
                f"  simba: pts={len(simba_res.get('frequencies_hz', []))} cached={simba_res.get('cached')} "
                f"fc={m.get('crossover_hz')} Hz PM={m.get('phase_margin_deg')} deg"
            )
        comp = result.get("comparison")
        if comp:
            print(
                f"  overlay: overlap={comp.get('overlap_points')} "
                f"max_mag_delta={comp.get('max_mag_delta_db')} dB "
                f"max_phase_delta={comp.get('max_phase_delta_deg')} deg "
                f"within_tol={comp.get('within_tolerance')}"
            )
    return 0 if result.get("ok") else 1


def _cmd_wca(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = Path(args.out) if args.out else None
    result = api.run_wca(
        args.project,
        repo_root,
        mode=args.mode,
        n_trials=args.trials,
        seed=args.seed,
        use_cache=not args.no_cache,
        out_path=out_path,
    )
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        s = result["summary"]
        status = "PASS" if result.get("ok") else "FAIL"
        print(
            f"wca ({result.get('project')}): {status} eva_corners={s.get('eva_corner_count')} "
            f"mc_trials={s.get('n_trials')} mc_yield={s.get('overall_mc_yield_pct'):.1f}%"
        )
        for mname, erow in s.get("eva", {}).items():
            print(
                f"  [{'OK' if erow.get('passed') else 'FAIL'}] {mname}: nom={erow.get('nominal'):.4g} "
                f"[{erow.get('eva_min'):.4g}, {erow.get('eva_max'):.4g}]"
            )
    return 0 if result.get("ok") else 1


def _cmd_thermal(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = Path(args.out) if args.out else None
    result = api.analyze_thermal(args.project, repo_root, suite_id=args.suite, out_path=out_path)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        status = "PASS" if result.get("ok") else "FAIL"
        print(f"thermal ({result.get('project')}): {status} cold_ripple={result.get('vout_ripple_cold_v'):.4f} V")
        for item in result.get("derating_table", []):
            print(
                f"  [{'OK' if item.get('passed') else 'FAIL'}] {item.get('component')} / {item.get('parameter')}: "
                f"{item.get('actual'):.3g} / {item.get('rated'):.3g} {item.get('unit')} (margin={item.get('margin_pct'):.1f}%)"
            )
        emi = result.get("emi_fft")
        if emi and emi.get("available"):
            print(f"  emi_fft: peak={emi.get('peak_level_dbua'):.2f} dBuA @ {emi.get('peak_freq_hz'):.1f} Hz margin={emi.get('worst_margin_db'):.2f} dB")
    return 0 if result.get("ok") else 1


def _cmd_report(args: argparse.Namespace, repo_root: Path) -> int:
    out_dir = Path(args.out) if args.out else None
    result = api.generate_report(args.project, repo_root, out_dir=out_dir, with_notebook=args.with_notebook)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"report ({result.get('project')}): html={result.get('html_path')}")
        for gate in result.get("scorecard", []):
            print(f"  [{gate.get('status')}] {gate.get('stage')} {gate.get('name')}: {gate.get('summary')}")
    return 0 if result.get("ok") else 1


def _cmd_hw(args: argparse.Namespace, repo_root: Path) -> int:
    out_dir = Path(args.out) if args.out else None
    result = api.run_hardware_command(
        args.project,
        args.hw_action,
        repo_root,
        out_dir=out_dir,
        approve_stage9=args.approve_stage9,
        approve_stage10=args.approve_stage10,
    )
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("ok") else 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="powersim")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_proj = subparsers.add_parser("projects")
    p_proj.add_argument("--json", action="store_true")

    p_check = subparsers.add_parser("check")
    p_check.add_argument("--json", action="store_true")
    p_check.add_argument("--fix-lock", action="store_true")

    p_inspect = subparsers.add_parser("inspect")
    p_inspect.add_argument("project")
    p_inspect.add_argument("--suite", default="smoke")
    p_inspect.add_argument("--scenario", default=None)
    p_inspect.add_argument("--json", action="store_true")

    p_sil = subparsers.add_parser("verify-sil")
    p_sil.add_argument("project")
    p_sil.add_argument("--json", action="store_true")

    p_run = subparsers.add_parser("run")
    p_run.add_argument("project")
    p_run.add_argument("--suite", required=True)
    p_run.add_argument("--scenario", default=None)
    p_run.add_argument("--no-cache", action="store_true")
    p_run.add_argument("--export-jsimba", action="store_true")

    p_opt = subparsers.add_parser("optimize")
    p_opt.add_argument("project")
    p_opt.add_argument("--suite", required=True)
    p_opt.add_argument("--no-cache", action="store_true")
    p_opt.add_argument("--strategy", choices=["grid", "optuna"], default=None)
    p_opt.add_argument("--trials", type=int, default=None)
    p_opt.add_argument("--seed", type=int, default=None)

    p_exp = subparsers.add_parser("export")
    p_exp.add_argument("project")
    p_exp.add_argument("--suite", required=True)
    p_exp.add_argument("--scenario", default=None)
    p_exp.add_argument("--out", default=None)
    p_exp.add_argument("--lib-out", default=None)

    p_calc = subparsers.add_parser("calculate")
    p_calc.add_argument("project")
    p_calc.add_argument("--plugin", default=None)
    p_calc.add_argument("--out", default=None)
    p_calc.add_argument("--json", action="store_true")

    p_ds = subparsers.add_parser("datasheet")
    ds_sub = p_ds.add_subparsers(dest="ds_command", required=True)

    p_ds_list = ds_sub.add_parser("list")
    p_ds_list.add_argument("--json", action="store_true")

    p_ds_info = ds_sub.add_parser("info")
    p_ds_info.add_argument("part")
    p_ds_info.add_argument("--json", action="store_true")

    p_ds_val = ds_sub.add_parser("validate")
    p_ds_val.add_argument("part")
    p_ds_val.add_argument("--skip-sha256", action="store_true")
    p_ds_val.add_argument("--json", action="store_true")

    p_ds_pins = ds_sub.add_parser("pins")
    p_ds_pins.add_argument("part")
    p_ds_pins.add_argument("--query", default=None)
    p_ds_pins.add_argument("--domain", default=None)
    p_ds_pins.add_argument("--io-type", default=None)
    p_ds_pins.add_argument("--json", action="store_true")

    p_ds_specs = ds_sub.add_parser("specs")
    p_ds_specs.add_argument("part")
    p_ds_specs.add_argument("--query", default=None)
    p_ds_specs.add_argument("--category", default=None)
    p_ds_specs.add_argument("--symbol", default=None)
    p_ds_specs.add_argument("--json", action="store_true")

    p_ds_eq = ds_sub.add_parser("equations")
    p_ds_eq.add_argument("part")
    p_ds_eq.add_argument("--id", default=None)
    p_ds_eq.add_argument("--query", default=None)
    p_ds_eq.add_argument("--section", default=None)
    p_ds_eq.add_argument("--json", action="store_true")

    p_ds_search = ds_sub.add_parser("search")
    p_ds_search.add_argument("part")
    p_ds_search.add_argument("query")
    p_ds_search.add_argument("--limit", type=int, default=20)
    p_ds_search.add_argument("--json", action="store_true")

    p_ctrl = subparsers.add_parser("control")
    p_ctrl.add_argument("project")
    p_ctrl.add_argument("--out", default=None)
    p_ctrl.add_argument("--json", action="store_true")

    p_ac = subparsers.add_parser("ac-sweep")
    p_ac.add_argument("project")
    p_ac.add_argument("--mode", choices=["analytical", "simba", "both"], default="both")
    p_ac.add_argument("--no-cache", action="store_true")
    p_ac.add_argument("--out", default=None)
    p_ac.add_argument("--json", action="store_true")

    p_wca = subparsers.add_parser("wca")
    p_wca.add_argument("project")
    p_wca.add_argument("--mode", choices=["analytical", "simba", "both"], default="analytical")
    p_wca.add_argument("--trials", type=int, default=None)
    p_wca.add_argument("--seed", type=int, default=None)
    p_wca.add_argument("--no-cache", action="store_true")
    p_wca.add_argument("--out", default=None)
    p_wca.add_argument("--json", action="store_true")

    p_therm = subparsers.add_parser("thermal")
    p_therm.add_argument("project")
    p_therm.add_argument("--suite", default=None)
    p_therm.add_argument("--out", default=None)
    p_therm.add_argument("--json", action="store_true")

    p_rep = subparsers.add_parser("report")
    p_rep.add_argument("project")
    p_rep.add_argument("--out", default=None)
    p_rep.add_argument("--with-notebook", action="store_true")
    p_rep.add_argument("--json", action="store_true")

    p_hw = subparsers.add_parser("hw")
    p_hw.add_argument("project")
    p_hw.add_argument(
        "hw_action",
        choices=["status", "inspect", "parity", "build", "erc", "drc", "layout", "export-fab"],
    )
    p_hw.add_argument("--approve-stage9", action="store_true")
    p_hw.add_argument("--approve-stage10", action="store_true")
    p_hw.add_argument("--out", default=None)
    p_hw.add_argument("--json", action="store_true")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    repo_root = _repo_root()
    if args.command == "projects":
        return _cmd_projects(args, repo_root)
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
    if args.command == "calculate":
        return _cmd_calculate(args, repo_root)
    if args.command == "datasheet":
        return _cmd_datasheet(args, repo_root)
    if args.command == "control":
        return _cmd_control(args, repo_root)
    if args.command == "ac-sweep":
        return _cmd_ac_sweep(args, repo_root)
    if args.command == "wca":
        return _cmd_wca(args, repo_root)
    if args.command == "thermal":
        return _cmd_thermal(args, repo_root)
    if args.command == "report":
        return _cmd_report(args, repo_root)
    if args.command == "hw":
        return _cmd_hw(args, repo_root)
    parser.error(f"Unsupported command: {args.command}")
    return 2


def _cmd_control(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = Path(args.out) if args.out else None
    result = api.analyze_control(args.project, repo_root, out_path=out_path)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        status = "PASS" if result.get("ok") else "FAIL"
        print(f"control ({result.get('project')}): {status}")
        for case in result.get("cases", []):
            m = case.get("margins", {})
            print(
                f"  [{('OK' if case.get('passed') else 'FAIL')}] {case.get('name')}: "
                f"fc={m.get('crossover_hz')} Hz PM={m.get('phase_margin_deg')} deg "
                f"GM={m.get('gain_margin_db')} dB Ms={m.get('sensitivity_peak_ms')}"
            )
        mb = result.get("middlebrook")
        if mb:
            print(f"  middlebrook margin={mb.get('min_margin_db'):.2f} dB @ {mb.get('worst_frequency_hz'):.1f} Hz passed={mb.get('passed')}")
    return 0 if result.get("ok") else 1


def _cmd_ac_sweep(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = Path(args.out) if args.out else None
    result = api.run_ac_sweep(
        args.project,
        repo_root,
        mode=args.mode,
        use_cache=not args.no_cache,
        out_path=out_path,
    )
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        status = "PASS" if result.get("ok") else "FAIL"
        print(f"ac-sweep ({result.get('project')}, mode={result.get('mode')}): {status}")
        simba_res = result.get("simba")
        if simba_res:
            m = simba_res.get("margins", {})
            print(
                f"  simba: pts={len(simba_res.get('frequencies_hz', []))} cached={simba_res.get('cached')} "
                f"fc={m.get('crossover_hz')} Hz PM={m.get('phase_margin_deg')} deg"
            )
        comp = result.get("comparison")
        if comp:
            print(
                f"  overlay: overlap={comp.get('overlap_points')} "
                f"max_mag_delta={comp.get('max_mag_delta_db')} dB "
                f"max_phase_delta={comp.get('max_phase_delta_deg')} deg "
                f"within_tol={comp.get('within_tolerance')}"
            )
    return 0 if result.get("ok") else 1


def _cmd_wca(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = Path(args.out) if args.out else None
    result = api.run_wca(
        args.project,
        repo_root,
        mode=args.mode,
        n_trials=args.trials,
        seed=args.seed,
        use_cache=not args.no_cache,
        out_path=out_path,
    )
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        s = result["summary"]
        status = "PASS" if result.get("ok") else "FAIL"
        print(
            f"wca ({result.get('project')}): {status} eva_corners={s.get('eva_corner_count')} "
            f"mc_trials={s.get('n_trials')} mc_yield={s.get('overall_mc_yield_pct'):.1f}%"
        )
        for mname, erow in s.get("eva", {}).items():
            print(
                f"  [{'OK' if erow.get('passed') else 'FAIL'}] {mname}: nom={erow.get('nominal'):.4g} "
                f"[{erow.get('eva_min'):.4g}, {erow.get('eva_max'):.4g}]"
            )
    return 0 if result.get("ok") else 1


def _cmd_thermal(args: argparse.Namespace, repo_root: Path) -> int:
    out_path = Path(args.out) if args.out else None
    result = api.analyze_thermal(args.project, repo_root, suite_id=args.suite, out_path=out_path)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        status = "PASS" if result.get("ok") else "FAIL"
        print(f"thermal ({result.get('project')}): {status} cold_ripple={result.get('vout_ripple_cold_v'):.4f} V")
        for item in result.get("derating_table", []):
            print(
                f"  [{'OK' if item.get('passed') else 'FAIL'}] {item.get('component')} / {item.get('parameter')}: "
                f"{item.get('actual'):.3g} / {item.get('rated'):.3g} {item.get('unit')} (margin={item.get('margin_pct'):.1f}%)"
            )
        emi = result.get("emi_fft")
        if emi and emi.get("available"):
            print(f"  emi_fft: peak={emi.get('peak_level_dbua'):.2f} dBuA @ {emi.get('peak_freq_hz'):.1f} Hz margin={emi.get('worst_margin_db'):.2f} dB")
    return 0 if result.get("ok") else 1


def _cmd_report(args: argparse.Namespace, repo_root: Path) -> int:
    out_dir = Path(args.out) if args.out else None
    result = api.generate_report(args.project, repo_root, out_dir=out_dir, with_notebook=args.with_notebook)
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"report ({result.get('project')}): html={result.get('html_path')}")
        for gate in result.get("scorecard", []):
            print(f"  [{gate.get('status')}] {gate.get('stage')} {gate.get('name')}: {gate.get('summary')}")
    return 0 if result.get("ok") else 1


def _cmd_hw(args: argparse.Namespace, repo_root: Path) -> int:
    out_dir = Path(args.out) if args.out else None
    result = api.run_hardware_command(
        args.project,
        args.hw_action,
        repo_root,
        out_dir=out_dir,
        approve_stage9=args.approve_stage9,
        approve_stage10=args.approve_stage10,
    )
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(json.dumps(result, indent=2, default=str))
    return 0 if result.get("ok") else 1
