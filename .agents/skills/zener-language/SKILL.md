---
name: zener-language
description: Author, read, and validate offline Zener Starlark hardware schematics (.zen files) and compile KiCad netlists via pcb CLI without opening any GUI.
---

# Zener Hardware Description Language (Offline Reference)

Use Zener (`.zen` Starlark dialect from Diode Computers) as the declarative schematic-as-code layer in `projects/<name>/hardware/` and `libs/zener/`.

## Core Zener Primitives
- **`Net(name)` / `Power(name)` / `Ground(name)`**: Typed net declarations. Never merge `AGND` and `PGND` into one net; connect them exclusively through a single-point star net-tie component.
- **`NotConnected()`**: Explicitly terminates intentionally unused IC pins (e.g., `HO1_LL`, `HO2_LL`) while omitting `NC_*` pins so ERC and hardware parity pass.
- **`Part(mpn=..., manufacturer=...)`**: Concrete manufacturer part number binding. Never ship `PLACEHOLDER` or `TBD` parts past Stage 7; cross-check `bom_constraints` in `projects/<name>/spec.star`.
- **`Component(...)`**: Instantiates a physical part with pin map `pins={...}`, reference prefix, and optional BOM properties bound to `bom_locked.zen`.
- **`Module("...")`**: Composable sub-block (e.g., `PowerStage.zen`, `LM51770_Controller.zen`, `libs/zener/kelvin_shunt.zen`).
- **`Board(name=..., layout_path=...)`**: Top-level assembly in `projects/<name>/hardware/board.zen`.

## Offline Workflow Commands
- Check parity against `spec.star` / SIMBA IR: `.\psim hw <project> parity`
- Regenerate BOM lockfile (`bom_locked.zen`): `.\psim check --fix-lock`
- Offline netlist build (`pcb build --no-open`): `.\psim hw <project> build` (or inspect local netlist directly with `.\psim hw <project> inspect`)
- Offline Zener documentation search (no network needed): `pcb doc` / `pcb info`

## Guardrails
1. Always pull component values from generated `bom_locked.zen` rather than hardcoding passives in `.zen` files.
2. Keep Stage 9 (`pcb layout` / `.\psim hw <project> layout`) and Stage 10 (`export-fab`) behind explicit human approval.
