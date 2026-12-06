from __future__ import annotations

from typing import Any

from powersim.plugins.contracts import ParityPlugin
from powersim.plugins.registry import get_plugin
from powersim.schema.models import ProjectBundle


def run_hardware_parity(
    bundle: ProjectBundle,
    spec_lock: dict[str, Any],
    blueprint: Any,
    fix_lock: bool = False,
    parity_fn: ParityPlugin | None = None,
) -> dict[str, Any]:
    resolved_fn = parity_fn
    if resolved_fn is None:
        plugin_name = bundle.spec.parity_plugin
        if not plugin_name:
            return {
                "ok": True,
                "bom_checked": 0,
                "pins_checked": 0,
                "connectivity_checked": 0,
                "diagnostics": [],
            }
        resolved_fn = get_plugin("parity", plugin_name)
    return resolved_fn(bundle, spec_lock, blueprint, fix_lock=fix_lock)
