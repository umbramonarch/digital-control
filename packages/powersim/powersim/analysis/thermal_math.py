from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import numpy as np
from scipy.integrate import solve_ivp
from scipy.signal import windows


def solve_foster_thermal_transient(
    power_profile_fn: Callable[[float], float],
    r_th_list: Sequence[float],
    c_th_list: Sequence[float],
    t_amb_c: float,
    t_end_s: float,
    n_points: int = 200,
) -> dict[str, Any]:
    r_arr = np.asarray(r_th_list, dtype=float)
    c_arr = np.asarray(c_th_list, dtype=float)
    if len(r_arr) == 0 or len(r_arr) != len(c_arr):
        raise ValueError("r_th_list and c_th_list must be non-empty and equal length")

    t_eval = np.linspace(0.0, float(t_end_s), int(n_points))
    inv_c = 1.0 / c_arr
    inv_rc = 1.0 / (r_arr * c_arr)

    def _rhs(t: float, y: np.ndarray) -> np.ndarray:
        p = float(power_profile_fn(float(t)))
        return p * inv_c - y * inv_rc

    sol = solve_ivp(
        _rhs,
        (0.0, float(t_end_s)),
        np.zeros(len(r_arr), dtype=float),
        method="Radau",
        t_eval=t_eval,
    )
    if not sol.success:
        raise RuntimeError("thermal solver failed: " + str(sol.message))

    delta_t = np.sum(sol.y, axis=0)
    t_j = float(t_amb_c) + delta_t
    p_end = float(power_profile_fn(float(t_end_s)))
    r_th_total = float(np.sum(r_arr))
    return {
        "time_s": [float(x) for x in sol.t],
        "t_j_c": [float(x) for x in t_j],
        "t_j_peak_c": float(np.max(t_j)),
        "t_j_final_c": float(t_j[-1]),
        "t_j_steady_dc_c": float(t_amb_c) + p_end * r_th_total,
        "r_th_total_k_per_w": r_th_total,
    }


def evaluate_derating_item(
    component_id: str,
    parameter: str,
    actual: float,
    rated: float,
    max_ratio: float,
    unit: str,
) -> dict[str, Any]:
    ratio = (float(actual) / float(rated)) if float(rated) > 0.0 else 0.0
    margin_pct = (float(max_ratio) - ratio) * float(100)
    return {
        "component": component_id,
        "parameter": parameter,
        "actual": float(actual),
        "rated": float(rated),
        "utilization_ratio": float(ratio),
        "limit_ratio": float(max_ratio),
        "margin_pct": float(margin_pct),
        "unit": unit,
        "passed": ratio <= float(max_ratio),
    }


def compute_conducted_emi_fft(
    time_s: Sequence[float],
    signal: Sequence[float],
    mask_points_hz_db: Sequence[Sequence[float]],
    unit_scale: float | None = None,
    max_output_points: int = 400,
) -> dict[str, Any]:
    t = np.asarray(time_s, dtype=float)
    y = np.asarray(signal, dtype=float)
    if len(t) < 16 or len(t) != len(y):
        return {"available": False, "reason": "insufficient waveform samples"}

    scale = float(unit_scale) if unit_scale is not None else float(10 ** 6)
    f_min = float(mask_points_hz_db[0][0])
    f_max = float(mask_points_hz_db[-1][0])

    dt_median = float(np.median(np.diff(t)))
    if dt_median <= 0.0:
        return {"available": False, "reason": "non-monotonic timebase"}
    t_uniform = np.arange(float(t[0]), float(t[-1]), dt_median)
    if len(t_uniform) < 16:
        return {"available": False, "reason": "insufficient uniform samples"}
    y_uniform = np.interp(t_uniform, t, y)
    y_ac = y_uniform - float(np.mean(y_uniform))

    n = len(y_ac)
    win = windows.hann(n, sym=False)
    win_gain = float(np.sum(win)) * 0.5
    spec = np.abs(np.fft.rfft(y_ac * win)) / max(win_gain, 1.0)
    freqs = np.fft.rfftfreq(n, d=dt_median)

    in_band = (freqs >= f_min) & (freqs <= min(f_max, float(freqs[-1])))
    if not np.any(in_band):
        return {
            "available": False,
            "reason": "no FFT bins within CISPR mask range",
            "nyquist_hz": float(freqs[-1]),
        }

    f_band = freqs[in_band]
    eps = 1.0 / float(10 ** 12)
    db_mult = float(20)
    db_band = db_mult * np.log10(np.maximum(spec[in_band] * scale, eps))

    mask_f = np.asarray([float(pt[0]) for pt in mask_points_hz_db], dtype=float)
    mask_l = np.asarray([float(pt[1]) for pt in mask_points_hz_db], dtype=float)
    mask_interp = np.interp(np.log10(f_band), np.log10(mask_f), mask_l)

    margin_arr = mask_interp - db_band
    worst_idx = int(np.argmin(margin_arr))
    peak_idx = int(np.argmax(db_band))

    if len(f_band) > int(max_output_points):
        step = max(1, len(f_band) // int(max_output_points))
        f_out = f_band[::step]
        db_out = db_band[::step]
        mask_out = mask_interp[::step]
    else:
        f_out = f_band
        db_out = db_band
        mask_out = mask_interp

    return {
        "available": True,
        "nyquist_hz": float(freqs[-1]),
        "peak_freq_hz": float(f_band[peak_idx]),
        "peak_level_dbua": float(db_band[peak_idx]),
        "worst_margin_db": float(margin_arr[worst_idx]),
        "worst_freq_hz": float(f_band[worst_idx]),
        "passed": float(margin_arr[worst_idx]) >= 0.0,
        "frequencies_hz": [float(x) for x in f_out],
        "spectrum_dbua": [float(x) for x in db_out],
        "mask_dbua": [float(x) for x in mask_out],
    }
