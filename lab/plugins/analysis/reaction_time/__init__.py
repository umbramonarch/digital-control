from lab.core.registry import register_plugin
from lab.plugins.analysis.reaction_time.measure import evaluate_averaged_reaction_suite, measure_waveform_reaction

register_plugin(
    "analysis",
    "reaction_time",
    {"measure": measure_waveform_reaction, "suite": evaluate_averaged_reaction_suite},
)

__all__ = ["evaluate_averaged_reaction_suite", "measure_waveform_reaction"]
