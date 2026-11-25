#!/usr/bin/env python3
"""Stage C: optimize the current-limit PI (Kp, fz; Ki = Kp*2*pi*fz) for the
current-limiting synchronous buck (non-ideal + thermal + fixes model).

Cost J per evaluation (3 scenario sims, shortened T_END):
    per phase: t_reach = first |iL_avg-I|<=5%I time (C_short s1: >= t_k0+0.3ms);
      ovs/uns = max over/undershoot fraction AFTER t_reach;
      settle = time from t_reach until |iL_avg-I|<=2%I holds for rest of W_k;
      sse = |mean(iL_avg last 1ms)-I|/I.
    J = sum_scen sum_phases [5*(ovs+uns) + 3*(t_reach-t_k0)/1e-3
        + settle/1e-3 + 20*sse]
        + 50 if classification/state-sequence wrong
        + 50 per phase with limit-cycle (pp of iL_avg in last 1 ms of W_k
          > 0.10*I_k, checked only if W_k extends >=2 ms beyond t_reach)
        + 20 per phase never reaching the 5% band.
iL_avg = 10 us moving average of iL on a uniform 1 us grid.
Phase window W_k = [t_k0, min(t_k0+10ms, phase end, sim end)].
C_short peak iL is reported separately (not part of J).

Search: 5x5 log grid then Nelder-Mead on (log Kp, log fz), clipped to bounds.
Robustness: chosen point must have no penalties at Vin 18/30 and
J(18), J(30) <= 1.5 * J(24).

Outputs: opt_log.csv, opt_result.json, plots/opt/J_heatmap.png,
plots/opt/compare_{C_short,B_80A,A_40A}.png, logs/opt.log
"""

import argparse
import csv
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.simba_env import load_simba_env

load_simba_env()  # before importing aesim.simba

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import aesim.simba as simba

from build_current_limit_buck import (
    SCENARIOS, build_design, model_params, make_thermal_data, control_dt)

PROJECT_DIR = Path(__file__).resolve().parent
OPT_DIR = PROJECT_DIR / "plots" / "opt"
LOG_DIR = PROJECT_DIR / "logs"

# ---- optimization problem definition -------------------------------------
SCEN_TEND    = {"C_short": 55e-3, "B_80A": 40e-3, "A_40A": 16e-3}
SCEN_PHASES  = {"C_short": (1, 2, 3), "B_80A": (2, 3), "A_40A": (3,)}
PHASE_LIMIT  = {1: 120.0, 2: 60.0, 3: 30.0}
EXPECT_CLASS = {"C_short": 1, "B_80A": 2, "A_40A": 3}
MAXWIN       = 10e-3                  # W_k capped at 10 ms
GRID_DT      = 1e-6                   # uniform resample grid for iL_avg
KP_LO, KP_HI = 0.001, 0.05
FZ_LO, FZ_HI = 100.0, 5000.0
BASELINE     = (0.006, 1000.0)
PASS1        = (0.001647, 345.7)
GRID_KP      = [0.002, 0.004, 0.008, 0.016, 0.032]
GRID_FZ      = [200.0, 500.0, 1000.0, 2000.0, 4000.0]

_logf = None


def log(msg):
    print(msg, flush=True)
    if _logf:
        _logf.write(msg + "\n")
        _logf.flush()


def signals_by_name(job):
    return {str(s.Name): s for s in job.Signals}


def _arr(seq):
    return np.asarray(seq, dtype=float)


def get_il_state(sigs, ts):
    """Return (t_il, iL, t_state, state). Sampled CS outputs have no time
    vector -> synthesize a uniform grid at Ts."""
    il_t, il_y = None, None
    for frag in ("L1 - Current", "L1 - Instantaneous Current", "CS_iL", "iL - Value"):
        for n, s in sigs.items():
            if frag in n:
                il_t, il_y = _arr(s.TimePoints), _arr(s.DataPoints)
                break
        if il_y is not None:
            break
    st_t, st_y = None, None
    for n, s in sigs.items():
        if "CS_state" in n or "state - Value" in n:
            st_t, st_y = _arr(s.TimePoints), _arr(s.DataPoints)
            break
    if st_y is not None and len(st_t) == 0:
        st_t = np.arange(len(st_y)) * ts
    return il_t, il_y, st_t, st_y


