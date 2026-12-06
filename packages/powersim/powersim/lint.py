from __future__ import annotations

import ast
import importlib
import io
import json
import os
import tokenize
from pathlib import Path
from typing import Any, Callable

IGNORED_DIRS = frozenset({
    ".agents",
    ".venv",
    ".git",
    "artifacts",
    "scratch",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    "build",
    "dist",
    "_tmp_preserve",
})

LEGACY_PATHS = (
    "configs",
    "powersim/core",
    "powersim/backends",
    "powersim/systems",
    "_import_4sbb",
    "_import_buck_ocp",
)

REQUIRED_AGENTS_HEADINGS = (
    "## 1. Architecture",
    "## 2. Commands",
    "## 3. Environment & SIMBA Gotchas",
)

AGENTS_MAX_LINES = 80

SIBLING_CATALOG_PACKAGES = (
    "catalog.plants",
    "catalog.afe",
    "catalog.controllers",
    "catalog.stimuli",
    "catalog.calculators",
    "catalog.ics",
    "catalog.sil_verifiers",
    "catalog.analyzers",
    "catalog.parity",
    "catalog.schemas",
)

ALLOWED_FLOAT_LITERALS = frozenset({0.0, 0.5, 1.0, 2.0, -1.0})


def _diag(code: str, file_path: str, line: int, message: str, fix_hint: str) -> dict[str, Any]:
    return {
        "code": code,
        "file": file_path,
        "line": line,
        "message": message,
        "fix_hint": fix_hint,
    }


def _rel_posix(path: Path, repo_root: Path) -> str:
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return path.as_posix()


def _is_ignored_dir(name: str) -> bool:
    return name in IGNORED_DIRS or name.endswith(".egg-info")


def _is_legacy_rel(rel_posix: str) -> bool:
    for prefix in LEGACY_PATHS:
        if rel_posix == prefix or rel_posix.startswith(prefix + "/"):
            return True
    return False


def _is_project_hardware_rel(rel_posix: str) -> bool:
    parts = rel_posix.split("/")
    return len(parts) >= 3 and parts[0] == "projects" and parts[2] == "hardware"


def _iter_repo_files(repo_root: Path, roots: tuple[str, ...] | None = None) -> list[Path]:
    results: list[Path] = []
    if roots is None:
        base_dirs = [repo_root]
    else:
        base_dirs = [repo_root / r for r in roots if (repo_root / r).exists()]
    for base in base_dirs:
        for current_root, dirnames, filenames in os.walk(base):
            current_path = Path(current_root)
            rel_dir = _rel_posix(current_path, repo_root)
            if rel_dir != "." and (_is_legacy_rel(rel_dir) or _is_project_hardware_rel(rel_dir)):
                dirnames[:] = []
                continue
            kept_dirs: list[str] = []
            for d in sorted(dirnames):
                if _is_ignored_dir(d):
                    continue
                child_rel = d if rel_dir == "." else f"{rel_dir}/{d}"
                if _is_legacy_rel(child_rel) or _is_project_hardware_rel(child_rel):
                    continue
                kept_dirs.append(d)
            dirnames[:] = kept_dirs
            for fname in sorted(filenames):
                results.append(current_path / fname)
    return results


def _check_legacy_paths(repo_root: Path) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    for rel in LEGACY_PATHS:
        target = repo_root / rel
        if target.exists():
            errors.append(
                _diag(
                    "LEGACY_PATH_FORBIDDEN",
                    rel,
                    1,
                    f"Legacy directory '{rel}' must not exist in the repository.",
                    f"Delete '{rel}'.",
                )
            )
    return errors


