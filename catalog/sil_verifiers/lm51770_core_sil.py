from __future__ import annotations

import ast
import ctypes
from pathlib import Path
from typing import Any

from powersim.datasheets.loader import DatasheetPackage, load_datasheet
from powersim.datasheets.query import find_specs, get_equation, get_table
from powersim.schema.models import ProjectBundle
from powersim.sil.compiler import check_result, compile_sil_dll


class Lm51770ConfigStruct(ctypes.Structure):
    _fields_ = [
        ("v_ref_v", ctypes.c_double),
        ("gm_ea_s", ctypes.c_double),
        ("i_ea_max_a", ctypes.c_double),
        ("v_comp_lo_v", ctypes.c_double),
        ("v_comp_hi_v", ctypes.c_double),
        ("v_comp_cl0_v", ctypes.c_double),
        ("a_cs_v_per_v", ctypes.c_double),
        ("v_cs_lim_v", ctypes.c_double),
        ("gm_ilim_s", ctypes.c_double),
        ("gm_imon_s", ctypes.c_double),
        ("i_ilim_max_a", ctypes.c_double),
        ("dv_isns_lim_v", ctypes.c_double),
        ("v_en_rise_v", ctypes.c_double),
        ("v_en_fall_v", ctypes.c_double),
        ("v_uvlo_rise_v", ctypes.c_double),
        ("v_uvlo_fall_v", ctypes.c_double),
        ("i_uvlo_hyst_a", ctypes.c_double),
        ("td_uvlo_s", ctypes.c_double),
        ("v_vdet_rise_v", ctypes.c_double),
        ("v_vdet_fall_v", ctypes.c_double),
        ("v_vcc_nom_v", ctypes.c_double),
        ("v_vcc_uvlo_rise_v", ctypes.c_double),
        ("v_vcc_uvlo_fall_v", ctypes.c_double),
        ("i_ss_charge_a", ctypes.c_double),
        ("v_ss_clamp_v", ctypes.c_double),
        ("v_rt_reg_v", ctypes.c_double),
        ("rt_gain_ohm_per_s", ctypes.c_double),
        ("rt_offset_s", ctypes.c_double),
        ("slope_gain_v_per_as", ctypes.c_double),
        ("drss_span_frac", ctypes.c_double),
        ("drss_lf_amp_frac", ctypes.c_double),
        ("drss_hf_amp_frac", ctypes.c_double),
        ("drss_fmod_hz", ctypes.c_double),
        ("v_dtrk_hi_v", ctypes.c_double),
        ("v_dtrk_lo_v", ctypes.c_double),
        ("fc_dtrk_lpf_hz", ctypes.c_double),
        ("dtrk_timeout_s", ctypes.c_double),
        ("ovp1_rise_frac", ctypes.c_double),
        ("ovp1_fall_frac", ctypes.c_double),
        ("td_ovp1_s", ctypes.c_double),
        ("v_ovp2_rise_v", ctypes.c_double),
        ("v_ovp2_fall_v", ctypes.c_double),
        ("pg_rise_frac", ctypes.c_double),
        ("pg_fall_frac", ctypes.c_double),
        ("v_mode_hi_v", ctypes.c_double),
        ("v_mode_lo_v", ctypes.c_double),
        ("v_ifb_sel_v", ctypes.c_double),
        ("r_clamp_ohm", ctypes.c_double),
        ("ea_rolloff_v", ctypes.c_double),
        ("l_est_h", ctypes.c_double),
        ("r_cs_est_ohm", ctypes.c_double),
        ("f_sw_default_hz", ctypes.c_double),
        ("r_slope_default_ohm", ctypes.c_double),
        ("r_cfg_default_ohm", ctypes.c_double),
        ("dtrk_init_lpf_v", ctypes.c_double),
        ("cfg_default_index", ctypes.c_int),
        ("init_steady_state", ctypes.c_int),
        ("sync_init_low", ctypes.c_int),
    ]


class Lm51770InputsStruct(ctypes.Structure):
    _fields_ = [
        ("v_vin", ctypes.c_double),
        ("v_bias", ctypes.c_double),
        ("v_vout", ctypes.c_double),
        ("v_vcc", ctypes.c_double),
        ("v_en_uvlo", ctypes.c_double),
        ("v_fb", ctypes.c_double),
        ("v_comp", ctypes.c_double),
        ("v_ss_atrk", ctypes.c_double),
        ("v_dtrk", ctypes.c_double),
        ("v_mode", ctypes.c_double),
        ("v_sync", ctypes.c_double),
        ("v_cs_diff", ctypes.c_double),
        ("v_isns_diff", ctypes.c_double),
        ("v_imon", ctypes.c_double),
        ("i_rt", ctypes.c_double),
        ("i_slope", ctypes.c_double),
        ("i_cfg", ctypes.c_double),
    ]


class Lm51770OutputsStruct(ctypes.Structure):
    _fields_ = [
        ("v_ho1", ctypes.c_double),
        ("v_lo1", ctypes.c_double),
        ("v_lo2", ctypes.c_double),
        ("v_ho2", ctypes.c_double),
        ("v_ho1_ll", ctypes.c_double),
        ("v_ho2_ll", ctypes.c_double),
        ("i_comp", ctypes.c_double),
        ("i_imon", ctypes.c_double),
        ("i_ss", ctypes.c_double),
        ("i_uvlo_hyst", ctypes.c_double),
        ("v_vcc_cmd", ctypes.c_double),
        ("nflt_pull_low", ctypes.c_double),
        ("regime_id", ctypes.c_double),
        ("state_id", ctypes.c_double),
        ("f_sw_hz", ctypes.c_double),
        ("fault_mask", ctypes.c_double),
        ("v_ref_eff", ctypes.c_double),
        ("v_comp_eff", ctypes.c_double),
        ("v_ipeak_clamp_lo", ctypes.c_double),
        ("ss_discharge", ctypes.c_double),
    ]


class Lm51770StateStruct(ctypes.Structure):
    _fields_ = [
        ("initialized", ctypes.c_int),
        ("active", ctypes.c_int),
        ("en_on", ctypes.c_int),
        ("uvlo_ok", ctypes.c_int),
        ("vdet_ok", ctypes.c_int),
        ("vcc_ok", ctypes.c_int),
        ("uvlo_fall_pending", ctypes.c_int),
        ("vdet_fall_pending", ctypes.c_int),
        ("cfg_latched", ctypes.c_int),
        ("cfg_index", ctypes.c_int),
        ("drss_en", ctypes.c_int),
        ("hiccup_en", ctypes.c_int),
        ("cl_en", ctypes.c_int),
        ("psm15", ctypes.c_int),
        ("neg_ilim_polarity", ctypes.c_int),
        ("internal_fb", ctypes.c_int),
        ("regime", ctypes.c_int),
        ("state", ctypes.c_int),
        ("trans_cnt", ctypes.c_int),
        ("tripped", ctypes.c_int),
        ("ocp_cycle", ctypes.c_int),
        ("ocp_now", ctypes.c_int),
        ("ss_done", ctypes.c_int),
        ("ss_bypass", ctypes.c_int),
        ("ovp1", ctypes.c_int),
        ("ovp1_pending", ctypes.c_int),
        ("ovp2", ctypes.c_int),
        ("pg_ok", ctypes.c_int),
        ("dtrk_prev_high", ctypes.c_int),
        ("dtrk_edge_count", ctypes.c_int),
        ("dtrk_active", ctypes.c_int),
        ("hiccup_off", ctypes.c_int),
        ("lfsr", ctypes.c_uint),
        ("psm_mode", ctypes.c_int),
        ("t_clk", ctypes.c_double),
        ("t_sw_cur", ctypes.c_double),
        ("t_sw_nom", ctypes.c_double),
        ("t_state_enter", ctypes.c_double),
        ("t_state1_dur", ctypes.c_double),
        ("t_state3_dur", ctypes.c_double),
        ("t_on_min", ctypes.c_double),
        ("t_off_min", ctypes.c_double),
        ("slope_k", ctypes.c_double),
        ("drss_df", ctypes.c_double),
        ("prev_time", ctypes.c_double),
        ("prev_vcs", ctypes.c_double),
        ("learned_dvcs_dt", ctypes.c_double),
        ("next_ev_time", ctypes.c_double),
        ("dtrk_last_edge_t", ctypes.c_double),
        ("dtrk_lpf_v", ctypes.c_double),
        ("t_uvlo_fall_start", ctypes.c_double),
        ("t_vdet_fall_start", ctypes.c_double),
        ("t_ovp1_start", ctypes.c_double),
        ("ocp_accum_s", ctypes.c_double),
        ("t_hiccup_end", ctypes.c_double),
        ("v_ref_eff", ctypes.c_double),
    ]


