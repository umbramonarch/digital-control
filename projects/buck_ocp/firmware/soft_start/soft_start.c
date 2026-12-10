#include "soft_start.h"
#include <math.h>

double ocp_soft_start_duty(int state_ticks, double sample_period_s, double duration_s, double max_duty) {
    double elapsed_s;
    double frac;
    if (duration_s <= 0.0) {
        return max_duty;
    }
    elapsed_s = ((double)state_ticks) * sample_period_s;
    frac = fmin(fmax(elapsed_s / duration_s, 0.0), 1.0);
    return max_duty * frac * frac * (3.0 - 2.0 * frac);
}
