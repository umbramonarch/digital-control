import math
from dataclasses import dataclass
from lab.core.schema import ComponentProfile, SpecModel


@dataclass(frozen=True)
class EquationRecord:
    symbol: str
    label: str
    latex: str
    value: float
    unit: str


@dataclass(frozen=True)
class OperatingPointSizing:
    vin_v: float
    vout_v: float
    iout_a: float
    temp_c: float
    duty: float
    delta_il_a: float
    il_peak_a: float
    il_rms_a: float
    delta_vout_v: float
    cin_rms_a: float
    switch_rms_a: float
    diode_avg_a: float
    diode_rms_a: float
    shunt_power_w: float
    equations: list[EquationRecord]


def compute_sizing(
    spec: SpecModel,
    profile: ComponentProfile,
    vin_v: float,
    iout_a: float,
    temp_c: float,
    vout_target_v: float | None = None,
) -> OperatingPointSizing:
    temps = spec.thermal.temperatures_c
    t_low = temps[0]
    t_high = temps[-1]
    r_dcr = _dcr_at_temp(profile, temp_c, t_low)
    r_on = _interp_temp(profile.rds_on_25c_ohm, profile.rds_on_70c_ohm, temp_c, t_low, t_high)
    v_f = _interp_temp(profile.diode_vf_25c_v, profile.diode_vf_70c_v, temp_c, t_low, t_high)
    r_d = _interp_temp(profile.diode_rd_25c_ohm, profile.diode_rd_70c_ohm, temp_c, t_low, t_high)
    c_esr = _interp_temp(profile.cout_esr_25c_ohm, profile.cout_esr_70c_ohm, temp_c, t_low, t_high)
    r_sh = profile.r_shunt_ohm

    fsw = spec.power_stage.fsw_hz
    l_h = profile.l_out_h
    c_f = profile.cout_f
    max_d = spec.output.max_duty

    if vout_target_v is None:
        duty = max_d
        r_drop = r_dcr + r_sh + duty * r_on + (1.0 - duty) * r_d
        vout_v = max(0.0, duty * vin_v - (1.0 - duty) * v_f - iout_a * r_drop)
    else:
        vout_v = max(0.0, vout_target_v)
        denom = max(vin_v + v_f - iout_a * (r_on - r_d), 0.5)
        raw_d = (vout_v + v_f + iout_a * (r_dcr + r_sh + r_d)) / denom
        duty = min(max(raw_d, 0.0), max_d)

    delta_il = max(0.0, (vin_v - vout_v) * duty / (l_h * fsw))
    il_peak = iout_a + 0.5 * delta_il
    il_rms = math.sqrt(iout_a * iout_a + (delta_il * delta_il) / 12)
    delta_vout = delta_il / (8 * fsw * c_f) + delta_il * c_esr
    cin_rms = math.sqrt(duty * (1.0 - duty) * iout_a * iout_a + duty * (delta_il * delta_il) / 12)
    sw_rms = math.sqrt(duty * (iout_a * iout_a + (delta_il * delta_il) / 12))
    d_avg = (1.0 - duty) * iout_a
    d_rms = math.sqrt((1.0 - duty) * (iout_a * iout_a + (delta_il * delta_il) / 12))
    p_shunt = il_rms * il_rms * r_sh

    eqs = [
        EquationRecord(
            symbol="D",
            label="Operating duty cycle",
            latex=r"D = \min\!\left(\frac{V_{out} + V_F + I_{out}(R_{DCR}+R_{sh}+R_D)}{V_{in} + V_F - I_{out}(R_{on}-R_D)},\, D_{\max}\right)",
            value=duty,
            unit="-",
        ),
        EquationRecord(
            symbol="V_out",
            label="Steady-state output voltage",
            latex=r"V_{out} = D\,V_{in} - (1-D)V_F - I_{out}\,r_{eq}(T)",
            value=vout_v,
            unit="V",
        ),
        EquationRecord(
            symbol="Delta_iL",
            label="Inductor peak-to-peak ripple current",
            latex=r"\Delta i_L = \frac{(V_{in} - V_{out})\,D}{L\,f_{sw}}",
            value=delta_il,
            unit="A",
        ),
        EquationRecord(
            symbol="I_L_pk",
            label="Peak inductor and switch current",
            latex=r"I_{L,pk} = I_{out} + \frac{\Delta i_L}{2}",
            value=il_peak,
            unit="A",
        ),
        EquationRecord(
            symbol="I_L_rms",
            label="Inductor and shunt RMS current",
            latex=r"I_{L,rms} = \sqrt{I_{out}^2 + \frac{\Delta i_L^2}{12}}",
            value=il_rms,
            unit="A",
        ),
        EquationRecord(
            symbol="Delta_Vout",
            label="Output voltage ripple (capacitive + ESR)",
            latex=r"\Delta V_{out} = \frac{\Delta i_L}{8\,f_{sw}\,C_{out}} + \Delta i_L\,r_C(T)",
            value=delta_vout,
            unit="V",
        ),
        EquationRecord(
            symbol="I_Cin_rms",
            label="Input capacitor RMS ripple current",
            latex=r"I_{C_{in},rms} = \sqrt{D(1-D)I_{out}^2 + D\frac{\Delta i_L^2}{12}}",
            value=cin_rms,
            unit="A",
        ),
        EquationRecord(
            symbol="I_Q_rms",
            label="High-side MOSFET RMS current",
            latex=r"I_{Q,rms} = \sqrt{D\left(I_{out}^2 + \frac{\Delta i_L^2}{12}\right)}",
            value=sw_rms,
            unit="A",
        ),
        EquationRecord(
            symbol="I_D_avg",
            label="Freewheeling diode average current",
            latex=r"I_{D,avg} = (1-D)\,I_{out}",
            value=d_avg,
            unit="A",
        ),
        EquationRecord(
            symbol="P_shunt",
            label="Current-sense shunt dissipation",
            latex=r"P_{shunt} = I_{L,rms}^2\,R_{sh}",
            value=p_shunt,
            unit="W",
        ),
    ]

    return OperatingPointSizing(
        vin_v=vin_v,
        vout_v=vout_v,
        iout_a=iout_a,
        temp_c=temp_c,
        duty=duty,
        delta_il_a=delta_il,
        il_peak_a=il_peak,
        il_rms_a=il_rms,
        delta_vout_v=delta_vout,
        cin_rms_a=cin_rms,
        switch_rms_a=sw_rms,
        diode_avg_a=d_avg,
        diode_rms_a=d_rms,
        shunt_power_w=p_shunt,
        equations=eqs,
    )


def _dcr_at_temp(profile: ComponentProfile, temp_c: float, t_ref: float) -> float:
    return profile.l_dcr_25c_ohm * (1.0 + profile.l_tempco_per_k * (temp_c - t_ref))


def _interp_temp(val_low: float, val_high: float, temp_c: float, t_low: float, t_high: float) -> float:
    if t_high <= t_low:
        return val_low
    frac = (temp_c - t_low) / (t_high - t_low)
    return val_low + frac * (val_high - val_low)
