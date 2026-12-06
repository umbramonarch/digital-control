from __future__ import annotations

import csv
import itertools
import math
import platform
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from powersim.backends.simba import SimbaBackend
from powersim.engine.runner import (
    make_run_dir_name,
    resolve_cache_dir,
    run_tasks,
    write_json,
)
from powersim.plugins.contracts import CompileFn
from powersim.schema.loader import deep_merge
from powersim.schema.models import CostTermSpec, ParameterSweepSpec, ProjectBundle, ScenarioSpec

_PASS_STATUSES: frozenset[str] = frozenset({"OK", "Finished"})


def nested_patch(path: str, value: Any) -> dict[str, Any]:
    parts = path.split(".")
    result: dict[str, Any] = {}
    node = result
    for part in parts[:-1]:
        node[part] = {}
        node = node[part]
    node[parts[-1]] = value
    return result


def candidate_grid(parameters: Sequence[ParameterSweepSpec]) -> list[dict[str, Any]]:
    paths = [item.path for item in parameters]
    values = [item.values for item in parameters]
    candidates: list[dict[str, Any]] = []
    for combination in itertools.product(*values):
        patch: dict[str, Any] = {}
        values_map: dict[str, float] = {}
        for path, value in zip(paths, combination):
            patch = deep_merge(patch, nested_patch(path, float(value)))
            values_map[path] = float(value)
        candidates.append({"patch": patch, "values": values_map})
    return candidates


def term_cost(term: CostTermSpec, metrics: dict[str, float]) -> float:
    actual = metrics.get(term.metric)
    if actual is None or not math.isfinite(actual):
        return float(term.missing_cost)
    target = float(term.target)
    if term.scale is not None:
        scale = float(term.scale)
    else:
        scale = abs(target) if target != 0.0 else 1.0
    return float(term.weight) * (abs((actual - target) / scale) ** float(term.power))


def scenario_cost(scenario: ScenarioSpec, result: dict[str, Any], failed_cost: float) -> float:
    if result["execution"].get("status") not in _PASS_STATUSES:
        return failed_cost
    return sum(term_cost(term, result["metrics"]) for term in scenario.cost_terms)


def run_optimization_suite(
    bundle: ProjectBundle,
    suite_id: str,
    compile_fn: CompileFn,
    use_cache: bool = True,
    artifact_root: Path = Path("artifacts"),
) -> dict[str, Any]:
    if suite_id not in bundle.suites:
        raise KeyError("unknown suite " + suite_id)
    suite = bundle.suites[suite_id]
    if suite.optimization is None:
        raise ValueError("suite " + suite_id + " has no optimization specification")

    root = Path(artifact_root) / make_run_dir_name(bundle.name, suite_id)
    root.mkdir(parents=True, exist_ok=True)
    cache_dir = resolve_cache_dir(bundle.root, artifact_root)
    backend = SimbaBackend(bundle.catalog, cache_dir=cache_dir)

    candidates = candidate_grid(suite.optimization.parameters)
    failed_cost = float(suite.optimization.failed_cost)
    manifest = {
        "project": bundle.name,
        "suite_id": suite_id,
        "suite": suite.model_dump(mode="json"),
        "spec": bundle.spec.model_dump(mode="json"),
        "candidate_count": len(candidates),
        "python": sys.version,
        "platform": platform.platform(),
        "license": backend.license_status(),
    }
    write_json(root / "manifest.json", manifest)

    tasks: list[dict[str, Any]] = []
    for candidate_index, candidate in enumerate(candidates):
        for scenario in suite.scenarios:
            signal_keys = scenario.signal_keys if scenario.signal_keys is not None else suite.signal_keys
            tasks.append(
                {
                    "spec": bundle.spec,
                    "stage": suite.stage,
                    "scenario": scenario,
                    "project_root": str(bundle.root),
                    "layout": bundle.catalog.layout,
                    "suite_overrides": suite.system_overrides,
                    "candidate_patch": candidate["patch"],
                    "signal_keys": signal_keys,
                    "run_dir": str(root / "candidates" / str(candidate_index) / "runs" / scenario.id),
                    "artifact_max_points": suite.artifact_max_points,
                    "use_cache": use_cache,
                    "export_svg": False,
                    "export_jsimba": False,
                }
            )

    raw_results = run_tasks(
        tasks,
        bundle.catalog,
        cache_dir,
        compile_fn,
        max_workers=suite.max_workers,
        backend=backend,
    )

    rows: list[dict[str, Any]] = []
    index = 0
    for candidate_index, candidate in enumerate(candidates):
        total = 0.0
        scenario_costs: dict[str, float] = {}
        for scenario in suite.scenarios:
            result = raw_results[index]
            cost = scenario_cost(scenario, result, failed_cost)
            scenario_costs[scenario.id] = cost
            total += cost
            index += 1
        rows.append(
            {
                "candidate_index": candidate_index,
                "total_cost": total,
                "scenario_costs": scenario_costs,
                "parameters": candidate["values"],
            }
        )
    rows.sort(key=lambda item: item["total_cost"])
    best = rows[0] if rows else None
    write_json(root / "optimization_results.json", rows)

    if best is not None:
        csv_path = root / "optimization_results.csv"
        parameter_names = list(best["parameters"])
        fieldnames = ["candidate_index", "total_cost"] + parameter_names + list(best["scenario_costs"])
        with open(csv_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                flat: dict[str, Any] = {"candidate_index": row["candidate_index"], "total_cost": row["total_cost"]}
                flat.update(row["parameters"])
                flat.update(row["scenario_costs"])
                writer.writerow(flat)

    summary = {
        "project": bundle.name,
        "suite": suite_id,
        "artifact_root": str(root),
        "best": best,
        "candidate_count": len(rows),
        "license": backend.license_status(),
    }
    write_json(root / "optimization_summary.json", summary)
    return summary
