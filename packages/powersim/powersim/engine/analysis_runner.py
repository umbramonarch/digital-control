from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from powersim.analysis.control_math import compare_bode_curves
from powersim.backends.simba import SimbaBackend
from powersim.engine.runner import apply_overrides, resolve_cache_dir, run_tasks, write_json
from powersim.plugins.contracts import CompileFn
from powersim.plugins.registry import get_plugin
from powersim.schema.models import ProjectBundle


def _report_cache_dir(artifact_root: Path, project_name: str) -> Path:
    return Path(artifact_root) / "reports" / project_name


def _persist_report(
    payload: dict[str, Any],
    artifact_root: Path,
    project_name: str,
    filename: str,
    out_path: Path | None,
) -> dict[str, Any]:
    report_path = _report_cache_dir(artifact_root, project_name) / filename
    write_json(report_path, payload)
    result = dict(payload)
    result["report_path"] = str(report_path)
    if out_path is not None:
        resolved = Path(out_path).resolve()
        write_json(resolved, payload)
        result["out_path"] = str(resolved)
    return result


def find_latest_suite_run(
    artifact_root: Path,
    project_name: str,
    suite_id: str | None = None,
) -> Path | None:
    root = Path(artifact_root)
    if not root.is_dir():
        return None
    suffix = f"_{project_name}_{suite_id}" if suite_id else f"_{project_name}_"
    candidates = [
        p
        for p in sorted(root.iterdir(), reverse=True)
        if p.is_dir()
        and (p.name.endswith(suffix) if suite_id else (suffix in p.name))
        and (p / "aggregate" / "verdict.json").is_file()
    ]
    return candidates[0] if candidates else None


def find_all_latest_suite_runs(artifact_root: Path, project_name: str) -> dict[str, Path]:
    root = Path(artifact_root)
    if not root.is_dir():
        return {}
    token = f"_{project_name}_"
    found: dict[str, Path] = {}
    for p in sorted(root.iterdir(), reverse=True):
        if not p.is_dir() or token not in p.name:
            continue
        if not (p / "aggregate" / "verdict.json").is_file():
            continue
        suite_part = p.name.split(token, 1)[1]
        if suite_part not in found:
            found[suite_part] = p
    return found


def run_control_analysis(
    bundle: ProjectBundle,
    repo_root: Path,
    out_path: Path | None = None,
    artifact_root: Path = Path("artifacts"),
) -> dict[str, Any]:
    plugin_name = bundle.spec.analysis.get("control_analyzer_plugin")
    if not plugin_name:
        raise ValueError("missing analysis.control_analyzer_plugin in spec.star for project " + bundle.name)
    analyzer_fn = get_plugin("analyzer", str(plugin_name))
    result = analyzer_fn(bundle, Path(repo_root).resolve(), {"artifact_root": str(artifact_root)})
    return _persist_report(result, artifact_root, bundle.name, "control_analysis.json", out_path)


def run_ac_sweep_analysis(
    bundle: ProjectBundle,
    repo_root: Path,
    mode: str = "both",
    use_cache: bool = True,
    out_path: Path | None = None,
    artifact_root: Path = Path("artifacts"),
) -> dict[str, Any]:
    analysis_cfg = bundle.spec.analysis
    ac_cfg = dict(analysis_cfg.get("ac_sweep", {}))
    control_data: dict[str, Any] | None = None
    if mode in ("analytical", "both") and analysis_cfg.get("control_analyzer_plugin"):
        analyzer_fn = get_plugin("analyzer", str(analysis_cfg["control_analyzer_plugin"]))
        control_data = analyzer_fn(bundle, Path(repo_root).resolve(), {"artifact_root": str(artifact_root)})

    simba_data: dict[str, Any] | None = None
    comparison: dict[str, Any] | None = None
    ok = True

    if mode in ("simba", "both"):
        builder_name = analysis_cfg.get("ac_sweep_builder_plugin")
        if not builder_name:
            raise ValueError("missing analysis.ac_sweep_builder_plugin in spec.star for project " + bundle.name)
        builder_fn = get_plugin("analyzer", str(builder_name))
        built = builder_fn(bundle, Path(repo_root).resolve(), ac_cfg)
        blueprint = built["blueprint"]
        cfg = built.get("ac_config", ac_cfg)
        cache_dir = resolve_cache_dir(bundle.root, artifact_root)
        backend = SimbaBackend(bundle.catalog, cache_dir=cache_dir)
        ac_artifact_dir = _report_cache_dir(artifact_root, bundle.name) / "ac_sweep_artifacts"
        simba_data = backend.run_ac_sweep(
            blueprint=blueprint,
            perturbation_device=str(cfg["perturbation_device"]),
            output_device=str(cfg["output_device"]),
            output_scope=cfg.get("output_scope"),
            f_min_hz=float(cfg["f_min_hz"]),
            f_max_hz=float(cfg["f_max_hz"]),
            num_points=int(cfg["num_points"]),
            mag_min=float(cfg["mag_min"]),
            mag_max=float(cfg["mag_max"]),
            sweep_type=str(cfg.get("sweep_type", "log")),
            artifact_dir=ac_artifact_dir,
            use_cache=use_cache,
        )
        if control_data is not None and control_data.get("plant_open_loop_bode"):
            ref_bode = control_data["plant_open_loop_bode"]
            comparison = compare_bode_curves(
                ref_bode["frequencies_hz"],
                ref_bode["magnitude_db"],
                ref_bode["phase_deg"],
                simba_data["frequencies_hz"],
                simba_data["magnitude_db"],
                simba_data["phase_deg"],
            )
            max_mag = float(cfg.get("max_mag_delta_db", float(10)))
            max_phase = float(cfg.get("max_phase_delta_deg", float(45)))
            mag_ok = comparison["max_mag_delta_db"] is None or comparison["max_mag_delta_db"] <= max_mag
            phase_ok = comparison["max_phase_delta_deg"] is None or comparison["max_phase_delta_deg"] <= max_phase
            comparison["within_tolerance"] = bool(mag_ok and phase_ok)
            if not comparison["within_tolerance"]:
                ok = False
    elif control_data is not None:
        ok = bool(control_data.get("ok", True))

    payload: dict[str, Any] = {
        "project": bundle.name,
        "mode": mode,
        "ok": ok,
        "analytical": control_data,
        "simba": simba_data,
        "comparison": comparison,
    }
    return _persist_report(payload, artifact_root, bundle.name, "ac_sweep.json", out_path)


