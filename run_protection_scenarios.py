#!/usr/bin/env python3
"""Protection state-machine validation scenarios P1..P7.

Builds designs in memory via build_design (non-ideal + thermal, Vin=24 V),
runs them in a process pool, extracts the outputs[1] state / outputs[4]
phase timeline (contiguous runs with start/end), checks it against the
expected sequence per scenario with explicit PASS/FAIL per check, and
writes plots + a CSV summary to plots/protection/.

States on outputs[1]: 0 NORMAL, 1/2/3 limiting 120/60/30 A, 4 OFF
(recovery), 5 PASS-IN-WINDOW, 6 SOFT-START.  outputs[4]: active phase
(0 none, 1/2/3, 4 recovery).

P1/P2 run the full T_RECOVERY = 60 s; P3..P7 scale T_RECOVERY to 0.2 s
(marked "scaled" in plots/CSV).  The 60 s runs can be expensive, so a
cost probe (same design held ~1 s in OFF) runs first and the
extrapolated P1/P2 wall time is printed; the long runs are skipped when
the estimate exceeds ~3 h each (override with --force-long).

Run from WSL:  ~/venvs/simba/bin/python run_protection_scenarios.py
               [--scenarios P3_return_in_ph1 ...] [--no-long]
               [--probe-only] [--force-long]
"""

import argparse
import csv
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
from run_scenarios import signals_by_name, get_sig, state_runs

PROJECT_DIR = Path(__file__).resolve().parent
PROT_DIR = PROJECT_DIR / "plots" / "protection"

T_PH30 = 500e-3                     # phase-3 window [s] (mirror of PARAMS)
PHASE_LIMIT = {1: 120.0, 2: 60.0, 3: 30.0}
ST_NAMES = {0: "NORM", 1: "L120", 2: "L60", 3: "L30",
            4: "OFF", 5: "PASS", 6: "SS"}
MAX_SIG_PTS = 400_000


def pulses(t0, t_on, t_off, t_end):
    """(t_on, t_off) fault intervals: on for t_on every t_on+t_off from t0."""
    out, t = [], t0
    while t < t_end:
        out.append((t, t + t_on))
        t += t_on + t_off
    return out


# expected runs: st, optional t0/t1 [s, absolute], dur, max_dur, tol
# (default 0.2 ms), tol0/tol1, opt (may be skipped).  Built with the
# measured first-trip time tr so timer-driven boundaries are exact.
def _expect_P1(tr):
    return [
        dict(st=1, dur=15e-3),
        dict(st=2, dur=30e-3),
        dict(st=3, t1=151.5e-3, tol=5e-3),          # -> PASS after ~1 ms clear
        dict(st=5, t1=350e-3, tol=3e-3),            # short returns at 350 ms
        dict(st=3, t0=350e-3, tol0=3e-3,
             t1=tr + 545e-3, tol1=0.5e-3),          # rest of phase 3, no re-detect
        dict(st=4, dur=60.0, tol=0.5e-3),
        dict(st=6, max_dur=3.5e-3),                 # may re-trip mid-ramp
        dict(st=0, opt=True),
        dict(st=1, dur=15e-3, tol=1e-3),
        dict(st=2, dur=30e-3, tol=1e-3),
        dict(st=3),                                  # tail to T_END
    ]


def _expect_P2(tr):
    return [
        dict(st=1, dur=15e-3),
        dict(st=2, dur=30e-3),
        dict(st=3, t1=151.5e-3, tol=5e-3),
        dict(st=5, t1=tr + 545e-3, tol=1.5e-3),     # OFF at ph3 end, no fault
        dict(st=4, dur=60.0, tol=0.5e-3),
        dict(st=6, dur=3e-3, tol=0.5e-3),
        dict(st=0),                                  # clean NORMAL tail
    ]


