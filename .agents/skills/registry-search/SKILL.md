---
name: registry-search
description: Offline-first lookup of verified semiconductors, passives, SIMBA model cards, and Zener blocks across local monorepo catalogs before introducing any new MPN.
---

# Offline Component & Model Registry Search

Always search existing verified monorepo assets before proposing or creating new components. Operate offline without external web scraping unless explicitly asked.

## Search Priority Order
1. **Verified Physical SIMBA Model Cards (`models/`)**:
   - MOSFETs: `models/mosfets/*.json` (e.g., `BSC040N08NS5`, `IPT015N10N5`)
   - Diodes / Rectifiers: `models/diodes/*.json` (e.g., `VS-QA400FA10`)
   - Magnetics / Inductors: `models/inductors/*.json` (e.g., `XAL1510-472MEB`, `EK55246-4R5M-330AH`)
   - Shunts: `models/shunts/*.json` (e.g., `WSK2512` 4-terminal Kelvin)
2. **Verified Datasheets (`datasheets/<part>/`)**:
   - Run `.\psim datasheet list` and `.\psim datasheet search <part> "<param>"`.
3. **Shared Zener Building Blocks (`libs/zener/`)**:
   - Inspect `libs/zener/kelvin_shunt.zen` and `libs/zener/star_gnd_tie.zen`.
4. **Project Hardware Packages (`projects/<name>/hardware/components/`)**:
   - Reuse already-qualified footprints, symbols, and Zener wrappers inside existing boards.
5. **Local `pcb` Registry Cache (if present)**:
   - Run `.\psim hw <project> status` to check `pcb` binary availability before invoking `pcb search` offline.

## Qualification Checklist Before Selecting Any Part
- Verify against `bom_constraints` in `projects/<name>/spec.star` (`package_limits`, `max_height_mm`, `max_unit_cost_usd`).
- Verify Stage 7 derating rules: `V_pk <= 0.80 * V_rated`, `I_pk <= 0.85 * I_rated`, `P_loss <= 0.75 * P_rated`, and `T_j <= T_j_derated_max_c`.
- Never leave `PLACEHOLDER` or `TBD` MPNs in `PowerStage.zen` or `board.zen`.