def _check_agents_md(repo_root: Path) -> list[dict[str, Any]]:
    agents_path = repo_root / "AGENTS.md"
    if not agents_path.is_file():
        return [
            _diag(
                "AGENTS_MD_BUDGET",
                "AGENTS.md",
                1,
                "Missing AGENTS.md at repository root.",
                "Create AGENTS.md with required headings and <= 80 lines.",
            )
        ]
    text = agents_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    errors: list[dict[str, Any]] = []
    if len(lines) > AGENTS_MAX_LINES:
        errors.append(
            _diag(
                "AGENTS_MD_BUDGET",
                "AGENTS.md",
                AGENTS_MAX_LINES + 1,
                f"AGENTS.md has {len(lines)} lines (budget <= {AGENTS_MAX_LINES}).",
                f"Trim AGENTS.md to at most {AGENTS_MAX_LINES} lines.",
            )
        )
    for heading in REQUIRED_AGENTS_HEADINGS:
        if heading not in text:
            errors.append(
                _diag(
                    "AGENTS_MD_BUDGET",
                    "AGENTS.md",
                    1,
                    f"AGENTS.md is missing required heading '{heading}'.",
                    f"Add section '{heading}' to AGENTS.md.",
                )
            )
    return errors


def _scan_py_comments(text: str, rel_file: str) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                errors.append(
                    _diag(
                        "NO_COMMENTS",
                        rel_file,
                        tok.start[0],
                        "Comments are forbidden in Python files.",
                        "Remove the '#' comment.",
                    )
                )
    except (tokenize.TokenError, IndentationError) as exc:
        errors.append(
            _diag(
                "SYNTAX_ERROR",
                rel_file,
                1,
                f"Tokenize error: {exc}",
                "Fix Python syntax error.",
            )
        )
    return errors


def _scan_star_comments(text: str, rel_file: str) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    state: str | None = None
    i = 0
    line = 1
    n = len(text)
    while i < n:
        ch = text[i]
        if state is None:
            if ch == "\n":
                line += 1
                i += 1
            elif text[i : i + 3] in ("'''", '"""'):
                state = text[i : i + 3]
                i += 3
            elif ch in ("'", '"'):
                state = ch
                i += 1
            elif ch == "#":
                errors.append(
                    _diag(
                        "NO_COMMENTS",
                        rel_file,
                        line,
                        "Comments are forbidden in Starlark files.",
                        "Remove the '#' comment.",
                    )
                )
                while i < n and text[i] != "\n":
                    i += 1
            else:
                i += 1
        elif state in ("'''", '"""'):
            if ch == "\\":
                if i + 1 < n:
                    if text[i + 1] == "\n":
                        line += 1
                    i += 2
                else:
                    i += 1
            elif text[i : i + 3] == state:
                state = None
                i += 3
            else:
                if ch == "\n":
                    line += 1
                i += 1
        else:
            if ch == "\\":
                if i + 1 < n:
                    if text[i + 1] == "\n":
                        line += 1
                    i += 2
                else:
                    i += 1
            elif ch == state:
                state = None
                i += 1
            elif ch == "\n":
                state = None
                line += 1
                i += 1
            else:
                i += 1
    return errors


def _scan_c_comments(text: str, rel_file: str) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    state: str | None = None
    i = 0
    line = 1
    n = len(text)
    while i < n:
        ch = text[i]
        if state is None:
            if ch == "\n":
                line += 1
                i += 1
            elif ch in ('"', "'"):
                state = ch
                i += 1
            elif text[i : i + 2] == "//":
                errors.append(
                    _diag(
                        "NO_COMMENTS",
                        rel_file,
                        line,
                        "Line comments ('//') are forbidden in C/H files.",
                        "Remove the '//' comment.",
                    )
                )
                while i < n and text[i] != "\n":
                    i += 1
            elif text[i : i + 2] == "/*":
                errors.append(
                    _diag(
                        "NO_COMMENTS",
                        rel_file,
                        line,
                        "Block comments ('/* ... */') are forbidden in C/H files.",
                        "Remove the '/* ... */' comment.",
                    )
                )
                i += 2
                while i < n and text[i : i + 2] != "*/":
                    if text[i] == "\n":
                        line += 1
                    i += 1
                if i < n:
                    i += 2
            else:
                i += 1
        else:
            if ch == "\\":
                if i + 1 < n:
                    if text[i + 1] == "\n":
                        line += 1
                    elif text[i + 1 : i + 3] == "\r\n":
                        line += 1
                        i += 1
                    i += 2
                else:
                    i += 1
            elif ch == state:
                state = None
                i += 1
            elif ch == "\n":
                state = None
                line += 1
                i += 1
            else:
                i += 1
    return errors


