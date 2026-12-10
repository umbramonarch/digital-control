from pydantic import BaseModel, ConfigDict, Field


class InputSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min_v: float = Field(gt=0.0)
    nom_v: float = Field(gt=0.0)
    max_v: float = Field(gt=0.0)
    cin_f: float = Field(gt=0.0)


class OutputSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: str
    max_duty: float = Field(gt=0.0, le=1.0)
    nom_current_a: float = Field(gt=0.0)
    nom_load_ohm: float = Field(gt=0.0)
    soft_start_s: float = Field(gt=0.0)


class PhaseSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_a: float = Field(gt=0.0)
    duration_s: float = Field(gt=0.0)


class ProtectionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trip_current_a: float = Field(gt=0.0)
    release_current_a: float = Field(gt=0.0)
    detection_window_s: float = Field(gt=0.0)
    class_one_current_a: float = Field(gt=0.0)
    class_two_current_a: float = Field(gt=0.0)
    class_voltage_floor_v: float = Field(ge=0.0)
    phase_one: PhaseSpec
    phase_two: PhaseSpec
    phase_three: PhaseSpec
    latch_off_s: float = Field(gt=0.0)
    recovery_release_time_s: float = Field(gt=0.0)
    short_test_resistance_ohm: float = Field(gt=0.0)


class PowerStageSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fsw_hz: float = Field(gt=0.0)
    l_out_h: float = Field(gt=0.0)
    c_out_f: float = Field(gt=0.0)
    r_shunt_ohm: float = Field(gt=0.0)


class TuningSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kp: float = Field(gt=0.0)
    ki: float = Field(ge=0.0)
    vout_ff_lead: float = Field(ge=0.0)
    vout_ff_dv_clamp_v: float = Field(ge=0.0)
    adc_desat_current_a: float = Field(gt=0.0)
    integ_duty_min: float
    integ_duty_max: float


class LoopDesignSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    f_min_hz: float = Field(gt=0.0)
    f_max_hz: float = Field(gt=0.0)
    num_points: int = Field(ge=10)
    kp_min: float = Field(gt=0.0)
    kp_max: float = Field(gt=0.0)
    ki_min: float = Field(gt=0.0)
    ki_max: float = Field(gt=0.0)
    grid_points: int = Field(ge=4)
    sim_step_s: float = Field(gt=0.0)
    reaction_preroll_s: float = Field(gt=0.0)


class ControlSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    control_hz: float = Field(gt=0.0)
    delay_samples: float = Field(ge=0.0)
    adc_bits: int = Field(ge=1)
    adc_current_fs_a: float = Field(gt=0.0)
    adc_voltage_fs_v: float = Field(gt=0.0)
    dpwm_bits: int = Field(ge=1)
    shunt_amp_gain: float = Field(gt=0.0)
    anti_alias_hz: float = Field(gt=0.0)
    pwm_carrier_phase_deg: float = Field(default=0.0, ge=0.0, lt=360)
    duty_saturation_tolerance: float = Field(gt=0.0)
    tuning: TuningSpec
    loop_design: LoopDesignSpec


class AcSweepSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    f_min_hz: float = Field(gt=0.0)
    f_max_hz: float = Field(gt=0.0)
    num_points: int = Field(ge=3)
    mag_min: float = Field(gt=0.0)
    mag_max: float = Field(gt=0.0)
    end_time_s: float = Field(gt=0.0)


class AnalysisSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ac_sweep: AcSweepSpec


class TargetsSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    min_pm_deg: float = Field(gt=0.0)
    min_gm_db: float = Field(gt=0.0)
    max_reaction_s: float = Field(gt=0.0)
    reaction_band_fraction: float = Field(gt=0.0, lt=1.0)


class ThermalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    temperatures_c: list[float] = Field(min_length=1)
    rated_min_c: float
    rated_max_c: float


class SpecModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int
    id: str
    topology: str
    input: InputSpec
    output: OutputSpec
    protection: ProtectionSpec
    power_stage: PowerStageSpec
    control: ControlSpec
    analysis: AnalysisSpec
    targets: TargetsSpec
    thermal: ThermalSpec
