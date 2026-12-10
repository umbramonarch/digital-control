import math
import numpy as np


def log_freq_grid(f_min_hz: float, f_max_hz: float, num_points: int) -> np.ndarray:
    return np.logspace(math.log10(f_min_hz), math.log10(f_max_hz), int(num_points))


def bode_from_complex(freqs_hz: np.ndarray, resp: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mag_db = 20 * np.log10(np.maximum(np.abs(resp), np.finfo(float).tiny))
    phase_rad = np.unwrap(np.angle(resp))
    phase_deg = phase_rad * (180 / math.pi)
    if len(phase_deg) > 0:
        while phase_deg[0] > 0.0:
            phase_deg = phase_deg - 360
        while phase_deg[0] <= -360:
            phase_deg = phase_deg + 360
    return mag_db, phase_deg


def compute_margins(freqs_hz: np.ndarray, mag_db: np.ndarray, phase_deg: np.ndarray) -> dict[str, float | None]:
    fc_hz: float | None = None
    pm_deg: float | None = None
    if len(mag_db) > 1:
        gc_cross = np.where((mag_db[:-1] >= 0.0) & (mag_db[1:] < 0.0))[0]
        if len(gc_cross) > 0:
            idx = int(gc_cross[0])
            m0 = float(mag_db[idx])
            m1 = float(mag_db[idx + 1])
            frac = m0 / (m0 - m1)
            f0 = float(freqs_hz[idx])
            f1 = float(freqs_hz[idx + 1])
            fc_hz = f0 * ((f1 / f0) ** frac)
            ph_gc = float(phase_deg[idx]) + frac * (float(phase_deg[idx + 1]) - float(phase_deg[idx]))
            pm_deg = 180 + ph_gc

    f180_hz: float | None = None
    gm_db: float | None = None
    if len(phase_deg) > 1:
        p_lo = phase_deg[:-1]
        p_hi = phase_deg[1:]
        ph_cross = np.where(((p_lo > -180) & (p_hi <= -180)) | ((p_lo < -180) & (p_hi >= -180)))[0]
        for raw_idx in ph_cross:
            idx = int(raw_idx)
            p0 = float(phase_deg[idx])
            p1 = float(phase_deg[idx + 1])
            frac = (p0 + 180) / (p0 - p1)
            f0 = float(freqs_hz[idx])
            f1 = float(freqs_hz[idx + 1])
            f_cross = f0 * ((f1 / f0) ** frac)
            m_cross = float(mag_db[idx]) + frac * (float(mag_db[idx + 1]) - float(mag_db[idx]))
            cand_gm = -m_cross
            if gm_db is None or cand_gm < gm_db:
                gm_db = cand_gm
                f180_hz = f_cross

    if gm_db is None and len(mag_db) > 0:
        gm_db = float(-mag_db[-1])

    return {
        "fc_hz": fc_hz,
        "pm_deg": pm_deg,
        "f180_hz": f180_hz,
        "gm_db": gm_db,
    }
