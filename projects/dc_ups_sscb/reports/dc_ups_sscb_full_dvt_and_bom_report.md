# `dc_ups_sscb` — Integrated DVT, System Calculations & BOM Selection Dossier

**System:** 3-Port 24 V / 20 A (480 W) Bidirectional DC-UPS (`TI LM51770` 200 kHz 4-Switch Buck-Boost) + Downstream 100 kHz Buck Digital OCP / Solid-State Circuit Breaker (`TM4C123GH6PM` 20 kHz C99 SIL + `TLV3501` 145 A Hardware Blanking).

> **Live SIMBA Verification Status (`2026-12-09`):** All **30/30 SIMBA scenarios** (`open_loop` 2/2, `smoke` 7/7, `nonideal_smoke` 3/3, `stress_detailed` 2/2, and the new **16-scenario industry `dvt` suite** — **16/16 PASS, 82/82 checks**) plus the **12-point SIMBA Switching ACSweep** and all non-SIMBA verification gates (`check`, `calculate`, `verify-sil`, `control`, `wca`, `thermal`) are **100% PASS** (`0` ERC/check errors). All **30 `.jsimba` GUI projects** + `PowerICs_4SBB.jsimbalib` are exported and `JsonProjectRepository`-verified under `projects/dc_ups_sscb/simba_gui/`.

---

## 1. Executive Verification Gate Scorecard

| Gate / Stage | Command | Verified Result | Status |
|---|---|---|---|
| Mechanical, Lockfile & Parity | `.\psim check --fix-lock --json` | `0` errors; schema, lockfile SHA-256, layer DAG, parity | **PASS** |
| Datasheet Sizing | `.\psim calculate dc_ups_sscb` | `57/57` structured LM51770 datasheet equations (D1–D4, C1–C8) | **PASS** |
| Host C99 SIL & Float32 Parity | `.\psim verify-sil dc_ups_sscb` | `7/7` PASS (`-Wall -Wextra -Werror`, max duty delta = `0.000000`) | **PASS** |
| Control Bode & Middlebrook | `.\psim control dc_ups_sscb` | 4 loops (PM `46.4°–91.0°`); Middlebrook VBUS `22.33 dB`, J_IN `17.99 dB`, J_BAT `15.14 dB` | **PASS** |
| SIMBA Switching ACSweep | `.\psim ac-sweep dc_ups_sscb --mode both` | `12/12` pts (`200 Hz–20 kHz`): max mag delta `0.414 dB` (<=4 dB), max phase delta `2.72°` (<=20°) | **PASS** |
| WCA (EVA + Monte Carlo) | `.\psim wca dc_ups_sscb --mode analytical` | `48/48` EVA corners PASS; `200`-trial Latin-Hypercube MC yield = `100.0%` | **PASS** |
| Foster RC `Tj(t)` & Derating | `.\psim thermal dc_ups_sscb` | `32/32` IPC-9592B checks PASS; `-40 °C` cold-ESR ripple `0.127 Vpp` (<=0.5 V) | **PASS** |
| SIMBA Switching Suites (4) | `.\psim run dc_ups_sscb --suite ...` | `open_loop` (2/2), `smoke` (7/7), `nonideal_smoke` (3/3), `stress_detailed` (2/2) | **PASS (14/14)** |
| New Industry `dvt` Suite | `.\psim run dc_ups_sscb --suite dvt --no-cache` | `16/16` live SIMBA PASS (`139–143` dev, `110–113` nets, `82/82` checks, `0` ERC errors) | **PASS (16/16)** |

---

## 2. System-Level Integration Calculations

