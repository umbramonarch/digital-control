from lab.core.schema.statechart import StatechartModel


def render_c_table(model: StatechartModel) -> str:
    state_count = len(model.states)
    band_count = len(model.bands)
    state_id = {s.name: s.id for s in model.states}
    band_id = {b.name: b.id for b in model.bands}

    lines: list[str] = [
        "#ifndef FAULT_FSM_TABLE_H",
        "#define FAULT_FSM_TABLE_H",
        "",
        f"#define OCP_STATE_COUNT {state_count}",
        f"#define OCP_BAND_COUNT {band_count}",
        f"#define OCP_DETECT_TICKS {model.detect_ticks}",
        f"#define OCP_SAMPLE_PERIOD_S {model.sample_period_s:.12g}",
        "",
        "typedef enum {",
    ]
    for s in model.states:
        comma = "," if s.id < state_count - 1 else ""
        lines.append(f"    OCP_STATE_{_macro_name(s.name)} = {s.id}{comma}")
    lines.append("} OcpFsmState;")
    lines.append("")
    lines.append("typedef enum {")
    for b in model.bands:
        comma = "," if b.id < band_count - 1 else ""
        lines.append(f"    OCP_BAND_{_macro_name(b.name)} = {b.id}{comma}")
    lines.append("} OcpInputBand;")
    lines.append("")
    lines.append("typedef struct {")
    lines.append("    int next_state;")
    lines.append("    int timer_required;")
    lines.append("    int fault_class_out;")
    lines.append("} OcpFsmCell;")
    lines.append("")

    pwm_vals = ", ".join("1" if s.pwm_enabled else "0" for s in model.states)
    iref_vals = ", ".join(f"{s.iref_a:.1f}" for s in model.states)
    dur_vals = ", ".join(f"{s.duration_s:.9g}" for s in model.states)

    lines.append(f"static const int OCP_STATE_PWM_ENABLED[OCP_STATE_COUNT] = {{{pwm_vals}}};")
    lines.append(f"static const double OCP_STATE_IREF_A[OCP_STATE_COUNT] = {{{iref_vals}}};")
    lines.append(f"static const double OCP_STATE_DURATION_S[OCP_STATE_COUNT] = {{{dur_vals}}};")
    lines.append("")
    lines.append("static const OcpFsmCell OCP_FSM_TABLE[OCP_STATE_COUNT][OCP_BAND_COUNT] = {")

    for s in model.states:
        row_cells: list[str] = []
        for b in model.bands:
            matched = None
            for tr in model.transitions:
                if tr.from_state == s.name and b.name in tr.bands:
                    matched = tr
                    break
            if matched is None:
                row_cells.append(f"{{{s.id}, 0, -1}}")
            else:
                nxt = state_id[matched.to_state]
                treq = 1 if matched.timer_required else 0
                fc = matched.fault_class_out if matched.fault_class_out is not None else -1
                row_cells.append(f"{{{nxt}, {treq}, {fc}}}")
        comma = "," if s.id < state_count - 1 else ""
        lines.append("    {" + ", ".join(row_cells) + "}" + comma)

    lines.append("};")
    lines.append("")
    lines.append("#endif")
    return "\n".join(lines) + "\n"


def _macro_name(name: str) -> str:
    out: list[str] = []
    for idx, ch in enumerate(name):
        if ch.isupper() and idx > 0 and name[idx - 1].islower():
            out.append("_")
        out.append(ch.upper())
    return "".join(out)
