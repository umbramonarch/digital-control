from pathlib import Path
from lab.core.starlark import eval_starlark_file
from lab.core.schema.statechart import StatechartModel
from lab.core.statechart.interpreter import FsmSnapshot, classify_band, initial_snapshot, step_snapshot
from lab.core.statechart.checker import CheckResult, check_statechart
from lab.core.statechart.mermaid import render_mermaid
from lab.core.statechart.ctable import render_c_table
from lab.core.statechart.fizz import render_fizz, run_fizz_if_available


def load_statechart(project_dir: Path) -> StatechartModel:
    resolved = project_dir.resolve()
    data = eval_starlark_file(resolved / "statechart.star", resolved)
    return StatechartModel.model_validate(data["STATECHART"])


__all__ = [
    "CheckResult",
    "FsmSnapshot",
    "check_statechart",
    "classify_band",
    "initial_snapshot",
    "load_statechart",
    "render_c_table",
    "render_fizz",
    "render_mermaid",
    "run_fizz_if_available",
    "step_snapshot",
]
