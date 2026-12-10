from pydantic import BaseModel, ConfigDict, Field


class OperatingCorner(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    vin_v: float = Field(gt=0.0)
    load_ohm: float = Field(gt=0.0)
    load_label: str
    setpoint_a: float = Field(gt=0.0)
    temp_c: float


class LoadEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    time_s: float = Field(ge=0.0)
    load_ohm: float = Field(gt=0.0)
    label: str


class MissionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    vin_v: float = Field(gt=0.0)
    end_time_s: float = Field(gt=0.0)
    events: list[LoadEvent] = Field(min_length=1)
    expected_phases: list[str] = Field(default_factory=list)


class TransientPreset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    vin_v: float = Field(gt=0.0)
    load_ohm: float = Field(gt=0.0)
    duty: float = Field(ge=0.0, le=1.0)
    temp_c: float
    end_time_s: float = Field(gt=0.0)
    fault_start_s: float | None = None
    fault_ohm: float | None = None


class ScenariosModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int
    corners: list[OperatingCorner] = Field(min_length=1)
    mission: MissionSpec
    soft_start_short: MissionSpec
    presets: dict[str, TransientPreset] = Field(default_factory=dict)
