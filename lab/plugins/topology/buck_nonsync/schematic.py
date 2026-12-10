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
        d.config(unit=2, fontsize=10)
        vsrc = d.add(elm.SourceV().up().label(f"Vin\n{vin_v:.1f} V"))
        d.add(elm.Resistor().right().label(f"Rc\n{profile.cable_r_ohm * kilo:.2f} mΩ"))
        d.push()
        d.add(elm.Capacitor().down().label(f"Cin\n{profile.cin_f * micro:.0f} uF"))
        d.add(elm.Ground())
        d.pop()
        sw_lbl = f"Q1\nD={duty:.2f}" if control_mode == "open_loop" else "Q1\nMOSFET"
        q1 = d.add(elm.Switch().right().label(sw_lbl))
        d.push()
        d.add(elm.Schottky().down().reverse().label("D1\nSchottky"))
        d.add(elm.Ground())
        d.pop()
        d.add(elm.Inductor().right().label(f"Lout\n{profile.l_out_h * micro:.1f} uH"))
        shunt = d.add(elm.Resistor().right().label(f"Rsh\n{profile.r_shunt_ohm * kilo:.1f} mΩ"))
        d.push()
        d.add(elm.Capacitor().down().label(f"Cout\n{profile.cout_f * micro:.0f} uF"))
        d.add(elm.Ground())
        d.pop()
        d.add(elm.Line().right().length(1))
        d.add(elm.Resistor().down().label(f"Rload\n{load_ohm:.2f} Ω"))
        d.add(elm.Ground())
        d.move_from(vsrc.start)
        d.add(elm.Ground())

        if control_mode == "firmware":
            f_aa_khz = spec.control.anti_alias_hz / kilo
            f_isr_khz = spec.control.control_hz / kilo
            kp = spec.control.tuning.kp
            ki = spec.control.tuning.ki
            fb_y = vsrc.start[1] - 3
            d.here = (shunt.center[0], fb_y)
            haa_box = d.add(flow.Box(w=3, h=1).left().label(f"H_aa\n{f_aa_khz:.0f} kHz"))
            d.add(elm.Line().left().length(0.5))
            mcu_box = d.add(flow.Box(w=4, h=1).left().label(f"MCU {f_isr_khz:.0f} kHz\nPI({kp:.5f},{ki:.2f})+FSM"))
            d.add(elm.Line().left().length(0.5))
            pwm_box = d.add(flow.Box(w=2, h=1).left().label(f"PWM\n{spec.power_stage.fsw_hz / kilo:.0f} kHz"))
            d.add(elm.Line().at(shunt.end).down().toy(haa_box.E[1]).tox(haa_box.E[0]))
            d.add(elm.Line().at(pwm_box.N).up().toy(q1.center[1] - 0.5))
        return d.get_imagedata("svg").decode("utf-8")
