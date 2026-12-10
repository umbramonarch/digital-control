#ifndef BUCK_CLASSIFIER_H
#define BUCK_CLASSIFIER_H

#include "../fault_fsm/fault_fsm_table.h"

typedef struct {
    double trip_current_a;
    double release_current_a;
    double class_one_current_a;
    double class_two_current_a;
    double class_voltage_floor_v;
    double output_capacitance_f;
    double sample_period_s;
} OcpClassifierConfig;

double ocp_estimate_load_current(
    const OcpClassifierConfig* cfg,
    double i_meas_a,
    double prev_i_a,
    double vin_meas_v,
    double prev_vin_v,
    double vout_meas_v,
    double prev_vout_v
);

OcpInputBand ocp_classify_band(
    const OcpClassifierConfig* cfg,
    double i_meas_a,
    double i_att_a,
    double vout_meas_v
);

#endif
