from __future__ import annotations

import copy
import json
import tomllib
from pathlib import Path
from typing import Any


def load_toml(path: str | Path) -> dict[str, Any]:
    with open(path, "rb") as handle:
        return tomllib.load(handle)


def write_json(path: str | Path, data: Any) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")


def merge_dicts(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge_dicts(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _substitute_value(value: Any, variables: dict[str, Any]) -> Any:
    if isinstance(value, str):
        if len(value) >= 3 and value.startswith("{") and value.endswith("}"):
            key = value[1:-1]
            if key in variables:
                return copy.deepcopy(variables[key])
        rendered = value
        for key, replacement in variables.items():
            token = "{" + key + "}"
            if token in rendered:
                rendered = rendered.replace(token, str(replacement))
        return rendered
    if isinstance(value, list):
        return [_substitute_value(item, variables) for item in value]
    if isinstance(value, dict):
        return {k: _substitute_value(v, variables) for k, v in value.items()}
    return copy.deepcopy(value)


def _preset_items(presets: dict[str, Any], name: str, kind: str) -> list[dict[str, Any]]:
    if name not in presets:
        raise KeyError("unknown " + kind + " preset: " + name)
    entry = presets[name]
    if isinstance(entry, list):
        return entry
    if isinstance(entry, dict) and isinstance(entry.get("items"), list):
        return entry["items"]
    raise ValueError("invalid " + kind + " preset format: " + name)


def expand_experiment(experiment: dict[str, Any]) -> dict[str, Any]:
    expanded = copy.deepcopy(experiment)
    metric_presets = expanded.get("metric_presets", {})
    check_presets = expanded.get("check_presets", {})
    scenarios = []
    for scenario in expanded.get("scenarios", []):
        item = copy.deepcopy(scenario)
        variables = item.get("preset_vars", {})
        metrics: list[dict[str, Any]] = []
        for preset_name in item.get("metric_presets", []):
            for template in _preset_items(metric_presets, preset_name, "metric"):
                metrics.append(_substitute_value(template, variables))
        metrics.extend(item.get("metrics", []))
        checks: list[dict[str, Any]] = []
        for preset_name in item.get("check_presets", []):
            for template in _preset_items(check_presets, preset_name, "check"):
                checks.append(_substitute_value(template, variables))
        checks.extend(item.get("checks", []))
        item["metrics"] = metrics
        item["checks"] = checks
        scenarios.append(item)
    expanded["scenarios"] = scenarios
    return expanded
