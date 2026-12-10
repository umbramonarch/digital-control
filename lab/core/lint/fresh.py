from pathlib import Path
from lab.core.statechart import load_statechart, render_c_table


def check_fresh(root: Path) -> list[str]:
    projects_dir = root / "projects"
    if not projects_dir.is_dir():
        return []
    violations: list[str] = []
    for proj in sorted(projects_dir.iterdir()):
        if not proj.is_dir():
            continue
        sc_path = proj / "statechart.star"
        if not sc_path.is_file():
            continue
        try:
            model = load_statechart(proj)
        except Exception as exc:
            violations.append(f"fresh: {proj.name}/statechart.star failed to load: {exc}")
            continue
        expected = render_c_table(model)
        table_path = proj / "firmware" / "fault_fsm" / "fault_fsm_table.h"
        if not table_path.is_file():
            violations.append(f"fresh: missing generated {table_path.relative_to(root)}")
            continue
        actual = table_path.read_text(encoding="utf-8")
        if actual != expected:
            violations.append(f"fresh: stale {table_path.relative_to(root)}; regenerate from statechart.star")
    return violations
