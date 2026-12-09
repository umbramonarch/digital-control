# TI LM51770 4-Switch Buck-Boost (`lm51770_4sbb`) — Calculations, BOM Selection & SIMBA Verification

> **Printable Edition:** Open `lm51770_calculations_bom_and_sim_verification.html` in any browser and press `Ctrl+P` (A4, *Background graphics* ON) for the archival-paper engineering report with 8 ruled multi-panel SVG figures.

## 1. Verification Scorecard

| Verification domain | Status | Measured result and evidence |
| --- | --- | --- |
| Datasheet package (SNVSCL2A) | PASS | TI LM51770 Rev A (70 pp., SHA-256 verified): 0 schema issues, 57 structured equations (Eq 1–49 + u1–u8), 203 electrical specs, 39 pins. |
| Sizing calculator (lm51770_ti) | PASS | All 57 equations evaluated deterministically across 14 bidirectional corners (D1–D4 discharge, C1–C10 charge); 0 warnings; E96/E12 BOM matches locked hardware. |
| Direct C-SIL (verify-sil) | PASS | 8/8 checks pass under MinGW GCC -Wall -Wextra -Werror: UVLO/VDET, 16-row R_CFG R2D, SYNC latch, 3-state BB FSM, DTRK 6 µs failover, OVP1/2, DRSS 220/220 slope hits, float32/float64 max COMP delta = 2.86e-8 V. |
| Small-signal control & Middlebrook | PASS | 3/3 corners pass: 30 V Buck PM = 81.6° (5.77 kHz), 24 V 4SBB PM = 72.4° / GM = 17.2 dB (3.94 kHz), 18 V Boost PM = 73.1° / GM = 16.2 dB (4.42 kHz, f_RHPZ = 22.86 kHz). Middlebrook margin = +8.84 dB at 13.67 kHz (≥ 6.0 dB). |
| SIMBA switching ACSweep | PASS | 15 log points (200 Hz–40 kHz) on 30 V → 24 V LC plant match analytical model within RMS 0.51 dB (max 1.89 dB) and RMS 1.37° (max 3.16°). |
| WCA (EVA + 200-trial LHS MC) | PASS | 34/34 EVA corners pass; 100.0% Monte Carlo yield across ±15% L, ±20% C_out, ±1% R, ±15% gm_EA, 4× cold ESR, and 0.65× MLCC DC-bias derating. |
| Thermal, derating & CISPR 25 EMI | PASS | 17/17 derating checks pass: worst-case Q1_HO1 T_j = 113.6 °C at 65 °C ambient (≤ 125 °C derated), V_DS = 33/80 V (41.3%), cold −40 °C ripple = 314.2 mV (≤ 600 mV), conducted EMI margin = +3.08 dB at 832 kHz. |
| SIMBA virtual DVT suites | PASS | 23/23 scenario runs pass across all 5 suites (open_loop 2/2, smoke 1/1, nonideal_smoke 2/2, lm51770_core 4/4, lm51770_full 14/14; 0 IR ERC errors across 71 top-level devices + 32-pin/85-device U_LM51770). |
| SIMBA Desktop GUI assets | GATED | PowerICs_4SBB.jsimbalib (308 KB, 32-pin subcircuit) and 23 vector schematic SVGs exported; design.jsimba export via JsonProjectRepository awaits SIMBA license renewal (errorCode=118 on 2026-12-08) via export_all_simba_gui.ps1. |

## 2. Datasheet Sizing Calculations (TI SNVSCL2A Eq 1–49 & Loop 3/4)

