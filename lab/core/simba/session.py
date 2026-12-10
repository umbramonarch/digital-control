import time
from pathlib import Path
from typing import Any
from lab.core.simba.netlist import DevicePlacement, NetlistSpec
from lab.core.simba.results import WaveformSignal, extract_signals

_FIRST_PARAMS = ("NumberOfInputs", "NumberOfOutputs", "NumberOfVoltageVariables", "NumberOfCurrentVariables")
_PASS_STATUSES = frozenset({"OK", "Finished"})


def check_license() -> dict[str, Any]:
    simba = _simba()
    return {
        "valid": bool(simba.License.IsLicenseValid(False)),
        "status": str(simba.License.GetLicenseStatusString()),
        "parallel_seats": int(simba.License.NumberOfAvailableParallelSimulationLicense()),
    }


def run_transient(spec: NetlistSpec, export_dir: Path | None = None) -> dict[str, Any]:
    design = build_design(spec)
    if export_dir is not None:
        export_dir.mkdir(parents=True, exist_ok=True)
        _save_design_files(design, export_dir)
    started = time.perf_counter()
    job = design.TransientAnalysis.NewJob()
    status = str(job.Run())
    elapsed = time.perf_counter() - started
    if status not in _PASS_STATUSES:
        raise RuntimeError(f"SIMBA transient failed with status={status}")
    signals = extract_signals(job, spec.signals, spec.end_time_s)
    return {
        "status": status,
        "wall_time_s": elapsed,
        "signals": signals,
    }


def run_ac_sweep(spec: NetlistSpec, export_dir: Path | None = None) -> dict[str, Any]:
    if spec.ac_sweep is None:
        raise ValueError("netlist has no ac_sweep configuration")
    simba = _simba()
    design = build_design(spec)
    if export_dir is not None:
        export_dir.mkdir(parents=True, exist_ok=True)
        _save_design_files(design, export_dir)
    cfg = spec.ac_sweep
    devs = {str(d.GetName()): d for d in design.Circuit.Devices}
    src = devs[cfg["perturbation_device"]]
    out_dev = devs[cfg["output_device"]]
    scopes = list(out_dev.Scopes)
    chosen = scopes[0]
    scope_filter = cfg.get("output_scope")
    if scope_filter:
        for sc in scopes:
            if scope_filter.lower() in str(sc.Name).lower():
                chosen = sc
                break
    chosen.Enabled = True

    ac = simba.DesignExamples.GetACSweepTestBench(design, src, out_dev, chosen)
    ac.Fmin = float(cfg["f_min_hz"])
    ac.Fmax = float(cfg["f_max_hz"])
    ac.NumberOfPoints = int(cfg["num_points"])
    ac.MagMin = float(cfg["mag_min"])
    ac.MagMax = float(cfg["mag_max"])
    ac.SweepType = simba.SweepType.LinearSweepType if cfg.get("sweep_type") == "linear" else simba.SweepType.LogSweepType

    started = time.perf_counter()
    job = ac.NewJob()
    status = str(job.Run())
    elapsed = time.perf_counter() - started
    if status not in _PASS_STATUSES:
        raise RuntimeError(f"SIMBA AC sweep failed with status={status}")
    freqs = [float(x) for x in job.FrequencyPoints]
    mag_db: list[float] = []
    phase_deg: list[float] = []
    for sig in job.Signals:
        name = str(sig.Name).lower()
        pts = [float(v) for v in sig.DataPoints]
        if "magnitude" in name:
            mag_db = pts
        elif "angle" in name or "phase" in name:
            phase_deg = pts
    return {
        "status": status,
        "wall_time_s": elapsed,
        "frequencies_hz": freqs,
        "magnitude_db": mag_db,
        "phase_deg": phase_deg,
    }


def export_design(spec: NetlistSpec, out_dir: Path) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    design = build_design(spec)
    return _save_design_files(design, out_dir)


