from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal, Protocol

from pydantic import BaseModel

PluginSlot = Literal[
    "plant",
    "afe",
    "controller",
    "stimulus",
    "calculator",
    "ic",
    "sil_verifier",
    "parity",
    "analyzer",
    "backend",
]


@dataclass(frozen=True)
class TopologySchemaBundle:
    topology: str
    electrical_model: type[BaseModel]
    plant_model: type[BaseModel]
    control_model: type[BaseModel]
    profile_model: type[BaseModel]
    scenario_model: type[BaseModel]
    protection_model: type[BaseModel] | None = None


class PlantPlugin(Protocol):
    def __call__(self, builder: Any, spec: Any, stage: Any, scenario: Any) -> Any: ...


class AfePlugin(Protocol):
    def __call__(self, *args: Any, **kwargs: Any) -> tuple[Any, Any]: ...


class ControllerPlugin(Protocol):
    def __call__(
        self,
        builder: Any,
        spec: Any,
        stage: Any,
        scenario: Any,
        sense_bus: Any,
        gate_bus: Any,
        project_root: Path,
    ) -> None: ...


class StimulusPlugin(Protocol):
    def __call__(self, builder: Any, spec: Any, stage: Any, scenario: Any, power_bus: Any) -> None: ...


class SilVerifierPlugin(Protocol):
    def __call__(self, bundle: Any, scratch_dir: Path, compiler: Path) -> dict[str, Any]: ...


class ParityPlugin(Protocol):
    def __call__(
        self,
        bundle: Any,
        spec_lock: dict[str, Any],
        blueprint: Any,
        fix_lock: bool = False,
    ) -> dict[str, Any]: ...


class AnalyzerPlugin(Protocol):
    def __call__(self, bundle: Any, repo_root: Path, options: dict[str, Any]) -> dict[str, Any]: ...


CompileFn = Callable[[Any, Any, Any, Path, Any], Any]
