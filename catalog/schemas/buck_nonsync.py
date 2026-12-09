from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from powersim.plugins.contracts import TopologySchemaBundle
from powersim.schema.models import BaseScenarioSpec, McuQuantizationSpec, TimedEventSpec


class BuckElectricalSpec(BaseModel):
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
    def _validate_electrical(self) -> BuckElectricalSpec:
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


class BuckProtectionSpec(BaseModel):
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
    def _validate_protection(self) -> BuckProtectionSpec:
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


class BuckPlantNominalSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    output_inductance_h: float
    output_capacitance_f: float
    input_capacitance_f: float

    @model_validator(mode="after")
    def _validate_plant(self) -> BuckPlantNominalSpec:
        if self.output_inductance_h <= 0.0 or self.output_capacitance_f <= 0.0 or self.input_capacitance_f <= 0.0:
            raise ValueError("plant inductance and capacitances must be positive")
        return self


class BuckControlTuningSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    proportional_gain: float
    integral_gain: float


class BuckControlSpec(BaseModel):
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
    tuning: BuckControlTuningSpec
    mcu_quantization: McuQuantizationSpec | None = None


class BuckComponentProfileSpec(BaseModel):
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


class FaultBranchSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    resistance_ohm: float
    inductance_h: float | None = None
    events: tuple[TimedEventSpec, ...] = ()

    @model_validator(mode="after")
    def _validate_branch(self) -> FaultBranchSpec:
        if not self.id.strip():
            raise ValueError("fault branch id must be non-empty")
        if self.resistance_ohm <= 0.0:
            raise ValueError("fault branch resistance_ohm must be positive")
        if self.inductance_h is not None and self.inductance_h < 0.0:
            raise ValueError("fault branch inductance_h must be non-negative")
        return self


class BuckScenarioSpec(BaseScenarioSpec):
    input_voltage_v: float | None = None
    base_load_ohm: float | None = None
    initial_duty: float = 1.0
    initialize_from_duty: bool = True
    initial_output_voltage_v: float = 0.0
    initial_inductor_current_a: float = 0.0
    fault_resistance_ohm: float | None = None
    fault_inductance_h: float | None = None
    fault_events: tuple[TimedEventSpec, ...] = ()
    fault_branches: tuple[FaultBranchSpec, ...] = ()
    duty_events: tuple[TimedEventSpec, ...] = ()


BUCK_NONSYNC_SCHEMA = TopologySchemaBundle(
    topology="buck_nonsync",
    electrical_model=BuckElectricalSpec,
    plant_model=BuckPlantNominalSpec,
    control_model=BuckControlSpec,
    profile_model=BuckComponentProfileSpec,
    scenario_model=BuckScenarioSpec,
    protection_model=BuckProtectionSpec,
)
