#include "sbb_control.h"
#include <math.h>

static double sbb_clamp(double value, double low, double high) {
    if (value < low) {
        return low;
    }
    if (value > high) {
        return high;
    }
    return value;
}

static double sbb_quantize(double value, double min_val, double max_val, int bits) {
    double clamped = sbb_clamp(value, min_val, max_val);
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

void sbb_init(SbbRegisters* regs) {
    regs->initialized = 0;
    regs->mode = SBB_MODE_IDLE;
    regs->region = SBB_REGION_IDLE;
    regs->v_integrator = 0.0;
    regs->i_integrator = 0.0;
    regs->duty_buck = 0.0;
    regs->duty_boost = 0.0;
    regs->prev_vbus_v = 0.0;
    regs->prev_vbat_v = 0.0;
    regs->prev_il_a = 0.0;
}

SbbOutputs sbb_step(const SbbConfig* cfg, SbbRegisters* regs, SbbInputs raw_in) {
    SbbInputs in = raw_in;
    SbbOutputs out;
    int enabled;
    int mode_next;
    int region_next;
    double v_src;
    double v_dst;
    double v_ref;
    double i_lim;
    double i_meas;
    double v_src_floor;
    double v_src_safe;
    double ratio;
    double margin;
    double v_err;
    double v_unsat;
    double iref_a;
    double v_integ_next;
    double i_err;
    double u_unsat;
    double u_ctrl;
    double i_integ_next;
    double d_min;
    double d_max;
    double d_buck;
    double d_boost;
    double d_bb_buck;
    double d_bb_boost_ff;
    double d_boost_ff;
    double d_boost_floor;
    double i_l_lim;
    double d_boost_scale;

    if (cfg->mcu_quantize_enabled) {
        in.vbus_v = sbb_quantize(raw_in.vbus_v, 0.0, cfg->adc_voltage_full_scale_v, cfg->adc_bits);
        in.vbat_v = sbb_quantize(raw_in.vbat_v, 0.0, cfg->adc_voltage_full_scale_v, cfg->adc_bits);
        in.il_a = sbb_quantize(raw_in.il_a, -cfg->adc_current_full_scale_a, cfg->adc_current_full_scale_a, cfg->adc_bits);
        in.ibus_a = sbb_quantize(raw_in.ibus_a, -cfg->adc_current_full_scale_a, cfg->adc_current_full_scale_a, cfg->adc_bits);
        in.ibat_a = sbb_quantize(raw_in.ibat_a, -cfg->adc_current_full_scale_a, cfg->adc_current_full_scale_a, cfg->adc_bits);
    }

    (void)in.ibus_a;
    (void)in.ibat_a;

    if (!regs->initialized) {
        regs->prev_vbus_v = in.vbus_v;
        regs->prev_vbat_v = in.vbat_v;
        regs->prev_il_a = in.il_a;
        regs->initialized = 1;
    }

    enabled = (in.enable_cmd > 0.5 && in.mode_cmd > 0.5) ? 1 : 0;
    if (!enabled) {
        regs->mode = SBB_MODE_IDLE;
        regs->region = SBB_REGION_IDLE;
        regs->v_integrator = 0.0;
        regs->i_integrator = 0.0;
        regs->duty_buck = 0.0;
        regs->duty_boost = 0.0;
        regs->prev_vbus_v = in.vbus_v;
        regs->prev_vbat_v = in.vbat_v;
        regs->prev_il_a = in.il_a;
        out.duty_buck = 0.0;
        out.duty_boost = 0.0;
        out.enable = 0.0;
        out.mode = (double)SBB_MODE_IDLE;
        out.region = (double)SBB_REGION_IDLE;
        out.iref_a = 0.0;
        return out;
    }

    mode_next = (in.mode_cmd >= 1.5) ? SBB_MODE_DISCHARGE : SBB_MODE_CHARGE;
    if (regs->mode != mode_next) {
        regs->v_integrator = 0.0;
        regs->i_integrator = 0.0;
    }

    if (mode_next == SBB_MODE_CHARGE) {
        v_src = in.vbus_v;
        v_dst = in.vbat_v;
        v_ref = cfg->charge_voltage_target_v;
        i_lim = cfg->charge_current_limit_a;
        i_meas = in.il_a;
        v_src_floor = fmax(cfg->bus_min_voltage_v * 0.25, 1.0);
    } else {
        v_src = in.vbat_v;
        v_dst = in.vbus_v;
        v_ref = cfg->discharge_voltage_target_v;
        i_lim = cfg->discharge_current_limit_a;
        i_meas = -in.il_a;
        v_src_floor = fmax(cfg->battery_min_voltage_v * 0.25, 1.0);
    }

    v_src_safe = fmax(v_src, v_src_floor);
    ratio = v_dst / v_src_safe;
    margin = cfg->buck_boost_transition_margin;

    if (ratio < 1.0 - margin) {
        region_next = SBB_REGION_BUCK;
    } else if (ratio > 1.0 + margin) {
        region_next = SBB_REGION_BOOST;
    } else {
        region_next = SBB_REGION_BUCK_BOOST;
    }

    d_boost_scale = sbb_clamp(1.0 - regs->duty_boost, 0.25, 1.0);
    i_l_lim = i_lim / d_boost_scale;

    v_err = v_ref - v_dst;
    v_unsat = cfg->voltage_kp * v_err + cfg->voltage_ki * regs->v_integrator;
    iref_a = sbb_clamp(v_unsat, 0.0, i_l_lim);
    if ((v_unsat > i_l_lim && v_err > 0.0) || (v_unsat < 0.0 && v_err < 0.0)) {
        v_integ_next = regs->v_integrator;
    } else {
        v_integ_next = regs->v_integrator + v_err * cfg->sample_period_s;
    }

    i_err = iref_a - i_meas;
    u_unsat = cfg->current_kp * i_err + cfg->current_ki * regs->i_integrator;
    u_ctrl = sbb_clamp(u_unsat, -0.5, 0.5);
    if ((u_unsat > 0.5 && i_err > 0.0) || (u_unsat < -0.5 && i_err < 0.0)) {
        i_integ_next = regs->i_integrator;
    } else {
        i_integ_next = regs->i_integrator + i_err * cfg->sample_period_s;
    }

    d_min = cfg->minimum_duty;
    d_max = cfg->maximum_duty;

    if (region_next == SBB_REGION_BUCK) {
        d_buck = sbb_clamp(ratio + u_ctrl, d_min, d_max);
        d_boost = 0.0;
    } else if (region_next == SBB_REGION_BUCK_BOOST) {
        d_bb_buck = sbb_clamp(d_max - margin, 0.5, d_max);
        d_bb_boost_ff = 1.0 - (d_bb_buck / fmax(ratio, 0.5));
        d_buck = sbb_clamp(d_bb_buck + 0.5 * u_ctrl, d_min, d_max);
        d_boost = sbb_clamp(d_bb_boost_ff + 0.5 * u_ctrl, 0.0, d_max);
    } else {
        d_boost_ff = 1.0 - (1.0 / fmax(ratio, 1.0));
        d_boost_floor = (d_min > 0.0) ? d_min : fmax(0.5 * margin, cfg->duty_saturation_tolerance);
        d_buck = d_max;
        d_boost = sbb_clamp(d_boost_ff + u_ctrl, d_boost_floor, d_max);
    }

    if (cfg->mcu_quantize_enabled) {
        d_buck = sbb_quantize(d_buck, 0.0, 1.0, cfg->pwm_bits);
        d_boost = sbb_quantize(d_boost, 0.0, 1.0, cfg->pwm_bits);
    }

    regs->mode = mode_next;
    regs->region = region_next;
    regs->v_integrator = v_integ_next;
    regs->i_integrator = i_integ_next;
    regs->duty_buck = d_buck;
    regs->duty_boost = d_boost;
    regs->prev_vbus_v = in.vbus_v;
    regs->prev_vbat_v = in.vbat_v;
    regs->prev_il_a = in.il_a;

    out.duty_buck = d_buck;
    out.duty_boost = d_boost;
    out.enable = 1.0;
    out.mode = (double)mode_next;
    out.region = (double)region_next;
    out.iref_a = iref_a;
    return out;
}
