from lab.core.registry import register_plugin
from lab.plugins.analysis.margins.bode import evaluate_margin_table

register_plugin("analysis", "margins", {"evaluate": evaluate_margin_table})

__all__ = ["evaluate_margin_table"]