def _check_comments(repo_root: Path) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    for path in _iter_repo_files(repo_root, ("packages/powersim", "catalog", "projects")):
        rel = _rel_posix(path, repo_root)
        suffix = path.suffix.lower()
        if suffix not in (".py", ".star", ".c", ".h"):
            continue
        text = path.read_text(encoding="utf-8")
        if suffix == ".py":
            errors.extend(_scan_py_comments(text, rel))
        elif suffix == ".star":
            errors.extend(_scan_star_comments(text, rel))
        else:
            errors.extend(_scan_c_comments(text, rel))
    return errors


def _check_docstrings_and_ast(repo_root: Path) -> tuple[list[dict[str, Any]], dict[Path, ast.AST]]:
    errors: list[dict[str, Any]] = []
    parsed: dict[Path, ast.AST] = {}
    for path in _iter_repo_files(repo_root, ("packages/powersim", "catalog", "projects")):
        if path.suffix.lower() != ".py":
            continue
        rel = _rel_posix(path, repo_root)
        text = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError as exc:
            errors.append(
                _diag(
                    "SYNTAX_ERROR",
                    rel,
                    exc.lineno or 1,
                    f"Python syntax error: {exc.msg}",
                    "Fix the Python syntax error.",
                )
            )
            continue
        parsed[path] = tree
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if ast.get_docstring(node, clean=False) is not None:
                    lineno = node.body[0].lineno if getattr(node, "body", None) else getattr(node, "lineno", 1)
                    errors.append(
                        _diag(
                            "NO_DOCSTRINGS",
                            rel,
                            lineno,
                            "Docstrings are forbidden in Python files.",
                            "Remove the docstring.",
                        )
                    )
    return errors, parsed


