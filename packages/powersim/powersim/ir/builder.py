from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from typing import Any, Literal

from powersim.schema.models import LayoutSpec

SectionKind = Literal["power", "afe", "control", "stimulus"]
NetKind = Literal["signal", "power", "ground"]
NetStyle = Literal["auto", "wire", "rail", "label", "local_ground"]


def endpoint(device: str, pin: str) -> str:
    return device + "." + pin


@dataclass(frozen=True)
class Net:
    name: str
    kind: NetKind = "signal"


@dataclass(frozen=True)
class PowerBus:
    ports: dict[str, Net]
    nodes: dict[str, Net]
    gnd: Net
    gate_targets: dict[str, tuple[str, str]]
    initial_values: dict[str, float] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def port(self, name: str) -> Net:
        return self.ports[name]

    def node(self, name: str) -> Net:
        return self.nodes[name]

    def gate_target(self, name: str) -> tuple[str, str]:
        return self.gate_targets[name]

    def initial(self, name: str, default: float = 0.0) -> float:
        return float(self.initial_values.get(name, default))


@dataclass(frozen=True)
class SenseBus:
    nets: dict[str, Net]
    metadata: dict[str, Any] = field(default_factory=dict)

    def net(self, name: str) -> Net:
        return self.nets[name]


@dataclass(frozen=True)
class GateBus:
    channels: dict[str, Net]
    metadata: dict[str, Any] = field(default_factory=dict)

    def channel(self, name: str) -> Net:
        return self.channels[name]


@dataclass(frozen=True)
class DeviceSpec:
    key: str
    type: str
    parameters: dict[str, Any] = field(default_factory=dict)
    position: tuple[float, float] | None = None
    rotation: float | None = None
    flip_h: bool = False
    flip_v: bool = False
    anchor_pin: str | None = None
    zone: SectionKind = "power"


@dataclass(frozen=True)
class NetSpec:
    key: str
    endpoints: tuple[str, ...]
    kind: NetKind = "signal"
    style: NetStyle = "auto"
    rail_y: int | None = None


@dataclass(frozen=True)
class ScopeSpec:
    device: str
    names: tuple[str, ...] | None = None


@dataclass(frozen=True)
class SignalBinding:
    key: str
    simba_name: str
    unit: str
    uniform_sampling_time_s: float | None = None


@dataclass(frozen=True)
class SubsystemPinSpec:
    name: str
    kind: NetKind = "power"
    side: Literal["left", "right", "top", "bottom"] = "left"
    location: tuple[int, int] | None = None
    show_label: bool = True


