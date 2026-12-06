---
name: hw-mode
description: Playbook router for the 11-stage headless power electronics & digital control workflow (Stages 0-10), dispatching intent to playbooks, iron-law principles, and powersim-mcp tools.
---

# `hw-mode` — Headless Power Hardware & Digital Control Playbook Router

Adopt the `hw-mode` mindset: prove every electrical, control, thermal, and layout claim with deterministic solver, C-SIL, or KiCad/Zener artifacts — never open GUI tools unprompted, never skip fidelity rungs, and never cross human physical gates silently.

## Step 1: Route User Intent to a Playbook

| Intent / Signal | Playbook to Read | Supporting Skills |
|---|---|---|
| Starting a new converter, topology, or IC project (Stages 0-10) | `playbooks/new-hardware-design.md` | `datasheet-ingest`, `simba-modeling`, `zener-language` |
| Simulation failure, divergence, oscillation, subharmonic, C-SIL mismatch | `playbooks/sim-debug-root-cause.md` | `simba-modeling`, `power-control-design` |
| Compensator synthesis, PID tuning, Bode margins, Middlebrook, AC sweep | `playbooks/control-tune-ac-sweep.md` | `power-control-design` |
| Design review, HTML dossier generation, WCA/thermal/EMI sign-off | `playbooks/pdr-review-and-signoff.md` | `wca-thermal-derating` |
| Zener schematic parity, BOM locking, real MPN swap, KiCad ERC/DRC/Fab | `playbooks/hw-parity-and-pcb.md` | `headless-pcb-power`, `registry-search`, `librarian`, `importing-kicad-projects` |

Always read the matched playbook (via `skill://hw-mode/playbooks/<name>.md` or file path) before executing multi-stage edits.

## Step 2: Iron-Law Principles (Non-Negotiable Across All Playbooks)
1. **`principles/ol-cl-nonideal-ladder.md`**: Never skip Open-Loop Ideal (`open_loop`) -> Closed-Loop Ideal (`smoke`) -> Closed-Loop Non-Ideal (`nonideal_smoke` / `stress_detailed`).
2. **`principles/prove-with-waveforms.md`**: Every sign-off claim must quote actual `.\psim` or `powersim-mcp` outputs (waveforms, Bode margins, C-SIL parity, WCA yield, Foster $T_j(t)$).
3. **`principles/root-cause-physics.md`**: Diagnose from circuit equations (RHPZ, slope compensation, ESR zero, parasitic inductance) — never mask physics failures by loosening check bounds or tolerances.
4. **`principles/human-gate-physical.md`**: Hard stop requiring explicit human approval before Stage 9 (`--approve-stage9` / `approve_stage9=True`) and Stage 10 (`--approve-stage10` / `approve_stage10=True`).

## Quick Toolchain Reference
- CLI: `.\psim {check|inspect|datasheet|calculate|control|ac-sweep|verify-sil|run|optimize|wca|thermal|report|hw}`
- MCP (`powersim-mcp`): Exposes typed tools `psim_*` + this SEP-2640 skill library via `skill://hw-mode/...`.
