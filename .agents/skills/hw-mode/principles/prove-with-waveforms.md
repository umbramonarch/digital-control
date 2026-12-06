# Iron Law: Prove With Waveforms, Bode Margins & Deterministic Artifacts

Never assert that a converter, controller, or board is stable, safe, or ready based on intuition or hand calculation alone.

- **Steady-State & Transients**: Cite exact SIMBA suite scenarios (`overall: pass`, `bus_voltage`, `inductor_current`, `subharmonic_ratio_db`) generated after the latest edit.
- **Control Margins**: Cite `.\psim control` and `.\psim ac-sweep --mode both` outputs ($f_c$, PM, GM, $M_s$, Middlebrook margin, and switching-vs-analytical max dB/deg delta).
- **Firmware Integrity**: Cite `.\psim verify-sil` (zero GCC warnings with `-Wall -Wextra -Werror` and `float32_vs_float64_parity` pass).
- **Reliability & Hardware**: Cite `.\psim wca`, `.\psim thermal`, and `.\psim hw <project> parity` outputs verbatim.
