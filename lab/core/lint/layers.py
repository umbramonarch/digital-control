import ast
from pathlib import Path

_LAYER_ORDER = {
    "cli": 3,
    "features": 2,
    "plugins": 1,
    "core": 0,
}


def check_layers(root: Path) -> list[str]:
    lab_dir = root / "lab"
    if not lab_dir.is_dir():
        return []
    violations: list[str] = []
    for py_file in sorted(lab_dir.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        rel = py_file.relative_to(root)
        src_layer = _layer_of(rel)
        if src_layer is None:
            continue
        src_slot = _plugin_slot_of(rel)
        src_feature = _feature_of(rel)
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(rel))
        for target_mod in _iter_imported_modules(tree):
            if target_mod == "projects" or target_mod.startswith("projects."):
                violations.append(f"layers: {rel} imports project module {target_mod}")
                continue
            if not target_mod.startswith("lab."):
                continue
            parts = target_mod.split(".")
            if len(parts) < 2:
                continue
            dst_layer = parts[1]
            if dst_layer not in _LAYER_ORDER:
                continue
            if _LAYER_ORDER[dst_layer] > _LAYER_ORDER[src_layer]:
                violations.append(f"layers: {rel} ({src_layer}) imports upward {target_mod} ({dst_layer})")
                continue
            if src_layer == "features" and dst_layer == "features":
                dst_feature = parts[2] if len(parts) > 2 else None
                if dst_feature != src_feature:
                    violations.append(f"layers: {rel} imports sibling feature {target_mod}")
            if src_layer == "plugins" and dst_layer == "plugins":
                dst_slot = tuple(parts[2:4]) if len(parts) >= 4 else (parts[2],) if len(parts) == 3 else ()
                if dst_slot != src_slot:
                    violations.append(f"layers: {rel} imports sibling plugin {target_mod}")
    return violations


def _layer_of(rel: Path) -> str | None:
    parts = rel.parts
    if len(parts) >= 2 and parts[0] == "lab" and parts[1] in _LAYER_ORDER:
        return parts[1]
    return None


def _feature_of(rel: Path) -> str | None:
    parts = rel.parts
    if len(parts) >= 3 and parts[1] == "features":
        return parts[2]
    return None


def _plugin_slot_of(rel: Path) -> tuple[str, ...]:
    parts = rel.parts
    if len(parts) >= 4 and parts[1] == "plugins":
        return (parts[2], parts[3])
    if len(parts) == 3 and parts[1] == "plugins":
        return (parts[2],)
    return ()


def _iter_imported_modules(tree: ast.AST) -> list[str]:
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules
