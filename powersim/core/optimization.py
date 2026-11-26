from __future__ import annotations

import csv
import itertools
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from powersim.backends.simba_backend import SimbaBackend
from powersim.core.experiment import experiment_id, run_scenario_task
from powersim.core.spec import load_toml, write_json


def nested_patch(path: str, value: Any) -> dict[str, Any]:
    parts = path.split(".")
    result: dict[str, Any] = {}
    node = result
    for part in parts[:-1]:
        node[part] = {}
        node = node[part]
    node[parts[-1]] = value
    return result


def merge_patch(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge_patch(result[key], value)
        else:
            result[key] = value
    return result


def candidate_grid(parameters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    paths = [item["path"] for item in parameters]
    values = [item["values"] for item in parameters]
    candidates = []
    for combination in itertools.product(*values):
        patch: dict[str, Any] = {}
        values_map = {}
        for path, value in zip(paths, combination):
            patch = merge_patch(patch, nested_patch(path, value))
            values_map[path] = value
        candidates.append({"patch": patch, "values": values_map})
    return candidates


def term_cost(term: dict[str, Any], metrics: dict[str, float]) -> float:
    actual = metrics.get(term["metric"])
    if actual is None or not math.isfinite(actual):
        return float(term["missing_cost"])
    target = float(term.get("target", 0.0))
    scale = float(term.get("scale", abs(target) if target else 1.0))
    power = float(term.get("power", 2.0))
    weight = float(term.get("weight", 1.0))
    return weight * abs((actual - target) / scale) ** power


def scenario_cost(scenario: dict[str, Any], result: dict[str, Any], failed_cost: float) -> float:
    if result["execution"].get("status") not in {"OK", "Finished"}:
        return failed_cost
    return sum(term_cost(term, result["metrics"]) for term in scenario.get("cost_terms", []))


def run_optimization(config_path: str | Path) -> dict[str, Any]:
    experiment = load_toml(config_path)
    system = load_toml(experiment["system_config"])
    backend = SimbaBackend(experiment["backend_catalog"])
    optimization = experiment["optimization"]
    root = Path(experiment.get("artifact_root", "artifacts")) / experiment_id(experiment)
    root.mkdir(parents=True, exist_ok=True)
    candidates = candidate_grid(optimization["parameters"])
    failed_cost = float(optimization["failed_cost"])
    workers = int(experiment.get("max_workers", 1))
    tasks = []
    for candidate_index, candidate in enumerate(candidates):
        for scenario in experiment["scenarios"]:
            candidate_experiment = dict(experiment)
            candidate_experiment["system_overrides"] = merge_patch(experiment.get("system_overrides", {}), candidate["patch"])
            tasks.append({
                "experiment": candidate_experiment,
                "system": system,
                "scenario": scenario,
                "root": str(root / "candidates" / str(candidate_index)),
                "candidate_index": candidate_index,
            })
    if workers > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            raw_results = list(pool.map(run_scenario_task, tasks))
    else:
        raw_results = [run_scenario_task(task) for task in tasks]
    rows = []
    index = 0
    for candidate_index, candidate in enumerate(candidates):
        total = 0.0
        scenario_costs = {}
        for scenario in experiment["scenarios"]:
            result = raw_results[index]
            cost = scenario_cost(scenario, result, failed_cost)
            scenario_costs[scenario["id"]] = cost
            total += cost
            index += 1
        row = {
            "candidate_index": candidate_index,
            "total_cost": total,
            "scenario_costs": scenario_costs,
            "parameters": candidate["values"],
        }
        rows.append(row)
    rows.sort(key=lambda item: item["total_cost"])
    best = rows[0]
    write_json(root / "optimization_results.json", rows)
    csv_path = root / "optimization_results.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        parameter_names = list(best["parameters"])
        fieldnames = ["candidate_index", "total_cost"] + parameter_names + list(best["scenario_costs"])
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            flat = {"candidate_index": row["candidate_index"], "total_cost": row["total_cost"]}
            flat.update(row["parameters"])
            flat.update(row["scenario_costs"])
            writer.writerow(flat)
    summary = {
        "artifact_root": str(root),
        "experiment": experiment,
        "system": system,
        "best": best,
        "license": backend.license_status(),
    }
    write_json(root / "optimization_summary.json", summary)
    return summary
