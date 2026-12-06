# SIMBA Evaluation Report — 3-Phase Buck-OCP Benchmark

> **Printable Edition:** Open `reports/simba_evaluation_and_meeting_dossier.html` in any browser and press `Ctrl+P` (A4, *Background graphics* ON) for the dark-ink engineering report with 5 real-component SVG diagrams, the plain-English digital control walkthrough, and printable meeting notes.

---

## 1. Executive Evaluation of SIMBA

| Evaluation Area | Rating | How SIMBA Performed (Measured Evidence) |
|---|---|---|
| **Python API & AI / Claude Code Workflow** | **Best in class** | Pure Python circuit assembly, typed `.pyi` stubs, text JSON `.jsimba` files, headless parallel runs, and SVG export make SIMBA far easier to automate with Claude Code and Git/CI than SIMPLIS or LTspice. Main gap: no programmatic schematic auto-layout/router. |
| **Digital C99 Firmware Co-Simulation** | **Strong** | Native `C Code` block runs exact production C99 firmware (`ocp_control.c`) with only **~2.3%** runtime overhead. All **30/30** control scenarios pass across 18 / 24 / 30 V and 12-bit ADC / 11-bit PWM quantization, tracking `120.00 A / 59.99 A / 30.00 A` (±0.05%) with **0.35 ms** short-circuit settling. |
| **Solver Speed & Modeling Sensitivity** | **Tier-dependent** | Fast on clean topologies (bare 100 kHz buck: **2.75 s** for 0.56 s; closed-loop `real_macro`: **13.1–19.1 s**). Mixing tiny nH parasitics and snubbers into half-second runs slows it **5.4×–6.4×** (84–107 s). Narrow PWM pulses (3.7% duty) require small time steps (5 ns), 60 s idle off-times take 302 s, and Python.NET array copying adds 3–15 s. |
| **Native Physical Semiconductor & Magnetic Models** | **Capable (quirks)** | `Detailed MOSFET (Datasheet)`, `Detailed Diode` / `Diode with Reverse Recovery`, and `Saturable Inductor` run 3 ms / 30 V fault stress in **3.6–6.2 s** (4/4 PASS), capturing real switching loss (`15.4–16.3 W` MOSFET, `71.8 W` diode) and realistic `V_DS` spikes (`46–65 V` vs. `74.2 V` ideal-switch artifact). Requires charge-equivalent scalar capacitances and external probes. |
| **Vendor SPICE `.SUBCKT` Import** | **Not reliable** | Official Infineon `IPT015N10N5` subcircuits in `SPICE Netlist`: Level 0 rejected (`VTO=0`); Level 1 gives `3.30 mOhm` (2.2–2.6× high); Level 3 diverges to `9.5×10^14 °C` while silently reporting `status=OK`. Keep LTspice for vendor transistor SPICE models. |
| **Role at Work Alongside Existing Tools** | **Strong addition** | Best adopted as our **Python + Claude Code + C-firmware verification layer** alongside SIMPLIS (POP steady state, fast Bode plots) and LTspice (unmodified vendor SPICE models). |

---

## 2. Circuit Overview & Digital Control (Plain English)

In normal operation (`< 30 A`), the single high-side switch (`S_main`, nonsynchronous buck with freewheeling diode `D_free`) stays **fully on**, passing the 18–30 V input straight to the load. Once current reaches `30 A`, one portable C99 function (`ocp_step()` in `projects/buck_ocp/firmware/ocp_control.c`) runs every **50 µs (20 kHz)** — once every 5 switching cycles (100 kHz):

