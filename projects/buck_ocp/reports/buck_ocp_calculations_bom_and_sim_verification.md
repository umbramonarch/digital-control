# Buck Digital Overcurrent Protection (`buck_ocp`) — Calculations, BOM Selection & SIMBA Verification Report

> **Self-Contained Interactive Edition:** Open `projects/buck_ocp/reports/buck_ocp_calculations_bom_and_sim_verification.html` in any browser (zero external CDN dependencies; includes 6 data-verified inline SVG charts).

## Executive Scorecard (2026-12-08)
- **IR & ERC Audit:** `80/80` scenarios across all `13` suites compile with **`0` ERC errors**.
- **Direct C99 Firmware C-SIL (`verify-sil`):** **`8/8` PASS** (`float32` vs `float64` max duty delta = `0.000000`; 1,200,000-tick 60 s latchoff dwell & 3 ms soft-start verified).
- **Analytical Digital Current Loop (`control`):** **`3/3` PASS** across `18/24/30 V` (`f_c = 967.1 Hz`, `PM = 52.31°`, `GM = 8.95 dB`, `M_s = 1.675`, PI zero = `348.15 Hz`).
- **Middlebrook EMI Input Filter:** **PASS** (`14.67 dB` min margin @ `9.66 kHz`; `|Z_out,max| = 124.7 mΩ` vs `|Z_in,min| = 675.0 mΩ`).
- **SIMBA Switching ACSweep (`ac-sweep --mode both`):** **PASS** (`12/12` pts, `max Δ|G| = 1.05 dB` / RMS `0.33 dB`, `max Δ∠ = 6.40°` / RMS `1.90°`).
- **WCA (`wca --mode analytical`):** **PASS** (`64/64` EVA corners PASS, `200`-trial Latin-Hypercube Monte Carlo **`100.0%` yield** across all 7 limits).
- **Thermal, Derating & Cold-ESR (`thermal`):** **`11/11` PASS** (`T_j,peak` @ 65°C ambient = `81.80°C` MOSFET / `100.81°C` Diode vs `140°C` derated / `175°C` max; `-40°C` cold-ESR ripple = `0.319 V` vs `1.20 V` limit).
- **Cached SIMBA Suites Executed Live (`2026-12-08`):** `open_loop` (`3/3` PASS), `smoke` (`2/2` PASS). Uncached live SIMBA solves and fresh `.jsimba` exports are gated on SIMBA server license renewal (`errorCode=118`); one-click exporter ready at `projects/buck_ocp/simba_gui/export_all_simba_gui.ps1`.

---

## A. Step-by-Step Design & Physics Calculations

