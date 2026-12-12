from pathlib import Path
from typing import Any
import numpy as np
from lab.core.registry import get_plugin
from lab.core.schema import load_project
from lab.core.signals import decimate_envelope, steady_window_stats
from lab.core.simba import export_design, run_transient
from lab.features.transient.contract import TransientRequest, TransientResponse, WaveformTrace
from lab.plugins.analysis.reaction_time import cycle_average_waveform, measure_waveform_reaction
import lab.plugins.component.capacitor
import lab.plugins.component.diode
import lab.plugins.component.inductor
import lab.plugins.component.mosfet
import lab.plugins.component.shunt
from lab.plugins.controller.c_firmware import amalgamate_for_simba
from lab.plugins.topology.buck_nonsync import build_buck_netlist, render_buck_svg


def run_transient_worker(project_dir: Path, params: dict[str, Any]) -> dict[str, Any]:
    req = TransientRequest.model_validate(params)
    return run_transient_feature(project_dir, req).model_dump(mode="json")


def run_transient_feature(
    project_dir: Path,
    req: TransientRequest,
    export_dir: Path | None = None,
) -> TransientResponse:
    bundle = load_project(project_dir)
    spec = bundle.spec
    if req.parts not in bundle.components.profiles:
        raise KeyError("unknown component profile: " + req.parts)
    profile = bundle.components.profiles[req.parts]

    preset_key = "open_loop_ideal" if req.control == "open_loop" else (
        "closed_loop_real" if req.parts == "selected" else "closed_loop_ideal"
    )
    preset = bundle.scenarios.presets.get(preset_key) or bundle.scenarios.presets.get("open_loop_ideal")
    vin_v = req.vin_v if req.vin_v is not None else (preset.vin_v if preset else spec.input.nom_v)
    temp_c = req.temp_c if req.temp_c is not None else (preset.temp_c if preset else spec.thermal.temperatures_c[0])
    fault_start_s = req.fault_start_s if req.fault_start_s is not None else (preset.fault_start_s if preset and preset.fault_start_s is not None else 0.005)

    if req.control == "firmware":
        duty = spec.output.max_duty
        end_time_s = req.end_time_s if req.end_time_s is not None else (preset.end_time_s if preset else 0.060)
        load_ohm = spec.output.nom_load_ohm
        iout_a = vin_v * duty / load_ohm
        fault_events, iref_target = _build_fault_events(spec, vin_v, req.fault_type, fault_start_s, end_time_s)
        firmware_code = amalgamate_for_simba(project_dir, quantize=req.quantize, parts=req.parts)
        fault_label = req.fault_type
    else:
        duty = req.duty if req.duty is not None else (preset.duty if preset else 0.5)
        end_time_s = req.end_time_s if req.end_time_s is not None else (preset.end_time_s if preset else 0.005)
        if req.iout_a is not None:
            iout_a = req.iout_a
            vout_est = max(0.5, vin_v * duty)
            load_ohm = vout_est / iout_a
        else:
            load_ohm = preset.load_ohm if preset else spec.output.nom_load_ohm
            iout_a = max(0.0, vin_v * duty / load_ohm)
        fault_events = None
        iref_target = 0.0
        firmware_code = ""
        fault_label = "none"

    resolved = _resolve_component_params(spec, profile, temp_c)
    netlist = build_buck_netlist(
        spec=spec,
        profile=profile,
        vin_v=vin_v,
        load_ohm=load_ohm,
        duty=duty,
        temp_c=temp_c,
        end_time_s=end_time_s,
        control_mode=req.control,
        firmware_code=firmware_code,
        fault_events=fault_events,
        resolved_params=resolved,
        name=f"{bundle.name}_{req.control}_{req.parts}",
    )

    sim = run_transient(netlist, export_dir=export_dir)
    signals = sim["signals"]
    traces: dict[str, WaveformTrace] = {}
    for key, sig in signals.items():
        ts, vs = decimate_envelope(sig.time_s, sig.values, req.max_points)
        traces[key] = WaveformTrace(key=key, unit=sig.unit, time_s=ts, values=vs)

    t_steady = 0.85 * end_time_s
    il_stats = steady_window_stats(signals["i_l"].time_s, signals["i_l"].values, t_steady)
    vout_stats = steady_window_stats(signals["v_out"].time_s, signals["v_out"].values, t_steady)
    vsw_stats = steady_window_stats(signals["v_sw"].time_s, signals["v_sw"].values, t_steady)

    svg = render_buck_svg(spec, profile, vin_v, load_ohm, duty, control_mode=req.control)
    metrics: dict[str, float] = {
        "vout_mean_v": vout_stats["mean"],
        "vout_ripple_v": vout_stats["pp"],
        "il_mean_a": il_stats["mean"],
        "delta_il_a": il_stats["pp"],
        "il_peak_a": il_stats["max"],
        "vsw_peak_v": vsw_stats["max"],
    }
    if req.control == "firmware":
        peak_all = float(np.max(signals["i_l"].values))
        final_state = float(signals["state"].values[-1]) if "state" in signals else 0.0
        metrics["peak_i_a"] = peak_all
        metrics["final_state"] = final_state
        if iref_target > 0.0:
            ts = 1.0 / spec.control.control_hz
            if req.fault_type == "short":
                win_end = min(end_time_s - ts, fault_start_s + spec.protection.detection_window_s + spec.protection.phase_one.duration_s)
            elif req.fault_type == "85a":
                win_end = min(end_time_s - ts, fault_start_s + spec.protection.detection_window_s + spec.protection.phase_two.duration_s)
            else:
                win_end = min(end_time_s - ts, fault_start_s + spec.protection.detection_window_s + spec.protection.phase_three.duration_s)
            t_grid, i_avg = cycle_average_waveform(
                signals["i_l"].time_s,
                signals["i_l"].values,
                fault_start_s,
                win_end,
                1.0 / spec.power_stage.fsw_hz,
            )
            rx = measure_waveform_reaction(
                t_grid,
                i_avg,
                fault_start_s,
                win_end,
                iref_target,
                spec.targets.reaction_band_fraction,
            )
            metrics["iref_target_a"] = iref_target
            metrics["reaction_ms"] = (rx * 1000.0) if rx is not None else -1.0
            metrics["settled_i_a"] = float(i_avg[-1]) if len(i_avg) > 0 else il_stats["mean"]

    return TransientResponse(
        ok=True,
        control=req.control,
        parts=req.parts,
        vin_v=vin_v,
        iout_a=iout_a,
        load_ohm=load_ohm,
        duty=duty,
        temp_c=temp_c,
        fault_type=fault_label,
        wall_time_s=float(sim["wall_time_s"]),
        schematic_svg=svg,
        traces=traces,
        metrics=metrics,
    )


