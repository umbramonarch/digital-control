from lab.core.registry import register_plugin
from lab.plugins.component.capacitor.model import evaluate_capacitor

register_plugin("component", "capacitor", {"evaluate": evaluate_capacitor})

__all__ = ["evaluate_capacitor"]
