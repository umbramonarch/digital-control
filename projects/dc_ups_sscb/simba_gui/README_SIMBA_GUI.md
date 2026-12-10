# `dc_ups_sscb` — SIMBA Desktop GUI Packages & Interactive Verification Guide

**System:** Integrated 3-Port 24 V / 20 A (480 W) Bidirectional DC-UPS (`TI LM51770` 4-Switch Buck-Boost) + Downstream 100 kHz Buck Digital OCP / Solid-State Circuit Breaker (`TM4C123GH6PM` C99 SIL + `TLV3501` 145 A Hardware Blanking) with Live Temperature & Foster RC Junction Thermal Telemetry.

---

## 1. Export & Live Verification Status (`2026-12-09`)

> **Verified Live on `2026-12-09`:** All **8 suites (47/47 scenarios)** — including the flagship single-run **`complete_mission_profile`** (`35/35` checks), 4-corner **`temperature_effects`** (`-40 / +25 / +65 / +85 °C`), 12-scenario **`integrated_p1`** (`12/12 PASS`), and 16-scenario **`dvt`** (`16/16 PASS`) — are live-verified in SIMBA with `0` ERC errors and `9/9` C-SIL PASS (`0.000000` float32 duty delta). All **47 `design.jsimba` project files** plus the 32-pin **`PowerICs_4SBB.jsimbalib`** (`libs/PowerICs_4SBB.jsimbalib` & `libs/lm51770.jsimbalib`) are exported on disk and verified via `aesim.simba.JsonProjectRepository`, alongside compiled `.svg` schematic previews under [`schematics/`](./schematics/).

### Re-Export Command (After Any Future Firmware or Circuit Edit)

Run this single PowerShell command from the monorepo root (`d:\projects\digital-control`):

```powershell
# Export all 8 suites (47 .jsimba + PowerICs_4SBB.jsimbalib + SVG previews) and verify every file loads cleanly:
.\projects\dc_ups_sscb\simba_gui\export_all_simba_gui.ps1

# Or export AND re-execute the live 16-scenario industry DVT suite + refresh the report:
.\projects\dc_ups_sscb\simba_gui\export_all_simba_gui.ps1 -RunDvt
```

Equivalently, export individual suites manually:

```powershell
.\psim export dc_ups_sscb --suite open_loop                --out projects\dc_ups_sscb\simba_gui\open_loop                --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite smoke                    --out projects\dc_ups_sscb\simba_gui\smoke                    --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite nonideal_smoke           --out projects\dc_ups_sscb\simba_gui\nonideal_smoke           --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite dvt                      --out projects\dc_ups_sscb\simba_gui\dvt                      --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite stress_detailed          --out projects\dc_ups_sscb\simba_gui\stress_detailed          --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite complete_mission_profile --out projects\dc_ups_sscb\simba_gui\complete_mission_profile\int_complete_mission_profile_thermal --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite temperature_effects      --out projects\dc_ups_sscb\simba_gui\temperature_effects      --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite integrated_p1            --out projects\dc_ups_sscb\simba_gui\integrated_p1            --lib-out projects\dc_ups_sscb\simba_gui\libs
```

---

## 2. How to Open & Run in SIMBA Desktop GUI

1. Launch **SIMBA Desktop** (`aesim.simba`).
2. Load the custom 32-pin TI LM51770 subcircuit library first (if prompted or to inspect internals):
   - **File -> Open Library** -> `projects\dc_ups_sscb\simba_gui\libs\PowerICs_4SBB.jsimbalib`
3. Open any exported scenario file:
   - **File -> Open Project** -> `projects\dc_ups_sscb\simba_gui\<suite>\<scenario>\design.jsimba`
   - **Recommended starting showcase:** `projects\dc_ups_sscb\simba_gui\complete_mission_profile\int_complete_mission_profile_thermal\design.jsimba`
