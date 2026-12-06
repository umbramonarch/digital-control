from __future__ import annotations

import itertools
from collections.abc import Callable
from typing import Any

import numpy as np
from scipy.stats import norm, qmc, spearmanr


def _within_limit(val: float, spec: dict[str, float]) -> bool:
    lo = spec.get("min")
    hi = spec.get("max")
    if lo is not None and val < float(lo):
        return False
    if hi is not None and val > float(hi):
        return False
    return True


def run_eva_and_mc(
    param_specs: dict[str, dict[str, float]],
    eval_fn: Callable[[dict[str, float]], dict[str, float]],
    limits: dict[str, dict[str, float]],
    n_trials: int,
    seed: int,
) -> dict[str, Any]:
    names = sorted(param_specs.keys())
    k = len(names)
    nominal_params = {name: float(param_specs[name]["nominal"]) for name in names}
    min_params = {name: float(param_specs[name]["min"]) for name in names}
    max_params = {name: float(param_specs[name]["max"]) for name in names}

    nominal_metrics = eval_fn(nominal_params)
    metric_names = sorted(nominal_metrics.keys())

    eva_samples: list[dict[str, Any]] = []
    if 2 ** k <= 256:
        for bits in itertools.product((0, 1), repeat=k):
            corner = {
                name: (max_params[name] if bit else min_params[name])
                for name, bit in zip(names, bits)
            }
            eva_samples.append({"params": corner, "metrics": eval_fn(corner)})
    else:
        sens_signs: dict[str, dict[str, int]] = {m: {} for m in metric_names}
        for name in names:
            p_lo = dict(nominal_params)
            p_hi = dict(nominal_params)
            p_lo[name] = min_params[name]
            p_hi[name] = max_params[name]
            m_lo = eval_fn(p_lo)
            m_hi = eval_fn(p_hi)
            eva_samples.append({"params": p_lo, "metrics": m_lo})
            eva_samples.append({"params": p_hi, "metrics": m_hi})
            for m in metric_names:
                sens_signs[m][name] = 1 if float(m_hi[m]) >= float(m_lo[m]) else -1
        for m in metric_names:
            c_min: dict[str, float] = {}
            c_max: dict[str, float] = {}
            for name in names:
                if sens_signs[m][name] >= 0:
                    c_min[name] = min_params[name]
                    c_max[name] = max_params[name]
                else:
                    c_min[name] = max_params[name]
                    c_max[name] = min_params[name]
            eva_samples.append({"params": c_min, "metrics": eval_fn(c_min)})
            eva_samples.append({"params": c_max, "metrics": eval_fn(c_max)})

    eva_summary: dict[str, Any] = {}
    eva_all_pass = True
    for m in metric_names:
        vals = [float(item["metrics"][m]) for item in eva_samples]
        min_idx = int(np.argmin(vals))
        max_idx = int(np.argmax(vals))
        m_min = vals[min_idx]
        m_max = vals[max_idx]
        lim = limits.get(m, {})
        passed = _within_limit(m_min, lim) and _within_limit(m_max, lim)
        if not passed:
            eva_all_pass = False
        eva_summary[m] = {
            "nominal": float(nominal_metrics[m]),
            "eva_min": m_min,
            "eva_max": m_max,
            "limit_min": lim.get("min"),
            "limit_max": lim.get("max"),
            "passed": passed,
            "worst_low_params": eva_samples[min_idx]["params"],
            "worst_high_params": eva_samples[max_idx]["params"],
        }

    sampler = qmc.LatinHypercube(d=k, seed=int(seed))
    u = sampler.random(n=int(n_trials))
    eps_q = 1.0 / float(1000)
    u_clipped = np.clip(u, eps_q, 1.0 - eps_q)
    z = norm.ppf(u_clipped)
    three_sigma = float(3)

    mc_inputs: list[dict[str, float]] = []
    mc_metrics_list: list[dict[str, float]] = []
    for row_idx in range(int(n_trials)):
        sample: dict[str, float] = {}
        for col_idx, name in enumerate(names):
            nom = nominal_params[name]
            lo = min_params[name]
            hi = max_params[name]
            if float(z[row_idx, col_idx]) >= 0.0:
                sigma = (hi - nom) / three_sigma
            else:
                sigma = (nom - lo) / three_sigma
            val = nom + float(z[row_idx, col_idx]) * sigma
            sample[name] = max(lo, min(hi, val))
        mc_inputs.append(sample)
        mc_metrics_list.append(eval_fn(sample))

    p_lo_pct = float(5)
    p_mid_pct = float(50)
    p_hi_pct = float(95)
    pct_scale = float(100)

    mc_summary: dict[str, Any] = {}
    all_trial_passes = np.ones(int(n_trials), dtype=bool)
    tornado_by_metric: dict[str, list[dict[str, Any]]] = {}

    for m in metric_names:
        arr = np.asarray([float(item[m]) for item in mc_metrics_list], dtype=float)
        lim = limits.get(m, {})
        pass_mask = np.ones(int(n_trials), dtype=bool)
        if lim.get("min") is not None:
            pass_mask &= arr >= float(lim["min"])
        if lim.get("max") is not None:
            pass_mask &= arr <= float(lim["max"])
        all_trial_passes &= pass_mask

        mc_summary[m] = {
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr)),
            "min": float(np.min(arr)),
            "p05": float(np.percentile(arr, p_lo_pct)),
            "p50": float(np.percentile(arr, p_mid_pct)),
            "p95": float(np.percentile(arr, p_hi_pct)),
            "max": float(np.max(arr)),
            "yield_pct": float(np.mean(pass_mask)) * pct_scale,
            "samples": [float(x) for x in arr],
        }

        sens_items: list[dict[str, Any]] = []
        for name in names:
            x_arr = np.asarray([float(inp[name]) for inp in mc_inputs], dtype=float)
            if float(np.std(x_arr)) == 0.0 or float(np.std(arr)) == 0.0:
                rho = 0.0
            else:
                corr = spearmanr(x_arr, arr).statistic
                rho = float(corr) if np.isfinite(corr) else 0.0
            sens_items.append(
                {
                    "parameter": name,
                    "spearman_rho": rho,
                    "abs_rho": abs(rho),
                }
            )
        sens_items.sort(key=lambda item: item["abs_rho"], reverse=True)
        tornado_by_metric[m] = sens_items

    overall_yield_pct = float(np.mean(all_trial_passes)) * pct_scale
    return {
        "n_trials": int(n_trials),
        "seed": int(seed),
        "eva_corner_count": len(eva_samples),
        "eva_all_passed": eva_all_pass,
        "overall_mc_yield_pct": overall_yield_pct,
        "eva": eva_summary,
        "monte_carlo": mc_summary,
        "tornado": tornado_by_metric,
    }