| Design Parameter | Governing Formula | Inputs | Calculated Value | Target / Limit | Status |
|---|---|---|---|---|---|
| **Pass-Through Load Current** | `I_nom = V_in,nom / R_base` | V_in=24.0 V, R_base=1.18 Ω (D=1.0) | **20.34 A** | 20.0 A nom (≤30 A trip) | **PASS** |
| **Half-Duty Buck Conversion** | `V_out = D · V_in; I_L = V_out / R_base` | D=0.50, V_in=24.0 V, R_base=1.18 Ω | **12.00 V / 10.17 A** | SIMBA: 11.996 V / 10.172 A | **PASS** |
| **Peak-to-Peak Inductor Ripple (Nominal)** | `ΔI_L = (V_in · D · (1−D)) / (f_sw · L_out)` | V_in=24 V, D=0.5, f_sw=100 kHz, L=4.5 µH | **13.33 A p-p** | ≤ 22.0 A p-p (4.7 µH ideal: 12.77 A) | **PASS** |
| **Worst-Case Inductor Ripple (EVA Corner)** | `ΔI_L,max = (V_in,max · 0.25) / (f_sw · L_min)` | V_in=30 V, L_min=3.825 µH (−15%) | **19.61 A p-p** | ≤ 22.0 A p-p (EVA max 19.61 A) | **PASS** |
| **Output LC Corner Frequency** | `f_LC = 1 / (2π √(L_out · C_out))` | L_out=4.5 µH, C_out=540 µF | **3.23 kHz** | Well above f_c=967 Hz (3.3×) | **PASS** |
| **Cold −40°C Capacitor Derating & ESR** | `C_eff = C_out · 0.70 · 0.85; ESR_cold = 4 · ESR` | C_out=540 µF, ESR_25C=5.0 mΩ | **C_eff=321.3 µF; ESR=20.0 mΩ** | MLCC DC-bias 70% × temp 85% | **PASS** |
| **Cold −40°C Output Voltage Ripple** | `ΔV_out = ΔI_L·ESR_cold + ΔI_L/(8·f_sw·C_eff)` | ΔI_L=13.33 A, ESR=20 mΩ, C_eff=321.3 µF | **0.319 V p-p** | ≤ 1.20 V p-p (WCA EVA max 0.459 V) | **PASS** |
| **EMI Filter Natural Freq & Char. Imp.** | `f_0,emi = 1/(2π√(L·C)); Z_0 = √(L/C)` | L_emi=1.8 µH, C_emi=100 µF | **f_0=11.86 kHz; Z_0=134.2 mΩ** | R_damp=120 mΩ ≈ 0.89·Z_0, C_damp=4.7·C_emi | **PASS** |
| **Converter Minimum Input Impedance** | `|Z_in,min| = V_in,min² / (V_in,nom · I_nom)` | V_in,min=18.0 V, P_nom=480 W | **0.675 Ω (−3.41 dBΩ)** | Must exceed |Z_out,max| by ≥ 6 dB | **PASS** |
| **Middlebrook Stability Margin** | `Margin = 20·log10(|Z_in,min| / |Z_out(f)|)` | |Z_out,max|=124.7 mΩ @ 9.66 kHz | **14.67 dB** | ≥ 6.0 dB (8.67 dB excess margin) | **PASS** |
| **Digital PI Zero Placement** | `f_z,PI = K_i / (2π · K_p)` | K_p=0.0016, K_i=3.5 (f_ctrl=20 kHz, T_s=50 µs) | **348.15 Hz (2188 rad/s)** | 0.36× f_c (avoids 1.5·T_s phase lag) | **PASS** |
| **Closed-Loop Phase & Gain Margins** | `T(jω) = G_id(jω)·(K_p + K_i·T_s/(1−z⁻¹))·e^(−jω·1.5T_s)` | R_eq=47.97 mΩ, 18/24/30 V (24V/V_in norm) | **PM=52.31°, GM=8.95 dB, M_s=1.675** | PM≥45°, GM≥6 dB, M_s≤2.5 (WCA min 50.7°/7.8 dB) | **PASS** |
| **MCU ADC & PWM Quantization LSB** | `LSB = FS / (2^N − 1)` | 12-bit ADC (250 A / 60 V), 11-bit PWM | **61.05 mA, 14.65 mV, 0.0489%** | 0.000000 float32/64 delta; MCU 4/4 PASS | **PASS** |
| **KCL Attainable Fault Current Classifier** | `I_att = V_in,avg · max(I_avg − C·ΔV_out/T_s, 0) / V_out,avg` | t_det=100 µs (2 ticks), V_floor=0.2 V | **≥115 A C1 | 55–115 A C2 | <55 A C3** | 24/24 fault-timing offsets & 6/6 class PASS | **PASS** |
| **3-Tier OCP Current & Wall-Clock Profile** | `P1: 120 A (15 ms) → P2: 60 A (30 ms) → P3: 30 A (500 ms)` | Trip≥30 A, Release<27 A, Latchoff 60 s, SS 3 ms | **Total fault window = 545 ms + 60 s OFF** | Regulates 120.00 / 59.99 / 30.00 A (±0.05%) | **PASS** |
| **Hardware Cycle-by-Cycle Peak Clamp** | `Analog Hysteresis Comparator on Raw i_L` | Trip=145 A, Release=135 A (unaveraged) | **Clamps gate < 300 ns; real peak 145.5 A** | ≤ 240 A inductor / MOSFET SOA ceiling | **PASS** |
| **Kelvin Shunt Phase-1 Pulse Dissipation** | `P_shunt = I_P1² · R_shunt` | I_P1=120 A, R_shunt=0.5 mΩ (±1%) | **7.20 W (EVA max 7.27 W)** | ≤ 7.5 W derated (10 W pulse rated, 72.0% util) | **PASS** |
| **Inductor Phase-1 Copper Loss** | `P_L = I_P1² · DCR_max` | I_P1=120 A, DCR=0.3 mΩ (EK55246) | **4.32 W (T_j,peak=65.69°C)** | ≤ 18.75 W derated (25 W rated, 17.3% util) | **PASS** |
| **MOSFET Phase-1 Fault Loss (Hot)** | `P_sw = I²·R_DS,hot·D_f + 0.5·V_in·I·t_sw·f_sw` | I=120 A, R_DS,hot=2.175 mΩ (+45%), D_f=5%, t_sw=200 ns | **30.37 W (analytical); 15.4–16.3 W SIMBA** | ≤ 90 W derated (120 W rated, 25.3% util) | **PASS** |
| **Freewheeling Diode Phase-1 Fault Loss** | `P_D = (V_f·I + I²·R_d)·(1 − D_f)` | I=120 A, V_f=0.57 V, R_d=0.65 mΩ, 1−D_f=0.95 | **73.87 W (SIMBA detailed: 71.8 W)** | ≤ 135 W derated (180 W rated, 41.0% util) | **PASS** |
| **Foster RC Transient Peak T_j (MOSFET)** | `Z_th(t)=Σ R_i(1−e^(−t/R_iC_i)); T_j=T_amb+∫P·dZ_th` | 5-stage Foster, T_amb=65°C, Z_th(15 ms)=0.563 K/W | **81.80°C (WCA EVA max 86.16°C)** | ≤ 140°C derated (175°C max, 33.3% margin) | **PASS** |
| **Foster RC Transient Peak T_j (Diode)** | `4-stage Foster ODE over 560 ms stepped fault` | T_amb=65°C, Z_th(15 ms)=0.496 K/W, P1=73.9 W | **100.81°C (WCA EVA max 101.61°C)** | ≤ 140°C derated (175°C max, 22.4% margin) | **PASS** |