4. Click **Run** (play icon) in SIMBA Desktop. Both C-Code blocks (`U_LM51770:IC_CORE` and `CTRL_MCU`) compile automatically using MinGW GCC (`%LOCALAPPDATA%\AESIM_SIMBA\GCC_64_Compiler\`).
5. Inspect the pre-wired scopes in the **Results** panel (Section 6).

---

## 3. Suite & Scenario Catalog (8 Suites, 47 Integrated Scenarios)

| Suite | Fidelity Tier | Scenarios | Verified Status | Key Demo Highlights |
|---|---|---:|---|---|
| `open_loop` | Ideal switches, open-loop PWM | 2 | **2/2 PASS** | `ol_boost_pass` (18 V -> 24 V boost pass-through), `ol_buck_chop` (50% Buck OCP chopping) |
| `smoke` | Ideal switches + 32-pin `LM51770` + C99 MCU SIL | 7 | **7/7 PASS** (live) | Passthrough charge (`-5 A`), 18 V Boost / 30 V Buck discharge, Mains & 18 V bolted short (`120 A`), `50 mΩ` battery foldback, compound mains-drop + short |
| `nonideal_smoke` | Real parasitics (`real_estimate`) + 12-bit ADC / 11-bit PWM MCU | 3 | **3/3 PASS** (live) | `ni_cc_to_cv_float` (`27.6 V` handover), `ni_compound_mains_drop_short_mcu` (`VBUS >= 18 V`), `ni_fault_clear_recovery` |
| `stress_detailed` | `2 ns` step, `IPT015N10N5` Datasheet MOSFET + `VS-80CPQ100PBF` Detailed Diode + Saturable `L_out` | 2 | **2/2 PASS** | `sd_bolted_short_18v_bat` (`V_DS <= 80 V`, `V_out >= -1.5 V`, `I_peak <= 155 A`), `sd_class2_overload_24v` (`60 A` Class-2) |
| `dvt` | Real parasitics (`real_estimate`) + quantized MCU SIL (`_STAGE_REAL_MCU`) | 16 | **16/16 PASS** (`82/82` checks) | Complete industry DVT-01..DVT-09: `18/24/30 V` reg + boost FFT (`-38 dB`), cold black-start, 3-regime load steps, mains drop & return (`-5.00 A`), Float/Boost CC-CV, Phase 1->2 (`120->60 A`), UVLO/`nFLT` recovery |
| **`complete_mission_profile`** | Real parasitics + quantized MCU + **live dynamic temperature & Foster RC `T_j(t)`** | 1 | **1/1 PASS** (`35/35` checks, live) | **All-in-One 30 ms Mission Profile:** Normal `24 V/20 A` + `-5 A` charge (`25 °C`) -> live `-40 °C` cold & `+85 °C` hot sweep -> `0.37 Ω` Class-2 overload (`53.6 A` + `SYNC` lock + `T_j` spike) & clean recovery -> `18 V` Battery Mode (`DTRK 1->2`, `+28.2 A`) -> Mains Return (`DTRK 2->1`, `-5.00 A`) |
| **`temperature_effects`** | Static datasheet profiles (`real_cold_minus40c`, `real_estimate`, `real_hot_65c`, `real_hot_85c`) + live `T_j(t)` | 4 | **4/4 PASS** (live) | Side-by-side `-40 °C / +25 °C / +65 °C / +85 °C` comparison under identical mains -> battery -> `50 mΩ` fault -> mains return timeline (quantifies ESR ripple, conduction drop, `V_bat` sag, `V_bus` dip, and `T_j` rise) |
| **`integrated_p1`** | Real parasitics (`real_estimate`) + quantized MCU + diagnostics | 12 | **12/12 PASS** (live) | All 8 Priority 1 coupled 4SBB+SSCB stress scenarios (detailed in Section 5) |

---

## 4. Flagship Showcase & Temperature Comparison Results (Live SIMBA)

### A. All-in-One Mission Profile (`complete_mission_profile/int_complete_mission_profile_thermal`)

| Phase | Timeline | Ambient `T_amb` | Measured Live SIMBA Response |
|---|---|---:|---|
| 1. Normal Mains + Charge | `0.0 – 3.5 ms` | `25 °C` | `V_bus = 23.80 V`, `V_out = 23.74 V`, `V_bus - V_out = 60.3 mV`, `I_bat = -5.00 A`, `DTRK = 1`, `state = 0` |
| 2a. Cold Step | `3.5 – 8.0 ms` | `-40 °C` | `ESR × 4.00`, `R_DS(on) × 0.72`, `R_bat × 3.00`, conduction drop shrinks to `46.8 mV`, `T_j_mos = -39.8 °C` |
| 2b. Hot Step | `8.0 – 13.0 ms` | `+85 °C` | `ESR × 0.80`, `R_DS(on) × 1.404`, conduction drop rises to `77.2 mV` (`+65%` vs cold), `T_j_mos = +85.4 °C` |
| 3. Overload & Recovery | `13.0 – 19.0 ms` | `+85 °C` | `0.37 Ω` fault -> Class-2 `state = 2`, `I_Lout = 53.6 A`, `SYNC = 1`, `T_j_mos_pk = 88.1 °C`, `T_j_diode_pk = 87.5 °C` -> clears to `V_out = 23.72 V`, `SYNC = 0` |
| 4. Battery Backup Mode | `19.0 – 25.0 ms` | `+85 °C` | Mains drop -> `DTRK: 1 -> 2`, `V_bus_min = 23.45 V`, regulates `V_bus = 24.04 V`, `V_out = 23.96 V`, `I_bat = +28.16 A`, `T_j_sbb_pk = 87.7 °C` |
| 5. Return to Mains Mode | `25.0 – 30.0 ms` | `+85 °C` | Mains return -> `DTRK: 2 -> 1`, `V_bus_max = 24.06 V`, settles `V_bus = 23.80 V`, `V_out = 23.72 V`, `I_bat = -5.00 A`, `state = 0` |

### B. Static Temperature-Corner Comparison (`temperature_effects`)

Identical `10 ms` stress profile (mains charge -> battery drop -> `50 mΩ` fault foldback -> mains return) across four datasheet profiles:

| Scenario (`T_amb`) | `V_bus` Ripple (p-p) | `V_bat` Discharge | Conduction Drop (`V_bus - V_out`) | `V_bus` Fault Min | Foldback `I_ref` | Peak `T_j` MOSFET | Peak `T_j` Diode (`ΔT_j`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `temp_minus40c` (`-40 °C`) | **`358.1 mV`** (`4×` ESR) | **`17.569 V`** (`3×` `R_bat`) | `47.5 mV` (lowest `R_DS(on)`) | **`20.93 V`** | `93.79 A` | `-37.5 °C` | `-24.0 °C` (`+16.0 °C`, high `V_f`) |
| `temp_25c` (`+25 °C`) | `234.6 mV` | `17.858 V` | `61.4 mV` | `21.91 V` | `94.49 A` | `+27.9 °C` | `+38.8 °C` (`+13.8 °C`) |
| `temp_65c` (`+65 °C`) | `229.5 mV` | `17.872 V` | `72.7 mV` | `21.92 V` | `94.50 A` | `+68.2 °C` | `+78.0 °C` (`+13.0 °C`) |
| `temp_85c` (`+85 °C`) | `228.4 mV` | `17.879 V` | **`78.3 mV`** (`+65%` vs `-40 °C`) | `21.90 V` | `94.80 A` | **`+88.4 °C`** | **`+97.6 °C`** (`+12.6 °C`) |

---

## 5. Priority 1 Integrated Scenarios (`integrated_p1`, 12/12 PASS)

| # | Scenario ID | Coupled Engineering Focus | Key Verified Live Metrics |
|---:|---|---|---|
| 1 | `int_mains_return_during_short_foldback` | Mains returns mid-short during 18 V battery foldback | `DTRK 2->1`, `I_ref 94.7->120.0 A`, `V_bus 21.95..24.49 V`, `I_L1_post = -5.00 A` |
| 2a | `int_partial_fault_145a_18v_bat` | High-power `0.18 Ω` (`~145 A` Class-1) resistive fault on 18 V battery | `state=1`, `I_ref=56.4 A`, `I_Lout=56.4 A`, `I_pk=145.0 A`, `V_bus_ss=24.05 V` |
| 2b | `int_partial_fault_85a_18v_bat` | High-power `0.37 Ω` (`~85 A` Class-2) resistive fault on 18 V battery | `state=2`, `I_ref=43.0 A`, `I_Lout=42.9 A`, `V_bus_min=19.96 V` |
| 2c | `int_partial_fault_50a_18v_bat` | High-power `0.80 Ω` (`~50 A` Class-3) resistive fault on 18 V battery | `state=3`, `I_c3=29.7 A`, `V_bus_min=22.04 V` |
| 3 | `int_full_3phase_latchoff_load_dump_softstart_18v` | Full `560 ms` P1 (`120 A`) -> P2 (`60 A`) -> P3 (`30 A`) -> Latch-Off (`state=4`) -> Load-Dump -> Soft-Start (`state=6`) -> Normal (`state=0`) | `P1=120.1 A`, `P2=60.0 A`, `P3=30.0 A`, `V_bus_dump=24.08 V`, `V_out_end=23.98 V` |
| 4 | `int_bat_uvlo_during_active_short_and_mains_rescue` | Battery collapses `18 V -> 13 V` (UVLO) mid-short, then Mains returns to rescue | `UVLO=1`, `nFLT=0.01 V` -> Mains rescue `DTRK=1`, `V_bus=23.71 V`, `I_Lout=120.0 A` |
| 5 | `int_charge_near_cv_to_short_to_clear_cv_resume` | Bolted short while battery is near `27.6 V` CV float + clean CV resume | `I_p1=120.0 A`, `V_bat_max=27.64 V`, `I_bat_max=0.78 A` (no backfeed), `V_out=23.80 V` |
| 6 | `int_weak_aged_battery_vbus_droop_foldback_race` | Aged sulfated battery (`20 V`, `50 mΩ`) under `0.15 Ω` fault vs VBUS foldback | `V_bat_min=17.56 V`, `V_bus_min=17.59 V -> 24.05 V` (`0.25 V` pp), `I_ref=61.8 A`, `nFLT=5.00 V` |
| 7 | `int_mains_brownout_sag_iec61000_4_29` | IEC 61000-4-29 stepped mains sags (`70% / 40% / 0%` -> `24 V`) with `19.5/21.0 V` hysteresis | `DTRK=2` on all sags -> `1` on return, `V_bus_min=23.53 V`, `I_bat=-5.00 A`, `state=0` |
| 8a | `int_multi_fault_ladder_50a_85a_145a_short_mains` | 4-step fault endurance ladder (`50 A -> 85 A -> 145 A -> 10 mΩ`) on Mains (`82 ms`) | `31.8 A -> 59.3 A -> 121.5 A -> 120.0 A`, all 4 clean `state=0` resets, `V_bus_min=23.09 V` |
| 8b | `int_multi_fault_ladder_50a_85a_145a_short_bat18v` | 4-step fault endurance ladder (`50 A -> 85 A -> 145 A -> 10 mΩ`) on 18 V Battery (`82 ms`) | `31.9 A -> 46.4 A -> 55.7 A -> 120.1 A`, all 4 clean `state=0` resets, `V_bus_min=18.89 V` |
| 9 | `int_cold_blackstart_capacitive_load` | Cold black-start from `0 V` into `20 A + 4700 µF` capacitive load | `I_L1_max=46.6 A`, `V_bus_max=24.46 V`, settles `V_bus=24.05 V`, `V_out=24.02 V`, `state=0` |

---

## 6. Key Scopes & Signals to Plot in SIMBA Desktop GUI

| Engineering Signal | SIMBA Scope / Device Channel | Expected Nominal / Fault Value |
|---|---|---|
| True Bus Terminal Voltage (`V_BUS_NODE`) | `VBUS_NODE - Voltage` (or `C_OUT - Voltage`) | `24.0 V ± 0.6 V` steady; includes true `C_OUT` ESR ripple |
| True Load Output Voltage (`V_OUT_NODE`) | `VOUT_NODE - Voltage` (or `C_out - Voltage`) | `24.0 V ± 0.8 V` normal; clamped `>= -1.5 V` on bolted short |
| True Battery Terminal Voltage (`V_BAT_NODE`) | `VBAT_NODE - Voltage` | `18–30 V` discharge; `27.6 V` float / `28.8 V` boost charge |
| 4SBB Inductor & Battery Current (`I_L1`, `I_BAT`) | `L1 - Current` / `R_ISNS - Current` | `-5.0 A` CC charge; `+28.2 A` @ 18 V full-load discharge |
| Buck OCP Inductor Current (`I_Lout`) | `L_out - Current` | `20.3 A` normal; `120 A` P1 -> `60 A` P2 -> `30 A` P3; `< 155 A` peak |
| LM51770 Regime & Fault Mask / `nFLT` | `U_LM51770:SC_REGIME`, `SC_FAULT`, `SCOPE_nflt` | Regime: `1`=Buck, `2`=4SBB, `3`=Boost; `nFLT = 5 V` healthy |
| MCU OCP State, `I_ref`, `DTRK`, `SYNC` | `SCOPE_state`, `SCOPE_iref`, `SCOPE_dtrk_sel`, `SCOPE_sync_act` | `state`: `0`=Norm, `1..3`=Class1..3, `4`=Latch, `5`=Rec, `6`=SS |
| Live Ambient Temp & Impedance Scales | `SCOPE_t_amb`, `SCOPE_esr_scale`, `SCOPE_rdson_scale`, `SCOPE_rbat_scale` | `-40..+85 °C`; ESR `0.8..4.0×`, `R_DS(on)` `0.72..1.40×`, `R_bat` `0.85..3.0×` |
| Live Junction Temperatures & Conduction Drop | `SCOPE_tj_mosfet`, `SCOPE_tj_diode`, `SCOPE_tj_sbb`, `SCOPE_drop_v` | Foster RC `T_j(t)` (`°C`) and live `V_bus - V_out` drop (`47–78 mV`) |

---

## 7. Offline Compiled Schematic Previews (`schematics/`)

Open directly in any web browser without SIMBA installed:
- `schematics/complete_mission_profile_int_complete_mission_profile_thermal.svg`
- `schematics/temperature_effects_temp_minus40c.svg`
- `schematics/temperature_effects_temp_85c.svg`
- `schematics/integrated_p1_int_multi_fault_ladder_50a_85a_145a_short_mains.svg`
- `schematics/integrated_p1_int_mains_brownout_sag_iec61000_4_29.svg`
- `schematics/open_loop_ol_boost_pass.svg`
- `schematics/smoke_s1_passthrough_charge.svg`
- `schematics/smoke_s7_compound_mains_drop_short.svg`
- `schematics/nonideal_smoke_ni_compound_mains_drop_short_mcu.svg`
- `schematics/stress_detailed_sd_bolted_short_18v_bat.svg`
