from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import control
import numpy as np


def log_frequency_grid(f_min_hz: float, f_max_hz: float, num_points: int) -> np.ndarray:
    return np.logspace(math.log10(float(f_min_hz)), math.log10(float(f_max_hz)), int(num_points))


def _normalize_unwrapped_phase(phase_deg: Sequence[float]) -> np.ndarray:
    arr = np.asarray(phase_deg, dtype=float)
    if len(arr) == 0:
        return arr
    unwrapped = np.degrees(np.unwrap(np.radians(arr)))
    full_turn = float(360)
    half_turn = float(180)
    quarter_turn = float(90)
    while unwrapped[0] > quarter_turn:
        unwrapped = unwrapped - full_turn
    while unwrapped[0] < -full_turn - half_turn:
        unwrapped = unwrapped + full_turn
    return unwrapped


def _find_crossing(
    freqs: np.ndarray,
    values: np.ndarray,
    target: float,
    other: np.ndarray,
    direction: str = "any",
) -> tuple[float | None, float | None]:
    shifted = values - float(target)
    for idx in range(len(freqs) - 1):
        v0 = float(shifted[idx])
        v1 = float(shifted[idx + 1])
        if direction == "falling" and not (v0 >= 0.0 and v1 <= 0.0 and (v0 > 0.0 or v1 < 0.0)):
            continue
        if direction == "any" and not ((v0 >= 0.0 and v1 <= 0.0) or (v0 <= 0.0 and v1 >= 0.0)):
            continue
        if v1 == v0:
            frac = 0.0
        else:
            frac = -v0 / (v1 - v0)
        frac = max(0.0, min(1.0, frac))
        log_f = math.log10(float(freqs[idx])) + frac * (
            math.log10(float(freqs[idx + 1])) - math.log10(float(freqs[idx]))
        )
        other_val = float(other[idx]) + frac * (float(other[idx + 1]) - float(other[idx]))
        return float(10) ** log_f, other_val
    return None, None


def bode_margins(
    freqs_hz: Sequence[float],
    mag_db: Sequence[float],
    phase_deg: Sequence[float],
) -> dict[str, Any]:
    freqs = np.asarray(freqs_hz, dtype=float)
    mag = np.asarray(mag_db, dtype=float)
    phase = _normalize_unwrapped_phase(phase_deg)
    if len(freqs) < 2:
        return {
            "crossover_hz": None,
            "phase_margin_deg": None,
            "phase_crossover_hz": None,
            "gain_margin_db": None,
            "sensitivity_peak_ms": None,
            "dc_gain_db": float(mag[0]) if len(mag) else None,
            "hf_gain_db": float(mag[-1]) if len(mag) else None,
        }

    fc_hz, phase_at_fc = _find_crossing(freqs, mag, 0.0, phase, direction="falling")
    if fc_hz is None:
        fc_hz, phase_at_fc = _find_crossing(freqs, mag, 0.0, phase, direction="any")
    pm_deg = (float(180) + float(phase_at_fc)) if phase_at_fc is not None else None

    f180_hz, mag_at_f180 = _find_crossing(freqs, phase, -float(180), mag, direction="falling")
    gm_db = (-float(mag_at_f180)) if mag_at_f180 is not None else None

    db_div = float(20)
    eps = 1.0 / float(10 ** 12)
    l_mag = np.power(float(10), mag / db_div)
    l_complex = l_mag * np.exp(1j * np.radians(phase))
    sensitivity = 1.0 / np.maximum(np.abs(1.0 + l_complex), eps)
    ms_peak = float(np.max(sensitivity))

    return {
        "crossover_hz": fc_hz,
        "phase_margin_deg": pm_deg,
        "phase_crossover_hz": f180_hz,
        "gain_margin_db": gm_db,
        "sensitivity_peak_ms": ms_peak,
        "dc_gain_db": float(mag[0]),
        "hf_gain_db": float(mag[-1]),
    }


def evaluate_complex_bode(freqs_hz: np.ndarray, response: np.ndarray) -> dict[str, Any]:
    eps = 1.0 / float(10 ** 12)
    db_mult = float(20)
    mag_db = db_mult * np.log10(np.maximum(np.abs(response), eps))
    phase_deg = np.degrees(np.unwrap(np.angle(response)))
    margins = bode_margins(freqs_hz, mag_db, phase_deg)
    return {
        "frequencies_hz": [float(x) for x in freqs_hz],
        "magnitude_db": [float(x) for x in mag_db],
        "phase_deg": [float(x) for x in _normalize_unwrapped_phase(phase_deg)],
        "margins": margins,
    }


def evaluate_tf_bode(tf_sys: Any, freqs_hz: np.ndarray) -> dict[str, Any]:
    omega = 2.0 * math.pi * np.asarray(freqs_hz, dtype=float)
    resp = control.frequency_response(tf_sys, omega)
    fresp = np.asarray(resp.frdata).reshape(-1)
    return evaluate_complex_bode(freqs_hz, fresp)


