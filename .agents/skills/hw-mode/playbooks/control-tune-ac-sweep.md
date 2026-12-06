# Playbook: Control Loop Synthesis, AC Sweep Validation & Tuning

Use this playbook to design, tune, and verify digital or analog compensators from analytical transfer functions through switching SIMBA verification.

## Execution Loop
1. **Small-Signal Plant & Middlebrook Baseline**:
   - Run `.\psim control <project> --json`.
   - Confirm worst-case corner (minimum/maximum $V_{\text{in}}$, maximum load, boost vs buck-boost RHPZ) achieves $\text{PM} \ge 45^\circ$, $\text{GM} \ge 6\text{–}10\text{ dB}$, $M_s \le 2.0\text{–}2.5$, and EMI Middlebrook margin $\ge 6\text{ dB}$.
2. **Switching ACSweep Overlay**:
   - Run `.\psim ac-sweep <project> --mode both --json`.
   - Confirm SIMBA time-domain `ACSweep` matches analytical Bode within `max_mag_delta_db` and `max_phase_delta_deg`. Discrepancies typically indicate missing PWM trailing-edge delay, slope compensation factor mismatch, or unmodeled output capacitor ESR zero.
3. **Parametric / Bayesian Optimization**:
   - Run `.\psim optimize <project> --suite <opt_suite> --strategy optuna --trials 12` (remember `max_workers <= 2` on 16 GB RAM).
   - Inspect best trial cost breakdown across overshoot, settling time, and current ripple.
4. **Firmware Parity & Time-Domain Validation**:
   - Update `spec.star` gains -> `.\psim check --fix-lock` -> `.\psim verify-sil <project>` -> `.\psim run <project> --suite smoke` -> `.\psim run <project> --suite nonideal_smoke`.