def _expect_P3(tr):
    return [
        dict(st=1, t1=10.5e-3, tol=3e-3),           # -> PASS (fault off 9 ms)
        dict(st=5, t1=13e-3, tol=2e-3),             # fault back at 13 ms
        dict(st=1, t1=tr + 15e-3, tol1=0.5e-3),     # back in phase 1, wall clock
        dict(st=2, dur=30e-3),
        dict(st=3, t1=tr + 545e-3, tol1=0.5e-3),
        dict(st=4, dur=0.2, tol=0.5e-3),
        dict(st=6, max_dur=3.5e-3),
        dict(st=0, opt=True),
        dict(st=1, dur=15e-3, tol=1e-3),
        dict(st=2, dur=30e-3, tol=1e-3),
        dict(st=3),
    ]


def _expect_P4(tr):
    return [
        dict(st=1, dur=15e-3),
        dict(st=2, t1=31.5e-3, tol=3e-3),           # -> PASS (fault off 30 ms)
        dict(st=5, t1=40e-3, tol=2e-3),             # fault back at 40 ms
        dict(st=2, t1=tr + 45e-3, tol1=0.5e-3),     # back in phase 2
        dict(st=3, t1=tr + 545e-3, tol1=0.5e-3),
        dict(st=4, dur=0.2, tol=0.5e-3),
        dict(st=6, max_dur=3.5e-3),
        dict(st=0, opt=True),
        dict(st=1, dur=15e-3, tol=1e-3),
        dict(st=2, dur=30e-3, tol=1e-3),
        dict(st=3),
    ]


def _expect_P6(tr):
    return [
        dict(st=1, max_dur=2e-3),                   # detect only: class 2
        dict(st=2, dur=30e-3),
        dict(st=3, dur=T_PH30, tol=1e-3),
        dict(st=4, dur=0.2, tol=0.5e-3),
        dict(st=6, max_dur=3.5e-3),
        dict(st=0, opt=True),
        dict(st=1, max_dur=2e-3),                    # restart detect: measured
        # attainable current is ~80 A, so this must classify down to class 2
        dict(st=2, dur=30e-3, tol=1e-3),
        dict(st=3),
    ]


def _expect_P7(tr):
    return [
        dict(st=1, max_dur=2e-3),                   # detect only: class 3
        dict(st=3, t1=101.5e-3, tol=3e-3),          # -> PASS (fault off 100 ms)
        dict(st=5, t1=tr + 500.3e-3, tol=2e-3),     # OFF at ph3 end in PASS
        dict(st=4, dur=0.2, tol=0.5e-3),
        dict(st=6, dur=3e-3, tol=0.5e-3),           # no fault: full ramp
        dict(st=0, t1=725e-3, tol=5e-3),            # NORMAL until fault returns
        dict(st=1, max_dur=2e-3),                   # fresh trip -> class 3
        dict(st=3),
    ]


def _check_p5(runs, tr, checks):
    """Structural check for the pulsed-80 A scenario: brief class-2 detect,
    then alternating PASS/limit runs at the active phase level, OFF at
    phase-3 end, restart, clean NORMAL tail."""
    r = list(runs)
    while r and r[0][0] == 0:
        r.pop(0)
    checks.append(("p5 first run L120 detect", len(r) > 0 and r[0][0] == 1
                   and (r[0][2] - r[0][1]) < 2e-3,
                   f"st={r[0][0]} dur={(r[0][2]-r[0][1])*1e3:.2f} ms" if r else "none"))
    checks.append(("p5 second run L60", len(r) > 1 and r[1][0] == 2,
                   f"st={r[1][0]}" if len(r) > 1 else "none"))
    # alternating PASS/limit runs; limit level non-decreasing, ends at OFF
    i = 2
    n_lim, last_lim, ok_seq, detail = 0, 1, True, ""
    off_idx = None
    while i < len(r):
        st, t0, t1 = r[i]
        if st == 4:
            off_idx = i
            break
        if st == 1:
            ok_seq, detail = False, f"unexpected L120 at run {i}"
            break
        if st in (2, 3):
            if st < last_lim:
                ok_seq, detail = False, f"phase regressed {last_lim}->{st} at run {i}"
                break
            last_lim, n_lim = st, n_lim + 1
        elif st != 5:
            ok_seq, detail = False, f"unexpected st{st} at run {i}"
            break
        i += 1
    checks.append(("p5 pass/limit alternation", ok_seq, detail))
    checks.append(("p5 n_limit_runs >= 20", n_lim >= 20, f"{n_lim}"))
    if off_idx is not None:
        st, t0, t1 = r[off_idx]
        checks.append(("p5 OFF dur ~0.2 s", abs((t1 - t0) - 0.2) <= 0.5e-3,
                       f"{(t1-t0):.3f} s"))
        tail = [x[0] for x in r[off_idx + 1:]]
        checks.append(("p5 restart tail 6(,0?)", len(tail) >= 2 and tail[0] == 6
                       and tail[-1] == 0, f"tail={tail}"))
    else:
        checks.append(("p5 OFF present", False, "no OFF run"))


