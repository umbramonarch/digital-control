from pathlib import Path

_SKIP_DIRS = {".git", ".venv", "__pycache__", "build", ".cache", "dist"}


def check_docs(root: Path) -> list[str]:
    violations: list[str] = []
    vendor_dir = root / "apps" / "deck" / "vendor"
    skills_dir = root / ".agents" / "skills"
    agents_md = root / "AGENTS.md"
    for path in sorted(root.rglob("*.md")):
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        if vendor_dir in path.parents:
            continue
        if path == agents_md or skills_dir in path.parents:
            continue
        violations.append(f"docs: forbidden markdown file {path.relative_to(root)}")
    return violations
