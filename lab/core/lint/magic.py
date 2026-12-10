import ast
from pathlib import Path

_ALLOWED_FLOATS = {0.0, 0.5, 1.0, 2.0, -1.0}


def check_magic(root: Path) -> list[str]:
    violations: list[str] = []
    for sub in ("core", "plugins"):
        base = root / "lab" / sub
        if not base.is_dir():
            continue
        for py_file in sorted(base.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            rel = py_file.relative_to(root)
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(rel))
            violations.extend(_check_tree(tree, rel))
    return violations


def _check_tree(tree: ast.AST, rel: Path) -> list[str]:
    issues: list[str] = []
    negated_ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            if isinstance(node.operand, ast.Constant) and isinstance(node.operand.value, float):
                negated_ids.add(id(node.operand))
                val = -node.operand.value
                if val not in _ALLOWED_FLOATS:
                    issues.append(f"magic: {rel}:{node.lineno} disallowed float literal {val}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            if id(node) in negated_ids:
                continue
            if node.value not in _ALLOWED_FLOATS:
                issues.append(f"magic: {rel}:{node.lineno} disallowed float literal {node.value}")
    return issues
