import numpy as np
from lab.core.signals import steady_window_stats


def compute_efficiency(
    time_s: np.ndarray,
    v_out: np.ndarray,
    i_load: np.ndarray,
    v_in: float,
    i_in: np.ndarray,
    t_start_s: float,
    t_end_s: float | None = None,
) -> dict[str, float]:
    p_out_arr = v_out * i_load
    p_in_arr = v_in * i_in
    p_out = steady_window_stats(time_s, p_out_arr, t_start_s, t_end_s)["mean"]
    p_in = steady_window_stats(time_s, p_in_arr, t_start_s, t_end_s)["mean"]
    pct_scale = 100
    eff = pct_scale * p_out / p_in if p_in > 0.0 else 0.0
    return {
        "p_out_w": p_out,
        "p_in_w": p_in,
        "p_loss_w": max(0.0, p_in - p_out),
        "efficiency_pct": eff,
    }
