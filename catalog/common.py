from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def piecewise_points(
    initial: float,
    events: tuple[Any, ...] | list[Any],
    edge_s: float,
    end_s: float,
    hold_extension_s: float,
) -> list[list[float]]:
    points = [[0.0, float(initial)]]
    current = float(initial)
    ordered = sorted(
        events,
        key=lambda item: float(item.time_s if hasattr(item, "time_s") else item["time_s"]),
    )
    for event in ordered:
        at = float(event.time_s if hasattr(event, "time_s") else event["time_s"])
        value = float(event.value if hasattr(event, "value") else event["value"])
        points.append([at, current])
        points.append([at + float(edge_s), value])
        current = value
    points.append([float(end_s) + float(hold_extension_s), current])
    return points


def clamp(value: float, low: float, high: float) -> float:
    val = float(value)
    lo = float(low)
    hi = float(high)
    if val < lo:
        return lo
    if val > hi:
        return hi
    return val


def fmt_c_double(value: float) -> str:
    return format(float(value), ".17g")


def strip_c_includes(c_source: str, headers: Iterable[str]) -> str:
    targets = set(headers)
    kept: list[str] = []
    for line in c_source.splitlines():
        if line.strip() in targets:
            continue
        kept.append(line)
    return "\n".join(kept)


ORIENT_HORIZ: int = 0
ORIENT_DOWN: int = 90
ORIENT_LEFT: int = 180
ORIENT_UP: int = 270


class RailCursor:
    def __init__(self, x: int, rail_y: int, series_gap: int = 4) -> None:
        self.x = int(x)
        self.rail_y = int(rail_y)
        self.series_gap = int(series_gap)

    def place_series(
        self,
        builder: Any,
        key: str,
        dev_type: str,
        parameters: dict[str, Any] | None,
        pins: dict[str, Any],
        anchor_pin: str = "P",
        width: int = 6,
        rotation: int = ORIENT_HORIZ,
        flip_h: bool = False,
        flip_v: bool = False,
        section: str = "power",
        gap_after: int | None = None,
    ) -> int:
        start_x = self.x
        builder.add_device(
            key,
            dev_type,
            parameters,
            pins=pins,
            position=(start_x, self.rail_y),
            rotation=rotation,
            flip_h=flip_h,
            flip_v=flip_v,
            anchor_pin=anchor_pin,
            section=section,
        )
        step = self.series_gap if gap_after is None else int(gap_after)
        self.x = start_x + int(width) + step
        return start_x + int(width)

    def advance(self, dx: int) -> int:
        self.x += int(dx)
        return self.x


class ShuntColumn:
    def __init__(self, x: int, rail_y: int, drop: int = 6, step_gap: int = 2) -> None:
        self.x = int(x)
        self.y = int(rail_y) + int(drop)
        self.step_gap = int(step_gap)

    def place_down(
        self,
        builder: Any,
        key: str,
        dev_type: str,
        parameters: dict[str, Any] | None,
        pins: dict[str, Any],
        anchor_pin: str = "P",
        height: int = 6,
        rotation: int = ORIENT_DOWN,
        flip_h: bool = False,
        flip_v: bool = False,
        section: str = "power",
        gap_after: int | None = None,
    ) -> int:
        top_y = self.y
        builder.add_device(
            key,
            dev_type,
            parameters,
            pins=pins,
            position=(self.x, top_y),
            rotation=rotation,
            flip_h=flip_h,
            flip_v=flip_v,
            anchor_pin=anchor_pin,
            section=section,
        )
        step = self.step_gap if gap_after is None else int(gap_after)
        self.y = top_y + int(height) + step
        return top_y + int(height)

    def place_diode_up(
        self,
        builder: Any,
        key: str,
        dev_type: str,
        parameters: dict[str, Any] | None,
        pins: dict[str, Any],
        section: str = "power",
        gap_after: int | None = None,
    ) -> int:
        return self.place_down(
            builder,
            key,
            dev_type,
            parameters,
            pins,
            anchor_pin="Cathode",
            height=6,
            rotation=ORIENT_UP,
            section=section,
            gap_after=gap_after,
        )


class FlowRow:
    def __init__(self, x: int, y: int, gap: int = 6) -> None:
        self.x = int(x)
        self.y = int(y)
        self.gap = int(gap)

    def place(
        self,
        builder: Any,
        key: str,
        dev_type: str,
        parameters: dict[str, Any] | None,
        pins: dict[str, Any],
        anchor_pin: str = "In",
        width: int = 4,
        rotation: int = ORIENT_HORIZ,
        flip_h: bool = False,
        flip_v: bool = False,
        section: str = "control",
        gap_after: int | None = None,
    ) -> int:
        start_x = self.x
        builder.add_device(
            key,
            dev_type,
            parameters,
            pins=pins,
            position=(start_x, self.y),
            rotation=rotation,
            flip_h=flip_h,
            flip_v=flip_v,
            anchor_pin=anchor_pin,
            section=section,
        )
        step = self.gap if gap_after is None else int(gap_after)
        self.x = start_x + int(width) + step
        return start_x + int(width)
