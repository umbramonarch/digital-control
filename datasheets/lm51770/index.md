# TI LM51770 / LM517701 Verified Datasheet Knowledge Package

- **Part Number**: `LM51770` (also covers `LM517701` variant)
- **Manufacturer**: Texas Instruments
- **TI Literature Number / Revision**: `SNVSCL2A` (Rev. A — Initial Dec 2024, Revised Aug 2025)
- **Pages**: 70 | **Package**: 38-Pin DCP HTSSOP + PowerPAD (`9.7 mm × 4.4 mm`)
- **PDF SHA-256**: `4a7a20fd8c564dc642f00bc4ba4b27f206050c0d83608f43ce626077741917b3`
- **Source URL**: `https://www.ti.com/lit/ds/symlink/lm51770.pdf`
- **Verification**: All 49 numbered equations, 8 unnumbered formulas, 39 pin entries, 203 electrical spec rows, and all key schematics/state diagrams visually verified against rendered PDF pages (`raw/page_renders/`).

## Quick Spec Summary
| Parameter | LM51770 Value | Page |
| --- | --- | --- |
| Recommended `VIN` / `VOUT` | 2.9–78 V (3.5 V standalone) / 3.3–78 V (85 V abs max) | p.1, p.7–8 |
| Switching Frequency `f_SW` | 100 kHz – 1.8 MHz (`RT` or `SYNC` PLL ±45%) | p.8, p.10, p.27 |
| Peak Current Sense (`CSA`–`CSB`) | ±50 mV typ (±42.5..57.5 mV full temp; `LM517701`: ±75 mV), gain `A_CS = 10` | p.11, p.30 |
| Average Current Limiter (`ISNSP`–`ISNSN`) | 50 mV typ (49–51.7 mV @ 25°C, **3% accuracy**), `gm(ILIM) = 200 µS`, `gm(IMON) = 1.0 mS` | p.1, p.11, p.34 |
| Error Amplifier (`FB` / `COMP`) | `VREF = 1.00 V` (±1%), `gm(ea) = 600 µS`, `COMP` clamp `0.240 V` (neg limit) to `1.25 V` (pos limit), midpoint `~0.745 V` | p.11–12, p.31 |
| Internal LDOs (`VMAX` `VIN`/`BIAS`) | `VCC = 5.0 V` (±5%), ≥200 mA, automatic switchover at `6.5 V` | p.9, p.26 |
| Gate Drivers (`HO1/LO1/HO2/LO2`) | 5 V nMOS, 12 ns `t_r/t_f` (3.3 nF), 19–44 ns adaptive dead-time, 100% HS duty, `HO1_LL`/`HO2_LL` external driver logic outputs | p.8, p.12–13, p.39–41 |
| Protections | `EN/UVLO` (1.25/1.20 V, 5 µA hyst), Hiccup OCP (1 ms / 24 ms), `OVP1` (110% FB), `OVP2` (83.5 V `VOUT`), `IVP` (80.5–86 V `VIN`), `BST_UV` (2.8 V), `TSD` (164°C) | p.9–13, p.35–37 |

## Key Bidirectional UPS Findings (Section 9.3.1, p.54–56)
1. **TI's Official Backup Port Orientation**: **`VIN` = Battery (`V_BAT`)**, **`VOUT` = System DC Bus (`V_SYS`)**, **`BIAS` = `V_SYS`**.
2. **Seamless Bidirectional Operation (`MODE = High` fPWM)**: `COMP` smoothly commands positive peak current (`V(COMP) > 0.745 V`, discharge `V_BAT -> V_SYS`) or negative peak current (`V(COMP) < 0.745 V`, charge `V_SYS -> V_BAT`). Internal `FB` loop holds up `V_SYS` automatically the instant mains drops out!
3. **Asymmetric 5 A CC Charge / 20 A Discharge**: Place `R_ISNS` on the `VIN`/`V_BAT` side (`ISNSP` on `V_BAT`, `ISNSN` on converter), enable Current Limit on `CFG`, and strap **`SYNC = LOW` at start-up** to latch **negative** current limit polarity! This limits charging to exact 3% CC (`R_ISNS = 50 mV / 5 A = 10 mΩ`) while leaving forward discharge UNLIMITED by `IMONOUT` (bounded only by `CSA`/`CSB` peak OCP).
4. **External Battery CV Termination**: Because `LM51770` has no internal `VIN` CV loop (`Table 4-1 [p.3]`), add an external linear op-amp + diode pulling **up** on `COMP` (smooth CC→CV taper) or hysteretic comparator pulling `MODE` LOW at battery float/max voltage (`Fig 9-16, 9-17 [p.55–56]`).

