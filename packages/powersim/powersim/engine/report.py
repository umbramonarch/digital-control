from __future__ import annotations

import json
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import plotly.graph_objects as go
from jinja2 import Environment, FileSystemLoader, select_autoescape
from plotly.offline import get_plotlyjs
from plotly.subplots import make_subplots

from powersim.analysis.thermal_math import compute_conducted_emi_fft
from powersim.datasheets.loader import load_datasheet, validate_datasheet_dir
from powersim.datasheets.query import datasheet_summary
from powersim.engine.analysis_runner import (
    find_all_latest_suite_runs,
    load_cached_report,
    run_control_analysis,
    run_thermal_analysis,
    run_wca_analysis,
)
from powersim.engine.calculator_runner import run_calculator
from powersim.schema.loader import lockfile_payload
from powersim.schema.models import ProjectBundle
from powersim.hardware.netlist import spec_sha256


def _git_head_short(repo_root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except OSError:
        pass
    return "unknown"


def _fig_div(fig: go.Figure, height: int) -> str:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin={"l": 55, "r": 25, "t": 45, "b": 42},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.0 + float(1) / float(50), "x": 0.0},
    )
    return fig.to_html(full_html=False, include_plotlyjs=False)


def _chart_control_bode(control_data: dict[str, Any] | None) -> str | None:
    if not control_data or not control_data.get("cases"):
        return None
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=float(1) / float(10),
        subplot_titles=("Open-Loop / Compensated Loop Gain (dB)", "Unwrapped Phase (deg)"),
    )
    for case in control_data["cases"]:
        bode = case.get("bode")
        if not bode:
            continue
        fig.add_trace(
            go.Scatter(x=bode["frequencies_hz"], y=bode["magnitude_db"], name=case["name"]),
            row=1,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=bode["frequencies_hz"],
                y=bode["phase_deg"],
                name=case["name"] + " phase",
                showlegend=False,
            ),
            row=2,
            col=1,
        )
    fig.update_xaxes(type="log", title_text="Frequency (Hz)", row=2, col=1)
    fig.update_yaxes(title_text="Magnitude (dB)", row=1, col=1)
    fig.update_yaxes(title_text="Phase (deg)", row=2, col=1)
    return _fig_div(fig, 480)


def _chart_middlebrook(control_data: dict[str, Any] | None) -> str | None:
    if not control_data or not control_data.get("middlebrook"):
        return None
    mb = control_data["middlebrook"]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=mb["frequencies_hz"], y=mb["z_out_mag_ohm"], name="|Z_out| EMI Filter (Ohm)")
    )
    fig.add_trace(
        go.Scatter(x=mb["frequencies_hz"], y=mb["z_in_mag_ohm"], name="|Z_in| Converter (Ohm)")
    )
    fig.update_xaxes(type="log", title_text="Frequency (Hz)")
    fig.update_yaxes(type="log", title_text="Impedance Magnitude (Ohm)")
    fig.update_layout(title="Middlebrook Input Filter Impedance Interaction")
    return _fig_div(fig, 320)


def _chart_ac_overlay(
    ac_sweep: dict[str, Any] | None,
    control_data: dict[str, Any] | None,
) -> str | None:
    if not ac_sweep or not ac_sweep.get("simba"):
        return None
    simba_ac = ac_sweep["simba"]
    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=float(1) / float(10),
        subplot_titles=("Plant Magnitude: SIMBA ACSweep vs Analytical", "Plant Phase (deg)"),
    )
    fig.add_trace(
        go.Scatter(
            x=simba_ac["frequencies_hz"],
            y=simba_ac["magnitude_db"],
            mode="markers+lines",
            name="SIMBA ACSweep",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=simba_ac["frequencies_hz"],
            y=simba_ac["phase_deg"],
            mode="markers+lines",
            name="SIMBA Phase",
            showlegend=False,
        ),
        row=2,
        col=1,
    )
    ref = (ac_sweep.get("analytical") or control_data or {}).get("plant_open_loop_bode")
    if ref:
        fig.add_trace(
            go.Scatter(x=ref["frequencies_hz"], y=ref["magnitude_db"], name="Analytical Ref"),
            row=1,
            col=1,
        )
        fig.add_trace(
            go.Scatter(
                x=ref["frequencies_hz"],
                y=ref["phase_deg"],
                name="Analytical Phase",
                showlegend=False,
            ),
            row=2,
            col=1,
        )
    fig.update_xaxes(type="log", title_text="Frequency (Hz)", row=2, col=1)
    fig.update_yaxes(title_text="Magnitude (dB)", row=1, col=1)
    fig.update_yaxes(title_text="Phase (deg)", row=2, col=1)
    return _fig_div(fig, 460)


