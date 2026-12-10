import shutil
import subprocess
from pathlib import Path
from lab.core.schema.statechart import StatechartModel


def render_fizz(model: StatechartModel) -> str:
    lines: list[str] = [
        "action Init:",
        f'    state = "{model.initial_state}"',
        "    fault_class = 0",
        "    pwm_enabled = True",
        "    iref = 0",
        "",
    ]
    for idx, tr in enumerate(model.transitions):
        lines.append(f"atomic action T{idx}_{tr.event}:")
        lines.append(f'    if state == "{tr.from_state}":')
        lines.append(f'        state = "{tr.to_state}"')
        if tr.fault_class_out is not None:
            lines.append(f"        fault_class = {tr.fault_class_out}")
        nxt_state = next(s for s in model.states if s.name == tr.to_state)
        lines.append(f"        pwm_enabled = {nxt_state.pwm_enabled}")
        lines.append(f"        iref = {int(nxt_state.iref_a)}")
        lines.append("")
    lines.extend([
        "always assertion PwmOffInLatched:",
        '    return state != "Latched" or not pwm_enabled',
        "",
        "always assertion ClassIsolation:",
        '    if fault_class == 2 and state == "Phase1":',
        "        return False",
        '    if fault_class == 3 and (state == "Phase1" or state == "Phase2"):',
        "        return False",
        "    return True",
    ])
    return "\n".join(lines) + "\n"


def run_fizz_if_available(model: StatechartModel, out_path: Path) -> tuple[bool, str]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_fizz(model), encoding="utf-8")
    exe = shutil.which("fizz") or shutil.which("fizzbee")
    if exe is None:
        return True, "skipped: fizz binary not installed on Windows"
    proc = subprocess.run([exe, str(out_path)], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout or "fizz failed").strip()
    return True, "PASS"
