from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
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
_DIR_STEP: dict[str, tuple[int, int]] = {
    "East": (1, 0),
    "West": (-1, 0),
    "South": (0, 1),
    "North": (0, -1),
}


@dataclass
class _RoutingContext:
    device_rects: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)
    device_zones: dict[str, str] = field(default_factory=dict)
    extra_rects: list[tuple[int, int, int, int]] = field(default_factory=list)
    pin_net: dict[tuple[int, int], str] = field(default_factory=dict)
    net_segments: dict[str, list[tuple[int, int, int, int]]] = field(default_factory=dict)
    fanout: dict[tuple[str, str], tuple[int, int, int, str]] = field(default_factory=dict)
    ground_counter: int = 0


def _device_rect(device: Any) -> tuple[int, int, int, int]:
    fp = device.Footprint
    return (int(fp.Left), int(fp.Top), int(fp.Right), int(fp.Bottom))


def _rects_overlap(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
    pad: int = 0,
) -> bool:
    return (
        first[0] - pad < second[2]
        and first[2] + pad > second[0]
        and first[1] - pad < second[3]
        and first[3] + pad > second[1]
    )


def _point_on_seg(px: int, py: int, seg: tuple[int, int, int, int]) -> bool:
    x1, y1, x2, y2 = seg
    if x1 == x2:
        return px == x1 and min(y1, y2) <= py <= max(y1, y2)
    if y1 == y2:
        return py == y1 and min(x1, x2) <= px <= max(x1, x2)
    return False


def _segs_conflict(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
) -> bool:
    ax1, ay1, ax2, ay2 = first
    bx1, by1, bx2, by2 = second
    a_horiz = ay1 == ay2
    b_horiz = by1 == by2
    if a_horiz and b_horiz:
        if ay1 != by1:
            return False
        return max(min(ax1, ax2), min(bx1, bx2)) <= min(max(ax1, ax2), max(bx1, bx2))
    if (not a_horiz) and (not b_horiz):
        if ax1 != bx1:
            return False
        return max(min(ay1, ay2), min(by1, by2)) <= min(max(ay1, ay2), max(by1, by2))
    if (
        _point_on_seg(ax1, ay1, second)
        or _point_on_seg(ax2, ay2, second)
        or _point_on_seg(bx1, by1, first)
        or _point_on_seg(bx2, by2, first)
    ):
        return True
    return False


def _seg_hits_rect(
    seg: tuple[int, int, int, int],
    rect: tuple[int, int, int, int],
    strict_interior: bool,
) -> bool:
    x1, y1, x2, y2 = seg
    rl, rt, rr, rb = rect
    if x1 == x2:
        ylo, yhi = min(y1, y2), max(y1, y2)
        if strict_interior:
            return rl < x1 < rr and ylo < rb and yhi > rt
        return rl <= x1 <= rr and ylo <= rb and yhi >= rt
    if y1 == y2:
        xlo, xhi = min(x1, x2), max(x1, x2)
        if strict_interior:
            return rt < y1 < rb and xlo < rr and xhi > rl
        return rt <= y1 <= rb and xlo <= rr and xhi >= rl
    return False