def build_design(spec: NetlistSpec) -> Any:
    simba = _simba()
    design = simba.Design()
    design.SetName(spec.name)
    circuit = design.Circuit
    instances: dict[str, Any] = {}
    for dev_spec in spec.devices:
        dev = _add_device(simba, circuit, dev_spec)
        instances[dev_spec.key] = dev
    for wire in spec.wires:
        _add_wire(circuit, instances, wire.points)
    for dev_spec in spec.devices:
        if dev_spec.scopes:
            dev = instances[dev_spec.key]
            for sc in dev.Scopes:
                if str(sc.Name) in dev_spec.scopes:
                    sc.Enabled = True
    analysis = design.TransientAnalysis
    analysis.FixedTimeStep = bool(spec.fixed_time_step)
    analysis.TimeStep = float(spec.time_step_s)
    analysis.EndTime = float(spec.end_time_s)
    return design


def _simba() -> Any:
    import aesim.simba as simba_mod
    return simba_mod


def _save_design_files(design: Any, out_dir: Path) -> dict[str, str]:
    svg_path = out_dir / "schematic.svg"
    jsimba_path = out_dir / "design.jsimba"
    design.Circuit.SaveAsSvg(str(svg_path))
    if jsimba_path.exists():
        jsimba_path.unlink()
    simba = _simba()
    repo = simba.JsonProjectRepository(str(jsimba_path))
    for stale in list(repo.GetDesigns()):
        repo.RemoveDesign(stale)
    repo.AddDesign(design)
    repo.Save()
    return {"svg": str(svg_path), "jsimba": str(jsimba_path)}


def _add_device(simba: Any, circuit: Any, spec: DevicePlacement) -> Any:
    dev = simba.Device.CreateDeviceFromName(spec.library_name)
    if dev is None:
        raise RuntimeError("unknown SIMBA device: " + spec.library_name)
    circuit.Devices.Add(dev)
    dev.Circuit = circuit
    dev.UnrotatedLeft = int(spec.x)
    dev.UnrotatedTop = int(spec.y)
    if spec.flip_h:
        dev.HorizontallyFlipped = True
    if spec.flip_v:
        dev.VerticallyFlipped = True
    if spec.rotation:
        dev.RotationAngle = int(spec.rotation) % 360
    dev.SetName(spec.key)
    ordered = [k for k in _FIRST_PARAMS if k in spec.parameters]
    ordered.extend(k for k in spec.parameters if k not in _FIRST_PARAMS)
    for key in ordered:
        val = spec.parameters[key]
        if key == "Code":
            named = dev.GetNamedParameters()
            if "Code" in named and hasattr(named["Code"], "UserValue"):
                named["Code"].UserValue = val
                continue
        if not hasattr(dev, key):
            raise AttributeError(f"{spec.key} ({spec.library_name}) has no attribute {key}")
        setattr(dev, key, val)
    return dev


def _add_wire(circuit: Any, instances: dict[str, Any], points: list[tuple[str, str] | tuple[int, int]]) -> None:
    if len(points) < 2:
        return
    resolved: list[tuple[Any | None, int, int]] = []
    for pt in points:
        if isinstance(pt[0], str):
            dev = instances[pt[0]]
            pin = _find_pin(dev, str(pt[1]))
            resolved.append((pin, int(pin.Position.X), int(pin.Position.Y)))
        else:
            resolved.append((None, int(pt[0]), int(pt[1])))
    for idx in range(len(resolved) - 1):
        p1, x1, y1 = resolved[idx]
        p2, x2, y2 = resolved[idx + 1]
        if (x1, y1) == (x2, y2):
            if p1 is not None and p2 is not None:
                circuit.AddConnection(p1, p2)
            continue
        if p1 is not None and p2 is not None:
            circuit.AddConnection(p1, p2)
        elif p1 is not None:
            circuit.AddConnection(p1, x2, y2)
        elif p2 is not None:
            circuit.AddConnection(x1, y1, p2)
        else:
            circuit.AddConnection(x1, y1, x2, y2)


def _find_pin(device: Any, name: str) -> Any:
    for pin in device.Pins:
        if str(pin.Name) == name:
            return pin
    avail = [str(p.Name) for p in device.Pins]
    raise KeyError(f"pin {name} not in {avail}")