P_SCEN = {
    "P1_user_example": dict(
        branch="C_short", t_recovery=60.0, t_end=60.75, long_run=True,
        scaled=False,
        fault=[(5e-3, 150e-3), (350e-3, None)],
        expect=_expect_P1),
    "P2_clear_in_ph3": dict(
        branch="C_short", t_recovery=60.0, t_end=60.62, long_run=True,
        scaled=False, clean_tail=True,
        fault=[(5e-3, 150e-3)],
        expect=_expect_P2),
    "P3_return_in_ph1": dict(
        branch="C_short", t_recovery=0.2, t_end=0.95, scaled=True,
        fault=[(5e-3, 9e-3), (13e-3, None)],
        expect=_expect_P3),
    "P4_return_in_ph2": dict(
        branch="C_short", t_recovery=0.2, t_end=0.95, scaled=True,
        fault=[(5e-3, 30e-3), (40e-3, None)],
        expect=_expect_P4),
    "P5_pulsed_80A": dict(
        branch="B_80A", t_recovery=0.2, t_end=0.9, scaled=True,
        demand_a=80.0,
        fault=pulses(5e-3, 2e-3, 20e-3, 0.6),
        custom=_check_p5),
    "P6_persist_80A_restart": dict(
        branch="B_80A", t_recovery=0.2, t_end=0.95, scaled=True,
        demand_a=80.0,
        fault=[(5e-3, None)],
        expect=_expect_P6),
    "P7_40A_return_after_recovery": dict(
        branch="A_40A", t_recovery=0.2, t_end=1.05, scaled=True,
        demand_a=40.0,
        fault=[(5e-3, 100e-3), (725e-3, None)],
        expect=_expect_P7),
}


def _sig(sigs, key, ts, t_end=None):
    t, y, _ = get_sig(sigs, key, ts, t_end=t_end)
    return t, y


def seq_check(runs, expected):
    """Match actual runs [(st,t0,t1), ...] against the expected list.
    Leading NORMAL runs are skipped. Returns [(name, ok, detail)]."""
    checks = []
    ai = 0
    while ai < len(runs) and runs[ai][0] == 0:
        ai += 1
    for ei, e in enumerate(expected):
        tag = f"seq[{ei}]->st{e['st']}"
        if ai >= len(runs):
            if not e.get("opt"):
                checks.append((tag, False, "no more actual runs"))
            continue
        st, t0, t1 = runs[ai]
        if st != e["st"]:
            if e.get("opt"):
                continue                      # optional run absent; retry this one
            checks.append((tag, False,
                           f"run{ai}=st{st} {t0*1e3:.2f}-{t1*1e3:.2f} ms"))
            ai += 1
            continue
        ai += 1
        tol = e.get("tol", 0.2e-3)
        ok, det = True, []
        for edge, ev, tv, et in (("t0", e.get("t0"), t0, e.get("tol0", tol)),
                                 ("t1", e.get("t1"), t1, e.get("tol1", tol))):
            if ev is not None and abs(tv - ev) > et:
                ok = False
                det.append(f"{edge} {tv*1e3:.2f} vs {ev*1e3:.2f} ms")
        if e.get("dur") is not None and abs((t1 - t0) - e["dur"]) > tol:
            ok = False
            det.append(f"dur {(t1-t0)*1e3:.2f} vs {e['dur']*1e3:.2f} ms")
        if e.get("max_dur") is not None and (t1 - t0) > e["max_dur"]:
            ok = False
            det.append(f"dur {(t1-t0)*1e3:.2f} > {e['max_dur']*1e3:.2f} ms")
        if (e.get("dur_in") is not None
                and not (e["dur_in"][0] <= (t1 - t0) <= e["dur_in"][1])):
            ok = False
            det.append(f"dur {(t1-t0)*1e3:.2f} outside "
                       f"[{e['dur_in'][0]*1e3:.2f},{e['dur_in'][1]*1e3:.2f}] ms")
        checks.append((tag, ok, "; ".join(det) or
                       f"{t0*1e3:.2f}-{t1*1e3:.2f} ms"))
    if ai < len(runs):
        checks.append(("seq tail", False,
                       f"unmatched runs: {[(x[0], round(x[1]*1e3,2)) for x in runs[ai:]]}"))
    return checks


