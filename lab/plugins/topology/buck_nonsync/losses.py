from dataclasses import dataclass
from lab.core.schema import ComponentProfile, SpecModel
from lab.plugins.topology.buck_nonsync.averaged import EquationRecord, OperatingPointSizing, _dcr_at_temp, _interp_temp


@dataclass(frozen=True)
class LossBreakdown:
    r_eq_ohm: float
    mosfet_cond_w: float
    mosfet_sw_w: float
    diode_cond_w: float
    inductor_dcr_w: float
    shunt_w: float
    cap_esr_w: float
    total_loss_w: float
    p_out_w: float
    efficiency_pct: float
    equations: list[EquationRecord]


def compute_losses(
    spec: SpecModel,
    profile: ComponentProfile,
    sizing: OperatingPointSizing,
) -> LossBreakdown:
    temps = spec.thermal.temperatures_c
    t_low = temps[0]
    t_high = temps[-1]
    temp_c = sizing.temp_c

    r_dcr = _dcr_at_temp(profile, temp_c, t_low)
    r_on = _interp_temp(profile.rds_on_25c_ohm, profile.rds_on_70c_ohm, temp_c, t_low, t_high)
    v_f = _interp_temp(profile.diode_vf_25c_v, profile.diode_vf_70c_v, temp_c, t_low, t_high)
    r_d = _interp_temp(profile.diode_rd_25c_ohm, profile.diode_rd_70c_ohm, temp_c, t_low, t_high)
    c_out_esr = _interp_temp(profile.cout_esr_25c_ohm, profile.cout_esr_70c_ohm, temp_c, t_low, t_high)
    r_sh = profile.r_shunt_ohm

    d = sizing.duty
    fsw = spec.power_stage.fsw_hz
    r_eq = r_dcr + r_sh + d * r_on + (1.0 - d) * r_d

    p_q_cond = sizing.switch_rms_a * sizing.switch_rms_a * r_on
    p_q_sw = 0.5 * sizing.vin_v * sizing.iout_a * (2 * profile.gate_rise_s) * fsw
    p_d_cond = v_f * sizing.diode_avg_a + sizing.diode_rms_a * sizing.diode_rms_a * r_d
    p_l_dcr = sizing.il_rms_a * sizing.il_rms_a * r_dcr
    p_sh = sizing.shunt_power_w
    p_cap = sizing.cin_rms_a * sizing.cin_rms_a * profile.cin_esr_ohm + ((sizing.delta_il_a * sizing.delta_il_a) / 12) * c_out_esr

    total_loss = p_q_cond + p_q_sw + p_d_cond + p_l_dcr + p_sh + p_cap
    p_out = sizing.vout_v * sizing.iout_a
    p_in = p_out + total_loss
    eff = 100 * (p_out / p_in) if p_in > 0.0 else 0.0

    eqs = [
        EquationRecord(
            symbol="r_eq",
            label="Equivalent conduction resistance",
            latex=r"r_{eq}(T) = R_{DCR}(T) + R_{sh} + D\,R_{ds(on)}(T) + (1-D)R_D(T)",
            value=r_eq,
            unit="Ohm",
        ),
        EquationRecord(
            symbol="P_Q",
            label="MOSFET conduction + switching loss",
            latex=r"P_Q = I_{Q,rms}^2 R_{ds(on)}(T) + \frac{1}{2} V_{in} I_{out} (t_r + t_f) f_{sw}",
            value=p_q_cond + p_q_sw,
            unit="W",
        ),
        EquationRecord(
            symbol="P_D",
            label="Schottky freewheeling loss",
            latex=r"P_D = V_F(T)\,I_{D,avg} + I_{D,rms}^2\,R_D(T)",
            value=p_d_cond,
            unit="W",
        ),
        EquationRecord(
            symbol="P_loss",
            label="Total power stage loss",
            latex=r"P_{loss} = P_Q + P_D + P_{DCR} + P_{shunt} + P_{ESR}",
            value=total_loss,
            unit="W",
        ),
        EquationRecord(
            symbol="eta",
            label="Converter efficiency",
            latex=r"\eta = \frac{P_{out}}{P_{out} + P_{loss}} \times 100\%",
            value=eff,
            unit="%",
        ),
    ]

    return LossBreakdown(
        r_eq_ohm=r_eq,
        mosfet_cond_w=p_q_cond,
        mosfet_sw_w=p_q_sw,
        diode_cond_w=p_d_cond,
        inductor_dcr_w=p_l_dcr,
        shunt_w=p_sh,
        cap_esr_w=p_cap,
        total_loss_w=total_loss,
        p_out_w=p_out,
        efficiency_pct=eff,
        equations=eqs,
    )