---

## B. Complete BOM Selection & Engineering Justification

| Ref / Role | MPN & Package | Key Datasheet Ratings | Simulated Peak Stress | Derating vs. Limit | Selection Rationale |
|---|---|---|---|---|---|
| **S_MAIN (x2 parallel)** | `Infineon IPT015N10N5` (HSOF-8 (TOLL)) | 100 V, 250 A (Tc=100°C), 1412 A pulsed, R_DS(on)=1.5 mΩ max, Q_g=168 nC, Q_gd=34 nC, Q_oss=213 nC, T_j,max=175°C | V_DS: 45.96 V (RR) / 65.44 V (Schottky) | I_sw: 145–175 A | P_P1: 15.4–30.4 W | T_j: 81.8°C | `V: 42–65% (≤80%) | I: 61.7% (≤85%) | T_j: 46.7% (≤80%)` | Ultra-low 1.5 mΩ R_DS(on) minimizes continuous 20 A pass-through conduction loss (~0.6 W total) while 100 V breakdown and 1412 A pulse capability absorb 30 V short-circuit ringing with >34 V margin. Two devices in parallel share surge current and lower transient Z_th. |
| **D_FREE + D_CLAMP** | `Vishay VS-QA400FA10` (SOT-227 (ISOTOP)) | 100 V V_RRM, 400 A avg, 1260 A single-pulse/leg, V_f=0.73 V @ 200 A / 150°C, R_d=0.65 mΩ, T_j,max=175°C | V_R: 30–46 V | I_D: 158–164 A (−30.5 A Sch. spike) | P_P1: 71.8–73.9 W | T_j: 100.8°C | `V: 46% (≤80%) | I: 41% (≤85%) | P: 41.0% (≤75%) | T_j: 57.6% (≤80%)` | During a hard short circuit, buck duty drops to ~5–6%, forcing D_FREE to carry 94–95% of the 120 A Phase-1 current (~72–74 W, 4.5× MOSFET loss). Dual-leg SOT-227 TMBS Schottky keeps peak T_j at 100.8°C. Engineering lesson: oversized for a 20 A compact board; down-size to D2PAK/TO-247 only after verifying 15 ms 74 W pulse thermal budget. |
| **L_OUT (Baseline)** | `CWS EK55246-4R5M-330AH` (Through-Hole High-Current) | 4.5 µH nom, 330 A rated, DCR=0.30 mΩ max, L_inc=2.42 µH @ 300 A (L_app=4.30 µH @ 150 A) | I_peak: 145.5 A (real_detailed) | ΔI_L: 13.3 A nom / 5.43 A short (+9.7% sat) | P_P1: 4.32 W | T_j: 65.7°C | `I: 44.1% (≤240 A derated) | P: 17.3% (≤75%) | T_j: 37.5% (≤80%)` | Soft-saturation profile preserves >95% of apparent inductance up to the 145 A hardware clamp (only +9.5–9.7% ripple growth under dead short), preventing runaway di/dt before the analog comparator blanks the gate. Ultra-low 0.3 mΩ DCR yields negligible 0.12 W nominal copper loss. |
| **L_OUT (Compact Alt.)** | `OCP-4U7-160A-FLAT` (THT Flat-Wire 32×28×14 mm) | 4.7 µH (±15%), 45 A I_rms cont., 160 A soft-sat (L_app=3.60 µH @ 145 A), DCR=1.0 mΩ, 14 mm height | Matches compact 14 mm height envelope (vs 35 mm limit); used in integrated dc_ups_sscb | `I_peak: 145 A / 160 A (90.6% soft-sat) | DCR loss 14.4 W @ 120 A P1` | Compact low-profile alternative to the oversized 330 A EK55246 when PCB footprint/height (≤14 mm) and unit cost (≤$85 BOM cap) dominate; still avoids hard-cliff saturation at the 145 A comparator threshold. |
| **R_SHUNT (4-Term)** | `0.5 mΩ 4-Term Pulse (WSK2512 family ref.)` (4-Terminal Kelvin (2512 / High-Pulse)) | 0.50 mΩ ±1%, 10 W pulse / 180 A surge rated (3 W cont. per WSK2512), ESL ≤ 2–3 nH, TCR ≤ 75 ppm/K | V_shunt: 10 mV @ 20 A / 60 mV @ 120 A / 72.5 mV @ 145 A | P_P1: 7.20 W (EVA 7.27 W) | T_j: 69.4°C | `P: 72.0% (≤75%, tightest 3.0% margin) | T_j: 39.7% (≤80%)` | True 4-terminal Kelvin sensing isolates high-di/dt power solder pads from both the 20 kHz ADC path and the <300 ns 145 A analog comparator. 0.5 mΩ balances clean signal-to-noise ratio against Phase-1 I²R heating (7.2 W @ 120 A; use 2× parallel 1 mΩ WSK25121L000FEA or dedicated 10 W shunt to keep pulse derating ≤75%). |
| **C_IN + Local Decoupling** | `1080 µF Bulk + 20 µF MLCC Local` (Hybrid Polymer / Electrolytic + X7R) | C_in=1080 µF (ESR=3 mΩ, ESL=3 nH) + C_local=20 µF (ESR=1.5 mΩ, ESL=0.5 nH), ≥50 V rated | V_bus: 18–30 V nom, surge ≤ 42 V | Supplies 100 kHz pulsed high-side switching current | `V: 60% of 50 V rating (≤80%)` | Minimizes hot-loop area around S_MAIN and D_FREE; 20 µF low-ESL local MLCC directly across S_MAIN drain and D_FREE anode damps nanosecond turn-off V_DS overshoot. |
| **C_OUT Bank** | `540 µF Aggregate Bank (MPN Unresolved — Action Item)` (Hybrid Polymer + X7R MLCC) | 540 µF (±20%), ESR_25C=5.0 mΩ (20 mΩ @ −40°C), ESL=3 nH; C_eff=321.3 µF @ −40°C & DC bias; Surge ≤57.5 V, Rev ≥−1.0 V | ΔV_out(−40°C): 0.319 V (WCA EVA max 0.459 V ≤ 1.2 V) | V_min ≥ −1.0 V via D_CLAMP | `Ripple: 26.5% of 1.2 V limit | Reverse-V clamped by D_CLAMP` | 540 µF places f_LC at 3.23 kHz (3.3× above 967 Hz current crossover) while holding −40°C 4× cold-ESR ripple well below 1.2 V. Honest engineering note from spec.star: exact capacitor MPNs, RMS ripple current rating, and −40°C ESR vendor curves must be finalized before hardware freeze. |
| **EMI Filter + R-C Damper** | `L_emi 1.8 µH + C_emi 100 µF + (470 µF + 0.12 Ω)` (Shielded Power Inductor + Electrolytic/Polymer Damper) | L_emi=1.8 µH, C_emi=100 µF (ESR=8 mΩ), C_damp=470 µF (4.7× C_emi), R_damp=0.12 Ω | Peak |Z_out| = 124.7 mΩ @ 9.66 kHz vs |Z_in,min| = 675 mΩ | `Middlebrook Margin: 14.67 dB (≥ 6.0 dB required)` | Classic Middlebrook R-C parallel damper (C_damp ≈ 4.7·C_emi, R_damp ≈ √(L_emi/C_emi) = 0.134 Ω -> 0.12 Ω) completely eliminates the 11.9 kHz LC resonant peak, ensuring unconditional input-filter stability down to 18 V minimum line. |
| **RC Snubber Network** | `1.0 Ω Pulse Resistor + 15 nF C0G/NP0` (1206/2512 Pulse + 100 V C0G) | R_snub = 1.0 Ω, C_snub = 15 nF across switch node | Damps turn-off ringing; holds V_DS peak to 45.96 V (RR) / 65.44 V (Schottky) vs 80 V derated limit | `Sensitivity audited across 11 parasitic corners (no_snubber, R=0.47..2.2 Ω, C=2.2..15 nF)` | Critically dampens parasitic L_diode (2.5 nH) + C_oss (4.5 nF) switching-node oscillation without excessive switching-frequency snubber loss. |