def _simplify_polyline(pts: list[tuple[int, int]]) -> list[tuple[int, int]]:
    dedup: list[tuple[int, int]] = []
    for pt in pts:
        if not dedup or dedup[-1] != pt:
            dedup.append(pt)
    if len(dedup) <= 2:
        return dedup
    out: list[tuple[int, int]] = [dedup[0]]
    for pt in dedup[1:]:
        while len(out) >= 2:
            a = out[-2]
            b = out[-1]
            if (a[0] == b[0] == pt[0]) or (a[1] == b[1] == pt[1]):
                out.pop()
            else:
                break
        out.append(pt)
    return out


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

    def _pin_coords(self, pin: Any) -> tuple[int, int]:
        return (int(pin.Position.X), int(pin.Position.Y))

    def _pin_dev_key(self, pin: Any) -> str:
        return str(pin.Device.GetName())

    def _is_ground_device(self, device: Any) -> bool:
        return str(getattr(device, "LibraryItemName", "")) == self.catalog.devices["ground"].library

    def _is_control_net(self, pins: list[Any], net_key: str) -> bool:
        has_control = any(str(pin.Type) in _CONTROL_PIN_TYPES for pin in pins)
        has_electrical = any(str(pin.Type) not in _CONTROL_PIN_TYPES for pin in pins)
        if has_control and has_electrical:
            raise RuntimeError("net " + net_key + " mixes electrical and control pins")
        return has_control

    def _rect_clear(
        self,
        ctx: _RoutingContext,
        rect: tuple[int, int, int, int],
        ignore_devices: set[str] | None = None,
        net_key: str | None = None,
    ) -> bool:
        ignored = ignore_devices if ignore_devices is not None else set()
        for dev_key, dev_rect in ctx.device_rects.items():
            if dev_key in ignored:
                continue
            if _rects_overlap(rect, dev_rect):
                return False
        for extra in ctx.extra_rects:
            if _rects_overlap(rect, extra):
                return False
        if net_key is not None:
            for other_net, segs in ctx.net_segments.items():
                if other_net == net_key:
                    continue
                for seg in segs:
                    if _seg_hits_rect(seg, rect, strict_interior=False):
                        return False
        return True

    def _seg_hits_other_net(
        self,
        ctx: _RoutingContext,
        net_key: str,
        seg: tuple[int, int, int, int],
    ) -> bool:
        for other_net, segs in ctx.net_segments.items():
            if other_net == net_key:
                continue
            for other_seg in segs:
                if _segs_conflict(seg, other_seg):
                    return True
        for pin_pos, owner_net in ctx.pin_net.items():
            if owner_net != net_key and _point_on_seg(pin_pos[0], pin_pos[1], seg):
                return True
        return False

    def _seg_hits_any_device(
        self,
        ctx: _RoutingContext,
        seg: tuple[int, int, int, int],
        allowed_devices: set[str],
    ) -> bool:
        for dev_key, rect in ctx.device_rects.items():
            strict = dev_key in allowed_devices
            if _seg_hits_rect(seg, rect, strict_interior=strict):
                return True
        for extra in ctx.extra_rects:
            if _seg_hits_rect(seg, extra, strict_interior=False):
                return True
        return False

    def _polyline_valid(
        self,
        ctx: _RoutingContext,
        net_key: str,
        pts: list[tuple[int, int]],
        allowed_devices: set[str],
        allow_device_overlap: bool = False,
    ) -> bool:
        clean = _simplify_polyline(pts)
        if len(clean) < 2:
            return True
        for idx in range(len(clean) - 1):
            x1, y1 = clean[idx]
            x2, y2 = clean[idx + 1]
            if x1 != x2 and y1 != y2:
                return False
            seg = (x1, y1, x2, y2)
            if self._seg_hits_other_net(ctx, net_key, seg):
                return False
            if not allow_device_overlap and self._seg_hits_any_device(ctx, seg, allowed_devices):
                return False
        return True

    def _commit_polyline(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        net_key: str,
        pts: list[tuple[int, int]],
        pin_start: Any | None = None,
        pin_end: Any | None = None,
    ) -> bool:
        clean = _simplify_polyline(pts)
        if len(clean) < 2:
            return True
        if not self._polyline_valid(ctx, net_key, clean, set(), allow_device_overlap=True):
            return False
        seg_count = len(clean) - 1
        bucket = ctx.net_segments.setdefault(net_key, [])
        for idx in range(seg_count):
            x1, y1 = clean[idx]
            x2, y2 = clean[idx + 1]
            use_start = idx == 0 and pin_start is not None and self._pin_coords(pin_start) == (x1, y1)
            use_end = idx == seg_count - 1 and pin_end is not None and self._pin_coords(pin_end) == (x2, y2)
            if use_start and use_end:
                conn = circuit.AddConnection(pin_start, pin_end)
            elif use_start:
                conn = circuit.AddConnection(pin_start, x2, y2)
            elif use_end:
                conn = circuit.AddConnection(x1, y1, pin_end)
            else:
                conn = circuit.AddConnection(x1, y1, x2, y2)
            if conn is None:
                return False
            bucket.append((x1, y1, x2, y2))
        return True

    def _find_two_pin_path(
        self,
        ctx: _RoutingContext,
        net_key: str,
        first_pin: Any,
        second_pin: Any,
    ) -> list[tuple[int, int]] | None:
        x1, y1 = self._pin_coords(first_pin)
        x2, y2 = self._pin_coords(second_pin)
        if (x1, y1) == (x2, y2):
            return [(x1, y1)]
        d1 = str(first_pin.Direction)
        d2 = str(second_pin.Direction)
        allowed = {self._pin_dev_key(first_pin), self._pin_dev_key(second_pin)}
        candidates: list[list[tuple[int, int]]] = []
        if x1 == x2 or y1 == y2:
            candidates.append([(x1, y1), (x2, y2)])
        l_hv = [(x1, y1), (x2, y1), (x2, y2)]
        l_vh = [(x1, y1), (x1, y2), (x2, y2)]
        if d1 in ("North", "South") and d2 in ("East", "West"):
            candidates.extend([l_vh, l_hv])
        elif d1 in ("East", "West") and d2 in ("North", "South"):
            candidates.extend([l_hv, l_vh])
        else:
            candidates.extend([l_hv, l_vh])
        sx1, sy1 = _DIR_STEP.get(d1, (1, 0))
        sx2, sy2 = _DIR_STEP.get(d2, (-1, 0))
        if x1 != x2 and y1 != y2:
            xm = (x1 + x2) // 2
            ym = (y1 + y2) // 2
            candidates.append([(x1, y1), (xm, y1), (xm, y2), (x2, y2)])
            candidates.append([(x1, y1), (x1, ym), (x2, ym), (x2, y2)])
        p1_out = (x1 + sx1 * 2, y1 + sy1 * 2)
        p2_out = (x2 + sx2 * 2, y2 + sy2 * 2)
        candidates.append([(x1, y1), p1_out, (p2_out[0], p1_out[1]), p2_out, (x2, y2)])
        candidates.append([(x1, y1), p1_out, (p1_out[0], p2_out[1]), p2_out, (x2, y2)])
        for offset in (2, -2, 4, -4):
            if y1 == y2:
                candidates.append([(x1, y1), (x1, y1 + offset), (x2, y1 + offset), (x2, y2)])
            if x1 == x2:
                candidates.append([(x1, y1), (x1 + offset, y1), (x1 + offset, y2), (x2, y2)])
        for cand in candidates:
            if self._polyline_valid(ctx, net_key, cand, allowed, allow_device_overlap=False):
                return _simplify_polyline(cand)
        return None

    def _label_orientation(self, library: str, direction: str) -> tuple[int, bool, int, int]:
        receiver_lib = self.catalog.devices["control_output_connector_label"].library
        if library == receiver_lib:
            mapping = {
                "West": (0, False, -1, 0),
                "East": (0, True, 1, 0),
                "North": (90, False, 0, -1),
                "South": (270, False, 0, 1),
            }
            return mapping.get(direction, (0, False, -1, 0))
        mapping = {
            "East": (0, False, 1, 0),
            "West": (0, True, -1, 0),
            "South": (90, False, 0, 1),
            "North": (270, False, 0, -1),
        }
        return mapping.get(direction, (0, False, 1, 0))

    def _place_anchored_device(
        self,
        device: Any,
        anchor_pin_name: str,
        target_x: int,
        target_y: int,
        angle: int = 0,
        flip_h: bool = False,
        flip_v: bool = False,
    ) -> Any:
        device.UnrotatedLeft = target_x
        device.UnrotatedTop = target_y
        device.HorizontallyFlipped = bool(flip_h)
        device.VerticallyFlipped = bool(flip_v)
        device.RotationAngle = int(angle) % 360
        anchor_pin = self._pin(device, anchor_pin_name)
        dx = target_x - int(anchor_pin.Position.X)
        dy = target_y - int(anchor_pin.Position.Y)
        device.UnrotatedLeft = int(device.UnrotatedLeft) + dx
        device.UnrotatedTop = int(device.UnrotatedTop) + dy
        return self._pin(device, anchor_pin_name)

    def _create_label_at(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        library: str,
        name: str,
        target_x: int,
        target_y: int,
        angle: int,
        flip_h: bool,
    ) -> tuple[Any, Any]:
        label = self.simba.Device.CreateDeviceFromName(library)
        if label is None:
            raise RuntimeError("connector label creation failed for " + library)
        circuit.Devices.Add(label)
        label.Circuit = circuit
        label_pin = self._place_anchored_device(
            label,
            str(next(iter(label.Pins)).Name),
            target_x,
            target_y,
            angle=angle,
            flip_h=flip_h,
            flip_v=False,
        )
        label.SetName(name)
        ctx.extra_rects.append(_device_rect(label))
        return label, label_pin

    def _preview_label_rect(
        self,
        target_x: int,
        target_y: int,
        ux: int,
        uy: int,
    ) -> tuple[int, int, int, int]:
        if ux > 0:
            return (target_x, target_y - 1, target_x + 4, target_y + 1)
        if ux < 0:
            return (target_x - 4, target_y - 1, target_x, target_y + 1)
        if uy > 0:
            return (target_x - 1, target_y, target_x + 1, target_y + 4)
        return (target_x - 1, target_y - 4, target_x + 1, target_y)

    def _place_label_for_pin(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        library: str,
        net_key: str,
        pin: Any,
    ) -> None:
        px, py = self._pin_coords(pin)
        dev_key = self._pin_dev_key(pin)
        pin_name = str(pin.Name)
        comb = ctx.fanout.get((dev_key, pin_name))
        if comb is not None:
            x_jog, y_target, x_end, side_dir = comb
            angle, flip_h, _, _ = self._label_orientation(library, side_dir)
            pts = _simplify_polyline([(px, py), (x_jog, py), (x_jog, y_target), (x_end, y_target)])
            if self._polyline_valid(ctx, net_key, pts, {dev_key}, allow_device_overlap=True):
                _, lbl_pin = self._create_label_at(circuit, ctx, library, net_key, x_end, y_target, angle, flip_h)
                if self._commit_polyline(circuit, ctx, net_key, pts, pin_start=pin, pin_end=lbl_pin):
                    return
        direction = str(pin.Direction)
        stub_order = (3, 2, 4, 1, 0) if len(net_key) >= 10 else (2, 1, 3, 4, 0)
        if direction in ("North", "South"):
            dir_order = (direction, "East", "West")
        else:
            dir_order = (direction, "North", "South")
        for cand_dir in dir_order:
            angle, flip_h, ux, uy = self._label_orientation(library, cand_dir)
            stubs = stub_order if cand_dir == direction else (2, 3, 4)
            for stub in stubs:
                tx = px + ux * stub
                ty = py + uy * stub
                cand_rect = self._preview_label_rect(tx, ty, ux, uy)
                stub_ok = True
                if stub > 0:
                    stub_ok = self._polyline_valid(
                        ctx,
                        net_key,
                        [(px, py), (tx, ty)],
                        {dev_key},
                        allow_device_overlap=False,
                    )
                if stub_ok and self._rect_clear(ctx, cand_rect, ignore_devices=set(), net_key=net_key):
                    _, lbl_pin = self._create_label_at(circuit, ctx, library, net_key, tx, ty, angle, flip_h)
                    if stub > 0:
                        self._commit_polyline(circuit, ctx, net_key, [(px, py), (tx, ty)], pin_start=pin, pin_end=lbl_pin)
                    return
        angle, flip_h, _, _ = self._label_orientation(library, direction)
        self._create_label_at(circuit, ctx, library, net_key, px, py, angle, flip_h)

    def _place_trunk_label(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        net_key: str,
        trunk_y: int,
        tap_xs: list[int],
        fallback_pin: Any,
        library: str | None = None,
    ) -> None:
        lib = library if library is not None else self.catalog.devices["electrical_connector_label"].library
        stub_len = 3 if len(net_key) >= 10 else 2
        if tap_xs:
            lo_x = min(tap_xs)
            hi_x = max(tap_xs)
            mid_x = (lo_x + hi_x) // 2
            candidate_xs = [mid_x]
            for delta in range(2, max(4, (hi_x - lo_x) // 2 + 2), 2):
                if mid_x - delta >= lo_x:
                    candidate_xs.append(mid_x - delta)
                if mid_x + delta <= hi_x:
                    candidate_xs.append(mid_x + delta)
            for cx in candidate_xs:
                for dir_name, uy in (("North", -1), ("South", 1)):
                    angle, flip_h, _, _ = self._label_orientation(lib, dir_name)
                    for slen in (stub_len, 2):
                        ty = trunk_y + uy * slen
                        rect = self._preview_label_rect(cx, ty, 0, uy)
                        pts = [(cx, trunk_y), (cx, ty)]
                        if self._polyline_valid(ctx, net_key, pts, set(), allow_device_overlap=False) and self._rect_clear(
                            ctx, rect, ignore_devices=set(), net_key=net_key
                        ):
                            _, lbl_pin = self._create_label_at(circuit, ctx, lib, net_key, cx, ty, angle, flip_h)
                            if self._commit_polyline(circuit, ctx, net_key, pts, pin_end=lbl_pin):
                                return
        self._place_label_for_pin(circuit, ctx, lib, net_key, fallback_pin)

    def _place_vertical_branch_label(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        net_key: str,
        branch_x: int,
        y_lo: int,
        y_hi: int,
        fallback_pin: Any,
    ) -> None:
        lib = self.catalog.devices["electrical_connector_label"].library
        mid_y = (y_lo + y_hi) // 2
        for dir_name, ux in (("East", 1), ("West", -1)):
            angle, flip_h, _, _ = self._label_orientation(lib, dir_name)
            for stub in (2, 3, 4):
                tx = branch_x + ux * stub
                rect = self._preview_label_rect(tx, mid_y, ux, 0)
                pts = [(branch_x, mid_y), (tx, mid_y)]
                if self._polyline_valid(ctx, net_key, pts, set(), allow_device_overlap=False) and self._rect_clear(
                    ctx, rect, ignore_devices=set(), net_key=net_key
                ):
                    _, lbl_pin = self._create_label_at(circuit, ctx, lib, net_key, tx, mid_y, angle, flip_h)
                    if self._commit_polyline(circuit, ctx, net_key, pts, pin_end=lbl_pin):
                        return
        self._place_label_for_pin(circuit, ctx, lib, net_key, fallback_pin)

    def _precompute_fanouts(
        self,
        instances: dict[str, Any],
        nets: tuple[NetSpec, ...],
        ctx: _RoutingContext,
    ) -> None:
        used_pins: dict[str, set[str]] = {}
        for net in nets:
            if len(net.endpoints) < 2:
                continue
            for ep in net.endpoints:
                dev_key, pin_name = ep.split(".", 1)
                used_pins.setdefault(dev_key, set()).add(pin_name)
        for dev_key, pin_names in used_pins.items():
            device = instances.get(dev_key)
            if device is None:
                continue
            by_side: dict[str, list[Any]] = {"West": [], "East": []}
            for pin in device.Pins:
                pname = str(pin.Name)
                pdir = str(pin.Direction)
                if pname in pin_names and pdir in by_side:
                    by_side[pdir].append(pin)
            for side_dir, side_pins in by_side.items():
                if len(side_pins) < 3:
                    continue
                side_pins.sort(key=lambda item: int(item.Position.Y))
                ys = [int(item.Position.Y) for item in side_pins]
                min_gap = min(ys[i + 1] - ys[i] for i in range(len(ys) - 1))
                if min_gap >= 2:
                    continue
                n = len(side_pins)
                pitch = 2
                y0 = ys[0]
                half = n // 2
                sign = -1 if side_dir == "West" else 1
                x_pin = int(side_pins[0].Position.X)
                x_end = x_pin + sign * (2 + half + 2)
                for idx, pin in enumerate(side_pins):
                    py = int(pin.Position.Y)
                    y_target = y0 + pitch * idx - ((pitch - 1) * (n - 1)) // 2
                    if y_target < py:
                        rank = idx
                    elif y_target > py:
                        rank = (n - 1) - idx
                    else:
                        rank = half
                    x_jog = x_pin + sign * (2 + rank)
                    ctx.fanout[(dev_key, str(pin.Name))] = (x_jog, y_target, x_end, side_dir)

    def _spawn_or_reuse_ground(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        reuse_pool: list[Any],
        gx: int,
        gy: int,
    ) -> tuple[Any, Any]:
        if reuse_pool:
            gnd_dev = reuse_pool.pop(0)
            old_key = str(gnd_dev.GetName())
            ctx.device_rects.pop(old_key, None)
        else:
            gnd_lib = self.catalog.devices["ground"].library
            gnd_dev = self.simba.Device.CreateDeviceFromName(gnd_lib)
            if gnd_dev is None:
                raise RuntimeError("ground creation failed")
            circuit.Devices.Add(gnd_dev)
            gnd_dev.Circuit = circuit
            ctx.ground_counter += 1
            gnd_dev.SetName("GND_" + str(ctx.ground_counter))
        gnd_pin = self._place_anchored_device(gnd_dev, "G", gx, gy, angle=0, flip_h=False, flip_v=False)
        ctx.extra_rects.append(_device_rect(gnd_dev))
        return gnd_dev, gnd_pin

    def _attach_local_ground_group(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        net_key: str,
        group: list[Any],
        reuse_pool: list[Any],
    ) -> None:
        primary = group[0]
        for cand in group:
            if str(cand.Direction) == "South":
                primary = cand
                break
        px, py = self._pin_coords(primary)
        pdir = str(primary.Direction)
        dev_keys = {self._pin_dev_key(p) for p in group}
        candidates: list[tuple[int, int, list[tuple[int, int]]]] = []
        if pdir == "South":
            for dy in (2, 1, 3, 4, 6):
                candidates.append((px, py + dy, [(px, py), (px, py + dy)]))
        elif pdir == "East":
            for dx, dy in ((2, 2), (2, 1), (3, 2), (2, 3), (4, 2)):
                candidates.append((px + dx, py + dy, [(px, py), (px + dx, py), (px + dx, py + dy)]))
        elif pdir == "West":
            for dx, dy in ((2, 2), (2, 1), (3, 2), (2, 3), (4, 2)):
                candidates.append((px - dx, py + dy, [(px, py), (px - dx, py), (px - dx, py + dy)]))
        else:
            for dx, dy in ((3, 2), (-3, 2), (4, 3)):
                candidates.append(
                    (
                        px + dx,
                        py + dy,
                        [(px, py), (px, py - 1), (px + dx, py - 1), (px + dx, py + dy)],
                    )
                )
        placed_gnd_pin: Any | None = None
        for gx, gy, pts in candidates:
            gnd_rect = (gx - 1, gy, gx + 1, gy + 2)
            if self._polyline_valid(ctx, net_key, pts, dev_keys, allow_device_overlap=False) and self._rect_clear(
                ctx, gnd_rect, ignore_devices=set(), net_key=net_key
            ):
                _, gnd_pin = self._spawn_or_reuse_ground(circuit, ctx, reuse_pool, gx, gy)
                if self._commit_polyline(circuit, ctx, net_key, pts, pin_start=primary, pin_end=gnd_pin):
                    placed_gnd_pin = gnd_pin
                    break
        if placed_gnd_pin is None:
            gx, gy, pts = candidates[0]
            _, gnd_pin = self._spawn_or_reuse_ground(circuit, ctx, reuse_pool, gx, gy)
            if self._commit_polyline(circuit, ctx, net_key, pts, pin_start=primary, pin_end=gnd_pin):
                placed_gnd_pin = gnd_pin
            else:
                library = self.catalog.devices["electrical_connector_label"].library
                for p in group:
                    self._place_label_for_pin(circuit, ctx, library, net_key, p)
                return
        for extra_pin in group:
            if extra_pin is primary:
                continue
            path = self._find_two_pin_path(ctx, net_key, extra_pin, placed_gnd_pin)
            if path is not None and self._commit_polyline(
                circuit, ctx, net_key, path, pin_start=extra_pin, pin_end=placed_gnd_pin
            ):
                continue
            self._attach_local_ground_group(circuit, ctx, net_key, [extra_pin], reuse_pool)

    def _connect_ground_net(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        pins: list[Any],
        net: NetSpec,
    ) -> bool:
        gnd_pins = [p for p in pins if self._is_ground_device(p.Device)]
        target_pins = [p for p in pins if not self._is_ground_device(p.Device)]
        if not gnd_pins:
            return False
        if not target_pins:
            return True
        if len(target_pins) == 1 and len(gnd_pins) == 1:
            tp = target_pins[0]
            gp = gnd_pins[0]
            tx, ty = self._pin_coords(tp)
            gx, gy = self._pin_coords(gp)
            if tx == gx and 0 <= gy - ty <= 8:
                path = self._find_two_pin_path(ctx, net.key, tp, gp)
                if path is not None and self._commit_polyline(
                    circuit, ctx, net.key, path, pin_start=tp, pin_end=gp
                ):
                    return True
        reuse_pool = [p.Device for p in gnd_pins]
        grouped_by_dev: dict[str, list[Any]] = {}
        ordered_groups: list[list[Any]] = []
        for pin in target_pins:
            dk = self._pin_dev_key(pin)
            existing = grouped_by_dev.get(dk)
            if existing is not None:
                px0, py0 = self._pin_coords(existing[0])
                px1, py1 = self._pin_coords(pin)
                if abs(px1 - px0) <= 6 and abs(py1 - py0) <= 6:
                    existing.append(pin)
                    continue
            new_group = [pin]
            grouped_by_dev[dk] = new_group
            ordered_groups.append(new_group)
        for group in ordered_groups:
            self._attach_local_ground_group(circuit, ctx, net.key, group, reuse_pool)
        return True

    def _is_high_pin_ic(self, pin: Any) -> bool:
        return len(list(pin.Device.Pins)) >= 8

    def _cluster_electrical_pins(
        self,
        pins: list[Any],
        net: NetSpec,
    ) -> list[list[Any]]:
        if net.style == "wire":
            return [list(pins)]
        max_dx = 64 if net.style == "rail" else 56
        max_dy = 26 if net.style == "rail" else 20
        if len(pins) == 2:
            max_dx = 64
            max_dy = 26
        n = len(pins)
        coords = [self._pin_coords(p) for p in pins]
        ic_flags = [self._is_high_pin_ic(p) for p in pins]
        on_rail = [
            net.rail_y is not None and (not ic_flags[i]) and abs(coords[i][1] - int(net.rail_y)) <= 22
            for i in range(n)
        ]
        visited = [False] * n
        clusters: list[list[Any]] = []
        if net.rail_y is not None:
            rail_indices = [i for i in range(n) if on_rail[i]]
            if len(rail_indices) >= 2:
                for i in rail_indices:
                    visited[i] = True
                clusters.append([pins[i] for i in rail_indices])
        for idx in range(n):
            if visited[idx]:
                continue
            queue = [idx]
            visited[idx] = True
            comp: list[Any] = []
            while queue:
                cur = queue.pop(0)
                comp.append(pins[cur])
                cx, cy = coords[cur]
                for nxt in range(n):
                    if visited[nxt]:
                        continue
                    nx, ny = coords[nxt]
                    if ic_flags[cur] or ic_flags[nxt]:
                        if ic_flags[cur] and ic_flags[nxt] and self._pin_dev_key(pins[cur]) == self._pin_dev_key(pins[nxt]):
                            if abs(nx - cx) <= 16 and abs(ny - cy) <= 8:
                                visited[nxt] = True
                                queue.append(nxt)
                        elif abs(nx - cx) <= 12 and abs(ny - cy) <= 4:
                            visited[nxt] = True
                            queue.append(nxt)
                        continue
                    if abs(nx - cx) <= max_dx and abs(ny - cy) <= max_dy:
                        visited[nxt] = True
                        queue.append(nxt)
            clusters.append(comp)
        return clusters

    def _choose_trunk_y(
        self,
        ctx: _RoutingContext,
        net: NetSpec,
        cluster: list[Any],
        use_explicit_rail: bool,
    ) -> int:
        if use_explicit_rail and net.rail_y is not None:
            return int(net.rail_y)
        horiz_ys = [int(p.Position.Y) for p in cluster if str(p.Direction) in ("East", "West")]
        if horiz_ys:
            counts: dict[int, int] = {}
            for y_val in horiz_ys:
                counts[y_val] = counts.get(y_val, 0) + 1
            best_y = max(counts.items(), key=lambda item: (item[1], -item[0]))[0]
            return best_y
        dirs = {str(p.Direction) for p in cluster}
        ys = sorted(int(p.Position.Y) for p in cluster)
        if dirs == {"North"}:
            return ys[0] - 2
        if dirs == {"South"}:
            return ys[-1] + 2
        return ys[len(ys) // 2]

    def _pin_tap_to_trunk(
        self,
        ctx: _RoutingContext,
        net_key: str,
        pin: Any,
        trunk_y: int,
    ) -> tuple[int, list[tuple[int, int]]] | None:
        px, py = self._pin_coords(pin)
        pdir = str(pin.Direction)
        dev_key = self._pin_dev_key(pin)
        if py == trunk_y:
            return (px, [(px, py)])
        candidates: list[tuple[int, list[tuple[int, int]]]] = []
        if pdir in ("North", "South"):
            candidates.append((px, [(px, py), (px, trunk_y)]))
            sy = -1 if pdir == "North" else 1
            for dx in (3, -3, 5, -5):
                candidates.append(
                    (px + dx, [(px, py), (px, py + sy * 2), (px + dx, py + sy * 2), (px + dx, trunk_y)])
                )
        else:
            sx = 1 if pdir == "East" else -1
            for step in (2, 1, 3, 4):
                tx = px + sx * step
                candidates.append((tx, [(px, py), (tx, py), (tx, trunk_y)]))
            candidates.append((px, [(px, py), (px, trunk_y)]))
        for tap_x, pts in candidates:
            if self._polyline_valid(ctx, net_key, pts, {dev_key}, allow_device_overlap=False):
                return (tap_x, _simplify_polyline(pts))
        for tap_x, pts in candidates:
            if self._polyline_valid(ctx, net_key, pts, {dev_key}, allow_device_overlap=True):
                return (tap_x, _simplify_polyline(pts))
        return None

    def _wire_trunk_cluster(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        net: NetSpec,
        cluster: list[Any],
        use_explicit_rail: bool,
    ) -> tuple[bool, int | None, list[int], tuple[int, int, int] | None, list[Any]]:
        if len(cluster) == 2:
            path = self._find_two_pin_path(ctx, net.key, cluster[0], cluster[1])
            if path is not None and self._commit_polyline(
                circuit, ctx, net.key, path, pin_start=cluster[0], pin_end=cluster[1]
            ):
                for idx in range(len(path) - 1):
                    ax, ay = path[idx]
                    bx, by = path[idx + 1]
                    if ay == by and abs(bx - ax) >= 4:
                        return (True, ay, sorted([ax, bx]), None, [])
                for idx in range(len(path) - 1):
                    ax, ay = path[idx]
                    bx, by = path[idx + 1]
                    if ax == bx and abs(by - ay) >= 2:
                        return (True, None, [], (ax, min(ay, by), max(ay, by)), [])
                return (True, None, [], None, [])
            return (False, None, [], None, list(cluster))

        base_y = self._choose_trunk_y(ctx, net, cluster, use_explicit_rail)
        allowed_devs = {self._pin_dev_key(p) for p in cluster}
        xs = [int(p.Position.X) for p in cluster]
        min_x, max_x = min(xs), max(xs)
        chosen_y = base_y
        for dy in (0, -2, 2, -4, 4, -6, 6):
            cand_y = base_y + dy
            if self._polyline_valid(
                ctx,
                net.key,
                [(min_x, cand_y), (max_x, cand_y)],
                allowed_devs,
                allow_device_overlap=False,
            ):
                chosen_y = cand_y
                break

        tap_entries: list[tuple[int, Any, list[tuple[int, int]]]] = []
        unwired: list[Any] = []
        for pin in cluster:
            res = self._pin_tap_to_trunk(ctx, net.key, pin, chosen_y)
            if res is None:
                unwired.append(pin)
            else:
                tap_entries.append((res[0], pin, res[1]))

        if len(tap_entries) < 2:
            return (False, None, [], None, list(cluster))

        tap_entries.sort(key=lambda item: item[0])
        wired_xs: list[int] = []
        for tap_x, pin, pts in tap_entries:
            if len(pts) >= 2:
                ok = self._commit_polyline(circuit, ctx, net.key, pts, pin_start=pin)
                if not ok:
                    unwired.append(pin)
                    continue
            wired_xs.append(tap_x)

        unique_xs = sorted(set(wired_xs))
        if len(unique_xs) >= 2:
            for idx in range(len(unique_xs) - 1):
                x_a = unique_xs[idx]
                x_b = unique_xs[idx + 1]
                if not self._commit_polyline(circuit, ctx, net.key, [(x_a, chosen_y), (x_b, chosen_y)]):
                    for _, pin, _ in tap_entries:
                        if pin not in unwired:
                            unwired.append(pin)
                    return (False, None, [], None, unwired)
        return (True, chosen_y, unique_xs, None, unwired)

    def _connect_electrical_net(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        pins: list[Any],
        net: NetSpec,
    ) -> None:
        if len(pins) < 2:
            return
        if net.style == "local_ground" or (net.style == "auto" and net.kind == "ground"):
            if self._connect_ground_net(circuit, ctx, pins, net):
                return
        library = self.catalog.devices["electrical_connector_label"].library
        if net.style == "label":
            seen_pos: set[tuple[int, int]] = set()
            for pin in pins:
                pos = self._pin_coords(pin)
                if pos in seen_pos:
                    continue
                seen_pos.add(pos)
                self._place_label_for_pin(circuit, ctx, library, net.key, pin)
            return

        clusters = self._cluster_electrical_pins(pins, net)
        main_cluster_idx = 0
        if net.rail_y is not None and len(clusters) > 1:
            main_cluster_idx = min(
                range(len(clusters)),
                key=lambda i: sum(abs(int(p.Position.Y) - int(net.rail_y)) for p in clusters[i]) / max(1, len(clusters[i])),
            )

        wired_clusters: list[tuple[int | None, list[int], tuple[int, int, int] | None, Any]] = []
        labeled_pins: list[Any] = []
        for idx, cluster in enumerate(clusters):
            if len(cluster) == 1:
                labeled_pins.append(cluster[0])
                continue
            ok, trunk_y, tap_xs, vert_branch, unwired = self._wire_trunk_cluster(
                circuit,
                ctx,
                net,
                cluster,
                use_explicit_rail=(idx == main_cluster_idx),
            )
            if ok:
                wired_clusters.append((trunk_y, tap_xs, vert_branch, cluster[0]))
            labeled_pins.extend(unwired)

        needs_labels = (len(wired_clusters) + len(labeled_pins)) > 1
        if not needs_labels:
            return

        seen_pos = set()
        for pin in labeled_pins:
            pos = self._pin_coords(pin)
            if pos in seen_pos:
                continue
            seen_pos.add(pos)
            self._place_label_for_pin(circuit, ctx, library, net.key, pin)

        for trunk_y, tap_xs, vert_branch, rep_pin in wired_clusters:
            if trunk_y is not None and tap_xs:
                self._place_trunk_label(circuit, ctx, net.key, trunk_y, tap_xs, rep_pin)
            elif vert_branch is not None:
                self._place_vertical_branch_label(
                    circuit, ctx, net.key, vert_branch[0], vert_branch[1], vert_branch[2], rep_pin
                )
            else:
                self._place_label_for_pin(circuit, ctx, library, net.key, rep_pin)

    def _connect_control_net(
        self,
        circuit: Any,
        ctx: _RoutingContext,
        pins: list[Any],
        net: NetSpec,
    ) -> None:
        if len(pins) < 2:
            return
        drivers = [pin for pin in pins if str(pin.Type) == _CONTROL_OUT]
        if len(drivers) > 1:
            raise RuntimeError("control net " + net.key + " has multiple driving output pins")

        driver_label = self.catalog.devices["control_input_connector_label"].library
        receiver_label = self.catalog.devices["control_output_connector_label"].library

        if net.style != "label" and len(drivers) == 1:
            driver = drivers[0]
            driver_in_fanout = (self._pin_dev_key(driver), str(driver.Name)) in ctx.fanout
            if not driver_in_fanout:
                receivers = [p for p in pins if p is not driver]
                local_recvs: list[Any] = []
                remote_recvs: list[Any] = []
                for recv in receivers:
                    if (self._pin_dev_key(recv), str(recv.Name)) in ctx.fanout:
                        remote_recvs.append(recv)
                        continue
                    dx = abs(int(recv.Position.X) - int(driver.Position.X))
                    dy = abs(int(recv.Position.Y) - int(driver.Position.Y))
                    if net.style == "wire" or (dx <= 36 and dy <= 18):
                        local_recvs.append(recv)
                    else:
                        remote_recvs.append(recv)

                if local_recvs and (len(local_recvs) <= 2 or net.style == "wire"):
                    planned: list[tuple[Any, list[tuple[int, int]]]] = []
                    for recv in local_recvs:
                        path = self._find_two_pin_path(ctx, net.key, driver, recv)
                        if path is not None:
                            planned.append((recv, path))
                        else:
                            remote_recvs.append(recv)
                    if planned:
                        wired_horiz: tuple[int, list[int]] | None = None
                        for recv, path in planned:
                            if self._commit_polyline(circuit, ctx, net.key, path, pin_start=driver, pin_end=recv):
                                if wired_horiz is None:
                                    for idx in range(len(path) - 1):
                                        ax, ay = path[idx]
                                        bx, by = path[idx + 1]
                                        if ay == by and abs(bx - ax) >= 4:
                                            wired_horiz = (ay, sorted([ax, bx]))
                                            break
                            else:
                                remote_recvs.append(recv)
                        if not remote_recvs:
                            return
                        if wired_horiz is not None:
                            self._place_trunk_label(
                                circuit, ctx, net.key, wired_horiz[0], wired_horiz[1], driver, library=driver_label
                            )
                        else:
                            self._place_label_for_pin(circuit, ctx, driver_label, net.key, driver)
                        for recv in remote_recvs:
                            self._place_label_for_pin(circuit, ctx, receiver_label, net.key, recv)
                        return

        for pin in pins:
            library = driver_label if str(pin.Type) == _CONTROL_OUT else receiver_label
            self._place_label_for_pin(circuit, ctx, library, net.key, pin)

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
        ix, iy = int(round(x)), int(round(y))
        sub.UnrotatedLeft = ix
        sub.UnrotatedTop = iy
        if sub_spec.flip_h:
            sub.HorizontallyFlipped = True
        if sub_spec.flip_v:
            sub.VerticallyFlipped = True
        if sub_spec.rotation is not None:
            sub.RotationAngle = int(round(sub_spec.rotation)) % 360
        sub.SetName(sub_spec.key)
        for param_name, param_value in sub_spec.parameters.items():
            sub.SetVariableValue(str(param_name), str(param_value))
        if sub_spec.anchor_pin is not None:
            ap = self._pin(sub, sub_spec.anchor_pin)
            sub.UnrotatedLeft = int(sub.UnrotatedLeft) + (ix - int(ap.Position.X))
            sub.UnrotatedTop = int(sub.UnrotatedTop) + (iy - int(ap.Position.Y))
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
        ctx = _RoutingContext()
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
            ix, iy = int(round(x)), int(round(y))
            device.UnrotatedLeft = ix
            device.UnrotatedTop = iy
            if spec.flip_h:
                device.HorizontallyFlipped = True
            if spec.flip_v:
                device.VerticallyFlipped = True
            if spec.rotation is not None:
                device.RotationAngle = int(round(spec.rotation)) % 360
            device.SetName(spec.key)
            self._apply_parameters(device, spec.key, spec.parameters)
            if spec.anchor_pin is not None:
                ap = self._pin(device, spec.anchor_pin)
                device.UnrotatedLeft = int(device.UnrotatedLeft) + (ix - int(ap.Position.X))
                device.UnrotatedTop = int(device.UnrotatedTop) + (iy - int(ap.Position.Y))
            instances[spec.key] = device
            ctx.device_rects[spec.key] = _device_rect(device)
            ctx.device_zones[spec.key] = spec.zone
        base_index = len(devices)
        for offset, sub_spec in enumerate(subsystems):
            sub = self._build_subsystem(circuit, sub_spec, base_index + offset)
            instances[sub_spec.key] = sub
            built_subsystems.append((sub_spec, sub))
            ctx.device_rects[sub_spec.key] = _device_rect(sub)
            ctx.device_zones[sub_spec.key] = "control"

        resolved_nets: list[tuple[NetSpec, list[Any], bool]] = []
        for net in nets:
            pins: list[Any] = []
            for ep in net.endpoints:
                device_key, pin_name = ep.split(".", 1)
                if device_key not in instances:
                    raise KeyError("unknown device in net " + net.key + ": " + device_key)
                pin = self._pin(instances[device_key], pin_name)
                pins.append(pin)
                ctx.pin_net[self._pin_coords(pin)] = net.key
            is_ctrl = self._is_control_net(pins, net.key)
            resolved_nets.append((net, pins, is_ctrl))

        self._precompute_fanouts(instances, nets, ctx)

        power_nets = [item for item in resolved_nets if (not item[2]) and item[0].kind != "ground"]
        ground_nets = [item for item in resolved_nets if (not item[2]) and item[0].kind == "ground"]
        control_nets = [item for item in resolved_nets if item[2]]

        for net, pins, _ in power_nets:
            self._connect_electrical_net(circuit, ctx, pins, net)
        for net, pins, _ in ground_nets:
            self._connect_electrical_net(circuit, ctx, pins, net)
        for net, pins, _ in control_nets:
            self._connect_control_net(circuit, ctx, pins, net)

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

    def export_png(
        self,
        design: Any,
        path: str | Path,
        pixels_per_cell: int = 20,
        margin_cells: int = 2,
    ) -> bool:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        return bool(design.Circuit.SaveAsPng(str(target), float(pixels_per_cell), float(margin_cells)))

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
