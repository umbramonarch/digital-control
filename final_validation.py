#!/usr/bin/env python3
"""Stage D step 2: final validation sweep.

4 scenarios x Vin {18, 24, 30} at full T_END (560 ms), non-ideal + thermal
model + all fixes, designs built in memory (Python is the single source of
truth), runs distributed over a process pool.

Outputs: plots/final/{scen}_{vin}V_{full,zoom}.png,
         plots/final/summary_final.csv, console acceptance table.
"""

import csv
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.simba_env import load_simba_env

load_simba_env()  # before importing aesim.simba

import numpy as np
import aesim.simba as simba

from build_current_limit_buck import (
    SCENARIOS, build_design, model_params, make_thermal_data, control_dt)
from run_scenarios import (
    SCEN_ORDER, analyze, plot_scenario, signals_by_name, state_runs)
from optimize_controller import (
    SCEN_PHASES, PHASE_LIMIT, EXPECT_CLASS, MAXWIN, compute_phase_metrics)

PROJECT_DIR = Path(__file__).resolve().parent
FINAL_DIR = PROJECT_DIR / "plots" / "final"
VINS = (18.0, 24.0, 30.0)
GRID_DT = 1e-6

# expected phase dwell times [ms] (s1 includes the 0.1 ms detect window)
EXPECT_DUR = {"C_short": {1: 15.0, 2: 30.0, 3: 500.0},
              "B_80A":   {1: 0.1,  2: 30.0, 3: 500.0},
              "A_40A":   {1: 0.1,  3: 500.0}}


def final_task(args):
    """Worker: build + run + analyse one (scenario, vin) cell."""
    scen, vin = args
    out = {"scen": scen, "vin": vin, "error": None}
    try:
        p = model_params("nonideal")
        p["VIN"] = vin                    # T_END default 560 ms, VIN_NORM=1
        d = build_design(p, scen, SCENARIOS[scen], make_thermal_data(p))
        job = d.TransientAnalysis.NewJob()
        t0 = time.time()
        job.Run()
        out["runtime_s"] = round(time.time() - t0, 1)

        sigs = signals_by_name(job)
        res = analyze(scen, job, sigs, ts=control_dt(p), t_end=p["T_END"])
        out["res"] = res

        # pass-2 per-phase metrics on the uniform-grid 10 us MA iL
        tl = np.asarray(sigs["L1 - Current"].TimePoints)
        il = np.asarray(sigs["L1 - Current"].DataPoints)
        st = np.asarray(sigs["state - Value"].DataPoints)
        ts_ = np.arange(len(st)) * control_dt(p)
        t_end = tl[-1]
        tg = np.arange(tl[0], t_end, GRID_DT)
        ila = np.convolve(np.interp(tg, tl, il), np.ones(10) / 10, mode="same")
        runs = state_runs(ts_, st)
        out["phases"] = (compute_phase_metrics(runs, scen, tg, ila, t_end)
                         if scen in SCEN_PHASES else {})

        FINAL_DIR.mkdir(parents=True, exist_ok=True)
        tag = f"{scen}_{vin:g}V"
        plot_scenario(tag, sigs, None, str(FINAL_DIR / f"{tag}_full.png"),
                      ts=control_dt(p))
        plot_scenario(tag, sigs, (5e-3 - 50e-6, 6e-3),
                      str(FINAL_DIR / f"{tag}_zoom.png"), ts=control_dt(p))
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def acceptance(r):
    """Return list of check results (name, ok, detail) for one cell."""
    scen, vin = r["scen"], r["vin"]
    res = r.get("res") or {}
    checks = []
    if r.get("error"):
        return [("run", False, r["error"])]
    cls = res.get("classification")
    if scen == "N_20A":
        checks.append(("no trip", res.get("final_state") == 0
                       and res.get("trip_time_ms") is None,
                       f"final={res.get('final_state')}"))
    else:
        exp = EXPECT_CLASS.get(scen)
        checks.append(("classif", cls == exp, f"{cls} vs {exp}"))
        ph = res.get("phase_durations_ms", {})
        for st_, want in EXPECT_DUR.get(scen, {}).items():
            got = ph.get(st_, 0.0)
            checks.append((f"dur_s{st_}", abs(got - want) <= 0.1,
                           f"{got:.1f} vs {want}"))
        checks.append(("latch-off", res.get("final_state") == 4,
                       f"final={res.get('final_state')}"))
        ilmin = res.get("il_min_post_off_A")
        checks.append(("il>=-1", ilmin is not None and ilmin >= -1.0,
                       f"min={ilmin}"))
        for ph_, m in (r.get("phases") or {}).items():
            if m.get("missing"):
                checks.append((f"s{ph_} present", False, "missing"))
                continue
            checks.append((f"s{ph_} sse<=1%",
                           m["sse"] <= 0.01, f"{m['sse']:.4f}"))
            checks.append((f"s{ph_} no LC", not m["limit_cycle"], ""))
    return checks


