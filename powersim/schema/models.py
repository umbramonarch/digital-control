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
    "first_lte_time",
    "first_eq_time",
    "duration_eq",
    "duration_gte",
    "transition_count",
    "settling_time_s",
    "subharmonic_ratio_db",
]

CheckOp = Literal["between", "lt", "lte", "gt", "gte", "eq", "abs_lte"]

OperatingMode = Literal["charge", "discharge", "bidirectional", "idle"]

PortOrientation = Literal["vin_battery_vout_bus", "vin_bus_vout_battery"]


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


class PortWindowSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    min_voltage_v: float
    nominal_voltage_v: float
    max_voltage_v: float
    max_charge_current_a: float | None = None
    max_discharge_current_a: float | None = None
    float_voltage_v: float | None = None
    max_charge_voltage_v: float | None = None
    nominal_current_a: float | None = None

    @model_validator(mode="after")
    def _validate_port(self) -> PortWindowSpec:
        if not (0.0 < self.min_voltage_v <= self.nominal_voltage_v <= self.max_voltage_v):
            raise ValueError("port voltages must satisfy 0 < min <= nominal <= max")
        if self.max_charge_current_a is not None and self.max_charge_current_a <= 0.0:
            raise ValueError("max_charge_current_a must be positive")
        if self.max_discharge_current_a is not None and self.max_discharge_current_a <= 0.0:
            raise ValueError("max_discharge_current_a must be positive")
        if self.nominal_current_a is not None and self.nominal_current_a <= 0.0:
            raise ValueError("nominal_current_a must be positive")
        if self.float_voltage_v is not None and not (0.0 < self.float_voltage_v <= self.max_voltage_v):
            raise ValueError("float_voltage_v must satisfy 0 < float_voltage_v <= max_voltage_v")
        if self.max_charge_voltage_v is not None and not (0.0 < self.max_charge_voltage_v <= self.max_voltage_v):
            raise ValueError("max_charge_voltage_v must satisfy 0 < max_charge_voltage_v <= max_voltage_v")
        if (
            self.float_voltage_v is not None
            and self.max_charge_voltage_v is not None
            and self.float_voltage_v > self.max_charge_voltage_v
        ):
            raise ValueError("float_voltage_v must not exceed max_charge_voltage_v")
        return self


class ElectricalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dc_bus: PortWindowSpec
    battery: PortWindowSpec
    port_orientation: PortOrientation = "vin_bus_vout_battery"
    switching_frequency_hz: float
    control_update_frequency_hz: float
    nominal_bus_load_ohm: float
    inactive_branch_resistance_ohm: float
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_electrical(self) -> ElectricalSpec:
        if self.switching_frequency_hz <= 0.0:
            raise ValueError("switching_frequency_hz must be positive")
        if self.control_update_frequency_hz <= 0.0:
            raise ValueError("control_update_frequency_hz must be positive")
        if self.nominal_bus_load_ohm <= 0.0:
            raise ValueError("nominal_bus_load_ohm must be positive")
        if self.inactive_branch_resistance_ohm <= 0.0:
            raise ValueError("inactive_branch_resistance_ohm must be positive")
        return self


class PlantNominalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    inductance_h: float
    bus_capacitance_f: float
    battery_capacitance_f: float
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_plant(self) -> PlantNominalSpec:
        if self.inductance_h <= 0.0 or self.bus_capacitance_f <= 0.0 or self.battery_capacitance_f <= 0.0:
            raise ValueError("plant inductance and capacitances must be positive")
        return self


class ControlTuningSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    voltage_kp: float
    voltage_ki: float
    current_kp: float
    current_ki: float
    extra: dict[str, Any] = Field(default_factory=dict)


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
    dead_time_s: float = 0.0
    minimum_duty: float = 0.0
    maximum_duty: float = 1.0
    buck_boost_transition_margin: float = 0.0
    current_probe_gain: float = 1.0
    voltage_probe_gain: float = 1.0
    event_edge_s: float
    piecewise_hold_extension_s: float
    duty_saturation_tolerance: float
    tuning: ControlTuningSpec
    mcu_quantization: McuQuantizationSpec | None = None
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_control(self) -> ControlSpec:
        if not (0.0 <= self.minimum_duty < self.maximum_duty <= 1.0):
            raise ValueError("duties must satisfy 0 <= minimum_duty < maximum_duty <= 1")
        if self.dead_time_s < 0.0:
            raise ValueError("dead_time_s must be non-negative")
        if self.buck_boost_transition_margin < 0.0:
            raise ValueError("buck_boost_transition_margin must be non-negative")
        if self.event_edge_s <= 0.0:
            raise ValueError("event_edge_s must be positive")
        if self.piecewise_hold_extension_s < 0.0:
            raise ValueError("piecewise_hold_extension_s must be non-negative")
        if self.duty_saturation_tolerance <= 0.0:
            raise ValueError("duty_saturation_tolerance must be positive")
        return self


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

    bus_capacitance_f: float
    bus_capacitor_esr_ohm: float = 0.0
    bus_capacitor_esl_h: float = 0.0
    battery_capacitance_f: float
    battery_capacitor_esr_ohm: float = 0.0
    battery_capacitor_esl_h: float = 0.0
    inductance_h: float
    inductor_dcr_ohm: float = 0.0
    inductor_shunt_resistance_ohm: float = 0.0
    bus_shunt_resistance_ohm: float = 0.0
    battery_shunt_resistance_ohm: float = 0.0
    switch_on_resistance_ohm: float
    switch_control_on_threshold: float
    switch_control_off_threshold: float
    gate_drive_time_constant_s: float = 0.0
    include_gate_drive_dynamics: bool = False
    bus_source_resistance_ohm: float = 0.0
    battery_internal_resistance_ohm: float = 0.0
    load_switch_on_resistance_ohm: float = 0.0
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_profile(self) -> ComponentProfileSpec:
        if self.bus_capacitance_f <= 0.0 or self.battery_capacitance_f <= 0.0 or self.inductance_h <= 0.0:
            raise ValueError("component profile capacitances and inductance must be positive")
        if self.switch_on_resistance_ohm <= 0.0:
            raise ValueError("switch_on_resistance_ohm must be positive")
        if self.switch_control_off_threshold >= self.switch_control_on_threshold:
            raise ValueError("switch_control_off_threshold must be less than switch_control_on_threshold")
        non_neg = (
            self.bus_capacitor_esr_ohm,
            self.bus_capacitor_esl_h,
            self.battery_capacitor_esr_ohm,
            self.battery_capacitor_esl_h,
            self.inductor_dcr_ohm,
            self.inductor_shunt_resistance_ohm,
            self.bus_shunt_resistance_ohm,
            self.battery_shunt_resistance_ohm,
            self.gate_drive_time_constant_s,
            self.bus_source_resistance_ohm,
            self.battery_internal_resistance_ohm,
            self.load_switch_on_resistance_ohm,
        )
        if any(val < 0.0 for val in non_neg):
            raise ValueError("parasitic component parameters must be non-negative")
        return self


class ProjectSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int
    id: str
    topology: str
    datasheet_id: str | None = None
    calculator_plugin: str | None = None
    electrical: ElectricalSpec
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
        if not self.topology.strip():
            raise ValueError("topology must be non-empty")
        if not self.component_profiles:
            raise ValueError("component_profiles must not be empty")
        return self


class TimedEventSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    time_s: float
    value: float

    @model_validator(mode="after")
    def _validate_event(self) -> TimedEventSpec:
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
            "first_lte_time",
            "subharmonic_ratio_db",
            "first_eq_time",
            "duration_eq",
            "duration_gte",
            "transition_count",
        }
        if self.type in value_required and self.value is None:
            raise ValueError("metric type " + self.type + " requires value")
        if self.type == "subharmonic_ratio_db" and self.value is not None and self.value <= 0.0:
            raise ValueError("subharmonic_ratio_db value (f_sw_hz) must be positive")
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
    plant_plugin: str
    afe_plugin: str
    controller_plugin: str
    stimulus_plugin: str
    component_profile: str
    ic_plugin: str | None = None
    sil_tier: Literal["float", "mcu"] = "float"
    include_power_diagnostics: bool = False
    include_stress_signals: bool = False
    plugin_params: dict[str, Any] = Field(default_factory=dict)
    solver: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_stage(self) -> StageSpec:
        fields = (
            self.id,
            self.plant_plugin,
            self.afe_plugin,
            self.controller_plugin,
            self.stimulus_plugin,
            self.component_profile,
        )
        if any(not val.strip() for val in fields):
            raise ValueError("stage id, plugin names, and component_profile must be non-empty")
        if self.ic_plugin is not None and not self.ic_plugin.strip():
            raise ValueError("ic_plugin must be non-empty when set")
        return self


class ScenarioSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    mode: OperatingMode = "discharge"
    end_time_s: float
    bus_voltage_v: float | None = None
    battery_voltage_v: float | None = None
    bus_load_ohm: float | None = None
    battery_load_ohm: float | None = None
    charge_voltage_target_v: float | None = None
    charge_current_limit_a: float | None = None
    discharge_voltage_target_v: float | None = None
    discharge_current_limit_a: float | None = None
    initial_duty_buck: float = 1.0
    initial_duty_boost: float = 0.0
    initialize_from_operating_point: bool = True
    initial_bus_voltage_v: float | None = None
    initial_battery_voltage_v: float | None = None
    initial_inductor_current_a: float = 0.0
    duty_buck_events: tuple[TimedEventSpec, ...] = ()
    duty_boost_events: tuple[TimedEventSpec, ...] = ()
    mode_events: tuple[TimedEventSpec, ...] = ()
    load_events: tuple[TimedEventSpec, ...] = ()
    params: dict[str, Any] = Field(default_factory=dict)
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
        if not (0.0 <= self.initial_duty_buck <= 1.0):
            raise ValueError("initial_duty_buck must be within [0, 1]")
        if not (0.0 <= self.initial_duty_boost <= 1.0):
            raise ValueError("initial_duty_boost must be within [0, 1]")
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