1. **Measure:** Probes read `i_L`, `V_in`, and `V_out`. A 10 µs (100 kHz) moving average removes switching sawtooth ripple before the 20 kHz snapshot (rounded to 12-bit ADC steps in MCU mode: 250 A / 60 V full scale).
2. **Estimate Fault Size (100 µs window):** Subtracts capacitor current `C * dV_out / dt` (KCL) from `i_L` to isolate true load current, then scales by `V_in / V_out` to estimate the current at full input voltage: **Class 1 (`>= 115 A`)**, **Class 2 (`55–115 A`)**, or **Class 3 (`< 55 A`)**.
3. **Run the 3-Step Wall-Clock Timer:** Steps the current limit down: **120 A (15 ms) -> 60 A (30 ms) -> 30 A (500 ms) -> 60 s OFF -> 3 ms soft-start ramp (0 -> 98%)**. Class 2 enters at 60 A, Class 3 at 30 A. Early fault clearing returns the switch fully on while the wall clock keeps running.
4. **Calculate Duty Cycle:** Starts with feedforward `V_out / V_in`, adds a PI correction (`Kp = 0.0016, Ki = 3.5`, zero at 348 Hz) scaled by `24 V / V_in` so 18 / 24 / 30 V respond alike, pauses integration at `0%` or `98%` (anti-windup), quantizes to 11-bit PWM in MCU mode, and applies the new duty **one tick (50 µs) later** like a real MCU.
5. **Hardware Backstop:** An analog hysteresis comparator monitors **raw, unaveraged** `i_L` continuously, cutting the gate immediately at `145 A` and releasing below `135 A`.

---

## 3. Real SIMBA Semiconductors & Saturable Inductor (30 V, 3 ms Benchmark)

- **A (Idealized Blocks):** 0-ns `Controlled Switch with Threshold` + `Ideal Diode` + linear `4.5 µH` inductor (`dt = 5 ns`).
- **B (Real Semi + RR Diode + Sat L):** `Detailed MOSFET (Datasheet)` (`IPT015N10N5`) + `Diode with Reverse Recovery` (`t_rr=120 ns`, `I_rrm=15 A`) + `Saturable Inductor` (`EK55246-4R5M-330AH`, `dt = 2 ns`).
- **C (Real Semi + TMBS Schottky + Sat L):** Same MOSFET & saturable core + `Detailed Diode` (`VS-QA400FA10`, nonlinear `C_j 4.0 -> 1.2 nF`, `dt = 5 ns`).

| Metric (30 V, 3 ms, fault @ 1 ms) | `a40` Ideal (A) | `a40` Real (B) | `b80` Ideal (A) | `b80` Real (B) | `short` Ideal (A) | `short` RR (B) | `short` Sch. (C) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Stress Verdict (13 checks) | PASS | **PASS** | PASS | **PASS** | PASS | **PASS** | **PASS** |
| Peak MOSFET `V_DS` (V) | 39.32 | 39.87 | 69.94 | **45.63** | 74.18 | **45.96** | **65.44** |
| Min `switch_node` Voltage (V) | −7.54 | −8.85 | −27.62 | **−14.01** | −31.11 | **−14.54** | −33.33 |
| Peak MOSFET Current `I_sw` (A) | 93.38 | 66.36 | 144.35 | 137.45 | 155.02 | 145.06 | **174.99** |
| Diode `I_d` Max / Min (A) | 66.0 / 0 | 73.8 / 0 | 138.4 / 0 | 154.8 / 0 | 149.4 / 0 | 164.2 / 0 | 158.2 / **−30.5** |
| `I_L` Peak / Single-Cycle Ripple (A) | 66.1 / 17.3 | 66.4 / 17.1 | 135.5 / 17.6 | 137.5 / 17.7 | 145.3 / 4.95 | 145.5 / **5.43 (+9.7%)** | 145.5 / **5.42 (+9.5%)** |
| `V_DS` 10–90% Rise / Fall (ns) | 15.0 / 5.0 | **38.0 / 20.5** | 5.0 / 5.0 | **34.0 / 21.7** | 5.0 / 5.0 | **30.0 / 23.2** | **35.0 / 30.0** |
| Max `dv/dt` Rise / Fall (V/ns) | 4.6 / −6.1 | 5.2 / −15.8 | 7.2 / −6.1 | 6.2 / −6.8 | 13.4 / −6.1 | **0.86 / −1.37** | **0.85 / −1.04** |
| MOSFET Cond / Sw / Total Loss (W) | 0.50 / 0 / 0.50 | 0.48 / 2.17 / **2.66** | 1.63 / 0 / 1.63 | 1.47 / 4.66 / **6.13** | 1.51 / 0 / 1.51 | 1.53 / 13.88 / **15.42** | 1.66 / 14.61 / **16.28** |
| Freewheeling Diode Loss (W) | 5.99 | 5.96 | 14.50 | 14.40 | 72.27 | **71.81** | **71.82** |
| SIMBA Wall Time (s) / Median `dt` | 1.38 s (120 ns) | **4.02 s** (30 ns) | 0.80 s (120 ns) | **3.55 s** (64 ns) | 1.11 s (65 ns) | **3.63 s** (6 ns) | **6.22 s** (25 ns) |