_LM_SHIM_SOURCE = """#include "lm51770_core.h"

__declspec(dllexport) void lm51770_c_init(Lm51770State* st, const Lm51770Config* cfg) {
    lm51770_init(st, cfg);
}

__declspec(dllexport) int lm51770_c_decode_cfg_r2d(double r_cfg_ohm) {
    return lm51770_decode_cfg_r2d(r_cfg_ohm);
}

__declspec(dllexport) int lm51770_c_step(const Lm51770Config* cfg, Lm51770State* st, const Lm51770Inputs* in_vals, double time_s, double dt_hint_s, Lm51770Outputs* out_vals) {
    return lm51770_step(cfg, st, in_vals, time_s, dt_hint_s, out_vals);
}

__declspec(dllexport) double lm51770_c_next_event_time(const Lm51770State* st, double time_s) {
    return lm51770_next_event_time(st, time_s);
}

__declspec(dllexport) void lm51770_c_sizes(int* sz_cfg, int* sz_in, int* sz_out, int* sz_st) {
    *sz_cfg = (int)sizeof(Lm51770Config);
    *sz_in = (int)sizeof(Lm51770Inputs);
    *sz_out = (int)sizeof(Lm51770Outputs);
    *sz_st = (int)sizeof(Lm51770State);
}
"""

_FAULT_UVLO = 1
_FAULT_VDET = 2
_FAULT_OVP1 = 4
_FAULT_OVP2 = 8
_FAULT_OCP = 16
_FAULT_PG_BAD = 32


