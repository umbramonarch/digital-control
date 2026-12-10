#include "dc_ups_sscb_control.h"
#include <math.h>

static double ups_ocp_quantize(double value, double min_val, double max_val, int bits) {
    double clamped = fmin(fmax(value, min_val), max_val);
    double span = max_val - min_val;
    int safe_bits;
    double steps;
    double normalized;
    if (span <= 0.0 || bits <= 0) {
        return clamped;
    }
    safe_bits = bits > 30 ? 30 : bits;
    steps = ldexp(1.0, safe_bits) - 1.0;
    normalized = (clamped - min_val) / span;
    return min_val + (floor(normalized * steps + 0.5) / steps) * span;
}

void ups_ocp_init(UpsOcpRegisters* regs) {
    regs->primed = 0;
    regs->mains_present = 0;
    regs->state = OCP_STATE_NORMAL;
    regs->phase = OCP_PHASE_INACTIVE;
    regs->fault_class = 0;
    regs->trip_timer_s = 0.0;
    regs->state_timer_s = 0.0;
    regs->recovery_timer_s = 0.0;
    regs->integrator = 0.0;
    regs->duty = 1.0;
    regs->prev_i_a = 0.0;
    regs->prev_vbus_v = 0.0;
    regs->prev_vout_v = 0.0;
    regs->vout_filt_v = 0.0;
}

