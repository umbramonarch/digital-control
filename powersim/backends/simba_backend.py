from __future__ import annotations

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
        for first, second in zip(pins, pins[1:]):
            connection = circuit.AddConnection(first, second)
            if connection is None and not self._same_position(first, second):
                raise RuntimeError("connection failed in net " + net_key + ": " + str(first.Name) + " -> " + str(second.Name))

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

    def _sequence(self, value: Any) -> list[float]:
        if hasattr(value, "Count"):
            count = int(value.Count)
            return [float(value[index]) for index in range(count)]
        return [float(item) for item in value]

    def _signal_points(self, signal: Any) -> tuple[list[float], list[float]]:
        values = self._sequence(signal.DataPoints)
        times = self._sequence(signal.TimePoints)
        if len(times) != len(values):
            times = []
        return times, values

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
            if not times:
                times = np.linspace(0.0, float(blueprint.solver["end_time_s"]), len(values)).tolist()
            result[binding.key] = {
                "time": times,
                "values": values,
                "unit": binding.unit,
                "source_signal": str(signal.Name),
                "points": len(values),
            }
        return result

    def run(self, blueprint: CircuitBlueprint, artifact_dir: str | Path) -> dict[str, Any]:
        target = Path(artifact_dir)
        target.mkdir(parents=True, exist_ok=True)
        design = self.build(blueprint)
        self.export_svg(design, target / "schematic.svg")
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
            array = np.column_stack([signal["time"], signal["values"]])
            filename = key + ".csv"
            np.savetxt(target / filename, array, delimiter=",", header="time,value", comments="")
            index[key] = {
                "file": filename,
                "unit": signal["unit"],
                "source_signal": signal["source_signal"],
                "points": signal["points"],
            }
        write_json(target / "signals_index.json", index)
        return {"execution": execution, "signals": signals}
