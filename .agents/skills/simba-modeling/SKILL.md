---
name: simba-modeling
description: Build and debug SIMBA-only switching circuits using built-in SIMBA models for known parts, C-Code blocks solely for custom ICs, and the OL Ideal -> CL Ideal -> CL Non-Ideal ladder.
---

# SIMBA Physics & IC Modeling Discipline

Use **SIMBA exclusively** for circuit simulation (no SPICE engines, no MIL stand-in simulations).

## Core Modeling Rules
1. **Known Passive & Semiconductor Parts -> Built-In SIMBA Models ONLY**:
   - MOSFETs: `Detailed MOSFET (Datasheet)` (or `voltage_controlled_switch` / `controlled_switch_threshold` for Stage 5 ideal tiers). Fit parameters from `models/mosfets/*.json`.
   - Diodes: `Diode with Reverse Recovery` (`diode_reverse_recovery`) or ideal diode in Stage 5. Fit parameters from `models/diodes/*.json`.
   - Magnetics: `Saturable Inductor` (`ApparentInductance` matrix) or `Inductor` + `R_dcr` (`models/inductors/*.json`).
   - Never write custom C-Code blocks for standard MOSFETs, diodes, or inductors.
2. **Missing Vendor Control ICs (e.g., LM51770) -> C-Code Block**:
   - Assign `NumberOfInputs` and `NumberOfOutputs` **before** accessing `device.Pins`.
   - Set embedded C99 source via `device.GetNamedParameters()["Code"].UserValue`.
   - Maintain direct C99 header parity so `.\psim verify-sil <project>` compiles the same logic under host MinGW GCC with `-Wall -Wextra -Werror`.
3. **Simulation Fidelity Ladder (Never Skip Rungs)**:
   - **Stage 5a (`open_loop`)**: Open-Loop Ideal (`ideal_numeric` profile) — verify power stage transfer ratio, switching frequency, and polarity.
   - **Stage 5b (`smoke`)**: Closed-Loop Ideal (`ideal_numeric`) — verify controller regulation, mode transitions, and protection logic.
   - **Stage 7 (`nonideal_smoke` / `stress_detailed`)**: Closed-Loop Non-Ideal (`real_estimate` / `real_macro` / `real_detailed`) — add `R_ds(on)`, DCR, ESR, gate drive dynamics, Coss, Trr, and saturation.
4. **SIMBA Timebase & Resource Caps (16 GB RAM)**:
   - Use solver-returned `TimePoints` when present; use configured sampling intervals for uniform control scopes.
   - Keep `suite.max_workers <= 3` (short runs) or `<= 2` (long sweeps).
