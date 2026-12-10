from typing import Any, Callable
import numpy as np
from lab.core.schema import ComponentProfile, SpecModel


def measure_waveform_reaction(
    time_s: np.ndarray,
    values: np.ndarray,
    t_step_s: float,
    t_end_s: float,
    iref_a: float,
    band_fraction: float,
) -> float | None:
    mask = (time_s >= t_step_s) & (time_s <= t_end_s)
    ts = time_s[mask]
    vs = values[mask]
    if len(ts) == 0:
        return None
    tol = band_fraction * iref_a
    within = np.abs(vs - iref_a) <= tol
    if not bool(within[-1]):
        return None
    last_out = np.where(~within)[0]
    if len(last_out) == 0:
        return float(ts[0] - t_step_s)
    idx = int(last_out[-1]) + 1
    if idx >= len(ts):
        return None
    return float(ts[idx] - t_step_s)


def cycle_average_waveform(
    time_s: np.ndarray,
    values: np.ndarray,
    t_start_s: float,
    t_end_s: float,
    period_s: float,
) -> tuple[np.ndarray, np.ndarray]:
    if len(time_s) < 2 or period_s <= 0.0 or t_end_s <= t_start_s + period_s:
        return np.array([], dtype=float), np.array([], dtype=float)
    grid = np.arange(t_start_s, t_end_s, period_s)
    if len(grid) < 2:
        return np.array([], dtype=float), np.array([], dtype=float)
    edges = np.append(grid, grid[-1] + period_s)
    cum = np.concatenate(([0.0], np.cumsum(0.5 * (values[:-1] + values[1:]) * np.diff(time_s))))
    vals = np.interp(edges, time_s, cum)
    return grid + 0.5 * period_s, np.diff(vals) / period_s


def evaluate_averaged_reaction_suite(
    spec: SpecModel,
    profiles: dict[str, ComponentProfile],
    driver_factory: Callable[[float, float, float, float], Any],
    kp: float,
    ki: float,
    profile_names: list[str] | None = None,
) -> dict[str, Any]:
    names = profile_names or ["ideal", "reference_real"]
    vins = [spec.input.min_v, spec.input.nom_v, spec.input.max_v]
    ts = 1.0 / spec.control.control_hz
    dt = spec.control.loop_design.sim_step_s
    sub_steps = max(1, int(round(ts / dt)))
    dt = ts / sub_steps
    preroll_s = spec.control.loop_design.reaction_preroll_s
    band_frac = spec.targets.reaction_band_fraction
    max_rx = spec.targets.max_reaction_s
    i_85 = spec.protection.phase_two.current_a + spec.output.nom_current_a + 5
    i_45 = spec.protection.phase_three.current_a + spec.output.nom_current_a - 5

    cases: list[dict[str, Any]] = []
    worst_rx = 0.0
    binding_case = ""
    all_ok = True

    for pname in names:
        prof = profiles[pname]
        t_low = spec.thermal.temperatures_c[0]
        t_high = spec.thermal.temperatures_c[-1]
        if pname == "ideal":
            vf_ff = 0.0
            req_ff = 0.0
        else:
            vf_ff = 0.5 * (prof.diode_vf_25c_v + prof.diode_vf_70c_v)
            req_ff = prof.l_dcr_25c_ohm + prof.r_shunt_ohm + 0.5 * (prof.rds_on_25c_ohm + prof.rds_on_70c_ohm) * 0.5 + 0.5 * (prof.diode_rd_25c_ohm + prof.diode_rd_70c_ohm) * 0.5

        for temp_c in spec.thermal.temperatures_c:
            r_dcr = prof.l_dcr_25c_ohm * (1.0 + prof.l_tempco_per_k * (temp_c - t_low))
            r_on = _interp(prof.rds_on_25c_ohm, prof.rds_on_70c_ohm, temp_c, t_low, t_high)
            vf = _interp(prof.diode_vf_25c_v, prof.diode_vf_70c_v, temp_c, t_low, t_high)
            r_d = _interp(prof.diode_rd_25c_ohm, prof.diode_rd_70c_ohm, temp_c, t_low, t_high)

            for vin_v in vins:
                fault_defs = [
                    ("short", spec.protection.short_test_resistance_ohm, spec.protection.phase_one.current_a, True),
                    ("85a", vin_v / i_85, spec.protection.phase_two.current_a, False),
                    ("45a", vin_v / i_45, spec.protection.phase_three.current_a, False),
                ]
                for fault_lbl, r_fault, iref_entry, run_transitions in fault_defs:
                    drv = driver_factory(kp, ki, vf_ff, req_ff)
                    try:
                        sim = _sim_averaged_fault(
                            spec=spec,
                            prof=prof,
                            drv=drv,
                            vin_v=vin_v,
                            r_fault=r_fault,
                            r_dcr=r_dcr,
                            r_on=r_on,
                            vf=vf,
                            r_d=r_d,
                            preroll_s=preroll_s,
                            ts=ts,
                            dt=dt,
                            sub_steps=sub_steps,
                            run_transitions=run_transitions,
                        )
                    finally:
                        drv.close()

                    t_arr = sim["time_s"]
                    i_arr = sim["i_l"]
                    det_window = spec.protection.detection_window_s
                    p1_dur = spec.protection.phase_one.duration_s
                    p2_dur = spec.protection.phase_two.duration_s
                    t_p1_end = preroll_s + det_window + p1_dur
                    rx_entry = measure_waveform_reaction(
                        t_arr,
                        i_arr,
                        preroll_s,
                        t_p1_end if run_transitions else float(t_arr[-1]),
                        iref_entry,
                        band_frac,
                    )
                    passed = rx_entry is not None and rx_entry <= max_rx
                    if rx_entry is None:
                        all_ok = False
                    else:
                        if rx_entry > worst_rx:
                            worst_rx = rx_entry
                            binding_case = f"{pname}_v{int(vin_v)}_{fault_lbl}_t{int(temp_c)}_entry"
                        if not passed:
                            all_ok = False
                    cases.append({
                        "case_id": f"{pname}_v{int(vin_v)}_{fault_lbl}_t{int(temp_c)}_entry",
                        "profile": pname,
                        "vin_v": vin_v,
                        "temp_c": temp_c,
                        "fault": fault_lbl,
                        "transition": f"entry_{int(iref_entry)}A",
                        "reaction_s": rx_entry,
                        "passed": passed,
                        "peak_i_a": float(np.max(i_arr)),
                    })

                    if run_transitions:
                        t_p12 = preroll_s + det_window + p1_dur
                        t_p23 = t_p12 + p2_dur
                        rx_12 = measure_waveform_reaction(
                            t_arr,
                            i_arr,
                            t_p12,
                            t_p23,
                            spec.protection.phase_two.current_a,
                            band_frac,
                        )
                        rx_23 = measure_waveform_reaction(
                            t_arr,
                            i_arr,
                            t_p23,
                            float(t_arr[-1]),
                            spec.protection.phase_three.current_a,
                            band_frac,
                        )
                        for label_tr, rx_val in (("P1_to_P2", rx_12), ("P2_to_P3", rx_23)):
                            ok_tr = rx_val is not None and rx_val <= max_rx
                            if rx_val is None or not ok_tr:
                                all_ok = False
                            if rx_val is not None and rx_val > worst_rx:
                                worst_rx = rx_val
                                binding_case = f"{pname}_v{int(vin_v)}_{fault_lbl}_t{int(temp_c)}_{label_tr}"
                            cases.append({
                                "case_id": f"{pname}_v{int(vin_v)}_{fault_lbl}_t{int(temp_c)}_{label_tr}",
                                "profile": pname,
                                "vin_v": vin_v,
                                "temp_c": temp_c,
                                "fault": fault_lbl,
                                "transition": label_tr,
                                "reaction_s": rx_val,
                                "passed": ok_tr,
                                "peak_i_a": float(np.max(i_arr)),
                            })

    return {
        "passed": all_ok,
        "worst_reaction_s": worst_rx if all_ok or worst_rx > 0.0 else spec.protection.phase_three.duration_s,
        "binding_case": binding_case,
        "cases": cases,
    }