def _chart_waveforms(suite_runs: dict[str, Path]) -> str | None:
    picked_traces: list[tuple[str, str, np.ndarray, np.ndarray]] = []
    max_pts = 500
    for suite_id in ("open_loop", "smoke", "classification", "stress"):
        run_dir = suite_runs.get(suite_id)
        if run_dir is None:
            continue
        runs_subdir = run_dir / "runs"
        if not runs_subdir.is_dir():
            continue
        for scen_dir in sorted(runs_subdir.iterdir())[:2]:
            npz_path = scen_dir / "waveforms.npz"
            idx_path = scen_dir / "signals_index.json"
            if not npz_path.is_file() or not idx_path.is_file():
                continue
            idx = json.loads(idx_path.read_text(encoding="utf-8"))
            with np.load(npz_path) as archive:
                for sig_key in ("bus_voltage", "output_voltage", "inductor_current", "battery_current"):
                    if sig_key not in idx:
                        continue
                    t_arr = np.asarray(archive[idx[sig_key]["time_key"]], dtype=float)
                    y_arr = np.asarray(archive[idx[sig_key]["values_key"]], dtype=float)
                    if len(t_arr) > max_pts:
                        step = max(1, len(t_arr) // max_pts)
                        t_arr = t_arr[::step]
                        y_arr = y_arr[::step]
                    picked_traces.append((f"{suite_id}/{scen_dir.name}", sig_key, t_arr, y_arr))
        if len(picked_traces) >= 8:
            break

    if not picked_traces:
        return None
    fig = go.Figure()
    for label, sig_key, t_arr, y_arr in picked_traces[:8]:
        fig.add_trace(
            go.Scatter(x=t_arr * float(1000), y=y_arr, name=f"{label}: {sig_key}")
        )
    fig.update_layout(
        title="SIMBA Simulation Waveforms Across Progression Suites",
        xaxis_title="Time (ms)",
        yaxis_title="Amplitude (V / A)",
    )
    return _fig_div(fig, 360)


def _chart_thermal(thermal_data: dict[str, Any] | None) -> str | None:
    if not thermal_data or not thermal_data.get("curves"):
        return None
    fig = go.Figure()
    for curve in thermal_data["curves"]:
        fig.add_trace(
            go.Scatter(
                x=np.asarray(curve["time_s"], dtype=float) * float(1000),
                y=curve["t_j_c"],
                name=curve["label"],
            )
        )
    fig.update_layout(
        title="Foster Transient Junction Temperature Rise Across Ambient Corners",
        xaxis_title="Time (ms)",
        yaxis_title="Junction Temperature (deg C)",
    )
    return _fig_div(fig, 350)


def _chart_emi_fft(thermal_data: dict[str, Any] | None) -> str | None:
    if not thermal_data:
        return None
    emi = thermal_data.get("emi_fft")
    if not emi or not emi.get("available"):
        return None
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(x=emi["frequencies_hz"], y=emi["spectrum_dbua"], name="Simulated Spectrum (dBuA)")
    )
    fig.add_trace(
        go.Scatter(
            x=emi["frequencies_hz"],
            y=emi["mask_dbua"],
            name="CISPR Limit Mask (dBuA)",
            line={"dash": "dash"},
        )
    )
    fig.update_xaxes(type="log", title_text="Frequency (Hz)")
    fig.update_yaxes(title_text="Magnitude (dBuA)")
    fig.update_layout(title="Conducted Emission FFT vs. CISPR 25 Mask")
    return _fig_div(fig, 340)