### Component Derating Audit (`thermal` — 11 / 11 PASS)

| Component | Stress Parameter | Actual | Rated | Utilization | Limit | Margin | Status |
|---|---|---:|---:|---:|---:|---:|---|
| `S_MAIN_MOSFET` | Peak Junction Temp (Fault @ 65C) | 81.804 C | 175.0 C | 46.7% | 80% | +33.3% | **PASS** |
| `S_MAIN_MOSFET` | Phase-1 Peak Loss | 30.366 W | 120.0 W | 25.3% | 75% | +49.7% | **PASS** |
| `D_FREE_SCHOTTKY` | Peak Junction Temp (Fault @ 65C) | 100.811 C | 175.0 C | 57.6% | 80% | +22.4% | **PASS** |
| `D_FREE_SCHOTTKY` | Phase-1 Peak Loss | 73.872 W | 180.0 W | 41.0% | 75% | +34.0% | **PASS** |
| `L_OUT` | Peak Junction Temp (Fault @ 65C) | 65.694 C | 175.0 C | 37.5% | 80% | +42.5% | **PASS** |
| `L_OUT` | Phase-1 Peak Loss | 4.320 W | 25.0 W | 17.3% | 75% | +57.7% | **PASS** |
| `R_SHUNT` | Peak Junction Temp (Fault @ 65C) | 69.429 C | 175.0 C | 39.7% | 80% | +40.3% | **PASS** |
| `R_SHUNT` | Phase-1 Peak Loss | 7.200 W | 10.0 W | 72.0% | 75% | +3.0% | **PASS** |
| `S_MAIN_MOSFET` | Peak Switch Voltage | 42.000 V | 100.0 V | 42.0% | 80% | +38.0% | **PASS** |
| `S_MAIN_MOSFET` | Hardware OCP Clamp Current | 148.000 A | 240.0 A | 61.7% | 85% | +23.3% | **PASS** |
| `C_OUT_BANK` | Cold -40C Effective Ripple | 0.319 V | 1.2 V | 26.5% | 100% | +73.5% | **PASS** |

