from pydantic import BaseModel, ConfigDict, Field


class ComponentSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vin_v: float = Field(default=24.0, gt=0.0)
    iout_a: float = Field(default=20.0, gt=0.0)
    temp_c: float = 25.0


class DeratingCheckItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    part_number: str
    check_name: str
    requirement: str
    capability: str
    margin_ratio: float
    passed: bool


class BomPartItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    manufacturer: str
    part_number: str
    package: str
    datasheet_url: str
    v_rated_v: float
    i_cont_a: float
    i_pulse_a: float
    key_params_25c: dict[str, float | str]
    key_params_70c: dict[str, float | str]
    notes: str


class ProfileLossSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile: str
    temp_c: float
    mosfet_cond_w: float
    mosfet_sw_w: float
    diode_cond_w: float
    inductor_dcr_w: float
    shunt_w: float
    cap_esr_w: float
    total_loss_w: float
    efficiency_pct: float


class ComponentSelectionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    vin_v: float
    iout_a: float
    temp_c: float
    all_checks_passed: bool
    min_voltage_margin: float
    bom: list[BomPartItem]
    checks: list[DeratingCheckItem]
    loss_comparison: list[ProfileLossSummary]
