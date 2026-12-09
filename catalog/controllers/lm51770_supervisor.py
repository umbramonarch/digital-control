from __future__ import annotations

from pathlib import Path

from catalog.common import ORIENT_HORIZ, piecewise_points
from powersim.ir import CircuitBuilder, GateBus, SenseBus
from powersim.schema import ProjectSpec, ScenarioSpec, StageSpec


def _initial_select(scenario: ScenarioSpec) -> float:
    if "initial_mode_code" in scenario.params:
        return float(scenario.params["initial_mode_code"])
    if scenario.mode == "discharge":
        return 2.0
    return 1.0


def build_lm51770_supervisor(
    builder: CircuitBuilder,
    spec: ProjectSpec,
    stage: StageSpec,
    scenario: ScenarioSpec,
    sense_bus: SenseBus,
    gate_bus: GateBus,
    project_root: Path,
) -> None:
    _ = (stage, project_root)
    ctrl = spec.control
    extra = ctrl.extra
    sampling_zero = float(ctrl.continuous_sampling_time)
    vcc_supply = float(extra["ic_vcc_supply_v"])
    gnd = sense_bus.net("agnd")

    dtrk = gate_bus.channel("dtrk")
    mode = gate_bus.channel("mode")
    sync = gate_bus.channel("sync")

    dtrk_pwm = builder.net("sup_dtrk_pwm", style="wire")
    dtrk_vcc = builder.net("sup_dtrk_vcc", style="wire")
    dtrk_sel = builder.net("sup_dtrk_sel", style="wire")
    dtrk_out = builder.net("sup_dtrk_out", style="wire")

    builder.add_device(
        "SQ_DTRK",
        "square_wave",
        {
            "Amplitude": vcc_supply,
            "DutyCycle": extra["dtrk_charge_duty"],
            "Frequency": extra["dtrk_pwm_frequency_hz"],
            "Offset": 0.0,
            "PhaseShift": ctrl.pwm_carrier_phase_shift,
            "SamplingTime": sampling_zero,
        },
        pins={"Out": dtrk_pwm},
        position=(150, 78),
        rotation=ORIENT_HORIZ,
        anchor_pin="Out",
        section="control",
    )
    builder.add_device(
        "K_DTRK_VCC",
        "constant",
        {"Value": extra["dtrk_discharge_level_v"], "SamplingTime": sampling_zero},
        pins={"Out": dtrk_vcc},
        position=(150, 84),
        rotation=ORIENT_HORIZ,
        anchor_pin="Out",
        section="control",
    )
    select_matrix = piecewise_points(
        _initial_select(scenario),
        scenario.mode_events,
        ctrl.event_edge_s,
        scenario.end_time_s,
        ctrl.piecewise_hold_extension_s,
    )
    builder.add_device(
        "PWL_DTRK_SEL",
        "piecewise_linear",
        {"TimeValueMatrix": select_matrix, "SamplingTime": sampling_zero},
        pins={"Out": dtrk_sel},
        position=(156, 92),
        rotation=ORIENT_HORIZ,
        anchor_pin="Out",
        section="control",
    )
    builder.add_device(
        "MUX_DTRK",
        "signal_selector",
        {"NumberOfInputs": 2, "SamplingTime": sampling_zero},
        pins={"i1": dtrk_pwm, "i2": dtrk_vcc, "Selector": dtrk_sel, "Out": dtrk_out},
        position=(160, 80),
        rotation=ORIENT_HORIZ,
        anchor_pin="i1",
        section="control",
    )
    builder.add_device(
        "V_DTRK_DRV",
        "controlled_voltage_source",
        pins={"P": dtrk, "N": gnd, "In": dtrk_out},
        position=(176, 77),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="control",
    )

    mode_level = vcc_supply if str(extra["mode_strap"]) == "VCC" else 0.0
    builder.add_device(
        "V_MODE_STRAP",
        "dc_voltage_source",
        {"Voltage": mode_level},
        pins={"P": mode, "N": gnd},
        position=(176, 94),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="control",
    )

    sync_strap = str(scenario.params.get("sync_strap", extra["sync_strap"]))
    sync_level = vcc_supply if sync_strap == "VCC" else 0.0
    builder.add_device(
        "V_SYNC_STRAP",
        "dc_voltage_source",
        {"Voltage": sync_level},
        pins={"P": sync, "N": gnd},
        position=(188, 94),
        rotation=ORIENT_HORIZ,
        anchor_pin="P",
        section="control",
    )
