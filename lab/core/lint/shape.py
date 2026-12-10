from pathlib import Path

_BASE_FILES = ("contract.py", "service.py", "route.py")


def check_shape(root: Path) -> list[str]:
    features_dir = root / "lab" / "features"
    if not features_dir.is_dir():
        return []
    require_view = (root / "apps" / "deck" / "index.html").is_file()
    required = _BASE_FILES + (("view.js",) if require_view else ())
    violations: list[str] = []
    for folder in sorted(features_dir.iterdir()):
        if not folder.is_dir() or folder.name == "__pycache__":
            continue
        files = {p.name for p in folder.iterdir() if p.is_file()}
        non_skeleton = files - {"__init__.py"}
        if not non_skeleton:
            continue
        for req in required:
            if req not in files:
                violations.append(f"shape: {folder.relative_to(root)} missing {req}")
    return violations
