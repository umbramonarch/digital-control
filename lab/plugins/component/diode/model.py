from lab.core.schema import ComponentProfile, SpecModel


def evaluate_diode(spec: SpecModel, profile: ComponentProfile, temp_c: float) -> dict[str, float]:
    temps = spec.thermal.temperatures_c
    t_low = temps[0]
    t_high = temps[-1]
    return {
        "vf_v": _interp(profile.diode_vf_25c_v, profile.diode_vf_70c_v, temp_c, t_low, t_high),
        "rd_ohm": _interp(profile.diode_rd_25c_ohm, profile.diode_rd_70c_ohm, temp_c, t_low, t_high),
    }


def _interp(val_low: float, val_high: float, temp_c: float, t_low: float, t_high: float) -> float:
    if t_high <= t_low:
        return val_low
    frac = (temp_c - t_low) / (t_high - t_low)
    return val_low + frac * (val_high - val_low)
