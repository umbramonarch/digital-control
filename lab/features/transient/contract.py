from pydantic import BaseModel, ConfigDict, Field


class TransientRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    control: str = "open_loop"
    parts: str = "ideal"
    vin_v: float | None = Field(default=None, gt=0.0)
    iout_a: float | None = Field(default=None, gt=0.0)
    duty: float | None = Field(default=None, ge=0.0, le=1.0)
    temp_c: float | None = None
    fault_type: str = "short"
    fault_start_s: float | None = Field(default=None, ge=0.0)
    quantize: bool = False
    end_time_s: float | None = Field(default=None, gt=0.0)
    max_points: int = Field(default=1200, ge=50)


class WaveformTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    unit: str
    time_s: list[float]
    values: list[float]


class TransientResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    control: str
    parts: str
    vin_v: float
    iout_a: float
    load_ohm: float
    duty: float
    temp_c: float
    fault_type: str
    wall_time_s: float
    schematic_svg: str
    traces: dict[str, WaveformTrace]
    metrics: dict[str, float]
