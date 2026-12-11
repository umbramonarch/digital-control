#ifndef BUCK_OCP_APP_H
#define BUCK_OCP_APP_H

#include "../fault_fsm/fault_fsm.h"

typedef struct {
    double trip_current_a;
    double release_current_a;
    double class_one_current_a;
    double class_two_current_a;
    double class_voltage_floor_v;
    double soft_start_duration_s;
    double maximum_duty;
    double sample_period_s;
    double output_inductance_h;
    double output_capacitance_f;
    double proportional_gain;
    double integral_gain;
    double vout_ff_lead;
    double vout_ff_dv_clamp_v;
    double adc_desat_current_a;
    double integ_duty_min;
    double integ_duty_max;
    double ff_diode_vf_v;
    double ff_r_eq_ohm;
    double ff_r_cable_ohm;
    double nominal_input_voltage_v;
    double minimum_input_voltage_v;
    int mcu_quantize_enabled;
    int adc_bits;
    double adc_current_full_scale_a;
    double adc_voltage_full_scale_v;
    int pwm_bits;
} OcpConfig;

typedef struct {
    int primed;
    OcpFsmRegs fsm;
    double integrator;
    double duty;
    double prev_duty;
    double prev_enable;
    double prev_prev_enable;
    double i_est_a;
    double prev_i_est_a;
    int pullback_active;
    double prev_i_a;
    double prev_vin_v;
    double prev_vout_v;
} OcpRegisters;

typedef struct {
    double i_meas_a;
    double vin_meas_v;
    double vout_meas_v;
} OcpInputs;

typedef struct {
    double duty;
    double enable;
    int state;
    int fault_class;
    int band;
    double iref_a;
    double i_att_a;
} OcpOutputs;

void ocp_init(OcpRegisters* regs);
OcpOutputs ocp_step(const OcpConfig* cfg, OcpRegisters* regs, OcpInputs raw_in);

#endif