def signal_checks(name, spec, runs, tl, il, tv, vo, vin):
    """Per-run level / OFF-current / tail-Vout checks."""
    checks = []
    for i, (st, t0, t1) in enumerate(runs):
        if st in PHASE_LIMIT and (t1 - t0) > 1.5e-3:
            lim = PHASE_LIMIT[st]
            # resistor-branch runs can saturate below iref (demand < limit);
            # pulses end before settling -> measure the central plateau median
            ref = min(lim, spec["demand_a"]) if spec.get("demand_a") else lim
            a = t0 + 0.30 * (t1 - t0)
            b = t0 + 0.70 * (t1 - t0)
            m = (tl >= a) & (tl <= b)
            if m.sum() >= 5:
                lvl = float(np.median(il[m]))
                # short runs are cut by the fault edge or phase-end -> OFF
                # before settling: only require the level to be on its way to
                # / near ref and clearly bounded (no runaway)
                short = (t1 - t0) < 4e-3
                lo = (0.60 if short else 0.85) * ref
                hi = (1.30 if short else 1.15) * ref
                checks.append((f"run{i} st{st} iL plateau ~{ref:g}A",
                               lo <= lvl <= hi, f"{lvl:.1f} A"))
        if st == 4:
            m = (tl >= t0) & (tl <= t1)
            if m.any():
                imin = float(il[m].min())
                checks.append((f"run{i} OFF iL>=-1A", imin >= -1.0,
                               f"min {imin:.2f} A"))
    if spec.get("clean_tail") and vo is not None:
        tail = [r for r in runs if r[0] == 0]
        if tail:
            t0 = max(tail[-1][1], tail[-1][2] - 10e-3)
            m = (tv >= t0) & (tv <= tail[-1][2])
            if m.any():
                vm = float(vo[m].mean())
                checks.append(("tail Vout >= 0.95*Vin", vm >= 0.95 * vin,
                               f"{vm:.2f} V"))
    return checks


def phase_checks(runs, tph, ph):
    """outputs[4]: 4 during OFF, phase==state in 1/2/3, 0 in 0/6, 1-3 in 5."""
    checks = []
    if ph is None or len(ph) == 0:
        return [("phase signal present", False, "missing")]
    for i, (st, t0, t1) in enumerate(runs):
        m = (tph >= t0) & (tph < t1)
        if not m.any():
            continue
        pv = int(round(float(np.median(ph[m]))))
        if st in (1, 2, 3):
            ok, want = (pv == st), f"==st{st}"
        elif st == 4:
            ok, want = (pv == 4), "==4"
        elif st == 5:
            ok, want = (pv in (1, 2, 3)), "in 1..3"
        else:
            ok, want = (pv == 0), "==0"
        if not ok:
            checks.append((f"run{i} st{st} phase {want}", False,
                           f"phase={pv}"))
    if not checks:
        checks.append(("phase output consistent", True, ""))
    return checks


