from __future__ import annotations

from typing import Any

import numpy as np


def window_mask(time: np.ndarray, start: float | None, end: float | None) -> np.ndarray:
    mask = np.ones(len(time), dtype=bool)
    if start is not None:
        mask &= time >= start
    if end is not None:
        mask &= time <= end
    return mask


def window_values(signal: dict[str, Any], start: float | None, end: float | None, samples: int | None = None) -> np.ndarray:
    time = np.asarray(signal["time"], dtype=float)
    values = np.asarray(signal["values"], dtype=float)
    if len(time) == 0:
        raise ValueError("empty signal")
    start_value = float(time[0]) if start is None else float(start)
    end_value = float(time[-1]) if end is None else float(end)
    if end_value < start_value:
        raise ValueError("inverted analysis window")
    count = int(samples or 128)
    grid = np.linspace(start_value, end_value, count)
    return np.interp(grid, time, values)


def window_grid(signal: dict[str, Any], start: float | None, end: float | None, samples: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    time = np.asarray(signal["time"], dtype=float)
    values = np.asarray(signal["values"], dtype=float)
    if len(time) == 0:
        raise ValueError("empty signal")
    start_value = float(time[0]) if start is None else float(start)
    end_value = float(time[-1]) if end is None else float(end)
    if end_value < start_value:
        raise ValueError("inverted analysis window")
    count = int(samples or 128)
    grid = np.linspace(start_value, end_value, count)
    return grid, np.interp(grid, time, values)


def raw_window(signal: dict[str, Any], start: float | None, end: float | None) -> tuple[np.ndarray, np.ndarray]:
    time = np.asarray(signal["time"], dtype=float)
    values = np.asarray(signal["values"], dtype=float)
    mask = window_mask(time, start, end)
    if not np.any(mask):
        raise ValueError("empty analysis window")
    return time[mask], values[mask]


def raw_window_values(signal: dict[str, Any], start: float | None, end: float | None) -> np.ndarray:
    return raw_window(signal, start, end)[1]


def time_weighted_mean(time: np.ndarray, values: np.ndarray) -> float:
    if len(values) == 1 or time[-1] == time[0]:
        return float(values[-1])
    widths = np.diff(time)
    integral = np.sum((values[:-1] + values[1:]) * widths * 0.5)
    return float(integral / (time[-1] - time[0]))


def extract_metric(spec: dict[str, Any], signals: dict[str, dict[str, Any]]) -> float:
    signal = signals[spec["signal"]]
    kind = spec["type"]
    if kind == "mean":
        raw_time, raw = raw_window(signal, spec.get("start_s"), spec.get("end_s"))
        return time_weighted_mean(raw_time, raw)
    if kind == "min":
        return float(np.min(raw_window_values(signal, spec.get("start_s"), spec.get("end_s"))))
    if kind == "max":
        return float(np.max(raw_window_values(signal, spec.get("start_s"), spec.get("end_s"))))
    if kind == "peak_to_peak":
        raw = raw_window_values(signal, spec.get("start_s"), spec.get("end_s"))
        return float(np.max(raw) - np.min(raw))
    if kind == "final":
        return float(raw_window_values(signal, spec.get("start_s"), spec.get("end_s"))[-1])
    if kind == "rms":
        raw_time, raw = raw_window(signal, spec.get("start_s"), spec.get("end_s"))
        return float(np.sqrt(time_weighted_mean(raw_time, np.square(raw))))
    if kind == "mean_absolute":
        raw_time, raw = raw_window(signal, spec.get("start_s"), spec.get("end_s"))
        return time_weighted_mean(raw_time, np.abs(raw))
    if kind == "first_gte_time":
        raw_time, raw = raw_window(signal, spec.get("start_s"), spec.get("end_s"))
        matches = raw_time[raw >= spec["value"]]
        return float(matches[0]) if len(matches) else float(spec.get("missing_value", raw_time[-1]))
    if kind == "first_eq_time":
        raw_time, raw = raw_window(signal, spec.get("start_s"), spec.get("end_s"))
        matches = raw_time[raw == spec["value"]]
        return float(matches[0]) if len(matches) else float(spec.get("missing_value", raw_time[-1]))
    if kind == "duration_eq":
        raw_time, raw = raw_window(signal, spec.get("start_s"), spec.get("end_s"))
        sample_s = float(np.median(np.diff(raw_time))) if len(raw_time) > 1 else 0.0
        return float(np.count_nonzero(raw == spec["value"]) * sample_s)
    if kind == "duration_gte":
        raw_time, raw = raw_window(signal, spec.get("start_s"), spec.get("end_s"))
        sample_s = float(np.median(np.diff(raw_time))) if len(raw_time) > 1 else 0.0
        return float(np.count_nonzero(raw >= spec["value"]) * sample_s)
    if kind == "transition_count":
        target = spec["value"]
        raw = raw_window_values(signal, spec.get("start_s"), spec.get("end_s"))
        entered = (raw[:-1] != target) & (raw[1:] == target)
        return float(np.count_nonzero(entered))
    raise ValueError("unknown metric type " + kind)


def extract_metrics(specs: list[dict[str, Any]], signals: dict[str, dict[str, Any]]) -> dict[str, float]:
    return {spec["id"]: extract_metric(spec, signals) for spec in specs}


def evaluate_check(spec: dict[str, Any], metrics: dict[str, float]) -> dict[str, Any]:
    metric_id = spec["metric"]
    actual = metrics.get(metric_id)
    if actual is None:
        status = "error"
    else:
        op = spec["op"]
        if op == "between":
            passed = spec["min"] <= actual <= spec["max"]
        elif op == "lt":
            passed = actual < spec["value"]
        elif op == "lte":
            passed = actual <= spec["value"]
        elif op == "gt":
            passed = actual > spec["value"]
        elif op == "gte":
            passed = actual >= spec["value"]
        elif op == "eq":
            passed = actual == spec["value"]
        elif op == "abs_lte":
            passed = abs(actual - spec["target"]) <= spec["tolerance"]
        else:
            raise ValueError("unknown check operator " + op)
        status = "pass" if passed else "fail"
    return {
        "id": spec["id"],
        "metric": metric_id,
        "op": spec["op"],
        "actual": actual,
        "status": status,
        "severity": spec.get("severity", "blocking"),
    }


def evaluate_checks(specs: list[dict[str, Any]], metrics: dict[str, float]) -> list[dict[str, Any]]:
    return [evaluate_check(spec, metrics) for spec in specs]


def verdict_from_checks(checks: list[dict[str, Any]]) -> str:
    if any(check["status"] == "error" for check in checks):
        return "error"
    if any(check["status"] == "fail" and check["severity"] == "blocking" for check in checks):
        return "fail"
    return "pass"
