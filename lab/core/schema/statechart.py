from pydantic import BaseModel, ConfigDict, Field


class StateDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int = Field(ge=0)
    name: str
    group: str
    pwm_enabled: bool
    control_mode: str
    iref_a: float = Field(ge=0.0)
    duration_s: float = Field(ge=0.0)


class BandDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int = Field(ge=0)
    name: str
    description: str


class TransitionDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_state: str
    to_state: str
    event: str
    bands: list[str]
    timer_required: bool
    fault_class_out: int | None = None
    action: str


class StatechartInvariants(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min_latch_off_s: float = Field(gt=0.0)
    max_detect_classify_ticks: int = Field(ge=1)
    required_states: list[str]


class StatechartModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int
    initial_state: str
    sample_period_s: float = Field(gt=0.0)
    detect_ticks: int = Field(ge=1)
    bands: list[BandDef]
    states: list[StateDef]
    transitions: list[TransitionDef]
    invariants: StatechartInvariants
