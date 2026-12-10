#include "adc.h"
#include <math.h>

double ocp_adc_quantize(double value, double min_val, double max_val, int bits, int enabled) {
    double clamped = fmin(fmax(value, min_val), max_val);
    double span = max_val - min_val;
    int safe_bits;
    double steps;
    double normalized;
    if (!enabled || span <= 0.0 || bits <= 0) {
        return clamped;
    }
    safe_bits = bits > 30 ? 30 : bits;
    steps = ldexp(1.0, safe_bits) - 1.0;
    normalized = (clamped - min_val) / span;
    return min_val + (floor(normalized * steps + 0.5) / steps) * span;
}