def _eval_expr_ast(node: ast.AST, env: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_expr_ast(node.body, env)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        return float(env[node.id])
    if isinstance(node, ast.UnaryOp):
        val = _eval_expr_ast(node.operand, env)
        if isinstance(node.op, ast.USub):
            return -val
        if isinstance(node.op, ast.UAdd):
            return val
    if isinstance(node, ast.BinOp):
        left = _eval_expr_ast(node.left, env)
        right = _eval_expr_ast(node.right, env)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            return left ** right
    raise ValueError("unsupported datasheet equation expression")


def _eval_ds_equation(ds: DatasheetPackage, eq_id: str, env: dict[str, float]) -> float:
    eq = get_equation(ds, eq_id)
    if eq is None or not eq.python_expr:
        raise KeyError("missing datasheet equation: " + eq_id)
    return _eval_expr_ast(ast.parse(eq.python_expr, mode="eval"), env)


def _unit_scale(unit: str | None) -> float:
    if not unit:
        return 1.0
    u = unit.strip()
    if u in ("V", "A", "Hz", "s", "Ohm", "Ω", "S"):
        return 1.0
    if u in ("mV", "mA", "mS", "ms", "mOhm", "mΩ"):
        return float(10 ** -3)
    if u in ("uV", "µV", "uA", "µA", "uS", "µS", "us", "µs"):
        return float(10 ** -6)
    if u in ("nV", "nA", "ns", "nF"):
        return float(10 ** -9)
    if u in ("kHz", "kOhm", "kΩ"):
        return float(10 ** 3)
    if u in ("MHz", "MOhm", "MΩ"):
        return float(10 ** 6)
    if u == "%":
        return 1 / 100
    return 1.0


def _spec_si(
    ds: DatasheetPackage,
    query: str | None = None,
    symbol: str | None = None,
    field: str = "typ",
) -> float:
    rows = find_specs(ds, query=query, category="electrical_characteristics", symbol=symbol)
    for row in rows:
        raw = row.get(field)
        if isinstance(raw, (int, float)):
            return float(raw) * _unit_scale(row.get("unit"))
    raise KeyError(f"missing electrical spec: query={query} symbol={symbol} field={field}")


def _repo_root_from_bundle(bundle: ProjectBundle) -> Path:
    candidate = bundle.root.parent.parent
    if (candidate / "datasheets").is_dir():
        return candidate
    return Path(__file__).resolve().parents[2]


def _build_lm51770_config(
    bundle: ProjectBundle,
    ds: DatasheetPackage,
    init_steady_state: int = 1,
    sync_init_low: int = 0,
    dtrk_init_lpf_v: float | None = None,
) -> Lm51770ConfigStruct:
    spec = bundle.spec
    x = spec.control.extra
    px = spec.plant.extra
    fm = ds.functional_modes
    prot = fm["protections"]["thresholds"]
    cl_fm = fm["control_loop_and_slope_comp"]["thresholds"]
    bd_fm = fm["bidirectional_control"]["thresholds"]
    op_fm = fm["operating_modes"]["thresholds"]

    v_ref_v = float(cl_fm["vref_v"]["typ"])
    v_comp_lo_v = float(bd_fm["comp_lower_clamp_v"])
    v_comp_hi_v = float(bd_fm["comp_upper_clamp_v"])
    v_comp_cl0_v = float(bd_fm["comp_zero_current_midpoint_v"])
    a_cs_v_per_v = float(cl_fm["a_cs_v_per_v"])
    v_cs_lim_v = float(bd_fm["peak_cs_pos_limit_lm51770_mv"]) * (1 / 1000)

    f1 = float(100_000)
    f2 = float(200_000)
    r1 = _eval_ds_equation(ds, "eq_2", {"f_sw": f1})
    r2 = _eval_ds_equation(ds, "eq_2", {"f_sw": f2})
    rt_gain_ohm_per_s = (r1 - r2) / (1.0 / f1 - 1.0 / f2)
    rt_offset_s = (1.0 / f1) - r1 / rt_gain_ohm_per_s
    slope_gain_v_per_as = _eval_ds_equation(ds, "eq_12", {"L": 1.0, "R_CS": 1.0})

    drss_span_frac = _spec_si(ds, query="modulation range upper limit", field="typ")
    dtrk_freq_hz = float(x["dtrk_pwm_frequency_hz"])
    dtrk_timeout_s = 3 / dtrk_freq_hz
    r_cfg_ohm = float(x["r_cfg_ohm"])
    dtrk_init = v_ref_v if dtrk_init_lpf_v is None else float(dtrk_init_lpf_v)

    return Lm51770ConfigStruct(
        v_ref_v=v_ref_v,
        gm_ea_s=_spec_si(ds, symbol="gm(ea)", field="typ"),
        i_ea_max_a=_spec_si(ds, query="COMP sourcing current", field="typ"),
        v_comp_lo_v=v_comp_lo_v,
        v_comp_hi_v=v_comp_hi_v,
        v_comp_cl0_v=v_comp_cl0_v,
        a_cs_v_per_v=a_cs_v_per_v,
        v_cs_lim_v=v_cs_lim_v,
        gm_ilim_s=_spec_si(ds, symbol="gm(ILIM)", field="typ"),
        gm_imon_s=_spec_si(ds, symbol="gm(IMON)", field="typ"),
        i_ilim_max_a=_spec_si(ds, query="COMP sourcing current", field="typ"),
        dv_isns_lim_v=_spec_si(ds, query="Current sense offset and threshold voltage", field="typ"),
        v_en_rise_v=float(prot["en_rising_v"]),
        v_en_fall_v=float(prot["en_falling_v"]),
        v_uvlo_rise_v=float(prot["uvlo_rising_v"]),
        v_uvlo_fall_v=float(prot["uvlo_falling_v"]),
        i_uvlo_hyst_a=_spec_si(ds, symbol="IUVLO", field="typ"),
        td_uvlo_s=float(prot["uvlo_delay_us"]) * float(10 ** -6),
        v_vdet_rise_v=float(prot["vdet_rising_v"]),
        v_vdet_fall_v=float(prot["vdet_falling_v"]),
        v_vcc_nom_v=float(fm["gate_drivers_and_dead_time"]["thresholds"]["vcc_drive_v"]["typ"]),
        v_vcc_uvlo_rise_v=float(prot["vcc_uvlo_rising_v"]),
        v_vcc_uvlo_fall_v=float(prot["vcc_uvlo_falling_v"]),
        i_ss_charge_a=_spec_si(ds, symbol="I(SS)", field="typ"),
        v_ss_clamp_v=_spec_si(ds, symbol="V(SS,clamp)", field="typ"),
        v_rt_reg_v=_spec_si(ds, symbol="V(RT)", field="typ"),
        rt_gain_ohm_per_s=rt_gain_ohm_per_s,
        rt_offset_s=rt_offset_s,
        slope_gain_v_per_as=slope_gain_v_per_as,
        drss_span_frac=drss_span_frac,
        drss_lf_amp_frac=float(x["drss_lf_amp_frac"]),
        drss_hf_amp_frac=float(x["drss_hf_amp_frac"]),
        drss_fmod_hz=float(x["drss_fmod_hz"]),
        v_dtrk_hi_v=_spec_si(ds, symbol="VT+(DTRK)", field="max"),
        v_dtrk_lo_v=_spec_si(ds, symbol="VT-(DTRK)", field="min"),
        fc_dtrk_lpf_hz=_spec_si(ds, symbol="fc(LPF)", field="typ"),
        dtrk_timeout_s=dtrk_timeout_s,
        ovp1_rise_frac=float(prot["ovp1_rising_pct"]) * (1 / 100),
        ovp1_fall_frac=float(prot["ovp1_falling_pct"]) * (1 / 100),
        td_ovp1_s=float(prot["ovp1_deglitch_us"]) * float(10 ** -6),
        v_ovp2_rise_v=float(prot["ovp2_vout_v"]["typ"]),
        v_ovp2_fall_v=float(prot["ovp2_vout_v"]["min"]),
        pg_rise_frac=float(fm["soft_start_and_pgood"]["thresholds"]["pg_rising_pct_vref"]) * (1 / 100),
        pg_fall_frac=float(fm["soft_start_and_pgood"]["thresholds"]["pg_falling_pct_vref"]) * (1 / 100),
        v_mode_hi_v=float(op_fm["mode_high_v"]),
        v_mode_lo_v=float(op_fm["mode_low_v"]),
        v_ifb_sel_v=float(cl_fm["internal_fb_select_v"]["typ"]),
        r_clamp_ohm=float(x["ic_r_clamp_ohm"]),
        ea_rolloff_v=float(x["ic_ea_rolloff_v"]),
        l_est_h=float(spec.plant.inductance_h),
        r_cs_est_ohm=float(px["r_cs_ohm"]),
        f_sw_default_hz=float(spec.electrical.switching_frequency_hz),
        r_slope_default_ohm=float(x["r_slope_ohm"]),
        r_cfg_default_ohm=r_cfg_ohm,
        dtrk_init_lpf_v=dtrk_init,
        cfg_default_index=5,
        init_steady_state=int(init_steady_state),
        sync_init_low=int(sync_init_low),
    )


def _load_lm_library(dll_path: Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(dll_path))
    lib.lm51770_c_init.argtypes = [
        ctypes.POINTER(Lm51770StateStruct),
        ctypes.POINTER(Lm51770ConfigStruct),
    ]
    lib.lm51770_c_init.restype = None
    lib.lm51770_c_decode_cfg_r2d.argtypes = [ctypes.c_double]
    lib.lm51770_c_decode_cfg_r2d.restype = ctypes.c_int
    lib.lm51770_c_step.argtypes = [
        ctypes.POINTER(Lm51770ConfigStruct),
        ctypes.POINTER(Lm51770StateStruct),
        ctypes.POINTER(Lm51770InputsStruct),
        ctypes.c_double,
        ctypes.c_double,
        ctypes.POINTER(Lm51770OutputsStruct),
    ]
    lib.lm51770_c_step.restype = ctypes.c_int
    lib.lm51770_c_next_event_time.argtypes = [
        ctypes.POINTER(Lm51770StateStruct),
        ctypes.c_double,
    ]
    lib.lm51770_c_next_event_time.restype = ctypes.c_double
    lib.lm51770_c_sizes.argtypes = [
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_int),
    ]
    lib.lm51770_c_sizes.restype = None
    return lib


class _LmSession:
    def __init__(self, lib: ctypes.CDLL, cfg: Lm51770ConfigStruct) -> None:
        self.lib = lib
        self.cfg = cfg
        self.st = Lm51770StateStruct()
        self.inp = Lm51770InputsStruct()
        self.out = Lm51770OutputsStruct()
        self.lib.lm51770_c_init(ctypes.byref(self.st), ctypes.byref(self.cfg))

    def step(self, time_s: float, dt_hint_s: float = 0.0) -> int:
        return int(
            self.lib.lm51770_c_step(
                ctypes.byref(self.cfg),
                ctypes.byref(self.st),
                ctypes.byref(self.inp),
                ctypes.c_double(time_s),
                ctypes.c_double(dt_hint_s),
                ctypes.byref(self.out),
            )
        )

    def next_event(self, time_s: float) -> float:
        return float(self.lib.lm51770_c_next_event_time(ctypes.byref(self.st), ctypes.c_double(time_s)))


