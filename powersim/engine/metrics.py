from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np


def _as_dict(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return item
    if hasattr(item, "model_dump"):
        return item.model_dump()
    raise TypeError("expected dict or model")


def window_mask(time: np.ndarray, start: float | None, end: float | None) -> np.ndarray:
    mask = np.ones(len(time), dtype=bool)
    if start is not None:
        mask &= time >= start
    if end is not None:
        mask &= time <= end
    return mask


def raw_window(signal: dict[str, Any], start: float | None, end: float | None) -> tuple[np.ndarray, np.ndarray]:
    time = np.asarray(signal["time"], dtype=float)
    values = np.asarray(signal["values"], dtype=float)
    if len(time) == 0:
        raise ValueError("empty analysis window")
    mask = window_mask(time, start, end)
    if not np.any(mask):
        lo = float(time[0]) if start is None else float(start)
        hi = float(time[-1]) if end is None else float(end)
        prior = np.flatnonzero(time <= lo)
        index = int(prior[-1]) if len(prior) else 0
        held = float(values[index])
        return np.array([lo, hi], dtype=float), np.array([held, held], dtype=float)
    win_time = time[mask]
    win_values = values[mask]
    if start is not None and win_time[0] > start:
        prior = np.flatnonzero(time < start)
        if len(prior):
            win_time = np.concatenate((np.array([float(start)]), win_time))
            win_values = np.concatenate((np.array([float(values[int(prior[-1])])]), win_values))
    return win_time, win_values


def interval_duration(raw_time: np.ndarray, selected: np.ndarray) -> float:
    if len(raw_time) < 2:
        return 0.0
    widths = np.diff(raw_time)
    return float(np.sum(widths[selected[:-1]]))


def subharmonic_ratio_db(raw_time: np.ndarray, raw: np.ndarray, f_sw_hz: float) -> float:
    points_per_cycle = 16
    band_fraction = 3 / 20
    cycles = int(np.floor((raw_time[-1] - raw_time[0]) * f_sw_hz))
    cycles -= cycles % 2
    if cycles < 2:
        raise ValueError("subharmonic_ratio_db window must span at least two switching cycles")
    count = cycles * points_per_cycle
    grid = raw_time[0] + np.arange(count) / (points_per_cycle * f_sw_hz)
    resampled = np.interp(grid, raw_time, raw)
    resampled = resampled - np.mean(resampled)
    spectrum = np.abs(np.fft.rfft(resampled * np.hanning(count)))
    freqs = np.fft.rfftfreq(count, d=1.0 / (points_per_cycle * f_sw_hz))
    half_band = np.abs(freqs - f_sw_hz / 2.0) <= band_fraction * f_sw_hz / 2.0
    fund_band = np.abs(freqs - f_sw_hz) <= band_fraction * f_sw_hz
    mag_half = float(np.max(spectrum[half_band]))
    mag_fund = float(np.max(spectrum[fund_band]))
    tiny = float(np.finfo(float).tiny)
    return float(20 * np.log10(max(mag_half, tiny) / max(mag_fund, tiny)))


def raw_window_values(signal: dict[str, Any], start: float | None, end: float | None) -> np.ndarray:
    return raw_window(signal, start, end)[1]


def time_weighted_mean(time: np.ndarray, values: np.ndarray) -> float:
    if len(values) == 1 or time[-1] == time[0]:
        return float(values[-1])
    widths = np.diff(time)
    integral = float(np.dot(values[:-1] + values[1:], widths) * 0.5)
    return float(integral / (time[-1] - time[0]))


def extract_metric(spec: Any, signals: dict[str, dict[str, Any]]) -> float:
    item = _as_dict(spec)
    signal = signals[item["signal"]]
    kind = item["type"]
    start_s = item.get("start_s")
    end_s = item.get("end_s")
    if kind == "mean":
        raw_time, raw = raw_window(signal, start_s, end_s)
        return time_weighted_mean(raw_time, raw)
    if kind == "min":
        return float(np.min(raw_window_values(signal, start_s, end_s)))
    if kind == "max":
        return float(np.max(raw_window_values(signal, start_s, end_s)))
    if kind == "peak_to_peak":
        raw = raw_window_values(signal, start_s, end_s)
        return float(np.max(raw) - np.min(raw))
    if kind == "final":
        return float(raw_window_values(signal, start_s, end_s)[-1])
    if kind == "rms":
        raw_time, raw = raw_window(signal, start_s, end_s)
        return float(np.sqrt(time_weighted_mean(raw_time, np.square(raw))))
    if kind == "mean_absolute":
        raw_time, raw = raw_window(signal, start_s, end_s)
        return time_weighted_mean(raw_time, np.abs(raw))
    if kind == "first_gte_time":
        raw_time, raw = raw_window(signal, start_s, end_s)
        matches = raw_time[raw >= float(item["value"])]
        if len(matches):
            return float(matches[0])
        missing = item.get("missing_value")
        return float(raw_time[-1] if missing is None else missing)
    if kind == "first_lte_time":
        raw_time, raw = raw_window(signal, start_s, end_s)
        matches = raw_time[raw <= float(item["value"])]
        if len(matches):
            return float(matches[0])
        missing = item.get("missing_value")
        return float(raw_time[-1] if missing is None else missing)
    if kind == "subharmonic_ratio_db":
        raw_time, raw = raw_window(signal, start_s, end_s)
        return subharmonic_ratio_db(raw_time, raw, float(item["value"]))
    if kind == "first_eq_time":
        raw_time, raw = raw_window(signal, start_s, end_s)
        matches = raw_time[raw == float(item["value"])]
        if len(matches):
            return float(matches[0])
        missing = item.get("missing_value")
        return float(raw_time[-1] if missing is None else missing)
    if kind == "duration_eq":
        raw_time, raw = raw_window(signal, start_s, end_s)
        return interval_duration(raw_time, raw == float(item["value"]))
    if kind == "duration_gte":
        raw_time, raw = raw_window(signal, start_s, end_s)
        return interval_duration(raw_time, raw >= float(item["value"]))
    if kind == "transition_count":
        target = float(item["value"])
        raw = raw_window_values(signal, start_s, end_s)
        if len(raw) < 2:
            return 0.0
        entered = (raw[:-1] != target) & (raw[1:] == target)
        return float(np.count_nonzero(entered))
    if kind == "settling_time_s":
        raw_time, raw = raw_window(signal, start_s, end_s)
        target = float(item["target"])
        tolerance = float(item["tolerance"])
        outside = np.flatnonzero(np.abs(raw - target) > tolerance)
        if len(outside) == 0:
            return 0.0
        last_out = int(outside[-1])
        if last_out >= len(raw) - 1:
            return float(raw_time[-1] - raw_time[0])
        return float(raw_time[last_out + 1] - raw_time[0])
    raise ValueError("unknown metric type " + str(kind))


def extract_metrics(specs: Sequence[Any], signals: dict[str, dict[str, Any]]) -> dict[str, float]:
    return {_as_dict(spec)["id"]: extract_metric(spec, signals) for spec in specs}


def evaluate_check(spec: Any, metrics: dict[str, float]) -> dict[str, Any]:
    item = _as_dict(spec)
    metric_id = item["metric"]
    actual = metrics.get(metric_id)
    op = item["op"]
    if actual is None:
        status = "error"
    else:
        if op == "between":
            passed = float(item["min"]) <= actual <= float(item["max"])
        elif op == "lt":
            passed = actual < float(item["value"])
        elif op == "lte":
            passed = actual <= float(item["value"])
        elif op == "gt":
            passed = actual > float(item["value"])
        elif op == "gte":
            passed = actual >= float(item["value"])
        elif op == "eq":
            passed = actual == float(item["value"])
        elif op == "abs_lte":
            passed = abs(actual - float(item["target"])) <= float(item["tolerance"])
        else:
            raise ValueError("unknown check operator " + str(op))
        status = "pass" if passed else "fail"
    severity = item.get("severity")
    return {
        "id": item["id"],
        "metric": metric_id,
        "op": op,
        "actual": actual,
        "status": status,
        "severity": "blocking" if severity is None else severity,
    }


def evaluate_checks(specs: Sequence[Any], metrics: dict[str, float]) -> list[dict[str, Any]]:
    return [evaluate_check(spec, metrics) for spec in specs]


def verdict_from_checks(checks: Sequence[dict[str, Any]]) -> str:
    if any(check["status"] == "error" for check in checks):
        return "error"
    if any(check["status"] == "fail" and check["severity"] == "blocking" for check in checks):
        return "fail"
    return "pass"
