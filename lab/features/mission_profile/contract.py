from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class LoadStepInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = "step"
    load_ohm: float = Field(gt=0.0)
    duration_s: float = Field(gt=0.0, le=200.0)


class MissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vin_v: float | None = Field(default=None, gt=0.0)
    parts: str = "selected"
    quantize: bool = True
    load_mode: Literal["quint4_mission", "constant", "variable"] = "quint4_mission"
    constant_load_ohm: float | None = Field(default=None, gt=0.0)
    constant_duration_s: float = Field(default=0.060, gt=0.0, le=200.0)
    constant_delay_s: float = Field(default=0.005, ge=0.0, le=5.0)
    custom_steps: list[LoadStepInput] = Field(default_factory=list)
    temperatures_c: list[float] | None = None
    overview_points: int = Field(default=3200, ge=200, le=12000)
    window_points: int = Field(default=1200, ge=200, le=5000)


class MissionTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    unit: str
    time_s: list[float]
    values: list[float]


class MissionWindow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    label: str
    fault_time_s: float
    t_start_s: float
    t_end_s: float
    traces_by_temp: dict[str, dict[str, MissionTrace]]


class MissionAssertion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    temp_c: float
    category: str
    episode: str
    description: str
    measured: str
    target: str
    passed: bool
    detail: str


class ThermalDeltaRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metric: str
    val_25c: str
    val_70c: str
    delta: str
    unit: str
    note: str


class TempMissionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    temp_c: float
    wall_time_s: float
    overview: dict[str, MissionTrace]
    worst_reaction_ms: float
    binding_case: str
    latches_verified: int
    recoveries_verified: int
    all_passed: bool


class MissionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    vin_v: float
    parts: str
    quantize: bool
    load_mode: str
    load_schedule: list[dict[str, Any]]
    end_time_s: float
    wall_time_s: float
    cached: bool = False
    temperatures: list[TempMissionResult]
    windows: list[MissionWindow]
    assertions: list[MissionAssertion]
    thermal_delta: list[ThermalDeltaRow]