UpsOcpOutputs ups_ocp_step(const UpsOcpConfig* cfg, UpsOcpRegisters* regs, UpsOcpInputs raw_in) {
    UpsOcpInputs in = raw_in;
    UpsOcpOutputs out;
    double vbus_avg;
    double i_avg;
    double dvout;
    double icap;
    double vout_avg;
    double i_att_a;
    int cur_state;
    int cur_phase;
    int cur_class;
    double cur_trip_t;
    double cur_state_t;
    double cur_rec_t;
    double cur_integ;
    double cur_duty;
    int class_meas;
    int trip;
    int fresh;
    int active;
    int limiting;
    double tdet_eval;
    int classify_now;
    int class_next;
    int class_eff;
    double total1;
    double total2;
    double total3;
    int phase_next;
    int state_next;
    int rec_clear;
    double trip_t_next;
    double state_t_next;
    double rec_t_next;
    double iref_a;
    int mains_present;
    double vbat_safe;
    double p_sbb_avail;
    double droop_scale;
    double vout_eff;
    double i_fold_cap;
    int vbus_hold;
    double enable;
    double err;
    double vin_safe;
    double ff;
    double unsat;
    int freeze;
    double integ_next;
    double pi_clamped;
    double softduty;
    double duty_next;
    double out_duty;
    double dtrk_sel;
    double sync_active;

    if (cfg->mcu_quantize_enabled) {
        in.i_meas_a = ups_ocp_quantize(raw_in.i_meas_a, 0.0, cfg->adc_current_full_scale_a, cfg->adc_bits);
        in.vbus_meas_v = ups_ocp_quantize(raw_in.vbus_meas_v, 0.0, cfg->adc_voltage_full_scale_v, cfg->adc_bits);
        in.vout_meas_v = ups_ocp_quantize(raw_in.vout_meas_v, 0.0, cfg->adc_voltage_full_scale_v, cfg->adc_bits);
        in.vbat_meas_v = ups_ocp_quantize(raw_in.vbat_meas_v, 0.0, cfg->adc_voltage_full_scale_v, cfg->adc_bits);
        in.v_mains_sense_v = ups_ocp_quantize(raw_in.v_mains_sense_v, 0.0, cfg->adc_voltage_full_scale_v, cfg->adc_bits);
    }

    if (!regs->primed) {
        regs->prev_i_a = in.i_meas_a;
        regs->prev_vbus_v = in.vbus_meas_v;
        regs->prev_vout_v = in.vout_meas_v;
        regs->vout_filt_v = in.vout_meas_v;
        regs->mains_present = (in.v_mains_sense_v >= cfg->mains_present_threshold_v) ? 1 : 0;
        if (in.vbus_meas_v < cfg->minimum_input_voltage_v) {
            regs->state = OCP_STATE_SOFT_START;
            regs->duty = 0.0;
            regs->state_timer_s = 0.0;
        }
        regs->primed = 1;
    } else {
        regs->vout_filt_v += cfg->vout_filter_alpha * (in.vout_meas_v - regs->vout_filt_v);
    }

    vbus_avg = 0.5 * (in.vbus_meas_v + regs->prev_vbus_v);
    i_avg = 0.5 * (in.i_meas_a + regs->prev_i_a);
    dvout = in.vout_meas_v - regs->prev_vout_v;
    icap = (cfg->output_capacitance_f / cfg->sample_period_s) * dvout;
    vout_avg = fmax(0.5 * (in.vout_meas_v + regs->prev_vout_v), cfg->classification_voltage_floor_v);
    i_att_a = vbus_avg * fmax(i_avg - icap, 0.0) / vout_avg;

    cur_state = regs->state;
    cur_phase = regs->phase;
    cur_class = regs->fault_class;
    cur_trip_t = regs->trip_timer_s;
    cur_state_t = regs->state_timer_s;
    cur_rec_t = regs->recovery_timer_s;
    cur_integ = regs->integrator;
    cur_duty = regs->duty;

    class_meas = (i_att_a >= cfg->classification_class_one_current_a)
        ? 1
        : ((i_att_a >= cfg->classification_class_two_current_a) ? 2 : 3);
    trip = ((in.i_meas_a >= cfg->trip_current_a && regs->prev_i_a >= cfg->trip_current_a)
        || (in.i_meas_a >= cfg->classification_class_two_current_a)) ? 1 : 0;
    vbus_hold = ((cur_state == OCP_STATE_SOFT_START)
        && (in.vbus_meas_v < cfg->minimum_input_voltage_v
            || (cur_state_t <= 0.0 && in.vbus_meas_v < cfg->vbus_droop_start_v))) ? 1 : 0;
    fresh = ((cur_state == OCP_STATE_NORMAL || (cur_state == OCP_STATE_SOFT_START && !vbus_hold)) && trip) ? 1 : 0;
    active = (cur_state == OCP_STATE_CLASSIFY || cur_state == OCP_STATE_CLASS_TWO || cur_state == OCP_STATE_CLASS_THREE || cur_state == OCP_STATE_RECOVERY_PENDING) ? 1 : 0;
    limiting = (cur_state == OCP_STATE_CLASSIFY || cur_state == OCP_STATE_CLASS_TWO || cur_state == OCP_STATE_CLASS_THREE) ? 1 : 0;

    tdet_eval = fmax(cfg->detection_window_s - cfg->sample_period_s, 0.0);
    classify_now = (cur_state == OCP_STATE_CLASSIFY && cur_class == 0 && cur_state_t >= tdet_eval) ? 1 : 0;
    class_next = fresh ? 0 : (classify_now ? class_meas : cur_class);
    class_eff = classify_now ? class_meas : cur_class;

    total1 = cfg->phase_one_duration_s + cfg->phase_two_duration_s + cfg->phase_three_duration_s;
    total2 = cfg->detection_window_s + cfg->phase_two_duration_s + cfg->phase_three_duration_s;
    total3 = cfg->detection_window_s + cfg->phase_three_duration_s;

    if (active) {
        if (class_eff == 1) {
            if (cur_trip_t >= total1) {
                phase_next = OCP_PHASE_COMPLETE;
            } else if (cur_trip_t < cfg->phase_one_duration_s) {
                phase_next = OCP_PHASE_ONE;
            } else if (cur_trip_t < cfg->phase_one_duration_s + cfg->phase_two_duration_s) {
                phase_next = OCP_PHASE_TWO;
            } else {
                phase_next = OCP_PHASE_THREE;
            }
        } else if (class_eff == 2) {
            if (cur_trip_t >= total2) {
                phase_next = OCP_PHASE_COMPLETE;
            } else if (cur_trip_t < cfg->detection_window_s) {
                phase_next = OCP_PHASE_ONE;
            } else if (cur_trip_t < cfg->detection_window_s + cfg->phase_two_duration_s) {
                phase_next = OCP_PHASE_TWO;
            } else {
                phase_next = OCP_PHASE_THREE;
            }
        } else if (class_eff == 3) {
            if (cur_trip_t >= total3) {
                phase_next = OCP_PHASE_COMPLETE;
            } else if (cur_trip_t < cfg->detection_window_s) {
                phase_next = OCP_PHASE_ONE;
            } else {
                phase_next = OCP_PHASE_THREE;
            }
        } else {
            phase_next = OCP_PHASE_ONE;
        }
    } else if (cur_state == OCP_STATE_LATCHOFF) {
        phase_next = OCP_PHASE_COMPLETE;
    } else {
        phase_next = OCP_PHASE_INACTIVE;
    }

    rec_clear = (cur_state == OCP_STATE_RECOVERY_PENDING && !trip && cfg->recovery_pending_clear_time_s > 0.0 && cur_state_t >= cfg->recovery_pending_clear_time_s) ? 1 : 0;

    if (fresh) {
        state_next = OCP_STATE_CLASSIFY;
    } else if (cur_state == OCP_STATE_NORMAL && in.vbus_meas_v < cfg->minimum_input_voltage_v) {
        state_next = OCP_STATE_SOFT_START;
    } else if (cur_state == OCP_STATE_LATCHOFF) {
        state_next = (cur_state_t >= cfg->recovery_off_duration_s) ? OCP_STATE_SOFT_START : OCP_STATE_LATCHOFF;
    } else if (cur_state == OCP_STATE_SOFT_START) {
        if (vbus_hold) {
            state_next = OCP_STATE_SOFT_START;
        } else if (trip) {
            state_next = OCP_STATE_CLASSIFY;
        } else if (cur_state_t >= cfg->soft_start_duration_s) {
            state_next = OCP_STATE_NORMAL;
        } else {
            state_next = OCP_STATE_SOFT_START;
        }
    } else if (active) {
        if (rec_clear) {
            state_next = OCP_STATE_NORMAL;
            phase_next = OCP_PHASE_INACTIVE;
            class_next = 0;
        } else if (phase_next == OCP_PHASE_COMPLETE) {
            state_next = OCP_STATE_LATCHOFF;
        } else if (cur_state == OCP_STATE_RECOVERY_PENDING) {
            state_next = trip ? phase_next : OCP_STATE_RECOVERY_PENDING;
        } else if (limiting && cur_rec_t >= cfg->recovery_release_time_s) {
            state_next = OCP_STATE_RECOVERY_PENDING;
        } else if (classify_now) {
            if (class_eff == 1) {
                state_next = OCP_STATE_CLASSIFY;
            } else if (class_eff == 2) {
                state_next = OCP_STATE_CLASS_TWO;
            } else {
                state_next = OCP_STATE_CLASS_THREE;
            }
        } else {
            state_next = phase_next;
        }
    } else {
        state_next = cur_state;
    }

    trip_t_next = (fresh || rec_clear) ? 0.0 : (active ? (cur_trip_t + cfg->sample_period_s) : cur_trip_t);
    state_t_next = vbus_hold ? 0.0 : ((cur_state == state_next) ? (cur_state_t + cfg->sample_period_s) : 0.0);
    rec_t_next = (limiting && (cur_duty >= cfg->maximum_duty - cfg->duty_saturation_tolerance) && (in.i_meas_a < cfg->release_current_a))
        ? (cur_rec_t + cfg->sample_period_s)
        : 0.0;

    iref_a = cfg->phase_three_current_a;
    if (active) {
        if (cur_phase == OCP_PHASE_ONE) {
            iref_a = cfg->phase_one_current_a;
        } else if (cur_phase == OCP_PHASE_TWO) {
            iref_a = cfg->phase_two_current_a;
        }
    }

    if (regs->mains_present) {
        mains_present = (in.v_mains_sense_v < cfg->mains_present_threshold_v) ? 0 : 1;
    } else {
        mains_present = (in.v_mains_sense_v >= (cfg->mains_present_threshold_v + cfg->mains_present_hysteresis_v)) ? 1 : 0;
    }
    if (cfg->battery_foldback_enabled && !mains_present && limiting) {
        vbat_safe = fmax(in.vbat_meas_v, 1.0);
        p_sbb_avail = vbat_safe * cfg->sbb_inductor_ocp_wca_a * cfg->sbb_foldback_efficiency * cfg->sbb_foldback_margin_factor - cfg->aux_power_reserve_w;
        p_sbb_avail = fmax(p_sbb_avail, 50.0);
        if (in.vbus_meas_v < cfg->vbus_droop_start_v) {
            double denom = fmax(cfg->vbus_droop_start_v - cfg->vbus_droop_floor_v, 0.5);
            double frac = (in.vbus_meas_v - cfg->vbus_droop_floor_v) / denom;
            if (frac < 0.0) {
                frac = 0.0;
            } else if (frac > 1.0) {
                frac = 1.0;
            }
            droop_scale = cfg->vbus_droop_min_scale + (1.0 - cfg->vbus_droop_min_scale) * frac;
            p_sbb_avail *= droop_scale;
        }
        vout_eff = fmax(regs->vout_filt_v, 0.0) + cfg->buck_sync_loss_v;
        i_fold_cap = p_sbb_avail / fmax(vout_eff, 0.5);
        if (i_fold_cap < iref_a) {
            iref_a = i_fold_cap;
        }
    }
    (void)in.v_imon_v;
    (void)in.v_nflt_v;

    enable = (cur_state == OCP_STATE_LATCHOFF || vbus_hold) ? 0.0 : 1.0;

    err = iref_a - in.i_meas_a;
    vin_safe = fmax(in.vbus_meas_v, cfg->minimum_input_voltage_v);
    ff = in.vout_meas_v / vin_safe;
    unsat = ff + (cfg->proportional_gain * err + cfg->integral_gain * cur_integ) * cfg->nominal_input_voltage_v / vin_safe;
    freeze = ((unsat > cfg->maximum_duty && err > 0.0) || (unsat < 0.0 && err < 0.0)) ? 1 : 0;
    integ_next = limiting ? (freeze ? cur_integ : (cur_integ + err * cfg->sample_period_s)) : 0.0;
    pi_clamped = fmin(fmax(unsat, 0.0), cfg->maximum_duty);
    softduty = fmin(cfg->maximum_duty, cfg->maximum_duty * cur_state_t / cfg->soft_start_duration_s);

    if (cur_state == OCP_STATE_LATCHOFF || vbus_hold || (cur_state == OCP_STATE_NORMAL && state_next == OCP_STATE_SOFT_START)) {
        duty_next = 0.0;
    } else if (cur_state == OCP_STATE_SOFT_START) {
        duty_next = softduty;
    } else if (limiting) {
        duty_next = pi_clamped;
    } else {
        duty_next = 1.0;
    }

    if (cfg->mcu_quantize_enabled) {
        duty_next = ups_ocp_quantize(duty_next, 0.0, 1.0, cfg->pwm_bits);
    }

    out_duty = vbus_hold ? 0.0 : cur_duty;
    if (cfg->mcu_quantize_enabled) {
        out_duty = ups_ocp_quantize(out_duty, 0.0, 1.0, cfg->pwm_bits);
    }

    dtrk_sel = mains_present ? 1.0 : 2.0;
    sync_active = (cur_state == OCP_STATE_CLASSIFY || cur_state == OCP_STATE_CLASS_TWO || cur_state == OCP_STATE_CLASS_THREE || (cur_state == OCP_STATE_SOFT_START && !vbus_hold)) ? 1.0 : 0.0;

    out.duty = out_duty;
    out.enable = enable;
    out.state = (double)cur_state;
    out.phase = (double)cur_phase;
    out.iref_a = iref_a;
    out.i_att_a = i_att_a;
    out.dtrk_sel = dtrk_sel;
    out.sync_active = sync_active;

    regs->mains_present = mains_present;
    regs->state = state_next;
    regs->phase = phase_next;
    regs->fault_class = class_next;
    regs->trip_timer_s = trip_t_next;
    regs->state_timer_s = state_t_next;
    regs->recovery_timer_s = rec_t_next;
    regs->integrator = integ_next;
    regs->duty = duty_next;
    regs->prev_i_a = in.i_meas_a;
    regs->prev_vbus_v = in.vbus_meas_v;
    regs->prev_vout_v = in.vout_meas_v;

    return out;
}
