from lab.core.registry import register_feature
from lab.features.transient.route import handle_cli, register_routes

register_feature("transient", {"cli": handle_cli, "routes": register_routes})

__all__ = ["handle_cli", "register_routes"]