## Package Files Map
| File | Contents |
| --- | --- |
| `manifest.json` | Machine-readable metadata, SHA-256, file pointers, and section map |
| `raw/lm51770.pdf` | Exact unmodified official TI `SNVSCL2A` datasheet PDF (70 pages) |
| `raw/pages.jsonl` | Verbatim extracted text + table count for all 70 pages |
| `structured/pins.json` | All 39 pins (1–38 + PowerPAD) with domain, role, io_type, description, page |
| `structured/electrical_specs.json` | 203 visually verified spec rows across 6 categories (Sec 6.1–6.6) |
| `structured/equations.json` | All 49 numbered TI equations + 8 unnumbered design formulas (LaTeX, Python expr, variables, worked examples) |
| `structured/tables.json` | 9 structured tables (Package, Table 4-1, Switching States, Table 8-1 CFG/R2D, Table 9-1..9-3, `t_on,min`/`t_off,min` vs `f_SW`, Rev History) |
| `structured/functional_modes.json` | 8 structured architectural topics (modes, bidirectional 4-loop control, current loops, slope comp, gate drivers, SS/nFLT, protections) |
| `sections/01_overview_and_comparison.md` | Sections 1–4: Overview, Features, Package, Table 4-1 `[p.1–3]` |
| `sections/02_pin_configuration.md` | Section 5: 38-Pin DCP HTSSOP Pinout & Strapping Notes `[p.4–6]` |
| `sections/03_specifications.md` | Sections 6–7: Abs Max, Recommended, Thermal, Full EC Tables, Typical Curves, Measurement `[p.7–19]` |
| `sections/04_detailed_description.md` | Section 8: Architecture, States, PSM/ACM/uSleep, Eq 1–17, CFG Table 8-1, FSMs `[p.20–43]` |
| `sections/05_application_and_implementation.md` | Sections 9.1–9.4: Design Procedure Eq 18–49, Table 9-1..9-3, Bidirectional Backup `[p.44–58]` |
| `sections/06_layout_packaging_and_revisions.md` | Sections 9.5–12: PCB Layout, Support, Revision History, DCP038 Packaging `[p.59–70]` |

## Pinout Summary by Domain
| Domain | Pins |
| --- | --- |
| power_supply | BIAS (1), VIN (3), VCC (31) |
| power_sense | VOUT (20) |
| gate_drive | HO1_LL (8), HO2_LL (9), SW2 (25), HB2 (26), HO2 (27), LO2 (29), LO1 (32), HO1 (34), HB1 (35), SW1 (36) |
| current_loop | SLOPE (14), CSA (37), CSB (38) |
| current_monitor_limit | IMONOUT (6), ISNSN (22), ISNSP (23) |
| voltage_control | DTRK (10), SS/ATRK (16), COMP (18), FB (19) |
| timing_config | SYNC (11), MODE (12), CFG (13), RT (15) |
| enable_protection | EN/UVLO (4), nFLT (7) |
| ground | AGND (17), PGND (30), PowerPAD (PAD) |
| no_connect | NC (2), NC (5), NC (21), NC (24), NC (28), NC (33) |