def run_wca_analysis(
    bundle: ProjectBundle,
    repo_root: Path,
    mode: str = "analytical",
    n_trials: int | None = None,
    seed: int | None = None,
    compile_fn: CompileFn | None = None,
    use_cache: bool = True,
    out_path: Path | None = None,
    artifact_root: Path = Path("artifacts"),
) -> dict[str, Any]:
    plugin_name = bundle.spec.analysis.get("wca_analyzer_plugin")
    if not plugin_name:
        raise ValueError("missing analysis.wca_analyzer_plugin in spec.star for project " + bundle.name)
    analyzer_fn = get_plugin("analyzer", str(plugin_name))
    options: dict[str, Any] = {"artifact_root": str(artifact_root)}
    if n_trials is not None:
        options["n_trials"] = int(n_trials)
    if seed is not None:
        options["seed"] = int(seed)

    result = analyzer_fn(bundle, Path(repo_root).resolve(), options)

    if mode in ("simba", "both") and compile_fn is not None and "smoke" in bundle.suites:
        suite = bundle.suites["smoke"]
        scenario = suite.scenarios[0]
        wca_cfg = bundle.spec.analysis.get("wca", {})
        esr_mult = float(wca_cfg.get("cold_esr_multiplier", float(4)))
        corner_patches: list[tuple[str, dict[str, Any]]] = [("nominal", {})]
        if bundle.spec.topology == "sbb_4switch":
            prof = bundle.spec.component_profiles[suite.stage.component_profile]
            corner_patches.append(
                (
                    "cold_esr_low_vin",
                    {
                        "component_profiles": {
                            suite.stage.component_profile: {
                                "bus_capacitor_esr_ohm": float(prof.bus_capacitor_esr_ohm) * esr_mult,
                            }
                        }
                    },
                )
            )
        else:
            prof = bundle.spec.component_profiles[suite.stage.component_profile]
            corner_patches.append(
                (
                    "cold_esr_low_vin",
                    {
                        "component_profiles": {
                            suite.stage.component_profile: {
                                "output_capacitor_esr_ohm": float(prof.output_capacitor_esr_ohm) * esr_mult,
                            }
                        }
                    },
                )
            )

        cache_dir = resolve_cache_dir(bundle.root, artifact_root)
        backend = SimbaBackend(bundle.catalog, cache_dir=cache_dir)
        tasks = []
        wca_dir = _report_cache_dir(artifact_root, bundle.name) / "wca_simba_corners"
        for cname, patch in corner_patches:
            tasks.append(
                {
                    "spec": bundle.spec,
                    "stage": suite.stage,
                    "scenario": scenario,
                    "project_root": str(bundle.root),
                    "layout": bundle.catalog.layout,
                    "suite_overrides": suite.system_overrides,
                    "candidate_patch": patch,
                    "signal_keys": suite.signal_keys,
                    "run_dir": str(wca_dir / cname),
                    "artifact_max_points": suite.artifact_max_points,
                    "use_cache": use_cache,
                    "export_svg": False,
                    "export_jsimba": False,
                }
            )
        corner_results = run_tasks(
            tasks,
            bundle.catalog,
            cache_dir,
            compile_fn,
            max_workers=min(2, len(tasks)),
            backend=backend,
        )
        result["simba_corners"] = [
            {"corner": cname, "verdict": res["verdict"], "metrics": res["metrics"]}
            for (cname, _), res in zip(corner_patches, corner_results)
        ]

    return _persist_report(result, artifact_root, bundle.name, "wca_report.json", out_path)


def run_thermal_analysis(
    bundle: ProjectBundle,
    repo_root: Path,
    suite_id: str | None = None,
    out_path: Path | None = None,
    artifact_root: Path = Path("artifacts"),
) -> dict[str, Any]:
    plugin_name = bundle.spec.analysis.get("thermal_analyzer_plugin")
    if not plugin_name:
        raise ValueError("missing analysis.thermal_analyzer_plugin in spec.star for project " + bundle.name)
    analyzer_fn = get_plugin("analyzer", str(plugin_name))
    latest_dir = find_latest_suite_run(artifact_root, bundle.name, suite_id=suite_id)
    waveform_npz: str | None = None
    if latest_dir is not None:
        runs_dir = latest_dir / "runs"
        if runs_dir.is_dir():
            for child in sorted(runs_dir.iterdir()):
                cand = child / "waveforms.npz"
                if cand.is_file():
                    waveform_npz = str(cand)
                    break
    options: dict[str, Any] = {
        "artifact_root": str(artifact_root),
        "latest_suite_dir": str(latest_dir) if latest_dir is not None else None,
        "waveform_npz": waveform_npz,
    }
    result = analyzer_fn(bundle, Path(repo_root).resolve(), options)
    return _persist_report(result, artifact_root, bundle.name, "thermal_report.json", out_path)


def load_cached_report(artifact_root: Path, project_name: str, filename: str) -> dict[str, Any] | None:
    path = _report_cache_dir(artifact_root, project_name) / filename
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