def state_runs(t, s):
    runs = []
    if t is None or len(t) == 0:
        return runs
    cur, t0 = s[0], t[0]
    for i in range(1, len(t)):
        if s[i] != cur:
            runs.append((int(round(cur)), t0, t[i]))
            cur, t0 = s[i], t[i]
    runs.append((int(round(cur)), t0, t[-1]))
    return runs


def compute_phase_metrics(runs, scen, tg, ila, t_end):
    """Pass-2 per-phase metrics on the uniform-grid 10 us MA iL signal.
    W_k = [t_k0, min(t_k0+10ms, phase end, sim end)]. Returns {phase: {...}}."""
    ph_res = {}
    for ph in SCEN_PHASES[scen]:
        lim = PHASE_LIMIT[ph]
        pr = [r for r in runs if r[0] == ph]
        if not pr:
            ph_res[ph] = {"missing": True}
            continue
        t_k0, t_k1 = pr[0][1], pr[-1][2]
        w1 = min(t_k0 + MAXWIN, t_k1, t_end)
        m = (tg >= t_k0) & (tg <= w1)
        if m.sum() < 3:
            ph_res[ph] = {"missing": True}
            continue
        seg, tt = ila[m], tg[m]
        err = np.abs(seg - lim)
        # t_reach: first entry into the +-5% band (C_short s1: after the
        # physical Cout-ringing peak -> start looking at t_k0 + 0.3 ms)
        t_start = t_k0 + (3e-4 if (scen == "C_short" and ph == 1) else 0.0)
        ok5 = (err <= 0.05 * lim) & (tt >= t_start)
        ri = int(np.argmax(ok5)) if ok5.any() else None
        if ri is None:
            t_reach, no_reach, post = w1, True, seg[-1:]
        else:
            t_reach, no_reach, post = tt[ri], False, seg[ri:]
        ovs = float(max(0.0, post.max() - lim) / lim)
        uns = float(max(0.0, lim - post.min()) / lim)
        v2 = np.nonzero(err[ri:] > 0.02 * lim)[0] if ri is not None else None
        if ri is None:
            settle = w1 - t_reach
        elif len(v2):
            settle = float(tt[ri + v2[-1]] - t_reach)
        else:
            settle = 0.0
        m1 = (tg >= w1 - 1e-3) & (tg <= w1)
        sse = float(abs(ila[m1].mean() - lim) / lim) if m1.any() else 1.0
        pp1 = float(ila[m1].max() - ila[m1].min()) if m1.any() else 0.0
        lc = bool(pp1 > 0.10 * lim and (w1 - t_reach) >= 2e-3)
        ph_res[ph] = {
            "t0": t_k0, "w": [t_k0, w1],
            "t_reach": float(t_reach), "no_reach": no_reach,
            "ovs": ovs, "uns": uns,
            "settle_s": settle, "sse": sse, "pp1": pp1,
            "limit_cycle": lc,
        }
    return ph_res


