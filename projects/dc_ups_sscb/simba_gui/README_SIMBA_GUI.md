# `dc_ups_sscb` — SIMBA Desktop GUI Packages & Interactive Verification Guide

**System:** Integrated 3-Port 24 V / 20 A (480 W) Bidirectional DC-UPS (`TI LM51770` 4-Switch Buck-Boost) + Downstream 100 kHz Buck Digital OCP / Solid-State Circuit Breaker (`TM4C123GH6PM` C99 SIL + `TLV3501` 145 A Hardware Blanking).

---

## 1. Export & Live DVT Verification Status (`2026-12-09`)

> **Verified Live on `2026-12-09`:** All **5 suites (30/30 scenarios)** — including the **16-scenario industry `dvt` suite (`16/16 PASS`, `82/82` checks)** — passed live in SIMBA with `0` ERC errors and `7/7` C-SIL PASS. All **30 `design.jsimba` project files** plus the 32-pin **`PowerICs_4SBB.jsimbalib`** (`libs/PowerICs_4SBB.jsimbalib` & `libs/lm51770.jsimbalib`) are exported on disk and verified via `aesim.simba.JsonProjectRepository`, alongside compiled `.svg` schematic previews under [`schematics/`](./schematics/).

### Re-Export Command (After Any Future Firmware or Circuit Edit)

Run this single PowerShell command from the monorepo root (`d:\projects\digital-control`):

```powershell
# Export all 5 suites (.jsimba + PowerICs_4SBB.jsimbalib) and verify every file loads cleanly:
.\projects\dc_ups_sscb\simba_gui\export_all_simba_gui.ps1

# Or export AND re-execute the live 16-scenario industry DVT suite + refresh the report:
.\projects\dc_ups_sscb\simba_gui\export_all_simba_gui.ps1 -RunDvt
```

Equivalently, export individual suites manually:

```powershell
.\psim export dc_ups_sscb --suite open_loop       --out projects\dc_ups_sscb\simba_gui\open_loop       --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite smoke           --out projects\dc_ups_sscb\simba_gui\smoke           --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite nonideal_smoke  --out projects\dc_ups_sscb\simba_gui\nonideal_smoke  --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite dvt             --out projects\dc_ups_sscb\simba_gui\dvt             --lib-out projects\dc_ups_sscb\simba_gui\libs
.\psim export dc_ups_sscb --suite stress_detailed --out projects\dc_ups_sscb\simba_gui\stress_detailed --lib-out projects\dc_ups_sscb\simba_gui\libs
```

---

## 2. How to Open & Run in SIMBA Desktop GUI

1. Launch **SIMBA Desktop** (`aesim.simba`).
2. Load the custom 32-pin TI LM51770 subcircuit library first (if prompted or to inspect internals):
   - **File -> Open Library** -> `projects\dc_ups_sscb\simba_gui\libs\PowerICs_4SBB.jsimbalib`
3. Open any exported scenario file:
   - **File -> Open Project** -> `projects\dc_ups_sscb\simba_gui\<suite>\<scenario>\design.jsimba`
