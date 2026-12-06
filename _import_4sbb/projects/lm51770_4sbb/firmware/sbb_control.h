#ifndef SBB_CONTROL_H
#define SBB_CONTROL_H

typedef enum {
    SBB_MODE_IDLE = 0,
    SBB_MODE_CHARGE = 1,
    SBB_MODE_DISCHARGE = 2
} SbbMode;

typedef enum {
    SBB_REGION_IDLE = 0,
    SBB_REGION_BUCK = 1,
    SBB_REGION_BUCK_BOOST = 2,
    SBB_REGION_BOOST = 3
} SbbRegion;

typedef struct {
    double switching_frequency_hz;
    double sample_period_s;
    double bus_nominal_voltage_v;
    double bus_min_voltage_v;
    double bus_max_voltage_v;
    double battery_nominal_voltage_v;
    double battery_min_voltage_v;
    double battery_max_voltage_v;
    double charge_voltage_target_v;
    double charge_current_limit_a;
    double discharge_voltage_target_v;
    double discharge_current_limit_a;
    double minimum_duty;
    double maximum_duty;
    double buck_boost_transition_margin;
    double voltage_kp;
    double voltage_ki;
    double current_kp;
    double current_ki;
    double duty_saturation_tolerance;
    int mcu_quantize_enabled;
    int adc_bits;
    double adc_current_full_scale_a;
    double adc_voltage_full_scale_v;
    int pwm_bits;
} SbbConfig;

typedef struct {
    int initialized;
    int mode;
    int region;
    double v_integrator;
    double i_integrator;
    double duty_buck;
    double duty_boost;
    double prev_vbus_v;
    double prev_vbat_v;
    double prev_il_a;
} SbbRegisters;

typedef struct {
    double vbus_v;
    double vbat_v;
    double il_a;
    double ibus_a;
    double ibat_a;
    double mode_cmd;
    double enable_cmd;
} SbbInputs;

typedef struct {
    double duty_buck;
    double duty_boost;
    double enable;
    double mode;
    double region;
    double iref_a;
} SbbOutputs;

void sbb_init(SbbRegisters* regs);
SbbOutputs sbb_step(const SbbConfig* cfg, SbbRegisters* regs, SbbInputs raw_in);

#endif
