from lab.core.schema.statechart import StatechartModel


def render_mermaid(model: StatechartModel) -> str:
    lines: list[str] = ["stateDiagram-v2", f"    [*] --> {model.initial_state}"]
    grouped = [s for s in model.states if s.group == "Limiting"]
    if grouped:
        lines.append("    state Limiting {")
        for tr in model.transitions:
            if tr.from_state in {s.name for s in grouped} and tr.to_state in {s.name for s in grouped}:
                lines.append(f"        {tr.from_state} --> {tr.to_state}: {tr.event}")
        lines.append("    }")
    for tr in model.transitions:
        from_in = tr.from_state in {s.name for s in grouped}
        to_in = tr.to_state in {s.name for s in grouped}
        if from_in and to_in:
            continue
        lines.append(f"    {tr.from_state} --> {tr.to_state}: {tr.event}")
    return "\n".join(lines) + "\n"