### 2.1 Middlebrook Inter-Stage Stability & `660 µF + 80 mΩ` Bus Damper
- Bulk DC-bus bank: `C_bus = 1740 µF` (`4×330 µF EEH-ZC1H331P` + `19×22 µF MLCC`, nominal ESR `1.5 mΩ`).
- Parallel R-C damper: `2× (330 µF EEH-ZC1H331P + 160 mΩ)` = **`660 µF + 80 mΩ`**, corner frequency $f_d = 1 / (2\pi \cdot 0.08 \cdot 660\times 10^{-6}) = 3.01\text{ kHz}$.
- Worst-case downstream CPL input impedance at `VBUS_min = 18.0 V`, `P = 480 W`: $|Z_{in,\min}| = 18^2 / 480 = 0.675\,\Omega$.
- Peak damped output impedance (`psim control`): $|Z_{out,\max}| = 0.0516\,\Omega$ @ `444.9 Hz` -> **Middlebrook Margin = `+22.33 dB`** (required `>= 10.0 dB`).
- Port EMI Middlebrook margins: **`J_IN = +17.99 dB`** (`13.67 kHz`), **`J_BAT = +15.14 dB`** (`9.44 kHz`).

### 2.2 Battery Power Foldback During Downstream `120 A` OCP Fault at `18 V` Battery
- Available 4SBB power (`I_L,ocp,wca = 42 A`, `η = 0.90`, `k_m = 0.88`, `P_aux = 5 W`): $P_{avail} = 18 \times 42 \times 0.90 \times 0.88 - 5 = 593.75\text{ W}$.
- **Bolted short (`10 mΩ`):** $V_{out,\text{eff}} = 1.2 + 1.6 = 2.8\text{ V} \Rightarrow I_{fold} = 212\text{ A} > 120\text{ A}$ -> delivers full **`120 A` Phase-1** (`s5`: `120.13 A`, `VBUS_min = 23.02 V`; `sd_bolted_short_18v_bat`: `VBUS_min = 23.22 V`, `V_DS,max = 39.23 V`).
- **Partial fault (`50 mΩ`):** $V_{out,\text{eff}} \approx 6.39\text{ V} \Rightarrow I_{fold} \approx 93\text{–}96\text{ A}$ (verified `s6`: `95.79 A`, `VBUS_min = 22.53 V`; `ni_compound_mains_drop_short_mcu`: live mains drop folds `120 A -> 94.40 A` while holding **`VBUS_min = 23.07 V`** — zero UVLO collapse!).

### 2.3 Holdup Energy & Cold-ESR Ripple
- Total `VBUS` capacitance: `2400 µF` (`1740 + 660 µF`). Usable energy from `24 V -> 20 V`: $\Delta E = 0.5 \times 2400\,\mu\text{F} \times (24^2 - 20^2) = 0.2112\text{ J}$ -> **`440 µs` holdup @ `480 W`** (`586×` longer than `LM74700-Q1` `< 0.75 µs` ORing turn-off).
- `-40 °C` cold-ESR (`4× = 6.0 mΩ`) and MLCC bias/temp derated (`1035.3 µF`): **`VBUS_ripple = 0.127 Vpp`** (limit `<= 0.50 Vpp`, `74.7%` margin).

### 2.4 Control Loop Stability Margins (`psim control`)

| Loop | Operating Point | Crossover f_c | Phase Margin | Gain Margin | M_s | Status |
|---|---|---:|---:|---:|---:|---|
| `sbb_buck_discharge_30v_to_24v` | 30 V -> 24 V | 3794.1 Hz | 90.96° | ∞ | 1.050 | PASS |
| `sbb_buck_boost_24v_to_24v` | 24 V -> 24 V | 1736.0 Hz | 86.10° | 24.75 dB | 1.122 | PASS |
| `sbb_boost_discharge_18v_to_24v` | 18 V -> 24 V | 1274.7 Hz | 85.32° | 27.25 dB | 1.091 | PASS |
| `buck_ocp_current_loop_24v_fault` | 24 V -> 0 V | 962.3 Hz | 46.40° | 8.88 dB | 1.714 | PASS |

---

## 3. Complete Integrated System BOM Selection & Derating Summary

