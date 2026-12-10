#include "current_loop.h"
#include <math.h>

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
