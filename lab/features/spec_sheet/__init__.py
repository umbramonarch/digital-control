from lab.core.registry import register_feature
from lab.features.spec_sheet.route import handle_cli, register_routes

register_feature("spec_sheet", {"cli": handle_cli, "routes": register_routes})

__all__ = ["handle_cli", "register_routes"]
