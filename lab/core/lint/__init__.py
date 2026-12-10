from pathlib import Path
from lab.core.lint.layers import check_layers
from lab.core.lint.comments import check_comments
from lab.core.lint.docs import check_docs
from lab.core.lint.magic import check_magic
from lab.core.lint.shape import check_shape
from lab.core.lint.fresh import check_fresh
from lab.core.lint.projects import check_projects


def run_all_checks(root: Path) -> list[str]:
    violations: list[str] = []
    for fn in (
        check_layers,
        check_comments,
        check_docs,
        check_magic,
        check_shape,
        check_fresh,
        check_projects,
    ):
        violations.extend(fn(root))
    return violations
