import schemdraw
import schemdraw.elements as elm
import schemdraw.flow as flow
from lab.core.schema import ComponentProfile, SpecModel


def render_buck_svg(
    spec: SpecModel,
    profile: ComponentProfile,
    vin_v: float,
    load_ohm: float,
    duty: float,
    control_mode: str = "open_loop",
) -> str:
    kilo = 1000
    micro = 1000 * 1000
    with schemdraw.Drawing(show=False) as d:
        d.config(unit=2, fontsize=9)
        vsrc = d.add(elm.SourceV().up().label(f"Vin\n{vin_v:.1f} V"))
        d.add(elm.Resistor().right().label(f"Rc\n{profile.cable_r_ohm * kilo:.2f} mΩ"))
        d.push()
        d.add(elm.Capacitor().down().label(f"Cin\n{profile.cin_f * micro:.0f} uF", loc="top"))
        d.add(elm.Ground())
        d.pop()
        sw_lbl = f"Q1\nD={duty:.2f}" if control_mode == "open_loop" else "Q1\nMOSFET"
        q1 = d.add(elm.Switch().right().label(sw_lbl))
        d.push()
        d.add(elm.Schottky().down().reverse().label("D1\nSchottky", loc="bottom"))
        d.add(elm.Ground())
        d.pop()
        d.add(elm.Inductor().right().label(f"Lout\n{profile.l_out_h * micro:.1f} uH"))
        shunt = d.add(elm.Resistor().right().label(f"Rsh\n{profile.r_shunt_ohm * kilo:.1f} mΩ"))
        d.add(elm.Line().right().length(2))
        d.push()
        d.add(elm.Capacitor().down().label(f"Cout\n{profile.cout_f * micro:.0f} uF", loc="top"))
        d.add(elm.Ground())
        d.pop()
        d.add(elm.Line().right().length(2))
        d.add(elm.Resistor().down().label(f"Rload\n{load_ohm:.2f} Ω", loc="bottom"))
        d.add(elm.Ground())
        d.move_from(vsrc.start)
        d.add(elm.Ground())

        if control_mode == "firmware":
            f_aa_khz = spec.control.anti_alias_hz / kilo
            f_isr_khz = spec.control.control_hz / kilo
            f_sw_khz = spec.power_stage.fsw_hz / kilo
            bus_y = -3
            tap_y = -2
            pwm_box = d.add(
                flow.Box(w=2, h=1).at((q1.center[0], bus_y)).anchor("center").label(f"PWM\n{f_sw_khz:.0f} kHz")
            )
            mcu_box = d.add(
                flow.Box(w=3, h=1).at((7, bus_y)).anchor("center").label(f"MCU {f_isr_khz:.0f} kHz\nPI + FSM")
            )
            haa_box = d.add(
                flow.Box(w=2, h=1).at((11, bus_y)).anchor("center").label(f"H_aa\n{f_aa_khz:.0f} kHz")
            )
            d.add(elm.Line().at(shunt.end).down().toy(tap_y))
            d.add(elm.Line().tox(haa_box.N[0]))
            d.add(elm.Line().down().to(haa_box.N))
            d.add(elm.Line().at(haa_box.W).to(mcu_box.E))
            d.add(elm.Line().at(mcu_box.W).to(pwm_box.E))
            d.add(elm.Line().at(pwm_box.N).up().tox(q1.center[0]).toy(q1.center[1] - 0.5))
        return d.get_imagedata("svg").decode("utf-8")