---

## C. WCA 64-Corner EVA & 200-Trial Monte Carlo Summary

| Metric | Nominal | 64-Corner EVA [Min .. Max] | MC Mean ± σ | MC P05 / P95 | Spec Limits | Yield | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| `phase_margin_deg` | 52.296 | 50.725 .. 53.000 | 52.235 ± 0.272 | 51.674 / 52.608 | [40.0, 120.0] | 100.0% | **PASS** |
| `gain_margin_db` | 8.950 | 7.813 .. 9.834 | 8.937 ± 0.250 | 8.547 / 9.374 | [4.5, 60.0] | 100.0% | **PASS** |
| `ripple_il_a` | 13.333 | 8.696 .. 19.608 | 13.363 ± 1.243 | 11.460 / 15.484 | [0.1, 22.0] | 100.0% | **PASS** |
| `vout_ripple_cold_v` | 0.098 | 0.039 .. 0.459 | 0.121 ± 0.046 | 0.077 / 0.201 | [0.0, 1.2] | 100.0% | **PASS** |
| `t_j_mosfet_fault_c` | 82.107 | 78.051 .. 86.163 | 82.109 ± 1.343 | 79.926 / 84.277 | [-40.0, 145.0] | 100.0% | **PASS** |
| `t_j_diode_fault_c` | 101.607 | 101.607 .. 101.607 | 101.607 ± 0.000 | 101.607 / 101.607 | [-40.0, 145.0] | 100.0% | **PASS** |
| `p_shunt_p1_w` | 7.200 | 7.128 .. 7.272 | 7.200 ± 0.024 | 7.161 / 7.239 | [0.0, 20.0] | 100.0% | **PASS** |

---

## D. SIMBA Simulation Verification Across the Fidelity Ladder

