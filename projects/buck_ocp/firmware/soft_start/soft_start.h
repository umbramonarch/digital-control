#ifndef BUCK_SOFT_START_H
#define BUCK_SOFT_START_H

double ocp_soft_start_duty(int state_ticks, double sample_period_s, double duration_s, double max_duty);

#endif
