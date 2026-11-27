from __future__ import annotations

import math
import os
import time
from pathlib import Path
from typing import Any

import numpy as np

from powersim.core.blueprint import CircuitBlueprint
from powersim.core.spec import load_toml, write_json


class SimbaBackend:
    def __init__(self, catalog_path: str | Path):
        self.catalog = load_toml(catalog_path)
        self._simba = None

    @property
    def simba(self):
        if self._simba is None:
            env_path = Path(__file__).resolve().parents[2] / ".env"
            if env_path.exists():
                for line in env_path.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    if line.startswith("export "):
                        line = line[len("export "):].lstrip()
                    key, _, value = line.partition("=")
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    if key and key not in os.environ:
                        os.environ[key] = value
            import aesim.simba as simba
            self._simba = simba
        return self._simba

    def license_status(self) -> dict[str, Any]:
        simba = self.simba
        return {
            "valid": bool(simba.License.IsLicenseValid(False)),
            "status": str(simba.License.GetLicenseStatusString()),
            "parallel_seats": int(simba.License.NumberOfAvailableParallelSimulationLicense()),
        }

    def _position(self, index: int) -> tuple[float, float]:
        layout = self.catalog["layout"]
        column = index % int(layout["columns"])
        row = index // int(layout["columns"])
        return (
            float(layout["x_origin"]) + column * float(layout["x_spacing"]),
            float(layout["y_origin"]) + row * float(layout["y_spacing"]),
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
                raise RuntimeError("connection failed in net " + net_key + ": " + str(source.Name) + " -> " + str(target.Name))

    def _is_control_net(self, endpoints: tuple[str, ...]) -> bool:
        power_pins = {"P", "N", "G", "Anode", "Cathode", "Drain", "Source", "Gate"}
        for item in endpoints:
            pin_name = item.split(".", 1)[1]
            if pin_name not in power_pins:
                return True
        return False

    def _create_label(self, circuit: Any, library: str, name: str, pin: Any, source_side: bool) -> None:
        simba = self.simba
        label = simba.Device.CreateDeviceFromName(library)
        if label is None:
            raise RuntimeError("connector label creation failed for " + library)
        circuit.Devices.Add(label)
        label.Circuit = circuit
        width = int(label.UnrotatedWidth)
        if source_side:
            label.UnrotatedLeft = int(pin.Position.X) - width
        else:
            label.UnrotatedLeft = int(pin.Position.X)
        label.UnrotatedTop = int(pin.Position.Y) - 1
        label.SetName(name)

    def _connect_control_net(self, circuit: Any, pins: list[Any], net_key: str) -> None:
        if len(pins) < 2:
            return
        output_library = self.catalog["devices"]["control_output_connector_label"]["library"]
        input_library = self.catalog["devices"]["control_input_connector_label"]["library"]
        self._create_label(circuit, output_library, net_key, pins[0], True)
        for target in pins[1:]:
            self._create_label(circuit, input_library, net_key, target, False)

    def build(self, blueprint: CircuitBlueprint) -> Any:
        simba = self.simba
        design = simba.Design()
        design.SetName(blueprint.design_name)
        circuit = design.Circuit
        instances: dict[str, Any] = {}
        for index, spec in enumerate(blueprint.devices):
            entry = self.catalog["devices"].get(spec.type)
            if entry is None:
                raise KeyError("unknown SIMBA device type " + spec.type)
            device = simba.Device.CreateDeviceFromName(entry["library"])
            if device is None:
                raise RuntimeError("device creation failed for " + entry["library"])
            circuit.Devices.Add(device)
            device.Circuit = circuit
            x, y = spec.position if spec.position is not None else self._position(index)
            device.UnrotatedLeft = int(round(x))
            device.UnrotatedTop = int(round(y))
            if spec.rotation is not None:
                device.RotationAngle = spec.rotation
            device.SetName(spec.key)
            instances[spec.key] = device
            for parameter, value in spec.parameters.items():
                if not hasattr(device, parameter):
                    raise AttributeError(spec.key + " has no parameter " + parameter)
                setattr(device, parameter, value)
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
            time_source = "solver_timepoints"
            if len(times) == 0:
                if binding.uniform_sampling_time_s is not None:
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

    def run(
        self,
        blueprint: CircuitBlueprint,
        artifact_dir: str | Path,
        artifact_max_points: int | None = None,
        export_svg: bool = True,
        export_jsimba: bool = False,
    ) -> dict[str, Any]:
        target = Path(artifact_dir)
        target.mkdir(parents=True, exist_ok=True)
        design = self.build(blueprint)
        if export_svg:
            self.export_svg(design, target / "schematic.svg")
        if export_jsimba:
            self.export_jsimba(design, target / "design.jsimba")
        started = time.perf_counter()
        job = design.TransientAnalysis.NewJob()
        status = job.Run()
        elapsed = time.perf_counter() - started
        execution = {
            "status": str(status),
            "wall_time_s": elapsed,
            "design_name": blueprint.design_name,
        }
        write_json(target / "execution.json", execution)
        if str(status) not in {"OK", "Finished"}:
            return {"execution": execution, "signals": {}}
        signals = self.extract(job, blueprint)
        index = {}
        for key, signal in signals.items():
            times = signal["time"]
            values = signal["values"]
            artifact_points = int(len(values))
            if artifact_max_points is not None and len(values) > int(artifact_max_points):
                times, values = self._decimate_envelope(times, values, int(artifact_max_points))
                artifact_points = int(len(values))
            array = np.column_stack([times, values])
            filename = key + ".csv"
            np.savetxt(target / filename, array, delimiter=",", fmt="%.10g", header="time,value", comments="")
            index[key] = {
                "file": filename,
                "unit": signal["unit"],
                "source_signal": signal["source_signal"],
                "points": signal["points"],
                "artifact_points": artifact_points,
                "time_source": signal["time_source"],
            }
        write_json(target / "signals_index.json", index)
        return {"execution": execution, "signals": signals}
