from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MetricKind = Literal[
    "mean",
    "min",
    "max",
    "peak_to_peak",
    "final",
    "rms",
    "mean_absolute",
    "first_gte_time",
    "first_eq_time",
    "duration_eq",
    "duration_gte",
    "transition_count",
    "settling_time_s",
]

CheckOp = Literal["between", "lt", "lte", "gt", "gte", "eq", "abs_lte"]


class LayoutSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    columns: int
    x_spacing: float
    y_spacing: float
    x_origin: float
    y_origin: float

    @model_validator(mode="after")
    def _validate_layout(self) -> LayoutSpec:
        if self.columns <= 0:
            raise ValueError("columns must be positive")
        if self.x_spacing <= 0.0 or self.y_spacing <= 0.0:
            raise ValueError("x_spacing and y_spacing must be positive")
        return self


class DeviceEntrySpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    library: str

    @model_validator(mode="after")
    def _validate_entry(self) -> DeviceEntrySpec:
        if not self.library.strip():
            raise ValueError("library must be non-empty")
        return self


class DeviceCatalogSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int
    layout: LayoutSpec
    devices: dict[str, DeviceEntrySpec]

    @model_validator(mode="after")
    def _validate_catalog(self) -> DeviceCatalogSpec:
        if self.schema_version <= 0:
            raise ValueError("schema_version must be positive")
        if not self.devices:
            raise ValueError("devices must not be empty")
        return self


class ElectricalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    minimum_input_voltage_v: float
    nominal_input_voltage_v: float
    maximum_input_voltage_v: float
    nominal_output_current_a: float
    base_load_ohm: float
    switching_frequency_hz: float
    control_update_frequency_hz: float
    inactive_fault_resistance_ohm: float

    @model_validator(mode="after")
    def _validate_electrical(self) -> ElectricalSpec:
        if not (0.0 < self.minimum_input_voltage_v <= self.nominal_input_voltage_v <= self.maximum_input_voltage_v):
            raise ValueError("input voltages must satisfy 0 < minimum <= nominal <= maximum")
        if self.nominal_output_current_a <= 0.0:
            raise ValueError("nominal_output_current_a must be positive")
        if self.base_load_ohm <= 0.0:
            raise ValueError("base_load_ohm must be positive")
        if self.switching_frequency_hz <= 0.0:
            raise ValueError("switching_frequency_hz must be positive")
        if self.control_update_frequency_hz <= 0.0:
            raise ValueError("control_update_frequency_hz must be positive")
        if self.inactive_fault_resistance_ohm <= 0.0:
            raise ValueError("inactive_fault_resistance_ohm must be positive")
        return self


class ProtectionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    trip_current_a: float
    release_current_a: float
    hardware_comparator_on_current_a: float
    hardware_comparator_release_current_a: float
    detection_window_s: float
    classification_class_one_current_a: float
    classification_class_two_current_a: float
    classification_voltage_floor_v: float
    phase_one_current_a: float
    phase_one_duration_s: float
    phase_two_current_a: float
    phase_two_duration_s: float
    phase_three_current_a: float
    phase_three_duration_s: float
    recovery_release_time_s: float
    recovery_off_duration_s: float
    soft_start_duration_s: float
    maximum_duty: float

    @model_validator(mode="after")
    def _validate_protection(self) -> ProtectionSpec:
        if not (0.0 < self.release_current_a < self.trip_current_a):
            raise ValueError("must satisfy 0 < release_current_a < trip_current_a")
        if not (0.0 < self.hardware_comparator_release_current_a < self.hardware_comparator_on_current_a):
            raise ValueError("must satisfy 0 < hardware_comparator_release_current_a < hardware_comparator_on_current_a")
        if not (0.0 < self.classification_class_two_current_a < self.classification_class_one_current_a):
            raise ValueError("must satisfy 0 < classification_class_two_current_a < classification_class_one_current_a")
        if self.classification_voltage_floor_v <= 0.0:
            raise ValueError("classification_voltage_floor_v must be positive")
        if self.phase_one_current_a <= 0.0 or self.phase_two_current_a <= 0.0 or self.phase_three_current_a <= 0.0:
            raise ValueError("phase currents must be positive")
        durations = (
            self.detection_window_s,
            self.phase_one_duration_s,
            self.phase_two_duration_s,
            self.phase_three_duration_s,
            self.recovery_release_time_s,
            self.recovery_off_duration_s,
            self.soft_start_duration_s,
        )
        if any(d <= 0.0 for d in durations):
            raise ValueError("all protection durations must be positive")
        if not (0.0 < self.maximum_duty <= 1.0):
            raise ValueError("maximum_duty must satisfy 0 < maximum_duty <= 1")
        return self


class PlantNominalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    output_inductance_h: float
    output_capacitance_f: float
    input_capacitance_f: float

    @model_validator(mode="after")
    def _validate_plant(self) -> PlantNominalSpec:
        if self.output_inductance_h <= 0.0 or self.output_capacitance_f <= 0.0 or self.input_capacitance_f <= 0.0:
            raise ValueError("plant inductance and capacitances must be positive")
        return self


class ControlTuningSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    proportional_gain: float
    integral_gain: float


class McuQuantizationSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    enabled: bool = False
    adc_bits: int = 12
    adc_current_full_scale_a: float
    adc_voltage_full_scale_v: float
    pwm_bits: int = 11

    @model_validator(mode="after")
    def _validate_mcu(self) -> McuQuantizationSpec:
        if self.adc_bits <= 0 or self.pwm_bits <= 0:
            raise ValueError("adc_bits and pwm_bits must be positive")
        if self.adc_current_full_scale_a <= 0.0 or self.adc_voltage_full_scale_v <= 0.0:
            raise ValueError("ADC full scale values must be positive")
        return self


class ControlSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    continuous_sampling_time: float
    pwm_carrier_amplitude: float
    pwm_carrier_offset: float
    pwm_carrier_symmetry: float
    pwm_carrier_phase_shift: float
    current_probe_gain: float
    voltage_probe_gain: float
    event_edge_s: float
    piecewise_hold_extension_s: float
    duty_saturation_tolerance: float
    tuning: ControlTuningSpec
    mcu_quantization: McuQuantizationSpec | None = None


class SolverSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fixed_time_step: bool
    time_step_s: float
    end_time_s: float
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_solver(self) -> SolverSpec:
        if self.time_step_s <= 0.0 or self.end_time_s <= 0.0:
            raise ValueError("solver time_step_s and end_time_s must be positive")
        return self


class ComponentProfileSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    cable_resistance_ohm: float
    cable_inductance_h: float
    input_capacitance_f: float
    input_capacitor_esr_ohm: float
    input_capacitor_esl_h: float
    output_inductance_h: float
    output_inductor_dcr_ohm: float
    output_capacitance_f: float
    output_capacitor_esr_ohm: float
    output_capacitor_esl_h: float
    shunt_resistance_ohm: float
    shunt_inductance_h: float
    switch_on_resistance_ohm: float
    switch_control_on_threshold: float
    switch_control_off_threshold: float
    gate_drive_time_constant_s: float
    include_gate_drive_dynamics: bool = False
    fault_switch_on_resistance_ohm: float
    diode_resistance_ohm: float
    diode_forward_voltage_v: float
    diode_series_inductance_h: float
    switch_output_capacitance_f: float
    switch_output_capacitance_esr_ohm: float = 0.0
    include_local_decoupling: bool = False
    local_decoupling_capacitance_f: float
    local_decoupling_esr_ohm: float
    local_decoupling_esl_h: float
    include_snubbers: bool = False
    snubber_resistance_ohm: float
    snubber_capacitance_f: float
    include_switch_output_capacitance: bool = False
    include_output_reverse_clamp: bool = False
    output_clamp_diode_resistance_ohm: float = 0.0
    output_clamp_diode_forward_voltage_v: float = 0.0
    output_clamp_series_inductance_h: float = 0.0
    gate_drive_high_voltage_v: float = 0.0
    gate_drive_external_resistance_ohm: float = 0.0
    mosfet_internal_gate_resistance_ohm: float = 0.0
    mosfet_vds_id_matrix: str = ""
    mosfet_vds_id_matrix_vgs_v: float = 0.0
    mosfet_vgs_id_matrix: str = ""
    mosfet_vgs_id_matrix_vds_v: float = 0.0
    mosfet_body_diode_matrix: str = ""
    mosfet_ciss: str = ""
    mosfet_coss: str = ""
    mosfet_crss: str = ""
    diode_model_type: Literal["detailed_diode", "diode_reverse_recovery"] = "detailed_diode"
    diode_vf_if_matrix: str = ""
    diode_c_vr_matrix: str = ""
    diode_rr_trr_s: float = 0.0
    diode_rr_irrm_a: float = 0.0
    diode_rr_qrr_c: float = 0.0
    diode_rr_di_dt_a_per_s: float = 0.0
    diode_rr_lrr_h: float = 0.0
    inductor_apparent_inductance_matrix: str = ""


class ProjectSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int
    id: str
    electrical: ElectricalSpec
    protection: ProtectionSpec
    plant: PlantNominalSpec
    control: ControlSpec
    solver: SolverSpec
    component_profiles: dict[str, ComponentProfileSpec]
    parameter_metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_project(self) -> ProjectSpec:
        if self.schema_version <= 0:
            raise ValueError("schema_version must be positive")
        if not self.id.strip():
            raise ValueError("project id must be non-empty")
        if not self.component_profiles:
            raise ValueError("component_profiles must not be empty")
        return self


class FaultEventSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    time_s: float
    value: float

    @model_validator(mode="after")
    def _validate_event(self) -> FaultEventSpec:
        if self.time_s < 0.0:
            raise ValueError("event time_s must be non-negative")
        return self


class DutyEventSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    time_s: float
    value: float

    @model_validator(mode="after")
    def _validate_event(self) -> DutyEventSpec:
        if self.time_s < 0.0:
            raise ValueError("event time_s must be non-negative")
        return self


class MetricSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    type: MetricKind
    signal: str
    start_s: float | None = None
    end_s: float | None = None
    value: float | None = None
    target: float | None = None
    tolerance: float | None = None
    missing_value: float | None = None

    @model_validator(mode="after")
    def _validate_metric(self) -> MetricSpec:
        if not self.id.strip() or not self.signal.strip():
            raise ValueError("metric id and signal must be non-empty")
        if self.start_s is not None and self.start_s < 0.0:
            raise ValueError("metric start_s must be non-negative")
        if self.start_s is not None and self.end_s is not None and self.start_s >= self.end_s:
            raise ValueError("metric start_s must be strictly less than end_s")
        value_required = {
            "first_gte_time",
            "first_eq_time",
            "duration_eq",
            "duration_gte",
            "transition_count",
        }
        if self.type in value_required and self.value is None:
            raise ValueError("metric type " + self.type + " requires value")
        if self.type == "settling_time_s":
            if self.target is None or self.tolerance is None or self.tolerance < 0.0:
                raise ValueError("settling_time_s requires target and non-negative tolerance")
        return self


class CheckSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    metric: str
    op: CheckOp
    value: float | None = None
    min: float | None = None
    max: float | None = None
    target: float | None = None
    tolerance: float | None = None
    severity: Literal["blocking", "advisory"] = "blocking"

    @model_validator(mode="after")
    def _validate_check(self) -> CheckSpec:
        if not self.id.strip() or not self.metric.strip():
            raise ValueError("check id and metric must be non-empty")
        if self.op == "between":
            if self.min is None or self.max is None or self.min > self.max:
                raise ValueError("between check requires min <= max")
        elif self.op == "abs_lte":
            if self.target is None or self.tolerance is None or self.tolerance < 0.0:
                raise ValueError("abs_lte check requires target and non-negative tolerance")
        else:
            if self.value is None:
                raise ValueError("check operator " + self.op + " requires value")
        return self


class CostTermSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    metric: str
    missing_cost: float
    target: float = 0.0
    scale: float | None = None
    weight: float = 1.0
    power: float = 2.0

    @model_validator(mode="after")
    def _validate_cost(self) -> CostTermSpec:
        if not self.metric.strip():
            raise ValueError("cost term metric must be non-empty")
        if self.scale is not None and self.scale <= 0.0:
            raise ValueError("cost term scale must be positive")
        if self.weight < 0.0 or self.power <= 0.0:
            raise ValueError("cost term weight must be non-negative and power positive")
        return self


class ParameterSweepSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    path: str
    values: tuple[float, ...]

    @model_validator(mode="after")
    def _validate_sweep(self) -> ParameterSweepSpec:
        if not self.path.strip():
            raise ValueError("parameter path must be non-empty")
        if not self.values:
            raise ValueError("parameter values must not be empty")
        return self


class OptimizationSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    failed_cost: float
    parameters: tuple[ParameterSweepSpec, ...]

    @model_validator(mode="after")
    def _validate_opt(self) -> OptimizationSpec:
        if not self.parameters:
            raise ValueError("optimization parameters must not be empty")
        return self


class StageSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    plant_plugin: str = "buck_nonsync"
    afe_plugin: str = "buck_afe"
    controller_plugin: Literal["open_loop", "c_sil"] = "c_sil"
    stimulus_plugin: str = "fault_load"
    component_profile: str = "real_estimate"
    sil_tier: Literal["float", "mcu"] = "float"
    include_power_diagnostics: bool = False
    include_stress_signals: bool = False
    solver: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_stage(self) -> StageSpec:
        if not self.id.strip():
            raise ValueError("stage id must be non-empty")
        return self


class ScenarioSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    end_time_s: float
    input_voltage_v: float | None = None
    base_load_ohm: float | None = None
    initial_duty: float = 1.0
    initialize_from_duty: bool = True
    initial_output_voltage_v: float = 0.0
    initial_inductor_current_a: float = 0.0
    fault_resistance_ohm: float | None = None
    fault_inductance_h: float | None = None
    fault_events: tuple[FaultEventSpec, ...] = ()
    duty_events: tuple[DutyEventSpec, ...] = ()
    solver: dict[str, Any] = Field(default_factory=dict)
    system_overrides: dict[str, Any] = Field(default_factory=dict)
    signal_keys: tuple[str, ...] | None = None
    metrics: tuple[MetricSpec, ...] = ()
    checks: tuple[CheckSpec, ...] = ()
    cost_terms: tuple[CostTermSpec, ...] = ()

    @model_validator(mode="after")
    def _validate_scenario(self) -> ScenarioSpec:
        if not self.id.strip():
            raise ValueError("scenario id must be non-empty")
        if self.end_time_s <= 0.0:
            raise ValueError("scenario end_time_s must be positive")
        metric_ids: set[str] = set()
        for metric in self.metrics:
            if metric.id in metric_ids:
                raise ValueError("duplicate metric id in scenario " + self.id + ": " + metric.id)
            metric_ids.add(metric.id)
            if metric.end_s is not None and metric.end_s > self.end_time_s:
                raise ValueError(
                    "metric " + metric.id + " end_s exceeds scenario end_time_s in " + self.id
                )
        for check in self.checks:
            if check.metric not in metric_ids:
                raise ValueError(
                    "check " + check.id + " references unknown metric " + check.metric + " in " + self.id
                )
        for term in self.cost_terms:
            if term.metric not in metric_ids:
                raise ValueError(
                    "cost_term references unknown metric " + term.metric + " in " + self.id
                )
        return self


class SuiteSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    kind: Literal["validation", "optimization"] = "validation"
    max_workers: int = 2
    artifact_max_points: int = 20000
    export_svg: bool = True
    export_jsimba: bool = False
    signal_keys: tuple[str, ...] | None = None
    system_overrides: dict[str, Any] = Field(default_factory=dict)
    stage: StageSpec
    optimization: OptimizationSpec | None = None
    scenarios: tuple[ScenarioSpec, ...]

    @model_validator(mode="after")
    def _validate_suite(self) -> SuiteSpec:
        if not self.id.strip():
            raise ValueError("suite id must be non-empty")
        if not (1 <= self.max_workers <= 3):
            raise ValueError("max_workers must be between 1 and 3")
        if self.artifact_max_points <= 0:
            raise ValueError("artifact_max_points must be positive")
        if self.kind == "optimization" and self.optimization is None:
            raise ValueError("optimization suite requires optimization spec")
        if self.kind != "optimization" and self.optimization is not None:
            raise ValueError("validation suite must not define optimization spec")
        if not self.scenarios:
            raise ValueError("suite must define at least one scenario")
        seen_ids: set[str] = set()
        for scenario in self.scenarios:
            if scenario.id in seen_ids:
                raise ValueError("duplicate scenario id in suite " + self.id + ": " + scenario.id)
            seen_ids.add(scenario.id)
        return self


class ProjectBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    root: Path
    spec: ProjectSpec
    suites: dict[str, SuiteSpec]
    catalog: DeviceCatalogSpec