def _default_lm_inputs(
    bundle: ProjectBundle,
    cfg: Lm51770ConfigStruct,
    r_cfg_ohm: float | None = None,
) -> Lm51770InputsStruct:
    x = bundle.spec.control.extra
    v_nom = float(bundle.spec.electrical.dc_bus.nominal_voltage_v)
    r_rt = float(x["r_rt_ohm"])
    r_slope = float(x["r_slope_ohm"])
    r_cfg = float(x["r_cfg_ohm"]) if r_cfg_ohm is None else float(r_cfg_ohm)
    return Lm51770InputsStruct(
        v_vin=v_nom,
        v_bias=v_nom,
        v_vout=v_nom,
        v_vcc=float(cfg.v_vcc_nom_v),
        v_en_uvlo=2.0,
        v_fb=float(cfg.v_ref_v),
        v_comp=float(cfg.v_comp_cl0_v) + 1 / 5,
        v_ss_atrk=float(cfg.v_ss_clamp_v),
        v_dtrk=float(cfg.v_vcc_nom_v),
        v_mode=float(cfg.v_vcc_nom_v),
        v_sync=float(cfg.v_vcc_nom_v),
        v_cs_diff=0.0,
        v_isns_diff=0.0,
        v_imon=float(cfg.v_comp_cl0_v),
        i_rt=float(cfg.v_rt_reg_v) / r_rt,
        i_slope=1.0 / r_slope,
        i_cfg=(1.0 / r_cfg) if r_cfg > 0.0 else 0.0,
    )


def _check_lm_uvlo_vdet_shutdown(
    lib: ctypes.CDLL,
    bundle: ProjectBundle,
    ds: DatasheetPackage,
) -> dict[str, Any]:
    _ = ds
    cfg = _build_lm51770_config(bundle, ds, init_steady_state=0)
    sess = _LmSession(lib, cfg)
    sess.inp = _default_lm_inputs(bundle, cfg)
    sess.inp.v_en_uvlo = 0.0
    sess.inp.v_vcc = 0.0
    sess.inp.v_ss_atrk = 0.0
    t = 0.0
    sess.step(t)
    off_ok = (
        sess.out.v_vcc_cmd == 0.0
        and sess.out.i_uvlo_hyst == 0.0
        and sess.out.regime_id == 0.0
        and sess.out.v_ho1 == 0.0
        and sess.out.v_lo1 == 0.0
        and sess.out.v_lo2 == 0.0
        and sess.out.v_ho2 == 0.0
        and sess.out.ss_discharge == 1.0
        and (int(round(sess.out.fault_mask)) & _FAULT_UVLO) != 0
    )

    t += 1 / 1_000_000
    sess.inp.v_en_uvlo = (float(cfg.v_en_rise_v) + float(cfg.v_uvlo_rise_v)) * 0.5
    sess.inp.v_vcc = float(cfg.v_vcc_nom_v)
    sess.step(t)
    standby_ok = (
        abs(sess.out.v_vcc_cmd - float(cfg.v_vcc_nom_v)) < 1 / 1000
        and abs(sess.out.i_uvlo_hyst - float(cfg.i_uvlo_hyst_a)) < 1 / 1_000_000_000
        and sess.out.regime_id == 0.0
        and sess.out.ss_discharge == 1.0
    )

    t += 1 / 1_000_000
    sess.inp.v_en_uvlo = 2.0
    sess.inp.v_ss_atrk = float(cfg.v_ss_clamp_v)
    sess.step(t)
    active_ok = (
        sess.out.regime_id > 0.0
        and sess.out.i_uvlo_hyst == 0.0
        and sess.out.ss_discharge == 0.0
        and (sess.out.v_ho1 > 0.0 or sess.out.v_lo1 > 0.0)
    )

    td = float(cfg.td_uvlo_s)
    t += 1 / 1_000_000
    sess.inp.v_en_uvlo = float(cfg.v_uvlo_fall_v) - 1 / 10
    sess.step(t)
    t_mid = t + td * 0.5
    sess.step(t_mid)
    uvlo_deglitch_ok = sess.out.regime_id > 0.0
    t_end = t + td + 1 / 1_000_000
    sess.step(t_end)
    uvlo_trip_ok = (
        sess.out.regime_id == 0.0
        and sess.out.v_ho1 == 0.0
        and sess.out.v_lo1 == 0.0
        and sess.out.v_lo2 == 0.0
        and sess.out.v_ho2 == 0.0
        and sess.out.ss_discharge == 1.0
        and abs(sess.out.i_uvlo_hyst - float(cfg.i_uvlo_hyst_a)) < 1 / 1_000_000_000
        and (int(round(sess.out.fault_mask)) & _FAULT_UVLO) != 0
    )

    t = t_end + 1 / 1_000_000
    sess.inp.v_en_uvlo = 2.0
    sess.step(t)
    re_en_ok = sess.out.regime_id > 0.0

    t += 1 / 1_000_000
    sess.inp.v_vin = float(cfg.v_vdet_fall_v) - 0.5
    sess.step(t)
    sess.step(t + td * 0.5)
    vdet_deglitch_ok = sess.out.regime_id > 0.0
    sess.step(t + td + 1 / 1_000_000)
    vdet_trip_ok = (
        sess.out.regime_id == 0.0
        and sess.out.v_ho1 == 0.0
        and sess.out.v_ho2 == 0.0
        and sess.out.ss_discharge == 1.0
        and (int(round(sess.out.fault_mask)) & _FAULT_VDET) != 0
    )

    ok = all((off_ok, standby_ok, active_ok, uvlo_deglitch_ok, uvlo_trip_ok, re_en_ok, vdet_deglitch_ok, vdet_trip_ok))
    detail = (
        f"off={off_ok},standby={standby_ok},active={active_ok},"
        f"uvlo_td={uvlo_deglitch_ok and uvlo_trip_ok},vdet_td={vdet_deglitch_ok and vdet_trip_ok}"
    )
    return check_result("uvlo_vdet_shutdown", ok, detail)


def _check_lm_cfg_r2d_decode(
    lib: ctypes.CDLL,
    bundle: ProjectBundle,
    ds: DatasheetPackage,
) -> dict[str, Any]:
    table = get_table(ds, "table_8_1")
    if table is None or len(table.rows) != 16:
        return check_result("cfg_r2d_decode", False, "missing 16-row table_8_1 in datasheet")

    all_rows_ok = True
    bad_rows: list[int] = []
    for row in table.rows:
        setting = int(row["R2D_Setting"])
        vals_kohm = [row["R(CFG)_EC_TYP_kOhm"], row["R(CFG)_Table8_1_kOhm"], row["R(CFG)_EC_MAX_kOhm"]]
        if row["R(CFG)_EC_MIN_kOhm"] is not None:
            vals_kohm.append(row["R(CFG)_EC_MIN_kOhm"])
        row_ok = True
        for rk in vals_kohm:
            decoded = int(lib.lm51770_c_decode_cfg_r2d(ctypes.c_double(float(rk) * 1000)))
            if decoded != setting:
                row_ok = False
        drss_exp = 1 if row["DRSS"] == "ENABLED" else 0
        hiccup_exp = 1 if row["SCP_Hiccup_Mode"] == "ENABLED" else 0
        cl_exp = 1 if row["Current_Limit"] == "ENABLED" else 0
        psm15_exp = 1 if row["PSM_Entry_Threshold"] == "15%" else 0
        if (
            (setting & 1) != drss_exp
            or ((setting >> 1) & 1) != hiccup_exp
            or ((setting >> 2) & 1) != cl_exp
            or ((setting >> 3) & 1) != psm15_exp
        ):
            row_ok = False
        if not row_ok:
            all_rows_ok = False
            bad_rows.append(setting)

    cfg = _build_lm51770_config(bundle, ds, init_steady_state=0)
    r_cfg_proj = float(bundle.spec.control.extra["r_cfg_ohm"])
    sess5 = _LmSession(lib, cfg)
    sess5.inp = _default_lm_inputs(bundle, cfg, r_cfg_ohm=r_cfg_proj)
    sess5.step(0.0)
    proj_ok = (
        sess5.st.cfg_index == 5
        and sess5.st.drss_en == 1
        and sess5.st.hiccup_en == 0
        and sess5.st.cl_en == 1
        and sess5.st.psm15 == 0
    )

    r_row4 = float(table.rows[4]["R(CFG)_EC_TYP_kOhm"]) * 1000
    sess4 = _LmSession(lib, cfg)
    sess4.inp = _default_lm_inputs(bundle, cfg, r_cfg_ohm=r_row4)
    sess4.step(0.0)
    row4_ok = (
        sess4.st.cfg_index == 4
        and sess4.st.drss_en == 0
        and sess4.st.cl_en == 1
    )

    ok = all_rows_ok and proj_ok and row4_ok
    detail = f"rows_16={all_rows_ok},bad={bad_rows},r_cfg_{int(round(r_cfg_proj))}=#{sess5.st.cfg_index},row4_drss_off={row4_ok}"
    return check_result("cfg_r2d_decode", ok, detail)


