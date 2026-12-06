---
name: importing-kicad-projects
description: Headless inspection, netlist parsing, ERC, and DRC verification for local KiCad 10 projects (.kicad_pro, .kicad_sch, .kicad_pcb) via psim hw and kicad-cli.
---

# Headless KiCad Project Inspection & Import Audit

Inspect and verify KiCad 10 schematics and PCBs headlessly without opening KiCad GUI or relying on fragile GUI exports.

## Built-In Monorepo Tooling
- `powersim.hardware.netlist.parse_sexp` and `parse_kicad_netlist` natively handle KiCad 10 S-expression syntax (including `(net 0)` and quoted atoms).
- Do **not** route KiCad 10 `.kicad_pcb` files through `kiutils` unpatched when inspecting net indices; use `.\psim hw <project> inspect` instead.

## Standard Headless Audit Sequence
1. `.\psim hw <project> status` — confirm `pcb`, `kicad-cli`, `board.zen`, `eda/default.net`, `.kicad_sch`, and `.kicad_pcb` paths.
2. `.\psim hw <project> inspect` — extract netlist component count, net count, KiCad board copper layer count (`("signal", "power", "mixed")`), thickness, and via/track rules offline.
3. `.\psim hw <project> parity` — verify every locked passive, capacitor bank sum, IC pin, Kelvin shunt, and star ground net matches SIMBA-IR.
4. `.\psim hw <project> erc` — run `kicad-cli sch erc` and fail on any unconnected pins or ERC errors.
5. `.\psim hw <project> drc` — run `kicad-cli pcb drc` and inspect track clearances, courtyard overlaps, and unrouted nets.
6. Respect the Stage 9 & Stage 10 gates: never invoke `layout` or `export-fab` without explicit user sign-off.