- **Thermal finding (Infineon 5-stage Cauer `Z_thJC`, `R_thJC = 0.217 K/W typ / 0.40 K/W max`):** MOSFET Step 1 (`15.4–16.3 W`, 15 ms) -> `+2.56 K typ / +3.67 K max` (`+2.71 / +3.88 K` with Schottky spike; `+5.5–6.3 K` micro-peaks). The freewheeling diode dissipates **71.8 W** (4.5× the MOSFET) because duty is ~6% during a short circuit.
- **Parts-selection lesson:** Without BOM package, cost, or thermal constraints in `spec.star`, an AI agent picked two 400 A bolted diode modules (`VS-QA400FA10`) and a 330 A choke (`EK55246-4R5M-330AH`) for a 20 A converter and left `C_out` unselected.

---

## 4. SIMBA Speed & Verification Performance

- **Runtime by modeling tier (0.56 s = 56,000 switching cycles, `--no-cache`):**
  - Bare 8-part buck: **2.75 s**
  - Clean lossy macro + C99 firmware (`real_macro`, `dt = 5 ns`): **13.1 s (`a40_24v`) / 17.8 s (`b80_24v`) / 19.1 s (`short_24v`) / 18.6 s (`short_24v` MCU)**
  - Full nanosecond PCB parasitics + snubbers in 0.56 s sweep: **84.0–107.4 s** (5.4×–6.4× slower)
  - 3 ms / 30 V physical semiconductor stress: **3.6 s (RR) / 6.2 s (Schottky)**
  - 60 s idle cool-down: **302 s** in SIMBA vs. **<0.2 s** in host C-SIL

### Full 18 / 24 / 30 V Corner Verification (`final_validation`, 12/12 PASS, ±5% / ±1.5 A settling)

| Scenario | Vin (V) | Wall (s) | `iL_max` (A) | P1 Mean (A) | P2 Mean (A) | P3 Mean (A) | `min_phase3` (A) | `settling_phase3` (ms) | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `normal_18v` | 18 | 1.48 | — (`Vout=17.89 V`) | — | — | — | — | — | PASS |
| `a40_18v` | 18 | 10.57 | 39.64 | — | — | 29.51 | 21.31 | 2.30 | PASS |
| `b80_18v` | 18 | 14.89 | 81.48 | — | 58.24 | 30.00 | 21.08 | 4.30 | PASS |
| `short_18v` | 18 | 19.60 | 145.00 | 120.00 | 59.99 | 30.00 | 17.78 | 0.35 | PASS |
| `normal_24v` | 24 | 0.52 | — (`Vout=23.85 V`) | — | — | — | — | — | PASS |
| `a40_24v` | 24 | 13.11 | 52.85 | — | — | 30.00 | 23.64 | 5.45 | PASS |
| `b80_24v` | 24 | 17.75 | 108.64 | — | 59.97 | 30.00 | 18.56 | 4.25 | PASS |
| `short_24v` | 24 | 19.10 | 144.99 | 120.00 | 59.99 | 30.00 | 19.26 | 0.35 | PASS |
| `normal_30v` | 30 | 0.44 | — (`Vout=29.82 V`) | — | — | — | — | — | PASS |
| `a40_30v` | 30 | 17.41 | 66.07 | — | — | 30.00 | 20.44 | 6.20 | PASS |
| `b80_30v` | 30 | 17.65 | 135.80 | — | 59.95 | 30.00 | 19.07 | 4.20 | PASS |
| `short_30v` | 30 | 18.18 | 144.99 | 120.00 | 59.99 | 30.00 | 19.31 | 0.35 | PASS |

