from lab.core.registry import register_plugin
from lab.plugins.stimulus.mission.plan import FaultEpisode, build_pwl_branch, extract_fault_episodes

register_plugin(
    "stimulus",
    "mission",
    {
        "extract": extract_fault_episodes,
        "pwl": build_pwl_branch,
    },
)

__all__ = ["FaultEpisode", "build_pwl_branch", "extract_fault_episodes"]