| Subsystem | RefDes | Locked MPN | Key Ratings | Verified Peak Stress | Margin | Rationale |
|---|---|---|---|---|---|---|
| Upstream 4SBB Power | `Q1–Q4 (×4)` | **NTMFS5C604NL (onsemi)** | 60 V, 287 A, 1.7 mΩ @ 4.5 V, DFN5x6 | Vds ≤ 33 V (55%), P=2.06 W, Tj=108.0 °C | 25.0% V / 9.7% Tj PASS | Logic-level Vgs=5 V LM51770 drive; ultra-low Rdson prevents thermal runaway in 18 V boost + 545 ms fault |
| Upstream 4SBB Power | `L1 (×1)` | **XAL1510-472MEB (Coilcraft)** | 4.7 µH ±20%, 2.5 mΩ, Isat=42 A, Irms=36 A | Irms=28.51 A (67.9%), Tj=105.9 °C | 17.1% I / 12.4% Tj PASS | Soft-saturation composite core keeps L stable across 18–30 V; 15 mm height compliant |
| Upstream 4SBB Power | `R_CS / R_ISNS` | **WSK2512L1000FEA / L1500FEA (Vishay)** | 1.0 mΩ / 1.5 mΩ, 1%, 3 W, 4-Term Kelvin | P=0.81 W / 1.22 W, Tj=80.4 / 84.8 °C | 47.9% / 34.4% P PASS | True 4-terminal Kelvin pad eliminates trace error & di/dt bounce on CSA/CSB and INA240A1 |
| 4SBB Controller & Loops | `U_LM51770` | **LM51770DCP (TI)** | 60 V 4SBB, HTSSOP-38, R_CFG=511 Ω (R2D #1) | P=0.68 W, Tj=85.3 °C, DRSS ON, Hiccup OFF | 44.1% P / 26.5% Tj PASS | Native bidirectional DTRK, Monitor Mode IMONOUT, dynamic SYNC lock during downstream OCP |
| 4SBB Analog CC/CV | `U_INA / U_CC / U_CV` | **INA240A1DR + 2× OPA2192IDR + 2× BAT54C** | 20 V/V PWM-Rej CSA + RRIO Op-Amp + Schottky | CC=-5.005 A, Float CV=27.61 V, Boost=28.8 V | ±0.1% CC / ±0.05% CV PASS | Zero-windup diode-ORed Loop 3 CC & Loop 4 CV override COMP smoothly without glitches |
| DC Bus & Middlebrook Damper | `C_BUS + C_DAMP/R_DAMP` | **6× EEH-ZC1H331P (330 µF/50 V) + 19× 22 µF MLCC + 2× 160 mΩ** | 1740 µF bulk + 660 µF / 80 mΩ RC Damper | Vbus ≤ 33 V (66%), Ripple(-40°C)=0.127 V, Tj=78.0 °C | 74.7% Ripple / 22.3 dB MB PASS | Hybrid polymer+MLCC meets -40°C cold ESR; 660 µF + 80 mΩ damps VBUS to 51.6 mΩ (22.33 dB Middlebrook) |
| Input ORing & Bat RP | `Q_ORING / Q_BAT_RP + U_ORING / U_BAT_RP` | **2× IPT015N10N5 + LM74700QDBVRQ1 + LM74500QDDFRQ1** | 100 V, 1.5 mΩ TOLL + Ideal Diode / RP Ctrl | P=0.87 W / 1.77 W, Tj=78.1 / 93.9 °C, <0.75 µs off | 69.2% / 63.2% P PASS | Zero-break <0.75 µs mains ORing cutoff + full -30 V/-65 V reverse-polarity protection |
| Port EMI & Surge | `L_CM / L_DM / TVS` | **74483947030/40 (47 µH) + XAL1510-102MEB + 5.0SMDJ30A/33A** | 30 A/40 A CMC + 1 µH DM + 5 kW TVS + 4× 4.7 nF Y | MB J_BAT=15.14 dB, J_IN=17.99 dB | PASS (>10 dB MB) | Damped Pi filters on J_IN/J_BAT attenuate 200 kHz switching harmonics >35 dB for CISPR 25 |
| Downstream Buck OCP | `S_MAIN + U_GATE_DRV` | **IPT015N10N5 (Infineon) + LTC7001EMSE (ADI)** | 100 V, 250 A/1412 A pulse, 1.5 mΩ TOLL + 12 V HS drv | Vds_pk=39.23 V (39.2%), Tj_fault=71.8 °C | 38.0% V / 39.0% Tj PASS | Single TOLL FET handles 145 A peak & 545 ms OCP profile at 71.8 °C peak Tj (68 °C margin) |
| Downstream Buck OCP | `D_FREE + D_CLAMP` | **VS-80CPQ100PBF (TO-247) + V60DM100H (D2PAK)** | 100 V, 80 A/1900 A IFSM Schottky + 60 A Clamp | Tj_fault=110.7 °C (limit 140 °C), Vout_min=-1.01 V | 16.8% Tj / Clamp PASS | Bent-flat TO-247 Schottky absorbs 98 W fault pulse safely; D_CLAMP arrests -V inductive kick |
| Downstream Buck OCP | `L_OCP + R_SHUNT_OCP` | **OCP-4U7-160A-FLAT + WSK2512L5000FEA (0.5 mΩ)** | 4.7 µH 160 A Flat-Wire Sendust + 0.5 mΩ Kelvin | I_pk=146.9 A (91.8% soft-sat), Tj=72.8 / 70.8 °C | 33.7% / 40.7% Tj PASS | Soft-saturating Sendust retains 3.35 µH @ 160 A; 0.5 mΩ shunt feeds INA240A1 + TLV3501 |
| Fast HW Blanking | `U_HW_CMP + U_INA_OCP` | **TLV3501AIDBVR (4.5 ns) + INA240A1DR** | 145 A trip / 135 A release cycle-by-cycle blank | Clamps bolted short peak to 145.1–146.9 A | <155 A Limit PASS | Hardware-only 4.5 ns comparator protects MOSFET & inductor before 20 kHz MCU ISR reacts |
| Digital MCU & Aux | `U_MCU + U_WDT + U_LDO + U_VREF` | **TM4C123GH6PMI7R + TPS3823-33 + 2× LMR51606 + REF3425** | 80 MHz M4F (20 kHz ISR) + WDT + 12V/3.3V + 2.50 V | Float32 parity Δ=0.000000, VBUS floor >=18 V | 7/7 C-SIL PASS | Deterministic C99 OCP FSM + battery power foldback + hardware WDT supervision |

---

## 4. Executed SIMBA Verification Results (14 / 14 PASS)

| Suite | Scenario | Verdict | Key Measured SIMBA Metrics |
|---|---|---|---|
| `open_loop` | `ol_boost_pass` | **PASS** | `vbus_mean=23.806`, `vout_mean=23.789` |
| `open_loop` | `ol_buck_chop` | **PASS** | `il_ocp_mean=10.192`, `vout_mean=11.989` |
| `smoke` | `s1_passthrough_charge` | **PASS** | `dtrk_final=1.000`, `ibat_mean=-5.005`, `sync_final=0.000`, `vbus_mean=23.962`, `vout_mean=23.948` |
| `smoke` | `s2_bat18_boost_discharge` | **PASS** | `dtrk_final=2.000`, `vbus_mean=24.033`, `vout_mean=24.018` |
| `smoke` | `s3_bat30_buck_discharge` | **PASS** | `vbus_mean=24.053`, `vout_mean=24.039` |
| `smoke` | `s4_mains_bolted_short` | **PASS** | `i_p1_mean=120.149`, `i_peak_reg=140.025`, `sync_fault=1.000`, `vbus_min=23.801` |
| `smoke` | `s5_bat18_bolted_short` | **PASS** | `i_p1_mean=120.131`, `iref_p1=120.000`, `vbus_min=23.023` |
| `smoke` | `s6_bat18_50mohm_foldback` | **PASS** | `i_fold_mean=95.790`, `iref_fold=95.793`, `vbus_min=22.535` |
| `smoke` | `s7_compound_mains_drop_short` | **PASS** | `iref_post_drop=95.299`, `iref_pre_drop=120.000`, `vbus_min=23.221` |
| `nonideal_smoke` | `ni_cc_to_cv_float` | **PASS** | `ibat_end=-0.004`, `vbat_end=27.612`, `vbus_mean=23.863` |
| `nonideal_smoke` | `ni_compound_mains_drop_short_mcu` | **PASS** | `i_peak=145.075`, `iref_post_drop=94.399`, `vbus_min=23.073` |
| `nonideal_smoke` | `ni_fault_clear_recovery` | **PASS** | `enable_end=1.000`, `state_end=5.000`, `vout_rec=23.769` |
| `stress_detailed` | `sd_bolted_short_18v_bat` | **PASS** | `i_peak=146.930`, `vbus_min=23.217`, `vds_max=39.230`, `vout_min=-1.006` |
| `stress_detailed` | `sd_class2_overload_24v` | **PASS** | `i_c2_mean=60.607`, `vds_max=35.559`, `vout_min=7.564` |

---

## 5. Executed 16-Scenario Industry `dvt` Suite (`projects/dc_ups_sscb/suites.star` — 16 / 16 PASS, 82 / 82 Checks)

> **DVT Root-Cause Catch Log (`2026-12-09`):** Live execution of the 16-scenario transient DVT matrix caught three real system-integration defects that were fixed at the root-cause firmware/IC level with zero BOM/PCB changes (100% hardware parity preserved; `7/7` C-SIL PASS):
> 1. **Cold black-start inrush (`48.20 A -> 37.93 A`):** Total bus + damper + load capacitance (`2940 µF`) exceeded `L1` `42 A` `I_sat` when `S_MAIN` closed at `V_BUS = 0 V`. Adding `V_BUS` power-good load sequencing (`18.0 V` UVLO shed / `22.0 V` release into built-in 3 ms soft-start) in `dc_ups_sscb_control.c` dropped peak `I_L1` to `37.93 A`.
> 2. **Rated 2 A -> 20 A load-step ringing (`state_max = 0`):** Instantaneous step LC ring briefly reached `30.01–30.23 A` for one `50 µs` ISR tick. Adding 2-sample (`100 µs`) debounce at the `30 A` threshold (`regs->prev_i_a`) while retaining 1-sample (`50 µs`) instant trip at `>= 55 A` eliminated nuisance trips across 18 / 24 / 30 V.
> 3. **LM51770 powered UVLO `nFLT` reporting:** Aligned `nflt_pull_low` in `lm51770_core.c` to TI `SNVSCL2A` Fig. 8-19 so powered UVLO standby asserts `nFLT` low (`0.010 V`) and clears (`4.995 V`) on recovery.

| Scenario ID | Mode / Vbat / End | Netlist & ERC | Checks | Status | Live Measured SIMBA Metrics (`2026-12-09`) |
|---|---|---|---:|---|---|
| `dvt_reg_18v_boost_full` | discharge / 18.0 V / 3.5 ms | 139 dev, 110 nets, **0 ERC** | 6 | **PASS** | `vbus=24.05 V (22.1 mVpp)`, `vout=23.99 V`, `regime=3`, `subharm=-38.00 dB`, `nflt=4.995 V` |
| `dvt_reg_24v_bb_crossover` | discharge / 24.0 V / 3.5 ms | 139 dev, 110 nets, **0 ERC** | 6 | **PASS** | `vbus=24.05 V (21.8 mVpp)`, `vout=23.99 V`, `regime=2`, `il_pp=2.353 A`, `nflt=4.995 V` |
| `dvt_reg_30v_buck_full` | discharge / 30.0 V / 3.5 ms | 139 dev, 110 nets, **0 ERC** | 5 | **PASS** | `vbus=24.05 V (4.5 mVpp)`, `vout=23.98 V`, `regime=1`, `nflt=4.995 V` |
| `dvt_reg_24v_light_load` | discharge / 24.0 V / 3.5 ms | 139 dev, 110 nets, **0 ERC** | 5 | **PASS** | `vbus=24.05 V (7.4 mVpp)`, `vout=24.04 V`, `state=0`, `nflt=4.995 V` |
| `dvt_cold_blackstart_18v` | discharge / 18.0 V / 8.0 ms | 139 dev, 110 nets, **0 ERC** | 5 | **PASS** | `vbus=24.04 V (max 24.28 V)`, `vout=24.01 V`, `il_max=37.93 A (<42 A Isat)`, `nflt=4.995 V` |
| `dvt_loadstep_18v_boost` | discharge / 18.0 V / 6.0 ms | 139 dev, 110 nets, **0 ERC** | 6 | **PASS** | `vbus=23.45–24.65 V (final 24.10 V)`, `vout_min=22.50 V`, `settle=0 ms`, `state_max=0` |
| `dvt_loadstep_24v_bb` | discharge / 24.0 V / 6.0 ms | 139 dev, 110 nets, **0 ERC** | 6 | **PASS** | `vbus=23.56–24.56 V (final 24.09 V)`, `vout_min=22.51 V`, `settle=0 ms`, `state_max=0` |
| `dvt_loadstep_30v_buck` | discharge / 30.0 V / 6.0 ms | 139 dev, 110 nets, **0 ERC** | 6 | **PASS** | `vbus=23.59–24.53 V (final 24.08 V)`, `vout_min=22.50 V`, `settle=0 ms`, `state_max=0` |
| `dvt_mains_drop_return_18v` | bidirectional / 18.0 V / 8.5 ms | 143 dev, 113 nets, **0 ERC** | 8 | **PASS** | `vbus=23.54–24.04 V`, `vout_min=23.27 V`, `vbus_bak=24.01 V`, `ibat_ret=-5.002 A`, `dtrk 2->1` |
| `dvt_cc_to_cv_float_27v6` | charge / 27.55 V / 4.5 ms | 140 dev, 111 nets, **0 ERC** | 4 | **PASS** | `vbus=23.86 V`, `vbat_end=27.62 V (max 27.64 V)`, `ibat_end=-0.0029 A` |
| `dvt_cc_to_cv_boost_28v8` | charge / 28.75 V / 4.5 ms | 140 dev, 111 nets, **0 ERC** | 4 | **PASS** | `vbus=23.86 V`, `vbat_end=28.92 V (max 28.99 V)`, `ibat_end=-0.0090 A` |
| `dvt_ocp_bolted_short_18v_bat` | discharge / 18.0 V / 8.0 ms | 140 dev, 111 nets, **0 ERC** | 4 | **PASS** | `i_p1=120.11 A`, `i_peak=145.10 A`, `vbus_min=22.99 V`, `sync_fault=1` |
| `dvt_ocp_phase1_to_phase2_18v` | discharge / 18.0 V / 20.0 ms | 140 dev, 111 nets, **0 ERC** | 4 | **PASS** | `i_p1=120.03 A`, `i_p2=60.01 A`, `phase_end=2`, `vbus_min=22.99 V` |
| `dvt_ocp_compound_drop_short` | bidirectional / 18.0 V / 10.0 ms | 143 dev, 113 nets, **0 ERC** | 4 | **PASS** | `iref=120.0->94.40 A`, `i_peak=145.08 A`, `vbus_min=23.07 V` |
| `dvt_ocp_class2_and_recovery` | charge / 24.0 V / 15.0 ms | 140 dev, 111 nets, **0 ERC** | 5 | **PASS** | `i_c2=59.36 A`, `vout_rec=23.77 V`, `state_end=5`, `enable_end=1`, `nflt_rec=0.010 V` |
| `dvt_uvlo_nflt_recovery` | discharge / 18.0 V / 8.0 ms | 140 dev, 111 nets, **0 ERC** | 4 | **PASS** | `fault_uvlo=1`, `nflt_uvlo=0.010 V`, `nflt_rec=4.995 V`, `vbus_rec=23.86 V` |

---

## 6. Interactive HTML Dossier & Companion Files
- Printable Offline HTML Dossier (with 10 embedded real-data SVG plots): `projects/dc_ups_sscb/reports/dc_ups_sscb_full_dvt_and_bom_report.html`
- Industry DVT Standards & Physical Bench PyVISA Research (`DVT-01..11`, `LAB-01..08`): `projects/dc_ups_sscb/reports/industry_dvt_test_plan_research.md`
- SIMBA Desktop GUI Export Script & Guide: `projects/dc_ups_sscb/simba_gui/export_all_simba_gui.ps1` and `projects/dc_ups_sscb/simba_gui/README_SIMBA_GUI.md`
