from pydantic import BaseModel, ConfigDict, Field


class VerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    parts: str = "selected"
    include_mission: bool = True
    force: bool = False


class GateResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    category: str
    passed: bool
    metric: str
    target: str
    detail: str


class ExcludedCornerItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    load: str
    setpoint: str
    reason: str


class VerificationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    project: str
    parts: str
    wall_time_s: float
    cached: bool = False
    min_pm_deg: float
    min_gm_db: float
    averaged_worst_rx_ms: float
    simba_matrix_worst_rx_ms: float
    soft_start_short_rx_ms: float
    mission_worst_rx_ms: float | None = None
    gates: list[GateResult]
    excluded_corners: list[ExcludedCornerItem]
    assertions_total: int = Field(ge=0)
    assertions_passed: int = Field(ge=0)
