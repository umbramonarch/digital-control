#include "ocp_app.h"
#include "../io/adc.h"
#include "../io/pwm.h"
#include "../classifier/classifier.h"
#include "../current_loop/current_loop.h"
#include "../soft_start/soft_start.h"
#include <math.h>

static int is_limiting_state(int state) {
    return state == OCP_STATE_PHASE1 || state == OCP_STATE_PHASE2 || state == OCP_STATE_PHASE3;
}

void ocp_init(OcpRegisters* regs) {
    regs->primed = 0;
    ocp_fsm_init(&regs->fsm);
    regs->integrator = 0.0;
    regs->duty = 0.0;
    regs->prev_duty = 0.0;
    regs->prev_enable = 0.0;
    regs->prev_prev_enable = 0.0;
    regs->i_est_a = 0.0;
    regs->prev_i_est_a = 0.0;
    regs->pullback_active = 0;
    regs->prev_i_a = 0.0;
    regs->prev_vin_v = 0.0;
    regs->prev_vout_v = 0.0;
}

OcpOutputs ocp_step(const OcpConfig* cfg, OcpRegisters* regs, OcpInputs raw_in) {
    OcpInputs in = raw_in;
    OcpClassifierConfig cls_cfg;
    OcpLoopConfig loop_cfg;
    double i_att_a;
    OcpInputBand band;
    int prev_state;
    int cur_state;
    int limiting;
    double iref_a;
    double enable;
    double duty_cmd;
    OcpOutputs out;

    in.i_meas_a = ocp_adc_quantize(raw_in.i_meas_a, 0.0, cfg->adc_current_full_scale_a, cfg->adc_bits, cfg->mcu_quantize_enabled);
    in.vin_meas_v = ocp_adc_quantize(raw_in.vin_meas_v, 0.0, cfg->adc_voltage_full_scale_v, cfg->adc_bits, cfg->mcu_quantize_enabled);
    in.vout_meas_v = ocp_adc_quantize(raw_in.vout_meas_v, 0.0, cfg->adc_voltage_full_scale_v, cfg->adc_bits, cfg->mcu_quantize_enabled);

    loop_cfg.kp = cfg->proportional_gain;
    loop_cfg.ki = cfg->integral_gain;
    loop_cfg.sample_period_s = cfg->sample_period_s;
    loop_cfg.inductance_h = cfg->output_inductance_h;
    loop_cfg.capacitance_f = cfg->output_capacitance_f;
    loop_cfg.nominal_input_voltage_v = cfg->nominal_input_voltage_v;
    loop_cfg.minimum_input_voltage_v = cfg->minimum_input_voltage_v;
    loop_cfg.maximum_duty = cfg->maximum_duty;
    loop_cfg.vout_ff_lead = cfg->vout_ff_lead;
    loop_cfg.vout_ff_dv_clamp_v = cfg->vout_ff_dv_clamp_v;
    loop_cfg.adc_desat_current_a = cfg->adc_desat_current_a;
    loop_cfg.pullback_delta_a = cfg->class_two_current_a;
    loop_cfg.voltage_floor_v = cfg->class_voltage_floor_v;
    loop_cfg.integ_duty_min = cfg->integ_duty_min;
    loop_cfg.integ_duty_max = cfg->integ_duty_max;
    loop_cfg.ff_diode_vf_v = cfg->ff_diode_vf_v;
    loop_cfg.ff_r_eq_ohm = cfg->ff_r_eq_ohm;
    loop_cfg.ff_r_cable_ohm = cfg->ff_r_cable_ohm;

    if (!regs->primed) {
        regs->prev_i_a = in.i_meas_a;
        regs->prev_vin_v = in.vin_meas_v;
        regs->prev_vout_v = in.vout_meas_v;
        regs->i_est_a = in.i_meas_a;
        regs->prev_i_est_a = in.i_meas_a;
        regs->primed = 1;
    } else {
        regs->prev_i_est_a = regs->i_est_a;
        regs->i_est_a = ocp_loop_observe_current(
            &loop_cfg,
            regs->i_est_a,
            in.i_meas_a,
            in.vin_meas_v,
            regs->prev_vin_v,
            in.vout_meas_v,
            regs->prev_vout_v,
            regs->prev_duty * regs->prev_prev_enable
        );
    }

    cls_cfg.trip_current_a = cfg->trip_current_a;
    cls_cfg.release_current_a = cfg->release_current_a;
    cls_cfg.class_one_current_a = cfg->class_one_current_a;
    cls_cfg.class_two_current_a = cfg->class_two_current_a;
    cls_cfg.class_voltage_floor_v = cfg->class_voltage_floor_v;
    cls_cfg.output_capacitance_f = cfg->output_capacitance_f;
    cls_cfg.sample_period_s = cfg->sample_period_s;

    i_att_a = ocp_estimate_load_current(
        &cls_cfg,
        in.i_meas_a,
        regs->prev_i_a,
        in.vin_meas_v,
        regs->prev_vin_v,
        in.vout_meas_v,
        regs->prev_vout_v
    );
    band = ocp_classify_band(&cls_cfg, in.i_meas_a, i_att_a, in.vout_meas_v);

    prev_state = regs->fsm.state;
    ocp_fsm_step(&regs->fsm, band, cfg->sample_period_s);
    cur_state = regs->fsm.state;
    limiting = is_limiting_state(cur_state);
    iref_a = OCP_STATE_IREF_A[cur_state];
    enable = OCP_STATE_PWM_ENABLED[cur_state] ? 1.0 : 0.0;

    if (limiting && cur_state != prev_state) {
        regs->integrator = ocp_loop_preload_integrator(
            &loop_cfg,
            iref_a,
            in.i_meas_a,
            in.vin_meas_v,
            in.vout_meas_v
        );
    }

    if (!OCP_STATE_PWM_ENABLED[cur_state]) {
        regs->pullback_active = 0;
        regs->integrator = 0.0;
        duty_cmd = 0.0;
    } else if (cur_state == OCP_STATE_SOFT_START) {
        regs->pullback_active = 0;
        regs->integrator = 0.0;
        duty_cmd = ocp_soft_start_duty(regs->fsm.state_ticks, cfg->sample_period_s, cfg->soft_start_duration_s, cfg->maximum_duty);
    } else if (limiting) {
        int high_surge = (cfg->adc_desat_current_a > 0.0 && in.i_meas_a >= cfg->adc_desat_current_a)
            || ((regs->i_est_a - iref_a) > loop_cfg.pullback_delta_a);
        int fast_vout = regs->pullback_active
            && (cfg->vout_ff_dv_clamp_v > 0.0)
            && (fabs(in.vout_meas_v - regs->prev_vout_v) > 2.0 * cfg->vout_ff_dv_clamp_v);
        if (high_surge || fast_vout) {
            regs->pullback_active = 1;
            duty_cmd = ocp_loop_pullback_step(
                &loop_cfg,
                iref_a,
                regs->i_est_a,
                regs->prev_i_est_a,
                in.vin_meas_v,
                in.vout_meas_v,
                regs->prev_vout_v,
                regs->duty * regs->prev_enable
            );
        } else {
            regs->pullback_active = 0;
            duty_cmd = ocp_loop_step(
                &loop_cfg,
                &regs->integrator,
                iref_a,
                in.i_meas_a,
                in.vin_meas_v,
                in.vout_meas_v,
                regs->prev_vout_v
            );
        }
    } else {
        regs->pullback_active = 0;
        regs->integrator = 0.0;
        duty_cmd = cfg->maximum_duty;
    }

    duty_cmd = ocp_pwm_quantize(duty_cmd, cfg->maximum_duty, cfg->pwm_bits, cfg->mcu_quantize_enabled);
    regs->prev_duty = regs->duty;
    regs->prev_prev_enable = regs->prev_enable;
    regs->prev_enable = enable;
    regs->duty = duty_cmd;
    regs->prev_i_a = in.i_meas_a;
    regs->prev_vin_v = in.vin_meas_v;
    regs->prev_vout_v = in.vout_meas_v;

    out.duty = duty_cmd;
    out.enable = enable;
    out.state = cur_state;
    out.fault_class = regs->fsm.fault_class;
    out.band = (int)band;
    out.iref_a = iref_a;
    out.i_att_a = i_att_a;
    return out;
}
