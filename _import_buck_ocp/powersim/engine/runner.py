from __future__ import annotations

import csv
import json
import os
import platform
import sys
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from powersim.engine.metrics import evaluate_checks, extract_metrics, verdict_from_checks
from powersim.engine.simba_runner import SimbaBackend
from powersim.ir.builder import CircuitBlueprint
from powersim.schema.loader import apply_overrides
from powersim.schema.models import DeviceCatalogSpec, LayoutSpec, ProjectBundle, ProjectSpec, ScenarioSpec, StageSpec

CompileFn = Callable[[ProjectSpec, StageSpec, ScenarioSpec, Path, LayoutSpec | None], CircuitBlueprint]

_WORKER_BACKEND: SimbaBackend | None = None
_WORKER_COMPILE_FN: CompileFn | None = None


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / (f".{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp_path, path)


def write_aggregate_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    fields = sorted({key for row in rows for key in row})
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def make_run_dir_name(bundle_name: str, suite_id: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}_{bundle_name}_{suite_id}"


def resolve_cache_dir(bundle_root: Path, artifact_root: Path) -> Path:
    if bundle_root.parent.name == "projects":
        return bundle_root.parent.parent / "scratch" / "simba_cache"
    return artifact_root.resolve().parent / "scratch" / "simba_cache"


def _init_worker(catalog: DeviceCatalogSpec, cache_dir: Path, compile_fn: CompileFn) -> None:
    global _WORKER_BACKEND, _WORKER_COMPILE_FN
    _WORKER_BACKEND = SimbaBackend(catalog, cache_dir=cache_dir)
    _WORKER_COMPILE_FN = compile_fn


def _filter_blueprint_signals(
    blueprint: CircuitBlueprint,
    signal_keys: tuple[str, ...] | None,
) -> CircuitBlueprint:
    if signal_keys is None:
        return blueprint
    wanted = set(signal_keys)
    available = {binding.key for binding in blueprint.signals}
    unknown = sorted(wanted - available)
    if unknown:
        raise ValueError("unknown signal_keys: " + ",".join(unknown))
    return replace(
        blueprint,
        signals=tuple(binding for binding in blueprint.signals if binding.key in wanted),
    )


def execute_scenario_task(
    task: dict[str, Any],
    backend: SimbaBackend | None = None,
    compile_fn: CompileFn | None = None,
) -> dict[str, Any]:
    active_backend = backend if backend is not None else _WORKER_BACKEND
    active_compile = compile_fn if compile_fn is not None else _WORKER_COMPILE_FN
    if active_backend is None or active_compile is None:
        raise RuntimeError("worker backend and compile_fn must be initialized")

    base_spec: ProjectSpec = task["spec"]
    stage: StageSpec = task["stage"]
    scenario: ScenarioSpec = task["scenario"]
    project_root: Path = Path(task["project_root"])
    layout: LayoutSpec | None = task["layout"]
    suite_overrides: dict[str, Any] = task["suite_overrides"]
    candidate_patch: dict[str, Any] = task.get("candidate_patch", {})
    signal_keys: tuple[str, ...] | None = task.get("signal_keys")
    run_dir = Path(task["run_dir"])
    artifact_max_points: int | None = task.get("artifact_max_points")
    use_cache: bool = bool(task.get("use_cache", True))
    export_svg: bool = bool(task.get("export_svg", True))
    export_jsimba: bool = bool(task.get("export_jsimba", False))

    resolved_spec = apply_overrides(base_spec, suite_overrides, candidate_patch, scenario.system_overrides)
    blueprint = active_compile(resolved_spec, stage, scenario, project_root, layout)
    blueprint = _filter_blueprint_signals(blueprint, signal_keys)

    raw = active_backend.run(
        blueprint,
        run_dir,
        artifact_max_points=artifact_max_points,
        use_cache=use_cache,
        export_svg=export_svg,
        export_jsimba=export_jsimba,
    )
    if raw["signals"]:
        metrics = extract_metrics(scenario.metrics, raw["signals"])
        checks = evaluate_checks(scenario.checks, metrics)
        verdict = verdict_from_checks(checks)
    else:
        metrics = {}
        checks = []
        verdict = "error"
    result = {
        "scenario": scenario.id,
        "verdict": verdict,
        "execution": raw["execution"],
        "metrics": metrics,
        "checks": checks,
        "metadata": blueprint.metadata,
    }
    write_json(run_dir / "metrics.json", metrics)
    write_json(run_dir / "checks.json", checks)
    write_json(run_dir / "verdict.json", result)
    return result


def _run_worker_task(task: dict[str, Any]) -> dict[str, Any]:
    return execute_scenario_task(task)


def run_tasks(
    tasks: list[dict[str, Any]],
    catalog: DeviceCatalogSpec,
    cache_dir: Path,
    compile_fn: CompileFn,
    max_workers: int,
    backend: SimbaBackend | None = None,
) -> list[dict[str, Any]]:
    workers = min(int(max_workers), len(tasks))
    if workers > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=_init_worker,
            initargs=(catalog, cache_dir, compile_fn),
        ) as pool:
            return list(pool.map(_run_worker_task, tasks))
    active_backend = backend if backend is not None else SimbaBackend(catalog, cache_dir=cache_dir)
    return [execute_scenario_task(task, backend=active_backend, compile_fn=compile_fn) for task in tasks]