@dataclass(frozen=True)
class SubsystemSpec:
    key: str
    name: str
    pins: tuple[SubsystemPinSpec, ...] = ()
    devices: tuple[DeviceSpec, ...] = ()
    nets: tuple[NetSpec, ...] = ()
    scopes: tuple[ScopeSpec, ...] = ()
    parameters: dict[str, Any] = field(default_factory=dict)
    variables: dict[str, Any] = field(default_factory=dict)
    position: tuple[float, float] | None = None
    rotation: float | None = None
    flip_h: bool = False
    flip_v: bool = False
    anchor_pin: str | None = None
    symbol_size: tuple[int, int] | None = None
    custom_svg_markup: str | None = None
    library_name: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CircuitBlueprint:
    design_name: str
    devices: tuple[DeviceSpec, ...]
    nets: tuple[NetSpec, ...]
    scopes: tuple[ScopeSpec, ...]
    signals: tuple[SignalBinding, ...]
    solver: dict[str, Any]
    metadata: dict[str, Any] = field(default_factory=dict)
    subsystems: tuple[SubsystemSpec, ...] = ()

    def blueprint_hash(self) -> str:
        payload = {
            "devices": [
                {
                    "key": dev.key,
                    "type": dev.type,
                    "parameters": dev.parameters,
                    "position": list(dev.position) if dev.position is not None else None,
                    "rotation": dev.rotation,
                    "flip_h": dev.flip_h,
                    "flip_v": dev.flip_v,
                    "anchor_pin": dev.anchor_pin,
                }
                for dev in self.devices
            ],
            "nets": [
                {
                    "key": net.key,
                    "endpoints": list(net.endpoints),
                    "kind": net.kind,
                    "style": net.style,
                    "rail_y": net.rail_y,
                }
                for net in self.nets
            ],
            "scopes": [
                {
                    "device": scope.device,
                    "names": list(scope.names) if scope.names is not None else None,
                }
                for scope in self.scopes
            ],
            "signals": [
                {
                    "key": sig.key,
                    "simba_name": sig.simba_name,
                    "unit": sig.unit,
                    "uniform_sampling_time_s": sig.uniform_sampling_time_s,
                }
                for sig in self.signals
            ],
            "subsystems": [
                {
                    "key": sub.key,
                    "name": sub.name,
                    "pins": [
                        {
                            "name": p.name,
                            "kind": p.kind,
                            "side": p.side,
                            "location": list(p.location) if p.location is not None else None,
                            "show_label": p.show_label,
                        }
                        for p in sub.pins
                    ],
                    "devices": [
                        {
                            "key": d.key,
                            "type": d.type,
                            "parameters": d.parameters,
                            "position": list(d.position) if d.position is not None else None,
                            "rotation": d.rotation,
                            "flip_h": d.flip_h,
                            "flip_v": d.flip_v,
                            "anchor_pin": d.anchor_pin,
                        }
                        for d in sub.devices
                    ],
                    "nets": [
                        {
                            "key": n.key,
                            "endpoints": list(n.endpoints),
                            "kind": n.kind,
                            "style": n.style,
                            "rail_y": n.rail_y,
                        }
                        for n in sub.nets
                    ],
                    "scopes": [
                        {
                            "device": s.device,
                            "names": list(s.names) if s.names is not None else None,
                        }
                        for s in sub.scopes
                    ],
                    "parameters": sub.parameters,
                    "variables": sub.variables,
                    "position": list(sub.position) if sub.position is not None else None,
                    "rotation": sub.rotation,
                    "flip_h": sub.flip_h,
                    "flip_v": sub.flip_v,
                    "anchor_pin": sub.anchor_pin,
                    "symbol_size": list(sub.symbol_size) if sub.symbol_size is not None else None,
                    "custom_svg_markup": sub.custom_svg_markup,
                    "library_name": sub.library_name,
                }
                for sub in self.subsystems
            ],
            "solver": self.solver,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class _PendingDevice:
    key: str
    type: str
    parameters: dict[str, Any]
    position: tuple[float, float] | None
    rotation: float | None
    flip_h: bool
    flip_v: bool
    anchor_pin: str | None
    section: SectionKind
    col: int | None
    row: int | None


class CircuitBuilder:
    def __init__(self) -> None:
        self._devices: list[_PendingDevice] = []
        self._device_keys: set[str] = set()
        self._net_kinds: dict[str, NetKind] = {}
        self._net_styles: dict[str, NetStyle] = {}
        self._net_rail_y: dict[str, int | None] = {}
        self._net_endpoints: dict[str, list[str]] = {}
        self._scopes: list[ScopeSpec] = []
        self._signals: list[SignalBinding] = []
        self._subsystems: list[SubsystemSpec] = []
        self._subsystem_keys: set[str] = set()

    def _register_net(
        self,
        name: str,
        kind: NetKind,
        style: NetStyle | None = None,
        rail_y: int | None = None,
    ) -> Net:
        existing_kind = self._net_kinds.get(name)
        if existing_kind is not None:
            if existing_kind != kind:
                raise ValueError("net " + name + " already registered as " + existing_kind)
            if style is not None:
                self._net_styles[name] = style
            if rail_y is not None:
                self._net_rail_y[name] = int(rail_y)
            return Net(name=name, kind=kind)
        default_style: NetStyle = "local_ground" if kind == "ground" else "auto"
        self._net_kinds[name] = kind
        self._net_styles[name] = style if style is not None else default_style
        self._net_rail_y[name] = int(rail_y) if rail_y is not None else None
        self._net_endpoints[name] = []
        return Net(name=name, kind=kind)

    def net(self, name: str, style: NetStyle = "auto") -> Net:
        return self._register_net(name, "signal", style=style)

    def power(self, name: str, style: NetStyle = "auto", rail_y: int | None = None) -> Net:
        return self._register_net(name, "power", style=style, rail_y=rail_y)

    def ground(self, name: str, style: NetStyle = "local_ground") -> Net:
        return self._register_net(name, "ground", style=style)

    def set_net_style(self, net: Net, style: NetStyle, rail_y: int | None = None) -> None:
        if net.name not in self._net_kinds:
            self._register_net(net.name, net.kind, style=style, rail_y=rail_y)
            return
        self._net_styles[net.name] = style
        if rail_y is not None:
            self._net_rail_y[net.name] = int(rail_y)

    def connect(self, net: Net, device: str, pin: str) -> None:
        if net.name not in self._net_kinds:
            self._register_net(net.name, net.kind)
        ep = endpoint(device, pin)
        endpoints = self._net_endpoints[net.name]
        if ep not in endpoints:
            endpoints.append(ep)

    def add_device(
        self,
        key: str,
        type: str,
        parameters: dict[str, Any] | None = None,
        pins: dict[str, Net] | None = None,
        position: tuple[float, float] | None = None,
        rotation: float | None = None,
        flip_h: bool = False,
        flip_v: bool = False,
        anchor_pin: str | None = None,
        section: SectionKind = "power",
        col: int | None = None,
        row: int | None = None,
    ) -> str:
        if key in self._device_keys or key in self._subsystem_keys:
            raise ValueError("duplicate device key: " + key)
        self._device_keys.add(key)
        self._devices.append(
            _PendingDevice(
                key=key,
                type=type,
                parameters=dict(parameters) if parameters is not None else {},
                position=position,
                rotation=rotation,
                flip_h=bool(flip_h),
                flip_v=bool(flip_v),
                anchor_pin=anchor_pin,
                section=section,
                col=col,
                row=row,
            )
        )
        if pins is not None:
            for pin_name, target_net in pins.items():
                self.connect(target_net, key, pin_name)
        return key

    def add_scope(self, device: str, names: tuple[str, ...] | None = None) -> None:
        self._scopes.append(ScopeSpec(device=device, names=names))

    def add_signal(
        self,
        key: str,
        simba_name: str,
        unit: str,
        uniform_sampling_time_s: float | None = None,
    ) -> None:
        self._signals.append(
            SignalBinding(
                key=key,
                simba_name=simba_name,
                unit=unit,
                uniform_sampling_time_s=uniform_sampling_time_s,
            )
        )

    def add_subsystem(
        self,
        subsystem: SubsystemSpec,
        pins: dict[str, Net] | None = None,
    ) -> str:
        if subsystem.key in self._subsystem_keys or subsystem.key in self._device_keys:
            raise ValueError("duplicate subsystem key: " + subsystem.key)
        self._subsystem_keys.add(subsystem.key)
        self._subsystems.append(subsystem)
        if pins is not None:
            for pin_name, target_net in pins.items():
                self.connect(target_net, subsystem.key, pin_name)
        return subsystem.key

    def reposition_subsystem(self, key: str, position: tuple[float, float]) -> None:
        for idx, sub in enumerate(self._subsystems):
            if sub.key == key:
                self._subsystems[idx] = replace(sub, position=(float(position[0]), float(position[1])))
                return

    def _overlaps_reserved(
        self,
        px: int,
        py: int,
        reserved: list[tuple[int, int, int, int]],
    ) -> bool:
        x0 = px - 2
        y0 = py - 2
        x1 = px + 10
        y1 = py + 8
        for rl, rt, rr, rb in reserved:
            if x0 < rr and x1 > rl and y0 < rb and y1 > rt:
                return True
        return False

    def _assign_positions(self, layout: LayoutSpec | None) -> dict[str, tuple[float, float]]:
        cols = layout.columns if layout is not None else 8
        x_spacing = layout.x_spacing if layout is not None else float(16)
        y_spacing = layout.y_spacing if layout is not None else float(16)
        x_origin = layout.x_origin if layout is not None else 0.0
        y_origin = layout.y_origin if layout is not None else 0.0

        section_grid: dict[SectionKind, dict[str, tuple[int, int]]] = {
            "power": {},
            "stimulus": {},
            "afe": {},
            "control": {},
        }
        occupied_local: dict[SectionKind, set[tuple[int, int]]] = {
            "power": set(),
            "stimulus": set(),
            "afe": set(),
            "control": set(),
        }
        next_idx: dict[SectionKind, int] = {
            "power": 0,
            "stimulus": 0,
            "afe": 0,
            "control": 0,
        }

        for dev in self._devices:
            if dev.position is not None:
                continue
            if dev.col is not None and dev.row is not None:
                coord = (dev.col, dev.row)
                section_grid[dev.section][dev.key] = coord
                occupied_local[dev.section].add(coord)

        for dev in self._devices:
            if dev.position is not None or dev.key in section_grid[dev.section]:
                continue
            sec = dev.section
            sec_cols = max(1, cols // 2) if sec == "stimulus" else cols
            idx = next_idx[sec]
            while True:
                coord = (idx % sec_cols, idx // sec_cols)
                idx += 1
                if coord not in occupied_local[sec]:
                    break
            next_idx[sec] = idx
            section_grid[sec][dev.key] = coord
            occupied_local[sec].add(coord)

        explicit_by_sec: dict[SectionKind, list[tuple[int, int]]] = {
            "power": [],
            "stimulus": [],
            "afe": [],
            "control": [],
        }
        reserved_rects: list[tuple[int, int, int, int]] = []
        placed: dict[str, tuple[float, float]] = {}
        used_points: set[tuple[int, int]] = set()

        for sub in self._subsystems:
            if sub.position is not None:
                sx = int(round(sub.position[0]))
                sy = int(round(sub.position[1]))
                sw = int(sub.symbol_size[0]) if sub.symbol_size is not None else 24
                sh = int(sub.symbol_size[1]) if sub.symbol_size is not None else 32
                reserved_rects.append((sx - 8, sy - 6, sx + sw + 8, sy + sh + 6))

        for dev in self._devices:
            if dev.position is not None:
                px, py = float(dev.position[0]), float(dev.position[1])
                ix, iy = int(round(px)), int(round(py))
                placed[dev.key] = (px, py)
                used_points.add((ix, iy))
                explicit_by_sec[dev.section].append((ix, iy))
                reserved_rects.append((ix - 2, iy - 2, ix + 10, iy + 8))

        power_rows = max((r for _, r in section_grid["power"].values()), default=0) + 1
        power_cols = max((c for c, _ in section_grid["power"].values()), default=cols - 1) + 1
        stimulus_rows = max((r for _, r in section_grid["stimulus"].values()), default=0) + 1
        afe_rows = max((r for _, r in section_grid["afe"].values()), default=0) + 1

        ix_step = max(1, int(round(x_spacing)))
        iy_step = max(1, int(round(y_spacing)))
        ix_orig = int(round(x_origin))
        iy_orig = int(round(y_origin))

        if explicit_by_sec["power"]:
            max_px = max(x for x, _ in explicit_by_sec["power"])
            max_py = max(y for _, y in explicit_by_sec["power"])
            power_cols = max(power_cols, (max_px - ix_orig) // ix_step + 2)
            power_rows = max(power_rows, (max_py - iy_orig) // iy_step + 2)
        if explicit_by_sec["stimulus"]:
            max_sy = max(y for _, y in explicit_by_sec["stimulus"])
            stimulus_rows = max(stimulus_rows, (max_sy - iy_orig) // iy_step + 2)

        stimulus_col_offset = max(cols, power_cols + 1)
        afe_row_offset = max(power_rows, stimulus_rows) + 1
        if explicit_by_sec["afe"]:
            max_ay = max(y for _, y in explicit_by_sec["afe"])
            afe_end_row = (max_ay - iy_orig) // iy_step + 2
        else:
            afe_end_row = afe_row_offset + afe_rows
        control_row_offset = max(afe_row_offset + afe_rows + 1, afe_end_row + 1)

        band_offsets: dict[SectionKind, tuple[int, int]] = {
            "power": (0, 0),
            "stimulus": (stimulus_col_offset, 0),
            "afe": (0, afe_row_offset),
            "control": (0, control_row_offset),
        }

        for dev in self._devices:
            if dev.position is not None:
                continue
            local_col, local_row = section_grid[dev.section][dev.key]
            col_off, row_off = band_offsets[dev.section]
            px = x_origin + float(col_off + local_col) * x_spacing
            py = y_origin + float(row_off + local_row) * y_spacing
            while (round(px), round(py)) in used_points or self._overlaps_reserved(
                int(round(px)), int(round(py)), reserved_rects
            ):
                py += y_spacing
            ix, iy = int(round(px)), int(round(py))
            placed[dev.key] = (px, py)
            used_points.add((ix, iy))
            reserved_rects.append((ix - 2, iy - 2, ix + 10, iy + 8))

        return placed

    def build(
        self,
        design_name: str,
        solver: dict[str, Any],
        metadata: dict[str, Any] | None = None,
        layout: LayoutSpec | None = None,
    ) -> CircuitBlueprint:
        positions = self._assign_positions(layout)
        devices = tuple(
            DeviceSpec(
                key=dev.key,
                type=dev.type,
                parameters=dict(dev.parameters),
                position=positions[dev.key],
                rotation=dev.rotation,
                flip_h=dev.flip_h,
                flip_v=dev.flip_v,
                anchor_pin=dev.anchor_pin,
                zone=dev.section,
            )
            for dev in self._devices
        )
        nets = tuple(
            NetSpec(
                key=name,
                endpoints=tuple(endpoints),
                kind=self._net_kinds.get(name, "signal"),
                style=self._net_styles.get(name, "auto"),
                rail_y=self._net_rail_y.get(name),
            )
            for name, endpoints in self._net_endpoints.items()
        )
        return CircuitBlueprint(
            design_name=design_name,
            devices=devices,
            nets=nets,
            scopes=tuple(self._scopes),
            signals=tuple(self._signals),
            solver=dict(solver),
            metadata=dict(metadata) if metadata is not None else {},
            subsystems=tuple(self._subsystems),
        )
