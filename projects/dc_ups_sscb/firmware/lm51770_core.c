#include "lm51770_core.h"
#include <math.h>
#include <string.h>

#define LM_PI 3.14159265358979323846
#define LM_T_EPS 1e-12
#define LM_EV_EPS 1e-13
#define LM_V_EPS 1e-12
#define LM_PRED_FLOOR_S 1e-11
#define LM_I_EPS 1e-9
#define LM_FSW_MIN_HZ 75e3
#define LM_FSW_MAX_HZ 2.5e6
#define LM_BUCK_BLANK_S 120e-9
#define LM_BB_S1_GUARD_S 40e-9
#define LM_LEARN_MIN_DT_S 5e-10
#define LM_LEARN_MIN_TMAG_S 10e-9
#define LM_PRED_MIN_TMAG_S 15e-9
#define LM_SLOPE_MIN_V_PER_S 1e2
#define LM_IFB_RATIO 20.0
#define LM_ISNS_MAX_V 0.055
#define LM_IMON_HEADROOM_V 0.3
#define LM_HICCUP_ON_S 1e-3
#define LM_HICCUP_OFF_S 24e-3
#define LM_LFSR_SEED 0xACE1u
#define LM_DEBOUNCE_CYCLES 3
#define LM_DTRK_MAX_EDGES 10
#define LM_VIN_VALID_V 1.0
#define LM_SLOPE_VOUT_MIN_V 1.0
#define LM_VCC_SUPPLY_MIN_V 3.5
#define LM_R2D_COUNT 16
#define LM_TBL_COUNT 7

static const double lm_r2d_min_ohm[LM_R2D_COUNT] = {
    0.0, 495.67, 1115.5, 1813.9, 2657.8, 3715.1, 4956.7, 6295.3,
    8002.5, 10185.0, 12901.0, 15714.0, 19885.0, 24153.0, 29197.0, 35405.0
};

static const double lm_r2d_max_ohm[LM_R2D_COUNT] = {
    100.0, 526.33, 1184.5, 1926.1, 2822.2, 3944.9, 5263.3, 6684.7,
    8497.5, 10815.0, 13699.0, 16686.0, 21115.0, 25647.0, 31003.0, 37595.0
};

static const double lm_tbl_f_hz[LM_TBL_COUNT] = {
    100e3, 200e3, 300e3, 400e3, 500e3, 1000e3, 1800e3
};

static const double lm_tbl_ton_min_boost_s[LM_TBL_COUNT] = {
    440e-9, 300e-9, 235e-9, 195e-9, 170e-9, 100e-9, 88e-9
};

static const double lm_tbl_toff_min_buck_s[LM_TBL_COUNT] = {
    500e-9, 355e-9, 290e-9, 250e-9, 225e-9, 150e-9, 148e-9
};

static int lm_is_tripped(int tripped)
{
    return (tripped == 1 || tripped == 3 || tripped == 4) ? 1 : 0;
}

static double lm_clamp(double v, double lo, double hi)
{
    if (v < lo) {
        return lo;
    }
    if (v > hi) {
        return hi;
    }
    return v;
}

static double lm_max(double a, double b)
{
    return (a > b) ? a : b;
}

static double lm_min(double a, double b)
{
    return (a < b) ? a : b;
}

static double lm_interp_log_f(const double* ys, double f_hz)
{
    int i;
    double lx, l0, l1, w;
    if (f_hz <= lm_tbl_f_hz[0]) {
        return ys[0];
    }
    if (f_hz >= lm_tbl_f_hz[LM_TBL_COUNT - 1]) {
        return ys[LM_TBL_COUNT - 1];
    }
    lx = log(f_hz);
    for (i = 1; i < LM_TBL_COUNT; ++i) {
        if (f_hz <= lm_tbl_f_hz[i]) {
            l0 = log(lm_tbl_f_hz[i - 1]);
            l1 = log(lm_tbl_f_hz[i]);
            w = (lx - l0) / (l1 - l0);
            return ys[i - 1] + w * (ys[i] - ys[i - 1]);
        }
    }
    return ys[LM_TBL_COUNT - 1];
}

static double lm_fsw_nom_hz(const Lm51770Config* cfg, double i_rt)
{
    double f_hz;
    double r_rt;
    if (i_rt > LM_I_EPS && cfg->v_rt_reg_v > 0.0 && cfg->rt_gain_ohm_per_s > 0.0) {
        r_rt = cfg->v_rt_reg_v / i_rt;
        f_hz = 1.0 / (r_rt / cfg->rt_gain_ohm_per_s + cfg->rt_offset_s);
    } else {
        f_hz = cfg->f_sw_default_hz;
    }
    return lm_clamp(f_hz, LM_FSW_MIN_HZ, LM_FSW_MAX_HZ);
}

static double lm_slope_k(const Lm51770Config* cfg, double i_slope)
{
    double r_slope;
    if (i_slope > LM_I_EPS) {
        r_slope = 1.0 / i_slope;
    } else {
        r_slope = cfg->r_slope_default_ohm;
    }
    if (r_slope <= 0.0) {
        return 0.0;
    }
    return 0.5 * cfg->a_cs_v_per_v * cfg->slope_gain_v_per_as / r_slope;
}

static double lm_drss_df(const Lm51770Config* cfg, Lm51770State* st, double t_now)
{
    double ph, tri, hf;
    unsigned int b;
    ph = fmod(t_now * cfg->drss_fmod_hz, 1.0);
    if (ph < 0.0) {
        ph += 1.0;
    }
    tri = (ph < 0.5) ? (-1.0 + 4.0 * ph) : (3.0 - 4.0 * ph);
    b = ((st->lfsr >> 15) ^ (st->lfsr >> 13) ^ (st->lfsr >> 12) ^ (st->lfsr >> 10)) & 1u;
    st->lfsr = ((st->lfsr << 1) | b) & 0xFFFFu;
    if (st->lfsr == 0u) {
        st->lfsr = LM_LFSR_SEED;
    }
    hf = ((double)(st->lfsr & 0xFFu) / 127.5) - 1.0;
    return lm_clamp(cfg->drss_lf_amp_frac * tri + cfg->drss_hf_amp_frac * hf, -cfg->drss_span_frac, cfg->drss_span_frac);
}

