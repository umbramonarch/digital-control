#ifndef DC_UPS_SSCB_CONTROL_H
#define DC_UPS_SSCB_CONTROL_H

typedef enum {
    OCP_STATE_NORMAL = 0,
    OCP_STATE_CLASSIFY = 1,
    OCP_STATE_CLASS_TWO = 2,
    OCP_STATE_CLASS_THREE = 3,
    OCP_STATE_LATCHOFF = 4,
    OCP_STATE_RECOVERY_PENDING = 5,
    OCP_STATE_SOFT_START = 6
} UpsOcpState;

typedef enum {
    OCP_PHASE_INACTIVE = 0,
    OCP_PHASE_ONE = 1,
    OCP_PHASE_TWO = 2,
    OCP_PHASE_THREE = 3,
    OCP_PHASE_COMPLETE = 4
} UpsOcpPhase;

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
    int battery_foldback_enabled;
    double sbb_inductor_ocp_wca_a;
    double sbb_foldback_efficiency;
    double sbb_foldback_margin_factor;
    double aux_power_reserve_w;
    double vbus_droop_start_v;
    double vbus_droop_floor_v;
    double vbus_droop_min_scale;
    double buck_sync_loss_v;
    double vout_filter_alpha;
    double mains_present_threshold_v;
    int mcu_quantize_enabled;
    int adc_bits;
    double adc_current_full_scale_a;
    double adc_voltage_full_scale_v;
    int pwm_bits;
    double mains_present_hysteresis_v;
    double recovery_pending_clear_time_s;
} UpsOcpConfig;

typedef struct {
    int primed;
    int mains_present;
    int state;
    int phase;
    int fault_class;
    double trip_timer_s;
    double state_timer_s;
    double recovery_timer_s;
    double integrator;
    double duty;
    double prev_i_a;
    double prev_vbus_v;
    double prev_vout_v;
    double vout_filt_v;
} UpsOcpRegisters;

typedef struct {
    double i_meas_a;
    double vbus_meas_v;
    double vout_meas_v;
    double vbat_meas_v;
    double v_mains_sense_v;
    double v_imon_v;
    double v_nflt_v;
} UpsOcpInputs;

typedef struct {
    double duty;
    double enable;
    double state;
    double phase;
    double iref_a;
    double i_att_a;
    double dtrk_sel;
    double sync_active;
} UpsOcpOutputs;

void ups_ocp_init(UpsOcpRegisters* regs);
UpsOcpOutputs ups_ocp_step(const UpsOcpConfig* cfg, UpsOcpRegisters* regs, UpsOcpInputs raw_in);

#endif