CSV_FIELDS = ["scenario", "vin", "trip_ms", "classif", "dur120_ms", "dur60_ms",
              "dur30_ms", "ipeak_A", "final_state", "il_min_off", "il_end",
              "vout_min_V",
              "s1_ovs", "s1_uns", "s1_settle_ms", "s1_sse",
              "s2_ovs", "s2_uns", "s2_settle_ms", "s2_sse",
              "s3_ovs", "s3_uns", "s3_settle_ms", "s3_sse",
              "q1_ploss_W", "q2_ploss_W",
              "q1_tj_max_C", "q1_tj_max_ms", "q2_tj_max_C", "q2_tj_max_ms",
              "t_hs_C", "eff_pct", "eff_th_pct", "runtime_s", "accept"]


def main():
    if not simba.License.IsLicenseValid(False):
        print("SIMBA license not valid - cannot run.")
        return 2
    try:
        n_par = simba.License.NumberOfAvailableParallelSimulationLicense()
    except Exception:
        n_par = 1
    nw = max(1, min(4, n_par))
    FINAL_DIR.mkdir(parents=True, exist_ok=True)

    tasks = [(scen, vin) for vin in VINS for scen in SCEN_ORDER]
    t0 = time.time()
    print(f"final sweep: {len(tasks)} runs on {nw} workers")
    with ProcessPoolExecutor(max_workers=nw) as pool:
        results = list(pool.map(final_task, tasks))
    print(f"all runs done in {time.time()-t0:.0f}s")

    rows, all_ok = [], True
    for r in results:
        res = r.get("res") or {}
        checks = acceptance(r)
        ok = all(c[1] for c in checks)
        all_ok &= ok
        ph = res.get("phase_durations_ms", {})
        row = {"scenario": r["scen"], "vin": r["vin"],
               "trip_ms": res.get("trip_time_ms"),
               "classif": res.get("classification"),
               "dur120_ms": ph.get(1, 0), "dur60_ms": ph.get(2, 0),
               "dur30_ms": ph.get(3, 0),
               "ipeak_A": res.get("i_peak_post_trip_A") or res.get("i_peak_A"),
               "final_state": res.get("final_state"),
               "il_min_off": res.get("il_min_post_off_A"),
               "il_end": res.get("il_end_A"),
               "vout_min_V": res.get("vout_min_V"),
               "q1_ploss_W": res.get("q1_ploss_avg_W"),
               "q2_ploss_W": res.get("q2_ploss_avg_W"),
               "q1_tj_max_C": res.get("q1_tj_max_C"),
               "q1_tj_max_ms": res.get("q1_tj_max_ms"),
               "q2_tj_max_C": res.get("q2_tj_max_C"),
               "q2_tj_max_ms": res.get("q2_tj_max_ms"),
               "t_hs_C": res.get("t_hs_max_C"),
               "eff_pct": res.get("efficiency_pct"),
               "eff_th_pct": res.get("eff_th_pct"),
               "runtime_s": r.get("runtime_s"),
               "accept": "PASS" if ok else "FAIL"}
        for ph_, m in (r.get("phases") or {}).items():
            if m.get("missing"):
                continue
            row[f"s{ph_}_ovs"] = m["ovs"]
            row[f"s{ph_}_uns"] = m["uns"]
            row[f"s{ph_}_settle_ms"] = m["settle_s"] * 1e3
            row[f"s{ph_}_sse"] = m["sse"]
        rows.append((row, r, checks))

    csv_path = FINAL_DIR / "summary_final.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for row, _, _ in rows:
            w.writerow(row)

    # console table
    print("\nscenario  vin  trip_ms  cls  d120  d60   d30    ipeak  fin "
          "q1_W   tj1_C  accept")
    for row, r, checks in rows:
        print("%-8s  %3g  %-8s  %-3s  %-5s %-5s %-6s %-6s %-3s %-6s %-6s %s" % (
            row["scenario"], row["vin"],
            f"{row['trip_ms']:.3f}" if row["trip_ms"] is not None else "-",
            row["classif"], f"{row['dur120_ms']:.1f}",
            f"{row['dur60_ms']:.1f}", f"{row['dur30_ms']:.1f}",
            f"{row['ipeak_A']:.1f}" if row["ipeak_A"] is not None else "-",
            row["final_state"],
            f"{row['q1_ploss_W']:.2f}" if row["q1_ploss_W"] is not None else "-",
            f"{row['q1_tj_max_C']:.1f}" if row["q1_tj_max_C"] is not None else "-",
            row["accept"]))
        for cname, cok, detail in checks:
            if not cok:
                print(f"    FAIL {cname}: {detail}")
    print(f"\nsummary -> {csv_path}  ({'ALL PASS' if all_ok else 'FAILURES above'})")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
