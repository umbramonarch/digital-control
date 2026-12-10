from lab.core.registry import register_plugin
from lab.plugins.component.diode.model import evaluate_diode

register_plugin("component", "diode", {"evaluate": evaluate_diode})

__all__ = ["evaluate_diode"]
