#ifndef BUCK_CURRENT_LOOP_H
#define BUCK_CURRENT_LOOP_H

typedef struct {
    double kp;
    double ki;
    double sample_period_s;
    double inductance_h;
    double capacitance_f;
    double nominal_input_voltage_v;
    double minimum_input_voltage_v;
    double maximum_duty;
    double vout_ff_lead;
    double vout_ff_dv_clamp_v;
    double adc_desat_current_a;
    double pullback_delta_a;
    double voltage_floor_v;
    double integ_duty_min;
    double integ_duty_max;
    double ff_diode_vf_v;
    double ff_r_eq_ohm;
    double ff_r_cable_ohm;
} OcpLoopConfig;

double ocp_loop_observe_current(
    const OcpLoopConfig* cfg,
    double prev_i_est_a,
    double i_meas_a,
    double vin_meas_v,
    double prev_vin_v,
    double vout_meas_v,
    double prev_vout_v,
    double applied_duty
);

double ocp_loop_pullback_step(
    const OcpLoopConfig* cfg,
    double iref_a,
    double i_est_a,
    double prev_i_est_a,
    double vin_meas_v,
    double vout_meas_v,
    double prev_vout_v,
    double pipeline_duty
);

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
    double vout_meas_v,
    double prev_vout_v
);

#endif
