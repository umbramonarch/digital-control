import math
from dataclasses import dataclass
from typing import Any, Callable
import numpy as np
from lab.core.control import bode_from_complex, compute_margins, log_freq_grid, pi_z
from lab.core.schema import ComponentProfile, SpecModel


@dataclass(frozen=True)
class RegulatingCorner:
    id: str
    vin_v: float
    load_ohm: float
    load_label: str
    iref_a: float
    temp_c: float
    profile_name: str
    duty: float
    vout_v: float
    r_eq_ohm: float
    r_c_ohm: float
    vf_v: float
    l_out_h: float
    c_out_f: float


def build_regulating_corners(
    spec: SpecModel,
    profiles: dict[str, ComponentProfile],
    profile_names: list[str] | None = None,
) -> tuple[list[RegulatingCorner], list[dict[str, Any]]]:
    names = profile_names or ["ideal", "reference_real"]
    vins = [spec.input.min_v, spec.input.nom_v, spec.input.max_v]
    r_short = spec.protection.short_test_resistance_ohm
    p1_i = spec.protection.phase_one.current_a
    p2_i = spec.protection.phase_two.current_a
    p3_i = spec.protection.phase_three.current_a
    i_85 = p2_i + spec.output.nom_current_a + 5
    i_45 = p3_i + spec.output.nom_current_a - 5

    temps = spec.thermal.temperatures_c
    t_low = temps[0]
    t_high = temps[-1]
    corners: list[RegulatingCorner] = []

    for pname in names:
        prof = profiles[pname]
        for vin in vins:
            reg_pairs = [
                ("short", r_short, p1_i),
                ("short", r_short, p2_i),
                ("short", r_short, p3_i),
                ("85a", vin / i_85, p2_i),
                ("85a", vin / i_85, p3_i),
                ("45a", vin / i_45, p3_i),
            ]
            for temp_c in temps:
                r_dcr = prof.l_dcr_25c_ohm * (1.0 + prof.l_tempco_per_k * (temp_c - t_low))
                r_on = _interp(prof.rds_on_25c_ohm, prof.rds_on_70c_ohm, temp_c, t_low, t_high)
                vf = _interp(prof.diode_vf_25c_v, prof.diode_vf_70c_v, temp_c, t_low, t_high)
                r_d = _interp(prof.diode_rd_25c_ohm, prof.diode_rd_70c_ohm, temp_c, t_low, t_high)
                r_c = _interp(prof.cout_esr_25c_ohm, prof.cout_esr_70c_ohm, temp_c, t_low, t_high)
                r_sh = prof.r_shunt_ohm

                for lbl, r_load, iref in reg_pairs:
                    vout = iref * r_load
                    denom = max(vin + vf - iref * (r_on - r_d), 0.5)
                    duty = min(max((vout + vf + iref * (r_dcr + r_sh + r_d)) / denom, 0.0), spec.output.max_duty)
                    r_eq = r_dcr + r_sh + duty * r_on + (1.0 - duty) * r_d
                    corners.append(
                        RegulatingCorner(
                            id=f"{pname}_v{int(vin)}_{lbl}_i{int(iref)}_t{int(temp_c)}",
                            vin_v=vin,
                            load_ohm=r_load,
                            load_label=lbl,
                            iref_a=iref,
                            temp_c=temp_c,
                            profile_name=pname,
                            duty=duty,
                            vout_v=vout,
                            r_eq_ohm=r_eq,
                            r_c_ohm=r_c,
                            vf_v=vf,
                            l_out_h=prof.l_out_h,
                            c_out_f=prof.cout_f,
                        )
                    )

    excluded = [
        {"load": "nominal (1.18 Ohm)", "setpoint": "all", "reason": "loop saturated / not regulating (pass-through D=0.98)"},
        {"load": "45 A load", "setpoint": "120 A / 60 A", "reason": "loop saturated / not regulating (unregulated I < Iref)"},
        {"load": "85 A load", "setpoint": "120 A", "reason": "loop saturated / not regulating (unregulated I < Iref)"},
    ]
    return corners, excluded


