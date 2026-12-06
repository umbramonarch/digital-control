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

    def run_ac_sweep(
        self,
        blueprint: CircuitBlueprint,
        perturbation_device: str,
        output_device: str,
        output_scope: str | None,
        f_min_hz: float,
        f_max_hz: float,
        num_points: int,
        mag_min: float,
        mag_max: float,
        sweep_type: str = "log",
        artifact_dir: str | Path | None = None,
        use_cache: bool = True,
    ) -> dict[str, Any]: ...
