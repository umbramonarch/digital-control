from lab.core.registry import register_plugin
from lab.plugins.component.shunt.model import evaluate_shunt

register_plugin("component", "shunt", {"evaluate": evaluate_shunt})

__all__ = ["evaluate_shunt"]