def evaluate_loop_bode(
    spec: SpecModel,
    corner: RegulatingCorner,
    kp: float,
    ki: float,
    freqs_hz: np.ndarray | None = None,
) -> dict[str, Any]:
    ld = spec.control.loop_design
    if freqs_hz is None:
        freqs_hz = log_freq_grid(ld.f_min_hz, ld.f_max_hz, ld.num_points)
    ts = 1.0 / spec.control.control_hz
    jw = 1j * (2 * math.pi) * freqs_hz
    z = np.exp(jw * ts)

    z_cap = corner.r_c_ohm + 1.0 / (jw * corner.c_out_f)
    z_o = 1.0 / (1.0 / corner.load_ohm + 1.0 / z_cap)
    t_ff = spec.control.delay_samples * ts
    k_dv = spec.control.tuning.vout_ff_lead
    ff_tf = (1.0 + k_dv * (1.0 - 1.0 / z)) * np.exp(-jw * t_ff)
    g_iu = spec.input.nom_v / (jw * corner.l_out_h + corner.r_eq_ohm + z_o * (1.0 - ff_tf))

    w_aa = 2 * math.pi * spec.control.anti_alias_hz
    h_aa = 1.0 / (1.0 + jw / w_aa)
    delay_term = np.exp(-jw * t_ff)
    ctrl_z = pi_z(kp, ki, ts, z)
    loop = ctrl_z * delay_term * h_aa * g_iu

    mag_db, phase_deg = bode_from_complex(freqs_hz, loop)
    margins = compute_margins(freqs_hz, mag_db, phase_deg)
    return {
        "frequencies_hz": [float(f) for f in freqs_hz],
        "magnitude_db": [float(m) for m in mag_db],
        "phase_deg": [float(p) for p in phase_deg],
        "margins": margins,
    }


def evaluate_plant_gid(
    spec: SpecModel,
    corner: RegulatingCorner,
    freqs_hz: np.ndarray,
) -> dict[str, Any]:
    s = 1j * (2 * math.pi) * freqs_hz
    l_h = corner.l_out_h
    c_f = corner.c_out_f
    r_l = corner.load_ohm
    r_c = corner.r_c_ohm
    r_eq = corner.r_eq_ohm
    num = (corner.vin_v + corner.vf_v) * (1.0 + s * c_f * (r_l + r_c))
    den = (
        (s * s) * l_h * c_f * (r_l + r_c)
        + s * (l_h + r_eq * c_f * (r_l + r_c) + r_l * c_f * r_c)
        + (r_l + r_eq)
    )
    gid = num / den
    mag_db, phase_deg = bode_from_complex(freqs_hz, gid)
    return {
        "frequencies_hz": [float(f) for f in freqs_hz],
        "magnitude_db": [float(m) for m in mag_db],
        "phase_deg": [float(p) for p in phase_deg],
    }


def loop_design_equations(
    spec: SpecModel,
    corner: RegulatingCorner,
    kp: float,
    ki: float,
    margins: dict[str, float | None],
) -> list[dict[str, Any]]:
    ts = 1.0 / spec.control.control_hz
    t_d = spec.control.delay_samples * ts
    fc = margins.get("fc_hz") or spec.control.control_hz / 20
    phase_loss_deg = fc * t_d * 360
    pi_zero_hz = ki / (2 * math.pi * kp)
    return [
        {
            "symbol": "r_eq",
            "label": "Equivalent power-stage series resistance",
            "latex": r"r_{eq}(T) = R_{DCR}(T) + R_{sh} + D\,R_{ds(on)}(T) + (1-D)R_D(T)",
            "value": corner.r_eq_ohm,
            "unit": "Ohm",
        },
        {
            "symbol": "G_id",
            "label": "Control-to-inductor-current plant",
            "latex": r"G_{id}(s) = \frac{(V_{in}+V_F)\bigl(1+sC(R+r_C)\bigr)}{s^2LC(R+r_C)+s\bigl[L+r_{eq}C(R+r_C)+RCr_C\bigr]+(R+r_{eq})}",
            "value": (corner.vin_v + corner.vf_v) / (corner.load_ohm + corner.r_eq_ohm),
            "unit": "A/duty",
        },
        {
            "symbol": "H_aa",
            "label": "Shunt sensing + anti-alias filter",
            "latex": r"H_{aa}(s) = \frac{1}{1 + s/\omega_{aa}},\quad f_{aa} = \frac{\omega_{aa}}{2\pi}",
            "value": spec.control.anti_alias_hz,
            "unit": "Hz",
        },
        {
            "symbol": "phi_delay",
            "label": "ZOH + computation delay phase loss at fc",
            "latex": r"\phi_{delay}(f_c) = 360^\circ\,f_c\,T_d,\quad T_d = 1.5\,T_s",
            "value": phase_loss_deg,
            "unit": "deg",
        },
        {
            "symbol": "V_pred",
            "label": "Predictive loss-compensated voltage feedforward",
            "latex": r"v_{pred}[k] = v_o[k] + k_{dv}(v_o[k]-v_o[k-1]),\quad ff = \frac{v_{pred}+(1-\hat{d})V_F+I_{ref}r_{eq}}{V_{in}}",
            "value": spec.control.tuning.vout_ff_lead,
            "unit": "-",
        },
        {
            "symbol": "G_iu",
            "label": "Predictive-FF decoupled plant seen by PI",
            "latex": r"G_{iu}(j\omega) = \frac{V_{nom}}{j\omega L + r_{eq}(T) + Z_o(j\omega)\bigl(1-H_{ff}(z)e^{-j\omega T_d}\bigr)}",
            "value": spec.input.nom_v / max(corner.r_eq_ohm, spec.power_stage.r_shunt_ohm),
            "unit": "A/u",
        },
        {
            "symbol": "C_z",
            "label": "Digital backward-Euler PI controller",
            "latex": r"C(z) = K_p + K_i T_s \frac{z}{z-1},\quad f_z = \frac{K_i}{2\pi K_p}",
            "value": pi_zero_hz,
            "unit": "Hz",
        },
        {
            "symbol": "L_z",
            "label": "Open-loop transfer gain crossover",
            "latex": r"L(j\omega) = C(e^{j\omega T_s})\,e^{-j\omega T_d}\,H_{aa}(j\omega)\,G_{iu}(j\omega)",
            "value": float(margins.get("fc_hz") or 0.0),
            "unit": "Hz",
        },
        {
            "symbol": "PM",
            "label": "Phase margin at crossover",
            "latex": r"\text{PM} = 180^\circ + \angle L(j 2\pi f_c)",
            "value": float(margins.get("pm_deg") or 0.0),
            "unit": "deg",
        },
        {
            "symbol": "GM",
            "label": "Gain margin below Nyquist",
            "latex": r"\text{GM} = -20\log_{10}\bigl|L(j 2\pi f_{180})\bigr|",
            "value": float(margins.get("gm_db") or 0.0),
            "unit": "dB",
        },
    ]


