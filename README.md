# Current-limiting synchronous buck (SIMBA / aesim.simba)

Digital average-current-limit buck used as an overcurrent-protection stage,
modelled on the Phoenix Contact QUINT4-UPS/24DC/24DC/20 spec (battery
features ignored): pass-through in normal operation, sequential current
limiting on overload, latch-off if the overload persists.

Everything is generated and run from Python with the SIMBA solver.
`build_current_limit_buck.py` is the single source of truth; the `.jsimba`
files are written once from it and open in SIMBA Desktop.

## Spec summary

- Vin 18–30 V DC (nominal 24 V), nominal output 20 A.
- Normal mode: high-side FET 100 % on (Vout ≈ Vin).
- Trip at the period-averaged iL ≥ 30 A, then use a 100 µs detection window
  to classify the measured attainable fault current:
  - ≥ 115 A → 120 A for 15 ms → 60 A for 30 ms → 30 A for 500 ms
  - 55–115 A → 60 A for 30 ms → 30 A for 500 ms
  - < 55 A → 30 A for 500 ms
- After the 500 ms phase with the overload still present → latch off (both
  FETs off, iL freewheels through the low-side body diode and decays to 0).
- Return to pass-through if duty saturates at max and iL < 27 A for 1 ms.
- Fast protections: continuous HW hysteresis comparator (on > 145 A, release
  < 135 A) blanking Q1, plus a 145 A kill inside the controller. The
  controller's `enable` output forces both gates off in the latched state.

## Design (non-ideal model)

- Source 24 V + 5 mΩ / 100 nH cable; Cin 940 µF + 5 mΩ + 3 nH.
- Local bridge decoupling/damping: 10 µF + 2 mΩ + 0.1 nH directly at the
  half-bridge input, plus a 0.25 Ω + 4.7 nF series-RC snubber across each
  MOSFET (no extra ESL element in the ideal-switch model; explicit sub-nH
  snubber ESL made the solver collapse to its minimum step).  The snubbers are connected with explicit electrical connector
  labels because SIMBA's auto-router merged long direct wires into the wrong
  power net in the experiment scaffold.
- Q1/Q2 = "Ideal MOSFET with Diode", 2× IPT007N06N-class in parallel:
  Ron 0.5 mΩ (hot), Vf 0.8 V, Rd 2 mΩ; fsw 100 kHz, dead time 100 ns.
- L 4.7 µH (DCR 0.8 mΩ) + 0.25 mΩ shunt; Cout 440 µF + 2.5 mΩ.
- Thermal (estimates): R_JC 0.2 K/W + C 0.025 J/K, R_CH 0.3 K/W each,
  shared heatsink 1.5 K/W + 50 J/K to 60 °C ambient. Formula losses:
  conduction i²·0.375 mΩ·(1+0.006·ΔT), Eon 15 nJ/(V·A), Eoff 10 nJ/(V·A),
  Err 37.5 nJ/V.
- Controller = SIMBA "C Code" block. Acquisition/protection runs at 1 MHz;
  the PI update remains at 100 kHz with a one-control-period computation
  delay. Current feedback is the causal average of the last ten 1 µs samples
  (exactly one switching period), not a single point sample. Average-mode PI:
  d = Vout/Vin + PI(iref − iL_avg), Kp = 0.006 duty/A,
  Ki = 37.7 duty/(A·s) (PI zero 1 kHz), clamp [0, 0.98] with conditional
  anti-windup. Gains normalised by 24/vin (vin clamped to [15, 35] V) →
  constant ~4.1 kHz crossover, PM ≈ 59°, over 18–30 V.
- Fault classification uses measured attainable current rather than the raw
  restart inrush peak: over the last 40 µs of the detection window the
  controller estimates i_load ≈ iL_avg − Cout·dVout/dt, infers
  Rload ≈ Vout/i_load, and classifies Vin/Rload into the bands above. A
  high measured peak with Vout still collapsed (< 45 % of Vin) remains an
  unambiguous severe-short override.
- PWM: centre-aligned triangle carrier + comparator. With the production
  carrier (amplitude 1, offset 0, duty cycle 0.5, phase shift 0) SIMBA
  numerically gives triangle = 0 at every kTs and the comparator pulse
  centres exactly at kTs (phase 0 probe: centers 10, 20, 30 µs at 100 kHz).
  duty ≥ 0.999 forces continuous ON.

## File layout

- `build_current_limit_buck.py`: builds the designs (`--model nonideal|ideal`,
  `--scenarios`, `--check`, `--svg`), writes `current_limit_buck.jsimba` and
  `current_limit_buck_ideal.jsimba`.
- `run_scenarios.py`: runs the 4 scenarios from in-memory builds
  (`--from-jsimba` to use the saved file, `--vin`, `--tend`); plots + CSV in
  `plots/<model>/`.
- `optimize_controller.py`: PI grid + Nelder-Mead optimiser (`--norm-check`
  runs the Vin-normalisation A/B); writes `opt_log.csv`, `opt_result.json`,
  `plots/opt/`.
