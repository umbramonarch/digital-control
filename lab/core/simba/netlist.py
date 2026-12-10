from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class DevicePlacement:
    key: str
    library_name: str
    x: int
    y: int
    rotation: int = 0
    flip_h: bool = False
    flip_v: bool = False
    parameters: dict[str, Any] = field(default_factory=dict)
    scopes: tuple[str, ...] = ()


@dataclass(frozen=True)
class WireConnection:
    points: list[tuple[str, str] | tuple[int, int]]


@dataclass(frozen=True)
class SignalBinding:
    key: str
    simba_name: str
    unit: str
    uniform_ts_s: float | None = None


@dataclass(frozen=True)
class NetlistSpec:
    name: str
    devices: list[DevicePlacement]
    wires: list[WireConnection]
    signals: list[SignalBinding]
    end_time_s: float
    time_step_s: float
    fixed_time_step: bool = False
    ac_sweep: dict[str, Any] | None = None
