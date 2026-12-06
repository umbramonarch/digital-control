# Iron Law: Open-Loop Ideal -> Closed-Loop Ideal -> Closed-Loop Non-Ideal Ladder

Never jump straight into closed-loop non-ideal simulations on a new or modified topology.

1. **Rung 1 — Open-Loop Ideal (`open_loop`)**:
   - Fixed PWM duty cycle(s), ideal switches (`ideal_numeric` profile), zero parasitic inductance/ESR.
   - Proves switching bridge polarity, buck/boost duty conversion ratios, inductor current sign conventions, and time-step stability.
2. **Rung 2 — Closed-Loop Ideal (`smoke`)**:
   - Enable digital/analog control loop (C99 firmware or LM51770 C-Code IC) on `ideal_numeric` plant.
   - Proves loop regulation, soft-start, mode transitions, and protection thresholds without parasitic artifacts.
3. **Rung 3 — Closed-Loop Non-Ideal (`nonideal_smoke` / `stress_detailed`)**:
   - Switch `component_profile` to `real_estimate` / `real_macro` / `real_detailed` with datasheet $R_{DS(\text{on})}$, inductor DCR, ESR/ESL, gate drive dynamics, reverse recovery, and saturation.
   - Proves hardware viability under real silicon and magnetic losses before Stage 8 PCB layout.
