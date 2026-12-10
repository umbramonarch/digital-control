import schemdraw
import schemdraw.elements as elm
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
        d.add(elm.Switch().right().label(f"Q1\nD={duty:.2f}" if control_mode == "open_loop" else "Q1\nMOSFET"))
        d.push()
        d.add(elm.Schottky().down().reverse().label("D1\nSchottky"))
        d.add(elm.Ground())
        d.pop()
        d.add(elm.Inductor().right().label(f"Lout\n{profile.l_out_h * micro:.1f} uH"))
        d.add(elm.Resistor().right().label(f"Rsh\n{profile.r_shunt_ohm * kilo:.1f} mΩ"))
        d.push()
        d.add(elm.Capacitor().down().label(f"Cout\n{profile.cout_f * micro:.0f} uF"))
        d.add(elm.Ground())
        d.pop()
        d.add(elm.Line().right().length(1))
        d.add(elm.Resistor().down().label(f"Rload\n{load_ohm:.2f} Ω"))
        d.add(elm.Ground())
        d.move_from(vsrc.start)
        d.add(elm.Ground())
        return d.get_imagedata("svg").decode("utf-8")