def plot_prot(name, sigs, ts, runs, window, fname, t_end=None):
    keys = ["il", "vout", "duty", "state", "phase", "enable"]
    fig, axes = plt.subplots(len(keys), 1, figsize=(11, 13), sharex=True)
    for ax, key in zip(axes, keys):
        t, y, _ = get_sig(sigs, key, ts, t_end=t_end)
        if t is None or not len(t):
            ax.text(0.5, 0.5, f"{key}: n/a", ha="center", transform=ax.transAxes)
        else:
            if window is not None:
                m = (t >= window[0]) & (t <= window[1])
                t, y = t[m], y[m]
            ax.plot(t * 1e3, y, lw=0.8)
        ax.set_ylabel(key)
        ax.grid(True, alpha=0.3)
        if key == "state":
            ax.set_yticks(range(7))
            ax.set_ylim(-0.5, 6.5)
        if key == "phase":
            ax.set_yticks(range(5))
            ax.set_ylim(-0.5, 4.5)
    axes[0].set_title(f"{name}  {'zoom ' + str(window) if window else 'full'}")
    axes[-1].set_xlabel("t [ms]")
    fig.tight_layout()
    fig.savefig(fname, dpi=110)
    plt.close(fig)


def peak_rss_mb():
    try:
        with open("/proc/self/status") as f:
            for ln in f:
                if ln.startswith("VmHWM"):
                    return float(ln.split()[1]) / 1024.0
    except Exception:
        pass
    return None


def p_task(args):
    """Worker: build + run + analyse one protection scenario."""
    name, spec = args
    out = {"scenario": name, "error": None}
    try:
        p = model_params("nonideal")
        p["T_END"] = spec["t_end"]
        if spec.get("t_recovery") is not None:
            p["T_RECOVERY"] = spec["t_recovery"]
        scen = dict(SCENARIOS[spec["branch"]])
        scen["FAULT"] = spec["fault"]
        d = build_design(p, name, scen, make_thermal_data(p),
                         long_run=spec.get("long_run", False))
        job = d.TransientAnalysis.NewJob()
        t0 = time.time()
        status = job.Run()
        out["wall_s"] = round(time.time() - t0, 1)
        out["status"] = str(status)
        out["rss_mb"] = peak_rss_mb()

        sigs = signals_by_name(job)
        cdt = control_dt(p)
        ts_s, st = _sig(sigs, "state", cdt, p["T_END"])
        tph, ph = _sig(sigs, "phase", cdt, p["T_END"])
        tl, il = _sig(sigs, "il", cdt, p["T_END"])
        tv, vo = _sig(sigs, "vout", cdt, p["T_END"])
        if st is None or il is None:
            out["error"] = "missing state/iL signals"
            return out
        runs = state_runs(ts_s, st)
        tr = next((t0 for s_, t0, _ in runs if s_ != 0), None)

        # run table with per-run mean iL and phase level
        rtab = []
        for s_, t0r, t1r in runs:
            m = (tl >= t0r) & (tl <= t1r) if tl is not None else None
            i_mean = float(np.abs(il[m]).mean()) if m is not None and m.any() else None
            mph = (tph >= t0r) & (tph < t1r) if tph is not None else None
            pv = int(round(float(np.median(ph[mph])))) if mph is not None and mph.any() else None
            rtab.append((s_, round(t0r, 6), round(t1r, 6),
                         round(i_mean, 2) if i_mean is not None else None, pv))
        out["runs"] = rtab

        checks = [("protection trip occurred", tr is not None,
                   f"tr={tr}")]
        if tr is not None and spec.get("expect"):
            checks += seq_check(runs, spec["expect"](tr))
        if spec.get("custom"):
            spec["custom"](runs, tr, checks)
        checks += signal_checks(name, spec, runs, tl, il, tv, vo, p["VIN"])
        checks += phase_checks(runs, tph if tph is not None else np.array([]),
                               ph)
        out["checks"] = [(c, bool(ok), d) for c, ok, d in checks]
        out["n_pass"] = sum(1 for _, ok, _ in checks if ok)
        out["n_fail"] = sum(1 for _, ok, _ in checks if not ok)

        # ---- plots: full + zooms around fault edges, OFF and restart ----
        PROT_DIR.mkdir(parents=True, exist_ok=True)
        tag = " (T_RECOVERY scaled 0.2 s)" if spec["scaled"] else ""
        plot_prot(name + tag, sigs, control_dt(p), runs, None,
                  str(PROT_DIR / f"{name}_full.png"), t_end=p["T_END"])
        zooms = []
        for on, off in spec["fault"][:4]:
            zooms += [(on - 1e-3, on + 3e-3)]
            if off is not None:
                zooms += [(off - 1e-3, off + 3e-3)]
        off_r = [r for r in runs if r[0] == 4]
        if off_r:
            zooms += [(off_r[0][1] - 2e-3, off_r[0][1] + 6e-3),
                      (off_r[0][2] - 3e-3, off_r[0][2] + 8e-3)]
        for zi, w in enumerate(zooms[:10]):
            plot_prot(name + tag, sigs, control_dt(p), runs, w,
                      str(PROT_DIR / f"{name}_zoom{zi}.png"), t_end=p["T_END"])
        out["n_pts"] = {str(s.Name): len(s.DataPoints) for s in job.Signals}
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def probe_task(args):
    """Worker: OFF-dwell cost probe (persistent short -> OFF at ~0.55 s)."""
    t_end, long_run = args
    try:
        p = model_params("nonideal")
        p["T_END"] = t_end
        scen = dict(SCENARIOS["C_short"])
        scen["FAULT"] = [(5e-3, None)]
        d = build_design(p, "probe_off", scen, make_thermal_data(p),
                         long_run=long_run)
        job = d.TransientAnalysis.NewJob()
        t0 = time.time()
        job.Run()
        wall = time.time() - t0
        n_pts = sum(len(s.DataPoints) for s in job.Signals)
        n_sig = len(list(job.Signals))
        return {"t_end": t_end, "wall": wall, "n_pts": n_pts,
                "n_sig": n_sig, "rss_mb": peak_rss_mb(), "error": None}
    except Exception as e:
        return {"t_end": t_end, "error": f"{type(e).__name__}: {e}"}


