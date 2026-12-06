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
