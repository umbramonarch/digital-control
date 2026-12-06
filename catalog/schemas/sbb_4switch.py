from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from powersim.plugins.contracts import TopologySchemaBundle
from powersim.schema.models import BaseScenarioSpec, McuQuantizationSpec, TimedEventSpec

OperatingMode = Literal["charge", "discharge", "bidirectional", "idle"]

PortOrientation = Literal["vin_battery_vout_bus", "vin_bus_vout_battery"]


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


class SbbElectricalSpec(BaseModel):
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
    def _validate_electrical(self) -> SbbElectricalSpec:
        if self.switching_frequency_hz <= 0.0:
            raise ValueError("switching_frequency_hz must be positive")
        if self.control_update_frequency_hz <= 0.0:
            raise ValueError("control_update_frequency_hz must be positive")
        if self.nominal_bus_load_ohm <= 0.0:
            raise ValueError("nominal_bus_load_ohm must be positive")
        if self.inactive_branch_resistance_ohm <= 0.0:
            raise ValueError("inactive_branch_resistance_ohm must be positive")
        return self


class SbbPlantNominalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    inductance_h: float
    bus_capacitance_f: float
    battery_capacitance_f: float
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_plant(self) -> SbbPlantNominalSpec:
        if self.inductance_h <= 0.0 or self.bus_capacitance_f <= 0.0 or self.battery_capacitance_f <= 0.0:
            raise ValueError("plant inductance and capacitances must be positive")
        return self


class SbbControlTuningSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    voltage_kp: float
    voltage_ki: float
    current_kp: float
    current_ki: float
    extra: dict[str, Any] = Field(default_factory=dict)


class SbbControlSpec(BaseModel):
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
    tuning: SbbControlTuningSpec
    mcu_quantization: McuQuantizationSpec | None = None
    extra: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_control(self) -> SbbControlSpec:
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


class SbbComponentProfileSpec(BaseModel):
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
    def _validate_profile(self) -> SbbComponentProfileSpec:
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


class SbbScenarioSpec(BaseScenarioSpec):
    mode: OperatingMode = "discharge"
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

    @model_validator(mode="after")
    def _validate_sbb_scenario(self) -> SbbScenarioSpec:
        if not (0.0 <= self.initial_duty_buck <= 1.0):
            raise ValueError("initial_duty_buck must be within [0, 1]")
        if not (0.0 <= self.initial_duty_boost <= 1.0):
            raise ValueError("initial_duty_boost must be within [0, 1]")
        return self


SBB_4SWITCH_SCHEMA = TopologySchemaBundle(
    topology="sbb_4switch",
    electrical_model=SbbElectricalSpec,
    plant_model=SbbPlantNominalSpec,
    control_model=SbbControlSpec,
    profile_model=SbbComponentProfileSpec,
    scenario_model=SbbScenarioSpec,
    protection_model=None,
)
