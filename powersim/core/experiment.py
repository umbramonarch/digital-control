from __future__ import annotations

import csv
import importlib
import platform
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from powersim.backends.simba_backend import SimbaBackend
from powersim.core.analysis import evaluate_checks, extract_metrics, verdict_from_checks
from powersim.core.spec import expand_experiment, load_toml, merge_dicts, write_json


def load_plugin(reference: str) -> Any:
    module_name, factory_name = reference.split(":", 1)
    module = importlib.import_module(module_name)
    factory = getattr(module, factory_name)
    return factory()


def experiment_id(experiment: dict[str, Any]) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return stamp + "_" + experiment["id"]


def write_aggregate(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    fields = sorted({key for row in rows for key in row})
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run_scenario_task(task: dict[str, Any]) -> dict[str, Any]:
    experiment = task["experiment"]
    system = task["system"]
    scenario = task["scenario"]
    root = Path(task["root"])
    system_plugin = load_plugin(system["plugin"])
    backend = SimbaBackend(experiment["backend_catalog"])
    resolved_system = merge_dicts(system, experiment.get("system_overrides", {}))
    resolved_system = merge_dicts(resolved_system, scenario.get("system_overrides", {}))
    blueprint = system_plugin.compile(resolved_system, experiment["stage"], scenario)
    signal_keys = scenario.get("signal_keys", experiment.get("signal_keys"))
    if signal_keys is not None:
        wanted = set(signal_keys)
        available = {binding.key for binding in blueprint.signals}
        unknown = sorted(wanted - available)
        if unknown:
            raise ValueError("unknown signal_keys: " + ",".join(unknown))
        blueprint = replace(blueprint, signals=tuple(binding for binding in blueprint.signals if binding.key in wanted))
    run_dir = root / "runs" / scenario["id"]
    export_svg = bool(scenario.get("export_svg", experiment.get("export_svg", True)))
    export_jsimba = bool(scenario.get("export_jsimba", experiment.get("export_jsimba", True)))
    raw = backend.run(blueprint, run_dir, experiment.get("artifact_max_points"), export_svg=export_svg, export_jsimba=export_jsimba)
    if raw["signals"]:
        metrics = extract_metrics(scenario.get("metrics", []), raw["signals"])
        checks = evaluate_checks(scenario.get("checks", []), metrics)
        verdict = verdict_from_checks(checks)
    else:
        metrics = {}
        checks = []
        verdict = "error"
    result = {
        "scenario": scenario["id"],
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


def result_row(result: dict[str, Any]) -> dict[str, Any]:
    row = {
        "scenario": result["scenario"],
        "verdict": result["verdict"],
        "status": result["execution"].get("status"),
        "wall_time_s": result["execution"].get("wall_time_s"),
    }
    row.update(result["metrics"])
    return row


def run_experiment(config_path: str | Path) -> dict[str, Any]:
    experiment = expand_experiment(load_toml(config_path))
    system = load_toml(experiment["system_config"])
    backend = SimbaBackend(experiment["backend_catalog"])
    root = Path(experiment.get("artifact_root", "artifacts")) / experiment_id(experiment)
    root.mkdir(parents=True, exist_ok=True)
    manifest = {
        "experiment": experiment,
        "system": system,
        "system_config": experiment["system_config"],
        "backend_catalog": experiment["backend_catalog"],
        "python": sys.version,
        "platform": platform.platform(),
        "license": backend.license_status(),
    }
    write_json(root / "manifest.json", manifest)
    tasks = [
        {
            "experiment": experiment,
            "system": system,
            "scenario": scenario,
            "root": str(root),
        }
        for scenario in experiment["scenarios"]
    ]
    workers = int(experiment.get("max_workers", 1))
    if workers > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(run_scenario_task, tasks))
    else:
        results = [run_scenario_task(task) for task in tasks]
    rows = [result_row(result) for result in results]
    write_json(root / "aggregate" / "results.json", results)
    write_aggregate(root / "aggregate" / "summary.csv", rows)
    overall = "pass" if results and all(item["verdict"] == "pass" for item in results) else "fail"
    if any(item["verdict"] == "error" for item in results):
        overall = "error"
    summary = {"experiment": experiment["id"], "artifact_root": str(root), "overall": overall, "results": results}
    write_json(root / "aggregate" / "verdict.json", summary)
    return summary