static void lm_update_timing(const Lm51770Config* cfg, Lm51770State* st, const Lm51770Inputs* in_vals, double t_now)
{
    double f_nom = lm_fsw_nom_hz(cfg, in_vals->i_rt);
    st->t_sw_nom = 1.0 / f_nom;
    st->t_on_min = lm_interp_log_f(lm_tbl_ton_min_boost_s, f_nom);
    st->t_off_min = lm_interp_log_f(lm_tbl_toff_min_buck_s, f_nom);
    if (st->drss_en) {
        st->drss_df = lm_drss_df(cfg, st, t_now);
    } else {
        st->drss_df = 0.0;
    }
    st->t_sw_cur = 1.0 / (f_nom * (1.0 + st->drss_df));
}

static int lm_initial_regime(const Lm51770State* st, const Lm51770Inputs* in_vals)
{
    double m, f_nom, m_lo, m_hi, den;
    if (in_vals->v_vin <= LM_VIN_VALID_V) {
        return 1;
    }
    f_nom = 1.0 / st->t_sw_nom;
    m = in_vals->v_vout / in_vals->v_vin;
    m_lo = 1.0 - st->t_off_min * f_nom;
    den = 1.0 - st->t_on_min * f_nom;
    m_hi = (den > 0.0) ? (1.0 / den) : 2.0;
    if (m > m_hi) {
        return 3;
    }
    if (m < m_lo) {
        return 1;
    }
    return 2;
}

static void lm_latch_startup(const Lm51770Config* cfg, Lm51770State* st, const Lm51770Inputs* in_vals, int first_call)
{
    int idx;
    if (in_vals->i_cfg > LM_I_EPS) {
        idx = lm51770_decode_cfg_r2d(1.0 / in_vals->i_cfg);
        st->cfg_latched = 2;
    } else if (cfg->r_cfg_default_ohm > 0.0) {
        idx = lm51770_decode_cfg_r2d(cfg->r_cfg_default_ohm);
        st->cfg_latched = 1;
    } else {
        idx = cfg->cfg_default_index;
        if (idx < 0) {
            idx = 0;
        }
        if (idx > LM_R2D_COUNT - 1) {
            idx = LM_R2D_COUNT - 1;
        }
        st->cfg_latched = 1;
    }
    st->cfg_index = idx;
    st->drss_en = (idx & LM51770_CFG_BIT_DRSS) ? 1 : 0;
    st->hiccup_en = (idx & LM51770_CFG_BIT_HICCUP) ? 1 : 0;
    st->cl_en = (idx & LM51770_CFG_BIT_CL_EN) ? 1 : 0;
    st->psm15 = (idx & LM51770_CFG_BIT_PSM15) ? 1 : 0;
    st->neg_ilim_polarity = (in_vals->v_sync < cfg->v_mode_lo_v) ? 1 : 0;
    if (first_call && cfg->init_steady_state && cfg->sync_init_low) {
        st->neg_ilim_polarity = 1;
    }
    st->internal_fb = (in_vals->v_fb > cfg->v_ifb_sel_v) ? 1 : 0;
}

static void lm_start_power_stage(const Lm51770Config* cfg, Lm51770State* st, const Lm51770Inputs* in_vals, double time_s)
{
    st->t_clk = time_s;
    lm_update_timing(cfg, st, in_vals, time_s);
    st->regime = lm_initial_regime(st, in_vals);
    st->state = (st->regime == 3) ? 1 : 2;
    st->t_state_enter = time_s;
    st->t_state1_dur = st->t_off_min;
    st->t_state3_dur = st->t_off_min;
    st->tripped = 0;
    st->trans_cnt = 0;
    st->ocp_cycle = 0;
    st->ocp_accum_s = 0.0;
    st->learned_dvcs_dt = 0.0;
    st->prev_vcs = in_vals->v_cs_diff;
}

static void lm_clock_edge(const Lm51770Config* cfg, Lm51770State* st, const Lm51770Inputs* in_vals, double time_s, int dcm, double v_cmd_raw)
{
    int want = st->regime;
    int prev_regime = st->regime;
    int immediate_drop = 0;
    double tsw_prev = st->t_sw_cur;
    if (st->tripped == 2) {
        want = st->regime;
    } else if (st->regime == 3) {
        if (st->tripped == 4) {
            want = 2;
            immediate_drop = 1;
        } else {
            if (!st->tripped) {
                st->t_state1_dur = tsw_prev;
            }
            if (st->t_state1_dur < st->t_on_min) {
                want = 2;
            }
        }
    } else if (st->regime == 1) {
        if (!st->tripped) {
            st->t_state3_dur = 0.0;
        } else {
            st->t_state3_dur = (st->t_clk + tsw_prev) - st->t_state_enter;
        }
        if (st->t_state3_dur < st->t_off_min || st->tripped == 3) {
            want = 2;
        }
    } else {
        if (!st->tripped) {
            st->t_state1_dur = 2.0 * st->t_off_min;
            st->t_state3_dur = 0.0;
        } else {
            st->t_state3_dur = (st->t_clk + tsw_prev) - st->t_state_enter;
        }
        if (st->t_state3_dur < 0.5 * st->t_off_min && !st->ocp_cycle && in_vals->v_vout >= in_vals->v_vin) {
            want = 3;
        } else if (st->t_state1_dur < 0.5 * st->t_on_min) {
            want = 1;
        }
    }
    if (immediate_drop) {
        st->regime = want;
        st->trans_cnt = 0;
    } else if (want > st->regime) {
        st->trans_cnt = (st->trans_cnt > 0) ? (st->trans_cnt + 1) : 1;
        if (st->trans_cnt >= LM_DEBOUNCE_CYCLES) {
            st->regime = want;
            st->trans_cnt = 0;
        }
    } else if (want < st->regime) {
        st->trans_cnt = (st->trans_cnt < 0) ? (st->trans_cnt - 1) : -1;
        if (st->trans_cnt <= -LM_DEBOUNCE_CYCLES) {
            st->regime = want;
            st->trans_cnt = 0;
        }
    } else if (st->tripped != 2) {
        st->trans_cnt = 0;
    }
    if (st->regime != prev_regime) {
        st->learned_dvcs_dt = 0.0;
    }
    if (st->ocp_cycle) {
        st->ocp_accum_s += tsw_prev;
    } else {
        st->ocp_accum_s = 0.0;
    }
    st->t_clk += tsw_prev;
    lm_update_timing(cfg, st, in_vals, st->t_clk);
    while (time_s >= st->t_clk + st->t_sw_cur - LM_T_EPS) {
        st->t_clk += st->t_sw_cur;
        lm_update_timing(cfg, st, in_vals, st->t_clk);
    }
    st->t_state_enter = st->t_clk;
    st->ocp_cycle = 0;
    if (dcm && v_cmd_raw <= 0.0) {
        st->state = 0;
        st->tripped = 2;
    } else {
        st->state = (st->regime == 3) ? 1 : 2;
        st->tripped = 0;
    }
}