4. Click **Run** (play icon) in SIMBA Desktop. Both C-Code blocks (`U_LM51770:IC_CORE` and `CTRL_MCU`) compile automatically using MinGW GCC (`%LOCALAPPDATA%\AESIM_SIMBA\GCC_64_Compiler\`).
5. Inspect the pre-wired scopes in the **Results** panel (table below).

---

## 3. Suite & Scenario Catalog (5 Suites, 30 Integrated Scenarios)

| Suite | Fidelity Tier | Scenarios | Verified Status | Key Demo Highlights |
|---|---|---:|---|---|
| `open_loop` | Ideal switches, open-loop PWM | 2 | **2/2 PASS** (cached) | `ol_boost_pass` (18 V -> 24 V boost pass-through), `ol_buck_chop` (50% Buck OCP chopping) |
| `smoke` | Ideal switches + 32-pin `LM51770` + C99 MCU SIL | 7 | **7/7 PASS** (live `2026-12-09`) | Passthrough charge (`-5 A`), 18 V Boost / 30 V Buck discharge, Mains & 18 V bolted short (`120 A`), `50 mΩ` battery foldback, compound mains-drop + short |
| `nonideal_smoke` | Real parasitics (`real_estimate`) + 12-bit ADC / 11-bit PWM MCU | 3 | **3/3 PASS** (live `2026-12-09`) | `ni_cc_to_cv_float` (`27.6 V` handover), `ni_compound_mains_drop_short_mcu` (`VBUS >= 18 V`), `ni_fault_clear_recovery` |
| `stress_detailed` | `2 ns` step, `IPT015N10N5` Datasheet MOSFET + `VS-80CPQ100PBF` Detailed Diode + Saturable `L_out` | 2 | **2/2 PASS** (verified) | `sd_bolted_short_18v_bat` (`V_DS <= 80 V`, `V_out >= -1.5 V`, `I_peak <= 155 A`), `sd_class2_overload_24v` (`60 A` Class-2) |
| `dvt` | Real parasitics (`real_estimate`) + quantized MCU SIL (`_STAGE_REAL_MCU`) | 16 | **16/16 PASS (live `2026-12-09`, `82/82` checks, `0` ERC)** | Complete industry DVT-01..DVT-09: `18/24/30 V` reg + boost FFT (`-38 dB`), cold black-start (`I_L1 = 37.93 A`), 3-regime load steps, mains drop & return (`-5.00 A`), Float/Boost CC-CV, Phase 1->2 (`120->60 A`), UVLO/`nFLT` recovery |

---

## 4. Key Scopes & Signals to Plot in SIMBA Desktop GUI

| Engineering Signal | SIMBA Scope / Device Channel | Expected Nominal / Fault Value |
|---|---|---|
| Internal 24 V DC Bus (`VBUS`) | `C_OUT - Voltage` | `24.0 V ± 0.6 V` steady; `>= 18.0 V` under compound drop+short |
| Protected Load Output (`VOUT`) | `C_out - Voltage` | `24.0 V ± 0.8 V` normal; clamped `>= -1.5 V` on bolted short |
| 4SBB Inductor Current (`I_L1`) | `L1 - Current` | `+28.2 A` @ 18 V boost, `+20 A` @ 30 V buck, `-5.3 A` charge |
| Battery Terminal Current (`I_BAT`) | `R_ISNS - Current` | `-5.0 A` CC charge; `+28.2 A` @ 18 V full-load discharge |
| Buck OCP Inductor Current (`I_Lout`) | `L_out - Current` | `20.3 A` normal; `120 A` P1 -> `60 A` P2 -> `30 A` P3; `< 155 A` peak |
| LM51770 Operating Regime | `U_LM51770:SC_REGIME - Value` | `1` = Buck, `2` = 4SBB Transition, `3` = Boost |
| LM51770 Fault Mask / `nFLT` | `U_LM51770:SC_FAULT - Value` / `SCOPE_nflt - Value` | `0` / `5.0 V` healthy; UVLO=`1`, OVP1=`4`, OCP=`16` (`nFLT < 1 V`) |
| MCU OCP State & Current Ref | `SCOPE_state - Value` / `SCOPE_iref - Value` | `0`=Normal, `1`=Class1, `2`=Class2, `3`=Class3, `4`=Latch, `5`=RecPending, `6`=SoftStart |
| `DTRK` Mode & Dynamic `SYNC` | `SCOPE_dtrk_sel - Value` / `SCOPE_sync_act - Value` | `dtrk_sel`: `1`=Charge, `2`=Discharge; `sync_act`: `0`=DRSS, `1`=200 kHz Fault Lock |

---

## 5. Offline Compiled Schematic Previews (`schematics/`)

Already available to open directly in any web browser without SIMBA installed:
- `schematics/open_loop_ol_boost_pass.svg`
- `schematics/smoke_s1_passthrough_charge.svg`
- `schematics/smoke_s7_compound_mains_drop_short.svg`
- `schematics/nonideal_smoke_ni_compound_mains_drop_short_mcu.svg`
- `schematics/stress_detailed_sd_bolted_short_18v_bat.svg`
