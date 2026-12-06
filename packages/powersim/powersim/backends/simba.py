from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import numpy as np

from powersim.analysis.control_math import bode_margins
from powersim.ir.builder import CircuitBlueprint, DeviceSpec, NetSpec, ScopeSpec, SubsystemPinSpec, SubsystemSpec
from powersim.schema.models import DeviceCatalogSpec

_SIMBA_SINGLETON: Any = None
_SIMBA_DATA_SINGLETON: Any = None
_ENV_LOADED: bool = False
_FIRST_PARAMS: tuple[str, ...] = (
    "NumberOfInputs",
    "NumberOfOutputs",
    "NumberOfVoltageVariables",
    "NumberOfCurrentVariables",
)
_PASS_STATUSES: frozenset[str] = frozenset({"OK", "Finished"})
_CONTROL_OUT: str = "ControlOut"
_CONTROL_PIN_TYPES: frozenset[str] = frozenset({"ControlIn", "ControlOut"})
_DEFAULT_LIBRARY_NAME: str = "PowerICs"


def _find_env_file() -> Path | None:
    cwd_env = Path.cwd().resolve() / ".env"
    if cwd_env.is_file():
        return cwd_env
    here = Path(__file__).resolve()
    for parent in here.parents[:6]:
        candidate = parent / ".env"
        if candidate.is_file():
            return candidate
    return None


def _load_dotenv_once() -> None:
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    env_path = _find_env_file()
    if env_path is None:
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
        _load_dotenv_once()
        import aesim.simba as simba_mod
        _SIMBA_SINGLETON = simba_mod
    return _SIMBA_SINGLETON


