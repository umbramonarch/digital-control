#include "classifier.h"
#include <math.h>

double ocp_estimate_load_current(
    const OcpClassifierConfig* cfg,
    double i_meas_a,
    double prev_i_a,
    double vin_meas_v,
    double prev_vin_v,
    double vout_meas_v,
    double prev_vout_v
) {
    double vin_avg = 0.5 * (vin_meas_v + prev_vin_v);
    double i_avg = 0.5 * (i_meas_a + prev_i_a);
    double dvout = vout_meas_v - prev_vout_v;
    double icap = (cfg->output_capacitance_f / cfg->sample_period_s) * dvout;
    double vout_avg = fmax(0.5 * (vout_meas_v + prev_vout_v), cfg->class_voltage_floor_v);
    return vin_avg * fmax(i_avg - icap, 0.0) / vout_avg;
}

OcpInputBand ocp_classify_band(
    const OcpClassifierConfig* cfg,
    double i_meas_a,
    double i_att_a,
    double vout_meas_v
) {
    if (i_att_a >= cfg->class_one_current_a || vout_meas_v < cfg->class_voltage_floor_v) {
        return OCP_BAND_CLASS_1;
    }
    if (i_att_a >= cfg->class_two_current_a) {
        return OCP_BAND_CLASS_2;
    }
    if (i_meas_a >= cfg->trip_current_a || i_att_a >= cfg->trip_current_a) {
        return OCP_BAND_CLASS_3;
    }
    if (i_meas_a >= cfg->release_current_a) {
        return OCP_BAND_HYSTERESIS;
    }
    return OCP_BAND_BELOW_RELEASE;
}
