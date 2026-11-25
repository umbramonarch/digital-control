#!/usr/bin/env python3
"""Run the current-limiting buck scenarios (N/A/B/C) in SIMBA, save plots to
plots/*.png, and print a summary table.

Requires a valid SIMBA license (run activate_license.py once) and
current_limit_buck.jsimba produced by build_current_limit_buck.py.
"""

import argparse
import csv
import sys
import time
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
    PARAMS, SCENARIOS, controller_code, build_design, model_params,
    jsimba_for, make_thermal_data, control_dt)

PROJECT_DIR = Path(__file__).resolve().parent
PLOTS_ROOT = PROJECT_DIR / "plots"

# expected order matches build_current_limit_buck.SCENARIOS
SCEN_ORDER = ["N_20A", "A_40A", "B_80A", "C_short"]

# signal lookup: logical name -> list of name fragments tried in order
# each hint list is tried in order; put Current/Voltage-qualified names first
SIGNAL_HINTS = {
    "state":  ["CS_state", "state"],
    "iref":   ["CS_iref", "iref"],
    "duty":   ["CS_duty", "duty"],
    "il":     ["L1 - Instantaneous Current", "L1 - Current", "CS_iL", "iL - Value", "L1"],
    "iload":  ["R_base - Instantaneous Current", "R_base - Current", "R_base"],
    "iov":    ["R_ov - Instantaneous Current", "R_ov - Current", "R_ov"],
    "enable": ["CS_enable", "enable"],
    "phase":  ["CS_phase", "phase"],
    "q1_tj":  ["Q1 - Junction Temperature", "Q1 - Tj"],
    "q2_tj":  ["Q2 - Junction Temperature", "Q2 - Tj"],
    "q1_ploss": ["Q1 - Average Total Losses", "Q1 - Total Losses"],
    "q2_ploss": ["Q2 - Average Total Losses", "Q2 - Total Losses"],
    "q1_pcond": ["Q1 - Instantaneous Conduction Losses", "Q1 - Cond Losses"],
    "q2_pcond": ["Q2 - Instantaneous Conduction Losses", "Q2 - Cond Losses"],
    "q1_pcond_avg": ["Q1 - Average Conduction Losses"],
    "q2_pcond_avg": ["Q2 - Average Conduction Losses"],
    "q1_psw_avg": ["Q1 - Average Switching Losses"],
    "q2_psw_avg": ["Q2 - Average Switching Losses"],
    "t_hs": ["C_heatsink - Temperature"],
    "q1_esw":  ["Q1 - Instantaneous Switching Energy", "Q1 - Switching Energy"],
    "q2_esw":  ["Q2 - Instantaneous Switching Energy", "Q2 - Switching Energy"],
    "vout":   ["Vout - Value", "CS_vout", "C_out - Instantaneous Voltage", "C_out - Voltage", "C_out"],
    "vin":    ["Vin - Value", "CS_vin"],
    "gate":   ["gate_Q1 - Value", "gate_Q1", "gate", "CS_gate"],
    "vsrc":   ["V1 - Instantaneous Voltage", "V1 - Voltage", "V1 - "],
    "isrc":   ["V1 - Instantaneous Current", "V1 - Current"],
    "vload":  ["R_base - Instantaneous Voltage", "R_base - Voltage"],
}

# per-phase current limit for overshoot metrics
PHASE_LIMIT = {1: 120.0, 2: 60.0, 3: 30.0}

# conduction path resistance seen in pass-through (Q1 + filter DCR + shunt + cable)
R_PATH_Q1   = 0.5e-3
R_JC, R_CH  = 0.2, 0.3            # thermal: junction->case, case->heatsink [K/W]
R_PATH_REST = 5e-3 + 0.8e-3 + 0.25e-3   # cable + L DCR + shunt


def signals_by_name(job):
    return {str(s.Name): s for s in job.Signals}


MAX_SIG_PTS = 600_000   # decimate huge device-scope signals (V1-Current ~3.6M pts/20ms)

def _as_np(seq, step):
    n = len(seq)
    if step <= 1:
        return np.asarray(seq, dtype=float)
    return np.asarray([seq[i] for i in range(0, n, step)], dtype=float)

