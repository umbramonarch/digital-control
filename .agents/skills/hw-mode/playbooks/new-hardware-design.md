# Playbook: End-to-End 11-Stage Headless Hardware & Control Design

Use this playbook when architecting a new power converter or integrating a new control IC from scratch through fabrication readiness.

## Stages 0–7 (Analytical, Simulation & C-SIL Sign-Off — Headless)
- **Stage 0 — Spec & Constraints**: Author `projects/<name>/spec.star` with electrical windows, `component_profiles` (`ideal_numeric`, `real_estimate`), `bom_constraints`, thermal RC networks, FMEA, and bench checklist. Validate via `.\psim check --fix-lock`.
- **Stage 1 — Datasheet Ingestion**: Run `.\psim datasheet ingest <pdf> <part>` and refine `structured/{pins,electrical_specs,equations,functional_modes}.json`; verify SHA-256 via `.\psim datasheet validate <part>`.
- **Stage 2 — Sizing & Analytical Control**: Author/run calculator plugin (`.\psim calculate <project>`) and analytical Bode + Middlebrook audit (`.\psim control <project>`).
- **Stage 3 — Model Mapping**: Use built-in SIMBA models (`models/` JSON cards) for MOSFETs, diodes, inductors, and shunts. Author a C-Code IC block + matching portable C99 firmware **only** for custom/missing vendor ICs.
- **Stage 4 — Host C-SIL Parity**: Compile firmware with `-Wall -Wextra -Werror` and run `.\psim verify-sil <project>` (including `float32_vs_float64_parity`).
- **Stage 5 — Ideal Simulation Progression**:
  - **5a (`open_loop`)**: Verify steady-state conversion ratio, ripple, and polarity with ideal switches.
  - **5b (`smoke`)**: Close the loop with ideal components and verify regulation, mode transitions, and protections.
  - Cross-check loop dynamics via `.\psim ac-sweep <project> --mode both`.
- **Stage 6 — Optimization & WCA**: Run Optuna TPE / grid tuning (`.\psim optimize`), then EVA + 200-trial Latin-Hypercube Monte Carlo (`.\psim wca`).
- **Stage 7 — Non-Ideal & Thermal Qualification**:
  - Run `nonideal_smoke` / `stress_detailed` with `real_estimate` / `real_detailed` parasitics.
  - Run `.\psim thermal <project>` (Foster transient $T_j(t)$, derating, `-40 °C` cold-ESR ripple, CISPR 25 EMI FFT).
- **Review Gate (Stages 0–7 Dossier)**: Generate `.\psim report <project> --with-notebook` and audit all Stage 0–7 scorecards before starting PCB schematic parity.

## Stages 8–10 (Zener/KiCad Hardware — Gated)
- **Stage 8**: Lock BOM (`.\psim check --fix-lock`), eliminate placeholder MPNs, inspect netlists & run headless ERC/DRC (`.\psim hw <project> {parity|build|erc|drc}`).
- **Stage 9 (HUMAN GATE)**: Present ERC + parity + BOM summary and stop for explicit human sign-off (`--approve-stage9`).
- **Stage 10 (HUMAN GATE)**: Present DRC + Gerber/BOM/CPL summary and stop for explicit human sign-off (`--approve-stage10`).