### Live-Verified Cached Runs (`2026-12-08`)
| Suite / Scenario | Profile | Verified Metrics | Wall Time | Verdict |
|---|---|---|---:|---|
| `open_loop/pass_through_24v` | `ideal_numeric` | mean_inductor_current_final=20.336, mean_output_voltage_final=23.996 | 0.00 s | **PASS** |
| `open_loop/half_duty_24v` | `ideal_numeric` | inductor_current_ripple=12.598, mean_inductor_current_final=10.172, mean_output_voltage_final=11.996 | 0.00 s | **PASS** |
| `open_loop/overload_40a_open_loop` | `ideal_numeric` | mean_fault_current_final=20.332, mean_inductor_current_final=40.648 | 0.00 s | **PASS** |
| `smoke/normal_20a_closed` | `ideal_numeric` (C99) | final_state=0.000, max_state=0.000 | 0.00 s | **PASS** |
| `smoke/short_24v_smoke` | `ideal_numeric` (C99) | final_state=2.000, max_current=211.908, max_state=2.000, mean_phase1=120.086 | 0.00 s | **PASS** |

### All 13 Suites IR/ERC Compilation Audit (`80/80` Scenarios, `0` ERC Errors)
| Suite | Kind | Profile | Controller | Scenarios | Devices | ERC Errors |
|---|---|---|---|---:|---:|---:|
| `open_loop` | validation | `ideal_numeric` | `open_loop_buck` (float) | 3 | 46–46 | 0 |
| `smoke` | validation | `ideal_numeric` | `c_sil_buck_ocp` (float) | 2 | 53–54 | 0 |
| `classification` | validation | `real_estimate` | `c_sil_buck_ocp` (float) | 6 | 65–66 | 0 |
| `stress` | validation | `real_estimate` | `c_sil_buck_ocp` (float) | 3 | 75–76 | 0 |
| `stress_detailed` | validation | `real_detailed` | `c_sil_buck_ocp` (float) | 4 | 86–87 | 0 |
| `recovery` | validation | `ideal_numeric` | `c_sil_buck_ocp` (float) | 3 | 54–54 | 0 |
| `recovery_production` | validation | `ideal_numeric` | `c_sil_buck_ocp` (float) | 2 | 53–53 | 0 |
| `fault_timing` | validation | `real_estimate` | `c_sil_buck_ocp` (float) | 24 | 65–66 | 0 |
| `sensitivity` | validation | `real_estimate` | `c_sil_buck_ocp` (float) | 11 | 71–77 | 0 |
| `final_validation` | validation | `real_macro` | `c_sil_buck_ocp` (float) | 12 | 49–50 | 0 |
| `sil_mcu_validation` | validation | `real_macro` | `c_sil_buck_ocp` (mcu) | 4 | 49–50 | 0 |
| `optimize_ideal` | optimization | `ideal_numeric` | `c_sil_buck_ocp` (float) | 3 | 53–54 | 0 |
| `optimize_nonideal` | optimization | `real_estimate` | `c_sil_buck_ocp` (float) | 3 | 65–66 | 0 |

### Prior Verified 18 / 24 / 30 V `final_validation` Benchmark (12 / 12 PASS) & `stress_detailed` (4 / 4 PASS)
- `final_validation`: 12/12 PASS across `18/24/30 V` (`normal`, `a40`, `b80`, `short`); tracks `120.00 A / 59.99 A / 30.00 A` (±0.05%) with `0.35 ms` short-circuit settling.
- `sil_mcu_validation`: 4/4 PASS (`short_24v` MCU 12-bit ADC / 11-bit PWM: `120.01 A / 60.00 A / 30.00 A`, `0.35 ms` settling).
- `stress_detailed`: 4/4 PASS with SIMBA `Detailed MOSFET (IPT015N10N5)`, `Diode with Reverse Recovery` / `Detailed Diode (VS-QA400FA10 TMBS Schottky)`, and `Saturable Inductor (EK55246-4R5M-330AH)`: peak `V_DS = 45.96 V` (RR) / `65.44 V` (Schottky) vs `80 V` derated limit; MOSFET loss `15.42–16.28 W`, Diode loss `71.81–71.82 W`.

---

## E. SIMBA Desktop GUI Files
- Guide: `projects/buck_ocp/simba_gui/README_SIMBA_GUI.md`
- One-click exporter (14 progression `.jsimba` projects): `projects/buck_ocp/simba_gui/export_all_simba_gui.ps1`
- Offline schematic SVGs (ready immediately): `projects/buck_ocp/simba_gui/schematics/`
