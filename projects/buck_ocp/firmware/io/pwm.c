#include "pwm.h"
#include <math.h>

double ocp_pwm_quantize(double duty, double max_duty, int bits, int enabled) {
    double clamped = fmin(fmax(duty, 0.0), max_duty);
    int safe_bits;
    double steps;
    if (!enabled || bits <= 0) {
        return clamped;
    }
    safe_bits = bits > 30 ? 30 : bits;
    steps = ldexp(1.0, safe_bits) - 1.0;
    return floor(clamped * steps + 0.5) / steps;
}
