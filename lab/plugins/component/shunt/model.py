from lab.core.schema import ComponentProfile, SpecModel


def evaluate_shunt(spec: SpecModel, profile: ComponentProfile, temp_c: float) -> dict[str, float]:
    return {
        "r_shunt_ohm": profile.r_shunt_ohm,
        "l_shunt_h": profile.l_shunt_h,
    }
