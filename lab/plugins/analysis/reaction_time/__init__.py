from lab.core.registry import register_plugin
from lab.plugins.analysis.reaction_time.measure import (
    cycle_average_waveform,
    evaluate_averaged_reaction_suite,
    measure_waveform_reaction,
)

register_plugin(
    "analysis",
    "reaction_time",
    {
        "measure": measure_waveform_reaction,
        "cycle_avg": cycle_average_waveform,
        "suite": evaluate_averaged_reaction_suite,
    },
)

__all__ = ["cycle_average_waveform", "evaluate_averaged_reaction_suite", "measure_waveform_reaction"]