def _check_lm_sync_polarity_latch(
    lib: ctypes.CDLL,
    bundle: ProjectBundle,
    ds: DatasheetPackage,
) -> dict[str, Any]:
    cfg = _build_lm51770_config(bundle, ds, init_steady_state=0)
    dv_over = float(cfg.dv_isns_lim_v) + 1 / 100

    sess_neg = _LmSession(lib, cfg)
    sess_neg.inp = _default_lm_inputs(bundle, cfg)
    sess_neg.inp.v_sync = 0.0
    sess_neg.step(0.0)
    sess_neg.inp.v_sync = float(cfg.v_vcc_nom_v)
    sess_neg.inp.v_isns_diff = -dv_over
    sess_neg.step(1 / 1_000_000)
    neg_over_i = float(sess_neg.out.i_imon)
    neg_clamp_v = float(sess_neg.out.v_ipeak_clamp_lo)
    sess_neg.inp.v_isns_diff = dv_over
    sess_neg.step(2 / 1_000_000)
    neg_under_i = float(sess_neg.out.i_imon)
    neg_ok = (
        sess_neg.st.neg_ilim_polarity == 1
        and neg_over_i > 0.0
        and neg_under_i < 0.0
        and abs(neg_clamp_v - float(sess_neg.inp.v_imon)) < 1 / 1_000_000
    )

    sess_pos = _LmSession(lib, cfg)
    sess_pos.inp = _default_lm_inputs(bundle, cfg)
    sess_pos.inp.v_sync = float(cfg.v_vcc_nom_v)
    sess_pos.step(0.0)
    sess_pos.inp.v_sync = 0.0
    sess_pos.inp.v_isns_diff = dv_over
    sess_pos.step(1 / 1_000_000)
    pos_over_i = float(sess_pos.out.i_imon)
    pos_clamp_v = float(sess_pos.out.v_ipeak_clamp_lo)
    sess_pos.inp.v_isns_diff = -dv_over
    sess_pos.step(2 / 1_000_000)
    pos_under_i = float(sess_pos.out.i_imon)
    pos_ok = (
        sess_pos.st.neg_ilim_polarity == 0
        and pos_over_i > 0.0
        and pos_under_i < 0.0
        and pos_clamp_v == 0.0
    )

    ok = neg_ok and pos_ok
    detail = f"neg_latch={neg_ok}(i+={neg_over_i:.2e},i-={neg_under_i:.2e}),pos_latch={pos_ok}(i+={pos_over_i:.2e},i-={pos_under_i:.2e})"
    return check_result("sync_polarity_latch", ok, detail)


def _advance_plant_cycle(
    sess: _LmSession,
    t_now: float,
    il_a: float,
    l_h: float,
    r_cs: float,
) -> tuple[float, float, list[int]]:
    t_start = sess.st.t_clk
    t_end_target = t_start + float(sess.st.t_sw_cur)
    states_seen: list[int] = [int(round(sess.out.state_id))]
    max_sub = 64
    for _ in range(max_sub):
        ev = sess.next_event(t_now)
        if ev <= t_now:
            t_next = t_end_target
        else:
            t_next = min(ev, t_end_target)
        dt = t_next - t_now
        if dt > 0.0:
            st_id = int(round(sess.out.state_id))
            if st_id == 1:
                v_l = float(sess.inp.v_vin)
            elif st_id == 2:
                v_l = float(sess.inp.v_vin) - float(sess.inp.v_vout)
            elif st_id == 3:
                v_l = -float(sess.inp.v_vout)
            else:
                v_l = 0.0
            il_a += (v_l / l_h) * dt
        t_now = t_next
        sess.inp.v_cs_diff = il_a * r_cs
        sess.step(t_now, dt)
        cur_state = int(round(sess.out.state_id))
        if cur_state != states_seen[-1]:
            states_seen.append(cur_state)
        if sess.st.t_clk > t_start + float(sess.st.t_sw_cur) * 0.5:
            break
    return t_now, il_a, states_seen


