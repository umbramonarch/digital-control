from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from powersim.lint import run_all_checks


def _bootstrap_catalog() -> Any:
    import catalog.composer as composer
    import catalog.registry as reg

    reg.register_builtin_plugins()
    return composer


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


def list_projects(repo_root: Path) -> list[str]:
    projects_dir = Path(repo_root).resolve() / "projects"
    if not projects_dir.is_dir():
        return []
    return [
        p.name
        for p in sorted(projects_dir.iterdir())
        if p.is_dir() and not p.name.startswith(".") and (p / "spec.star").is_file()
    ]


def check_repo(repo_root: Path, fix_lock: bool = False) -> dict[str, Any]:
    compile_fn = None
    try:
        composer = _bootstrap_catalog()
        compile_fn = composer.compile_scenario
    except Exception:
        compile_fn = None
    return run_all_checks(repo_root, fix_lock=fix_lock, compile_fn=compile_fn)


def inspect_project(
    project: str,
    repo_root: Path,
    suite_id: str = "smoke",
    scenario_id: str | None = None,
) -> dict[str, Any]:
    from powersim.ir.inspector import inspect_blueprint
    from powersim.schema.loader import apply_overrides, load_project

    composer = _bootstrap_catalog()
    bundle = load_project(project, repo_root=repo_root)
    suite, scenarios = _select_scenarios(bundle, suite_id, scenario_id, first_only=scenario_id is None)
    reports: list[dict[str, Any]] = []
    has_errors = False
    for scenario in scenarios:
        eff_spec = apply_overrides(bundle.spec, suite.system_overrides, scenario.system_overrides)
        blueprint = composer.compile_scenario(eff_spec, suite.stage, scenario, bundle.root, bundle.catalog.layout)
        report = inspect_blueprint(blueprint, bundle.catalog)
        if report.get("erc_errors"):
            has_errors = True
        reports.append({"suite": suite.id, "scenario": scenario.id, **report})
    return {
        "project": bundle.name,
        "has_errors": has_errors,
        "scenarios": reports,
    }


def verify_sil(project: str, repo_root: Path) -> dict[str, Any]:
    from powersim.engine.sil_runner import verify_sil_firmware
    from powersim.schema.loader import load_project

    _bootstrap_catalog()
    root = Path(repo_root).resolve()
    bundle = load_project(project, repo_root=root)
    return verify_sil_firmware(bundle, root / "scratch", artifact_root=root / "artifacts")


def run_project_suite(
    project: str,
    suite_id: str,
    repo_root: Path,
    scenario_id: str | None = None,
    use_cache: bool = True,
    export_jsimba: bool = False,
) -> dict[str, Any]:
    from powersim.engine.runner import run_suite
    from powersim.schema.loader import load_project

    composer = _bootstrap_catalog()
    bundle = load_project(project, repo_root=repo_root)
    export_override = True if export_jsimba else None
    return run_suite(
        bundle,
        suite_id,
        compile_fn=composer.compile_scenario,
        scenario_filter=scenario_id,
        use_cache=use_cache,
        export_jsimba_override=export_override,
        artifact_root=Path(repo_root).resolve() / "artifacts",
    )


