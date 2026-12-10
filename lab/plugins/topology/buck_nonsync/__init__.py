from lab.core.registry import register_plugin
from lab.plugins.topology.buck_nonsync.averaged import EquationRecord, OperatingPointSizing, compute_sizing
from lab.plugins.topology.buck_nonsync.losses import LossBreakdown, compute_losses

register_plugin(
    "topology",
    "buck_nonsync",
    {"compute_sizing": compute_sizing, "compute_losses": compute_losses},
)

__all__ = [
    "EquationRecord",
    "LossBreakdown",
    "OperatingPointSizing",
    "compute_losses",
    "compute_sizing",
]
