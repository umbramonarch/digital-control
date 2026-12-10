from lab.core.registry import register_feature
from lab.features.mission_profile.route import handle_cli, register_routes

register_feature(
    "mission_profile",
    {
        "cli": handle_cli,
        "routes": register_routes,
    },
)

__all__ = ["handle_cli", "register_routes"]
