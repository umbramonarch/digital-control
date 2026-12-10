import ast
from pathlib import Path
from typing import Any
import starlark


def eval_starlark_file(path: Path, allowed_dir: Path) -> dict[str, Any]:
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

            def _load_file(module_name: str) -> starlark.FrozenModule:
                dep_path = (resolved.parent / module_name).resolve()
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
    return exports


def _collect_top_level_names(source: str) -> list[str]:
    tree = ast.parse(source)
    names: list[str] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                _add_target_name(target, names)
        elif isinstance(stmt, ast.AnnAssign):
            _add_target_name(stmt.target, names)
    return names


def _add_target_name(target: ast.AST, names: list[str]) -> None:
    if isinstance(target, ast.Name) and not target.id.startswith("_"):
        if target.id not in names:
            names.append(target.id)
    elif isinstance(target, (ast.Tuple, ast.List)):
        for elt in target.elts:
            _add_target_name(elt, names)
