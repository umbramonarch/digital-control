---
name: headless-pcb-power
description: Design and verify high-current power electronics PCBs in Zener + KiCad headlessly with hot-loop hygiene, Kelvin sense routing, star grounding, and Stage 9/10 human approval gates.
---

# Headless Power Electronics PCB Workflow

Bring Stage 0–7 electrical intent faithfully into Stage 8–10 Zener + KiCad artifacts without opening KiCad GUI unprompted and without bypassing human physical sign-off gates.

## Power-Stage Layout Hygiene Rules
1. **Minimize High-$di/dt$ Switching Hot Loops**: Keep `C_IN`, `Q1/Q2`, and `C_OUT`, `Q3/Q4` tightly co-located with wide polygon pours and short return paths to `PGND`.
2. **4-Wire Kelvin Current Sensing**: Route `R_CS` and `R_ISNS` sense traces (`S1`, `S2`) differentially as isolated Kelvin pairs directly to `R_DIFF`/`C_DIFF` or INA inputs — never share load copper.
3. **Single-Point Star Ground Tie**: Keep quiet `AGND` (controller `EP`, `FB`, `COMP`, `RT`, `SS`, `CV/CC` refs) electrically separated from noisy switching `PGND`, bridging at a single `NT_GND` star tie.
4. **No Placeholder BOMs**: Replace any `PLACEHOLDER` / `TBD` strings with qualified parts verified against `models/` and `spec.star` `bom_constraints`.

## Headless Verification Ladder
1. Lock BOM & regenerate `bom_locked.zen`: `.\psim check --fix-lock`
2. Verify bidirectional SIMBA-IR <-> Zener netlist parity: `.\psim hw <project> parity`
3. Inspect netlist & KiCad PCB layers offline: `.\psim hw <project> inspect`
4. Run KiCad schematic ERC & board DRC headlessly: `.\psim hw <project> erc` and `.\psim hw <project> drc`
5. **HUMAN GATE (Stage 9)**: Stop and request explicit user approval before running `.\psim hw <project> layout --approve-stage9`.
6. **HUMAN GATE (Stage 10)**: Stop and request explicit user approval before running `.\psim hw <project> export-fab --approve-stage10`.
