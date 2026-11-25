from __future__ import annotations

import csv
import importlib
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from powersim.backends.simba_backend import SimbaBackend
from powersim.core.analysis import evaluate_checks, extract_metrics, verdict_from_checks
from powersim.core.spec import load_toml, write_json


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
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run_experiment(config_path: str | Path) -> dict[str, Any]:
    experiment_path = Path(config_path)
    experiment = load_toml(experiment_path)
    system = load_toml(experiment["system_config"])
    system_plugin = load_plugin(system["plugin"])
    backend = SimbaBackend(experiment["backend_catalog"])
    root = Path(experiment.get("artifact_root", "artifacts")) / experiment_id(experiment)
    root.mkdir(parents=True, exist_ok=True)
    manifest = {
        "experiment": experiment,
        "system_config": experiment["system_config"],
        "backend_catalog": experiment["backend_catalog"],
        "python": sys.version,
        "platform": platform.platform(),
        "license": backend.license_status(),
    }
    write_json(root / "manifest.json", manifest)
    rows = []
    results = []
    for scenario in experiment["scenarios"]:
        blueprint = system_plugin.compile(system, experiment["stage"], scenario)
        run_dir = root / "runs" / scenario["id"]
        raw = backend.run(blueprint, run_dir)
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
        results.append(result)
        row = {
            "scenario": scenario["id"],
            "verdict": verdict,
            "status": raw["execution"].get("status"),
            "wall_time_s": raw["execution"].get("wall_time_s"),
        }
        row.update(metrics)
        rows.append(row)
    write_json(root / "aggregate" / "results.json", results)
    write_aggregate(root / "aggregate" / "summary.csv", rows)
    overall = "pass" if results and all(item["verdict"] == "pass" for item in results) else "fail"
    if any(item["verdict"] == "error" for item in results):
        overall = "error"
    summary = {"experiment": experiment["id"], "artifact_root": str(root), "overall": overall, "results": results}
    write_json(root / "aggregate" / "verdict.json", summary)
    return summary
