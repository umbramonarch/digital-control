from lab.core.registry import register_plugin
from lab.plugins.component.mosfet.model import evaluate_mosfet

register_plugin("component", "mosfet", {"evaluate": evaluate_mosfet})

__all__ = ["evaluate_mosfet"]