def _sim_averaged_fault(
    spec: SpecModel,
    prof: ComponentProfile,
    drv: Any,
    vin_v: float,
    r_fault: float,
    r_dcr: float,
    r_on: float,
    vf: float,
    r_d: float,
    preroll_s: float,
    ts: float,
    dt: float,
    sub_steps: int,
    run_transitions: bool,
) -> dict[str, np.ndarray]:
    l_h = prof.l_out_h
    c_f = prof.cout_f
    r_sh = prof.r_shunt_ohm
    r_nom = spec.output.nom_load_ohm
    extra_s = spec.protection.phase_one.duration_s + spec.protection.phase_two.duration_s + spec.targets.max_reaction_s * 5 if run_transitions else spec.targets.max_reaction_s * 5
    total_s = preroll_s + spec.protection.detection_window_s + extra_s
    n_ticks = int(round(total_s / ts))

    v = 0.0
    i_l = 0.0
    d_applied = 0.0

    times = np.empty(n_ticks, dtype=float)
    currents = np.empty(n_ticks, dtype=float)
    voltages = np.empty(n_ticks, dtype=float)

    for tick in range(n_ticks):
        t_cur = tick * ts
        r_load = r_fault if t_cur >= preroll_s else r_nom
        times[tick] = t_cur
        currents[tick] = i_l
        voltages[tick] = v
        duty, enable, _, _, _ = drv.step(i_l, vin_v, v)
        next_d = duty * enable
        r_eq = r_dcr + r_sh + d_applied * r_on + (1.0 - d_applied) * r_d
        for _ in range(sub_steps):
            vf_drop = (1.0 - d_applied) * vf if i_l > 0.0 else 0.0
            di = (d_applied * vin_v - vf_drop - v - r_eq * i_l) / l_h
            i_l = max(0.0, i_l + di * dt)
            dv = (i_l - v / r_load) / c_f
            v = max(0.0, v + dv * dt)
        d_applied = next_d

    return {"time_s": times, "i_l": currents, "v_out": voltages}


def _interp(val_low: float, val_high: float, temp_c: float, t_low: float, t_high: float) -> float:
    if t_high <= t_low:
        return val_low
    frac = (temp_c - t_low) / (t_high - t_low)
    return val_low + frac * (val_high - val_low)
