from __future__ import annotations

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
