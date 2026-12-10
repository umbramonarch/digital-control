from lab.core.registry import register_feature
from lab.features.component_selection.route import handle_cli, register_routes

register_feature("component_selection", {"cli": handle_cli, "routes": register_routes})

__all__ = ["handle_cli", "register_routes"]
