from lab.core.schema import ComponentProfile, SpecModel


def evaluate_capacitor(spec: SpecModel, profile: ComponentProfile, temp_c: float) -> dict[str, float]:
    temps = spec.thermal.temperatures_c
    t_low = temps[0]
    t_high = temps[-1]
    return {
        "cin_f": profile.cin_f,
        "cin_esr_ohm": profile.cin_esr_ohm,
        "cout_f": profile.cout_f,
        "cout_esr_ohm": _interp(profile.cout_esr_25c_ohm, profile.cout_esr_70c_ohm, temp_c, t_low, t_high),
    }


def _interp(val_low: float, val_high: float, temp_c: float, t_low: float, t_high: float) -> float:
    if t_high <= t_low:
        return val_low
    frac = (temp_c - t_low) / (t_high - t_low)
    return val_low + frac * (val_high - val_low)
