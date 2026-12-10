from lab.core.registry import register_feature
from lab.features.sizing.route import handle_cli, register_routes

register_feature("sizing", {"cli": handle_cli, "routes": register_routes})

__all__ = ["handle_cli", "register_routes"]