def optimize_project_suite(
    project: str,
    suite_id: str,
    repo_root: Path,
    use_cache: bool = True,
    strategy: str | None = None,
    n_trials: int | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    from powersim.engine.optimizer import run_optimization_suite
    from powersim.schema.loader import load_project

    composer = _bootstrap_catalog()
    bundle = load_project(project, repo_root=repo_root)
    return run_optimization_suite(
        bundle,
        suite_id,
        compile_fn=composer.compile_scenario,
        use_cache=use_cache,
        artifact_root=Path(repo_root).resolve() / "artifacts",
        strategy_override=strategy,
        n_trials_override=n_trials,
        seed_override=seed,
    )


def export_project(
    project: str,
    suite_id: str,
    repo_root: Path,
    scenario_id: str | None = None,
    out_dir: Path | None = None,
    lib_out_dir: Path | None = None,
) -> dict[str, Any]:
    from powersim.backends.simba import SimbaBackend
    from powersim.schema.loader import apply_overrides, load_project

    composer = _bootstrap_catalog()
    bundle = load_project(project, repo_root=repo_root)
    suite, scenarios = _select_scenarios(bundle, suite_id, scenario_id, first_only=False)
    root = Path(repo_root).resolve()
    base_out = Path(out_dir).resolve() if out_dir else (root / "artifacts" / "exports" / bundle.name / suite.id)
    lib_out = Path(lib_out_dir).resolve() if lib_out_dir else (root / "artifacts" / "libraries")
    backend = SimbaBackend(bundle.catalog)
    exported: list[dict[str, str]] = []
    for scenario in scenarios:
        eff_spec = apply_overrides(bundle.spec, suite.system_overrides, scenario.system_overrides)
        blueprint = composer.compile_scenario(eff_spec, suite.stage, scenario, bundle.root, bundle.catalog.layout)
        target_dir = base_out if len(scenarios) == 1 else (base_out / scenario.id)
        files = backend.export_design(
            blueprint, target_dir, export_svg=True, export_jsimba=True, export_jsimbalib=True
        )
        for key in [name for name in files if name.startswith("jsimbalib_")]:
            lib_out.mkdir(parents=True, exist_ok=True)
            copied = lib_out / Path(files[key]).name
            shutil.copyfile(files[key], copied)
            files[key + "_copy"] = str(copied)
        exported.append({"scenario": scenario.id, **files})
    return {"project": bundle.name, "suite": suite.id, "exports": exported}


def calculate_project(
    project: str,
    repo_root: Path,
    plugin_name: str | None = None,
    out_path: Path | None = None,
) -> dict[str, Any]:
    from powersim.engine.calculator_runner import run_calculator
    from powersim.schema.loader import load_project

    composer = _bootstrap_catalog()
    bundle = load_project(project, repo_root=repo_root)
    resolved_out = Path(out_path).resolve() if out_path else None
    return run_calculator(
        bundle,
        calculate_fn=composer.calculate_design,
        repo_root=repo_root,
        plugin_name=plugin_name,
        out_path=resolved_out,
    )


def analyze_control(
    project: str,
    repo_root: Path,
    out_path: Path | None = None,
) -> dict[str, Any]:
    from powersim.engine.analysis_runner import run_control_analysis
    from powersim.schema.loader import load_project

    _bootstrap_catalog()
    root = Path(repo_root).resolve()
    bundle = load_project(project, repo_root=root)
    resolved_out = Path(out_path).resolve() if out_path else None
    return run_control_analysis(bundle, root, out_path=resolved_out, artifact_root=root / "artifacts")


def run_ac_sweep(
    project: str,
    repo_root: Path,
    mode: str = "both",
    use_cache: bool = True,
    out_path: Path | None = None,
) -> dict[str, Any]:
    from powersim.engine.analysis_runner import run_ac_sweep_analysis
    from powersim.schema.loader import load_project

    _bootstrap_catalog()
    root = Path(repo_root).resolve()
    bundle = load_project(project, repo_root=root)
    resolved_out = Path(out_path).resolve() if out_path else None
    return run_ac_sweep_analysis(
        bundle,
        root,
        mode=mode,
        use_cache=use_cache,
        out_path=resolved_out,
        artifact_root=root / "artifacts",
    )


def run_wca(
    project: str,
    repo_root: Path,
    mode: str = "analytical",
    n_trials: int | None = None,
    seed: int | None = None,
    use_cache: bool = True,
    out_path: Path | None = None,
) -> dict[str, Any]:
    from powersim.engine.analysis_runner import run_wca_analysis
    from powersim.schema.loader import load_project

    composer = _bootstrap_catalog()
    root = Path(repo_root).resolve()
    bundle = load_project(project, repo_root=root)
    resolved_out = Path(out_path).resolve() if out_path else None
    return run_wca_analysis(
        bundle,
        root,
        mode=mode,
        n_trials=n_trials,
        seed=seed,
        compile_fn=composer.compile_scenario,
        use_cache=use_cache,
        out_path=resolved_out,
        artifact_root=root / "artifacts",
    )


def analyze_thermal(
    project: str,
    repo_root: Path,
    suite_id: str | None = None,
    out_path: Path | None = None,
) -> dict[str, Any]:
    from powersim.engine.analysis_runner import run_thermal_analysis
    from powersim.schema.loader import load_project

    _bootstrap_catalog()
    root = Path(repo_root).resolve()
    bundle = load_project(project, repo_root=root)
    resolved_out = Path(out_path).resolve() if out_path else None
    return run_thermal_analysis(
        bundle,
        root,
        suite_id=suite_id,
        out_path=resolved_out,
        artifact_root=root / "artifacts",
    )


def generate_report(
    project: str,
    repo_root: Path,
    out_dir: Path | None = None,
    with_notebook: bool = False,
) -> dict[str, Any]:
    from powersim.engine.report import generate_design_dossier
    from powersim.schema.loader import load_project

    composer = _bootstrap_catalog()
    root = Path(repo_root).resolve()
    bundle = load_project(project, repo_root=root)
    resolved_dir = Path(out_dir).resolve() if out_dir else None
    return generate_design_dossier(
        bundle,
        root,
        calculate_fn=composer.calculate_design,
        out_dir=resolved_dir,
        with_notebook=with_notebook,
        artifact_root=root / "artifacts",
    )


def run_hardware_command(
    project: str,
    action: str,
    repo_root: Path,
    out_dir: Path | None = None,
    approve_stage9: bool = False,
    approve_stage10: bool = False,
) -> dict[str, Any]:
    from powersim.hardware import (
        hw_build,
        hw_drc,
        hw_erc,
        hw_export_fab,
        hw_inspect_kicad,
        hw_layout,
        hw_status,
        run_hardware_parity,
    )
    from powersim.schema.loader import apply_overrides, load_project, lockfile_payload

    composer = _bootstrap_catalog()
    root = Path(repo_root).resolve()
    bundle = load_project(project, repo_root=root)
    if action == "status":
        return hw_status(bundle)
    if action == "inspect":
        return hw_inspect_kicad(bundle)
    if action == "parity":
        suite_id = bundle.spec.parity_suite or next(iter(bundle.suites.keys()))
        suite = bundle.suites[suite_id]
        scenario = suite.scenarios[0]
        eff_spec = apply_overrides(bundle.spec, suite.system_overrides, scenario.system_overrides)
        blueprint = composer.compile_scenario(eff_spec, suite.stage, scenario, bundle.root, bundle.catalog.layout)
        return run_hardware_parity(bundle, lockfile_payload(bundle), blueprint, fix_lock=False)
    if action == "build":
        return hw_build(bundle)
    if action == "erc":
        return hw_erc(bundle, out_dir=out_dir)
    if action == "drc":
        return hw_drc(bundle, out_dir=out_dir)
    if action == "layout":
        return hw_layout(bundle, approve_stage9=approve_stage9)
    if action == "export-fab":
        return hw_export_fab(bundle, out_dir=out_dir, approve_stage10=approve_stage10)
    raise ValueError("unknown hardware action: " + action)


def list_datasheets(repo_root: Path) -> list[str]:
    from powersim.datasheets.loader import discover_datasheets

    return discover_datasheets(Path(repo_root).resolve())


def query_datasheet(
    part: str,
    action: str,
    repo_root: Path,
    query: str | None = None,
    category: str | None = None,
    symbol: str | None = None,
    domain: str | None = None,
    io_type: str | None = None,
    section: str | None = None,
    equation_id: str | None = None,
    limit: int = 20,
    skip_sha256: bool = False,
) -> dict[str, Any]:
    from powersim.datasheets.loader import load_datasheet, validate_datasheet_dir
    from powersim.datasheets.query import (
        datasheet_summary,
        find_equations,
        find_pins,
        find_specs,
        get_equation,
        search_datasheet,
    )

    root = Path(repo_root).resolve()
    if action == "validate":
        issues = validate_datasheet_dir(root / "datasheets" / part, verify_sha256=not skip_sha256)
        return {"part": part, "ok": len(issues) == 0, "issue_count": len(issues), "issues": issues}
    ds = load_datasheet(part, repo_root=root)
    if action == "info":
        return datasheet_summary(ds)
    if action == "pins":
        pins = find_pins(ds, query=query, domain=domain, io_type=io_type)
        return {"part": part, "pins": [p.model_dump(mode="json") for p in pins]}
    if action == "specs":
        return {"part": part, "specs": find_specs(ds, query=query, category=category, symbol=symbol)}
    if action == "equations":
        if equation_id is not None:
            eq = get_equation(ds, equation_id)
            matched = [eq] if eq is not None else []
        else:
            matched = find_equations(ds, query=query, section=section)
        return {"part": part, "equations": [e.model_dump(mode="json") for e in matched]}
    if action == "search":
        if not query:
            raise ValueError("search action requires non-empty query")
        return {"part": part, **search_datasheet(ds, query, limit=limit)}
    raise ValueError("unknown datasheet action: " + action)


def ingest_datasheet(
    pdf_path: Path,
    part_id: str,
    repo_root: Path,
    manufacturer: str = "Unknown",
    revision: str = "A",
    part_number: str | None = None,
    out_root: Path | None = None,
    prefer_pcb_scan: bool = True,
) -> dict[str, Any]:
    from powersim.datasheets.ingest import ingest_datasheet_pdf

    return ingest_datasheet_pdf(
        pdf_path=pdf_path,
        part_id=part_id,
        repo_root=Path(repo_root).resolve(),
        manufacturer=manufacturer,
        revision=revision,
        part_number=part_number,
        out_root=out_root,
        prefer_pcb_scan=prefer_pcb_scan,
    )