def cost_probe(pool, p1_tend):
    """Measure OFF-state cost: two probe runs (~0.6 s and ~1.7 s, ~1 s
    difference spent in OFF) and extrapolate to the 60 s runs."""
    print("cost probe: OFF-dwell runs (long_run scopes) ...", flush=True)
    res = list(pool.map(probe_task, [(0.62, True), (1.7, True)]))
    for r in res:
        if r.get("error"):
            print(f"  probe t_end={r['t_end']}: {r['error']}")
            return None
        rss = f"{r['rss_mb']:.0f}MB" if r.get("rss_mb") else "n/a"
        print(f"  probe t_end={r['t_end']}s: wall={r['wall']:.1f}s "
              f"pts={r['n_pts']/1e6:.2f}M sig={r['n_sig']} rss={rss}")
    w0, w1 = res[0]["wall"], res[1]["wall"]
    p0, p1 = res[0]["n_pts"], res[1]["n_pts"]
    off_rate = (w1 - w0) / (res[1]["t_end"] - res[0]["t_end"])   # wall s per OFF s
    pts_rate = (p1 - p0) / (res[1]["t_end"] - res[0]["t_end"])   # pts per OFF s
    est_wall = w0 + off_rate * (p1_tend - res[0]["t_end"])
    est_pts = p0 + pts_rate * (p1_tend - res[0]["t_end"])
    print(f"  OFF rate: {off_rate:.2f} wall-s per sim-s, "
          f"{pts_rate/1e3:.0f}k pts/s")
    print(f"  extrapolated 60 s run: ~{est_wall/60:.1f} min wall, "
          f"~{est_pts/1e6:.1f}M stored pts")
    return {"off_rate": off_rate, "est_wall": est_wall, "est_pts": est_pts}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scenarios", nargs="*", default=None)
    ap.add_argument("--no-long", action="store_true",
                    help="skip the full-60 s scenarios (P1/P2)")
    ap.add_argument("--force-long", action="store_true",
                    help="run P1/P2 even if the probe estimate is >3 h")
    ap.add_argument("--probe-only", action="store_true")
    ap.add_argument("--skip-probe", action="store_true",
                    help="skip the OFF-dwell cost probe")
    args = ap.parse_args()

    if not simba.License.IsLicenseValid(False):
        print("SIMBA license not valid - cannot run.")
        return 2
    try:
        n_par = simba.License.NumberOfAvailableParallelSimulationLicense()
    except Exception:
        n_par = 1
    nw = max(1, min(3, n_par))
    PROT_DIR.mkdir(parents=True, exist_ok=True)

    wanted = args.scenarios or list(P_SCEN)
    with ProcessPoolExecutor(max_workers=nw) as pool:
        probe = None if args.skip_probe else cost_probe(pool, 60.75)
        if args.probe_only and args.skip_probe:
            return 0
        if args.probe_only:
            return 0
        if probe is not None and probe["est_wall"] > 3 * 3600:
            print(f"WARNING: estimated 60 s run ~{probe['est_wall']/3600:.1f} h "
                  "- skipping P1/P2 (use --force-long to override)")
            no_long = True
        else:
            no_long = args.no_long

        tasks = [(n, P_SCEN[n]) for n in wanted
                 if not (no_long and P_SCEN[n].get("long_run"))]
        t0 = time.time()
        print(f"protection sweep: {len(tasks)} runs on {nw} workers")
        results = list(pool.map(p_task, tasks))
    print(f"all runs done in {time.time()-t0:.0f}s")

    # ---- console table + CSV ----
    all_ok = True
    sum_path = PROT_DIR / "summary_protection.csv"
    with open(sum_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scenario", "branch", "t_recovery_s", "scaled", "t_end_s",
                    "wall_s", "rss_mb", "n_pass", "n_fail", "verdict", "error"])
        for r in results:
            spec = P_SCEN[r["scenario"]]
            verdict = ("ERROR" if r.get("error") else
                       "PASS" if r.get("n_fail", 1) == 0 else "FAIL")
            all_ok &= verdict == "PASS"
            w.writerow([r["scenario"], spec["branch"],
                        spec.get("t_recovery", ""), spec["scaled"],
                        spec["t_end"], r.get("wall_s"), r.get("rss_mb"),
                        r.get("n_pass"), r.get("n_fail"), verdict,
                        r.get("error") or ""])

    for r in results:
        print("\n" + "=" * 78)
        print(f"{r['scenario']}  wall={r.get('wall_s')}s"
              + (f"  ERROR: {r['error']}" if r.get("error") else ""))
        for s_, t0r, t1r, i_mean, pv in r.get("runs", []):
            print(f"  {ST_NAMES.get(s_, s_):5s} {t0r*1e3:10.2f} .. {t1r*1e3:10.2f} ms"
                  f"  ({(t1r-t0r)*1e3:10.2f} ms)"
                  + (f"  |iL|={i_mean:7.2f} A" if i_mean is not None else "")
                  + (f"  ph={pv}" if pv is not None else ""))
        for c, ok, detail in r.get("checks", []):
            print(f"  [{'PASS' if ok else 'FAIL'}] {c}  {detail}")
        tl_path = PROT_DIR / f"{r['scenario']}_timeline.csv"
        with open(tl_path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["run", "state", "t_start_s", "t_end_s", "dur_ms",
                        "mean_abs_iL_A", "phase"])
            for i, (s_, t0r, t1r, i_mean, pv) in enumerate(r.get("runs", [])):
                w.writerow([i, ST_NAMES.get(s_, s_), t0r, t1r,
                            round((t1r - t0r) * 1e3, 3), i_mean, pv])
    print(f"\nplots/CSV -> {PROT_DIR}  "
          f"({'ALL PASS' if all_ok else 'FAILURES above'})")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