def _check_lm_three_state_bb_fsm(
    lib: ctypes.CDLL,
    bundle: ProjectBundle,
    ds: DatasheetPackage,
) -> dict[str, Any]:
    table = get_table(ds, "table_8_1")
    r_cfg_no_drss = float(table.rows[4]["R(CFG)_EC_TYP_kOhm"]) * 1000 if table is not None else float(bundle.spec.control.extra["r_cfg_ohm"])
    cfg = _build_lm51770_config(bundle, ds, init_steady_state=1)
    sess = _LmSession(lib, cfg)
    sess.inp = _default_lm_inputs(bundle, cfg, r_cfg_ohm=r_cfg_no_drss)

    v_min = float(bundle.spec.electrical.battery.min_voltage_v)
    v_nom = float(bundle.spec.electrical.dc_bus.nominal_voltage_v)
    v_max = float(bundle.spec.electrical.battery.max_voltage_v)
    l_h = float(cfg.l_est_h)
    r_cs = float(cfg.r_cs_est_ohm)

    sess.inp.v_vin = v_min
    sess.inp.v_vout = v_nom
    sess.inp.v_comp = float(cfg.v_comp_cl0_v) + 3 / 10
    il_a = float(bundle.spec.electrical.dc_bus.max_discharge_current_a)
    sess.inp.v_cs_diff = il_a * r_cs
    t = 0.0
    sess.step(t)
    boost_init_ok = int(round(sess.out.regime_id)) == 3 and int(round(sess.out.state_id)) == 1
    ll_mirror_ok = sess.out.v_ho1_ll == sess.out.v_ho1 and sess.out.v_ho2_ll == sess.out.v_ho2
    t, il_a, boost_states = _advance_plant_cycle(sess, t, il_a, l_h, r_cs)
    boost_seq_ok = boost_states[:2] == [1, 2]

    sess.inp.v_vin = v_nom
    sess.inp.v_comp = float(cfg.v_comp_cl0_v) + 1 / 20
    il_a = float(bundle.spec.electrical.dc_bus.max_discharge_current_a) * 0.5
    sess.inp.v_cs_diff = il_a * r_cs
    t += 1 / 100_000_000
    sess.step(t)
    regimes_b_to_bb: list[int] = []
    for _ in range(3):
        t, il_a, _ = _advance_plant_cycle(sess, t, il_a, l_h, r_cs)
        regimes_b_to_bb.append(int(round(sess.out.regime_id)))
    debounce_to_bb_ok = regimes_b_to_bb[0] == 3 and regimes_b_to_bb[1] == 3 and regimes_b_to_bb[2] == 2

    sess.inp.v_comp = float(cfg.v_comp_cl0_v) + 1 / 4
    il_a = float(21)
    sess.inp.v_cs_diff = il_a * r_cs
    t += 1 / 100_000_000
    sess.step(t)
    t, il_a, bb_states = _advance_plant_cycle(sess, t, il_a, l_h, r_cs)
    bb_seq_ok = bb_states[:3] == [2, 1, 3]

    sess.inp.v_vin = v_max
    sess.inp.v_comp = float(cfg.v_comp_cl0_v) + 1 / 10
    il_a = float(15)
    sess.inp.v_cs_diff = il_a * r_cs
    t += 1 / 100_000_000
    sess.step(t)
    regimes_bb_to_buck: list[int] = []
    for _ in range(4):
        t, il_a, _ = _advance_plant_cycle(sess, t, il_a, l_h, r_cs)
        regimes_bb_to_buck.append(int(round(sess.out.regime_id)))
    debounce_to_buck_ok = regimes_bb_to_buck[0] == 2 and regimes_bb_to_buck[1] == 2 and regimes_bb_to_buck[2] == 1

    sess.inp.v_comp = float(cfg.v_comp_cl0_v) + 3 / 10
    il_a = float(12)
    sess.inp.v_cs_diff = il_a * r_cs
    t, il_a, buck_states = _advance_plant_cycle(sess, t, il_a, l_h, r_cs)
    buck_seq_ok = buck_states[:2] == [2, 3]

    sess.inp.v_comp = 2.0
    sess.inp.v_cs_diff = float(cfg.v_cs_lim_v)
    t += 1 / 10_000_000
    sess.step(t)
    buck_ocp_ok = (
        abs(sess.out.v_comp_eff - float(cfg.v_comp_hi_v)) < 1 / 1_000_000
        and (int(round(sess.out.fault_mask)) & _FAULT_OCP) != 0
        and int(round(sess.out.state_id)) == 3
    )

    sess_ocp = _LmSession(lib, cfg)
    sess_ocp.inp = _default_lm_inputs(bundle, cfg, r_cfg_ohm=r_cfg_no_drss)
    sess_ocp.inp.v_vin = v_min
    sess_ocp.inp.v_vout = v_nom
    sess_ocp.inp.v_comp = float(cfg.v_comp_cl0_v) + 1 / 10
    sess_ocp.inp.v_cs_diff = float(cfg.v_cs_lim_v) * 0.5
    t_ocp = 0.0
    sess_ocp.step(t_ocp)
    t_ocp += 1 / 1_000_000
    sess_ocp.step(t_ocp)
    in_boost_s2 = int(round(sess_ocp.out.regime_id)) == 3 and int(round(sess_ocp.out.state_id)) == 2
    sess_ocp.inp.v_vin = v_nom
    sess_ocp.inp.v_vout = v_min
    sess_ocp.inp.v_cs_diff = float(cfg.v_cs_lim_v)
    t_ocp += 1 / 10_000_000
    sess_ocp.step(t_ocp)
    s2_ocp_demag = int(round(sess_ocp.out.state_id)) == 3 and (int(round(sess_ocp.out.fault_mask)) & _FAULT_OCP) != 0
    t_ocp = float(sess_ocp.st.t_clk) + float(sess_ocp.st.t_sw_cur)
    sess_ocp.step(t_ocp)
    s2_ocp_drop = int(round(sess_ocp.out.regime_id)) == 2
    ocp_ok = buck_ocp_ok and in_boost_s2 and s2_ocp_demag and s2_ocp_drop

    ok = all((boost_init_ok, ll_mirror_ok, boost_seq_ok, debounce_to_bb_ok, bb_seq_ok, debounce_to_buck_ok, buck_seq_ok, ocp_ok))
    detail = (
        f"boost={boost_states[:2]},to_bb={regimes_b_to_bb[:3]},bb={bb_states[:3]},"
        f"to_buck={regimes_bb_to_buck[:3]},buck={buck_states[:2]},buck_ocp={buck_ocp_ok},s2_ocp={s2_ocp_demag and s2_ocp_drop}"
    )
    return check_result("three_state_bb_fsm", ok, detail)


def _check_lm_dtrk_ss_tracking(
    lib: ctypes.CDLL,
    bundle: ProjectBundle,
    ds: DatasheetPackage,
) -> dict[str, Any]:
    x = bundle.spec.control.extra
    cfg = _build_lm51770_config(bundle, ds, init_steady_state=0)
    sess = _LmSession(lib, cfg)
    sess.inp = _default_lm_inputs(bundle, cfg)
    sess.inp.v_ss_atrk = 0.0
    sess.inp.v_dtrk = 0.0
    t = 0.0
    sess.step(t)
    ss_start_ok = (
        sess.st.ss_done == 0
        and sess.out.v_ref_eff == 0.0
        and abs(sess.out.i_ss - float(cfg.i_ss_charge_a)) < 1 / 1_000_000_000
    )

    sess.inp.v_ss_atrk = float(cfg.v_ss_clamp_v)
    f_dtrk = float(x["dtrk_pwm_frequency_hz"])
    duty = float(x["dtrk_charge_duty"])
    t_per = 1.0 / f_dtrk
    t_hi = duty * t_per
    t_lo = t_per - t_hi
    v_hi = float(cfg.v_vcc_nom_v)

    ref_tail: list[float] = []
    cycles = 120
    for idx in range(cycles):
        sess.inp.v_dtrk = v_hi
        sess.step(t)
        t += t_hi
        sess.inp.v_dtrk = 0.0
        sess.step(t)
        if idx >= cycles - 10:
            ref_tail.append(float(sess.out.v_ref_eff))
        t += t_lo
        if idx >= cycles - 10:
            sess.inp.v_dtrk = 0.0
            sess.step(t)
            ref_tail.append(float(sess.out.v_ref_eff))

    ref_mean = sum(ref_tail) / len(ref_tail)
    dtrk_active_ok = (
        sess.st.ss_done == 1
        and sess.st.dtrk_active == 1
        and abs(ref_mean - duty * float(cfg.v_ref_v)) < 1 / 100
    )

    v_atrk = 0.5 * float(cfg.v_ref_v)
    sess.inp.v_ss_atrk = v_atrk
    sess.inp.v_dtrk = v_hi
    t += t_hi * 0.5
    sess.step(t)
    atrk_min_ok = abs(float(sess.out.v_ref_eff) - v_atrk) < 1 / 1_000_000

    sess.inp.v_ss_atrk = float(cfg.v_ss_clamp_v)
    sess.inp.v_dtrk = v_hi
    t += float(cfg.dtrk_timeout_s) + t_per
    sess.step(t)
    failover_ok = sess.st.dtrk_active == 0 and abs(float(sess.out.v_ref_eff) - float(cfg.v_ref_v)) < 1 / 1_000_000

    ok = ss_start_ok and dtrk_active_ok and atrk_min_ok and failover_ok
    detail = (
        f"ss_start={ss_start_ok},dtrk_mean={ref_mean:.4f}V(target={duty * float(cfg.v_ref_v):.2f}V),"
        f"atrk_min={atrk_min_ok},failover={failover_ok}"
    )
    return check_result("dtrk_ss_tracking", ok, detail)