static void lm_add_event(double* best, double cand, double time_s)
{
    if (cand > time_s + LM_EV_EPS && cand < *best) {
        *best = cand;
    }
}

void lm51770_init(Lm51770State* st, const Lm51770Config* cfg)
{
    double f_nom;
    memset(st, 0, sizeof(*st));
    f_nom = lm_clamp(cfg->f_sw_default_hz, LM_FSW_MIN_HZ, LM_FSW_MAX_HZ);
    st->t_sw_nom = 1.0 / f_nom;
    st->t_sw_cur = st->t_sw_nom;
    st->t_on_min = lm_interp_log_f(lm_tbl_ton_min_boost_s, f_nom);
    st->t_off_min = lm_interp_log_f(lm_tbl_toff_min_buck_s, f_nom);
    st->t_state1_dur = st->t_off_min;
    st->t_state3_dur = st->t_off_min;
    st->lfsr = LM_LFSR_SEED;
    st->cfg_index = cfg->cfg_default_index;
    st->ss_done = cfg->init_steady_state ? 1 : 0;
    st->dtrk_last_edge_t = -1.0;
    st->dtrk_lpf_v = cfg->init_steady_state ? cfg->dtrk_init_lpf_v : 0.0;
    st->next_ev_time = -1.0;
    st->v_ref_eff = cfg->v_ref_v;
}

int lm51770_decode_cfg_r2d(double r_cfg_ohm)
{
    int k;
    int idx = 0;
    double boundary;
    if (!(r_cfg_ohm > 0.0)) {
        return 0;
    }
    for (k = 1; k < LM_R2D_COUNT; ++k) {
        boundary = 0.5 * (lm_r2d_max_ohm[k - 1] + lm_r2d_min_ohm[k]);
        if (r_cfg_ohm >= boundary) {
            idx = k;
        }
    }
    return idx;
}

