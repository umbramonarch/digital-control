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


def _build_tasks_for_candidate(
    bundle: ProjectBundle,
    suite: Any,
    candidate_patch: dict[str, Any],
    candidate_dir: Path,
    use_cache: bool,
) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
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
                "candidate_patch": candidate_patch,
                "signal_keys": signal_keys,
                "run_dir": str(candidate_dir / "runs" / scenario.id),
                "artifact_max_points": suite.artifact_max_points,
                "use_cache": use_cache,
                "export_svg": False,
                "export_jsimba": False,
            }
        )
    return tasks


def _run_optuna_optimization(
    bundle: ProjectBundle,
    suite_id: str,
    suite: Any,
    root: Path,
    cache_dir: Path,
    backend: SimbaBackend,
    compile_fn: CompileFn,
    use_cache: bool,
    n_trials: int,
    seed: int,
) -> dict[str, Any]:
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    failed_cost = float(suite.optimization.failed_cost)
    rows: list[dict[str, Any]] = []

    def _objective(trial: optuna.Trial) -> float:
        patch: dict[str, Any] = {}
        values_map: dict[str, float] = {}
        for param in suite.optimization.parameters:
            if param.values:
                val = float(trial.suggest_categorical(param.path, [float(v) for v in param.values]))
            else:
                val = float(
                    trial.suggest_float(
                        param.path,
                        float(param.low),
                        float(param.high),
                        log=bool(param.log),
                        step=float(param.step) if param.step is not None else None,
                    )
                )
            patch = deep_merge(patch, nested_patch(param.path, val))
            values_map[param.path] = val

        c_idx = int(trial.number)
        tasks = _build_tasks_for_candidate(bundle, suite, patch, root / "candidates" / str(c_idx), use_cache)
        raw_results = run_tasks(
            tasks,
            bundle.catalog,
            cache_dir,
            compile_fn,
            max_workers=suite.max_workers,
            backend=backend,
        )
        total = 0.0
        scenario_costs: dict[str, float] = {}
        for scenario, result in zip(suite.scenarios, raw_results):
            cost = scenario_cost(scenario, result, failed_cost)
            scenario_costs[scenario.id] = cost
            total += cost
        rows.append(
            {
                "candidate_index": c_idx,
                "total_cost": total,
                "scenario_costs": scenario_costs,
                "parameters": values_map,
            }
        )
        return total

    sampler = optuna.samplers.TPESampler(seed=int(seed))
    study = optuna.create_study(direction="minimize", sampler=sampler)
    study.optimize(_objective, n_trials=int(n_trials))

    rows_sorted = sorted(rows, key=lambda item: item["total_cost"])
    best = rows_sorted[0] if rows_sorted else None
    write_json(root / "optuna_history.json", rows)
    write_json(root / "optimization_results.json", rows_sorted)
    if best is not None:
        csv_path = root / "trials.csv"
        parameter_names = list(best["parameters"])
        fieldnames = ["candidate_index", "total_cost"] + parameter_names + list(best["scenario_costs"])
        with open(csv_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows_sorted:
                flat: dict[str, Any] = {"candidate_index": row["candidate_index"], "total_cost": row["total_cost"]}
                flat.update(row["parameters"])
                flat.update(row["scenario_costs"])
                writer.writerow(flat)

    summary = {
        "project": bundle.name,
        "suite": suite_id,
        "strategy": "optuna",
        "seed": int(seed),
        "n_trials": int(n_trials),
        "artifact_root": str(root),
        "best": best,
        "candidate_count": len(rows_sorted),
        "ok": best is not None,
        "license": backend.license_status(),
    }
    write_json(root / "optimization_summary.json", summary)
    return summary


def run_optimization_suite(
    bundle: ProjectBundle,
    suite_id: str,
    compile_fn: CompileFn,
    use_cache: bool = True,
    artifact_root: Path = Path("artifacts"),
    strategy_override: str | None = None,
    n_trials_override: int | None = None,
    seed_override: int | None = None,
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

    strategy = strategy_override if strategy_override is not None else suite.optimization.strategy
    seed = seed_override if seed_override is not None else suite.optimization.seed

    if strategy == "optuna":
        default_trials = suite.optimization.n_trials if suite.optimization.n_trials is not None else 20
        n_trials = int(n_trials_override) if n_trials_override is not None else int(default_trials)
        manifest = {
            "project": bundle.name,
            "suite_id": suite_id,
            "strategy": "optuna",
            "n_trials": n_trials,
            "seed": int(seed),
            "suite": suite.model_dump(mode="json"),
            "spec": bundle.spec.model_dump(mode="json"),
            "python": sys.version,
            "platform": platform.platform(),
            "license": backend.license_status(),
        }
        write_json(root / "manifest.json", manifest)
        return _run_optuna_optimization(
            bundle,
            suite_id,
            suite,
            root,
            cache_dir,
            backend,
            compile_fn,
            use_cache,
            n_trials,
            int(seed),
        )

    candidates = candidate_grid(suite.optimization.parameters)
    failed_cost = float(suite.optimization.failed_cost)
    manifest = {
        "project": bundle.name,
        "suite_id": suite_id,
        "strategy": "grid",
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
        tasks.extend(
            _build_tasks_for_candidate(
                bundle,
                suite,
                candidate["patch"],
                root / "candidates" / str(candidate_index),
                use_cache,
            )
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
        "strategy": "grid",
        "artifact_root": str(root),
        "best": best,
        "candidate_count": len(rows),
        "ok": best is not None,
        "license": backend.license_status(),
    }
    write_json(root / "optimization_summary.json", summary)
    return summary
