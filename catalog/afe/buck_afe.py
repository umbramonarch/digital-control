from __future__ import annotations

from catalog.common import RailCursor
from powersim.ir import CircuitBuilder, GateBus, PowerBus, SenseBus
from powersim.schema import ProjectSpec, StageSpec


def build_buck_afe(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    power_bus: PowerBus,
) -> tuple[SenseBus, GateBus]:
    profile = spec.component_profiles[stage.component_profile]
    electrical = spec.electrical
    protection = spec.protection
    control = spec.control
    sampling_zero = float(control.continuous_sampling_time)
    fsw = float(electrical.switching_frequency_hz)
    oc_on = float(protection.hardware_comparator_on_current_a)
    oc_release = float(protection.hardware_comparator_release_current_a)
    oc_center = (oc_on + oc_release) * 0.5
    oc_width = oc_on - oc_release

    layout = power_bus.metadata.get("layout", {})
    rail_y = int(layout.get("rail_y", 24))
    x_vbus_probe = int(layout.get("x_vbus_probe", 34))
    x_afe_start = int(layout.get("x_afe_start", 116))
    x_vout_probe = int(layout.get("x_vout_probe", 150))
    ctrl_y = int(layout.get("control_y", 80))

    has_shunt_l = float(profile.shunt_inductance_h) > 0.0
    shunt_series = builder.power("shunt_series", style="wire")
    shunt_probe = builder.power("shunt_probe", style="wire") if has_shunt_l else shunt_series
    raw_il = builder.net("raw_current")
    raw_vin = builder.net("raw_vin")
    raw_vout = builder.net("raw_vout")
    avg_il = builder.net("avg_current")
    avg_vin = builder.net("avg_vin")
    avg_vout = builder.net("avg_vout")

    inductor_out = power_bus.node("inductor_out")
    vbus = power_bus.port("vbus")
    vout = power_bus.port("vout")
    vin_v = power_bus.initial("vin_v")
    initial_vout_v = power_bus.initial("vout_v")
    initial_il_a = power_bus.initial("il_a")
    gate_target_device, gate_target_pin = power_bus.gate_target("main")

    rail = RailCursor(x_afe_start, rail_y, series_gap=4)
    rail.place_series(builder, "R_shunt", "resistor", {"Value": profile.shunt_resistance_ohm}, pins={"P": inductor_out, "N": shunt_series}, section="afe")
    if has_shunt_l:
        rail.place_series(builder, "L_shunt", "inductor", {"Value": profile.shunt_inductance_h, "Iinit": initial_il_a}, pins={"P": shunt_series, "N": shunt_probe}, section="afe")
    rail.place_series(builder, "I_probe", "current_probe", {"Gain": control.current_probe_gain, "SamplingTime": sampling_zero}, pins={"P": shunt_probe, "N": vout, "Out": raw_il}, width=4, section="afe")

    builder.add_device("VP_in", "voltage_probe", {"Gain": control.voltage_probe_gain, "SamplingTime": sampling_zero}, pins={"P": vbus, "Out": raw_vin}, position=(x_vbus_probe + 2, rail_y - 10), anchor_pin="P", section="afe")
    builder.add_device("VP_out", "voltage_probe", {"Gain": control.voltage_probe_gain, "SamplingTime": sampling_zero}, pins={"P": vout, "Out": raw_vout}, position=(x_vout_probe + 2, rail_y - 10), anchor_pin="P", section="afe")

    builder.add_device("AVG_iL", "average", {"Frequency": fsw, "Initial": initial_il_a, "SamplingTime": sampling_zero}, pins={"In": raw_il, "Out": avg_il}, position=(16, ctrl_y), anchor_pin="In", section="afe")
    builder.add_device("AVG_vin", "average", {"Frequency": fsw, "Initial": vin_v, "SamplingTime": sampling_zero}, pins={"In": raw_vin, "Out": avg_vin}, position=(16, ctrl_y + 12), anchor_pin="In", section="afe")
    builder.add_device("AVG_vout", "average", {"Frequency": fsw, "Initial": initial_vout_v, "SamplingTime": sampling_zero}, pins={"In": raw_vout, "Out": avg_vout}, position=(16, ctrl_y + 24), anchor_pin="In", section="afe")

    duty_net = builder.net("duty_command")
    enable_net = builder.net("enable_command")
    pwm_freq = builder.net("pwm_frequency")
    pwm_phase = builder.net("pwm_phase_shift")
    pwm_raw = builder.net("pwm_raw")
    pwm_enabled = builder.net("pwm_enabled")
    oc_thresh = builder.net("oc_threshold")
    oc_trip = builder.net("oc_trip")
    oc_release_net = builder.net("oc_release")

    x_pwm = 160
    builder.add_device("K_PWM_FREQ", "constant", {"Value": fsw, "SamplingTime": sampling_zero}, pins={"Out": pwm_freq}, position=(x_pwm, ctrl_y - 4), anchor_pin="Out", section="afe")
    builder.add_device("K_PWM_PHASE", "constant", {"Value": control.pwm_carrier_phase_shift, "SamplingTime": sampling_zero}, pins={"Out": pwm_phase}, position=(x_pwm, ctrl_y + 4), anchor_pin="Out", section="afe")
    builder.add_device("PWM_gen", "controlled_pwm_generator", {"SamplingTime": sampling_zero}, pins={"Frequency": pwm_freq, "PhaseShift": pwm_phase, "DutyCycle": duty_net, "Out": pwm_raw}, position=(x_pwm + 14, ctrl_y - 4), anchor_pin="Frequency", section="afe")
    builder.add_device("AND_pwm_enable", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_raw, "In2": enable_net, "Out": pwm_enabled}, position=(x_pwm + 36, ctrl_y), anchor_pin="In1", section="afe")

    builder.add_device("K_OC", "constant", {"Value": oc_center, "SamplingTime": sampling_zero}, pins={"Out": oc_thresh}, position=(x_pwm, ctrl_y + 28), anchor_pin="Out", section="afe")
    builder.add_device("CMP_oc", "hysteresis_comparator", {"Hysteresis": oc_width, "SamplingTime": sampling_zero}, pins={"In1": raw_il, "In2": oc_thresh, "Out": oc_trip}, position=(x_pwm + 14, ctrl_y + 24), anchor_pin="In1", section="afe")
    builder.add_device("NOT_oc", "not_gate", {"SamplingTime": sampling_zero}, pins={"In": oc_trip, "Out": oc_release_net}, position=(x_pwm + 36, ctrl_y + 24), anchor_pin="In", section="afe")

    if profile.include_gate_drive_dynamics:
        gate_unfiltered = builder.net("gate_command_unfiltered")
        gate_cmd = builder.net("gate_command")
        builder.add_device("AND_gate_oc", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_enabled, "In2": oc_release_net, "Out": gate_unfiltered}, position=(x_pwm + 56, ctrl_y + 10), anchor_pin="In1", section="afe")
        builder.add_device("GATE_DRIVE", "first_order_transfer_function", {"K": 1.0, "Tau": profile.gate_drive_time_constant_s, "SamplingTime": sampling_zero}, pins={"In": gate_unfiltered, "Out": gate_cmd}, position=(x_pwm + 72, ctrl_y + 12), anchor_pin="In", section="afe")
        x_scope_gate = x_pwm + 96
    else:
        gate_cmd = builder.net("gate_command")
        builder.add_device("AND_gate_oc", "and_gate", {"SamplingTime": sampling_zero}, pins={"In1": pwm_enabled, "In2": oc_release_net, "Out": gate_cmd}, position=(x_pwm + 56, ctrl_y + 10), anchor_pin="In1", section="afe")
        x_scope_gate = x_pwm + 80

    builder.connect(gate_cmd, gate_target_device, gate_target_pin)
    builder.add_device("SCOPE_gate", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": gate_cmd}, position=(x_scope_gate, ctrl_y + 12), anchor_pin="In", section="afe")
    builder.add_signal("gate", "SCOPE_gate - Value", "1")

    if stage.include_stress_signals:
        diag_y = int(layout.get("diag_y", 132))
        builder.add_device("SCOPE_raw_iL", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": raw_il}, position=(124, diag_y), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_oc_trip", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": oc_trip}, position=(152, diag_y), anchor_pin="In", section="afe")
        builder.add_device("SCOPE_oc_release", "control_scope", {"SamplingTime": sampling_zero}, pins={"In": oc_release_net}, position=(180, diag_y), anchor_pin="In", section="afe")
        builder.add_signal("raw_current", "SCOPE_raw_iL - Value", "A")
        builder.add_signal("hardware_oc_trip", "SCOPE_oc_trip - Value", "1")
        builder.add_signal("hardware_oc_release", "SCOPE_oc_release - Value", "1")

    return (
        SenseBus(
            nets={"raw_il": raw_il, "avg_il": avg_il, "avg_vin": avg_vin, "avg_vout": avg_vout},
            metadata={"control_y": ctrl_y},
        ),
        GateBus(channels={"duty": duty_net, "enable": enable_net}),
    )