int lm51770_step(const Lm51770Config* cfg, Lm51770State* st, const Lm51770Inputs* in_vals, double time_s, double dt_hint_s, Lm51770Outputs* out_vals)
{
    int changed = 0;
    int first_call = 0;
    int active_new, dcm, dtrk_high, switching, ovp1_enabled;
    double dt = 0.0;
    double v_fb_eff, v_ss, v_ref_eff, v_comp_eff, v_cmd, v_cmd_raw, s_e, v_ramp_cmp;
    double tau = 0.0, t_mag = 0.0, t_bb_win, t_ii_end, max_on;
    double ev, i_ea, i_comp, i_imon, i_ss, drv, supply, rolloff, r_clamp;
    double v_ho1 = 0.0, v_lo1 = 0.0, v_lo2 = 0.0, v_ho2 = 0.0;
    int fault = 0;
    (void)dt_hint_s;

    if (!st->initialized) {
        first_call = 1;
        st->initialized = 1;
        st->prev_time = time_s;
        st->prev_vcs = in_vals->v_cs_diff;
        st->dtrk_prev_high = (in_vals->v_dtrk > 0.5 * (cfg->v_dtrk_hi_v + cfg->v_dtrk_lo_v)) ? 1 : 0;
        st->psm_mode = (in_vals->v_mode < 0.5 * (cfg->v_mode_hi_v + cfg->v_mode_lo_v)) ? 1 : 0;
        if (cfg->init_steady_state) {
            st->dtrk_edge_count = 2;
            st->dtrk_last_edge_t = time_s;
            st->dtrk_lpf_v = cfg->dtrk_init_lpf_v;
            st->ss_done = 1;
            st->ss_bypass = (in_vals->v_ss_atrk < cfg->v_ref_v) ? 1 : 0;
        } else {
            st->dtrk_edge_count = 0;
            st->dtrk_last_edge_t = time_s;
            st->ss_done = 0;
            st->ss_bypass = 0;
        }
    } else {
        dt = time_s - st->prev_time;
        if (dt < 0.0) {
            dt = 0.0;
        }
    }

    r_clamp = (cfg->r_clamp_ohm > 0.0) ? cfg->r_clamp_ohm : 1.0;
    rolloff = (cfg->ea_rolloff_v > 0.0) ? cfg->ea_rolloff_v : LM_T_EPS;

    if (!st->en_on && in_vals->v_en_uvlo >= cfg->v_en_rise_v) {
        st->en_on = 1;
    } else if (st->en_on && in_vals->v_en_uvlo < cfg->v_en_fall_v) {
        st->en_on = 0;
    }

    if (!st->en_on) {
        st->uvlo_ok = 0;
        st->uvlo_fall_pending = 0;
    } else if (!st->uvlo_ok) {
        st->uvlo_fall_pending = 0;
        if (in_vals->v_en_uvlo >= cfg->v_uvlo_rise_v) {
            st->uvlo_ok = 1;
        }
    } else if (in_vals->v_en_uvlo < cfg->v_uvlo_fall_v) {
        if (!st->uvlo_fall_pending) {
            st->uvlo_fall_pending = 1;
            st->t_uvlo_fall_start = time_s;
        }
        if (time_s - st->t_uvlo_fall_start >= cfg->td_uvlo_s - LM_T_EPS) {
            st->uvlo_ok = 0;
            st->uvlo_fall_pending = 0;
        }
    } else {
        st->uvlo_fall_pending = 0;
    }

    if (!st->vdet_ok) {
        st->vdet_fall_pending = 0;
        if (in_vals->v_vin >= cfg->v_vdet_rise_v) {
            st->vdet_ok = 1;
        }
    } else if (in_vals->v_vin < cfg->v_vdet_fall_v) {
        if (!st->vdet_fall_pending) {
            st->vdet_fall_pending = 1;
            st->t_vdet_fall_start = time_s;
        }
        if (time_s - st->t_vdet_fall_start >= cfg->td_uvlo_s - LM_T_EPS) {
            st->vdet_ok = 0;
            st->vdet_fall_pending = 0;
        }
    } else {
        st->vdet_fall_pending = 0;
    }

    if (!st->vcc_ok && in_vals->v_vcc >= cfg->v_vcc_uvlo_rise_v) {
        st->vcc_ok = 1;
    } else if (st->vcc_ok && in_vals->v_vcc < cfg->v_vcc_uvlo_fall_v) {
        st->vcc_ok = 0;
    }

    if (in_vals->v_mode < cfg->v_mode_lo_v) {
        st->psm_mode = 1;
    } else if (in_vals->v_mode > cfg->v_mode_hi_v) {
        st->psm_mode = 0;
    }

    if (st->hiccup_off && time_s >= st->t_hiccup_end - LM_T_EPS) {
        st->hiccup_off = 0;
    }

    active_new = (st->en_on && st->uvlo_ok && st->vdet_ok && st->vcc_ok && !st->hiccup_off) ? 1 : 0;

    if (active_new && !st->active) {
        lm_latch_startup(cfg, st, in_vals, first_call);
        if (!first_call || !cfg->init_steady_state) {
            st->ss_done = 0;
            st->ss_bypass = 0;
        }
        lm_start_power_stage(cfg, st, in_vals, time_s);
        if ((!st->ss_done || st->psm_mode) && (lm_clamp(in_vals->v_comp, cfg->v_comp_lo_v, cfg->v_comp_hi_v) - cfg->v_comp_cl0_v) <= 0.0) {
            st->state = 0;
            st->tripped = 2;
        }
        st->active = 1;
        changed = 1;
    } else if (!active_new && st->active) {
        st->active = 0;
        st->cfg_latched = 0;
        st->state = 0;
        st->regime = 0;
        st->ss_done = 0;
        st->ss_bypass = 0;
        st->pg_ok = 0;
        st->ovp1 = 0;
        st->ovp1_pending = 0;
        st->tripped = 0;
        changed = 1;
    } else if (st->active && st->cfg_latched == 1 && in_vals->i_cfg > LM_I_EPS && time_s <= st->t_clk + st->t_sw_cur) {
        lm_latch_startup(cfg, st, in_vals, 1);
        lm_update_timing(cfg, st, in_vals, time_s);
    }

    if (dt > 0.0 && cfg->fc_dtrk_lpf_hz > 0.0) {
        double target_v = st->dtrk_prev_high ? cfg->v_ref_v : 0.0;
        double alpha = 1.0 - exp(-dt * 2.0 * LM_PI * cfg->fc_dtrk_lpf_hz);
        st->dtrk_lpf_v += alpha * (target_v - st->dtrk_lpf_v);
    }
    if (in_vals->v_dtrk > cfg->v_dtrk_hi_v) {
        dtrk_high = 1;
    } else if (in_vals->v_dtrk < cfg->v_dtrk_lo_v) {
        dtrk_high = 0;
    } else {
        dtrk_high = st->dtrk_prev_high;
    }
    if (dtrk_high != st->dtrk_prev_high) {
        st->dtrk_prev_high = dtrk_high;
        st->dtrk_last_edge_t = time_s;
        if (st->dtrk_edge_count < LM_DTRK_MAX_EDGES) {
            st->dtrk_edge_count += 1;
        }
    }
    if ((time_s - st->dtrk_last_edge_t) >= cfg->dtrk_timeout_s) {
        st->dtrk_edge_count = 0;
    }
    {
        int dtrk_act_new = (st->dtrk_edge_count >= 2 && (time_s - st->dtrk_last_edge_t) < cfg->dtrk_timeout_s) ? 1 : 0;
        if (dtrk_act_new != st->dtrk_active) {
            st->dtrk_active = dtrk_act_new;
            changed = 1;
        }
    }

    v_ss = lm_max(in_vals->v_ss_atrk, 0.0);
    if (st->ss_bypass && v_ss >= cfg->v_ref_v) {
        st->ss_bypass = 0;
    }
    if (st->active && !st->ss_done && v_ss >= cfg->v_ref_v) {
        st->ss_done = 1;
    }
    v_ref_eff = cfg->v_ref_v;
    if (!st->ss_bypass) {
        v_ref_eff = lm_min(v_ref_eff, v_ss);
    }
    if (st->dtrk_active) {
        v_ref_eff = lm_min(v_ref_eff, st->dtrk_lpf_v);
    }
    st->v_ref_eff = v_ref_eff;

    v_fb_eff = st->internal_fb ? (in_vals->v_vout / LM_IFB_RATIO) : in_vals->v_fb;

    if (!st->ovp2 && in_vals->v_vout > cfg->v_ovp2_rise_v) {
        st->ovp2 = 1;
        changed = 1;
    } else if (st->ovp2 && in_vals->v_vout < cfg->v_ovp2_fall_v) {
        st->ovp2 = 0;
        changed = 1;
    }

    v_comp_eff = lm_clamp(in_vals->v_comp, cfg->v_comp_lo_v, cfg->v_comp_hi_v);
    v_cmd_raw = v_comp_eff - cfg->v_comp_cl0_v;
    v_cmd = lm_clamp(v_cmd_raw, -cfg->a_cs_v_per_v * cfg->v_cs_lim_v, cfg->a_cs_v_per_v * cfg->v_cs_lim_v);
    dcm = (st->active && (!st->ss_done || st->psm_mode)) ? 1 : 0;
    if (dcm) {
        v_cmd = lm_max(v_cmd, 0.0);
    }
    st->slope_k = lm_slope_k(cfg, in_vals->i_slope);
    s_e = st->slope_k * lm_max(in_vals->v_vout, LM_SLOPE_VOUT_MIN_V);
    if (st->drss_en && st->t_sw_cur > 0.0) {
        s_e *= (st->t_sw_nom / st->t_sw_cur);
    }

    st->ocp_now = (fabs(in_vals->v_cs_diff) >= cfg->v_cs_lim_v) ? 1 : 0;

    ev = 1e300;
    if (st->active) {
        if (st->ocp_now) {
            st->ocp_cycle = 1;
        }
        if (time_s >= st->t_clk + st->t_sw_cur - LM_T_EPS) {
            lm_clock_edge(cfg, st, in_vals, time_s, dcm, v_cmd_raw);
            if (st->ocp_now) {
                st->ocp_cycle = 1;
            }
            changed = 1;
            if (st->drss_en && st->t_sw_cur > 0.0) {
                s_e = st->slope_k * lm_max(in_vals->v_vout, LM_SLOPE_VOUT_MIN_V) * (st->t_sw_nom / st->t_sw_cur);
            }
        }
        if (st->hiccup_en && st->ocp_accum_s >= LM_HICCUP_ON_S) {
            st->hiccup_off = 1;
            st->t_hiccup_end = time_s + LM_HICCUP_OFF_S;
            st->ocp_accum_s = 0.0;
            st->active = 0;
            st->state = 0;
            st->regime = 0;
            st->ss_done = 0;
            st->ss_bypass = 0;
            st->pg_ok = 0;
            st->ovp1 = 0;
            st->ovp1_pending = 0;
            changed = 1;
        }
    }

    if (st->active) {
        int in_mag;
        tau = lm_max(time_s - st->t_clk, 0.0);
        t_bb_win = 2.0 * st->t_off_min;
        t_ii_end = st->t_sw_cur - t_bb_win;
        max_on = st->t_sw_cur - st->t_off_min;
        if (st->regime == 2 && st->state == 2 && st->tripped == 0) {
            if (in_vals->v_cs_diff >= cfg->v_cs_lim_v) {
                st->t_state1_dur = 0.0;
                st->state = 3;
                st->t_state_enter = time_s;
                st->tripped = 1;
                st->ocp_cycle = 1;
                changed = 1;
            } else if (in_vals->v_cs_diff <= -cfg->v_cs_lim_v) {
                st->state = 1;
                st->t_state_enter = time_s;
                st->tripped = 0;
                st->ocp_cycle = 1;
                changed = 1;
            } else if (tau >= t_ii_end - LM_T_EPS) {
                st->state = 1;
                st->t_state_enter = st->t_clk + t_ii_end;
                st->tripped = 0;
                changed = 1;
            }
        }
        t_mag = lm_max(time_s - st->t_state_enter, 0.0);
        {
            double v_slope = (st->regime == 1) ? (s_e * (t_mag - max_on)) : (s_e * t_mag);
            v_ramp_cmp = cfg->a_cs_v_per_v * in_vals->v_cs_diff + v_slope;
        }

        in_mag = ((st->regime == 3 && st->state == 1 && st->tripped != 5) || (st->regime == 1 && st->state == 2) || (st->regime == 2 && st->state == 1 && st->tripped != 5)) ? 1 : 0;
        if (dt > LM_LEARN_MIN_DT_S && !changed && in_mag && t_mag > LM_LEARN_MIN_TMAG_S) {
            double slope_now = cfg->a_cs_v_per_v * (in_vals->v_cs_diff - st->prev_vcs) / dt;
            if (slope_now > 0.0) {
                st->learned_dvcs_dt = slope_now;
            }
        }

        if (st->regime == 3 && st->state == 1 && st->tripped != 5) {
            int ocp_pos = (in_vals->v_cs_diff >= cfg->v_cs_lim_v - LM_V_EPS) ? 1 : 0;
            int cmp_hit = (v_ramp_cmp >= v_cmd - LM_V_EPS) ? 1 : 0;
            if (ocp_pos && in_vals->v_vin >= in_vals->v_vout) {
                st->t_state1_dur = 0.0;
                st->state = 3;
                st->t_state_enter = time_s;
                st->tripped = 4;
                st->ocp_cycle = 1;
                changed = 1;
            } else if (ocp_pos || cmp_hit || tau >= max_on - LM_T_EPS) {
                if (ocp_pos) {
                    st->ocp_cycle = 1;
                }
                st->t_state1_dur = tau;
                st->state = 2;
                st->t_state_enter = time_s;
                st->tripped = (ocp_pos || cmp_hit) ? 1 : 3;
                changed = 1;
            }
        } else if (st->regime == 3 && st->state == 2) {
            if (in_vals->v_cs_diff >= cfg->v_cs_lim_v - LM_V_EPS && in_vals->v_vin >= in_vals->v_vout) {
                st->t_state1_dur = 0.0;
                st->state = 3;
                st->t_state_enter = time_s;
                st->tripped = 4;
                st->ocp_cycle = 1;
                changed = 1;
            } else if (in_vals->v_cs_diff <= -cfg->v_cs_lim_v + LM_V_EPS && in_vals->v_vout > in_vals->v_vin) {
                st->state = 1;
                st->t_state_enter = time_s;
                st->tripped = 5;
                st->ocp_cycle = 1;
                changed = 1;
            }
        } else if (st->regime == 1 && st->state == 2) {
            int ocp_pos = (in_vals->v_cs_diff >= cfg->v_cs_lim_v - LM_V_EPS) ? 1 : 0;
            int cmp_hit = (v_ramp_cmp >= v_cmd - LM_V_EPS && tau >= LM_BUCK_BLANK_S - LM_T_EPS) ? 1 : 0;
            if (ocp_pos || cmp_hit || tau >= max_on - LM_T_EPS) {
                if (ocp_pos) {
                    st->ocp_cycle = 1;
                }
                st->tripped = (ocp_pos || cmp_hit) ? 1 : 3;
                st->state = 3;
                st->t_state_enter = time_s;
                changed = 1;
            }
        } else if (st->regime == 2 && st->state == 1 && st->tripped != 5) {
            int ocp_pos = (in_vals->v_cs_diff >= cfg->v_cs_lim_v - LM_V_EPS) ? 1 : 0;
            int cmp_hit = (v_ramp_cmp >= v_cmd - LM_V_EPS) ? 1 : 0;
            if (ocp_pos || cmp_hit || tau >= st->t_sw_cur - LM_BB_S1_GUARD_S - LM_T_EPS) {
                if (ocp_pos) {
                    st->ocp_cycle = 1;
                }
                st->t_state1_dur = t_mag;
                st->state = 3;
                st->t_state_enter = time_s;
                st->tripped = (ocp_pos || cmp_hit) ? 1 : 3;
                changed = 1;
            }
        } else if (st->state == 3) {
            if (in_vals->v_cs_diff <= -cfg->v_cs_lim_v + LM_V_EPS) {
                st->state = 1;
                st->t_state_enter = time_s;
                st->tripped = 5;
                st->ocp_cycle = 1;
                changed = 1;
            }
        }

        if (dcm && lm_is_tripped(st->tripped) && ((st->regime == 3 && st->state == 2) || st->state == 3) && in_vals->v_cs_diff <= 0.0) {
            st->state = 0;
            changed = 1;
        }

        lm_add_event(&ev, st->t_clk + st->t_sw_cur, time_s);
        if (st->regime == 2 && st->state == 2 && st->tripped == 0) {
            lm_add_event(&ev, st->t_clk + t_ii_end, time_s);
            if (cfg->l_est_h > 0.0 && cfg->r_cs_est_ohm > 0.0) {
                double dv_s2 = cfg->r_cs_est_ohm * (in_vals->v_vin - in_vals->v_vout) / cfg->l_est_h;
                if (dv_s2 > 0.0 && in_vals->v_cs_diff < cfg->v_cs_lim_v) {
                    lm_add_event(&ev, time_s + (cfg->v_cs_lim_v - in_vals->v_cs_diff) / dv_s2, time_s);
                } else if (dv_s2 < 0.0 && in_vals->v_cs_diff > -cfg->v_cs_lim_v) {
                    lm_add_event(&ev, time_s + (-cfg->v_cs_lim_v - in_vals->v_cs_diff) / dv_s2, time_s);
                }
            }
        }
        if (st->regime == 3 && st->state == 2) {
            if (cfg->l_est_h > 0.0 && cfg->r_cs_est_ohm > 0.0) {
                double dv_s2 = cfg->r_cs_est_ohm * (in_vals->v_vin - in_vals->v_vout) / cfg->l_est_h;
                if (dv_s2 > 0.0 && in_vals->v_cs_diff < cfg->v_cs_lim_v) {
                    lm_add_event(&ev, time_s + lm_max((cfg->v_cs_lim_v - in_vals->v_cs_diff) / dv_s2, LM_PRED_FLOOR_S), time_s);
                } else if (dv_s2 < 0.0 && in_vals->v_cs_diff > -cfg->v_cs_lim_v) {
                    lm_add_event(&ev, time_s + lm_max((-cfg->v_cs_lim_v - in_vals->v_cs_diff) / dv_s2, LM_PRED_FLOOR_S), time_s);
                }
            }
        }
        if (st->state == 3 && cfg->l_est_h > 0.0 && cfg->r_cs_est_ohm > 0.0 && in_vals->v_vout > 0.0 && in_vals->v_cs_diff > -cfg->v_cs_lim_v) {
            double dv_s3 = -cfg->r_cs_est_ohm * in_vals->v_vout / cfg->l_est_h;
            if (dv_s3 < 0.0) {
                lm_add_event(&ev, time_s + lm_max((-cfg->v_cs_lim_v - in_vals->v_cs_diff) / dv_s3, LM_PRED_FLOOR_S), time_s);
            }
        }
        if (st->regime == 1 && st->state == 2) {
            lm_add_event(&ev, st->t_clk + LM_BUCK_BLANK_S, time_s);
            lm_add_event(&ev, st->t_clk + max_on, time_s);
        }
        if (st->regime == 3 && st->state == 1) {
            lm_add_event(&ev, st->t_clk + max_on, time_s);
        }
        if (st->regime == 2 && st->state == 1) {
            lm_add_event(&ev, st->t_clk + st->t_sw_cur - LM_BB_S1_GUARD_S, time_s);
        }
        in_mag = ((st->regime == 3 && st->state == 1 && st->tripped != 5) || (st->regime == 1 && st->state == 2) || (st->regime == 2 && st->state == 1 && st->tripped != 5)) ? 1 : 0;
        if (in_mag) {
            double v_l = (st->state == 1) ? in_vals->v_vin : (in_vals->v_vin - in_vals->v_vout);
            double dv_analytic = 0.0;
            double dv_dt, m_total, margin, t_mag_now, v_slope_now;
            if (cfg->l_est_h > 0.0) {
                dv_analytic = cfg->a_cs_v_per_v * cfg->r_cs_est_ohm * (v_l / cfg->l_est_h);
            }
            t_mag_now = lm_max(time_s - st->t_state_enter, 0.0);
            v_slope_now = (st->regime == 1) ? (s_e * (t_mag_now - max_on)) : (s_e * t_mag_now);
            dv_dt = (st->learned_dvcs_dt > LM_SLOPE_MIN_V_PER_S && t_mag_now > LM_PRED_MIN_TMAG_S) ? st->learned_dvcs_dt : dv_analytic;
            m_total = dv_dt + s_e;
            margin = v_cmd - (cfg->a_cs_v_per_v * in_vals->v_cs_diff + v_slope_now);
            if (m_total > LM_SLOPE_MIN_V_PER_S && margin > 0.0) {
                lm_add_event(&ev, time_s + lm_max(margin / m_total, LM_PRED_FLOOR_S), time_s);
            }
            if (cfg->l_est_h > 0.0 && cfg->r_cs_est_ohm > 0.0 && v_l > 0.0 && in_vals->v_cs_diff < cfg->v_cs_lim_v) {
                double dv_cs_raw = cfg->r_cs_est_ohm * (v_l / cfg->l_est_h);
                if (dv_cs_raw > 0.0) {
                    lm_add_event(&ev, time_s + lm_max((cfg->v_cs_lim_v - in_vals->v_cs_diff) / dv_cs_raw, LM_PRED_FLOOR_S), time_s);
                }
            }
        }
        if (dcm && lm_is_tripped(st->tripped) && ((st->regime == 3 && st->state == 2) || st->state == 3) && in_vals->v_cs_diff > 0.0 && cfg->l_est_h > 0.0) {
            double v_l_d = (st->state == 3) ? -in_vals->v_vout : (in_vals->v_vin - in_vals->v_vout);
            double dvcs_dt = cfg->r_cs_est_ohm * v_l_d / cfg->l_est_h;
            if (dvcs_dt < 0.0) {
                lm_add_event(&ev, time_s + in_vals->v_cs_diff / (-dvcs_dt), time_s);
            }
        }
    }

    ovp1_enabled = (st->active && st->ss_done && !st->psm_mode) ? 1 : 0;
    if (!ovp1_enabled) {
        if (st->ovp1) {
            st->ovp1 = 0;
            changed = 1;
        }
        st->ovp1_pending = 0;
    } else if (!st->ovp1) {
        if (v_fb_eff > cfg->ovp1_rise_frac * v_ref_eff) {
            if (!st->ovp1_pending) {
                st->ovp1_pending = 1;
                st->t_ovp1_start = time_s;
            }
            if (time_s - st->t_ovp1_start >= cfg->td_ovp1_s - LM_T_EPS) {
                st->ovp1 = 1;
                st->ovp1_pending = 0;
                changed = 1;
            }
        } else {
            st->ovp1_pending = 0;
        }
    } else if (v_fb_eff < cfg->ovp1_fall_frac * v_ref_eff) {
        st->ovp1 = 0;
        changed = 1;
    }

    if (!st->active || !st->ss_done) {
        if (st->pg_ok) {
            st->pg_ok = 0;
            changed = 1;
        }
    } else if (!st->pg_ok && v_fb_eff >= cfg->pg_rise_frac * v_ref_eff) {
        st->pg_ok = 1;
        changed = 1;
    } else if (st->pg_ok && v_fb_eff < cfg->pg_fall_frac * v_ref_eff) {
        st->pg_ok = 0;
        changed = 1;
    }

    if (st->uvlo_fall_pending) {
        lm_add_event(&ev, st->t_uvlo_fall_start + cfg->td_uvlo_s, time_s);
    }
    if (st->vdet_fall_pending) {
        lm_add_event(&ev, st->t_vdet_fall_start + cfg->td_uvlo_s, time_s);
    }
    if (st->ovp1_pending) {
        lm_add_event(&ev, st->t_ovp1_start + cfg->td_ovp1_s, time_s);
    }
    if (st->dtrk_active) {
        lm_add_event(&ev, st->dtrk_last_edge_t + cfg->dtrk_timeout_s, time_s);
    }
    if (st->hiccup_off) {
        lm_add_event(&ev, st->t_hiccup_end, time_s);
    }
    st->next_ev_time = (ev < 1e299) ? ev : -1.0;

    if (st->active) {
        double v_err = v_ref_eff - v_fb_eff;
        i_ea = 0.0;
        if (cfg->i_ea_max_a > 0.0) {
            i_ea = cfg->i_ea_max_a * tanh((cfg->gm_ea_s * v_err) / cfg->i_ea_max_a);
        }
        if (in_vals->v_comp > cfg->v_comp_hi_v - rolloff && i_ea > 0.0) {
            i_ea *= lm_clamp((cfg->v_comp_hi_v - in_vals->v_comp) / rolloff, 0.0, 1.0);
        }
        if (in_vals->v_comp < cfg->v_comp_lo_v + rolloff && i_ea < 0.0) {
            i_ea *= lm_clamp((in_vals->v_comp - cfg->v_comp_lo_v) / rolloff, 0.0, 1.0);
        }
        i_comp = i_ea;
        if (in_vals->v_comp > cfg->v_comp_hi_v) {
            i_comp -= (in_vals->v_comp - cfg->v_comp_hi_v) / r_clamp;
        } else if (in_vals->v_comp < cfg->v_comp_lo_v) {
            i_comp += (cfg->v_comp_lo_v - in_vals->v_comp) / r_clamp;
        }
    } else {
        double v_scale = lm_max(cfg->v_comp_lo_v, rolloff);
        i_comp = (cfg->i_ea_max_a > 0.0) ? (-cfg->i_ea_max_a * tanh(in_vals->v_comp / v_scale)) : 0.0;
    }

    i_imon = 0.0;
    if (st->cl_en) {
        if (st->active) {
            double v_pol = st->neg_ilim_polarity ? -in_vals->v_isns_diff : in_vals->v_isns_diff;
            double err = v_pol - cfg->dv_isns_lim_v;
            double i_im = 0.0;
            if (cfg->i_ilim_max_a > 0.0) {
                i_im = cfg->i_ilim_max_a * tanh((cfg->gm_ilim_s * err) / cfg->i_ilim_max_a);
            }
            if (in_vals->v_imon > cfg->v_comp_hi_v - rolloff && i_im > 0.0) {
                i_im *= lm_clamp((cfg->v_comp_hi_v - in_vals->v_imon) / rolloff, 0.0, 1.0);
            }
            if (in_vals->v_imon < cfg->v_comp_lo_v + rolloff && i_im < 0.0) {
                i_im *= lm_clamp((in_vals->v_imon - cfg->v_comp_lo_v) / rolloff, 0.0, 1.0);
            }
            i_imon = i_im;
            if (in_vals->v_imon > cfg->v_comp_hi_v) {
                i_imon -= (in_vals->v_imon - cfg->v_comp_hi_v) / r_clamp;
            } else if (in_vals->v_imon < cfg->v_comp_lo_v) {
                i_imon += (cfg->v_comp_lo_v - in_vals->v_imon) / r_clamp;
            }
        } else {
            double v_scale = lm_max(cfg->v_comp_lo_v, rolloff);
            i_imon = (cfg->i_ilim_max_a > 0.0) ? (-cfg->i_ilim_max_a * tanh(in_vals->v_imon / v_scale)) : 0.0;
        }
    } else if (st->en_on) {
        double v_hi = in_vals->v_vcc - LM_IMON_HEADROOM_V;
        i_imon = cfg->gm_imon_s * lm_clamp(in_vals->v_isns_diff, 0.0, LM_ISNS_MAX_V);
        if (in_vals->v_imon > v_hi - rolloff && i_imon > 0.0) {
            i_imon *= lm_clamp((v_hi - in_vals->v_imon) / rolloff, 0.0, 1.0);
        }
        if (in_vals->v_imon > v_hi) {
            i_imon -= (in_vals->v_imon - v_hi) / r_clamp;
        }
    }

    if (st->active) {
        i_ss = cfg->i_ss_charge_a * lm_clamp((cfg->v_ss_clamp_v - in_vals->v_ss_atrk) / rolloff, 0.0, 1.0);
    } else {
        i_ss = 0.0;
    }

    supply = lm_max(in_vals->v_vin, in_vals->v_bias);
    switching = (st->active && !st->ovp2) ? 1 : 0;
    drv = lm_max(in_vals->v_vcc, 0.0);
    if (switching) {
        if (st->state == 1) {
            v_ho1 = drv;
            v_lo2 = drv;
        } else if (st->state == 2) {
            v_ho1 = drv;
            v_ho2 = drv;
        } else if (st->state == 3) {
            v_lo1 = drv;
            v_ho2 = drv;
        }
    }

    if (!(st->uvlo_ok && st->vcc_ok)) {
        fault |= LM51770_FAULT_UVLO;
    }
    if (!st->vdet_ok) {
        fault |= LM51770_FAULT_VDET;
    }
    if (st->ovp1) {
        fault |= LM51770_FAULT_OVP1;
    }
    if (st->ovp2) {
        fault |= LM51770_FAULT_OVP2;
    }
    if (st->ocp_now || (st->active && st->ocp_cycle)) {
        fault |= LM51770_FAULT_OCP;
    }
    if (st->active && !st->pg_ok) {
        fault |= LM51770_FAULT_PG_BAD;
    }

    out_vals->v_ho1 = v_ho1;
    out_vals->v_lo1 = v_lo1;
    out_vals->v_lo2 = v_lo2;
    out_vals->v_ho2 = v_ho2;
    out_vals->v_ho1_ll = v_ho1;
    out_vals->v_ho2_ll = v_ho2;
    out_vals->i_comp = i_comp;
    out_vals->i_imon = i_imon;
    out_vals->i_ss = i_ss;
    out_vals->i_uvlo_hyst = (st->en_on && !st->uvlo_ok) ? cfg->i_uvlo_hyst_a : 0.0;
    out_vals->v_vcc_cmd = (supply > LM_VCC_SUPPLY_MIN_V && st->en_on) ? lm_min(cfg->v_vcc_nom_v, supply) : 0.0;
    out_vals->nflt_pull_low = (st->ovp1 || st->ovp2 || (st->en_on && (!st->active || !st->pg_ok))) ? 1.0 : 0.0;
    out_vals->regime_id = st->active ? (double)st->regime : 0.0;
    out_vals->state_id = switching ? (double)st->state : 0.0;
    out_vals->f_sw_hz = st->active ? (1.0 / st->t_sw_cur) : lm_fsw_nom_hz(cfg, in_vals->i_rt);
    out_vals->fault_mask = (double)fault;
    out_vals->v_ref_eff = v_ref_eff;
    out_vals->v_comp_eff = v_comp_eff;
    out_vals->v_ipeak_clamp_lo = (st->cl_en && st->neg_ilim_polarity && st->active) ? in_vals->v_imon : 0.0;
    out_vals->ss_discharge = st->active ? 0.0 : 1.0;

    st->prev_time = time_s;
    st->prev_vcs = in_vals->v_cs_diff;
    return changed;
}

double lm51770_next_event_time(const Lm51770State* st, double time_s)
{
    if (st->next_ev_time > time_s + LM_EV_EPS) {
        return st->next_ev_time;
    }
    return -1.0;
}
