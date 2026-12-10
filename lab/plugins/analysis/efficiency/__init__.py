from lab.core.registry import register_plugin
from lab.plugins.analysis.efficiency.compute import compute_efficiency

register_plugin("analysis", "efficiency", {"compute": compute_efficiency})

__all__ = ["compute_efficiency"]