def _check_lm_ovp1_ovp2_nflt(
    lib: ctypes.CDLL,
    bundle: ProjectBundle,
    ds: DatasheetPackage,
) -> dict[str, Any]:
    cfg = _build_lm51770_config(bundle, ds, init_steady_state=1, dtrk_init_lpf_v=1.0)
    sess = _LmSession(lib, cfg)
    sess.inp = _default_lm_inputs(bundle, cfg)
    t = 0.0
    sess.step(t)
    pg_init_ok = (
        sess.out.nflt_pull_low == 0.0
        and (int(round(sess.out.fault_mask)) & (_FAULT_OVP1 | _FAULT_OVP2 | _FAULT_PG_BAD)) == 0
        and sess.out.state_id > 0.0
    )

    td_ovp1 = float(cfg.td_ovp1_s)
    sess.inp.v_fb = float(cfg.v_ref_v) * (float(cfg.ovp1_rise_frac) + 1 / 20)
    t += 1 / 1_000_000
    sess.step(t)
    t += td_ovp1 * 0.5
    sess.step(t)
    ovp1_deglitch_ok = sess.out.nflt_pull_low == 0.0 and (int(round(sess.out.fault_mask)) & _FAULT_OVP1) == 0

    t += td_ovp1 * 0.5 + 1 / 1_000_000
    sess.step(t)
    ovp1_set_ok = (
        sess.out.nflt_pull_low == 1.0
        and (int(round(sess.out.fault_mask)) & _FAULT_OVP1) != 0
        and sess.out.state_id > 0.0
        and (sess.out.v_ho1 > 0.0 or sess.out.v_lo1 > 0.0)
    )

    t, _, ovp1_states = _advance_plant_cycle(sess, t, float(10), float(cfg.l_est_h), float(cfg.r_cs_est_ohm))
    ovp1_switches_ok = len(ovp1_states) >= 2 and sess.out.nflt_pull_low == 1.0

    sess.inp.v_fb = float(cfg.v_ref_v) * (float(cfg.ovp1_rise_frac) + float(cfg.ovp1_fall_frac)) * 0.5
    t += 1 / 1_000_000
    sess.step(t)
    ovp1_hyst_ok = (int(round(sess.out.fault_mask)) & _FAULT_OVP1) != 0

    sess.inp.v_fb = float(cfg.v_ref_v)
    t += 1 / 1_000_000
    sess.step(t)
    ovp1_clear_ok = (int(round(sess.out.fault_mask)) & _FAULT_OVP1) == 0 and sess.out.nflt_pull_low == 0.0

    sess.inp.v_vout = float(cfg.v_ovp2_rise_v) + 1.0
    t += 1 / 1_000_000
    sess.step(t)
    ovp2_trip_ok = (
        (int(round(sess.out.fault_mask)) & _FAULT_OVP2) != 0
        and sess.out.nflt_pull_low == 1.0
        and sess.out.state_id == 0.0
        and sess.out.v_ho1 == 0.0
        and sess.out.v_lo1 == 0.0
        and sess.out.v_lo2 == 0.0
        and sess.out.v_ho2 == 0.0
        and sess.out.v_ho1_ll == 0.0
        and sess.out.v_ho2_ll == 0.0
    )

    sess.inp.v_vout = (float(cfg.v_ovp2_rise_v) + float(cfg.v_ovp2_fall_v)) * 0.5
    t += 1 / 1_000_000
    sess.step(t)
    ovp2_hyst_ok = (int(round(sess.out.fault_mask)) & _FAULT_OVP2) != 0 and sess.out.state_id == 0.0

    sess.inp.v_vout = float(cfg.v_ovp2_fall_v) - 1.0
    t += 1 / 1_000_000
    sess.step(t)
    ovp2_clear_ok = (
        (int(round(sess.out.fault_mask)) & _FAULT_OVP2) == 0
        and sess.out.nflt_pull_low == 0.0
        and sess.out.state_id > 0.0
    )

    ok = all((pg_init_ok, ovp1_deglitch_ok, ovp1_set_ok, ovp1_switches_ok, ovp1_hyst_ok, ovp1_clear_ok, ovp2_trip_ok, ovp2_hyst_ok, ovp2_clear_ok))
    detail = (
        f"pg={pg_init_ok},ovp1_td={ovp1_deglitch_ok and ovp1_set_ok},ovp1_sw={ovp1_switches_ok},"
        f"ovp1_clr={ovp1_hyst_ok and ovp1_clear_ok},ovp2_tristate={ovp2_trip_ok and ovp2_hyst_ok and ovp2_clear_ok}"
    )
    return check_result("ovp1_ovp2_nflt", ok, detail)


def _check_lm_drss_modulation_and_slope(
    lib: ctypes.CDLL,
    bundle: ProjectBundle,
    ds: DatasheetPackage,
) -> dict[str, Any]:
    cfg = _build_lm51770_config(bundle, ds, init_steady_state=1, dtrk_init_lpf_v=1.0)
    sess = _LmSession(lib, cfg)
    sess.inp = _default_lm_inputs(bundle, cfg)
    sess.inp.v_vin = float(bundle.spec.electrical.battery.min_voltage_v)
    sess.inp.v_vout = float(bundle.spec.electrical.dc_bus.nominal_voltage_v)
    sess.inp.v_comp = float(cfg.v_comp_cl0_v) + 1 / 10
    sess.inp.v_cs_diff = 0.0

    t = 0.0
    sess.step(t)
    t_sw_nom = float(sess.st.t_sw_nom)
    f_nom = 1.0 / t_sw_nom
    span = float(cfg.drss_span_frac)
    lf_amp = float(cfg.drss_lf_amp_frac)
    slope_k = float(sess.st.slope_k)
    v_cmd = 1 / 10
    t_trip_nom = v_cmd / (slope_k * float(sess.inp.v_vout))

    dfs: list[float] = []
    f_vals: list[float] = []
    slope_checks = 0
    slope_hits = 0
    trip_times: list[float] = []
    for _ in range(220):
        t_clk_cur = float(sess.st.t_clk)
        t_sw_cur = float(sess.st.t_sw_cur)
        dfs.append(float(sess.st.drss_df))
        f_vals.append(float(sess.out.f_sw_hz))
        if int(round(sess.out.regime_id)) == 3 and int(round(sess.out.state_id)) == 1:
            t_exp = t_trip_nom * (t_sw_cur / t_sw_nom)
            sess.step(t_clk_cur + t_exp * (1.0 - 1 / 1000))
            before_ok = int(round(sess.out.state_id)) == 1
            sess.step(t_clk_cur + t_exp * (1.0 + 1 / 1000))
            after_ok = int(round(sess.out.state_id)) == 2
            slope_checks += 1
            if before_ok and after_ok:
                slope_hits += 1
                trip_times.append(t_exp)
        t = t_clk_cur + t_sw_cur
        sess.step(t)

    df_min = min(dfs)
    df_max = max(dfs)
    eps = 1 / 1_000_000
    bounded_ok = (
        df_min >= -span - eps
        and df_max <= span + eps
        and min(f_vals) >= f_nom * (1.0 - span) - 1.0
        and max(f_vals) <= f_nom * (1.0 + span) + 1.0
    )
    spread_ok = df_min < -lf_amp * 0.5 and df_max > lf_amp * 0.5
    slope_track_ok = (
        slope_checks >= 200
        and slope_hits == slope_checks
        and (max(trip_times) - min(trip_times)) > t_trip_nom * lf_amp
    )

    table = get_table(ds, "table_8_1")
    r_cfg_off = float(table.rows[4]["R(CFG)_EC_TYP_kOhm"]) * 1000 if table is not None else 0.0
    sess_off = _LmSession(lib, cfg)
    sess_off.inp = _default_lm_inputs(bundle, cfg, r_cfg_ohm=r_cfg_off)
    t_off = 0.0
    sess_off.step(t_off)
    f_off_vals: list[float] = []
    for _ in range(20):
        f_off_vals.append(float(sess_off.out.f_sw_hz))
        t_off = float(sess_off.st.t_clk) + float(sess_off.st.t_sw_cur)
        sess_off.step(t_off)
    drss_off_ok = sess_off.st.drss_en == 0 and (max(f_off_vals) - min(f_off_vals)) < eps

    ok = bounded_ok and spread_ok and slope_track_ok and drss_off_ok
    detail = (
        f"df=[{df_min * 100:.2f}%,{df_max * 100:.2f}%](lim=±{span * 100:.1f}%),"
        f"slope_hits={slope_hits}/{slope_checks},drss_off_flat={drss_off_ok}"
    )
    return check_result("drss_modulation_and_slope", ok, detail)