def sim_scen(args):
    """Worker: build + run one scenario. Returns metrics dict (picklable)."""
    scen, kp, ki, fz, vin, tend, norm = args
    out = {"scen": scen, "error": None}
    try:
        p = model_params("nonideal")
        p["KP"], p["KI"], p["VIN"], p["T_END"], p["VIN_NORM"] =             kp, ki, vin, tend, norm
        td = make_thermal_data(p)
        d = build_design(p, scen, SCENARIOS[scen], td)
        job = d.TransientAnalysis.NewJob()
        t0 = time.time()
        job.Run()
        out["wall_s"] = round(time.time() - t0, 2)

        sigs = signals_by_name(job)
        tl, il, ts_, st = get_il_state(sigs, control_dt(p))
        if il is None or st is None:
            out["error"] = "missing il/state signals"
            return out
        t_end = tl[-1]

        # iL on a uniform 1 us grid + 10 us moving average
        tg = np.arange(tl[0], t_end, GRID_DT)
        ilg = np.interp(tg, tl, il)
        k = int(round(10e-6 / GRID_DT))
        ila = np.convolve(ilg, np.ones(k) / k, mode="same")

        runs = state_runs(ts_, st)
        trip_t = next((t0 for s_, t0, _ in runs if s_ != 0), None)
        j = int(round(((trip_t or 0) + 150e-6) / control_dt(p)))
        classif = int(round(st[min(j, len(st) - 1)])) if len(st) else -1

        # state sequence must be non-decreasing once the fault starts
        seq_ok = True
        last = 0
        for s_, _, _ in runs:
            if s_ != 0 and s_ < last:
                seq_ok = False
            if s_ != 0:
                last = s_

        ph_res = compute_phase_metrics(runs, scen, tg, ila, t_end)

        out.update({
            "trip_t": trip_t, "classif": classif, "seq_ok": seq_ok,
            "phases": ph_res, "t_end": t_end,
            "ipeak": float(il.max()),
            # light trace for the compare plots (downsampled to ~5k pts)
            "trace_t": tg[::20].tolist(), "trace_ila": ila[::20].tolist(),
        })
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def eval_gains(kp, fz, vin=24.0, pool=None, norm=1):
    """Evaluate one (kp, fz) point: 3 scenario sims + J."""
    ki = kp * 2.0 * math.pi * fz
    tasks = [(scen, kp, ki, fz, vin, SCEN_TEND[scen], norm)
            for scen in SCEN_TEND]
    if pool is not None:
        results = list(pool.map(sim_scen, tasks))
    else:
        results = [sim_scen(t) for t in tasks]

    res = {"kp": kp, "fz": fz, "ki": ki, "vin": vin,
           "J": 0.0, "pen_wrong": 0, "pen_lc": 0, "pen_reach": 0,
           "scen": {}, "wall_s": 0.0}
    for r in results:
        res["wall_s"] += r.get("wall_s") or 0.0
        if r.get("error"):
            res["scen"][r["scen"]] = {"error": r["error"]}
            res["pen_wrong"] += 1
            continue
        J_scen = 0.0
        for ph, m in r["phases"].items():
            if m.get("missing"):
                res["pen_wrong"] += 1
                continue
            J_scen += (5.0 * (m["ovs"] + m["uns"])
                       + 3.0 * (m["t_reach"] - m["t0"]) / 1e-3
                       + m["settle_s"] / 1e-3
                       + 20.0 * m["sse"]
                       + (20.0 if m["no_reach"] else 0.0))
            res["pen_reach"] += int(m["no_reach"])
            if m["limit_cycle"]:
                res["pen_lc"] += 1
        if r["classif"] != EXPECT_CLASS[r["scen"]] or not r["seq_ok"]:
            res["pen_wrong"] += 1
        res["J"] += J_scen
        res["scen"][r["scen"]] = r
    res["J"] += 50.0 * res["pen_wrong"] + 50.0 * res["pen_lc"]
    res["norm"] = norm
    res["n_pen"] = res["pen_wrong"] + res["pen_lc"] + res["pen_reach"]
    return res


def clip(kp, fz):
    return min(max(kp, KP_LO), KP_HI), min(max(fz, FZ_LO), FZ_HI)


LOG_FIELDS = ["eval_id", "method", "kp", "fz", "ki", "vin", "J",
              "pen_wrong", "pen_lc", "pen_reach", "ipeak_C_short", "wall_s"]
for _sc in SCEN_TEND:
    for _ph in SCEN_PHASES[_sc]:
        for _mm in ("treach", "ovs", "uns", "settle", "sse", "lc"):
            LOG_FIELDS.append(f"{_sc}_s{_ph}_{_mm}")
LOG_FIELDS.append("note")


def log_row(w, eval_id, method, res, note=""):
    row = {"eval_id": eval_id, "method": method, "kp": res["kp"], "fz": res["fz"],
           "ki": res["ki"], "vin": res["vin"], "J": res["J"],
           "pen_wrong": res["pen_wrong"], "pen_lc": res["pen_lc"],
           "pen_reach": res["pen_reach"], "wall_s": res["wall_s"],
           "note": note}
    cs = res["scen"].get("C_short", {})
    row["ipeak_C_short"] = cs.get("ipeak")
    for scen, sr in res["scen"].items():
        if "phases" not in sr:
            continue
        for ph, m in sr["phases"].items():
            if m.get("missing"):
                continue
            p = f"{scen}_s{ph}"
            row[f"{p}_treach"] = m["t_reach"] - m["t0"]
            row[f"{p}_ovs"] = m["ovs"]
            row[f"{p}_uns"] = m["uns"]
            row[f"{p}_settle"] = m["settle_s"]
            row[f"{p}_sse"] = m["sse"]
            row[f"{p}_lc"] = int(m["limit_cycle"])
    w.writerow(row)


