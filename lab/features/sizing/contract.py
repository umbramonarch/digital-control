from pydantic import BaseModel, ConfigDict, Field


class SizingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vin_v: float | None = Field(default=None, gt=0.0)
    iout_a: float | None = Field(default=None, gt=0.0)
    temp_c: float | None = None
    profile: str = "reference_real"


class EquationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: str
    label: str
    latex: str
    value: float
    unit: str


class CornerStressItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    vin_v: float
    iout_a: float
    temp_c: float
    duty: float
    vout_v: float
    delta_il_a: float
    il_peak_a: float
    delta_vout_v: float
    r_eq_ohm: float
    total_loss_w: float
    efficiency_pct: float


class SizingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    vin_v: float
    iout_a: float
    temp_c: float
    profile: str
    equations: list[EquationItem]
    corners: list[CornerStressItem]
    uncontrolled_short_peak_a: float
