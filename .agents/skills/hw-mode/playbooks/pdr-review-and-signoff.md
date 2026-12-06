# Playbook: PDR/CDR Design Review & Dossier Sign-Off

Use this playbook before moving from simulation/modeling (Stages 0–7) into physical PCB layout (Stages 8–10).

## Verification & Dossier Generation
1. Confirm monorepo invariants: `.\psim check` (`PASS (0 error(s))`).
2. Refresh analytical + switching verification artifacts:
   - `.\psim verify-sil <project>`
   - `.\psim control <project>`
   - `.\psim ac-sweep <project> --mode both`
   - `.\psim run <project> --suite open_loop` (when present)
   - `.\psim run <project> --suite smoke`
   - `.\psim run <project> --suite nonideal_smoke` (or `stress_detailed`)
   - `.\psim wca <project>`
   - `.\psim thermal <project>`
3. Generate self-contained offline HTML dossier (+ Markdown + optional notebook):
   - `.\psim report <project> --with-notebook`
4. Audit Every Gate in `<project>/reports/<project>_design_dossier.html`:
   - Zero Stage 0–7 `FAIL` gates.
   - Zero `PLACEHOLDER` / `TBD` MPNs if entering Stage 8+.
   - WCA Monte Carlo yield meets target; Tornado top-drivers understood.
   - Foster $T_j(t)$ peak at `65 °C` hot corner + overload pulse remains below `t_j_derated_max_c`.
   - Cold `-40 °C` ESR ripple passes; CISPR 25 conducted EMI FFT shows positive margin.
   - Review FMEA mitigation coverage and Stage 11 lab bench bring-up checklist with the user.
