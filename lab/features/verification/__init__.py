from lab.core.registry import register_feature
from lab.features.verification.route import handle_cli, register_routes

register_feature(
    "verification",
    {
        "cli": handle_cli,
        "routes": register_routes,
    },
)

__all__ = ["handle_cli", "register_routes"]