def _check_unit_test_slop(repo_root: Path, parsed: dict[Path, ast.AST]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    for current_root, dirnames, filenames in os.walk(repo_root):
        current_path = Path(current_root)
        rel_dir = _rel_posix(current_path, repo_root)
        if rel_dir != "." and _is_legacy_rel(rel_dir):
            dirnames[:] = []
            continue
        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if _is_ignored_dir(d):
                continue
            child_rel = d if rel_dir == "." else f"{rel_dir}/{d}"
            if _is_legacy_rel(child_rel):
                continue
            if d == "tests":
                errors.append(
                    _diag(
                        "NO_UNIT_TEST_SLOP",
                        child_rel,
                        1,
                        "Unit test directories ('tests/') are forbidden.",
                        f"Remove '{child_rel}' and verify via end-to-end SIMBA/C-SIL checks.",
                    )
                )
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs
        for fname in sorted(filenames):
            if (fname.startswith("test_") or fname.endswith("_test.py")) and fname.endswith(".py"):
                file_rel = fname if rel_dir == "." else f"{rel_dir}/{fname}"
                errors.append(
                    _diag(
                        "NO_UNIT_TEST_SLOP",
                        file_rel,
                        1,
                        f"Unit test file '{fname}' is forbidden.",
                        f"Delete '{file_rel}'.",
                    )
                )
    for path, tree in parsed.items():
        rel = _rel_posix(path, repo_root)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "pytest" or alias.name.startswith("pytest.") or alias.name == "unittest" or alias.name.startswith("unittest."):
                        errors.append(
                            _diag(
                                "NO_UNIT_TEST_SLOP",
                                rel,
                                node.lineno,
                                f"Importing '{alias.name}' is forbidden.",
                                "Remove pytest/unittest imports.",
                            )
                        )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "pytest" or mod.startswith("pytest.") or mod == "unittest" or mod.startswith("unittest."):
                    errors.append(
                        _diag(
                            "NO_UNIT_TEST_SLOP",
                            rel,
                            node.lineno,
                            f"Importing from '{mod}' is forbidden.",
                            "Remove pytest/unittest imports.",
                        )
                    )
    return errors


def _module_parts_for_rel(rel: str) -> tuple[str, ...]:
    trimmed = rel[len("packages/powersim/"):] if rel.startswith("packages/powersim/") else rel
    parts = Path(trimmed).with_suffix("").parts
    return parts[:-1]


def _dotted_module_for_rel(rel: str) -> str:
    trimmed = rel[len("packages/powersim/"):] if rel.startswith("packages/powersim/") else rel
    return ".".join(Path(trimmed).with_suffix("").parts)


def _resolve_imports(node: ast.AST, pkg_parts: tuple[str, ...]) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        if node.level == 0:
            return [node.module] if node.module else []
        up = node.level - 1
        base = pkg_parts[: len(pkg_parts) - up] if up <= len(pkg_parts) else ()
        if node.module:
            return [".".join((*base, node.module))]
        return [".".join((*base, alias.name)) for alias in node.names]
    return []


def _matches_prefix(mod_name: str, prefix: str) -> bool:
    return mod_name == prefix or mod_name.startswith(prefix + ".")


def _check_layer_boundaries(repo_root: Path, parsed: dict[Path, ast.AST]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    core_wiring_files = {
        "packages/powersim/powersim/cli.py",
        "packages/powersim/powersim/api.py",
        "packages/powersim/powersim/lint.py",
    }
    for path, tree in parsed.items():
        rel = _rel_posix(path, repo_root)
        pkg_parts = _module_parts_for_rel(rel)
        dotted_file = _dotted_module_for_rel(rel)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for mod in _resolve_imports(node, pkg_parts):
                if rel.startswith("packages/powersim/") and rel not in core_wiring_files:
                    if _matches_prefix(mod, "catalog") or _matches_prefix(mod, "projects"):
                        errors.append(
                            _diag(
                                "LAYER_BOUNDARY",
                                rel,
                                node.lineno,
                                f"Core module in 'packages/powersim/' cannot import '{mod}'.",
                                "Keep core engine/IR/schema/datasheets independent of 'catalog' and 'projects'; wire via registry or 'api.py'/'cli.py'.",
                            )
                        )
                elif rel.startswith("catalog/"):
                    if _matches_prefix(mod, "projects") or _matches_prefix(mod, "powersim.engine"):
                        errors.append(
                            _diag(
                                "LAYER_BOUNDARY",
                                rel,
                                node.lineno,
                                f"Module in 'catalog/' cannot import '{mod}'.",
                                "Move project data into 'projects/' and execution into 'powersim/engine/'.",
                            )
                        )
                    for own_pkg in SIBLING_CATALOG_PACKAGES:
                        if _matches_prefix(dotted_file, own_pkg):
                            for sibling in SIBLING_CATALOG_PACKAGES:
                                if sibling != own_pkg and _matches_prefix(mod, sibling):
                                    errors.append(
                                        _diag(
                                            "LAYER_BOUNDARY",
                                            rel,
                                            node.lineno,
                                            f"Sibling catalog plugin '{own_pkg}' cannot import '{mod}'.",
                                            "Only 'catalog.composer' and 'catalog.registry' may wire across catalog plugin slots.",
                                        )
                                    )
    return errors


def _check_magic_floats(repo_root: Path, parsed: dict[Path, ast.AST]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    for path, tree in parsed.items():
        rel = _rel_posix(path, repo_root)
        if not (rel.startswith("packages/powersim/") or rel.startswith("catalog/")):
            continue
        unary_operand_ids: set[int] = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.UnaryOp)
                and isinstance(node.op, ast.USub)
                and isinstance(node.operand, ast.Constant)
                and isinstance(node.operand.value, float)
            ):
                unary_operand_ids.add(id(node.operand))
                val = -node.operand.value
                if val not in ALLOWED_FLOAT_LITERALS:
                    errors.append(
                        _diag(
                            "NO_DOMAIN_MAGIC_FLOATS",
                            rel,
                            node.lineno,
                            f"Domain magic float literal '{val}' is forbidden in implementation code.",
                            "Move physical, timing, tolerance, or layout constants to 'projects/<name>/spec.star' or 'catalog/devices.star'.",
                        )
                    )
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, float)
                and id(node) not in unary_operand_ids
                and node.value not in ALLOWED_FLOAT_LITERALS
            ):
                errors.append(
                    _diag(
                        "NO_DOMAIN_MAGIC_FLOATS",
                        rel,
                        node.lineno,
                        f"Domain magic float literal '{node.value}' is forbidden in implementation code.",
                        "Move physical, timing, tolerance, or layout constants to 'projects/<name>/spec.star' or 'catalog/devices.star'.",
                    )
                )
    return errors