def _chart_wca(wca_data: dict[str, Any] | None) -> str | None:
    if not wca_data or not wca_data.get("summary"):
        return None
    summary = wca_data["summary"]
    mc = summary.get("monte_carlo", {})
    tornado = summary.get("tornado", {})
    if not mc:
        return None
    primary_metric = next(iter(mc.keys()))
    samples = mc[primary_metric].get("samples", [])
    sens = tornado.get(primary_metric, [])[:8]

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=(
            f"Monte Carlo Distribution: {primary_metric}",
            f"Tornado Sensitivity (Spearman rho): {primary_metric}",
        ),
    )
    fig.add_trace(go.Histogram(x=samples, nbinsx=24, name="MC Samples"), row=1, col=1)
    if sens:
        fig.add_trace(
            go.Bar(
                x=[item["spearman_rho"] for item in reversed(sens)],
                y=[item["parameter"] for item in reversed(sens)],
                orientation="h",
                name="Rank Corr",
            ),
            row=1,
            col=2,
        )
    fig.update_xaxes(title_text=primary_metric, row=1, col=1)
    fig.update_xaxes(title_text="Spearman rho", row=1, col=2)
    return _fig_div(fig, 360)


def _build_notebook(project: str, repo_root: Path, artifact_root: Path) -> dict[str, Any]:
    code_1 = "\n".join([
        "import json",
        "from pathlib import Path",
        "import numpy as np",
        "",
        f"project = {json.dumps(project)}",
        f"repo_root = Path({json.dumps(str(repo_root))})",
        f"artifact_root = Path({json.dumps(str(artifact_root))})",
        'data_path = repo_root / "projects" / project / "reports" / f"{project}_dossier_data.json"',
        'data = json.loads(data_path.read_text(encoding="utf-8"))',
        'print("Loaded dossier keys:", sorted(data.keys()))',
    ])
    code_2 = "\n".join([
        'reports_dir = artifact_root / "reports" / project',
        'for name in ("control_analysis.json", "ac_sweep.json", "thermal_report.json", "wca_report.json"):',
        "    p = reports_dir / name",
        "    if p.is_file():",
        '        print(name, "->", "OK")',
    ])
    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python", "version": "3.12"},
        },
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": [f"# {project} Interactive Waveform & Analysis Companion\n"],
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": [code_1 + "\n"],
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": [code_2 + "\n"],
            },
        ],
    }


