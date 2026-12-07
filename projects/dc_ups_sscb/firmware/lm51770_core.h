#ifndef LM51770_CORE_H
#define LM51770_CORE_H

#define LM51770_FAULT_UVLO 1
#define LM51770_FAULT_VDET 2
#define LM51770_FAULT_OVP1 4
#define LM51770_FAULT_OVP2 8
#define LM51770_FAULT_OCP 16
#define LM51770_FAULT_PG_BAD 32

#define LM51770_CFG_BIT_DRSS 1
#define LM51770_CFG_BIT_HICCUP 2
#define LM51770_CFG_BIT_CL_EN 4
#define LM51770_CFG_BIT_PSM15 8

typedef struct Lm51770Config {
    double v_ref_v, gm_ea_s, i_ea_max_a, v_comp_lo_v, v_comp_hi_v, v_comp_cl0_v;
    double a_cs_v_per_v, v_cs_lim_v, gm_ilim_s, gm_imon_s, i_ilim_max_a, dv_isns_lim_v;
    double v_en_rise_v, v_en_fall_v, v_uvlo_rise_v, v_uvlo_fall_v, i_uvlo_hyst_a, td_uvlo_s;
    double v_vdet_rise_v, v_vdet_fall_v, v_vcc_nom_v, v_vcc_uvlo_rise_v, v_vcc_uvlo_fall_v;
    double i_ss_charge_a, v_ss_clamp_v, v_rt_reg_v, rt_gain_ohm_per_s, rt_offset_s;
    double slope_gain_v_per_as, drss_span_frac, drss_lf_amp_frac, drss_hf_amp_frac, drss_fmod_hz;
    double v_dtrk_hi_v, v_dtrk_lo_v, fc_dtrk_lpf_hz, dtrk_timeout_s;
    double ovp1_rise_frac, ovp1_fall_frac, td_ovp1_s, v_ovp2_rise_v, v_ovp2_fall_v;
    double pg_rise_frac, pg_fall_frac, v_mode_hi_v, v_mode_lo_v, v_ifb_sel_v;
    double r_clamp_ohm, ea_rolloff_v, l_est_h, r_cs_est_ohm, f_sw_default_hz, r_slope_default_ohm;
    double r_cfg_default_ohm, dtrk_init_lpf_v;
    int cfg_default_index, init_steady_state, sync_init_low;
} Lm51770Config;

typedef struct Lm51770Inputs {
    double v_vin, v_bias, v_vout, v_vcc, v_en_uvlo, v_fb, v_comp, v_ss_atrk, v_dtrk, v_mode, v_sync;
    double v_cs_diff, v_isns_diff, v_imon, i_rt, i_slope, i_cfg;
} Lm51770Inputs;

typedef struct Lm51770Outputs {
    double v_ho1, v_lo1, v_lo2, v_ho2, v_ho1_ll, v_ho2_ll;
    double i_comp, i_imon, i_ss, i_uvlo_hyst, v_vcc_cmd, nflt_pull_low;
    double regime_id, state_id, f_sw_hz, fault_mask, v_ref_eff, v_comp_eff;
    double v_ipeak_clamp_lo, ss_discharge;
} Lm51770Outputs;

typedef struct Lm51770State {
    int initialized;
    int active;
    int en_on;
    int uvlo_ok;
    int vdet_ok;
    int vcc_ok;
    int uvlo_fall_pending;
    int vdet_fall_pending;
    int cfg_latched;
    int cfg_index;
    int drss_en;
    int hiccup_en;
    int cl_en;
    int psm15;
    int neg_ilim_polarity;
    int internal_fb;
    int regime;
    int state;
    int trans_cnt;
    int tripped;
    int ocp_cycle;
    int ocp_now;
    int ss_done;
    int ss_bypass;
    int ovp1;
    int ovp1_pending;
    int ovp2;
    int pg_ok;
    int dtrk_prev_high;
    int dtrk_edge_count;
    int dtrk_active;
    int hiccup_off;
    unsigned int lfsr;
    int psm_mode;
    double t_clk;
    double t_sw_cur;
    double t_sw_nom;
    double t_state_enter;
    double t_state1_dur;
    double t_state3_dur;
    double t_on_min;
    double t_off_min;
    double slope_k;
    double drss_df;
    double prev_time;
    double prev_vcs;
    double learned_dvcs_dt;
    double next_ev_time;
    double dtrk_last_edge_t;
    double dtrk_lpf_v;
    double t_uvlo_fall_start;
    double t_vdet_fall_start;
    double t_ovp1_start;
    double ocp_accum_s;
    double t_hiccup_end;
    double v_ref_eff;
} Lm51770State;

void lm51770_init(Lm51770State* st, const Lm51770Config* cfg);
int lm51770_decode_cfg_r2d(double r_cfg_ohm);
int lm51770_step(const Lm51770Config* cfg, Lm51770State* st, const Lm51770Inputs* in_vals, double time_s, double dt_hint_s, Lm51770Outputs* out_vals);
double lm51770_next_event_time(const Lm51770State* st, double time_s);

#endif