def quantisation_audit(spec: SpecModel, corners: list[RegulatingCorner]) -> dict[str, Any]:
    adc_lsb_a = spec.control.adc_current_fs_a / ((1 << spec.control.adc_bits) - 1)
    dpwm_lsb = 1.0 / ((1 << spec.control.dpwm_bits) - 1)
    rows: list[dict[str, Any]] = []
    worst_pct = 0.0
    one_percent_factor = 100
    for c in corners:
        z_dc = c.load_ohm + c.r_eq_ohm
        delta_i = (c.vin_v * dpwm_lsb) / z_dc
        pct = one_percent_factor * delta_i / c.iref_a
        worst_pct = max(worst_pct, pct)
        rows.append({
            "corner_id": c.id,
            "vin_v": c.vin_v,
            "iref_a": c.iref_a,
            "delta_i_dpwm_a": delta_i,
            "pct_of_iref": pct,
            "passed": pct <= 1.0,
        })
    return {
        "adc_lsb_a": adc_lsb_a,
        "dpwm_lsb": dpwm_lsb,
        "worst_pct_of_iref": worst_pct,
        "passed": worst_pct <= 1.0,
        "rows": rows,
    }


def tune_pi_grid(
    spec: SpecModel,
    corners: list[RegulatingCorner],
    reaction_eval_fn: Callable[[float, float], dict[str, Any]],
) -> dict[str, Any]:
    ld = spec.control.loop_design
    freqs = log_freq_grid(ld.f_min_hz, ld.f_max_hz, ld.num_points)
    ts = 1.0 / spec.control.control_hz
    jw = 1j * (2 * math.pi) * freqs
    z = np.exp(jw * ts)
    t_ff = spec.control.delay_samples * ts
    k_dv = spec.control.tuning.vout_ff_lead
    ff_tf = (1.0 + k_dv * (1.0 - 1.0 / z)) * np.exp(-jw * t_ff)
    w_aa = 2 * math.pi * spec.control.anti_alias_hz
    h_aa = 1.0 / (1.0 + jw / w_aa)
    delay_term = np.exp(-jw * t_ff)

    plant_tfs: list[tuple[str, np.ndarray]] = []
    for c in corners:
        z_cap = c.r_c_ohm + 1.0 / (jw * c.c_out_f)
        z_o = 1.0 / (1.0 / c.load_ohm + 1.0 / z_cap)
        g_iu = spec.input.nom_v / (jw * c.l_out_h + c.r_eq_ohm + z_o * (1.0 - ff_tf))
        plant_tfs.append((c.id, delay_term * h_aa * g_iu))

    kp_grid = np.logspace(math.log10(ld.kp_min), math.log10(ld.kp_max), ld.grid_points)
    ki_grid = np.logspace(math.log10(ld.ki_min), math.log10(ld.ki_max), ld.grid_points)

    margin_feasible: list[dict[str, Any]] = []
    best_infeasible: dict[str, Any] | None = None

    for kp_val in kp_grid:
        kp = float(kp_val)
        for ki_val in ki_grid:
            ki = float(ki_val)
            ctrl_z = pi_z(kp, ki, ts, z)
            min_pm: float | None = None
            min_gm: float | None = None
            min_fc: float | None = None
            binding_corner = ""
            all_margins_ok = True

            for cid, ptf in plant_tfs:
                mag_db, phase_deg = bode_from_complex(freqs, ctrl_z * ptf)
                m = compute_margins(freqs, mag_db, phase_deg)
                pm = m["pm_deg"]
                gm = m["gm_db"]
                fc = m["fc_hz"]
                if pm is None or gm is None or fc is None:
                    all_margins_ok = False
                    break
                if min_pm is None or pm < min_pm:
                    min_pm = pm
                if min_gm is None or gm < min_gm:
                    min_gm = gm
                    binding_corner = cid
                if min_fc is None or fc < min_fc:
                    min_fc = fc
                if pm < spec.targets.min_pm_deg or gm < spec.targets.min_gm_db:
                    all_margins_ok = False

            if min_pm is not None and min_gm is not None and min_fc is not None:
                score = min(min_pm - spec.targets.min_pm_deg, min_gm - spec.targets.min_gm_db)
                cand = {
                    "kp": kp,
                    "ki": ki,
                    "min_pm_deg": min_pm,
                    "min_gm_db": min_gm,
                    "min_fc_hz": min_fc,
                    "binding_corner": binding_corner,
                    "score": score,
                }
                if all_margins_ok:
                    margin_feasible.append(cand)
                elif best_infeasible is None or score > best_infeasible["score"]:
                    best_infeasible = cand

    if not margin_feasible:
        return {
            "ok": False,
            "reason": "no (Kp, Ki) satisfied PM >= 45 deg and GM >= 12 dB at all regulating corners",
            "best_candidate": best_infeasible,
            "feasible_count": 0,
        }

    top_each = 8
    by_fc = sorted(margin_feasible, key=lambda item: item["min_fc_hz"], reverse=True)[:top_each]
    by_bal = sorted(
        margin_feasible,
        key=lambda item: item["min_fc_hz"] * (item["min_pm_deg"] / spec.targets.min_pm_deg),
        reverse=True,
    )[:top_each]
    seen: set[tuple[float, float]] = set()
    shortlist: list[dict[str, Any]] = []
    for cand in by_fc + by_bal:
        key = (cand["kp"], cand["ki"])
        if key not in seen:
            seen.add(key)
            shortlist.append(cand)

    best_pass: dict[str, Any] | None = None
    best_react_fail: dict[str, Any] | None = None

    for cand in shortlist:
        rx = reaction_eval_fn(cand["kp"], cand["ki"])
        worst_rx = float(rx["worst_reaction_s"])
        full = {
            **cand,
            "worst_reaction_s": worst_rx,
            "reaction_binding": rx["binding_case"],
            "reaction_ok": bool(rx["passed"]),
            "reaction_cases": rx["cases"],
        }
        if rx["passed"]:
            if best_pass is None or (
                worst_rx < best_pass["worst_reaction_s"]
                or (worst_rx == best_pass["worst_reaction_s"] and cand["min_pm_deg"] > best_pass["min_pm_deg"])
            ):
                best_pass = full
        elif best_react_fail is None or worst_rx < best_react_fail["worst_reaction_s"]:
            best_react_fail = full

    if best_pass is not None:
        return {
            "ok": True,
            "feasible_count": len(margin_feasible),
            "shortlisted": len(shortlist),
            "winner": best_pass,
        }

    return {
        "ok": False,
        "reason": "margin-feasible candidates exceeded 1 ms reaction time limit",
        "feasible_count": len(margin_feasible),
        "shortlisted": len(shortlist),
        "best_candidate": best_react_fail,
    }


def _interp(val_low: float, val_high: float, temp_c: float, t_low: float, t_high: float) -> float:
    if t_high <= t_low:
        return val_low
    frac = (temp_c - t_low) / (t_high - t_low)
    return val_low + frac * (val_high - val_low)