def _check_datasheets(repo_root: Path) -> list[dict[str, Any]]:
    ds_root = repo_root / "datasheets"
    if not ds_root.is_dir():
        return []
    try:
        from powersim.datasheets.loader import validate_datasheet_dir
    except Exception as exc:
        return [
            _diag(
                "DATASHEET_IMPORT_ERROR",
                "packages/powersim/powersim/datasheets/loader.py",
                1,
                f"Unable to import powersim.datasheets.loader: {exc}",
                "Fix datasheets/loader.py.",
            )
        ]
    errors: list[dict[str, Any]] = []
    for child in sorted(ds_root.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        if not (child / "manifest.json").is_file():
            continue
        issues = validate_datasheet_dir(child, verify_sha256=True)
        for item in issues:
            rel_file = _rel_posix(child / str(item.get("file", "manifest.json")), repo_root)
            errors.append(
                _diag(
                    str(item.get("code", "DATASHEET_ERROR")),
                    rel_file,
                    1,
                    f"[{child.name}] {item.get('message', 'datasheet validation error')}",
                    "Fix datasheet manifest or structured JSON files under datasheets/" + child.name + "/.",
                )
            )
    return errors


def _check_starlark_schema_and_erc(
    repo_root: Path,
    fix_lock: bool,
    compile_fn: Callable[..., Any] | None,
) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    projects_dir = repo_root / "projects"
    if not projects_dir.is_dir():
        return [
            _diag(
                "STARLARK_LOAD_ERROR",
                "projects",
                1,
                "Missing 'projects/' directory.",
                "Create a project directory under 'projects/<name>/' with spec.star and suites.star.",
            )
        ]
    project_dirs = [
        p
        for p in sorted(projects_dir.iterdir())
        if p.is_dir() and not p.name.startswith(".") and p.name != "__pycache__"
    ]
    if not project_dirs:
        return [
            _diag(
                "STARLARK_LOAD_ERROR",
                "projects",
                1,
                "No project directories found under 'projects/'.",
                "Add at least one project under 'projects/<name>/'.",
            )
        ]
    try:
        from pydantic import ValidationError

        from powersim.hardware.parity_runner import run_hardware_parity
        from powersim.ir.inspector import inspect_blueprint
        from powersim.schema.loader import apply_overrides, check_lockfile, load_project, write_lockfile
    except Exception as exc:
        return [
            _diag(
                "SCHEMA_IMPORT_ERROR",
                "packages/powersim/powersim/schema/loader.py",
                1,
                f"Unable to import schema/IR modules: {exc}",
                "Ensure powersim.schema.loader and powersim.ir.inspector exist and import cleanly.",
            )
        ]
    try:
        importlib.import_module("catalog.registry").register_builtin_plugins()
    except Exception as exc:
        return [
            _diag(
                "REGISTRY_IMPORT_ERROR",
                "catalog/registry.py",
                1,
                f"Unable to register catalog plugins: {exc}",
                "Fix catalog/registry.py.",
            )
        ]
    resolved_compile = compile_fn
    if resolved_compile is None:
        try:
            resolved_compile = importlib.import_module("catalog.composer").compile_scenario
        except Exception as exc:
            return [
                _diag(
                    "ERC_COMPILER_IMPORT_ERROR",
                    "catalog/composer.py",
                    1,
                    f"Unable to import catalog.composer.compile_scenario: {exc}",
                    "Ensure catalog/composer.py exposes compile_scenario.",
                )
            ]
    for project_dir in project_dirs:
        proj_rel = _rel_posix(project_dir, repo_root)
        try:
            bundle = load_project(project_dir, repo_root=repo_root)
        except ValidationError as exc:
            for item in exc.errors():
                loc = ".".join(str(x) for x in item.get("loc", ()))
                errors.append(
                    _diag(
                        "SCHEMA_VALIDATION_ERROR",
                        f"{proj_rel}/spec.star",
                        1,
                        f"{loc}: {item.get('msg', 'validation error')}",
                        "Fix schema fields in spec.star or suites.star.",
                    )
                )
            continue
        except Exception as exc:
            errors.append(
                _diag(
                    "STARLARK_LOAD_ERROR",
                    proj_rel,
                    1,
                    str(exc),
                    "Fix Starlark evaluation or schema loading error in project files.",
                )
            )
            continue
        if fix_lock:
            write_lockfile(bundle)
        elif not check_lockfile(bundle):
            errors.append(
                _diag(
                    "LOCKFILE_STALE",
                    f"{proj_rel}/lock/spec.lock.json",
                    1,
                    f"Lockfile is missing or out of sync for project '{bundle.name}'.",
                    "Run 'powersim check --fix-lock' to regenerate lock/spec.lock.json.",
                )
            )
        parity_blueprint: Any | None = None
        target_parity_suite = bundle.spec.parity_suite
        for suite in bundle.suites.values():
            for scenario in suite.scenarios:
                try:
                    eff_spec = apply_overrides(bundle.spec, suite.system_overrides, scenario.system_overrides)
                    blueprint = resolved_compile(
                        eff_spec,
                        suite.stage,
                        scenario,
                        bundle.root,
                        bundle.catalog.layout,
                    )
                    if parity_blueprint is None and (target_parity_suite is None or suite.id == target_parity_suite):
                        parity_blueprint = blueprint
                    report = inspect_blueprint(blueprint, bundle.catalog)
                except Exception as exc:
                    errors.append(
                        _diag(
                            "ERC_COMPILE_ERROR",
                            f"{proj_rel}/suites.star",
                            1,
                            f"[{suite.id}/{scenario.id}] {exc}",
                            "Fix scenario stage/plugin configuration or blueprint construction.",
                        )
                    )
                    continue
                for erc_err in report.get("erc_errors", []):
                    if isinstance(erc_err, dict):
                        err_code = str(erc_err.get("code", "ERC_CHECK_FAILED"))
                        if not err_code.startswith("ERC_"):
                            err_code = "ERC_" + err_code
                        err_msg = str(erc_err.get("message", erc_err))
                    else:
                        err_code = "ERC_CHECK_FAILED"
                        err_msg = str(erc_err)
                    errors.append(
                        _diag(
                            err_code,
                            f"{proj_rel}/suites.star",
                            1,
                            f"[{suite.id}/{scenario.id}] {err_msg}",
                            "Fix circuit net connections, device parameters, or catalog entries.",
                        )
                    )
        if bundle.spec.parity_plugin and parity_blueprint is not None:
            lock_path = project_dir / "lock" / "spec.lock.json"
            if lock_path.is_file():
                spec_lock = json.loads(lock_path.read_text(encoding="utf-8"))
                hw_report = run_hardware_parity(
                    bundle,
                    spec_lock,
                    parity_blueprint,
                    fix_lock=fix_lock,
                )
                errors.extend(hw_report.get("diagnostics", []))
    return errors


def run_all_checks(
    repo_root: Path,
    fix_lock: bool = False,
    compile_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    errors: list[dict[str, Any]] = []
    errors.extend(_check_legacy_paths(root))
    errors.extend(_check_agents_md(root))
    errors.extend(_check_comments(root))
    doc_errors, parsed = _check_docstrings_and_ast(root)
    errors.extend(doc_errors)
    errors.extend(_check_unit_test_slop(root, parsed))
    errors.extend(_check_layer_boundaries(root, parsed))
    errors.extend(_check_magic_floats(root, parsed))
    errors.extend(_check_datasheets(root))
    errors.extend(_check_starlark_schema_and_erc(root, fix_lock=fix_lock, compile_fn=compile_fn))
    return {
        "ok": len(errors) == 0,
        "error_count": len(errors),
        "diagnostics": errors,
    }
