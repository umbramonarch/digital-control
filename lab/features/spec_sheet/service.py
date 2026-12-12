from pathlib import Path
from lab.core.schema import load_project
from lab.core.statechart import load_statechart, render_mermaid
from lab.features.spec_sheet.contract import SpecRow, SpecSheetRequest, SpecSheetResponse, StateEdge, StateNode


def run_spec_sheet(project_dir: Path, req: SpecSheetRequest) -> SpecSheetResponse:
    bundle = load_project(project_dir)
    s = bundle.spec
    sc = load_statechart(project_dir)

    rows = [
        SpecRow(group="Input", parameter="Input voltage range", value=f"{s.input.min_v:.0f} ... {s.input.max_v:.0f} V DC", notes=f"Nominal {s.input.nom_v:.0f} V DC"),
        SpecRow(group="Input", parameter="Input capacitance", value=f"{s.input.cin_f * 1000:.2f} mF", notes="Bulk DC bus hold-up"),
        SpecRow(group="Output", parameter="Normal operating mode", value="Pass-through", notes=f"Max duty {s.output.max_duty:.2f}"),
        SpecRow(group="Output", parameter="Nominal output current", value=f"{s.output.nom_current_a:.0f} A", notes=f"Nominal load {s.output.nom_load_ohm:.2f} Ohm"),
        SpecRow(group="Output", parameter="Soft-start ramp", value=f"{s.output.soft_start_s * 1000:.1f} ms", notes="Protection armed during soft-start"),
        SpecRow(group="Protection", parameter="Trip / release threshold", value=f"{s.protection.trip_current_a:.0f} A / {s.protection.release_current_a:.0f} A", notes=f"{s.protection.detection_window_s * 1e6:.0f} us detection window"),
        SpecRow(group="Protection", parameter="Class 1 (short circuit)", value=f">= {s.protection.class_one_current_a:.0f} A or Vout < {s.protection.class_voltage_floor_v:.1f} V", notes="Runs P1 -> P2 -> P3 -> Latch"),
        SpecRow(group="Protection", parameter="Class 2 (heavy overload)", value=f"{s.protection.class_two_current_a:.0f} ... {s.protection.class_one_current_a:.0f} A", notes="Runs P2 -> P3 -> Latch"),
        SpecRow(group="Protection", parameter="Class 3 (overload)", value=f"{s.protection.trip_current_a:.0f} ... {s.protection.class_two_current_a:.0f} A", notes="Runs P3 -> Latch"),
        SpecRow(group="Protection", parameter="Phase 1 limit / duration", value=f"{s.protection.phase_one.current_a:.0f} A / {s.protection.phase_one.duration_s * 1000:.0f} ms", notes="QUINT4 SFB equivalent"),
        SpecRow(group="Protection", parameter="Phase 2 limit / duration", value=f"{s.protection.phase_two.current_a:.0f} A / {s.protection.phase_two.duration_s * 1000:.0f} ms", notes="Step-down thermal relief"),
        SpecRow(group="Protection", parameter="Phase 3 limit / duration", value=f"{s.protection.phase_three.current_a:.0f} A / {s.protection.phase_three.duration_s * 1000:.0f} ms", notes="Sustained overload hold"),
        SpecRow(group="Protection", parameter="Latch-off recovery wait", value=f"{s.protection.latch_off_s:.0f} s", notes="PWM off, then 3 ms soft-start"),
        SpecRow(group="Power & MCU", parameter="Switching / ISR rate", value=f"{s.power_stage.fsw_hz / 1000:.0f} kHz / {s.control.control_hz / 1000:.0f} kHz", notes=f"L={s.power_stage.l_out_h * 1e6:.1f} uH, C={s.power_stage.c_out_f * 1e6:.0f} uF, Rsh={s.power_stage.r_shunt_ohm * 1000:.1f} mOhm"),
        SpecRow(group="Power & MCU", parameter="ADC / DPWM resolution", value=f"{s.control.adc_bits}-bit / {s.control.dpwm_bits}-bit", notes=f"{s.control.adc_current_fs_a:.0f} A / {s.control.adc_voltage_fs_v:.0f} V full scale"),
        SpecRow(group="Targets", parameter="Stability & speed", value=f"PM >= {s.targets.min_pm_deg:.0f} deg, GM >= {s.targets.min_gm_db:.0f} dB", notes=f"Reaction <= {s.targets.max_reaction_s * 1000:.1f} ms at {int(s.thermal.temperatures_c[0])} C & {int(s.thermal.temperatures_c[-1])} C"),
    ]

    concept = [
        "Pass-through buck stage runs at D = 0.98 for minimal conduction drop at 20 A nominal load.",
        f"Digital current sensing ({s.control.control_hz / 1000:.0f} kHz ISR) classifies faults within {s.protection.detection_window_s * 1e6:.0f} us without an analog comparator.",
        "Three-tier current limiting (120 A / 60 A / 30 A) mirrors QUINT4-UPS SFB behavior, followed by a 60 s PWM-off latch and 3 ms soft-start.",
        "Statechart invariants are formally checked before C99 firmware table generation and proved 1:1 against C-SIL.",
    ]

    prompts = [
        {"stage": "1. Concept & Spec", "prompt": "Explain QUINT4-aligned buck OCP behavior and 18-30 V / 20 A spec.", "result": "spec.star + statechart.star with 8 proven invariants"},
        {"stage": "2. Formal Model", "prompt": "Model fault detection, 3 phases, 60 s latch, and C-SIL conformance.", "result": "fault_fsm_table.h + 1.23M-tick C-SIL match"},
        {"stage": "3. Control & SIMBA", "prompt": "Tune discrete PI for GM >= 12 dB, PM >= 45 deg, reaction <= 1 ms.", "result": "Live SIMBA open/closed/mission simulations"},
    ]

    states = [
        StateNode(
            id=st.id,
            name=st.name,
            group=st.group,
            pwm_enabled=st.pwm_enabled,
            control_mode=st.control_mode,
            iref_a=st.iref_a,
            duration_s=st.duration_s,
        )
        for st in sc.states
    ]
    edges = [
        StateEdge(from_state=tr.from_state, to_state=tr.to_state, event=tr.event)
        for tr in sc.transitions
    ]

    return SpecSheetResponse(
        ok=True,
        title=bundle.deck.title,
        concept_summary=concept,
        prompt_to_result=prompts,
        spec_rows=rows,
        mermaid_chart=render_mermaid(sc),
        states=states,
        edges=edges,
    )
