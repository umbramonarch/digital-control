from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from powersim.plugins.contracts import TopologySchemaBundle
from powersim.schema.models import BaseScenarioSpec, McuQuantizationSpec, TimedEventSpec

UpsOperatingMode = Literal["charge", "discharge", "bidirectional", "idle"]

UpsPortOrientation = Literal["vin_battery_vout_bus", "vin_bus_vout_battery"]


class UpsPortWindowSpec(BaseModel):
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
    def _validate_port(self) -> UpsPortWindowSpec:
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


class UpsElectricalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dc_bus: UpsPortWindowSpec
    battery: UpsPortWindowSpec
    port_orientation: UpsPortOrientation = "vin_battery_vout_bus"
    switching_frequency_hz: float
    control_update_frequency_hz: float
    nominal_bus_load_ohm: float
    inactive_branch_resistance_ohm: float
    buck_switching_frequency_hz: float
    buck_nominal_output_current_a: float
    buck_base_load_ohm: float
    buck_inactive_fault_resistance_ohm: float
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_electrical(self) -> UpsElectricalSpec:
        if (
            self.switching_frequency_hz <= 0.0
            or self.control_update_frequency_hz <= 0.0
            or self.buck_switching_frequency_hz <= 0.0
        ):
            raise ValueError("switching and control frequencies must be positive")
        if (
            self.nominal_bus_load_ohm <= 0.0
            or self.inactive_branch_resistance_ohm <= 0.0
            or self.buck_nominal_output_current_a <= 0.0
            or self.buck_base_load_ohm <= 0.0
            or self.buck_inactive_fault_resistance_ohm <= 0.0
        ):
            raise ValueError("load resistances and nominal currents must be positive")
        return self


class UpsPlantNominalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    inductance_h: float
    bus_capacitance_f: float
    battery_capacitance_f: float
    bus_damper_capacitance_f: float
    bus_damper_resistance_ohm: float
    buck_inductance_h: float
    buck_output_capacitance_f: float
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_plant(self) -> UpsPlantNominalSpec:
        if (
            self.inductance_h <= 0.0
            or self.bus_capacitance_f <= 0.0
            or self.battery_capacitance_f <= 0.0
            or self.bus_damper_capacitance_f <= 0.0
            or self.bus_damper_resistance_ohm <= 0.0
            or self.buck_inductance_h <= 0.0
            or self.buck_output_capacitance_f <= 0.0
        ):
            raise ValueError("plant inductances, capacitances, and damper resistance must be positive")
        return self


class UpsProtectionSpec(BaseModel):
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
    battery_foldback_enabled: bool = True
    sbb_inductor_ocp_wca_a: float
    sbb_foldback_efficiency: float
    sbb_foldback_margin_factor: float
    aux_power_reserve_w: float
    vbus_droop_start_v: float
    vbus_droop_floor_v: float
    vbus_droop_min_scale: float
    buck_sync_loss_v: float
    vout_filter_alpha: float
    mains_present_threshold_v: float
    mains_present_hysteresis_v: float = 0.0
    recovery_pending_clear_time_s: float = 0.0

    @model_validator(mode="after")
    def _validate_protection(self) -> UpsProtectionSpec:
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
        if self.mains_present_hysteresis_v < 0.0:
            raise ValueError("mains_present_hysteresis_v must be non-negative")
        if self.recovery_pending_clear_time_s < 0.0:
            raise ValueError("recovery_pending_clear_time_s must be non-negative")
        if not (0.0 < self.maximum_duty <= 1.0):
            raise ValueError("maximum_duty must satisfy 0 < maximum_duty <= 1")
        if not (0.0 < self.vbus_droop_floor_v < self.vbus_droop_start_v):
            raise ValueError("must satisfy 0 < vbus_droop_floor_v < vbus_droop_start_v")
        if not (0.0 < self.vbus_droop_min_scale <= 1.0):
            raise ValueError("vbus_droop_min_scale must be within (0, 1]")
        if not (0.0 < self.vout_filter_alpha <= 1.0):
            raise ValueError("vout_filter_alpha must be within (0, 1]")
        return self


class UpsControlTuningSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    proportional_gain: float
    integral_gain: float
    extra: dict[str, Any] = Field(default_factory=dict)


class UpsControlSpec(BaseModel):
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
    tuning: UpsControlTuningSpec
    mcu_quantization: McuQuantizationSpec | None = None
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_control(self) -> UpsControlSpec:
        if not (0.0 <= self.minimum_duty < self.maximum_duty <= 1.0):
            raise ValueError("duties must satisfy 0 <= minimum_duty < maximum_duty <= 1")
        if self.event_edge_s <= 0.0 or self.duty_saturation_tolerance <= 0.0:
            raise ValueError("event_edge_s and duty_saturation_tolerance must be positive")
        return self


class UpsComponentProfileSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    bus_capacitance_f: float
    bus_capacitor_esr_ohm: float = 0.0
    bus_damper_capacitance_f: float = 0.0
    bus_damper_resistance_ohm: float = 0.0
    battery_capacitance_f: float
    battery_capacitor_esr_ohm: float = 0.0
    inductance_h: float
    inductor_dcr_ohm: float = 0.0
    inductor_shunt_resistance_ohm: float = 0.0
    battery_shunt_resistance_ohm: float = 0.0
    switch_on_resistance_ohm: float
    switch_control_on_threshold: float
    switch_control_off_threshold: float
    bus_source_resistance_ohm: float = 0.0
    battery_internal_resistance_ohm: float = 0.0
    load_switch_on_resistance_ohm: float = 0.0
    oring_on_resistance_ohm: float = 0.0
    bat_rp_on_resistance_ohm: float = 0.0
    output_inductance_h: float
    output_inductor_dcr_ohm: float = 0.0
    output_capacitance_f: float
    output_capacitor_esr_ohm: float = 0.0
    output_capacitor_esl_h: float = 0.0
    shunt_resistance_ohm: float
    shunt_inductance_h: float = 0.0
    buck_switch_on_resistance_ohm: float
    diode_resistance_ohm: float
    diode_forward_voltage_v: float
    diode_series_inductance_h: float = 0.0
    fault_switch_on_resistance_ohm: float
    gate_drive_time_constant_s: float = 0.0
    include_gate_drive_dynamics: bool = False
    include_snubbers: bool = False
    snubber_resistance_ohm: float = 0.0
    snubber_capacitance_f: float = 0.0
    include_output_reverse_clamp: bool = False
    output_clamp_diode_resistance_ohm: float = 0.0
    output_clamp_diode_forward_voltage_v: float = 0.0
    output_clamp_series_inductance_h: float = 0.0
    use_detailed_semiconductors: bool = False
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
    diode_model_type: Literal["detailed_diode", "diode_reverse_recovery"] = "diode_reverse_recovery"
    diode_vf_if_matrix: str = ""
    diode_c_vr_matrix: str = ""
    diode_rr_trr_s: float = 0.0
    diode_rr_irrm_a: float = 0.0
    diode_rr_qrr_c: float = 0.0
    diode_rr_di_dt_a_per_s: float = 0.0
    diode_rr_lrr_h: float = 0.0
    inductor_apparent_inductance_matrix: str = ""
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_profile(self) -> UpsComponentProfileSpec:
        if (
            self.bus_capacitance_f <= 0.0
            or self.battery_capacitance_f <= 0.0
            or self.inductance_h <= 0.0
            or self.output_inductance_h <= 0.0
            or self.output_capacitance_f <= 0.0
            or self.shunt_resistance_ohm <= 0.0
        ):
            raise ValueError("capacitances, inductances, and buck shunt resistance must be positive")
        if self.switch_on_resistance_ohm <= 0.0 or self.buck_switch_on_resistance_ohm <= 0.0:
            raise ValueError("switch_on_resistance_ohm and buck_switch_on_resistance_ohm must be positive")
        if self.switch_control_off_threshold >= self.switch_control_on_threshold:
            raise ValueError("switch_control_off_threshold must be less than switch_control_on_threshold")
        return self


class UpsFaultBranchSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    resistance_ohm: float
    inductance_h: float | None = None
    events: tuple[TimedEventSpec, ...] = ()

    @model_validator(mode="after")
    def _validate_branch(self) -> UpsFaultBranchSpec:
        if not self.id.strip():
            raise ValueError("fault branch id must be non-empty")
        if self.resistance_ohm <= 0.0:
            raise ValueError("fault branch resistance_ohm must be positive")
        if self.inductance_h is not None and self.inductance_h < 0.0:
            raise ValueError("fault branch inductance_h must be non-negative")
        return self


class UpsScenarioSpec(BaseScenarioSpec):
    mode: UpsOperatingMode = "discharge"
    bus_voltage_v: float | None = None
    battery_voltage_v: float | None = None
    base_load_ohm: float | None = None
    battery_internal_resistance_ohm: float | None = None
    charge_voltage_target_v: float | None = None
    charge_current_limit_a: float | None = None
    initial_duty_buck: float = 1.0
    initial_duty_boost: float = 0.0
    initial_buck_duty: float = 1.0
    initialize_from_operating_point: bool = True
    initial_bus_voltage_v: float | None = None
    initial_battery_voltage_v: float | None = None
    initial_inductor_current_a: float = 0.0
    initial_buck_output_voltage_v: float | None = None
    initial_buck_inductor_current_a: float = 0.0
    fault_resistance_ohm: float | None = None
    fault_inductance_h: float | None = None
    fault_branches: tuple[UpsFaultBranchSpec, ...] = ()
    vmains_pwl_events: tuple[TimedEventSpec, ...] = ()
    load_capacitance_f: float | None = None
    load_capacitance_esr_ohm: float = 0.0
    initial_load_cap_voltage_v: float | None = None
    ambient_temp_c: float | None = None
    ambient_temp_pwl_events: tuple[TimedEventSpec, ...] = ()
    enable_dynamic_temperature: bool = False
    enable_thermal_telemetry: bool = False
    mode_events: tuple[TimedEventSpec, ...] = ()
    fault_events: tuple[TimedEventSpec, ...] = ()
    load_events: tuple[TimedEventSpec, ...] = ()
    buck_duty_events: tuple[TimedEventSpec, ...] = ()

    @model_validator(mode="after")
    def _validate_ups_scenario(self) -> UpsScenarioSpec:
        if not (0.0 <= self.initial_duty_buck <= 1.0) or not (0.0 <= self.initial_duty_boost <= 1.0):
            raise ValueError("initial_duty_buck and initial_duty_boost must be within [0, 1]")
        if not (0.0 <= self.initial_buck_duty <= 1.0):
            raise ValueError("initial_buck_duty must be within [0, 1]")
        if self.battery_internal_resistance_ohm is not None and self.battery_internal_resistance_ohm <= 0.0:
            raise ValueError("battery_internal_resistance_ohm must be positive")
        if self.load_capacitance_f is not None and self.load_capacitance_f <= 0.0:
            raise ValueError("load_capacitance_f must be positive")
        if self.load_capacitance_esr_ohm < 0.0:
            raise ValueError("load_capacitance_esr_ohm must be non-negative")
        branch_ids = [b.id for b in self.fault_branches]
        if len(branch_ids) != len(set(branch_ids)):
            raise ValueError("fault_branches ids must be unique")
        return self


UPS_4SBB_BUCK_OCP_SCHEMA = TopologySchemaBundle(
    topology="ups_4sbb_buck_ocp",
    electrical_model=UpsElectricalSpec,
    plant_model=UpsPlantNominalSpec,
    control_model=UpsControlSpec,
    profile_model=UpsComponentProfileSpec,
    scenario_model=UpsScenarioSpec,
    protection_model=UpsProtectionSpec,
)
