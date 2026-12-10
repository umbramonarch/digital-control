from lab.core.registry import register_plugin
from lab.plugins.stimulus.load_sequence.builder import (
    FaultEpisode,
    build_load_sequence_branches,
    extract_fault_episodes,
)

register_plugin(
    "stimulus",
    "load_sequence",
    {
        "extract": extract_fault_episodes,
        "branches": build_load_sequence_branches,
    },
)

__all__ = ["FaultEpisode", "build_load_sequence_branches", "extract_fault_episodes"]
