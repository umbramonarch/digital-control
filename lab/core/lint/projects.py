from pathlib import Path
from lab.core.schema import load_project
from lab.core.statechart import check_statechart, load_statechart


def check_projects(root: Path) -> list[str]:
    projects_dir = root / "projects"
    if not projects_dir.is_dir():
        return []
    violations: list[str] = []
    for proj in sorted(projects_dir.iterdir()):
        if not proj.is_dir():
            continue
        spec_file = proj / "spec.star"
        if not spec_file.is_file():
            continue
        try:
            bundle = load_project(proj)
        except Exception as exc:
            violations.append(f"projects: {proj.name} schema validation failed: {exc}")
            continue
        spec_text = spec_file.read_text(encoding="utf-8").lower()
        if "comparator" in spec_text:
            violations.append(f"projects: {proj.name}/spec.star contains forbidden comparator term")
        if bundle.deck.theme not in ("datasheet", "instrument", "workflow"):
            violations.append(f"projects: {proj.name}/deck.star has unknown theme {bundle.deck.theme}")
        sc_file = proj / "statechart.star"
        if sc_file.is_file():
            try:
                model = load_statechart(proj)
            except Exception as exc:
                violations.append(f"statechart: {proj.name}/statechart.star invalid: {exc}")
                continue
            res = check_statechart(model)
            if not res.ok:
                trace = " -> ".join(res.counterexample) if res.counterexample else "none"
                for v in res.violations:
                    violations.append(f"statechart: {proj.name}: {v} | counterexample: {trace}")
    return violations