## Complete Equation Quick-Index (57 Formulas: 49 Numbered + 8 Unnumbered)
| ID | TI Eq # | LHS | Name | Page |
| --- | --- | --- | --- | --- |
| `eq_1` | 1 | `V_VIN_IT_plus_UVLO` | VIN UVLO Rising Turn-On Threshold | p.27 |
| `eq_2` | 2 | `R_RT` | Oscillator Frequency Programming Resistor R(RT) | p.27 |
| `eq_3` | 3 | `R_COMP` | Voltage Loop Compensation Resistor R(COMP) — External Feedback | p.30 |
| `eq_4` | 4 | `R_COMP` | Voltage Loop Compensation Resistor R(COMP) — Internal Feedback | p.30 |
| `eq_5` | 5 | `C_COMP` | Voltage Loop Compensation Zero Capacitor C(COMP) | p.30 |
| `eq_6` | 6 | `C_PCOMP` | Voltage Loop High-Frequency Pole Capacitor C(PCOMP) | p.30 |
| `eq_7` | 7 | `f_RHPZ` | Boost Mode Right-Half-Plane Zero Frequency f_RHPZ | p.31 |
| `eq_8` | 8 | `f_BW_max_rhpz` | Maximum Recommended Loop Bandwidth — RHPZ Limit | p.31 |
| `eq_9` | 9 | `f_BW_max_fsw` | Maximum Recommended Loop Bandwidth — Switching Frequency Limit | p.31 |
| `eq_10` | 10 | `f_CZ` | Compensation Zero Frequency Placement | p.31 |
| `eq_11` | 11 | `f_pole_boost` | Boost Mode Dominating Output Pole Frequency | p.31 |
| `eq_12` | 12 | `R_SLOPE` | Slope Compensation Programming Resistor R(SLOPE) | p.32 |
| `eq_13` | 13 | `R_CS_over_L_max` | Slope Compensation Upper Bound on R(CS)/L Ratio | p.32 |
| `eq_14` | 14 | `R_CS_over_L_in_range` | Slope Compensation Absolute Limits on R(CS)/L Quotient | p.33 |
| `eq_15` | 15 | `C_SS` | Soft-Start Capacitor Selection C_SS | p.33 |
| `eq_16` | 16 | `C_DIFF` | CSA/CSB Differential Current Sense Filter Capacitor C(DIFF) | p.33 |
| `eq_17` | 17 | `V_IMONOUT` | Current Monitor Output Voltage V(IMONOUT) | p.34 |
| `eq_18` | 18 | `R_RT` | Switching Frequency Resistor R(RT) (Design Procedure) | p.45 |
| `eq_19` | 19 | `R_FB_top` | External Feedback Divider Upper Resistor R_FB,top | p.45 |
| `eq_20` | 20 | `L_BOOST` | Boost Mode Target Inductance L_BOOST (20% Ripple) | p.46 |
| `eq_21` | 21 | `I_L_PEAK_PEAK` | Boost Mode Peak-to-Peak Inductor Current Ripple | p.46 |
| `eq_22` | 22 | `I_IN_AVG_MAX` | Maximum Average Input (Inductor) Current at Minimum VIN | p.46 |
| `eq_23` | 23 | `R_CS` | Inductor Peak Current Sense Resistor R_CS | p.46 |
| `eq_24` | 24 | `P_RCS_MAX` | Maximum Power Dissipation in R_CS | p.46 |
| `eq_25` | 25 | `R_SLOPE` | Slope Compensation Resistor R_SLOPE (Design Procedure) | p.47 |
| `eq_26` | 26 | `I_COUT_RMS` | Output Capacitor RMS Ripple Current (Boost Mode) | p.47 |
| `eq_27` | 27 | `dV_RIPPLE_ESR` | Output Capacitor ESR Voltage Ripple (Boost Mode) | p.47 |
| `eq_28` | 28 | `dV_RIPPLE_COUT` | Output Capacitor Capacitive Voltage Ripple (Boost Mode) | p.47 |
| `eq_29` | 29 | `I_CIN_RMS` | Input Capacitor RMS Ripple Current (Buck Mode) | p.47 |
| `eq_30` | 30 | `V_VIN_IT_plus_UVLO` | UVLO Divider Turn-On Threshold (Design Procedure) | p.48 |
| `eq_31` | 31 | `C_SS` | Soft-Start Capacitor Selection C_SS (Design Procedure) | p.48 |
| `eq_32` | 32 | `P_COND_QH1_boost` | Buck High-Side MOSFET QH1 (HO1) Conduction Loss in Boost Mode | p.48 |
| `eq_33` | 33 | `P_COND_QH1_buck` | Buck High-Side MOSFET QH1 (HO1) Conduction Loss in Buck Mode | p.48 |
| `eq_34` | 34 | `P_SW_QH1_buck` | Buck High-Side MOSFET QH1 (HO1) Switching Loss in Buck Mode | p.48 |
| `eq_35` | 35 | `P_COND_QL1_buck` | Buck Low-Side MOSFET QL1 (LO1) Conduction Loss in Buck Mode | p.48 |
| `eq_36` | 36 | `P_COND_QH2_buck` | Boost High-Side MOSFET QH2 (HO2) Conduction Loss in Buck Mode | p.48 |
| `eq_37` | 37 | `P_COND_QL2_boost` | Boost Low-Side MOSFET QL2 (LO2) Conduction Loss in Boost Mode | p.49 |
| `eq_38` | 38 | `P_SW_QL2_boost` | Boost Low-Side MOSFET QL2 (LO2) Switching Loss in Boost Mode | p.49 |
| `eq_39` | 39 | `P_COND_QH2_boost` | Boost High-Side MOSFET QH2 (HO2) Conduction Loss in Boost Mode | p.49 |
| `eq_40` | 40 | `f_p1_boost` | Boost Power Stage Output Pole Frequency f_p1(boost) | p.49 |
| `eq_41` | 41 | `f_z1` | Output Capacitor ESR Zero Frequency f_z1 | p.49 |
| `eq_42` | 42 | `f_RHP` | Boost Power Stage RHP Zero Frequency f_RHP | p.49 |
| `eq_43` | 43 | `f_p1_buck` | Buck Power Stage Output Pole Frequency f_p1(buck) | p.49 |
| `eq_44` | 44 | `f_bw_upper_bound` | Target Loop Crossover Bandwidth f_bw (Worked Example Selection) | p.49 |
| `eq_45` | 45 | `f_ZC` | Compensation Zero Frequency f_ZC (Worked Example Selection) | p.50 |
| `eq_46` | 46 | `R_C1` | Compensation Gain Resistor R_C1 (with RHPZ Attenuation Factor) | p.50 |
| `eq_47` | 47 | `C_C1` | Compensation Zero Capacitor C_C1 | p.50 |
| `eq_48` | 48 | `C_C2` | Compensation High-Frequency Pole Capacitor C_C2 | p.50 |
| `eq_49` | 49 | `I_I` | Average Input Supply Current Estimate | p.58 |
| `eq_u1_uvlo_hyst` | unnum | `dV_UVLO_hyst` | UVLO Hysteresis Voltage (Unnumbered) | p.27,47 |
| `eq_u2_fsw_from_rt` | unnum | `f_sw` | Switching Frequency from RT Resistor (Inverse of Eq 2/18) | p.27,45 |
| `eq_u3_vout_ext_fb` | unnum | `V_VOUT` | Output Voltage from External Feedback Divider (Inverse of Eq 19) | p.29,45 |
| `eq_u4_dtrk_vout` | unnum | `V_OUT_trk` | Digital PWM Tracking Scaled Output Voltage (Unnumbered) | p.32 |
| `eq_u5_risns_ilim` | unnum | `R_ISNS` | Average Current Limit Sense Resistor R_ISNS (Unnumbered) | p.11,34,54 |
| `eq_u6_dmax_boost` | unnum | `D_MAX` | Boost Mode Maximum Duty Cycle D_MAX (Unnumbered) | p.30,49 |
| `eq_u7_bb_transition` | unnum | `VOUT_over_VIN_bb_band` | Buck-Boost Transition Region Voltage Ratio Boundaries (Unnumbered) | p.10,16,17,23 |
| `eq_u8_comp_to_ipeak` | unnum | `I_L_peak_cmd` | COMP Voltage to Bidirectional Peak Inductor Current Transfer (Fig 8-15) | p.11,12,30,31 |
