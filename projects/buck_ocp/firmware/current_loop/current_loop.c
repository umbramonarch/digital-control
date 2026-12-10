#include "current_loop.h"
#include <math.h>

double ocp_loop_preload_integrator(
    const OcpLoopConfig* cfg,
    double iref_a,
    double i_meas_a,
    double vin_meas_v,
    double vout_meas_v
) {
    double vin_safe = fmax(vin_meas_v, cfg->minimum_input_voltage_v);
    double ff = fmin(fmax(vout_meas_v / vin_safe, 0.0), cfg->maximum_duty);
    double r_est = vout_meas_v / fmax(i_meas_a, 1.0);
    double v_target = fmin(vout_meas_v, r_est * iref_a);
    double d_target = fmin(fmax(v_target / vin_safe, 0.0), cfg->maximum_duty);
    double err = iref_a - i_meas_a;
    if (cfg->ki <= 0.0) {
        return 0.0;
    }
    return ((d_target - ff) * vin_safe / cfg->nominal_input_voltage_v - cfg->kp * err) / cfg->ki;
}

double ocp_loop_step(
    const OcpLoopConfig* cfg,
    double* integrator,
    double iref_a,
    double i_meas_a,
    double vin_meas_v,
    double vout_meas_v
) {
    double err = iref_a - i_meas_a;
    double vin_safe = fmax(vin_meas_v, cfg->minimum_input_voltage_v);
    double ff = fmin(fmax(vout_meas_v / vin_safe, 0.0), cfg->maximum_duty);
    double integ = *integrator;
    double prop = cfg->kp * err;
    double integ_next = integ + err * cfg->sample_period_s;
    double unsat = ff + (prop + cfg->ki * integ_next) * cfg->nominal_input_voltage_v / vin_safe;
    if ((unsat > cfg->maximum_duty && err > 0.0) || (unsat < 0.0 && err < 0.0)) {
        integ_next = integ;
        unsat = ff + (prop + cfg->ki * integ_next) * cfg->nominal_input_voltage_v / vin_safe;
    }
    *integrator = integ_next;
    return fmin(fmax(unsat, 0.0), cfg->maximum_duty);
}
