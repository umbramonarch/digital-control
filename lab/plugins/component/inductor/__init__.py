from lab.core.registry import register_plugin
from lab.plugins.component.inductor.model import evaluate_inductor

register_plugin("component", "inductor", {"evaluate": evaluate_inductor})

__all__ = ["evaluate_inductor"]