def get_sig(sigs, logical, ts=None, t_end=None):
    """Return (time, data, name). Sampled signals (e.g. C Code outputs) carry no
    time vector -> synthesize a uniform grid. SIMBA caps stored points per
    signal (~650k) and decimates uniformly on long runs, so use linspace to
    t_end when given; SamplingTime stays at the nominal rate."""
    for frag in SIGNAL_HINTS[logical]:
        for name, s in sigs.items():
            if frag in name:
                n = len(s.DataPoints)
                step = max(1, n // MAX_SIG_PTS)
                t = _as_np(s.TimePoints, step)
                y = _as_np(s.DataPoints, step)
                if len(t) == 0 and len(y):
                    if t_end is not None:
                        t = np.linspace(0.0, t_end, len(y))
                    else:
                        s_ts = getattr(s, "SamplingTime", None) or (ts or 1e-5)
                        t0 = getattr(s, "FirstSampleTime", None) or 0.0
                        t = t0 + np.arange(len(y)) * s_ts
                return t, y, name
    return None, None, None


def state_runs(t, s):
    """Contiguous runs of constant state -> list of (state, t0, t1)."""
    runs = []
    if len(t) == 0:
        return runs
    cur, t0 = s[0], t[0]
    for i in range(1, len(t)):
        if s[i] != cur:
            runs.append((int(round(cur)), t0, t[i]))
            cur, t0 = s[i], t[i]
    runs.append((int(round(cur)), t0, t[-1]))
    return runs


def analyze(name, job, sigs, p_fault=5e-3, ts=1e-5, t_end=None):
    res = {"scenario": name}
    _sig_ts = ts
    def get_sig_wrap(s_, k):
        return get_sig(s_, k, _sig_ts, t_end=t_end)
    ts, st, _ = get_sig_wrap(sigs, "state")
    tl, il, il_name = get_sig_wrap(sigs, "il")
    to, vo, _ = get_sig_wrap(sigs, "vout")
    td, dd, _ = get_sig_wrap(sigs, "duty")

    if ts is None or il is None:
        res["error"] = "missing signals"
        return res

    # trip time: first state transition out of 0
    idx = np.nonzero(st > 0.5)[0]
    trip_t = ts[idx[0]] if len(idx) else None
    res["trip_time_ms"] = trip_t * 1e3 if trip_t is not None else None

    # classification = state right after the 100 us detect window
    if trip_t is not None:
        j = np.searchsorted(ts, trip_t + 150e-6)
        res["classification"] = int(round(st[j])) if j < len(st) else int(round(st[-1]))

    # phase dwell times
    res["phase_durations_ms"] = {
        st_: round(float(sum(t1 - t0 for s_, t0, t1 in state_runs(ts, st) if s_ == st_)) * 1e3, 3)
        for st_ in (1, 2, 3)
    }

    # current overshoot: max iL after the fault closes
    m = tl >= p_fault
    res["i_peak_A"] = float(il[m].max()) if m.any() else (float(il.max()) if len(il) else None)

    res["final_state"] = int(round(st[-1]))
    res["duty_minmax"] = (float(dd.min()), float(dd.max())) if dd is not None else None
    if vo is not None:
        res["vout_min_V"] = float(vo[to >= p_fault].min()) if (to >= p_fault).any() else float(vo.min())

    # --- pass-through window 1-5 ms (before the overload step) ---
    w0, w1 = 1e-3, 5e-3
    res["vout_drop_V"] = None
    tv, vv, _ = get_sig_wrap(sigs, "vout")
    if vv is not None:
        m = (tv >= w0) & (tv <= w1)
        if m.any():
            res["vout_drop_V"] = 24.0 - float(vv[m].mean())

    tv_s, iv_s, _ = get_sig_wrap(sigs, "isrc")
    tvv, vv_s, _ = get_sig_wrap(sigs, "vsrc")
    tv_l, vv_l, _ = get_sig_wrap(sigs, "vload")
    til2, ii_l, _ = get_sig_wrap(sigs, "iload")
    if all(x is not None for x in (iv_s, vv_s, vv_l, ii_l)):
        # common 1 us grid over the window; P = |V| * |I| on each branch
        tg = np.arange(w0, w1, 1e-6)
        pin = np.interp(tg, tv_s, np.abs(iv_s)) * np.interp(tg, tvv, np.abs(vv_s))
        pout = np.interp(tg, tv_l, np.abs(vv_l)) * np.interp(tg, til2, np.abs(ii_l))
        pin_m, pout_m = float(pin.mean()), float(pout.mean())
        res["efficiency_pct"] = 100.0 * pout_m / pin_m if pin_m > 1e-9 else None
        res["pin_w"] = pin_m
        res["pout_w"] = pout_m

    # overshoot per limiting phase: max of 10 us moving average of iL - limit
    if ts is not None and tl is not None and trip_t is not None:
        # uniform 1 us grid for iL
        tg = np.arange(tl[0], tl[-1], 1e-6)
        ilg = np.interp(tg, tl, il)
        stg = np.interp(tg, ts, st)          # state on the same grid
        k = 10                               # 10 us window at 1 us grid
        ma = np.convolve(ilg, np.ones(k) / k, mode="same")
        for ph, lim in PHASE_LIMIT.items():
            m = stg == ph
            res[f"overshoot_s{ph}_A"] = float(ma[m].max() - lim) if m.any() else None

    # post-trip iL peak
    if trip_t is not None:
        m = tl >= trip_t
        res["i_peak_post_trip_A"] = float(il[m].max()) if m.any() else None

    # latch-off check: once in state 4, iL >= -1 A and decays toward 0
    if trip_t is not None and np.any(st >= 3.5):
        t_off = ts[np.nonzero(st >= 3.5)[0][0]]
        mo = tl >= t_off
        if mo.any():
            res["il_min_post_off_A"] = float(il[mo].min())
            res["il_end_A"] = float(il[mo][-1])

    # --- thermal metrics: avg/peak loss over the fault event, per-phase
    # averages, conduction/switching split, peak Tj + time of peak ---
    ph_runs = {st_: [(t0, t1) for s_, t0, t1 in state_runs(ts, st) if s_ == st_]
               for st_ in (1, 2, 3)} if (ts is not None and st is not None) else {}
    ths, yhs, _ = get_sig_wrap(sigs, "t_hs")
    if yhs is not None and len(yhs):
        res["t_hs_max_C"] = float(yhs.max())
        res["t_hs_end_C"] = float(yhs[-1])
    for qn in ("q1", "q2"):
        tp_, ytj, _ = get_sig_wrap(sigs, qn + "_tj")
        if ytj is not None and len(ytj):
            i = int(np.argmax(ytj))
            res[qn + "_tj_max_C"] = float(ytj[i])
            res[qn + "_tj_max_ms"] = float(tp_[i]) * 1e3
            res[qn + "_tj_end_C"] = float(ytj[-1])
        tpl, ypl, _ = get_sig_wrap(sigs, qn + "_ploss")
        if ypl is not None and len(ypl):
            t0w = trip_t if trip_t is not None else p_fault
            m = tpl >= t0w
            res[qn + "_ploss_avg_W"] = float(ypl[m].mean()) if m.any() else float(ypl.mean())
            res[qn + "_ploss_peak_W"] = float(ypl.max())
            for k, rlist in ph_runs.items():
                if not rlist:
                    continue
                t0p, t1p = rlist[0][0], rlist[-1][1]
                mp = (tpl >= t0p) & (tpl <= t1p)
                if mp.any():
                    res[f"{qn}_ploss_s{k}_W"] = float(ypl[mp].mean())
        for hint, key in (("pcond_avg", "pcond_avg_W"), ("psw_avg", "psw_avg_W")):
            tps, yps, _ = get_sig_wrap(sigs, qn + "_" + hint)
            if yps is not None and len(yps):
                t0w = trip_t if trip_t is not None else p_fault
                m = tps >= t0w
                res[qn + "_" + key] = float(yps[m].mean()) if m.any() else float(yps.mean())
        tpc, ypc, _ = get_sig_wrap(sigs, qn + "_pcond")
        tpe, yes, _ = get_sig_wrap(sigs, qn + "_esw")
        if ypc is not None and len(ypc):
            # instantaneous loss ~ inst conduction + per-event sw energy / period
            res[qn + "_ploss_inst_W"] = float(ypc.max()) +                 (float(yes.max()) * 1e5 if yes is not None and len(yes) else 0.0)

    # sanity: in the 30 A phase tail, Tj - T_heatsink ~ P_avg*(R_JC+R_CH)
    r3 = ph_runs.get(3) or []
    if r3 and res.get("q1_tj_max_C") is not None and yhs is not None and len(yhs):
        t0c = r3[-1][0] + 0.6 * (r3[-1][1] - r3[-1][0])   # last 40% of the run
        t1c = r3[-1][1]
        tp1, yt1, _ = get_sig_wrap(sigs, "q1_tj")
        tpl, ypl, _ = get_sig_wrap(sigs, "q1_ploss")
        mc = (tp1 >= t0c) & (tp1 <= t1c)
        ml = (tpl >= t0c) & (tpl <= t1c)
        # heatsink signal is sparse (few pts) -> interpolate, don't mask it
        if mc.any() and ml.any() and len(ths) >= 2 and ths[-1] >= t1c - 1e-3:
            d_t = float((yt1[mc] - np.interp(tp1[mc], ths, yhs)).mean())
            p_avg = float(ypl[ml].mean())
            pred = p_avg * (R_JC + R_CH)
            res["tj_hs_delta_C"] = d_t
            res["tj_hs_pred_C"] = pred
            res["tj_hs_ratio"] = d_t / pred if pred > 1e-6 else None

    # pass-through efficiency incl. thermal-model losses:
    # Pin already contains the electrical Ron loss; replace it by the
    # thermal-model estimate  ->  eff = Pout / (Pin - P_Q_elec + P_Q_th)
    if name == "N_20A" and res.get("pout_w"):
        tpl, ypl, _ = get_sig_wrap(sigs, "q1_ploss")
        tp2, yp2, _ = get_sig_wrap(sigs, "q2_ploss")
        p_qth = 0.0
        if ypl is not None and len(ypl):
            m = (tpl >= w0) & (tpl <= w1)
            p_qth += float(ypl[m].mean()) if m.any() else float(ypl.mean())
        if yp2 is not None and len(yp2):
            m = (tp2 >= w0) & (tp2 <= w1)
            p_qth += float(yp2[m].mean()) if m.any() else float(yp2.mean())
        i2 = float(np.mean(il ** 2)) if il is not None and len(il) else 0.0
        p_qelec = i2 * R_PATH_Q1      # electrical Ron loss baked into Pin
        res["eff_th_pct"] = 100.0 * res["pout_w"] /             (res["pin_w"] - p_qelec + p_qth) if res.get("pin_w") else None
        res["p_qth_passthrough_W"] = p_qth

    # Q1 gate check in pass-through window (gate should never go low for d=1)
    tg2, gg, _ = get_sig_wrap(sigs, "gate")
    if gg is not None:
        m = (tg2 >= w0) & (tg2 <= w1)
        if m.any():
            res["q1_off_frac_window"] = float((gg[m] < 0.5).mean())

    # pass-through conduction loss (baseline scenario): I^2 * R_path
    if name == "N_20A":
        i2 = float(np.mean(il ** 2))
        res["P_cond_total_W"] = i2 * (R_PATH_Q1 + R_PATH_REST)
        res["P_cond_Q1_W"] = i2 * R_PATH_Q1
        res["i_mean_A"] = float(il.mean())
    return res


def plot_scenario(name, sigs, t_window=None, fname=None, ts=1e-5):
    def get_sig(s_, k):
        return globals()["get_sig"](s_, k, ts)
    fig, axes = plt.subplots(8, 1, figsize=(11, 17), sharex=True)
    for ax, key, ylab in zip(
        axes,
        ["il", "iload_tot", "vout", "duty", "state", "iref", "enable", "tj"],
        ["iL [A]", "i_load tot [A]", "Vout [V]", "duty", "state", "iref [A]",
         "enable", "T [C]"],
    ):
        if key == "tj":
            drew = False
            for k2, lab in (("q1_tj", "Tj Q1"), ("q2_tj", "Tj Q2"), ("t_hs", "T heatsink")):
                tt, yy, _ = get_sig(sigs, k2)
                if yy is None or not len(yy):
                    continue
                if t_window is not None:
                    mm = (tt >= t_window[0]) & (tt <= t_window[1])
                    tt, yy = tt[mm], yy[mm]
                ax.plot(tt * 1e3, yy, lw=0.8, label=lab); drew = True
            if drew:
                ax.legend(loc="best", fontsize=7)
            else:
                ax.text(0.5, 0.5, "no thermal signals", ha="center", transform=ax.transAxes)
            ax.set_ylabel(ylab); ax.grid(True, alpha=0.3)
            continue
        if key == "iload_tot":
            tb, yb, _ = get_sig(sigs, "iload")
            tv, yv, _ = get_sig(sigs, "iov")
            if yb is None and yv is None:
                ax.text(0.5, 0.5, "iload_tot: not found", ha="center",
                        transform=ax.transAxes); continue
            t = tb if yb is not None else tv
            y = (yb if yb is not None else 0.0) +                 np.interp(t, tv, yv) if yv is not None else yb
        else:
            t, y, sname = get_sig(sigs, key)
            if t is None:
                ax.text(0.5, 0.5, f"{key}: not found", ha="center", transform=ax.transAxes)
                continue
        if t_window is not None:
            m = (t >= t_window[0]) & (t <= t_window[1])
            t, y = t[m], y[m]
        ax.plot(t * 1e3, y, lw=0.8)
        ax.set_ylabel(ylab); ax.grid(True, alpha=0.3)
    axes[0].set_title(f"{name}  {'zoom' if t_window else 'full'}")
    axes[-1].set_xlabel("t [ms]")
    fig.tight_layout()
    fig.savefig(fname, dpi=110)
    plt.close(fig)


def load_designs_jsimba(jsimba_path, p, wanted):
    """Load designs from a saved .jsimba and repair what the format drops:
    C Code source ("excluding C code ... data" per API docstring) and, for
    files saved before the shared-ThermalData fix, the loss model + scopes."""
    if not jsimba_path.exists():
        raise SystemExit(f"missing {jsimba_path}; build it first or drop --from-jsimba")
    repo = simba.JsonProjectRepository(str(jsimba_path))
    designs = {d.GetName(): d for d in repo.GetDesigns()}
    print("designs in repo:", list(designs))
    for name in wanted:
        d = designs.get(name)
        if d is None:
            print(f"[{name}] not in project; will rebuild in memory")
            designs[name] = build_design(p, name, SCENARIOS[name])
            continue
        dev = d.Circuit.GetDeviceByName("CC1")
        if dev is None:
            designs[name] = build_design(p, name, SCENARIOS[name])
            print(f"[{name}] C Code device missing in jsimba; rebuilt design in memory")
        elif not str(dev.Code).strip():
            dev.NumberOfInputs = "3"; dev.NumberOfOutputs = "5"
            dev.SamplingTime = control_dt(p)
            dev.Code.UserValue = controller_code(p)
            print(f"[{name}] C Code re-injected (jsimba did not persist it)")
        # thermal: re-attach the (ESTIMATE) loss data if the jsimba lacks it
        if p.get("THERMAL"):
            try:
                td = None
                try:
                    td = repo.GetThermalDataByName("EST_2xIPT007N06N")
                except Exception:
                    pass
                if td is None:
                    td = make_thermal_data(p)
                for qn in ("Q1", "Q2"):
                    qd = d.Circuit.GetDeviceByName(qn)
                    if qd is not None and not any(
                            "semiconductor_losses_source" == pp.Name for pp in qd.Pins):
                        qd.ThermalData = td
                        qd.InitialTemperature = p["T_INIT"]
                        qd.LossCalculationFrequency = p["F_LOSS"]
                        # scope selections for the thermal signals were
                        # dropped at load (device had no ThermalData) ->
                        # re-enable every scope on the device
                        for s in qd.Scopes:
                            s.Enabled = True
            except Exception as e:
                print(f"[{name}] thermal re-attach skipped: {e}")
    return designs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--scenarios", nargs="*", default=None)
    ap.add_argument("--model", choices=["nonideal", "ideal"], default="nonideal")
    ap.add_argument("--from-jsimba", action="store_true",
                    help="load designs from the saved .jsimba instead of building in memory")
    ap.add_argument("--vin", type=float, default=None, help="override VIN [V]")
    ap.add_argument("--tend", type=float, default=None, help="override T_END [s]")
    args = ap.parse_args()

    jsimba_path = jsimba_for(args.model)
    plots_dir = PLOTS_ROOT / args.model
    p = model_params(args.model)
    if args.vin is not None:
        p["VIN"] = args.vin
    if args.tend is not None:
        p["T_END"] = args.tend

    if not simba.License.IsLicenseValid(False):
        print("SIMBA license not valid yet - cannot run. Build artifacts are ready.")
        return 2

    plots_dir.mkdir(parents=True, exist_ok=True)
    wanted = args.scenarios or SCEN_ORDER
    if args.from_jsimba:
        designs = load_designs_jsimba(jsimba_path, p, wanted)
    else:
        # in-memory build: the build script is the single source of truth
        shared_td = make_thermal_data(p) if p.get("THERMAL") else None
        designs = {name: build_design(p, name, SCENARIOS[name], shared_td)
                   for name in wanted}

    rows = []
    for name in wanted:
        d = designs.get(name)
        if d is None:
            print(f"[{name}] not in project, skipped"); continue
        ta = d.TransientAnalysis          # re-assert solver settings in case
        ta.FixedTimeStep = False          # the jsimba did not persist them
        ta.TimeStep = p["MIN_STEP"]
        ta.EndTime = p["T_END"]
        job = ta.NewJob()
        t0 = time.time()
        status = job.Run()
        wall = time.time() - t0
        print(f"[{name}] Run status: {status}  wall={wall:.1f}s")
        sigs = signals_by_name(job)
        if name == wanted[0]:
            print("available signals:")
            for s in sorted(sigs): print("   ", s)
        res = analyze(name, job, sigs, ts=control_dt(p), t_end=p["T_END"])
        res["runtime_s"] = round(wall, 1)
        rows.append(res)

        t_fault = 5e-3
        plot_scenario(name, sigs, None, str(plots_dir / f"{name}_full.png"), ts=control_dt(p))
        plot_scenario(name, sigs, (t_fault - 50e-6, t_fault + 1e-3),
                      str(plots_dir / f"{name}_zoom.png"), ts=control_dt(p))

    # ---- summary table ----
    hdr = ["scenario", "trip_ms", "classif", "dur120_ms", "dur60_ms", "dur30_ms",
           "ipeak_A", "final", "vout_min", "runtime_s"]
    print("\n" + " | ".join(hdr))
    for r in rows:
        ph = r.get("phase_durations_ms", {})
        print(" | ".join([
            r["scenario"],
            f"{r['trip_time_ms']:.3f}" if r.get("trip_time_ms") is not None else "-",
            str(r.get("classification", "-")),
            f"{ph.get(1, 0):.1f}", f"{ph.get(2, 0):.1f}", f"{ph.get(3, 0):.1f}",
            f"{r.get('i_peak_A', 0):.1f}",
            str(r.get("final_state", "-")),
            f"{r.get('vout_min_V', 0):.2f}",
            f"{r.get('runtime_s', 0):.1f}",
        ]))
    for r in rows:
        extra = []
        if r.get("efficiency_pct") is not None:
            extra.append(f"eff={r['efficiency_pct']:.2f}% (Pin {r['pin_w']:.1f}W Pout {r['pout_w']:.1f}W)")
        if r.get("vout_drop_V") is not None:
            extra.append(f"vout_drop={r['vout_drop_V']:.3f}V")
        if r.get("i_peak_post_trip_A") is not None:
            extra.append(f"ipeak_post={r['i_peak_post_trip_A']:.1f}A")
        os_ = ", ".join(f"s{ph}:{r[f'overshoot_s{ph}_A']:.1f}A"
                        for ph in (1, 2, 3) if r.get(f"overshoot_s{ph}_A") is not None)
        if os_:
            extra.append(f"overshoot {os_}")
        if r.get("q1_off_frac_window") is not None:
            extra.append(f"q1_off_frac_1-5ms={r['q1_off_frac_window']:.4f}")
        if r.get("il_min_post_off_A") is not None:
            extra.append(f"il_min_off={r['il_min_post_off_A']:.2f}A il_end={r['il_end_A']:.2f}A")
        if r.get("q1_ploss_avg_W") is not None:
            ph1 = " ".join(f"s{k}:{r[f'q1_ploss_s{k}_W']:.2f}"
                           for k in (1, 2, 3) if r.get(f"q1_ploss_s{k}_W") is not None)
            extra.append(f"Q1loss={r['q1_ploss_avg_W']:.2f}W(cond {r.get('q1_pcond_avg_W',0):.2f}/sw {r.get('q1_psw_avg_W',0):.2f})[{ph1}]"
                         f" pk={r.get('q1_ploss_peak_W',0):.1f}W inst~{r.get('q1_ploss_inst_W',0):.1f}W")
            extra.append(f"Tj1={r.get('q1_tj_max_C',0):.2f}C@{r.get('q1_tj_max_ms',0):.1f}ms")
        if r.get("q2_ploss_avg_W") is not None:
            extra.append(f"Q2loss={r['q2_ploss_avg_W']:.2f}W(cond {r.get('q2_pcond_avg_W',0):.2f}/sw {r.get('q2_psw_avg_W',0):.2f})"
                         f" Tj2={r.get('q2_tj_max_C',0):.2f}C@{r.get('q2_tj_max_ms',0):.1f}ms")
        if r.get("t_hs_max_C") is not None:
            extra.append(f"Ths={r['t_hs_max_C']:.2f}C")
        if r.get("tj_hs_ratio") is not None:
            extra.append(f"Tj-check dT={r['tj_hs_delta_C']:.2f}C vs pred {r['tj_hs_pred_C']:.2f}C"
                         f" (x{r['tj_hs_ratio']:.2f})")
        if r.get("eff_th_pct") is not None:
            extra.append(f"eff_th={r['eff_th_pct']:.2f}% (Qth={r.get('p_qth_passthrough_W',0):.3f}W)")
        if extra:
            print(f"  {r['scenario']}: " + "; ".join(extra))
    for r in rows:
        if "P_cond_total_W" in r:
            print(f"\npass-through conduction loss @ {r['i_mean_A']:.1f} A: "
                  f"total {r['P_cond_total_W']:.3f} W (Q1 share {r['P_cond_Q1_W']:.3f} W)")

    csv_path = plots_dir / f"summary_{args.model}.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["scenario", "trip_time_ms", "classification",
                                        "phase_durations_ms", "i_peak_A", "i_peak_post_trip_A",
                                        "overshoot_s1_A", "overshoot_s2_A", "overshoot_s3_A",
                                        "final_state", "vout_min_V", "vout_drop_V",
                                        "efficiency_pct", "pin_w", "pout_w",
                                        "q1_off_frac_window", "duty_minmax", "runtime_s",
                                        "i_mean_A", "P_cond_total_W", "P_cond_Q1_W",
                                        "q1_ploss_avg_W", "q2_ploss_avg_W",
                                        "q1_ploss_peak_W", "q2_ploss_peak_W",
                                        "q1_ploss_inst_W", "q2_ploss_inst_W",
                                        "q1_tj_max_C", "q2_tj_max_C", "eff_th_pct",
                                        "il_min_post_off_A", "il_end_A",
                                        "error"], extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    th_cols = ["scenario"]
    for qn in ("q1", "q2"):
        th_cols += [f"{qn}_ploss_avg_W", f"{qn}_pcond_avg_W", f"{qn}_psw_avg_W",
                    f"{qn}_ploss_s1_W", f"{qn}_ploss_s2_W", f"{qn}_ploss_s3_W",
                    f"{qn}_ploss_peak_W", f"{qn}_ploss_inst_W",
                    f"{qn}_tj_max_C", f"{qn}_tj_max_ms", f"{qn}_tj_end_C"]
    th_cols += ["t_hs_max_C", "t_hs_end_C", "tj_hs_delta_C", "tj_hs_pred_C",
                "tj_hs_ratio", "eff_th_pct", "p_qth_passthrough_W", "runtime_s"]
    th_path = plots_dir / f"summary_thermal_{args.model}.csv"
    with open(th_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=th_cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"\nplots -> {plots_dir}/ ; summary -> {csv_path} ; thermal -> {th_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
