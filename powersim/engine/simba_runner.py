from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import numpy as np

from powersim.ir.builder import CircuitBlueprint
from powersim.schema.models import DeviceCatalogSpec

_SIMBA_SINGLETON: Any = None
_ENV_LOADED: bool = False
_POWER_PINS: frozenset[str] = frozenset({"P", "N", "G", "Anode", "Cathode", "Drain", "Source", "Gate"})
_CCODE_FIRST_PARAMS: tuple[str, ...] = ("NumberOfInputs", "NumberOfOutputs")
_PASS_STATUSES: frozenset[str] = frozenset({"OK", "Finished"})
_CONTROL_OUT: str = "ControlOut"


def _load_dotenv_once(repo_root: Path) -> None:
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    env_path = repo_root / ".env"
    if not env_path.exists():
        return
    hash_char = chr(35)
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith(hash_char) or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _get_simba_module() -> Any:
    global _SIMBA_SINGLETON
    if _SIMBA_SINGLETON is None:
        _load_dotenv_once(Path(__file__).resolve().parents[2])
        import aesim.simba as simba_mod
        _SIMBA_SINGLETON = simba_mod
    return _SIMBA_SINGLETON


def _write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / (f".{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp_path, path)


def _write_npz_atomic(path: Path, arrays: dict[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.parent / (f".{path.stem}.{os.getpid()}.tmp.npz")
    np.savez_compressed(tmp_path, **arrays)
    os.replace(tmp_path, path)


class SimbaBackend:
    def __init__(self, catalog: DeviceCatalogSpec, cache_dir: Path | None = None) -> None:
        self.catalog = catalog
        self.cache_dir = cache_dir
        self._simba: Any = None

    @property
    def simba(self) -> Any:
        if self._simba is None:
            self._simba = _get_simba_module()
        return self._simba

    def license_status(self) -> dict[str, Any]:
        simba = self.simba
        return {
            "valid": bool(simba.License.IsLicenseValid(False)),
            "status": str(simba.License.GetLicenseStatusString()),
            "parallel_seats": int(simba.License.NumberOfAvailableParallelSimulationLicense()),
        }

    def _position(self, index: int) -> tuple[float, float]:
        layout = self.catalog.layout
        cols = int(layout.columns)
        column = index % cols
        row = index // cols
        return (
            float(layout.x_origin) + column * float(layout.x_spacing),
            float(layout.y_origin) + row * float(layout.y_spacing),
        )

    def _pin(self, device: Any, name: str) -> Any:
        for pin in device.Pins:
            if str(pin.Name) == name:
                return pin
        raise KeyError(str(device.GetName()) + " has no pin " + name)

    def _same_position(self, first: Any, second: Any) -> bool:
        pa = getattr(first, "Position", None)
        pb = getattr(second, "Position", None)
        return pa is not None and str(pa) == str(pb)

    def _connect(self, circuit: Any, pins: list[Any], net_key: str) -> None:
        if len(pins) < 2:
            return
        source = pins[0]
        for target in pins[1:]:
            connection = circuit.AddConnection(source, target)
            if connection is None and not self._same_position(source, target):
                raise RuntimeError(
                    "connection failed in net " + net_key + ": " + str(source.Name) + " -> " + str(target.Name)
                )

    def _is_control_net(self, endpoints: tuple[str, ...]) -> bool:
        for item in endpoints:
            pin_name = item.split(".", 1)[1]
            if pin_name not in _POWER_PINS:
                return True
        return False

    def _create_label(self, circuit: Any, library: str, name: str, pin: Any) -> None:
        simba = self.simba
        label = simba.Device.CreateDeviceFromName(library)
        if label is None:
            raise RuntimeError("connector label creation failed for " + library)
        circuit.Devices.Add(label)
        label.Circuit = circuit
        label_pin = next(iter(label.Pins))
        offset_x = int(label_pin.Position.X) - int(label.UnrotatedLeft)
        offset_y = int(label_pin.Position.Y) - int(label.UnrotatedTop)
        label.UnrotatedLeft = int(pin.Position.X) - offset_x
        label.UnrotatedTop = int(pin.Position.Y) - offset_y
        label.SetName(name)

    def _connect_control_net(self, circuit: Any, pins: list[Any], net_key: str) -> None:
        if len(pins) < 2:
            return
        drivers = [pin for pin in pins if str(pin.Type) == _CONTROL_OUT]
        if len(drivers) > 1:
            raise RuntimeError("control net " + net_key + " has multiple driving output pins")
        driver_label = self.catalog.devices["control_input_connector_label"].library
        receiver_label = self.catalog.devices["control_output_connector_label"].library
        for pin in pins:
            library = driver_label if str(pin.Type) == _CONTROL_OUT else receiver_label
            self._create_label(circuit, library, net_key, pin)

    def _apply_parameters(self, device: Any, key: str, parameters: dict[str, Any]) -> None:
        ordered_keys = [name for name in _CCODE_FIRST_PARAMS if name in parameters]
        ordered_keys.extend(name for name in parameters if name not in _CCODE_FIRST_PARAMS)
        for parameter in ordered_keys:
            value = parameters[parameter]
            if parameter == "Code":
                if hasattr(device, "GetNamedParameters"):
                    named = device.GetNamedParameters()
                    if "Code" in named and hasattr(named["Code"], "UserValue"):
                        named["Code"].UserValue = value
                        continue
                if hasattr(device, parameter):
                    proxy = getattr(device, parameter)
                    if hasattr(proxy, "UserValue"):
                        proxy.UserValue = value
                        continue
            if not hasattr(device, parameter):
                raise AttributeError(key + " has no parameter " + parameter)
            setattr(device, parameter, value)

    def build(self, blueprint: CircuitBlueprint) -> Any:
        simba = self.simba
        design = simba.Design()
        design.SetName(blueprint.design_name)
        circuit = design.Circuit
        instances: dict[str, Any] = {}
        for index, spec in enumerate(blueprint.devices):
            entry = self.catalog.devices.get(spec.type)
            if entry is None:
                raise KeyError("unknown SIMBA device type " + spec.type)
            device = simba.Device.CreateDeviceFromName(entry.library)
            if device is None:
                raise RuntimeError("device creation failed for " + entry.library)
            circuit.Devices.Add(device)
            device.Circuit = circuit
            x, y = spec.position if spec.position is not None else self._position(index)
            device.UnrotatedLeft = int(round(x))
            device.UnrotatedTop = int(round(y))
            if spec.rotation is not None:
                device.RotationAngle = spec.rotation
            device.SetName(spec.key)
            instances[spec.key] = device
            self._apply_parameters(device, spec.key, spec.parameters)
        for net in blueprint.nets:
            pins = []
            for endpoint in net.endpoints:
                device_key, pin_name = endpoint.split(".", 1)
                if device_key not in instances:
                    raise KeyError("unknown device in net " + net.key + ": " + device_key)
                pins.append(self._pin(instances[device_key], pin_name))
            if self._is_control_net(net.endpoints):
                self._connect_control_net(circuit, pins, net.key)
            else:
                self._connect(circuit, pins, net.key)
        for scope_spec in blueprint.scopes:
            device = instances[scope_spec.device]
            for scope in device.Scopes:
                if scope_spec.names is None or str(scope.Name) in scope_spec.names:
                    scope.Enabled = True
        analysis = design.TransientAnalysis
        solver = blueprint.solver
        analysis.FixedTimeStep = bool(solver["fixed_time_step"])
        analysis.TimeStep = solver["time_step_s"]
        analysis.EndTime = solver["end_time_s"]
        for key, value in solver.get("extra", {}).items():
            if not hasattr(analysis, key):
                raise AttributeError("TransientAnalysis has no parameter " + key)
            setattr(analysis, key, value)
        return design

    def export_svg(self, design: Any, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        design.Circuit.SaveAsSvg(str(target))

    def export_jsimba(self, design: Any, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.unlink()
        repo = self.simba.JsonProjectRepository(str(target))
        existing = list(repo.GetDesigns())
        repo.AddDesign(design)
        for stale in existing:
            repo.RemoveDesign(stale)
        repo.Save()

    def export_design(
        self,
        blueprint: CircuitBlueprint,
        out_dir: Path,
        export_svg: bool = True,
        export_jsimba: bool = True,
    ) -> dict[str, str]:
        target = Path(out_dir)
        target.mkdir(parents=True, exist_ok=True)
        design = self.build(blueprint)
        exported: dict[str, str] = {}
        if export_svg:
            svg_path = target / "schematic.svg"
            self.export_svg(design, svg_path)
            exported["svg"] = str(svg_path)
        if export_jsimba:
            jsimba_path = target / "design.jsimba"
            self.export_jsimba(design, jsimba_path)
            exported["jsimba"] = str(jsimba_path)
        return exported

    def _array(self, value: Any) -> np.ndarray:
        if value is None:
            return np.empty(0, dtype=float)
        try:
            array = np.asarray(value, dtype=float)
            if array.dtype != object:
                return array
        except (TypeError, ValueError):
            pass
        return np.fromiter(value, dtype=float)

    def _signal_points(self, signal: Any) -> tuple[np.ndarray, np.ndarray]:
        values = self._array(signal.DataPoints)
        times = self._array(signal.TimePoints)
        if len(times) != len(values):
            times = np.empty(0, dtype=float)
        return times, values

    def _decimate_envelope(self, times: np.ndarray, values: np.ndarray, max_points: int) -> tuple[np.ndarray, np.ndarray]:
        count = len(values)
        if count <= max_points or max_points < 4:
            return times, values
        buckets = max(1, (max_points - 2) // 2)
        edges = np.linspace(1, count - 1, buckets + 1, dtype=int)
        selected = [0, count - 1]
        for idx in range(buckets):
            start = int(edges[idx])
            stop = int(edges[idx + 1])
            if stop <= start:
                continue
            segment = values[start:stop]
            selected.append(start + int(np.argmin(segment)))
            selected.append(start + int(np.argmax(segment)))
        unique_indices = np.unique(np.asarray(selected, dtype=int))
        return times[unique_indices], values[unique_indices]

    def extract(self, job: Any, blueprint: CircuitBlueprint) -> dict[str, dict[str, Any]]:
        available = {str(signal.Name): signal for signal in job.Signals}
        result: dict[str, dict[str, Any]] = {}
        for binding in blueprint.signals:
            signal = available.get(binding.simba_name)
            if signal is None:
                matches = [sig for name, sig in available.items() if binding.simba_name in name]
                if len(matches) == 1:
                    signal = matches[0]
            if signal is None:
                raise KeyError("missing signal " + binding.simba_name + "; available: " + ",".join(sorted(available)))
            times, values = self._signal_points(signal)
            if len(times) > 0:
                time_source = "solver_timepoints"
            elif binding.uniform_sampling_time_s is not None:
                times = np.arange(len(values), dtype=float) * float(binding.uniform_sampling_time_s)
                time_source = "uniform_sampling_grid"
            else:
                times = np.linspace(0.0, float(blueprint.solver["end_time_s"]), len(values))
                time_source = "endpoint_reconstructed_grid"
            result[binding.key] = {
                "time": times,
                "values": values,
                "unit": binding.unit,
                "source_signal": str(signal.Name),
                "points": int(len(values)),
                "time_source": time_source,
            }
        return result

    def _load_cached(self, b_hash: str) -> dict[str, dict[str, Any]] | None:
        if self.cache_dir is None:
            return None
        cache_npz = self.cache_dir / f"{b_hash}.npz"
        cache_meta = self.cache_dir / f"{b_hash}.json"
        if not cache_npz.exists() or not cache_meta.exists():
            return None
        meta = json.loads(cache_meta.read_text(encoding="utf-8"))
        signals: dict[str, dict[str, Any]] = {}
        with np.load(cache_npz) as archive:
            for key, info in meta.get("signals", {}).items():
                time_key = f"{key}__time"
                val_key = f"{key}__values"
                if time_key not in archive or val_key not in archive:
                    return None
                times = np.array(archive[time_key], dtype=float)
                values = np.array(archive[val_key], dtype=float)
                signals[key] = {
                    "time": times,
                    "values": values,
                    "unit": info["unit"],
                    "source_signal": info["source_signal"],
                    "points": int(len(values)),
                    "time_source": info["time_source"],
                }
        return signals

    def _save_cached(self, b_hash: str, signals: dict[str, dict[str, Any]]) -> None:
        if self.cache_dir is None:
            return
        arrays: dict[str, np.ndarray] = {}
        meta_signals: dict[str, dict[str, Any]] = {}
        for key, sig in signals.items():
            arrays[f"{key}__time"] = np.asarray(sig["time"], dtype=float)
            arrays[f"{key}__values"] = np.asarray(sig["values"], dtype=float)
            meta_signals[key] = {
                "unit": sig["unit"],
                "source_signal": sig["source_signal"],
                "points": sig["points"],
                "time_source": sig["time_source"],
            }
        _write_npz_atomic(self.cache_dir / f"{b_hash}.npz", arrays)
        _write_json_atomic(
            self.cache_dir / f"{b_hash}.json",
            {"blueprint_hash": b_hash, "signals": meta_signals},
        )

    def _save_waveforms(
        self,
        target: Path,
        signals: dict[str, dict[str, Any]],
        artifact_max_points: int | None,
    ) -> dict[str, dict[str, Any]]:
        arrays: dict[str, np.ndarray] = {}
        index: dict[str, dict[str, Any]] = {}
        for key, signal in signals.items():
            times = signal["time"]
            values = signal["values"]
            if artifact_max_points is not None and len(values) > int(artifact_max_points):
                times, values = self._decimate_envelope(times, values, int(artifact_max_points))
            time_key = f"{key}__time"
            values_key = f"{key}__values"
            arrays[time_key] = np.asarray(times, dtype=float)
            arrays[values_key] = np.asarray(values, dtype=float)
            index[key] = {
                "file": "waveforms.npz",
                "time_key": time_key,
                "values_key": values_key,
                "unit": signal["unit"],
                "source_signal": signal["source_signal"],
                "points": signal["points"],
                "artifact_points": int(len(values)),
                "time_source": signal["time_source"],
            }
        _write_npz_atomic(target / "waveforms.npz", arrays)
        return index

    def run(
        self,
        blueprint: CircuitBlueprint,
        artifact_dir: str | Path,
        artifact_max_points: int | None = None,
        use_cache: bool = True,
        export_svg: bool = True,
        export_jsimba: bool = False,
    ) -> dict[str, Any]:
        target = Path(artifact_dir)
        target.mkdir(parents=True, exist_ok=True)
        b_hash = blueprint.blueprint_hash()
        signals: dict[str, dict[str, Any]] | None = None
        if use_cache:
            signals = self._load_cached(b_hash)
        if signals is not None:
            if export_svg or export_jsimba:
                self.export_design(blueprint, target, export_svg=export_svg, export_jsimba=export_jsimba)
            execution = {
                "status": "OK",
                "wall_time_s": 0.0,
                "design_name": blueprint.design_name,
                "cached": True,
                "blueprint_hash": b_hash,
            }
            _write_json_atomic(target / "execution.json", execution)
            index = self._save_waveforms(target, signals, artifact_max_points)
            _write_json_atomic(target / "signals_index.json", index)
            return {"execution": execution, "signals": signals}

        design = self.build(blueprint)
        if export_svg:
            self.export_svg(design, target / "schematic.svg")
        if export_jsimba:
            self.export_jsimba(design, target / "design.jsimba")
        started = time.perf_counter()
        job = design.TransientAnalysis.NewJob()
        status = job.Run()
        elapsed = time.perf_counter() - started
        status_str = str(status)
        execution = {
            "status": status_str,
            "wall_time_s": elapsed,
            "design_name": blueprint.design_name,
            "cached": False,
            "blueprint_hash": b_hash,
        }
        _write_json_atomic(target / "execution.json", execution)
        if status_str not in _PASS_STATUSES:
            return {"execution": execution, "signals": {}}
        signals = self.extract(job, blueprint)
        self._save_cached(b_hash, signals)
        index = self._save_waveforms(target, signals, artifact_max_points)
        _write_json_atomic(target / "signals_index.json", index)
        return {"execution": execution, "signals": signals}