def loop_gain(kp, fz, vin=24.0, norm=0):
    """Loop gain for the short-circuit plant:
    L(s) = C(s) * Vin / (s*L_tot + R_tot) * e^{-1.5*Ts*s}  (Pade-3).
    With Vin normalisation C_eff = C*(24/vnc), vnc=clamp(vin,15,35), so the
    product C_eff*Vin is Vin-independent. Returns (wc_Hz, PM_deg)."""
    import control
    s = control.tf('s')
    ki = kp * 2.0 * math.pi * fz
    vnc = min(max(vin, 15.0), 35.0)
    C = (kp + ki / s) * (24.0 / vnc if norm else 1.0)
    L_tot = 4.7e-6 + 1e-6                     # L_out + short wiring L
    R_tot = 0.8e-3 + 0.25e-3 + 0.5e-3 + 10e-3  # DCR + shunt + Ron + short R
    P = vin / (s * L_tot + R_tot)
    num, den = control.pade(1.5 * 10e-6, 3)
    L = C * P * control.tf(num, den)
    gm, pm, wcg, wcp = control.margin(L)
    # wcp = gain crossover frequency (|L|=1), where PM is evaluated
    return float(wcp) / (2 * math.pi), float(pm)


def heatmap(grid_results, path):
    Jg = np.full((len(GRID_FZ), len(GRID_KP)), np.nan)
    for r in grid_results:
        try:
            i = GRID_FZ.index(r["fz"]); j = GRID_KP.index(r["kp"])
            Jg[i, j] = r["J"]
        except ValueError:
            pass
    fig, ax = plt.subplots(figsize=(7, 5))
    X, Y = np.meshgrid(np.array(GRID_KP), np.array(GRID_FZ))
    pc = ax.pcolormesh(X, Y, Jg, shading="auto", cmap="viridis_r")
    fig.colorbar(pc, ax=ax, label="J")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("Kp [duty/A]"); ax.set_ylabel("fz [Hz]")
    for (i, fz) in enumerate(GRID_FZ):
        for (j, kp) in enumerate(GRID_KP):
            v = Jg[i, j]
            if not np.isnan(v):
                ax.text(kp, fz, f"{v:.1f}", ha="center", va="center", fontsize=7)
    ax.set_title("cost J over gain grid")
    fig.tight_layout(); fig.savefig(path, dpi=110); plt.close(fig)


def compare_plot(scen, entries, path):
    """entries: list of (label, (t, ila), phases_dict)"""
    n = len(SCEN_PHASES[scen])
    fig, axes = plt.subplots(n, 1, figsize=(9, 3.2 * n), squeeze=False)
    for ax, ph in zip(axes.ravel(), SCEN_PHASES[scen]):
        lim = PHASE_LIMIT[ph]
        for lab, tr, m in entries:
            if tr[0] is None:
                continue
            t = np.asarray(tr[0]); y = np.asarray(tr[1])
            pm = (m or {}).get(ph) or {}
            w0 = pm.get("t0", 0.0); w1 = (pm.get("w") or [w0, w0 + MAXWIN])[1]
            lo, hi = w0 - 1e-3, w1 + 0.5e-3
            mm = (t >= lo) & (t <= hi)
            if mm.any():
                ax.plot(t[mm] * 1e3, y[mm], lw=0.9, label=lab)
        ax.axhline(lim, ls="--", lw=0.8, color="k")
        ax.set_ylabel(f"iL_avg [A]  s{ph}")
        ax.grid(True, alpha=0.3); ax.legend(fontsize=7)
    axes.ravel()[-1].set_xlabel("t [ms]")
    axes.ravel()[0].set_title(f"{scen}: phase transitions")
    fig.tight_layout(); fig.savefig(path, dpi=110); plt.close(fig)