def _get_simba_data_module() -> Any:
    global _SIMBA_DATA_SINGLETON
    if _SIMBA_DATA_SINGLETON is None:
        _get_simba_module()
        import Simba.Data as simba_data_mod
        _SIMBA_DATA_SINGLETON = simba_data_mod
    return _SIMBA_DATA_SINGLETON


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
        self._simba_data: Any = None
        self._design_libraries: dict[int, list[Any]] = {}

    @property
    def simba(self) -> Any:
        if self._simba is None:
            self._simba = _get_simba_module()
        return self._simba

    @property
    def simba_data(self) -> Any:
        if self._simba_data is None:
            self._simba_data = _get_simba_data_module()
        return self._simba_data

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

    def _connect_electrical_labels(self, circuit: Any, pins: list[Any], net_key: str) -> None:
        library = self.catalog.devices["electrical_connector_label"].library
        placed: set[tuple[int, int]] = set()
        for pin in pins:
            pos = (int(pin.Position.X), int(pin.Position.Y))
            if pos in placed:
                continue
            placed.add(pos)
            self._create_label(circuit, library, net_key, pin)

    def _connect(self, circuit: Any, pins: list[Any], net_key: str) -> None:
        if len(pins) < 2:
            return
        if len(pins) > 3:
            self._connect_electrical_labels(circuit, pins, net_key)
            return
        source = pins[0]
        source_labeled = False
        library = self.catalog.devices["electrical_connector_label"].library
        for target in pins[1:]:
            connection = circuit.AddConnection(source, target)
            if connection is None and not self._same_position(source, target):
                if not source_labeled:
                    self._create_label(circuit, library, net_key, source)
                    source_labeled = True
                self._create_label(circuit, library, net_key, target)

    def _is_control_net(self, pins: list[Any], net_key: str) -> bool:
        has_control = any(str(pin.Type) in _CONTROL_PIN_TYPES for pin in pins)
        has_electrical = any(str(pin.Type) not in _CONTROL_PIN_TYPES for pin in pins)
        if has_control and has_electrical:
            raise RuntimeError("net " + net_key + " mixes electrical and control pins")
        return has_control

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
        ordered_keys = [name for name in _FIRST_PARAMS if name in parameters]
        ordered_keys.extend(name for name in parameters if name not in _FIRST_PARAMS)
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

    def _resolve_symbol_geometry(
        self,
        sub_spec: SubsystemSpec,
    ) -> tuple[int, int, dict[str, tuple[str, int, int, bool]]]:
        side_groups: dict[str, list[SubsystemPinSpec]] = {
            "left": [],
            "right": [],
            "top": [],
            "bottom": [],
        }
        for pin in sub_spec.pins:
            side_groups[pin.side].append(pin)

        if sub_spec.symbol_size is not None:
            width, height = int(sub_spec.symbol_size[0]), int(sub_spec.symbol_size[1])
        else:
            horiz_count = max(len(side_groups["top"]), len(side_groups["bottom"]), 2)
            vert_count = max(len(side_groups["left"]), len(side_groups["right"]), 2)
            width = max(8, (horiz_count + 1) * 2)
            height = max(8, (vert_count + 1) * 2)

        pin_layout: dict[str, tuple[str, int, int, bool]] = {}
        for side, group in side_groups.items():
            for idx, pin in enumerate(group):
                if pin.location is not None:
                    px, py = int(pin.location[0]), int(pin.location[1])
                elif side == "left":
                    px = 0
                    py = min(height - 1, (idx + 1) * 2)
                elif side == "right":
                    px = width
                    py = min(height - 1, (idx + 1) * 2)
                elif side == "top":
                    px = min(width - 1, (idx + 1) * 2)
                    py = 0
                else:
                    px = min(width - 1, (idx + 1) * 2)
                    py = height
                pin_layout[pin.name] = (side, px, py, bool(pin.show_label))
        return width, height, pin_layout

    def _direction_for_side(self, side: str) -> Any:
        sdata = self.simba_data
        mapping = {
            "left": sdata.Direction.West,
            "right": sdata.Direction.East,
            "top": sdata.Direction.North,
            "bottom": sdata.Direction.South,
        }
        return mapping[side]

    def _configure_subcircuit_symbol(self, sub: Any, sub_spec: SubsystemSpec) -> None:
        sdata = self.simba_data
        sym = sub.EnsureEditableSymbol()
        width, height, pin_layout = self._resolve_symbol_geometry(sub_spec)
        sym.Width = width
        sym.Height = height
        for sym_pin in sym.Pins:
            pname = str(sym_pin.PinName)
            if pname in pin_layout:
                side, px, py, show_label = pin_layout[pname]
                sym_pin.Direction = self._direction_for_side(side)
                sym_pin.Location = sdata.PointI(px, py)
                sym_pin.ShowLabel = show_label
        if sub_spec.custom_svg_markup:
            sym.ContentMode = sdata.SubcircuitSymbolContentMode.CustomSvg
            sym.CustomSvgMarkup = sub_spec.custom_svg_markup
        validation = sdata.SubcircuitSymbolService.Validate(sub.Definition, sym)
        if bool(validation.HasErrors):
            errors = [str(item) for item in validation.Errors]
            raise RuntimeError(
                "SubcircuitSymbol validation failed for " + sub_spec.name + ": " + "; ".join(errors)
            )
        sub.Definition.Symbol = sym
        sub.Symbol = sym
        sub.DefinitionUpdated()

    def _build_subcircuit_object(self, sub_spec: SubsystemSpec) -> Any:
        simba = self.simba
        sub_circuit = simba.Circuit()
        sub_circuit.Name = sub_spec.name
        for var_name, var_value in sub_spec.variables.items():
            sub_circuit.SetVariableValue(str(var_name), str(var_value))
        self._populate_circuit(
            sub_circuit,
            sub_spec.devices,
            sub_spec.nets,
            sub_spec.scopes,
            (),
        )
        sub = simba.Subcircuit(sub_circuit)
        self._configure_subcircuit_symbol(sub, sub_spec)
        return sub

    def _build_subsystem(self, parent_circuit: Any, sub_spec: SubsystemSpec, index: int) -> Any:
        sub = self._build_subcircuit_object(sub_spec)
        parent_circuit.Devices.Add(sub)
        sub.Circuit = parent_circuit
        x, y = sub_spec.position if sub_spec.position is not None else self._position(index)
        sub.UnrotatedLeft = int(round(x))
        sub.UnrotatedTop = int(round(y))
        if sub_spec.rotation is not None:
            sub.RotationAngle = sub_spec.rotation
        sub.SetName(sub_spec.key)
        for param_name, param_value in sub_spec.parameters.items():
            sub.SetVariableValue(str(param_name), str(param_value))
        return sub

    def _populate_circuit(
        self,
        circuit: Any,
        devices: tuple[DeviceSpec, ...],
        nets: tuple[NetSpec, ...],
        scopes: tuple[ScopeSpec, ...],
        subsystems: tuple[SubsystemSpec, ...],
    ) -> tuple[dict[str, Any], list[tuple[SubsystemSpec, Any]]]:
        simba = self.simba
        instances: dict[str, Any] = {}
        built_subsystems: list[tuple[SubsystemSpec, Any]] = []
        for index, spec in enumerate(devices):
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
        base_index = len(devices)
        for offset, sub_spec in enumerate(subsystems):
            sub = self._build_subsystem(circuit, sub_spec, base_index + offset)
            instances[sub_spec.key] = sub
            built_subsystems.append((sub_spec, sub))
        for net in nets:
            pins = []
            for ep in net.endpoints:
                device_key, pin_name = ep.split(".", 1)
                if device_key not in instances:
                    raise KeyError("unknown device in net " + net.key + ": " + device_key)
                pins.append(self._pin(instances[device_key], pin_name))
            if self._is_control_net(pins, net.key):
                self._connect_control_net(circuit, pins, net.key)
            else:
                self._connect(circuit, pins, net.key)
        for scope_spec in scopes:
            device = instances[scope_spec.device]
            for scope in device.Scopes:
                if scope_spec.names is None or str(scope.Name) in scope_spec.names:
                    scope.Enabled = True
        return instances, built_subsystems

    def _build_libraries(self, built_subsystems: list[tuple[SubsystemSpec, Any]]) -> list[Any]:
        if not built_subsystems:
            return []
        simba = self.simba
        sdata = self.simba_data
        grouped: dict[str, dict[str, Any]] = {}
        for sub_spec, sub in built_subsystems:
            lib_name = sub_spec.library_name or _DEFAULT_LIBRARY_NAME
            bucket = grouped.setdefault(lib_name, {})
            if sub_spec.name not in bucket:
                bucket[sub_spec.name] = sub.Definition
        libraries: list[Any] = []
        for lib_name, defs in grouped.items():
            lib = sdata.Library()
            lib.LibraryItemName = lib_name
            for def_name, definition in defs.items():
                lib_item = simba.Subcircuit(definition)
                lib_item.SetName(def_name)
                lib.Devices.Add(lib_item)
            libraries.append(lib)
        return libraries

    def build(self, blueprint: CircuitBlueprint) -> Any:
        simba = self.simba
        design = simba.Design()
        design.SetName(blueprint.design_name)
        circuit = design.Circuit
        _, built_subsystems = self._populate_circuit(
            circuit,
            blueprint.devices,
            blueprint.nets,
            blueprint.scopes,
            blueprint.subsystems,
        )
        libraries = self._build_libraries(built_subsystems)
        if libraries:
            self._design_libraries[id(design)] = libraries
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

    def export_library(
        self,
        sub_spec: SubsystemSpec,
        path: str | Path,
        library_name: str | None = None,
    ) -> Path:
        simba = self.simba
        sdata = self.simba_data
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        sub = self._build_subcircuit_object(sub_spec)
        lib = sdata.Library()
        lib.LibraryItemName = library_name or sub_spec.library_name or _DEFAULT_LIBRARY_NAME
        lib_item = simba.Subcircuit(sub.Definition)
        lib_item.SetName(sub_spec.name)
        lib.Devices.Add(lib_item)
        sdata.LibrarySerializer.Save(lib, str(target))
        return target

    def export_svg(self, design: Any, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        design.Circuit.SaveAsSvg(str(target))

    def export_jsimba(
        self,
        design: Any,
        path: str | Path,
        libraries: list[Any] | None = None,
    ) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.unlink()
        repo = self.simba.JsonProjectRepository(str(target))
        existing = list(repo.GetDesigns())
        repo.AddDesign(design)
        for stale in existing:
            repo.RemoveDesign(stale)
        libs = libraries if libraries is not None else self._design_libraries.get(id(design), [])
        for lib in libs:
            repo.AddLibrary(lib)
        repo.Save()

    def export_design(
        self,
        blueprint: CircuitBlueprint,
        out_dir: Path,
        export_svg: bool = True,
        export_jsimba: bool = True,
        export_jsimbalib: bool = False,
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
        if export_jsimbalib and blueprint.subsystems:
            seen_names: set[str] = set()
            for sub_spec in blueprint.subsystems:
                if sub_spec.name in seen_names:
                    continue
                seen_names.add(sub_spec.name)
                lib_path = target / (sub_spec.name.lower() + ".jsimbalib")
                self.export_library(sub_spec, lib_path)
                exported["jsimbalib_" + sub_spec.name.lower()] = str(lib_path)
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

    def run_ac_sweep(
        self,
        blueprint: CircuitBlueprint,
        perturbation_device: str,
        output_device: str,
        output_scope: str | None,
        f_min_hz: float,
        f_max_hz: float,
        num_points: int,
        mag_min: float,
        mag_max: float,
        sweep_type: str = "log",
        artifact_dir: str | Path | None = None,
        use_cache: bool = True,
    ) -> dict[str, Any]:
        import hashlib

        ac_sig = json.dumps(
            {
                "bp": blueprint.blueprint_hash(),
                "pert": perturbation_device,
                "out": output_device,
                "scope": output_scope,
                "fmin": float(f_min_hz),
                "fmax": float(f_max_hz),
                "npts": int(num_points),
                "mmin": float(mag_min),
                "mmax": float(mag_max),
                "stype": sweep_type,
            },
            sort_keys=True,
        )
        ac_hash = hashlib.sha256(ac_sig.encode("utf-8")).hexdigest()[:16]
        cache_file = (self.cache_dir / f"ac_{ac_hash}.json") if self.cache_dir is not None else None

        if use_cache and cache_file is not None and cache_file.is_file():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            cached["cached"] = True
            if artifact_dir is not None:
                target = Path(artifact_dir)
                target.mkdir(parents=True, exist_ok=True)
                _write_json_atomic(target / "ac_sweep.json", cached)
            return cached

        simba = self.simba
        design = self.build(blueprint)
        if artifact_dir is not None:
            target = Path(artifact_dir)
            target.mkdir(parents=True, exist_ok=True)
            self.export_svg(design, target / "ac_sweep_schematic.svg")

        dev_by_name = {str(dev.GetName()): dev for dev in design.Circuit.Devices}
        if perturbation_device not in dev_by_name:
            raise KeyError("missing perturbation device in AC sweep design: " + perturbation_device)
        if output_device not in dev_by_name:
            raise KeyError("missing output device in AC sweep design: " + output_device)
        source_dev = dev_by_name[perturbation_device]
        out_dev = dev_by_name[output_device]

        scopes = list(out_dev.Scopes)
        if not scopes:
            raise RuntimeError("output device has no scopes for AC sweep: " + output_device)
        chosen_scope = scopes[0]
        if output_scope is not None:
            matched_scopes = [sc for sc in scopes if output_scope.lower() in str(sc.Name).lower()]
            if matched_scopes:
                chosen_scope = matched_scopes[0]
        chosen_scope.Enabled = True

        ac = simba.DesignExamples.GetACSweepTestBench(design, source_dev, out_dev, chosen_scope)
        ac.Fmin = float(f_min_hz)
        ac.Fmax = float(f_max_hz)
        ac.NumberOfPoints = int(num_points)
        ac.MagMin = float(mag_min)
        ac.MagMax = float(mag_max)
        ac.SweepType = (
            simba.SweepType.LinearSweepType if sweep_type == "linear" else simba.SweepType.LogSweepType
        )

        started = time.perf_counter()
        job = ac.NewJob()
        status = job.Run()
        elapsed = time.perf_counter() - started
        status_str = str(status)
        if status_str not in _PASS_STATUSES:
            summary_txt = job.Summary() if callable(getattr(job, "Summary", None)) else str(getattr(job, "Summary", ""))
            raise RuntimeError(f"SIMBA ACSweep failed with status={status_str}: {summary_txt}")

        freqs = [float(x) for x in job.FrequencyPoints]
        mag_db: list[float] | None = None
        phase_deg: list[float] | None = None
        for sig in job.Signals:
            name = str(sig.Name)
            pts = [float(v) for v in sig.DataPoints]
            if "magnitude" in name.lower():
                mag_db = pts
            elif "angle" in name.lower() or "phase" in name.lower():
                phase_deg = pts
        if mag_db is None or phase_deg is None or not freqs:
            raise RuntimeError("SIMBA ACSweep returned incomplete frequency response signals")

        margins = bode_margins(freqs, mag_db, phase_deg)
        payload: dict[str, Any] = {
            "status": status_str,
            "wall_time_s": elapsed,
            "cached": False,
            "ac_hash": ac_hash,
            "frequencies_hz": freqs,
            "magnitude_db": mag_db,
            "phase_deg": phase_deg,
            "margins": margins,
            "scope_name": str(chosen_scope.Name),
        }
        if cache_file is not None:
            _write_json_atomic(cache_file, payload)
        if artifact_dir is not None:
            target = Path(artifact_dir)
            target.mkdir(parents=True, exist_ok=True)
            _write_json_atomic(target / "ac_sweep.json", payload)
            _write_npz_atomic(
                target / "bode.npz",
                {
                    "frequencies_hz": np.asarray(freqs, dtype=float),
                    "magnitude_db": np.asarray(mag_db, dtype=float),
                    "phase_deg": np.asarray(phase_deg, dtype=float),
                },
            )
        return payload