def _result_row(result: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {
        "scenario": result["scenario"],
        "verdict": result["verdict"],
        "status": result["execution"].get("status"),
        "wall_time_s": result["execution"].get("wall_time_s"),
        "cached": result["execution"].get("cached", False),
    }
    row.update(result["metrics"])
    return row


def run_suite(
    bundle: ProjectBundle,
    suite_id: str,
    compile_fn: CompileFn,
    scenario_filter: str | None = None,
    use_cache: bool = True,
    export_jsimba_override: bool | None = None,
    artifact_root: Path = Path("artifacts"),
) -> dict[str, Any]:
    if suite_id not in bundle.suites:
        raise KeyError("unknown suite " + suite_id)
    suite = bundle.suites[suite_id]
    scenarios = list(suite.scenarios)
    if scenario_filter is not None:
        scenarios = [item for item in scenarios if item.id == scenario_filter]
        if not scenarios:
            raise KeyError("unknown scenario " + scenario_filter + " in suite " + suite_id)

    root = Path(artifact_root) / make_run_dir_name(bundle.name, suite_id)
    root.mkdir(parents=True, exist_ok=True)
    cache_dir = resolve_cache_dir(bundle.root, artifact_root)
    backend = SimbaBackend(bundle.catalog, cache_dir=cache_dir)
    manifest = {
        "project": bundle.name,
        "suite_id": suite_id,
        "suite": suite.model_dump(mode="json"),
        "spec": bundle.spec.model_dump(mode="json"),
        "python": sys.version,
        "platform": platform.platform(),
        "license": backend.license_status(),
    }
    write_json(root / "manifest.json", manifest)

    export_jsimba = bool(suite.export_jsimba if export_jsimba_override is None else export_jsimba_override)
    tasks = []
    for scenario in scenarios:
        signal_keys = scenario.signal_keys if scenario.signal_keys is not None else suite.signal_keys
        tasks.append(
            {
                "spec": bundle.spec,
                "stage": suite.stage,
                "scenario": scenario,
                "project_root": str(bundle.root),
                "layout": bundle.catalog.layout,
                "suite_overrides": suite.system_overrides,
                "signal_keys": signal_keys,
                "run_dir": str(root / "runs" / scenario.id),
                "artifact_max_points": suite.artifact_max_points,
                "use_cache": use_cache,
                "export_svg": bool(suite.export_svg),
                "export_jsimba": export_jsimba,
            }
        )

    results = run_tasks(
        tasks,
        bundle.catalog,
        cache_dir,
        compile_fn,
        max_workers=suite.max_workers,
        backend=backend,
    )
    rows = [_result_row(item) for item in results]
    write_json(root / "aggregate" / "results.json", results)
    write_aggregate_csv(root / "aggregate" / "summary.csv", rows)
    if any(item["verdict"] == "error" for item in results):
        overall = "error"
    elif results and all(item["verdict"] == "pass" for item in results):
        overall = "pass"
    else:
        overall = "fail"
    summary = {
        "project": bundle.name,
        "suite": suite_id,
        "artifact_root": str(root),
        "overall": overall,
        "results": results,
    }
    write_json(root / "aggregate" / "verdict.json", summary)
    return summary
