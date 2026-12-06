from __future__ import annotations

import ast
import copy
import json
from pathlib import Path
from typing import Any

import starlark

from powersim.plugins.registry import get_topology_schema
from powersim.schema.models import (
    DeviceCatalogSpec,
    ProjectBundle,
    ProjectSpec,
    SuiteSpec,
)


def _collect_top_level_names(source: str) -> list[str]:
    tree = ast.parse(source)
    names: list[str] = []

    def _visit_target(target: ast.AST) -> None:
        if isinstance(target, ast.Name) and not target.id.startswith("_"):
            if target.id not in names:
                names.append(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                _visit_target(elt)

    def _visit_stmts(stmts: list[ast.stmt]) -> None:
        for stmt in stmts:
            if isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    _visit_target(target)
            elif isinstance(stmt, ast.AnnAssign):
                _visit_target(stmt.target)
            elif isinstance(stmt, ast.AugAssign):
                _visit_target(stmt.target)
            elif isinstance(stmt, ast.If):
                _visit_stmts(stmt.body)
                _visit_stmts(stmt.orelse)
            elif isinstance(stmt, ast.For):
                _visit_target(stmt.target)
                _visit_stmts(stmt.body)
                _visit_stmts(stmt.orelse)

    _visit_stmts(tree.body)
    return names


def _nested_patch(path: str, value: Any) -> dict[str, Any]:
    parts = path.split(".")
    result: dict[str, Any] = {}
    node = result
    for part in parts[:-1]:
        node[part] = {}
        node = node[part]
    node[parts[-1]] = value
    return result


def eval_starlark_file(path: Path, allowed_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    allowed_root = allowed_dir.resolve()
    entry_path = path.resolve()
    if not entry_path.is_relative_to(allowed_root):
        raise ValueError("starlark file outside allowed directory: " + str(entry_path))
    if not entry_path.is_file():
        raise FileNotFoundError("starlark file not found: " + str(entry_path))

    dialect = starlark.Dialect.extended()
    globals_obj = starlark.Globals.extended_by([
        starlark.LibraryExtension.Json,
        starlark.LibraryExtension.StructType,
        starlark.LibraryExtension.RecordType,
        starlark.LibraryExtension.EnumType,
    ])
    options = starlark.EvalOptions(max_callstack_size=64)
    frozen_cache: dict[Path, starlark.FrozenModule] = {}
    active_stack: set[Path] = set()
    lints: list[dict[str, Any]] = []

    def _eval_path(target_path: Path) -> tuple[starlark.Module, str]:
        resolved = target_path.resolve()
        if not resolved.is_relative_to(allowed_root):
            raise ValueError("starlark load escapes allowed directory: " + str(resolved))
        if not resolved.is_file():
            raise FileNotFoundError("starlark file not found: " + str(resolved))
        if resolved in active_stack:
            raise ValueError("circular starlark load detected: " + str(resolved))
        active_stack.add(resolved)
        try:
            source = resolved.read_text(encoding="utf-8")
            ast_mod = starlark.parse(str(resolved), source, dialect)
            for item in ast_mod.lint():
                severity = str(item.severity)
                if severity == "Disabled":
                    continue
                loc = item.resolved_location
                lints.append({
                    "short_name": str(item.short_name),
                    "severity": severity,
                    "problem": str(item.problem),
                    "file": str(loc.file),
                    "line": int(loc.span.begin.line),
                    "column": int(loc.span.begin.column),
                })

            def _load_file(module_name: str) -> starlark.FrozenModule:
                dep_path = (resolved.parent / module_name).resolve()
                if not dep_path.is_relative_to(allowed_root):
                    raise ValueError("load path escapes allowed directory: " + module_name)
                if dep_path in frozen_cache:
                    return frozen_cache[dep_path]
                dep_mod, _ = _eval_path(dep_path)
                frozen_dep = dep_mod.freeze()
                frozen_cache[dep_path] = frozen_dep
                return frozen_dep

            module = starlark.Module()
            file_loader = starlark.FileLoader(_load_file)
            starlark.eval_with(options, module, ast_mod, globals_obj, file_loader)
            return module, source
        finally:
            active_stack.remove(resolved)

    top_module, top_source = _eval_path(entry_path)
    exports: dict[str, Any] = {}
    for name in _collect_top_level_names(top_source):
        try:
            exports[name] = top_module[name]
        except starlark.StarlarkError:
            continue
    return exports, lints


def deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def apply_overrides(spec: ProjectSpec, *overrides: dict[str, Any]) -> ProjectSpec:
    merged = spec.model_dump(mode="python")
    for overlay in overrides:
        if overlay:
            merged = deep_merge(merged, overlay)
    return ProjectSpec.model_validate(merged)


def load_catalog(catalog_star_path: Path) -> DeviceCatalogSpec:
    resolved = catalog_star_path.resolve()
    exports, _ = eval_starlark_file(resolved, resolved.parent)
    if "CATALOG" not in exports:
        raise KeyError("CATALOG not exported by " + str(resolved))
    return DeviceCatalogSpec.model_validate(exports["CATALOG"])


def _resolve_project_paths(project: str | Path, repo_root: Path | None) -> tuple[str, Path, Path]:
    if isinstance(project, Path) or "/" in project or "\\" in project:
        candidate = Path(project)
        if not candidate.is_absolute() and repo_root is not None:
            candidate = repo_root / candidate
        project_root = candidate.resolve()
        base_repo = repo_root.resolve() if repo_root is not None else project_root.parent.parent
        return project_root.name, project_root, base_repo
    base_repo = (repo_root if repo_root is not None else Path.cwd()).resolve()
    project_root = (base_repo / "projects" / project).resolve()
    return project, project_root, base_repo


def load_project(project: str | Path, repo_root: Path | None = None) -> ProjectBundle:
    project_name, project_root, base_repo = _resolve_project_paths(project, repo_root)
    catalog = load_catalog(base_repo / "catalog" / "devices.star")

    spec_exports, _ = eval_starlark_file(project_root / "spec.star", project_root)
    if "SPEC" not in spec_exports:
        raise KeyError("SPEC not exported by " + str(project_root / "spec.star"))
    spec = ProjectSpec.model_validate(spec_exports["SPEC"])
    schema_bundle = get_topology_schema(spec.topology)

    suites_exports, _ = eval_starlark_file(project_root / "suites.star", project_root)
    if "SUITES" not in suites_exports:
        raise KeyError("SUITES not exported by " + str(project_root / "suites.star"))
    raw_suites = suites_exports["SUITES"]
    if not isinstance(raw_suites, dict):
        raise ValueError("SUITES must be a mapping in " + str(project_root / "suites.star"))

    suites: dict[str, SuiteSpec] = {}
    suite_ctx = {"scenario_model": schema_bundle.scenario_model, "topology": spec.topology}
    for suite_key, raw_suite in raw_suites.items():
        suite = SuiteSpec.model_validate(raw_suite, context=suite_ctx)
        if suite.id != suite_key:
            raise ValueError("suite key " + suite_key + " does not match suite.id " + suite.id)
        suite_spec = apply_overrides(spec, suite.system_overrides)
        if suite.stage.component_profile not in suite_spec.component_profiles:
            raise ValueError(
                "unknown component_profile " + suite.stage.component_profile + " in suite " + suite.id
            )
        for scenario in suite.scenarios:
            resolved_spec = apply_overrides(spec, suite.system_overrides, scenario.system_overrides)
            if suite.stage.component_profile not in resolved_spec.component_profiles:
                raise ValueError(
                    "unknown component_profile " + suite.stage.component_profile + " in scenario " + scenario.id
                )
        if suite.optimization is not None:
            opt_patch: dict[str, Any] = {}
            for param in suite.optimization.parameters:
                sample_val = param.values[0] if param.values else float(param.low)
                opt_patch = deep_merge(opt_patch, _nested_patch(param.path, sample_val))
            apply_overrides(spec, suite.system_overrides, opt_patch)
        suites[suite_key] = suite

    return ProjectBundle(
        name=project_name,
        root=project_root,
        spec=spec,
        suites=suites,
        catalog=catalog,
    )


def lockfile_payload(bundle: ProjectBundle) -> dict[str, Any]:
    return {
        "schema_version": bundle.spec.schema_version,
        "project": bundle.name,
        "catalog": bundle.catalog.model_dump(mode="json"),
        "spec": bundle.spec.model_dump(mode="json"),
        "suites": {key: suite.model_dump(mode="json") for key, suite in sorted(bundle.suites.items())},
    }


def write_lockfile(bundle: ProjectBundle) -> Path:
    lock_path = bundle.root / "lock" / "spec.lock.json"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    payload = lockfile_payload(bundle)
    lock_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return lock_path


def check_lockfile(bundle: ProjectBundle) -> bool:
    lock_path = bundle.root / "lock" / "spec.lock.json"
    if not lock_path.is_file():
        return False
    try:
        existing = json.loads(lock_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return existing == lockfile_payload(bundle)


def export_json_schemas(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    targets = (
        ("device_catalog.schema.json", DeviceCatalogSpec),
        ("project_spec.schema.json", ProjectSpec),
        ("suite_spec.schema.json", SuiteSpec),
        ("project_bundle.schema.json", ProjectBundle),
    )
    written: list[Path] = []
    for filename, model_cls in targets:
        target = out_dir / filename
        schema = model_cls.model_json_schema()
        target.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(target)
    return written
