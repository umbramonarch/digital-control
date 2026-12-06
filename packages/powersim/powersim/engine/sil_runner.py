from __future__ import annotations

from pathlib import Path
from typing import Any

from powersim.engine.runner import write_json
from powersim.plugins.contracts import SilVerifierPlugin
from powersim.plugins.registry import get_plugin
from powersim.schema.models import ProjectBundle
from powersim.sil.compiler import locate_compiler


def verify_sil_firmware(
    bundle: ProjectBundle,
    scratch_dir: Path,
    verifier_fn: SilVerifierPlugin | None = None,
    artifact_root: Path | None = None,
) -> dict[str, Any]:
    resolved_verifier = verifier_fn
    if resolved_verifier is None:
        plugin_name = bundle.spec.sil_verifier_plugin
        if not plugin_name:
            return {
                "ok": False,
                "stage": "resolve_plugin",
                "stderr": f"no sil_verifier_plugin configured in project '{bundle.name}'",
                "checks": [],
            }
        resolved_verifier = get_plugin("sil_verifier", plugin_name)

    compiler = locate_compiler()
    if compiler is None:
        return {
            "ok": False,
            "stage": "locate_compiler",
            "stderr": "MinGW GCC / C compiler not found",
            "checks": [],
        }

    result = resolved_verifier(bundle, Path(scratch_dir), compiler)
    if artifact_root is not None:
        write_json(Path(artifact_root) / "reports" / bundle.name / "verify_sil.json", result)
    return result
