# Playbook: Stage 8–10 Hardware Parity, Zener BOM Lock & Gated PCB Flow

Use this playbook when translating a verified `spec.star` / SIMBA design into Zener schematics and KiCad PCBs headlessly.

## Stage 8 — Headless Schematic & BOM Parity (No Human Gate Required)
1. **Verify BOM Against `models/` and `bom_constraints`**:
   - Eliminate every `PLACEHOLDER` or `TBD` part number in `projects/<name>/hardware/*.zen`.
2. **Lock BOM & Check Bidirectional Parity**:
   - Run `.\psim check --fix-lock` to synchronize `lock/spec.lock.json` and `hardware/bom_locked.zen`.
   - Run `.\psim hw <project> parity` and confirm `0` diagnostics (every passive value, capacitor bank sum, IC pin, Kelvin shunt, and AGND/PGND star tie matches SIMBA-IR).
3. **Inspect KiCad Project & Run ERC/DRC**:
   - `.\psim hw <project> status`
   - `.\psim hw <project> inspect`
   - `.\psim hw <project> build` (if regenerating netlist from `board.zen` offline)
   - `.\psim hw <project> erc` and `.\psim hw <project> drc`

## Stage 9 — Physical Layout Gate (MANDATORY HUMAN APPROVAL)
- Verify without approval flag is blocked (`.\psim hw <project> layout` returns `blocked=True`).
- Present Stage 8 parity, BOM MPN list, ERC/DRC results, and thermal/hot-loop notes to the user.
- Wait for explicit user go-ahead before invoking `--approve-stage9`.

## Stage 10 — Fabrication Export Gate (MANDATORY HUMAN APPROVAL)
- Verify without approval flag is blocked (`.\psim hw <project> export-fab` returns `blocked=True`).
- After Stage 9 layout + clean `drc`, wait for explicit user go-ahead before invoking `--approve-stage10` to generate Gerbers, drill files, BOM, and CPL.
