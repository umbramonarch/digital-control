from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class DeviceSpec:
    key: str
    type: str
    parameters: dict[str, Any] = field(default_factory=dict)
    position: tuple[float, float] | None = None
    rotation: float | None = None


@dataclass(frozen=True)
class NetSpec:
    key: str
    endpoints: tuple[str, ...]


@dataclass(frozen=True)
class ScopeSpec:
    device: str
    names: tuple[str, ...] | None = None


@dataclass(frozen=True)
class SignalBinding:
    key: str
    simba_name: str
    unit: str
    uniform_sampling_time_s: float | None = None


@dataclass(frozen=True)
class CircuitBlueprint:
    design_name: str
    devices: tuple[DeviceSpec, ...]
    nets: tuple[NetSpec, ...]
    scopes: tuple[ScopeSpec, ...]
    signals: tuple[SignalBinding, ...]
    solver: dict[str, Any]
    metadata: dict[str, Any] = field(default_factory=dict)


def endpoint(device: str, pin: str) -> str:
    return device + "." + pin