def norm_check(workers):
    """Stage D step 1: pass-2 J at Vin 18/24/30 with VIN_NORM 0 vs 1
    (two runs each -> noise estimate) + loop-gain margins. Appends evals to
    opt_log.csv and writes the decision into opt_result.json."""
    global _logf
    LOG_DIR.mkdir(exist_ok=True)
    _logf = open(LOG_DIR / "opt.log", "a")
    if not simba.License.IsLicenseValid(False):
        log("SIMBA license not valid - cannot run.")
        return 2
    try:
        n_par = simba.License.NumberOfAvailableParallelSimulationLicense()
    except Exception:
        n_par = 1
    nw = workers if workers else max(1, min(4, n_par))
    if workers == -1:
        nw = 0
    log(f"norm-check: {n_par} licenses -> workers={nw or 'sequential'}")
    pool = ProcessPoolExecutor(max_workers=nw) if nw else None

    kp, fz = BASELINE
    logf_path = PROJECT_DIR / "opt_log.csv"
    eid = [0]
    res = {0: {v: [] for v in (18.0, 24.0, 30.0)},
           1: {v: [] for v in (18.0, 24.0, 30.0)}}
    t0 = time.time()
    with open(logf_path, "a", newline="") as f:
        logw = csv.DictWriter(f, fieldnames=LOG_FIELDS, extrasaction="ignore")
        for norm in (0, 1):
            for vin in (18.0, 24.0, 30.0):
                for rep in (1, 2):
                    eid[0] += 1
                    r = eval_gains(kp, fz, vin=vin, pool=pool, norm=norm)
                    log_row(logw, eid[0], f"norm{norm}", r,
                            note=f"rep{rep}")
                    res[norm][vin].append(r)
                    log(f"#{eid[0]:02d} norm={norm} vin={vin} rep{rep}: "
                        f"J={r['J']:.2f} pen={r['n_pen']} "
                        f"({time.time()-t0:.0f}s)")
    if pool is not None:
        pool.shutdown()

    Js = {n: {v: [r["J"] for r in res[n][v]] for v in res[n]} for n in res}
    pens = {n: sum(r["n_pen"] for v in res[n] for r in res[n][v]) for n in res}
    meanJ = {n: {v: sum(Js[n][v]) / len(Js[n][v]) for v in Js[n]} for n in Js}
    jmax = {n: max(meanJ[n].values()) for n in meanJ}
    noise = max(abs(a - b)
                for n in Js for v in Js[n] for a, b in [Js[n][v]])
    keep = (pens[1] == 0) and (jmax[1] < jmax[0] - noise)
    log(f"mean J: norm0={meanJ[0]}  norm1={meanJ[1]}")
    log(f"jmax: norm0={jmax[0]:.2f} norm1={jmax[1]:.2f} noise=+/-{noise:.2f} "
        f"pen0={pens[0]} pen1={pens[1]} -> VIN_NORM {'KEEP' if keep else 'DROP'}")

    margins = {}
    for n in (0, 1):
        margins[f"norm{n}"] = {}
        for v in (18.0, 24.0, 30.0):
            wc, pm = loop_gain(kp, fz, vin=v, norm=n)
            margins[f"norm{n}"][f"{v:g}V"] = {"crossover_Hz": wc,
                                             "phase_margin_deg": pm}
            log(f"  norm{n} vin={v:g}: wc={wc:.0f}Hz PM={pm:.1f}deg")

    rj = {}
    rp = PROJECT_DIR / "opt_result.json"
    if rp.exists():
        rj = json.load(open(rp))
    rj["vin_norm_decision"] = {
        "kept": bool(keep),
        "J_nonnormalised": Js[0], "J_normalised": Js[1],
        "mean_J_nonnorm": meanJ[0], "mean_J_norm": meanJ[1],
        "jmax_nonnorm": jmax[0], "jmax_norm": jmax[1],
        "noise_abs": noise, "pen_nonnorm": pens[0], "pen_norm": pens[1],
        "margins": margins,
        "gains": {"kp": kp, "fz": fz, "ki": kp * 2 * math.pi * fz}}
    json.dump(rj, open(rp, "w"), indent=2, default=float)
    log(f"decision -> opt_result.json ; evals appended to {logf_path}")
    return 0


