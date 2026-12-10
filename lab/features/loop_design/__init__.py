from lab.core.registry import register_feature
from lab.features.loop_design.route import handle_cli, register_routes

register_feature("loop_design", {"cli": handle_cli, "routes": register_routes})

__all__ = ["handle_cli", "register_routes"]
