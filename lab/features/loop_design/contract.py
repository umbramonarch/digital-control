from pydantic import BaseModel, ConfigDict


class LoopDesignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vin_v: float = 24.0
    temp_c: float = 25.0
    profile: str = "reference_real"
    load_label: str = "short"
    iref_a: float = 120.0


class WorkflowStepItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    index: int
    title: str
    detail: str
    value: str


class MarginRowItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    corner_id: str
    profile: str
    vin_v: float
    load_label: str
    iref_a: float
    temp_c: float
    fc_hz: float | None
    pm_deg: float | None
    f180_hz: float | None
    gm_db: float | None
    passed: bool


class ReactionRowItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    profile: str
    vin_v: float
    temp_c: float
    fault: str
    transition: str
    reaction_ms: float | None
    peak_i_a: float
    passed: bool


class LoopEquationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    symbol: str
    label: str
    latex: str
    value: float
    unit: str


class ExcludedCornerNote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    load: str
    setpoint: str
    reason: str


class LoopDesignResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    profile: str
    available_profiles: list[str]
    corner_id: str
    vin_v: float
    temp_c: float
    load_label: str
    iref_a: float
    kp: float
    ki: float
    vout_ff_lead: float
    vout_ff_dv_clamp_v: float
    adc_desat_current_a: float
    active_fc_hz: float | None
    active_pm_deg: float | None
    active_f180_hz: float | None
    active_gm_db: float | None
    all_min_pm_deg: float | None
    all_min_gm_db: float | None
    all_margins_ok: bool
    profile_min_pm_deg: float | None
    profile_min_gm_db: float | None
    profile_margins_ok: bool
    worst_reaction_ms: float
    reaction_binding_case: str
    reaction_ok: bool
    quant_worst_pct: float
    quant_passed: bool
    adc_lsb_a: float
    dpwm_lsb: float
    frequencies_hz: list[float]
    loop_mag_db: list[float]
    loop_phase_deg: list[float]
    plant_mag_db: list[float]
    plant_phase_deg: list[float]
    equations: list[LoopEquationItem]
    workflow_steps: list[WorkflowStepItem]
    margins_table: list[MarginRowItem]
    excluded_corners: list[ExcludedCornerNote]
    reaction_cases: list[ReactionRowItem]


class AcSweepResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ok: bool
    corner_id: str
    profile: str
    vin_v: float
    temp_c: float
    load_label: str
    iref_a: float
    duty: float
    wall_time_s: float
    frequencies_hz: list[float]
    simba_mag_db: list[float]
    simba_phase_deg: list[float]
    ana_mag_db: list[float]
    ana_phase_deg: list[float]
    max_mag_err_db: float
    max_ph_err_deg: float
