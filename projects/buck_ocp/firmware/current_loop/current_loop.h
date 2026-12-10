#ifndef BUCK_CURRENT_LOOP_H
#define BUCK_CURRENT_LOOP_H

typedef struct {
    double kp;
    double ki;
    double sample_period_s;
    double nominal_input_voltage_v;
    double minimum_input_voltage_v;
    double maximum_duty;
} OcpLoopConfig;

double ocp_loop_preload_integrator(
    const OcpLoopConfig* cfg,
    double iref_a,
    double i_meas_a,
    double vin_meas_v,
    double vout_meas_v
);

double ocp_loop_step(
    const OcpLoopConfig* cfg,
    double* integrator,
    double iref_a,
    double i_meas_a,
    double vin_meas_v,
    double vout_meas_v
);

#endif
