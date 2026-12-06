from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from powersim.ir.builder import CircuitBlueprint


class SimulationBackend(Protocol):
    def license_status(self) -> dict[str, Any]: ...

    def build(self, blueprint: CircuitBlueprint) -> Any: ...

    def run(
        self,
        blueprint: CircuitBlueprint,
        artifact_dir: str | Path,
        artifact_max_points: int | None = None,
        use_cache: bool = True,
        export_svg: bool = True,
        export_jsimba: bool = False,
    ) -> dict[str, Any]: ...
