#include "current_loop.h"
#include <math.h>

double ocp_loop_observe_current(
    const OcpLoopConfig* cfg,
    double prev_i_est_a,
    double i_meas_a,
    double vin_meas_v,
    double prev_vin_v,
    double vout_meas_v,
    double prev_vout_v,
    double applied_duty
) {
    double vin_m;
    double vout_m;
    double alpha_l;
    double r_eff;
    double vl_prev;
    double i_ode;
    if (cfg->inductance_h <= 0.0) {
        return i_meas_a;
    }
    vin_m = 0.5 * (vin_meas_v + prev_vin_v);
    vout_m = 0.5 * (vout_meas_v + prev_vout_v);
    alpha_l = cfg->sample_period_s / cfg->inductance_h;
    r_eff = cfg->ff_r_eq_ohm + applied_duty * cfg->ff_r_cable_ohm;
    vl_prev = applied_duty * vin_m - vout_m - (1.0 - applied_duty) * cfg->ff_diode_vf_v;
    i_ode = (prev_i_est_a + alpha_l * vl_prev) / (1.0 + alpha_l * r_eff);
    i_ode = fmax(0.0, i_ode);
    if (cfg->adc_desat_current_a > 0.0 && i_meas_a >= cfg->adc_desat_current_a) {
        return (applied_duty > 0.5) ? fmax(i_ode, i_meas_a) : i_ode;
    }
    return i_meas_a;
}

double ocp_loop_pullback_step(
    const OcpLoopConfig* cfg,
    double iref_a,
    double i_est_a,
    double prev_i_est_a,
    double vin_meas_v,
    double vout_meas_v,
    double prev_vout_v,
    double pipeline_duty
) {
    double vin_s;
    double i_l_avg;
    double i_cap;
    double i_load_est;
    double v_avg;
    double g_load;
    double i_sim;
    double v_sim;
    double dt_sub;
    double r_eff;
    int k_sub;
    double i_mid;
    double dv_next;
    double v_mid_next;
    double vl_req;
    double denom;
    double u_db;
    if (cfg->inductance_h <= 0.0 || cfg->capacitance_f <= 0.0 || cfg->sample_period_s <= 0.0) {
        return 0.0;
    }
    vin_s = fmax(vin_meas_v, cfg->minimum_input_voltage_v);
    i_l_avg = 0.5 * (i_est_a + prev_i_est_a);
    i_cap = (cfg->capacitance_f / cfg->sample_period_s) * (vout_meas_v - prev_vout_v);
    i_load_est = fmax(i_l_avg - i_cap, 0.0);
    v_avg = fmax(0.5 * (vout_meas_v + prev_vout_v), cfg->voltage_floor_v);
    g_load = fmin(i_load_est / v_avg, 40.0);
    i_sim = i_est_a;
    v_sim = vout_meas_v;
    dt_sub = cfg->sample_period_s / 5.0;
    r_eff = cfg->ff_r_eq_ohm + pipeline_duty * cfg->ff_r_cable_ohm;
    for (k_sub = 0; k_sub < 5; k_sub++) {
        double vf_d = (i_sim > 0.0) ? (1.0 - pipeline_duty) * cfg->ff_diode_vf_v : 0.0;
        double di_s = (pipeline_duty * vin_s - vf_d - v_sim - i_sim * r_eff) / cfg->inductance_h;
        double dv_s;
        i_sim = fmax(0.0, i_sim + di_s * dt_sub);
        dv_s = (i_sim - v_sim * g_load) / cfg->capacitance_f;
        v_sim = fmax(0.0, v_sim + dv_s * dt_sub);
    }
    i_mid = 0.5 * (i_sim + iref_a);
    dv_next = (i_mid - v_sim * g_load) * cfg->sample_period_s / cfg->capacitance_f;
    v_mid_next = fmax(0.0, v_sim + 0.5 * dv_next);
    vl_req = (cfg->inductance_h / cfg->sample_period_s) * (iref_a - i_sim);
    denom = fmax(vin_s + cfg->ff_diode_vf_v - i_mid * cfg->ff_r_cable_ohm, cfg->minimum_input_voltage_v);
    u_db = (v_mid_next + cfg->ff_diode_vf_v + i_mid * cfg->ff_r_eq_ohm + vl_req) / denom;
    return fmin(fmax(u_db, 0.0), cfg->maximum_duty);
}

double ocp_loop_preload_integrator(
    const OcpLoopConfig* cfg,
    double iref_a,
    double i_meas_a,
    double vin_meas_v,
    double vout_meas_v
) {
    (void)cfg;
    (void)iref_a;
    (void)i_meas_a;
    (void)vin_meas_v;
    (void)vout_meas_v;
    return 0.0;
}

double ocp_loop_step(
    const OcpLoopConfig* cfg,
    double* integrator,
    double iref_a,
    double i_meas_a,
    double vin_meas_v,
    double vout_meas_v,
    double prev_vout_v
) {
    double integ = *integrator;
    double err;
    double vin_safe;
    double dv;
    double v_pred;
    double d_est;
    double ff;
    double prop;
    double integ_next;
    double unsat;
    if (cfg->adc_desat_current_a > 0.0 && i_meas_a >= cfg->adc_desat_current_a) {
        return 0.0;
    }
    err = iref_a - i_meas_a;
    vin_safe = fmax(vin_meas_v, cfg->minimum_input_voltage_v);
    dv = vout_meas_v - prev_vout_v;
    if (cfg->vout_ff_dv_clamp_v > 0.0) {
        dv = fmin(fmax(dv, -cfg->vout_ff_dv_clamp_v), cfg->vout_ff_dv_clamp_v);
    }
    v_pred = fmax(0.0, vout_meas_v + cfg->vout_ff_lead * dv);
    d_est = fmin(fmax(v_pred / vin_safe, 0.0), cfg->maximum_duty);
    ff = fmin(
        fmax((v_pred + (1.0 - d_est) * cfg->ff_diode_vf_v + iref_a * cfg->ff_r_eq_ohm) / vin_safe, 0.0),
        cfg->maximum_duty
    );
    prop = cfg->kp * err;
    integ_next = integ + err * cfg->sample_period_s;
    if (cfg->ki > 0.0) {
        double i_min = cfg->integ_duty_min / cfg->ki;
        double i_max = cfg->integ_duty_max / cfg->ki;
        integ_next = fmin(fmax(integ_next, i_min), i_max);
    }
    unsat = ff + (prop + cfg->ki * integ_next) * cfg->nominal_input_voltage_v / vin_safe;
    if ((unsat > cfg->maximum_duty && err > 0.0) || (unsat < 0.0 && err < 0.0)) {
        integ_next = integ;
        unsat = ff + (prop + cfg->ki * integ_next) * cfg->nominal_input_voltage_v / vin_safe;
    }
    *integrator = integ_next;
    return fmin(fmax(unsat, 0.0), cfg->maximum_duty);
}