- Companion suites: `sil_mcu_validation` **4/4 PASS** (`short_24v` MCU: `18.56 s`, P1 `120.01 A`, P2 `60.00 A`, P3 `30.00 A`, p-p `0.39 A`, settle `0.35 ms`), `open_loop` **3/3 PASS**, `smoke` **2/2 PASS**, `classification` **6/6 PASS**, `recovery` **3/3 PASS**, `verify-sil` **7/7 PASS**, `powersim check` **0 errors**.

---

## 5. Meeting Questions & Vendor Feedback

### Questions for the SIMBA Team
- [ ] **Q1 (Narrow PWM edges):** Why does predictive `TimeStep` couple to PWM edge placement (`dt=25 ns` caused a quantization limit cycle at 3.7% duty; `dt=250 ns` caused −15% DC error on a bare buck)?
- [ ] **Q2 (Bode & POP):** How does `ACSweepTestBenchJob` compare to SIMPLIS POP + AC on a 100 kHz buck? Is a periodic-operating-point solver planned?
- [ ] **Q3 (Infineon SPICE `.SUBCKT`):** Official `IPT015N10N5` L0 was rejected (`VTO=0`), L1 gave `3.3 mOhm` vs. `1.5 mOhm`, and L3 diverged to `9.5×10^14 °C` while reporting `status=OK`. Are behavioral vendor `.SUBCKT` files officially supported, or is `Detailed MOSFET (Datasheet)` the intended path?
- [ ] **Q4 (Detailed MOSFET & diode quirks):** `Detailed MOSFET (Datasheet)` locked into a 2-step cycle at small `C_rss` (~100 pF) and silently broke on `C(V)` matrix strings; `Diode with Reverse Recovery` built-in current scope always returned `0 A`. Are nonlinear `C(V_DS)` tables, built-in scopes, and divergence errors on the roadmap?
- [ ] **Q5 (Python extraction):** Can you offer zero-copy NumPy export and windowed/decimated scopes to eliminate 3–15 s Python.NET extraction overhead?
- [ ] **Q6 (Long idle periods):** Can the solver fast-forward multi-second OFF dwell periods (`60 s` took `302 s` with the switch OFF)?
- [ ] **Q7 (AI workflow & auto-layout):** Is a schematic auto-layout/routing API or an official MCP / Claude Code starter kit planned?
- [ ] **Q8 (Licensing & CI):** How do parallel seats, headless CI keys (`SIMBA_DEPLOYMENT_KEY`), floating seats, and offline `.jsimba` editing work?
- [ ] **Q9 (Firmware & Simulink):** How cleanly does `C Code (External File)` handle multi-file MCU projects, and how mature is FMU export to Simulink?

### Concrete Feedback to Share
1. **Strengths:** Python API (`aesim.simba`), typed `.pyi` stubs, JSON `.jsimba`, SVG export, and native C99 `C Code` (~2% overhead) lead LTspice and SIMPLIS for AI/CI workflows.
2. **Speed asks:** Zero-copy NumPy export, `TimeStep`-independent PWM edges, and idle-period fast-forward.
3. **Physical-model asks:** Support nonlinear `C(V_DS)` tables or reject matrix strings at validation; resolve small-`C_rss` 2-step lockup; resolve `Diode with Reverse Recovery` current scope (always `0 A`) and add built-in scopes to Detailed MOSFET/Diode; flag numerical divergence (`10^14 °C`) as an error instead of `status=OK`; document `Saturable Inductor` apparent vs. incremental `L(I)`.
4. **Python API rough edges:** Offline `AddDevice` returning `None`, `setattr(..., "Code")` mangling vs. `.UserValue`, `C Code` pin count order, empty `TimePoints` on C-Code scopes, `ThermalData` deduplication across designs, offline `JsonProjectRepository` restriction.
5. **Adoption multiplier:** Programmatic schematic auto-layout/auto-router so AI-generated `.jsimba` files open cleanly in SIMBA Desktop.
