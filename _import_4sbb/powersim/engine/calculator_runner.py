from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from powersim.datasheets.loader import DatasheetPackage, load_datasheet
from powersim.engine.runner import write_json
from powersim.schema.models import ProjectBundle, ProjectSpec

CalculateFn = Callable[[ProjectSpec, DatasheetPackage | None, str | None], dict[str, Any]]


def run_calculator(
    bundle: ProjectBundle,
    calculate_fn: CalculateFn,
    repo_root: Path,
    plugin_name: str | None = None,
    out_path: Path | None = None,
) -> dict[str, Any]:
    resolved_plugin = plugin_name if plugin_name is not None else bundle.spec.calculator_plugin
    if not resolved_plugin:
        raise ValueError("no calculator_plugin configured in spec and no --plugin override provided")
    datasheet: DatasheetPackage | None = None
    datasheet_loaded = False
    if bundle.spec.datasheet_id:
        ds_dir = Path(repo_root).resolve() / "datasheets" / bundle.spec.datasheet_id
        if (ds_dir / "manifest.json").is_file():
            datasheet = load_datasheet(ds_dir)
            datasheet_loaded = True
    payload = calculate_fn(bundle.spec, datasheet, resolved_plugin)
    result = dict(payload)
    result.setdefault("calculator", resolved_plugin)
    result.setdefault("project_id", bundle.spec.id)
    result.setdefault("datasheet_id", bundle.spec.datasheet_id)
    result["datasheet_loaded"] = datasheet_loaded
    if out_path is not None:
        write_json(Path(out_path).resolve(), result)
    return result
