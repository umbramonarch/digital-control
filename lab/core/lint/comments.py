import ast
import io
import tokenize
from pathlib import Path

_SKIP_DIRS = {".git", ".venv", ".agents", "__pycache__", "build", ".cache", "dist"}
_C_LIKE_EXTS = {".c", ".h", ".js", ".css"}


def check_comments(root: Path) -> list[str]:
    violations: list[str] = []
    vendor_dir = root / "apps" / "deck" / "vendor"
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if vendor_dir in path.parents:
            continue
        rel = path.relative_to(root)
        ext = path.suffix.lower()
        if ext == ".py":
            violations.extend(_check_python_file(path, rel))
        elif ext in _C_LIKE_EXTS:
            violations.extend(_check_c_like_file(path, rel))
        elif ext == ".html":
            violations.extend(_check_html_file(path, rel))
        elif ext == ".star":
            violations.extend(_check_starlark_file(path, rel))
    return violations


def _check_python_file(path: Path, rel: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    issues: list[str] = []
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.COMMENT:
            issues.append(f"comments: {rel}:{tok.start[0]} contains # comment")
    tree = ast.parse(text, filename=str(rel))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.body and isinstance(node.body[0], ast.Expr):
                val = node.body[0].value
                if isinstance(val, ast.Constant) and isinstance(val.value, str):
                    issues.append(f"comments: {rel}:{val.lineno} contains docstring")
    return issues


def _check_c_like_file(path: Path, rel: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    issues: list[str] = []
    i = 0
    n = len(text)
    line = 1
    quote: str | None = None
    while i < n:
        ch = text[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if quote is not None:
            if ch == "\\" and i + 1 < n:
                if text[i + 1] == "\n":
                    line += 1
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'", "`"):
            quote = ch
            i += 1
            continue
        if ch == "/" and i + 1 < n:
            nxt = text[i + 1]
            if nxt == "/":
                issues.append(f"comments: {rel}:{line} contains // comment")
                return issues
            if nxt == "*":
                issues.append(f"comments: {rel}:{line} contains /* comment")
                return issues
        i += 1
    return issues


def _check_html_file(path: Path, rel: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    idx = text.find("<!--")
    if idx != -1:
        line = text[:idx].count("\n") + 1
        return [f"comments: {rel}:{line} contains HTML comment"]
    return []


def _check_starlark_file(path: Path, rel: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    i = 0
    n = len(text)
    line = 1
    quote: str | None = None
    while i < n:
        ch = text[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if quote is not None:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            continue
        if ch == "#":
            return [f"comments: {rel}:{line} contains # comment"]
        i += 1
    return []
