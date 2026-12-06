---
name: power-control-design
description: Synthesize and validate digital and analog power loops via python-control Bode/Middlebrook analysis, SIMBA switching ACSweep, Optuna TPE tuning, and C-SIL verification.
---

# Power Control Design & Verification

Follow this deterministic closed-loop verification workflow across `.\psim control`, `.\psim ac-sweep`, `.\psim optimize`, and `.\psim verify-sil`.

## Workflow Sequence
1. **Analytical Small-Signal Margins & Input Filter Stability (`.\psim control <project>`)**:
   - Inspect crossover frequency $f_c$, phase margin ($\ge 45^\circ$), gain margin ($\ge 10\text{ dB}$ or target spec), and sensitivity peak $M_s \le 2.0$.
   - Verify Middlebrook criterion $\lvert Z_{\text{out,EMI}} \rvert \ll \lvert Z_{\text{in,conv}} \rvert$ ($\ge 6\text{ dB}$ margin across all operating corners).
2. **Switching ACSweep Cross-Check (`.\psim ac-sweep <project> --mode both`)**:
   - Confirm `chosen_scope.Enabled = True` in any new AC sweep builder before `GetACSweepTestBench(...)`.
   - Account for trailing-edge PWM transport delay $\exp(-j\omega D / f_{sw})$ in analytical overlays so switching `ACSweep` vs analytical delta stays within spec.
3. **Parametric / Bayesian Loop Tuning (`.\psim optimize <project> --suite <suite> --strategy optuna --trials N`)**:
   - Tune $K_p$, $K_i$, or compensation network values against defined `cost_terms` cleanly using Optuna TPE or grid sweeps.
   - Lock winning gains into `projects/<name>/spec.star` and refresh `.\psim check --fix-lock`.
4. **C99 SIL Firmware & Fixed/Float Parity (`.\psim verify-sil <project>`)**:
   - Verify zero warnings under `-Wall -Wextra -Werror`.
   - Confirm `float32_vs_float64_parity` and MCU ADC/PWM quantization fidelity match Stage 5/7 SIMBA runs.
