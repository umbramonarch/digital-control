#ifndef OCP_CONTROL_H
#define OCP_CONTROL_H

typedef enum {
    OCP_STATE_NORMAL = 0,
    OCP_STATE_CLASSIFY = 1,
    OCP_STATE_CLASS_TWO = 2,
    OCP_STATE_CLASS_THREE = 3,
    OCP_STATE_LATCHOFF = 4,
    OCP_STATE_RECOVERY_PENDING = 5,
    OCP_STATE_SOFT_START = 6
} OcpState;

typedef enum {
    OCP_PHASE_INACTIVE = 0,
    OCP_PHASE_ONE = 1,
    OCP_PHASE_TWO = 2,
    OCP_PHASE_THREE = 3,
    OCP_PHASE_COMPLETE = 4
} OcpPhase;

typedef struct {
    double trip_current_a;
    double release_current_a;
    double detection_window_s;
    double classification_class_one_current_a;
    double classification_class_two_current_a;
    double classification_voltage_floor_v;
    double phase_one_current_a;
    double phase_one_duration_s;
    double phase_two_current_a;
    double phase_two_duration_s;
    double phase_three_current_a;
    double phase_three_duration_s;
    double recovery_release_time_s;
    double recovery_off_duration_s;
    double soft_start_duration_s;
    double maximum_duty;
    double sample_period_s;
    double output_capacitance_f;
    double proportional_gain;
    double integral_gain;
    double nominal_input_voltage_v;
    double minimum_input_voltage_v;
    double duty_saturation_tolerance;
    int mcu_quantize_enabled;
    int adc_bits;
    double adc_current_full_scale_a;
    double adc_voltage_full_scale_v;
    int pwm_bits;
} OcpConfig;

typedef struct {
    int primed;
    int state;
    int phase;
    int fault_class;
    double trip_timer_s;
    double state_timer_s;
    double recovery_timer_s;
    double integrator;
    double duty;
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
    double state;
    double phase;
    double iref_a;
    double i_att_a;
} OcpOutputs;

void ocp_init(OcpRegisters* regs);
OcpOutputs ocp_step(const OcpConfig* cfg, OcpRegisters* regs, OcpInputs raw_in);

#endif