def _check_lm_float32_vs_float64_parity(lib: ctypes.CDLL, bundle: ProjectBundle, ds: Any) -> dict[str, Any]:
    cfg = _build_lm51770_config(bundle, ds)
    table = get_table(ds, "table_8_1")
    r_cfg_no_drss = float(table.rows[4]["R(CFG)_EC_TYP_kOhm"]) * 1000 if table is not None else 0.0
    s64 = _LmSession(lib, cfg)
    s32 = _LmSession(lib, cfg)
    s64.inp = _default_lm_inputs(bundle, cfg, r_cfg_ohm=r_cfg_no_drss)
    s32.inp = _default_lm_inputs(bundle, cfg, r_cfg_ohm=r_cfg_no_drss)

    v_nom = float(bundle.spec.electrical.dc_bus.nominal_voltage_v)
    v_min = float(bundle.spec.electrical.battery.min_voltage_v)
    v_max = float(bundle.spec.electrical.battery.max_voltage_v)
    dt = 1.0 / float(10000000)

    regimes64: list[int] = []
    regimes32: list[int] = []
    max_comp_delta = 0.0
    t = 0.0
    for step_idx in range(30):
        vin = v_min if step_idx < 10 else (v_nom if step_idx < 20 else v_max)
        vcomp = float(cfg.v_comp_cl0_v) + float(1) / float(10)
        vcs = float(cfg.v_cs_lim_v) * 0.5
        s64.inp.v_vin = vin
        s64.inp.v_vout = v_nom
        s64.inp.v_comp = vcomp
        s64.inp.v_cs_diff = vcs
        s32.inp.v_vin = float(ctypes.c_float(vin).value)
        s32.inp.v_vout = float(ctypes.c_float(v_nom).value)
        s32.inp.v_comp = float(ctypes.c_float(vcomp).value)
        s32.inp.v_cs_diff = float(ctypes.c_float(vcs).value)
        s64.step(t)
        s32.step(float(ctypes.c_float(t).value))
        regimes64.append(int(round(s64.out.regime_id)))
        regimes32.append(int(round(s32.out.regime_id)))
        delta = abs(float(s64.out.v_comp_eff) - float(s32.out.v_comp_eff))
        if delta > max_comp_delta:
            max_comp_delta = delta
        t += dt

    regime_match = regimes64 == regimes32
    max_tol = 1.0 / float(10000)
    ok = regime_match and max_comp_delta <= max_tol
    return check_result(
        "float32_vs_float64_parity",
        ok,
        f"regime_match={regime_match},max_comp_delta={max_comp_delta:.6f}",
        regime_match=regime_match,
        max_comp_delta=max_comp_delta,
    )


def verify_lm51770_core_sil(
    bundle: ProjectBundle,
    scratch_dir: Path,
    compiler: Path,
) -> dict[str, Any]:
    firmware_dir = bundle.root / "firmware"
    cache_dir = Path(scratch_dir) / "sil_cache"
    dll_path, stderr_text = compile_sil_dll(
        firmware_dir,
        "lm51770_core.h",
        "lm51770_core.c",
        _LM_SHIM_SOURCE,
        "lm51770_sil",
        cache_dir,
        compiler,
    )
    if dll_path is None:
        return {
            "ok": False,
            "stage": "compile",
            "compiler": str(compiler),
            "stderr": stderr_text,
            "checks": [],
        }

    lib = _load_lm_library(dll_path)
    sz_cfg = ctypes.c_int(0)
    sz_in = ctypes.c_int(0)
    sz_out = ctypes.c_int(0)
    sz_st = ctypes.c_int(0)
    lib.lm51770_c_sizes(
        ctypes.byref(sz_cfg),
        ctypes.byref(sz_in),
        ctypes.byref(sz_out),
        ctypes.byref(sz_st),
    )
    if (
        sz_cfg.value != ctypes.sizeof(Lm51770ConfigStruct)
        or sz_in.value != ctypes.sizeof(Lm51770InputsStruct)
        or sz_out.value != ctypes.sizeof(Lm51770OutputsStruct)
        or sz_st.value != ctypes.sizeof(Lm51770StateStruct)
    ):
        return {
            "ok": False,
            "stage": "abi_mismatch",
            "compiler": str(compiler),
            "dll": str(dll_path),
            "stderr": (
                f"struct size mismatch: c=({sz_cfg.value},{sz_in.value},{sz_out.value},{sz_st.value}) "
                f"py=({ctypes.sizeof(Lm51770ConfigStruct)},{ctypes.sizeof(Lm51770InputsStruct)},"
                f"{ctypes.sizeof(Lm51770OutputsStruct)},{ctypes.sizeof(Lm51770StateStruct)})"
            ),
            "checks": [],
        }

    ds_id = bundle.spec.datasheet_id or "lm51770"
    ds = load_datasheet(ds_id, _repo_root_from_bundle(bundle))
    checks = [
        _check_lm_uvlo_vdet_shutdown(lib, bundle, ds),
        _check_lm_cfg_r2d_decode(lib, bundle, ds),
        _check_lm_sync_polarity_latch(lib, bundle, ds),
        _check_lm_three_state_bb_fsm(lib, bundle, ds),
        _check_lm_dtrk_ss_tracking(lib, bundle, ds),
        _check_lm_ovp1_ovp2_nflt(lib, bundle, ds),
        _check_lm_drss_modulation_and_slope(lib, bundle, ds),
        _check_lm_float32_vs_float64_parity(lib, bundle, ds),
    ]
    all_passed = all(bool(item["ok"]) for item in checks)
    return {
        "ok": all_passed,
        "target": "lm51770_core",
        "compiler": str(compiler),
        "dll": str(dll_path),
        "checks": checks,
    }
