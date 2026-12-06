from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, model_validator

from powersim.plugins.registry import get_topology_schema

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


class TimedEventSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    time_s: float
    value: float

    @model_validator(mode="after")
    def _validate_event(self) -> TimedEventSpec:
        if self.time_s < 0.0:
            raise ValueError("event time_s must be non-negative")
        return self


class BomConstraintsSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    package_limits: dict[str, str] = Field(default_factory=dict)
    max_height_mm: float | None = None
    max_unit_cost_usd: float | None = None
    require_in_stock: bool = False
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_bom_constraints(self) -> BomConstraintsSpec:
        if self.max_height_mm is not None and self.max_height_mm <= 0.0:
            raise ValueError("max_height_mm must be positive")
        if self.max_unit_cost_usd is not None and self.max_unit_cost_usd <= 0.0:
            raise ValueError("max_unit_cost_usd must be positive")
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
    values: tuple[float, ...] = ()
    low: float | None = None
    high: float | None = None
    log: bool = False
    step: float | None = None

    @model_validator(mode="after")
    def _validate_sweep(self) -> ParameterSweepSpec:
        if not self.path.strip():
            raise ValueError("parameter path must be non-empty")
        has_values = len(self.values) > 0
        has_bounds = self.low is not None and self.high is not None
        if not has_values and not has_bounds:
            raise ValueError("parameter must provide values or low/high bounds")
        if has_bounds and self.low is not None and self.high is not None:
            if self.low >= self.high:
                raise ValueError("parameter low bound must be strictly less than high bound")
            if self.log and self.low <= 0.0:
                raise ValueError("log parameter low bound must be positive")
        return self


class OptimizationSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    failed_cost: float
    parameters: tuple[ParameterSweepSpec, ...]
    strategy: Literal["grid", "optuna"] = "grid"
    n_trials: int | None = None
    seed: int = 42

    @model_validator(mode="after")
    def _validate_opt(self) -> OptimizationSpec:
        if not self.parameters:
            raise ValueError("optimization parameters must not be empty")
        if self.n_trials is not None and self.n_trials <= 0:
            raise ValueError("optimization n_trials must be positive")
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


class BaseScenarioSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    end_time_s: float
    params: dict[str, Any] = Field(default_factory=dict)
    solver: dict[str, Any] = Field(default_factory=dict)
    system_overrides: dict[str, Any] = Field(default_factory=dict)
    signal_keys: tuple[str, ...] | None = None
    metrics: tuple[MetricSpec, ...] = ()
    checks: tuple[CheckSpec, ...] = ()
    cost_terms: tuple[CostTermSpec, ...] = ()

    @model_validator(mode="after")
    def _validate_base_scenario(self) -> BaseScenarioSpec:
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


ScenarioSpec = BaseScenarioSpec


class ProjectSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int
    id: str
    topology: str
    datasheet_id: str | None = None
    calculator_plugin: str | None = None
    sil_verifier_plugin: str | None = None
    parity_plugin: str | None = None
    parity_suite: str | None = None
    electrical: Any
    plant: Any
    control: Any
    protection: Any = None
    solver: SolverSpec
    component_profiles: dict[str, Any]
    bom_constraints: BomConstraintsSpec | None = None
    parameter_metadata: dict[str, Any] = Field(default_factory=dict)
    analysis: dict[str, Any] = Field(default_factory=dict)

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
        schema_bundle = get_topology_schema(self.topology)
        object.__setattr__(
            self,
            "electrical",
            schema_bundle.electrical_model.model_validate(self.electrical),
        )
        object.__setattr__(
            self,
            "plant",
            schema_bundle.plant_model.model_validate(self.plant),
        )
        object.__setattr__(
            self,
            "control",
            schema_bundle.control_model.model_validate(self.control),
        )
        validated_profiles = {
            key: schema_bundle.profile_model.model_validate(val)
            for key, val in self.component_profiles.items()
        }
        object.__setattr__(self, "component_profiles", validated_profiles)
        if schema_bundle.protection_model is not None:
            if self.protection is None:
                raise ValueError("topology '" + self.topology + "' requires protection section")
            object.__setattr__(
                self,
                "protection",
                schema_bundle.protection_model.model_validate(self.protection),
            )
        elif self.protection is not None:
            raise ValueError("topology '" + self.topology + "' does not accept protection section")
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
    scenarios: tuple[Any, ...]

    @model_validator(mode="after")
    def _validate_suite(self, info: ValidationInfo) -> SuiteSpec:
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

        ctx = info.context if isinstance(info.context, dict) else {}
        scenario_model = ctx.get("scenario_model")
        if scenario_model is None:
            topology = ctx.get("topology")
            if topology:
                scenario_model = get_topology_schema(str(topology)).scenario_model
            else:
                scenario_model = BaseScenarioSpec

        validated_scenarios = tuple(
            scenario_model.model_validate(item) for item in self.scenarios
        )
        object.__setattr__(self, "scenarios", validated_scenarios)

        seen_ids: set[str] = set()
        for scenario in validated_scenarios:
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