def export_transient_slide(project_dir: Path, slide_id: str, out_dir: Path) -> dict[str, str]:
    bundle = load_project(project_dir)
    slide = next((s for s in bundle.deck.slides if s.id == slide_id), None)
    if slide is None:
        raise KeyError("unknown slide: " + slide_id)
    cfg = slide.config
    control = str(cfg.get("control", "open_loop"))
    parts = str(cfg.get("parts", "ideal"))
    profile = bundle.components.profiles[parts]
    preset = bundle.scenarios.presets.get(slide_id) or bundle.scenarios.presets["open_loop_ideal"]
    firmware_code = amalgamate_for_simba(project_dir, quantize=False, parts=parts) if control == "firmware" else ""
    preset_fault_start = preset.fault_start_s if preset.fault_start_s is not None else 0.005
    fault_events, _ = (
        _build_fault_events(bundle.spec, preset.vin_v, "short", preset_fault_start, preset.end_time_s)
        if control == "firmware"
        else (None, 0.0)
    )
    resolved = _resolve_component_params(bundle.spec, profile, preset.temp_c)
    netlist = build_buck_netlist(
        spec=bundle.spec,
        profile=profile,
        vin_v=preset.vin_v,
        load_ohm=preset.load_ohm,
        duty=preset.duty,
        temp_c=preset.temp_c,
        end_time_s=preset.end_time_s,
        control_mode=control,
        firmware_code=firmware_code,
        fault_events=fault_events,
        resolved_params=resolved,
        name=f"{bundle.name}_{slide_id}",
    )
    return export_design(netlist, out_dir)


def _resolve_component_params(spec: Any, profile: Any, temp_c: float) -> dict[str, float]:
    merged: dict[str, float] = {}
    for role in ("mosfet", "diode", "inductor", "capacitor", "shunt"):
        fn = get_plugin("component", role)["evaluate"]
        merged.update(fn(spec, profile, temp_c))
    return merged


def _build_fault_events(
    spec: Any,
    vin_v: float,
    fault_type: str,
    fault_start_s: float,
    end_time_s: float = 0.0,
) -> tuple[list[dict[str, Any]] | None, float]:
    if fault_type == "none":
        return None, 0.0
    p1 = spec.protection.phase_one.duration_s
    p2 = spec.protection.phase_two.duration_s
    p3 = spec.protection.phase_three.duration_s
    if fault_type == "short":
        r_target = spec.protection.short_test_resistance_ohm
        iref = spec.protection.phase_one.current_a
        phase_total_s = p1 + p2 + p3
    elif fault_type == "85a":
        i_85 = spec.protection.phase_two.current_a + spec.output.nom_current_a + 5
        r_target = vin_v / i_85
        iref = spec.protection.phase_two.current_a
        phase_total_s = p2 + p3
    elif fault_type == "45a":
        i_45 = spec.protection.phase_three.current_a + spec.output.nom_current_a - 5
        r_target = vin_v / i_45
        iref = spec.protection.phase_three.current_a
        phase_total_s = p3
    else:
        raise KeyError("unknown fault_type: " + fault_type)

    t_edge = max(0.0, fault_start_s - 1e-7)
    events = [(0.0, 0.0), (t_edge, 0.0), (fault_start_s, 1.0)]
    if end_time_s > 1.0:
        t_clear = fault_start_s + spec.protection.detection_window_s + phase_total_s + 0.010
        if t_clear < end_time_s - 0.001:
            events.extend([(t_clear - 1e-7, 1.0), (t_clear, 0.0)])
    return [
        {
            "name": f"flt_{fault_type}",
            "r_target_ohm": r_target,
            "events": events,
        }
    ], iref
