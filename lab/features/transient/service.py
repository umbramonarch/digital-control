from pathlib import Path
from typing import Any
from lab.core.schema import load_project
from lab.core.signals import decimate_envelope, steady_window_stats
from lab.core.simba import export_design, run_transient
from lab.plugins.topology.buck_nonsync import build_buck_netlist, render_buck_svg
from lab.features.transient.contract import TransientRequest, TransientResponse, WaveformTrace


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

    preset = bundle.scenarios.presets.get("open_loop_ideal")
    vin_v = req.vin_v if req.vin_v is not None else (preset.vin_v if preset else spec.input.nom_v)
    duty = req.duty if req.duty is not None else (preset.duty if preset else 0.5)
    temp_c = req.temp_c if req.temp_c is not None else spec.thermal.temperatures_c[0]
    end_time_s = req.end_time_s if req.end_time_s is not None else (preset.end_time_s if preset else 0.005)

    if req.iout_a is not None:
        iout_a = req.iout_a
        vout_est = max(0.5, vin_v * duty)
        load_ohm = vout_est / iout_a
    else:
        load_ohm = preset.load_ohm if preset else spec.output.nom_load_ohm
        iout_a = max(0.0, vin_v * duty / load_ohm)

    netlist = build_buck_netlist(
        spec=spec,
        profile=profile,
        vin_v=vin_v,
        load_ohm=load_ohm,
        duty=duty,
        temp_c=temp_c,
        end_time_s=end_time_s,
        control_mode=req.control,
        name=f"{bundle.name}_{req.control}_{req.parts}",
    )

    sim = run_transient(netlist, export_dir=export_dir)
    signals = sim["signals"]
    traces: dict[str, WaveformTrace] = {}
    for key, sig in signals.items():
        ts, vs = decimate_envelope(sig.time_s, sig.values, req.max_points)
        traces[key] = WaveformTrace(key=key, unit=sig.unit, time_s=ts, values=vs)

    t_steady = 0.8 * end_time_s
    il_stats = steady_window_stats(signals["i_l"].time_s, signals["i_l"].values, t_steady)
    vout_stats = steady_window_stats(signals["v_out"].time_s, signals["v_out"].values, t_steady)
    vsw_stats = steady_window_stats(signals["v_sw"].time_s, signals["v_sw"].values, t_steady)

    svg = render_buck_svg(spec, profile, vin_v, load_ohm, duty, control_mode=req.control)
    metrics = {
        "vout_mean_v": vout_stats["mean"],
        "vout_ripple_v": vout_stats["pp"],
        "il_mean_a": il_stats["mean"],
        "delta_il_a": il_stats["pp"],
        "il_peak_a": il_stats["max"],
        "vsw_peak_v": vsw_stats["max"],
    }
    return TransientResponse(
        ok=True,
        control=req.control,
        parts=req.parts,
        vin_v=vin_v,
        iout_a=iout_a,
        load_ohm=load_ohm,
        duty=duty,
        temp_c=temp_c,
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
    netlist = build_buck_netlist(
        spec=bundle.spec,
        profile=profile,
        vin_v=preset.vin_v,
        load_ohm=preset.load_ohm,
        duty=preset.duty,
        temp_c=preset.temp_c,
        end_time_s=preset.end_time_s,
        control_mode=control,
        name=f"{bundle.name}_{slide_id}",
    )
    return export_design(netlist, out_dir)