def main():
    global _logf
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=0,
                    help="process pool size (0 = auto from license count, -1 = sequential)")
    ap.add_argument("--norm-check", action="store_true",
                    help="run the Vin-normalisation A/B only")
    args = ap.parse_args()
    if args.norm_check:
        return norm_check(args.workers)

    LOG_DIR.mkdir(exist_ok=True)
    OPT_DIR.mkdir(parents=True, exist_ok=True)
    _logf = open(LOG_DIR / "opt.log", "w")

    if not simba.License.IsLicenseValid(False):
        log("SIMBA license not valid - cannot run.")
        return 2
    try:
        n_par = simba.License.NumberOfAvailableParallelSimulationLicense()
    except Exception:
        n_par = 1
    nw = args.workers if args.workers else max(1, min(4, n_par))
    if args.workers == -1:
        nw = 0
    log(f"parallel sim licenses: {n_par} -> workers={nw or 'sequential'}")
    t_start = time.time()

    pool = None
    if nw:
        pool = ProcessPoolExecutor(max_workers=nw)

    evals = []
    eval_id = [0]

    def do_eval(kp, fz, method, vin=24.0, note="", trace=False):
        kp, fz = clip(kp, fz)
        eval_id[0] += 1
        t0 = time.time()
        res = eval_gains(kp, fz, vin=vin, pool=pool)
        res["eval_id"] = eval_id[0]
        log_row(logw, eval_id[0], method, res,
                note or f"simsum={res['wall_s']:.0f}s")
        log(f"#{eval_id[0]:02d} {method:6s} kp={kp:g} fz={fz:g} vin={vin:g} "
            f"J={res['J']:8.3f} pen={res['n_pen']} "
            f"(wall {time.time()-t0:.0f}s, simsum {res['wall_s']:.0f}s)")
        evals.append(res)
        return res

    logf_path = PROJECT_DIR / "opt_log.csv"
    with open(logf_path, "w", newline="") as f:
        logw = csv.DictWriter(f, fieldnames=LOG_FIELDS, extrasaction="ignore")
        logw.writeheader()

        # ---- baseline + pass-1 optimum (evaluated points) ----
        base = do_eval(*BASELINE, method="base", note="baseline")
        p1 = do_eval(*PASS1, method="p1", note="pass-1 optimum")

        # ---- coarse grid ----
        grid_res = []
        for kp in GRID_KP:
            for fz in GRID_FZ:
                grid_res.append(do_eval(kp, fz, method="grid"))
        # NM start = best feasible grid point (lowest J, any)
        def keyJ(r): return r["J"]
        best_grid = min(grid_res, key=keyJ)
        log(f"best grid: kp={best_grid['kp']:g} fz={best_grid['fz']:g} J={best_grid['J']:.3f}")

        # ---- Nelder-Mead on (log Kp, log fz) ----
        from scipy.optimize import minimize
        nm_evals = [0]

        def cost(x):
            kp, fz = math.exp(x[0]), math.exp(x[1])
            kc, fc = clip(kp, fz)
            r = do_eval(kc, fc, method="nm")
            nm_evals[0] += 1
            return r["J"]

        x0 = np.log([best_grid["kp"], best_grid["fz"]])
        opt = minimize(cost, x0, method="Nelder-Mead",
                       options={"maxfev": 30, "xatol": 0.05, "fatol": 1e-3})
        kp_o, fz_o = clip(math.exp(opt.x[0]), math.exp(opt.x[1]))
        log(f"NM done: {nm_evals[0]} evals -> kp={kp_o:g} fz={fz_o:g} "
            f"(success={opt.success})")

        # ---- robustness at Vin 18 / 30 ----
        all_pts = {"optimum": (kp_o, fz_o), "baseline": BASELINE,
                   "pass1": PASS1}
        top5 = sorted(grid_res, key=keyJ)[:5]
        for i, r in enumerate(top5):
            all_pts[f"grid{i+1}"] = (r["kp"], r["fz"])

        def j_at(kp, fz, vin):
            # reuse cached result if we already evaluated this exact point
            for r in evals:
                if abs(r["kp"] - kp) < 1e-9 and abs(r["fz"] - fz) < 1e-6 and r["vin"] == vin:
                    return r
            return do_eval(kp, fz, method="rob", vin=vin)

        def robust_res(kp, fz):
            r18 = j_at(kp, fz, 18.0)
            r24 = j_at(kp, fz, 24.0)
            r30 = j_at(kp, fz, 30.0)
            pen = r18["n_pen"] + r24["n_pen"] + r30["n_pen"]
            jmax = max(r18["J"], r24["J"], r30["J"])
            ok = (pen == 0 and r18["J"] <= 1.5 * r24["J"]
                  and r30["J"] <= 1.5 * r24["J"])
            return r18, r24, r30, pen, jmax, ok

        r18, r24, r30, pen, jmax, ok = robust_res(kp_o, fz_o)
        chosen_name, chosen = "optimum", (kp_o, fz_o)
        chosen_r = (r18, r24, r30)
        log(f"optimum robustness: J18={r18['J']:.2f} J24={r24['J']:.2f} "
            f"J30={r30['J']:.2f} pen={pen} jmax={jmax:.2f} -> "
            f"{'PASS' if ok else 'FAIL'}")
        if not ok:
            cands = []
            for nm, (kp, fz) in all_pts.items():
                if nm == "optimum":
                    continue
                a, b, c_, p_, jm_, ok_ = robust_res(kp, fz)
                log(f"  {nm}: kp={kp:g} fz={fz:g} J18={a['J']:.2f} "
                    f"J24={b['J']:.2f} J30={c_['J']:.2f} pen={p_} "
                    f"jmax={jm_:.2f} -> {'ok' if ok_ else 'fail'}")
                cands.append((ok_, jm_, nm, (kp, fz), (a, b, c_)))
            good = [c_ for c_ in cands if c_[0]]
            if good:
                _, _, chosen_name, chosen, chosen_r = min(good, key=lambda c: c[1])
                log(f"-> robust pick: {chosen_name} kp={chosen[0]:g} fz={chosen[1]:g}")
            else:
                log("-> NO point passes robustness; keeping optimum anyway")
        else:
            log("optimum passes robustness")

    if pool is not None:
        pool.shutdown()

    kp_c, fz_c = chosen
    r18, r24, r30 = chosen_r
    # loop gain for baseline and chosen
    wc_b, pm_b = loop_gain(*BASELINE, vin=24.0, norm=0)
    wc_o, pm_o = loop_gain(kp_c, fz_c, vin=24.0, norm=0)
    log(f"loop gain: baseline wc={wc_b:.0f}Hz PM={pm_b:.1f}deg ; "
        f"chosen wc={wc_o:.0f}Hz PM={pm_o:.1f}deg")

    # ---- plots ----
    heatmap([r for r in evals if r["vin"] == 24.0], str(OPT_DIR / "J_heatmap.png"))
    for scen in SCEN_TEND:
        def tr(res):
            sr = res["scen"].get(scen, {})
            return (sr.get("trace_t"), sr.get("trace_ila")), sr.get("phases")
        entries = [("baseline", *tr(base)), ("pass1", *tr(p1)),
                   ("chosen", *tr(r24))]
        compare_plot(scen, entries, str(OPT_DIR / f"compare_{scen}.png"))

    # ---- opt_result.json ----
    def slim(res):
        out = {"kp": res["kp"], "fz": res["fz"], "ki": res["ki"], "vin": res["vin"],
               "J": res["J"], "pen_wrong": res["pen_wrong"], "pen_lc": res["pen_lc"],
               "scen": {}}
        for scen, sr in res["scen"].items():
            if "phases" not in sr:
                out["scen"][scen] = {k: sr.get(k) for k in ("error",)}
                continue
            out["scen"][scen] = {
                "classif": sr["classif"], "trip_t": sr["trip_t"],
                "seq_ok": sr["seq_ok"],
                "phases": {str(k): {kk: vv for kk, vv in m.items()}
                           for k, m in sr["phases"].items()}}
        return out

    result = {
        "chosen": {"name": chosen_name, "kp": kp_c, "fz": fz_c,
                   "ki": kp_c * 2 * math.pi * fz_c},
        "J24": r24["J"], "J18": r18["J"], "J30": r30["J"],
        "baseline": slim(r24 if chosen == BASELINE else
                         next((r for r in evals
                               if abs(r["kp"] - BASELINE[0]) < 1e-9
                               and abs(r["fz"] - BASELINE[1]) < 1e-6), {})),
        "at_18": slim(r18), "at_24": slim(r24), "at_30": slim(r30),
        "loop_gain": {"baseline": {"kp": BASELINE[0], "fz": BASELINE[1],
                                  "crossover_Hz": wc_b, "phase_margin_deg": pm_b},
                      "chosen": {"kp": kp_c, "fz": fz_c,
                                 "crossover_Hz": wc_o, "phase_margin_deg": pm_o}},
        "n_evals": eval_id[0],
        "wall_total_s": round(time.time() - t_start, 1),
    }
    with open(PROJECT_DIR / "opt_result.json", "w") as f:
        json.dump(result, f, indent=2, default=float)
    log(f"total: {eval_id[0]} evals in {time.time()-t_start:.0f}s "
        f"-> chosen kp={kp_c:g} fz={fz_c:g} ki={result['chosen']['ki']:.2f}")
    log(f"opt_log -> {logf_path} ; result -> opt_result.json ; plots -> {OPT_DIR}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