| Design item | Datasheet ref | Formula / basis | Exact calculated | Selected E96/E12 BOM | Delta, WCCA & sim check | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Oscillator R_RT | Eq. 2 / 18 (p.27, 45) | R_RT = (1/f_SW − 25.1 ns) / 33.15 pF | 150.894 kΩ (@ 200.0 kHz) | 150.0 kΩ (E96 1%) | -0.59% → f_SW = 201.19 kHz; EVA [198.0, 202.0] kHz; DRSS ±7.8% [185.5, 216.9] kHz | PASS |
| 4SBB transition band | Min on/off + Eq. u7 (p.10, 23) | M_lo = 1 − t_off,min·f_SW; M_hi = 1/(1 − t_on,min·f_SW) | [0.9287, 1.0641] | t_on,bst=299.2 ns, t_off,bck=354.2 ns | 18 V Boost M=1.333 > M_hi; 24 V BB M=1.000 ∈ band; 30 V Buck M=0.800 < M_lo (DRSS band [0.925, 1.067]) | PASS |
| Main inductor L1 | Eq. 20 / 21 (p.46) | L_BST = V_IN,min²·(V_OUT−V_IN,min)/(0.2·I_OUT·f_SW·V_OUT²) | L_20% = 4.219 µH | 4.7 µH (XAL1510-472MEB, Isat=42 A, Irms=36 A) | +11.4% above 20% target → ΔI_L,D1 = 4.79 A (17.1%), ΔI_L,D4(Buck) = 5.11 A; I_pk,D1 = 30.46 A (72.5% Isat) | PASS |
| Peak current sense R_CS | Eq. 22–24 / u8 (p.46) | I_in,max = V_OUT·I_OUT/(η·V_IN,min); R_CS,max = V_th+(min)/(I_in,max + ΔI_L/2) | I_in,max = 28.07 A → R_CS,max = 1.163 mΩ | 1.0 mΩ ±1% 3 W (WSK25121L000FEA 4-T) | −14.0% below R_CS,max → ±50.0 A peak OCP; EVA [49.50, 50.51] A; P_cont = 0.790 W (26.3%); S12c = 50.13 A | PASS |
| CS diff RC filter | Eq. 16 (p.33) | C_DIFF = t_on,min / (20·(R_DIFF1 + R_DIFF2)) | 238.1 pF (R_DIFF1=R_DIFF2=10 Ω) | 2× 10 Ω (0603), C_DIFF = 220 pF (C0G) | -7.61% → f_c = 36.17 MHz, τ = 4.4 ns << 299 ns t_on,min | PASS |
| Slope comp R_SLOPE | Eq. 12–14 / 25 (p.31, 47) | R_SLOPE = L/(20 pF·R_CS); 100 Hz < R_CS/L < f_SW/(10·V_OUT,max) | R_SLOPE,nom = 235.0 kΩ; R_CS/L = 212.8 Hz | 182 kΩ (E96 1%, 0.78× margin → 1.29× ramp) | −22.6% (stronger ramp); Eq.13 212.8 < 666.7 Hz PASS; Eq.14 PASS; S02 subharmonic = −39.97 dB (< −30 dB) | PASS |
| Avg current sense R_ISNS | Eq. u5 / 17 + D-03 Opt 2 | Native: 50 mV/5 A = 10 mΩ; Opt 2: 2 mΩ + INA240A1 (20 V/V) | Native = 10.0 mΩ (7.88 W @ D1) | 2.0 mΩ ±1% 3 W (WSK25122L000FEA) + INA240A1DR | Saves 6.30 W at D1 (P = 1.58 W vs 7.88 W); V_ISNS,D1 = 56.14 mV << ±300 mV abs max; V_5A,amp = 200 mV | PASS |
| CFG R2D slot (D-08) | Table 8-1 & EC p.11 | Slot #5 EC window [3.7151, 3.9449] kΩ (±3.0%) | 3.830 kΩ typ (Slot #5: DRSS ON, Hiccup OFF, PSM 10%, CL ON) | 3.83 kΩ (E96 ±1%, 0603) | 0.00% delta; ±1% resistor sits with 3× margin inside ±3% slot; Hiccup OFF keeps 5 A CC continuous; C-SIL verified all 16 rows | PASS |
| Output FB divider R_FB | Eq. 19 / u3 (p.45) | V_OUT = V_REF(1.000 V)·(1 + R_FB,top / R_FB,bot) | R_FB,bot = 5.000 kΩ (R_FB,top = 115 kΩ) | R_FB,top = 115 kΩ, R_FB,bot = 4.99 kΩ (E96 1%) | −0.20% on R_FB,bot → V_OUT = 24.046 V (+0.19%); EVA [23.59, 24.51] V ∈ [23, 25] V; S01–S03 = 24.05 V | PASS |
| EN / UVLO divider | Eq. 1 / 30 / u1 (p.24, 48) | V_ON = V_IT+(1+R_T/R_B) + I_UVLO·R_T; V_OFF = V_IT−(1+R_T/R_B) | V_ON = 17.63 V, V_OFF = 16.45 V (ΔV_I = 0.50 V) | R_UVLO,top = 100 kΩ, R_UVLO,bot = 7.87 kΩ (E96 1%) | Starts below 18.0 V V_BAT,min (17.63 V); 1.19 V total hysteresis; SIMBA S12b shuts down at 1.875 ms and restarts cleanly to 24.05 V | PASS |
| Soft-start cap C_SS | Eq. 15 / 31 (p.31, 48) | C_SS = I_SS(10 µA) · t_SS(2.0 ms) / V_REF(1.0 V) | 20.0 nF (for t_SS = 2.00 ms) | 22 nF (E12, X7R 0603) | +10.00% → t_SS = 2.20 ms; SIMBA S09 0→23 V in 2.171 ms (< 4.5 ms), overshoot 0.72% | PASS |
| VCC LDO & bootstrap | Sec. 8.3.4 / gate charge | I_VCC = 4·Q_g·f_SW + I_q; P_LDO = (V_BIAS−V_VCC)·I_VCC; ΔV_BST = Q_g/C_BST | I_VCC = 29.97 mA; P_LDO = 0.569 W (@24 V) / 0.749 W (@30 V) | C_VCC = 47 µF (1210), C_BST1/2 = 100 nF (0603) | ΔV_BST = 0.35 V (7% of 5 V); ΔT_JA = +19.1 °C (@24 V) / +25.2 °C (@30 V); U_LM51770 T_j = 82.0 °C @ 65 °C amb | PASS |
| Output & input cap banks | Eq. 26–29 (p.47–48) | I_COUT,RMS = I_OUT·√((V_OUT−V_IN)/V_IN); I_CIN,RMS = I_OUT·√(D(1−D)) | I_COUT,D1 = 11.55 A; ΔV_ESR = 53.3 mV; ΔV_CAP = 37.9 mV; I_CIN,max = 10.0 A | C_OUT = 660 µF (2×270 µF Poly + 5×22 µF + 10×1 µF); C_IN = 220 µF | Cold −40 °C (4× ESR = 8 mΩ, C_eff = 364.6 µF): ΔV_cold = 314.2 mV << 600 mV; S10 droop = 1.03 V (< 1.5 V) | PASS |
| Boost RHPZ & BW bound | Eq. 7–9, 11, 40–44 | f_RHPZ = R_OUT·(1−D_max)²/(2π·L); f_BW,max = min(f_RHPZ/3, (1−D_max)·f_SW/10) | f_RHPZ = 22.86 kHz; f_p1,bst = 401.9 Hz; f_BW,max = 7.62 kHz | Target f_BW = 4.50 kHz (0.59× f_BW,max) | Boost 18 V f_c = 4.42 kHz, PM = 73.1°, GM = 16.2 dB; EVA PM_min = 58.8° (>42°) | PASS |
| COMP resistor R_C1 | Eq. 3 / 46 (p.29, 50) | R_C1 = (2π·f_BW·C_OUT·A_CS·R_CS)/(gm_EA·β·(1−D_max))·√(1+(f_BW/f_RHP)²) | Eq.46 = 9.784 kΩ (Eq.3 = 9.972 kΩ) | 9.76 kΩ (E96 ±1%, 0603) | -0.24% vs Eq.46; GM ≥ 16.2 dB nominal; EVA GM_min = 8.82 dB (>8 dB) | PASS |
| COMP zero cap C_C1 | Eq. 5 / 10 / 45 / 47 | f_ZC = 1.5·f_p1,bst = 602.9 Hz; C_C1 = 1/(2π·f_ZC·R_C1) | 26.98 nF | 27 nF (E12, 5% 0603) | +0.06% → f_ZC = 604.0 Hz; PM = 72.4° (BB) / 73.1° (Boost) / 81.6° (Buck) | PASS |
| COMP HF pole cap C_C2 | Eq. 6 / 48 (p.29, 50) | f_pc2 = 10·f_BW = 45.0 kHz; C_C2 = 1/(2π·f_pc2·R_C1) | 361.5 pF | 360 pF (E24, C0G 5% 0603) | -0.41% → f_pc2 = 45.30 kHz; rolls off 200 kHz ripple at COMP | PASS |
| DTRK charge tracking (D-04) | Eq. u4 & Sec. 8.3.9 (p.26) | V_OUT,trk = D_DTRK · V_OUT,nom (500 kHz PWM, 3-cycle 6 µs timeout) | V_OUT,trk = 15.63 V (@ D_DTRK = 0.65) | 500 kHz D=0.65 (charge) / VCC 5 V (discharge) | 15.63 V < 18.0 V V_BUS,min → enables charging down to 18 V mains brownout (S05 PASS); C-SIL dtrk_mean = 0.6489 V & 6 µs failover PASS | PASS |
| Loop 3 CC amp (INA240) | D-03 Opt 2 (Loop3_CC_INA) | I_CHG = V_CC,ref / (G_INA · R_ISNS) = 0.200 V / (20 · 2 mΩ) = 5.00 A | V_CC,ref = 0.200 V (2.5 V · 1 kΩ / 12.5 kΩ) | INA240A1DR + OPA2192A; R_CC=4.75 kΩ, C_CC1=10 nF, C_CC2=2.7 nF, BAT54C | f_z,CC = 3.35 kHz, f_p,CC = 12.4 kHz; SIMBA S04/S05/S06 regulate I_BAT = −5.002 / −4.998 / −4.999 A (error < 0.05%) | PASS |
| Loop 4 Float / Boost CV | D-07 (Loop4_CV_Amp.zen) | V_BAT,reg = 1.000 V·(1 + R_CV,top / R_CV,bot); REF3425 2.5 V → 15k/10k = 1.000 V | Float = 27.60 V; Boost = 28.80 V | Float: 107 kΩ / 4.02 kΩ; Boost SIMBA: 115 kΩ / 4.12 kΩ (HW BSS138 trim 90.9 kΩ // 4.02 kΩ → 28.79 V) | SIMBA Float = 27.617 V (+0.06%), Boost = 28.913 V (+0.39%); S07/S08 overshoot ≤ 0.12 V, taper ≤ 0.16 A | PASS |
| MOSFET conduction & sw loss | Eq. 32–39 (p.48–49) [Eq.33 typo] | Q1 Bst: (I_OUT·V_OUT/V_IN)²·R_DS; Q1 Bck phys: (V_OUT/V_IN)·I_OUT²·R_DS | Q1 Bst=3.06 W, Q1 Bck=1.38 W (TI Eq.33 typo=1.10 W), Q1 Sw=1.45 W, Q4 Sw=1.55 W | 4× Infineon BSC040N08NS5 (80 V, 90 A, 4.0 mΩ max, Q_g=35 nC) | Thermal worst-case Q1 total = 5.59 W → T_j(65 °C) = 113.6 °C (< 125 °C derated); V_DS peak 33/80 V = 41.3% (<< 80% limit) | PASS |

## 3. 14-Corner Bidirectional Operating Matrix

| Corner | Mode | V_BAT (V) | V_BUS (V) | M_IC | IC regime | P_dst (W) | I_L ideal (A) | I_L 95% (A) | D_HO1 / D_LO2 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| D1 | Discharge | 18.0 | 24.0 | 1.333 | BOOST | 480 | +26.67 | +28.07 | 1.000 / 0.250 |
| D2 | Discharge | 24.0 | 24.0 | 1.000 | BUCK_BOOST | 480 | +21.53 | +22.67 | 0.929 / 0.071 |
| D3 | Discharge | 27.6 | 24.0 | 0.870 | BUCK | 480 | +20.00 | +20.00 | 0.870 / 0.000 |
| D4 | Discharge | 30.0 | 24.0 | 0.800 | BUCK | 480 | +20.00 | +20.00 | 0.800 / 0.000 |
| C1 | Charge | 28.8 | 18.0 | 0.625 | BUCK | 144 | -8.00 | -8.42 | 0.625 / 0.000 |
| C2 | Charge | 27.6 | 18.0 | 0.652 | BUCK | 138 | -7.67 | -8.07 | 0.652 / 0.000 |
| C3 | Charge | 18.0 | 18.0 | 1.000 | BUCK_BOOST | 90 | -5.38 | -5.38 | 0.929 / 0.071 |
| C4 | Charge | 18.0 | 24.0 | 1.333 | BOOST | 90 | -5.00 | -5.00 | 1.000 / 0.250 |
| C5 | Charge | 24.0 | 24.0 | 1.000 | BUCK_BOOST | 120 | -5.38 | -5.38 | 0.929 / 0.071 |
| C6 | Charge | 27.6 | 24.0 | 0.870 | BUCK | 138 | -5.75 | -6.05 | 0.870 / 0.000 |
| C7 | Charge | 28.8 | 24.0 | 0.833 | BUCK | 144 | -6.00 | -6.32 | 0.833 / 0.000 |
| C8 | Charge | 18.0 | 30.0 | 1.667 | BOOST | 90 | -5.00 | -5.00 | 1.000 / 0.400 |
| C9 | Charge | 27.6 | 30.0 | 1.087 | BOOST | 138 | -5.00 | -5.00 | 1.000 / 0.080 |
| C10 | Charge | 28.8 | 30.0 | 1.042 | BUCK_BOOST | 144 | -5.38 | -5.38 | 0.929 / 0.108 |

## 4. Custom 32-Pin C99 IC Model, C-SIL & Boundaries

| C-SIL check ID | Status | Measured behavior and datasheet evidence |
| --- | --- | --- |
| uvlo_vdet_shutdown | PASS | off=True,standby=True,active=True,uvlo_td=True,vdet_td=True |
| cfg_r2d_decode | PASS | rows_16=True,bad=[],r_cfg_3830=#5,row4_drss_off=True |
| sync_polarity_latch | PASS | neg_latch=True(i+=2.00e-06,i-=-2.18e-05),pos_latch=True(i+=2.00e-06,i-=-2.18e-05) |
| three_state_bb_fsm | PASS | boost=[1, 2],to_bb=[3, 3, 2],bb=[2, 1, 3],to_buck=[2, 2, 1],buck=[2, 3],buck_ocp=True,s2_ocp=True |
| dtrk_ss_tracking | PASS | ss_start=True,dtrk_mean=0.6489V(target=0.65V),atrk_min=True,failover=True |
| ovp1_ovp2_nflt | PASS | pg=True,ovp1_td=True,ovp1_sw=True,ovp1_clr=True,ovp2_tristate=True |
| drss_modulation_and_slope | PASS | df=[-7.19%,6.79%](lim=±7.8%),slope_hits=220/220,drss_off_flat=True |
| float32_vs_float64_parity | PASS | regime_match=True,max_comp_delta=0.000000 |

### Honest Analog-vs-Macromodel Boundaries

| Physical domain | Behavioral C99 macromodel fidelity | Required verification / bench action |
| --- | --- | --- |
| Switching-cycle peak current mode | Modeled directly: 3-state FSM (Buck/4SBB/Boost), 3-cycle regime debounce, analytical ramp prediction via next_discontinuity_event(), slope compensation R_SLOPE, ±50 A cycle-by-cycle OCP. | Validated by C-SIL (8/8) + SIMBA S01–S12c (14/14) + ACSweep (0.51 dB RMS). |
| Continuous external analog pin nodes | Modeled directly: COMP Type-II RC, SS/ATRK 10 µA ramp, FB divider, EN/UVLO hysteresis + deglitch, RT/SLOPE/CFG sense bridges, DTRK 500 kHz LPF + 6 µs failover, Loop 3 INA240 CC + Loop 4 CV Schottky OR-ing. | Solved continuously inside SIMBA transient engine with real external RC components. |
| DRSS EMI frequency spreading | Modeled directly: CFG #5 dual-rate triangular + LFSR ±7.8% modulation (185.5–216.9 kHz) with cycle-by-cycle slope-gain tracking. | Verified by C-SIL (220/220 slope hits) and CISPR 25 FFT (+3.08 dB margin). |
| Sub-10 ns Miller ringing & loop ESL | Not modeled in C99 behavioral core: gate drivers use 1 Ω R_drv + scalar gate RC; PCB hot-loop inductance is not extracted into SIMBA. | Verify on hardware bench with spring-ground probing at SW1/SW2 (peak < 64 V). |
| Magnetic core saturation above 42 A | Linear 4.7 µH + 2.5 mΩ DCR used in SIMBA suites; peak current checked analytically (30.5 A D1) and in S12c (50.13 A transient clamp). | Verify soft saturation roll-off on bench during 50 A OCP pulse test. |
| Die thermal coupling & dead-time dispersion | Thermal evaluated via decoupled 4-stage Foster RC network in psim thermal; gate-driver dead-time dispersion idealized in switches. | Verify via bench IR thermography at 20 A continuous and double-pulse dead-time capture. |

## 5. Multi-OP Small-Signal Bode & SIMBA Switching ACSweep

| Operating corner | V_IN → V_OUT (V) | Crossover f_c (kHz) | Phase margin (°) | Gain margin (dB) | Peak sensitivity M_s | Status |
| --- | --- | --- | --- | --- | --- | --- |
| buck_discharge_30v_to_24v | 30 → 24 | 5.77 | 81.6 | ∞ | 1.046 | PASS |
| buck_boost_24v_to_24v | 24 → 24 | 3.94 | 72.4 | 17.22 | 1.231 | PASS |
| boost_discharge_18v_to_24v | 18 → 24 | 4.42 | 73.1 | 16.22 | 1.262 | PASS |

- **Middlebrook input-filter margin:** `+8.84 dB` at `13.67 kHz` (`|Z_out,max| = 0.244 Ω` vs. `|Z_in,min| = 0.675 Ω`, limit `≥ 6.0 dB`).
- **SIMBA switching `ACSweep` vs. analytical 30 V → 24 V LC plant:** 15 log points (`200 Hz–40 kHz`), RMS magnitude delta `0.51 dB` (max `1.89 dB`), RMS phase delta `1.37°` (max `3.16°`).

## 6. Locked BOM Selection & 17-Item Derating Audit

| RefDes | MPN | Vendor | Package | Key ratings | Stress & derating | Selection rationale |
| --- | --- | --- | --- | --- | --- | --- |
| U_LM51770 | LM51770DCPR | Texas Instruments | HTSSOP-38-1EP (WQFN/RTER opt.) | 60 V 4SBB controller, bidirectional, DRSS, DTRK, ±50 mV CS | 33/60 V (55%), P=0.57 W, T_j=82.0 °C | Locked in LM51770_Controller.zen; BIAS=V_BUS minimizes LDO loss. |
| Q1–Q4 (×4) | BSC040N08NS5 | Infineon | PG-TDSON-8 (DFN5×6) | 80 V, 90 A (25 °C) / 63 A (100 °C), 4.0 mΩ max, Q_g=35 nC | V_DS 33/80 V (41.3%), Q1 P=5.59 W, T_j=113.6 °C | 58.7% voltage margin on 30 V bus + ringing; low Q_g keeps I_VCC = 30 mA (NTMFS5C604NL 60 V used in companion SSCB). |
| L1 | XAL1510-472MEB | Coilcraft | 15.2×16.2×10 mm SMD | 4.7 µH ±20%, Isat=42 A, Irms=36 A, DCR_max=2.5 mΩ, SRF=24 MHz | I_pk=30.5/42 A (72.5%), I_rms=28.1/36 A, T=78.9 °C | Composite soft-saturation core; puts Boost RHPZ at 22.9 kHz and D1 ripple at 17.1%. |
| R_CS | WSK25121L000FEA | Vishay Dale | 2512 4-Term Kelvin | 1.0 mΩ ±1%, 3.0 W, ESL ≤ 2 nH, TCR 75 ppm/K | P_cont=0.79/3.0 W (26.3%), T=77.1 °C | 4-terminal Kelvin prevents solder-pad resistance drift on ±50 mV (±50 A) OCP. |
| R_ISNS | WSK25122L000FEA | Vishay Dale | 2512 4-Term Kelvin | 2.0 mΩ ±1%, 3.0 W, ESL ≤ 2 nH, TCR 75 ppm/K | P_D1=1.58/3.0 W (52.5%), T=85.6 °C | D-03 Option 2 cuts D1 shunt dissipation from 7.88 W (native 10 mΩ) to 1.58 W (−6.30 W). |
| U_INA | INA240A1DR | Texas Instruments | SOIC-8 | 20 V/V bidirectional CSA, −4 to +80 V CMVR, PWM rejection | V_CM=18–30/80 V (37.5%), V_out(5A)=200 mV | Amplifies 10 mV at 5 A CC across 2 mΩ R_ISNS cleanly with high CMRR. |
| U_OPAMP | OPA2192IDR | Texas Instruments | SOIC-8 | Dual RRIO op-amp, 10 MHz GBW, 25 µV Vos, 36 V | VCC = 5.0 V rail, Loop 3 CC + Loop 4 CV | Zero-crossover rail-to-rail precision for 0.20 V CC and 1.00 V CV loops. |
| U_VREF | REF3425IDBVR | Texas Instruments | SOT-23-6 | 2.500 V precision reference, ±0.05%, 6 ppm/°C | V_IN = 5.0 V VCC | Provides VCC-independent 0.200 V CC and 1.000 V CV setpoints. |
| D_OVERRIDE | BAT54C-7-F | Diodes Inc. | SOT-23-3 | Dual common-cathode Schottky, 30 V, 200 mA, V_f≈0.3 V | Pull-up OR-ing onto COMP (0.2–1.8 V) | Allows Loop 3 CC and Loop 4 CV to override COMP during charge without fighting discharge. |
| Q_CV_SEL | BSS138LT1G | onsemi | SOT-23-3 | 50 V, 220 mA logic-level N-MOSFET | Switches R_CV_TRIM (90.9 kΩ) | Selects 27.6 V Float vs 28.8 V Boost charge voltage via MCU GPIO. |
| C_OUT_BULK | EEH-ZC1H271P (×2) | Panasonic | 10×10.5 mm SMD | 2× 270 µF, 50 V hybrid polymer aluminum (540 µF) | 30/50 V (60%), bank I_rms=11.55/18 A, T=75.0 °C | Hybrid polymer limits −40 °C ESR rise; holds S10 mains-drop droop to 1.03 V (< 1.5 V). |
| C_OUT_MLCC | 5×22 µF (1210) + 10×1 µF (0805) | X7R 50 V | 1210 / 0805 | 120 µF ceramic + 540 µF polymer = 660 µF nominal | C_eff=364.7 µF @ −40 °C & DC bias; ΔV_cold=314.2 mV | Absorbs 200 kHz switching di/dt and maintains ESR ≈ 2 mΩ nominal / 8 mΩ at −40 °C. |
| C_IN bank | EEH-ZC1H151P + 3×22 µF + 4×1 µF | Panasonic + X7R 50 V | 10×10.5 / 1210 / 0805 | 1× 150 µF 50 V hybrid polymer + 70 µF MLCC = 220 µF | 30/50 V (60%), I_CIN,RMS = 8.0 A @ D4 / 10.0 A max | Battery-side hot loop; pairs with damped EMI filter (Middlebrook +8.84 dB). |
| J_BAT / J_BUS | MKDS-5-2-9.5-30A | Phoenix Contact | M4 2-pin terminal | 30 A+ screw terminal block | I_max = 28.1 A @ D1 | High-current field connections for Battery and 24 V DC Bus. |

### Component Derating Verification (17 / 17 PASS)

| Component | Stress parameter | Actual | Rated | Utilization | Limit | Margin | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Q1_HO1_HS | Junction Temp (65 °C steady) | 113.60 °C | 150.00 °C | 75.7% | ≤ 83.3% | +7.6% | PASS |
| Q1_HO1_HS | Power Dissipation | 5.59 W | 15.00 W | 37.2% | ≤ 75.0% | +37.8% | PASS |
| Q2_LO1_LS | Junction Temp (65 °C steady) | 88.01 °C | 150.00 °C | 58.7% | ≤ 83.3% | +24.7% | PASS |
| Q2_LO1_LS | Power Dissipation | 2.64 W | 15.00 W | 17.6% | ≤ 75.0% | +57.4% | PASS |
| L1_MAIN | Junction Temp (65 °C steady) | 78.87 °C | 150.00 °C | 52.6% | ≤ 83.3% | +30.8% | PASS |
| L1_MAIN | Power Dissipation | 0.71 W | 8.00 W | 8.9% | ≤ 75.0% | +66.1% | PASS |
| U_LM51770 | Junction Temp (65 °C steady) | 81.99 °C | 150.00 °C | 54.7% | ≤ 83.3% | +28.7% | PASS |
| U_LM51770 | Power Dissipation | 0.57 W | 2.20 W | 25.9% | ≤ 75.0% | +49.1% | PASS |
| R_CS | Junction Temp (65 °C steady) | 77.09 °C | 150.00 °C | 51.4% | ≤ 83.3% | +31.9% | PASS |
| R_CS | Power Dissipation | 0.71 W | 2.00 W | 35.6% | ≤ 75.0% | +39.4% | PASS |
| R_ISNS | Junction Temp (65 °C steady) | 85.62 °C | 150.00 °C | 57.1% | ≤ 83.3% | +26.3% | PASS |
| R_ISNS | Power Dissipation | 1.42 W | 3.00 W | 47.4% | ≤ 75.0% | +27.6% | PASS |
| C_OUT_BANK | Junction Temp (65 °C steady) | 75.00 °C | 150.00 °C | 50.0% | ≤ 83.3% | +33.3% | PASS |
| C_OUT_BANK | Power Dissipation | 0.50 W | 2.50 W | 20.0% | ≤ 75.0% | +55.0% | PASS |
| Q1/Q2/Q3/Q4 | Peak Drain Voltage | 33.00 V | 80.00 V | 41.2% | ≤ 80.0% | +38.8% | PASS |
| L1_MAIN | Inductor RMS Current | 26.67 A | 42.00 A | 63.5% | ≤ 85.0% | +21.5% | PASS |
| C_OUT_BANK | Cold −40 °C Effective Ripple | 0.31 V | 0.60 V | 52.4% | ≤ 100.0% | +47.6% | PASS |

## 7. Complete 5-Suite / 23-Run SIMBA Verification Log

| Suite | Scenario ID | Verdict | Checks | Key measured metrics | Operating condition & test scope |
| --- | --- | --- | --- | --- | --- |
| open_loop | OL01_buck_discharge_30v_to_24v | PASS | 2/2 | vbus_mean=23.91, vbus_ripple=0.125 | Open-loop 30 V → 24 V Buck validation (D = 0.80) |
| open_loop | OL02_boost_discharge_18v_to_24v | PASS | 2/2 | vbus_mean=23.8, vbus_ripple=0.179 | Open-loop 18 V → 24 V Boost validation (D_bst = 0.25) |
| smoke | S01_discharge_d2_bb_24v | PASS | 4/4 | il_mean=21.7, il_ripple=2.284, nflt_min=4.995, regime=2, vbus_mean=24.05, vbus_ripple=0.02593 | 24 V → 24 V 4SBB Crossover, 20 A bus load (Regime 2) |
| nonideal_smoke | NI01_nonideal_bb_24v | PASS | 4/4 | il_mean=21.85, il_ripple=2.416, nflt_min=4.995, regime=2, vbus_mean=24.05, vbus_ripple=0.0263 | Non-ideal parasitics 24 V 4SBB Crossover (R_DS, DCR, ESR) |
| nonideal_smoke | NI02_nonideal_buck_30v | PASS | 4/4 | il_mean=20.04, il_ripple=5.495, nflt_min=4.995, regime=1, vbus_mean=24.05, vbus_ripple=0.01037 | Non-ideal parasitics 30 V → 24 V Buck (Regime 1) |
| lm51770_core | S01_discharge_d2_bb_24v | PASS | 4/4 | il_mean=21.7, il_ripple=2.284, nflt_min=4.995, regime=2, vbus_mean=24.05, vbus_ripple=0.02593 | 24 V → 24 V 4SBB Crossover, 20 A bus load (Regime 2) |
| lm51770_core | S02_discharge_d1_boost_18v | PASS | 6/6 | il_mean=27, il_ripple=5.34, nflt_min=4.995, regime=3, subharmonic_db=-39.97, vbus_mean=24.05, vbus_ripple=0.05222 | 18 V → 24 V Boost discharge, 20 A load + subharmonic FFT |
| lm51770_core | S07_cc_cv_float_27p6v | PASS | 4/4 | cc_ibat=-5.018, ibat_final_abs=0.1274, vbat_final=27.62, vbat_peak=27.73 | 5 A CC → 27.6 V Float CV handover (Loop 3 → Loop 4) |
| lm51770_core | S10_mains_drop_charge_to_discharge | PASS | 5/5 | post_il=21.76, post_vbus=24.05, pre_ibat=-5.002, vbus_min=23.02, vbus_settle=0.0004166 | Seamless failover: 5 A charge → 20 A discharge @ 2 ms |
| lm51770_full | S01_discharge_d2_bb_24v | PASS | 4/4 | il_mean=21.7, il_ripple=2.284, nflt_min=4.995, regime=2, vbus_mean=24.05, vbus_ripple=0.02593 | 24 V → 24 V 4SBB Crossover, 20 A bus load (Regime 2) |
| lm51770_full | S02_discharge_d1_boost_18v | PASS | 6/6 | il_mean=27, il_ripple=5.34, nflt_min=4.995, regime=3, subharmonic_db=-39.97, vbus_mean=24.05, vbus_ripple=0.05222 | 18 V → 24 V Boost discharge, 20 A load + subharmonic FFT |
| lm51770_full | S03_discharge_d4_buck_30v | PASS | 5/5 | il_mean=20.04, il_ripple=5.629, nflt_min=4.995, regime=1, vbus_mean=24.05, vbus_ripple=0.009207 | 30 V → 24 V Buck discharge, 20 A load (Regime 1) |
| lm51770_full | S04_charge_c5_nom_24v | PASS | 2/2 | ibat_mean=-5.002, il_mean=-5.33, nflt_max=0.009979, regime=2 | 24 V bus → 24 V bat, 5 A CC charge (Regime 2) |
| lm51770_full | S05_charge_c2_low_mains_float | PASS | 3/3 | ibat_mean=-4.998, il_mean=-7.677, nflt_max=4.995, regime=1 | 18 V low-mains → 27.6 V bat via DTRK 0.65 (Regime 1) |
| lm51770_full | S06_charge_c8_high_mains_low_bat | PASS | 3/3 | ibat_mean=-4.999, il_mean=-5, nflt_max=0.009979, regime=3 | 30 V bus → 18 V bat, 5 A CC + OVP1 nFLT check (Regime 3) |
| lm51770_full | S07_cc_cv_float_27p6v | PASS | 4/4 | cc_ibat=-5.018, ibat_final_abs=0.1274, vbat_final=27.62, vbat_peak=27.73 | 5 A CC → 27.6 V Float CV handover (Loop 3 → Loop 4) |
| lm51770_full | S08_cc_cv_boost_28p8v | PASS | 4/4 | cc_ibat=-5.023, ibat_final_abs=0.1606, vbat_final=28.91, vbat_peak=29.03 | 5 A CC → 28.8 V Boost CV handover (Loop 3 → Loop 4) |
| lm51770_full | S09_black_start_dead_bus | PASS | 4/4 | nflt_final=4.995, t_rise_23v=0.002171, vbus_final=24.04, vbus_peak=24.22 | Cold 0 V → 24 V soft-start (22 nF) + 5 → 20 A load step |
| lm51770_full | S10_mains_drop_charge_to_discharge | PASS | 5/5 | post_il=21.76, post_vbus=24.05, pre_ibat=-5.002, vbus_min=23.02, vbus_settle=0.0004166 | Seamless failover: 5 A charge → 20 A discharge @ 2 ms |
| lm51770_full | S11_mains_return_discharge_to_charge | PASS | 5/5 | il_max=30.55, il_min=-50.75, post_ibat=-5.006, pre_il=21.76, vbus_max=25.89 | Power reversal: 20 A discharge → 5 A CC charge @ 2 ms |
| lm51770_full | S12a_load_step_d1 | PASS | 4/4 | vbus_final=24.05, vbus_max_release=24.9, vbus_min=23.19, vbus_settle=0.0004191 | 18 V Boost dynamic load step 2 A ↔ 20 A |
| lm51770_full | S12b_uvlo_hysteresis | PASS | 3/3 | fault_peak=32, t_shutdown=0.001875, vbus_final=24.05 | EN/UVLO brownout cutoff (15.5 V) & auto-restart (18.5 V) |
| lm51770_full | S12c_peak_ocp_50a | PASS | 2/2 | fault_peak=48, il_peak=50.13 | 0.4 Ω bus overload — cycle-by-cycle 50 A peak clamp |

## 8. WCA Summary (34 EVA Corners & 200-Trial LHS Monte Carlo)

| WCA metric | Nominal | EVA [min, max] | MC [P05, P95] | Spec limits | Yield | Status |
| --- | --- | --- | --- | --- | --- | --- |
| f_sw_actual_hz | 2e+05 | [1.98e+05, 2.02e+05] | [1.989e+05, 2.011e+05] | [185000.0, 215000.0] | 100.0% | PASS |
| gain_margin_db | 16.23 | [8.817, 40] | [14.19, 40] | [8.0, 80.0] | 100.0% | PASS |
| ocp_pos_typ_a | 50 | [49.5, 50.51] | [49.73, 50.27] | [40.0, 62.0] | 100.0% | PASS |
| phase_margin_deg | 73.07 | [58.75, 82.18] | [70.95, 76.51] | [42.0, 120.0] | 100.0% | PASS |
| t_j_mosfet_max_c | 97.65 | [97.52, 97.79] | [97.58, 97.72] | [-40.0, 125.0] | 100.0% | PASS |
| v_out_actual_v | 24.05 | [23.59, 24.51] | [23.88, 24.22] | [23.0, 25.0] | 100.0% | PASS |
| vout_ripple_cold_v | 0.1915 | [0.165, 0.265] | [0.177, 0.2245] | [0.0, 0.6] | 100.0% | PASS |

- **CISPR 25 Class 3 conducted EMI FFT (CFG #5 DRSS enabled):** worst margin `+3.08 dB` at `832.3 kHz` (peak `99.7 dBµA` at `207.3 kHz`).
- **SIMBA Desktop GUI assets:** `PowerICs_4SBB.jsimbalib` (308 KB), 23 vector schematic SVGs, `export_all_simba_gui.ps1`, and `README_SIMBA_GUI.md` under `simba_gui/`.
