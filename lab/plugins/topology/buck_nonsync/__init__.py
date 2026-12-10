from lab.core.registry import register_plugin
from lab.plugins.topology.buck_nonsync.averaged import EquationRecord, OperatingPointSizing, compute_sizing
from lab.plugins.topology.buck_nonsync.losses import LossBreakdown, compute_losses
from lab.plugins.topology.buck_nonsync.netlist import build_buck_netlist
from lab.plugins.topology.buck_nonsync.schematic import render_buck_svg

register_plugin(
    "topology",
    "buck_nonsync",
    {
        "compute_sizing": compute_sizing,
        "compute_losses": compute_losses,
        "build_netlist": build_buck_netlist,
        "render_svg": render_buck_svg,
    },
)

__all__ = [
    "EquationRecord",
    "LossBreakdown",
    "OperatingPointSizing",
    "build_buck_netlist",
    "compute_losses",
    "compute_sizing",
    "render_buck_svg",
]