def _collect_sim_suites(suite_runs: dict[str, Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for suite_id, run_dir in sorted(suite_runs.items()):
        verdict_file = run_dir / "aggregate" / "verdict.json"
        payload = json.loads(verdict_file.read_text(encoding="utf-8"))
        results = payload.get("results", [])
        passed_count = sum(1 for r in results if r.get("verdict") == "pass")
        wall_time = sum(float(r.get("execution", {}).get("wall_time_s", 0.0)) for r in results)
        rows.append(
            {
                "suite": suite_id,
                "overall": str(payload.get("overall", "unknown")),
                "passed_count": passed_count,
                "total_count": len(results),
                "wall_time_s": wall_time,
            }
        )
    return rows


def generate_design_dossier(
    bundle: ProjectBundle,
    repo_root: Path,
    calculate_fn: Callable[..., dict[str, Any]] | None = None,
    out_dir: Path | None = None,
    with_notebook: bool = False,
    artifact_root: Path = Path("artifacts"),
) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    art_root = Path(artifact_root).resolve()
    target_dir = Path(out_dir).resolve() if out_dir else (bundle.root / "reports")
    target_dir.mkdir(parents=True, exist_ok=True)

    lock_payload = lockfile_payload(bundle)
    spec_hash = spec_sha256(lock_payload)
    git_commit = _git_head_short(root)

    ds_summary: dict[str, Any] | None = None
    if bundle.spec.datasheet_id:
        ds_dir = root / "datasheets" / bundle.spec.datasheet_id
        if (ds_dir / "manifest.json").is_file():
            ds_issues = validate_datasheet_dir(ds_dir, verify_sha256=True)
            ds = load_datasheet(ds_dir)
            ds_summary = dict(datasheet_summary(ds))
            ds_summary["issue_count"] = len(ds_issues)

    calc_data: dict[str, Any] | None = None
    calc_rows: list[dict[str, str]] = []
    if calculate_fn is not None and bundle.spec.calculator_plugin:
        calc_data = run_calculator(bundle, calculate_fn=calculate_fn, repo_root=root)
        for grp, val in calc_data.items():
            if grp in ("datasheet_summary", "calculator", "project_id", "datasheet_id", "datasheet_loaded"):
                continue
            if isinstance(val, dict):
                for sub_k, sub_v in list(val.items())[:10]:
                    calc_rows.append({"group": str(grp), "key": str(sub_k), "value": str(sub_v)})

    control_data = run_control_analysis(bundle, root, artifact_root=art_root)
    ac_sweep = load_cached_report(art_root, bundle.name, "ac_sweep.json")
    sil_data = load_cached_report(art_root, bundle.name, "verify_sil.json")
    thermal_data = run_thermal_analysis(bundle, root, artifact_root=art_root)
    wca_data = run_wca_analysis(bundle, root, mode="analytical", artifact_root=art_root)

    suite_runs = find_all_latest_suite_runs(art_root, bundle.name)
    sim_suites = _collect_sim_suites(suite_runs)

    if not (thermal_data.get("emi_fft") or {}).get("available"):
        emi_cfg = bundle.spec.analysis.get("emi_mask", {})
        if emi_cfg and suite_runs:
            for run_dir in suite_runs.values():
                runs_sub = run_dir / "runs"
                if not runs_sub.is_dir():
                    continue
                for scen_dir in sorted(runs_sub.iterdir()):
                    npz_p = scen_dir / "waveforms.npz"
                    idx_p = scen_dir / "signals_index.json"
                    if npz_p.is_file() and idx_p.is_file():
                        idx = json.loads(idx_p.read_text(encoding="utf-8"))
                        if "inductor_current" in idx:
                            with np.load(npz_p) as arc:
                                t_arr = arc[idx["inductor_current"]["time_key"]]
                                y_arr = arc[idx["inductor_current"]["values_key"]]
                                thermal_data["emi_fft"] = compute_conducted_emi_fft(
                                    t_arr,
                                    y_arr,
                                    emi_cfg["points_hz_dbua"],
                                )
                            break
                if (thermal_data.get("emi_fft") or {}).get("available"):
                    break

    spec_dump = bundle.spec.model_dump(mode="json")
    elec_dump = spec_dump.get("electrical", {})
    spec_rows: list[dict[str, str]] = []
    for k, v in elec_dump.items():
        if k != "extra":
            spec_rows.append({"key": str(k), "value": json.dumps(v) if isinstance(v, (dict, list)) else str(v)})

    locked_decisions: list[dict[str, str]] = []
    decisions_dict = bundle.spec.parameter_metadata.get("design_decisions_locked", {})
    if isinstance(decisions_dict, dict):
        for k, v in decisions_dict.items():
            locked_decisions.append({"key": str(k), "value": str(v)})

    scorecard: list[dict[str, str]] = [
        {
            "stage": "Stage 0",
            "name": "Spec & Lockfile Schema",
            "status": "PASS",
            "badge": "pass",
            "summary": f"topology={bundle.spec.topology}, suites={len(bundle.suites)}",
        },
        {
            "stage": "Stages 1-2",
            "name": "Datasheet & Component Sizing",
            "status": "PASS" if (ds_summary is None or ds_summary.get("issue_count", 0) == 0) else "FAIL",
            "badge": "pass" if (ds_summary is None or ds_summary.get("issue_count", 0) == 0) else "fail",
            "summary": f"datasheet={bundle.spec.datasheet_id or 'none'}, calculator={bundle.spec.calculator_plugin or 'none'}",
        },
        {
            "stage": "Stage 3",
            "name": "Analytical Control & Middlebrook",
            "status": "PASS" if control_data.get("ok") else "FAIL",
            "badge": "pass" if control_data.get("ok") else "fail",
            "summary": f"cases={len(control_data.get('cases', []))}, mb_margin={control_data.get('middlebrook', {}).get('min_margin_db', 0.0):.2f} dB",
        },
        {
            "stage": "Stage 5b",
            "name": "Direct C-SIL & Float32 Parity",
            "status": ("PASS" if sil_data.get("ok") else "FAIL") if sil_data else "WARN",
            "badge": ("pass" if sil_data.get("ok") else "fail") if sil_data else "warn",
            "summary": f"{len(sil_data.get('checks', []))} C-SIL checks" if sil_data else "Run psim verify-sil",
        },
        {
            "stage": "Stages 5a/5c/7a",
            "name": "SIMBA Simulation Suites",
            "status": "PASS" if sim_suites and all(s["overall"] == "pass" for s in sim_suites) else ("WARN" if not sim_suites else "FAIL"),
            "badge": "pass" if sim_suites and all(s["overall"] == "pass" for s in sim_suites) else ("warn" if not sim_suites else "fail"),
            "summary": f"{len(sim_suites)} suite artifact set(s) loaded",
        },
        {
            "stage": "Stage 6",
            "name": "SIMBA Switching AC Sweep",
            "status": ("PASS" if ac_sweep.get("ok") else "FAIL") if (ac_sweep and ac_sweep.get("simba")) else "WARN",
            "badge": ("pass" if ac_sweep.get("ok") else "fail") if (ac_sweep and ac_sweep.get("simba")) else "warn",
            "summary": f"{len(ac_sweep['simba']['frequencies_hz'])} pts" if (ac_sweep and ac_sweep.get("simba")) else "Run psim ac-sweep",
        },
        {
            "stage": "Stage 7",
            "name": "Thermal, Derating, WCA & EMI",
            "status": "PASS" if (thermal_data.get("ok") and wca_data.get("ok")) else "FAIL",
            "badge": "pass" if (thermal_data.get("ok") and wca_data.get("ok")) else "fail",
            "summary": f"MC yield={wca_data['summary']['overall_mc_yield_pct']:.1f}%, derating_items={len(thermal_data.get('derating_table', []))}",
        },
    ]

    charts = {
        "control_bode": _chart_control_bode(control_data),
        "middlebrook": _chart_middlebrook(control_data),
        "waveforms": _chart_waveforms(suite_runs),
        "ac_overlay": _chart_ac_overlay(ac_sweep, control_data),
        "thermal_curves": _chart_thermal(thermal_data),
        "emi_fft": _chart_emi_fft(thermal_data),
        "wca_charts": _chart_wca(wca_data),
    }

    template_dir = Path(__file__).resolve().parent.parent / "templates"
    env = Environment(
        loader=FileSystemLoader(str(template_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("design_dossier.html.j2")
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    rendered_html = template.render(
        project=bundle.name,
        topology=bundle.spec.topology,
        system_id=bundle.spec.id,
        git_commit=git_commit,
        spec_sha256=spec_hash,
        generated_at=generated_at,
        scorecard=scorecard,
        spec_rows=spec_rows,
        locked_decisions=locked_decisions,
        datasheet_summary=ds_summary,
        calc_rows=calc_rows,
        control_data=control_data,
        sil_data=sil_data,
        sim_suites=sim_suites,
        ac_sweep=ac_sweep,
        thermal_data=thermal_data,
        wca_data=wca_data,
        fmea_rows=bundle.spec.analysis.get("fmea", []),
        bench_checklist=bundle.spec.analysis.get("bench_checklist", []),
        charts=charts,
        plotly_js=get_plotlyjs(),
    )

    html_path = target_dir / f"{bundle.name}_design_dossier.html"
    md_path = target_dir / f"{bundle.name}_design_dossier.md"
    json_path = target_dir / f"{bundle.name}_dossier_data.json"
    html_path.write_text(rendered_html, encoding="utf-8")

    md_lines = [
        f"# {bundle.name} Design Review Dossier (Stages 0-7)",
        "",
        f"- Generated: {generated_at}",
        f"- Git Commit: {git_commit}",
        f"- Spec Lock SHA-256: {spec_hash}",
        "",
        "## Gate Scorecard",
        "| Stage | Gate | Status | Summary |",
        "|---|---|---|---|",
    ]
    for g in scorecard:
        md_lines.append(f"| {g['stage']} | {g['name']} | {g['status']} | {g['summary']} |")
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    dossier_data = {
        "project": bundle.name,
        "generated_at": generated_at,
        "git_commit": git_commit,
        "spec_sha256": spec_hash,
        "scorecard": scorecard,
        "control": control_data,
        "sil": sil_data,
        "sim_suites": sim_suites,
        "ac_sweep": ac_sweep,
        "thermal": thermal_data,
        "wca": wca_data,
    }
    json_path.write_text(json.dumps(dossier_data, indent=2, default=str), encoding="utf-8")

    outputs: dict[str, Any] = {
        "ok": all(g["badge"] != "fail" for g in scorecard),
        "project": bundle.name,
        "html_path": str(html_path),
        "markdown_path": str(md_path),
        "data_json_path": str(json_path),
        "scorecard": scorecard,
    }
    if with_notebook:
        nb_path = target_dir / f"{bundle.name}_waveforms.ipynb"
        nb_payload = _build_notebook(bundle.name, root, art_root)
        nb_path.write_text(json.dumps(nb_payload, indent=2), encoding="utf-8")
        outputs["notebook_path"] = str(nb_path)
    return outputs