def type2_compensator_tf(
    gm_s: float,
    r_c1_ohm: float,
    c_c1_f: float,
    c_c2_f: float,
    r_out_ea_ohm: float,
    divider_gain: float,
) -> Any:
    gain = float(divider_gain) * float(gm_s) * float(r_out_ea_ohm)
    num = [gain * float(r_c1_ohm) * float(c_c1_f), gain]
    den = [
        float(r_out_ea_ohm) * float(r_c1_ohm) * float(c_c1_f) * float(c_c2_f),
        float(r_c1_ohm) * float(c_c1_f) + float(r_out_ea_ohm) * (float(c_c1_f) + float(c_c2_f)),
        1.0,
    ]
    return control.TransferFunction(num, den)


def digital_pi_delay_tf(
    kp: float,
    ki: float,
    ts_s: float,
    delay_samples: float,
    freqs_hz: np.ndarray,
) -> np.ndarray:
    omega = 2.0 * math.pi * np.asarray(freqs_hz, dtype=float)
    z = np.exp(1j * omega * float(ts_s))
    eps = 1.0 / float(10 ** 12)
    z_minus_1 = np.where(np.abs(z - 1.0) < eps, eps + 0j, z - 1.0)
    pi_z = float(kp) + float(ki) * float(ts_s) * z / z_minus_1
    jw_ts = 1j * omega * float(ts_s)
    zoh = np.where(np.abs(jw_ts) < eps, 1.0 + 0j, (1.0 - np.exp(-jw_ts)) / jw_ts)
    delay = np.exp(-1j * omega * float(delay_samples) * float(ts_s))
    return pi_z * zoh * delay


def middlebrook_input_filter_check(
    freqs_hz: np.ndarray,
    z_out_filter: np.ndarray,
    z_in_conv: np.ndarray,
    min_margin_db: float,
) -> dict[str, Any]:
    eps = 1.0 / float(10 ** 12)
    z_out_mag = np.maximum(np.abs(z_out_filter), eps)
    z_in_mag = np.maximum(np.abs(z_in_conv), eps)
    ratio_db = float(20) * np.log10(z_in_mag / z_out_mag)
    worst_idx = int(np.argmin(ratio_db))
    worst_margin = float(ratio_db[worst_idx])
    return {
        "min_margin_db": worst_margin,
        "required_margin_db": float(min_margin_db),
        "worst_frequency_hz": float(freqs_hz[worst_idx]),
        "max_z_out_ohm": float(np.max(z_out_mag)),
        "min_z_in_ohm": float(np.min(z_in_mag)),
        "passed": worst_margin >= float(min_margin_db),
        "frequencies_hz": [float(x) for x in freqs_hz],
        "z_out_mag_ohm": [float(x) for x in z_out_mag],
        "z_in_mag_ohm": [float(x) for x in z_in_mag],
        "margin_db": [float(x) for x in ratio_db],
    }


def compare_bode_curves(
    freqs_a: Sequence[float],
    mag_a: Sequence[float],
    phase_a: Sequence[float],
    freqs_b: Sequence[float],
    mag_b: Sequence[float],
    phase_b: Sequence[float],
) -> dict[str, Any]:
    fa = np.asarray(freqs_a, dtype=float)
    ma = np.asarray(mag_a, dtype=float)
    pa = _normalize_unwrapped_phase(phase_a)
    fb = np.asarray(freqs_b, dtype=float)
    mb = np.asarray(mag_b, dtype=float)
    pb = _normalize_unwrapped_phase(phase_b)

    f_lo = max(float(np.min(fa)), float(np.min(fb)))
    f_hi = min(float(np.max(fa)), float(np.max(fb)))
    mask = (fb >= f_lo) & (fb <= f_hi)
    if not np.any(mask):
        return {
            "overlap_points": 0,
            "max_mag_delta_db": None,
            "rms_mag_delta_db": None,
            "max_phase_delta_deg": None,
            "rms_phase_delta_deg": None,
        }
    log_fa = np.log10(fa)
    log_fb_ov = np.log10(fb[mask])
    ma_interp = np.interp(log_fb_ov, log_fa, ma)
    pa_interp = np.interp(log_fb_ov, log_fa, pa)
    mag_err = np.abs(ma_interp - mb[mask])
    phase_diff = (pa_interp - pb[mask] + float(180)) % float(360) - float(180)
    phase_err = np.abs(phase_diff)
    return {
        "overlap_points": int(np.sum(mask)),
        "max_mag_delta_db": float(np.max(mag_err)),
        "rms_mag_delta_db": float(np.sqrt(np.mean(np.square(mag_err)))),
        "max_phase_delta_deg": float(np.max(phase_err)),
        "rms_phase_delta_deg": float(np.sqrt(np.mean(np.square(phase_err)))),
    }
