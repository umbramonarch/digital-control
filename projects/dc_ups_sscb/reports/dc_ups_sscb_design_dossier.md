# dc_ups_sscb Design Review Dossier (Stages 0-7)

- Generated: 2026-12-08 18:13:47 UTC
- Git Commit: 68ab290
- Spec Lock SHA-256: 2ae7316f943994b8d27efb9063acedc7545f074329ce636859fe4dc077f15bdd

## Gate Scorecard
| Stage | Gate | Status | Summary |
|---|---|---|---|
| Stage 0 | Spec & Lockfile Schema | PASS | topology=ups_4sbb_buck_ocp, suites=5 |
| Stages 1-2 | Datasheet & Component Sizing | PASS | datasheet=lm51770, calculator=lm51770_ti |
| Stage 3 | Analytical Control & Middlebrook | PASS | cases=4, mb_margin=22.33 dB |
| Stage 5b | Direct C-SIL & Float32 Parity | PASS | 7 C-SIL checks |
| Stages 5a/5c/7a | SIMBA Simulation Suites | PASS | 4 suite artifact set(s) loaded |
| Stage 6 | SIMBA Switching AC Sweep | PASS | 12 pts |
| Stage 7 | Thermal, Derating, WCA & EMI | PASS | MC yield=100.0%, derating_items=32 |
