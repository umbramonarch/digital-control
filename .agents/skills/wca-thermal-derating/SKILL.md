---
name: wca-thermal-derating
description: Execute Worst Case Analysis (EVA, Latin-Hypercube Monte Carlo, Tornado), Foster RC transient junction temperature Tj(t), component derating, cold-ESR ripple, and EMI FFT audits.
---

# WCA, Thermal Transient & Derating Qualification

Never sign off a power stage on nominal parameters alone. Qualify every passive and semiconductor across extremes.

## Stage 6 — Worst Case & Statistical Sensitivity (`.\psim wca <project>`)
- **Extreme Value Analysis (EVA)**: Push ±tolerances (`r_fb`, `r_c1`, `c_c1`, `l_h`, `c_out`, `gm_ea`, `r_dson_scale`, `esr_scale`) simultaneously in adversarial directions.
- **Latin-Hypercube Monte Carlo (`--trials 200`)**: Confirm statistical yield (target `100%` within acceptance limits for safety/stability metrics) and inspect Tornado sensitivity ranking.
- Include MLCC DC-bias derating (`mlcc_dc_bias_factor`) and temperature derating (`mlcc_temp_factor`).

## Stage 7 — Thermal, Derating, Cold-ESR & EMI (`.\psim thermal <project>`)
1. **Foster RC Transient Thermal ($T_j(t)$)**:
   - Model transient thermal impedance networks (`r_th`, `c_th`) from `models/` and `spec.star` across ambient corners (`-40 °C`, `25 °C`, `65 °C`) including overload pulses (`pulse_duration_s`).
   - Enforce $T_j \le T_{j,\text{derated\_max}}$ (typically $125^\circ\text{C}$–$140^\circ\text{C}$ vs $150^\circ\text{C}$–$175^\circ\text{C}$ max silicon rating).
2. **Stress Derating Audit**:
   - Voltage $\le 80\%\ V_{\text{rated}}$, Current $\le 85\%\ I_{\text{rated}}$, Power $\le 75\%\ P_{\text{rated}}$.
3. **Cold-Temperature ($-40^\circ\text{C}$) ESR Ripple**:
   - Verify `cold_esr_multiplier` (typically `4.0x` on aluminum/polymer bulk) keeps peak-to-peak output ripple within limit and phase margin $\ge 42^\circ$.
4. **Conducted EMI FFT**:
   - Compare switching current harmonic envelope against CISPR 25 Class 3 mask (`emi_mask`) and verify positive margin.
