from lab.core.schema import ComponentProfile, SpecModel


def evaluate_inductor(spec: SpecModel, profile: ComponentProfile, temp_c: float) -> dict[str, float]:
    t_low = spec.thermal.temperatures_c[0]
    r_dcr = profile.l_dcr_25c_ohm * (1.0 + profile.l_tempco_per_k * (temp_c - t_low))
    return {
        "l_out_h": profile.l_out_h,
        "r_dcr_ohm": r_dcr,
    }