- `run_protection_scenarios.py`: protection state-machine scenarios P1–P7
  (P1/P2 full 60 s recovery; P3–P7 use a scaled 0.2 s recovery for practical
  iteration) → `plots/protection/`.
- `final_validation.py`: final sweep, 4 scenarios × Vin {18, 24, 30} at
  560 ms → `plots/final/` and `plots/final/summary_final.csv`.
- `common/simba_env.py`: loads `.env` (SIMBA key) before `import aesim.simba`.
- `docs/simba_api_notes.md`: SIMBA API discoveries and gotchas.
- `scratch/`, `logs/`: probe scripts and run logs (gitignored).
- Scenarios: `N_20A` (20 A, no fault), `A_40A`, `B_80A`, `C_short`
  (10 mΩ + 1 µH), overload applied at t = 5 ms.

## How to run (Windows venv, licensed)

```powershell
.venv\Scripts\python.exe activate_license.py          # once
.venv\Scripts\python.exe build_current_limit_buck.py  # writes the .jsimba files
.venv\Scripts\python.exe run_scenarios.py --model nonideal
.venv\Scripts\python.exe optimize_controller.py
.venv\Scripts\python.exe final_validation.py
```

Runs use all available parallel-simulation licenses via a process pool.

## Final results (summary_final.csv, 560 ms runs)

| scenario | Vin | trip ms | class | phases ms (120/60/30) | iL pk A | final | Q1 W | Tj1 pk °C | accept |
|---|---|---|---|---|---|---|---|---|---|
| N_20A | 18 | – | – | – | 15.2 | 0 | 0.10 | 60.1 | PASS |
| N_20A | 24 | – | – | – | 20.2 | 0 | 0.19 | 60.1 | PASS |
| N_20A | 30 | – | – | – | 25.3 | 0 | 0.29 | 60.1 | PASS |
| A_40A | 18 | 5.08 | 3 | 0.1/–/500 | 35.0 | 4 | 6.28 | 63.2 | see note |
| A_40A | 24 | 5.05 | 3 | 0.1/–/500 | 48.0 | 4 | 7.94 | 64.3 | PASS |
| A_40A | 30 | 5.03 | 3 | 0.1/–/500 | 61.0 | 4 | 9.73 | 65.0 | PASS |
| B_80A | 18 | 5.04 | 2 | 0.1/30/500 | 78.3 | 4 | 8.52 | 70.3 | see note |
| B_80A | 24 | 5.03 | 2 | 0.1/30/500 | 104.2 | 4 | 8.73 | 72.6 | PASS |
| B_80A | 30 | 5.02 | 2 | 0.1/30/500 | 117.4 | 4 | 9.49 | 73.7 | see note |
| C_short | 18 | 5.03 | 1 | 15/30/500 | 148.8 | 4 | 9.18 | 90.9 | see note |
| C_short | 24 | 5.02 | 1 | 15/30/500 | 190.6 | 4 | 9.47 | 90.7 | see note |
| C_short | 30 | 5.02 | 1 | 15/30/500 | 225.2 | 4 | 9.84 | 90.9 | see note |

States: 0 normal, 1 = 120 A, 2 = 60 A, 3 = 30 A, 4 = latched off.
"0.1" in the 120 A column of A/B is the 100 µs detection window.

Pass-through efficiency incl. thermal losses (N_20A): 99.44 % at all three
input voltages. Latch-off: iL never goes below −1 A after state 4.

"see note": only the ±1 % steady-state-error criterion misses, and always on
the safe side (current below the limit):
- Vin 18 V, A_40A 30 A phase and B_80A 60 A phase: duty is pinned at
  D_MAX = 0.98 because 18 V cannot drive the limit current into the fault
  resistance.
- C_short 60 A phase and the B_80A @ 30 V 30 A phase: ~1 % residual
  under-regulation at low duty.

All protection timing, classification and latch-off behaviour is correct in
every case.

## Known limitations / next steps

- Input-bus ringing amplitude is solver-/switch-model sensitive because the
  MOSFETs are ideal instantaneous switches. The production predictive min-step
  is 5 ns: 5 ns and 10 ns give consistent bus waveforms (~27/26 V maxima in
  the persistent-short probe), whereas 1/2 ns produce non-converged sparse
  numerical spikes at ideal switching discontinuities. At 1 ns the production
  snubber network still limits persistent ringing to about 38 V (isolated
  fault-entry peak < 48 V), versus >120 V without the snubber. Absolute
  overshoot should therefore be read as a model-quality
  metric, not a hardware-accurate prediction without a detailed MOSFET/gate
  model. The added local decoupling and RC snubbers are the physical damping
  mechanism; they are not merely a solver tuning change.
- The C_short iL peak (149–225 A, rising with Vin) comes from the output
  capacitor ringing with the short-circuit wiring inductance (Vout swings
  negative), not from the control loop. Options: smaller or split Cout, a
  faster/lower comparator threshold, or a series element on the output.
- MOSFET loss and thermal data are estimates; replace them with
  manufacturer thermal XML/datasheet curves.
- Inductor saturation is not modelled (assumes Isat ≥ 140 A).
