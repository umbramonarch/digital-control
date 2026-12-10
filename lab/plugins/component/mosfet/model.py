from lab.core.schema import ComponentProfile, SpecModel


def evaluate_mosfet(spec: SpecModel, profile: ComponentProfile, temp_c: float) -> dict[str, float]:
    temps = spec.thermal.temperatures_c
    t_low = temps[0]
    t_high = temps[-1]
    r_on = _interp(profile.rds_on_25c_ohm, profile.rds_on_70c_ohm, temp_c, t_low, t_high)
    return {
        "rds_on_ohm": r_on,
        "gate_rise_s": profile.gate_rise_s,
    }


def _interp(val_low: float, val_high: float, temp_c: float, t_low: float, t_high: float) -> float:
    if t_high <= t_low:
        return val_low
    frac = (temp_c - t_low) / (t_high - t_low)
    return val_low + frac * (val_high - val_low)
