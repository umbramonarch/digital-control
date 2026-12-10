import numpy as np


def decimate_envelope(time_s: np.ndarray, values: np.ndarray, max_points: int) -> tuple[list[float], list[float]]:
    count = len(values)
    if count == 0:
        return [], []
    if count <= max_points or max_points < 4:
        return [float(x) for x in time_s], [float(v) for v in values]
    buckets = max(1, (max_points - 2) // 2)
    edges = np.linspace(1, count - 1, buckets + 1, dtype=int)
    selected = [0, count - 1]
    for idx in range(buckets):
        start = int(edges[idx])
        stop = int(edges[idx + 1])
        if stop <= start:
            continue
        seg = values[start:stop]
        selected.append(start + int(np.argmin(seg)))
        selected.append(start + int(np.argmax(seg)))
    idx_arr = np.unique(np.asarray(selected, dtype=int))
    return [float(x) for x in time_s[idx_arr]], [float(v) for v in values[idx_arr]]


def steady_window_stats(
    time_s: np.ndarray,
    values: np.ndarray,
    t_start_s: float,
    t_end_s: float | None = None,
) -> dict[str, float]:
    if len(time_s) == 0 or len(values) == 0:
        return {"mean": 0.0, "min": 0.0, "max": 0.0, "pp": 0.0, "rms": 0.0}
    if t_end_s is None:
        mask = time_s >= t_start_s
    else:
        mask = (time_s >= t_start_s) & (time_s <= t_end_s)
    sub = values[mask]
    tsub = time_s[mask]
    if len(sub) == 0:
        sub = values[-1:]
        tsub = time_s[-1:]
    v_min = float(np.min(sub))
    v_max = float(np.max(sub))
    if len(sub) >= 2 and float(tsub[-1] - tsub[0]) > 0.0:
        dt = float(tsub[-1] - tsub[0])
        mean_val = float(np.trapezoid(sub, tsub) / dt)
        rms_val = float(np.sqrt(np.trapezoid(sub * sub, tsub) / dt))
    else:
        mean_val = float(np.mean(sub))
        rms_val = float(np.sqrt(np.mean(sub * sub)))
    return {
        "mean": mean_val,
        "min": v_min,
        "max": v_max,
        "pp": v_max - v_min,
        "rms": rms_val,
    }
