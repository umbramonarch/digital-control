# TI LM51770 4-Switch Buck-Boost — SIMBA Desktop GUI Guide

This directory holds the SIMBA Desktop GUI assets for `lm51770_4sbb` (480 W bidirectional 24 V / 20 A discharge, 5 A CC / 27.6 V Float / 28.8 V Boost charger).

## Current Status & One-Click `.jsimba` Export (`2026-12-09`)

- **Exported & Verified on Disk (`2026-12-09`):**
  - **All 33 self-contained `design.jsimba` projects** across all 6 suites (`open_loop`, `smoke`, `nonideal_smoke`, `charge_discharge_nonideal`, `lm51770_core`, `lm51770_full`) — freshly exported with textbook 4-Switch Buck-Boost H-bridge orthogonal schematic layout, per-branch local ground symbols, readable `28×46` light-slate `TI LM51770` symbol, and verified via `aesim.simba.JsonProjectRepository`.
  - **`charge_discharge_nonideal/` (10 non-ideal `real_estimate` scenarios):** full Boost/BB/Buck discharging (`CD01..CD03`), nominal/low-mains/high-mains CC charging (`CD04..CD06`), CC→CV float handover (`CD07`), mains drop (`CD08`), mains return (`CD09`), and continuous Charge→Discharge→Charge cycle (`CD10`).
  - `libs/PowerICs_4SBB.jsimbalib` (and `libs/lm51770.jsimbalib`) — genuine SIMBA custom subcircuit library containing the 32-pin `LM51770` symbol, 85 cleanly organized internal devices, and compiled-ready C99 behavioral core (`lm51770_core.c` + `lm51770_core.h`).
  - All 33 vector schematic previews (`<suite>/<scenario>/schematic.svg`).
- **Re-Export Command (after any future edit):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\projects\lm51770_4sbb\simba_gui\export_all_simba_gui.ps1
  ```

## Opening & Running Any Scenario in SIMBA Desktop GUI

1. Launch **SIMBA Desktop**.
2. Click **File -> Open** and select any scenario's `design.jsimba`, for example:
   - **Flagship Non-Ideal Charging, Discharging & Bidirectional Suite (`charge_discharge_nonideal`, `real_estimate` parasitics):**
     - **Full Bidirectional Cycle (Charge -5 A -> Mains Drop 20 A Discharge -> Mains Return -5 A Charge):** `charge_discharge_nonideal\CD10_bidir_full_chg_dis_chg_cycle\design.jsimba`
     - **Mains Drop Seamless Failover (5 A CC Charge -> 20 A Discharge):** `charge_discharge_nonideal\CD08_bidir_mains_drop_chg_to_dis\design.jsimba`
     - **Mains Return Reversal (20 A Discharge -> 5 A CC Charge):** `charge_discharge_nonideal\CD09_bidir_mains_return_dis_to_chg\design.jsimba`
     - **5 A CC -> 27.6 V Float CV Handover (`Loop 3 -> Loop 4`):** `charge_discharge_nonideal\CD07_charge_cc_cv_float_27p6v\design.jsimba`
     - **Nominal / Low-Mains / High-Mains CC Charging:** `charge_discharge_nonideal\CD04_charge_cc_nom_24v\design.jsimba`, `CD05_charge_cc_low_mains_18v\design.jsimba`, `CD06_charge_cc_high_mains_30v\design.jsimba`
     - **18 V Boost / 24 V 4SBB / 30 V Buck Full-Load Discharging:** `charge_discharge_nonideal\CD01_discharge_boost_18v\design.jsimba`, `CD02_discharge_bb_24v\design.jsimba`, `CD03_discharge_buck_30v\design.jsimba`
   - **Ideal DVT & Protection Scenarios (`lm51770_full`):**
     - **18 V Boost Discharge (`D1`, Regime 3):** `lm51770_full\S02_discharge_d1_boost_18v\design.jsimba`
     - **24 V 4SBB Crossover Discharge (`D2`, Regime 2):** `lm51770_full\S01_discharge_d2_bb_24v\design.jsimba`
     - **30 V Buck Discharge (`D4`, Regime 1):** `lm51770_full\S03_discharge_d4_buck_30v\design.jsimba`
     - **5 A CC -> 27.6 V Float / 28.8 V Boost CV Handover:** `lm51770_full\S07_cc_cv_float_27p6v\design.jsimba`, `lm51770_full\S08_cc_cv_boost_28p8v\design.jsimba`
     - **Dead-Bus Cold Black-Start (`C_SS = 22 nF`, 2.2 ms soft-start + 5 A -> 20 A step):** `lm51770_full\S09_black_start_dead_bus\design.jsimba`
     - **18 V Boost Load Step (2 A <-> 20 A):** `lm51770_full\S12a_load_step_d1\design.jsimba`
     - **EN/UVLO Shutdown & Hysteresis Restart:** `lm51770_full\S12b_uvlo_hysteresis\design.jsimba`
     - **50 A Peak Current Limit (`R_CS = 1 mOhm`):** `lm51770_full\S12c_peak_ocp_50a\design.jsimba`
     - **Open-Loop Ideal Validation:** `open_loop\OL01_buck_discharge_30v_to_24v\design.jsimba` and `open_loop\OL02_boost_discharge_18v_to_24v\design.jsimba`
3. Click **Run** (play icon) — solver settings (variable time step, `25 ns` max step, scenario `EndTime`) and all C-Code blocks are already configured inside `design.jsimba`.

## Importing the Custom 32-Pin `LM51770` Library

To inspect or reuse the 32-pin `LM51770` subcircuit in SIMBA's custom library pane:
1. Open the **Library** sidebar in SIMBA Desktop -> **User Libraries** -> **Import Library**.
2. Select `projects\lm51770_4sbb\simba_gui\libs\PowerICs_4SBB.jsimbalib`.
3. Double-click the `LM51770` block on any schematic (or in the library) to view the 32 electrical pins, 14 differential voltage probes, 3 pin-resistor bias/current sense bridges (`RT`, `SLOPE`, `CFG`), `IC_CORE` C99 block (17 inputs, 20 outputs), 4 gate drivers + 2 logic-level mirrors, VCC LDO, bootstrap diodes, open-drain `nFLT`, and 6 internal telemetry scopes.

## Telemetry & Power-Stage Scopes to View

| Scope / Signal | SIMBA Path | Units | Expected Value / Meaning |
| --- | --- | --- | --- |
| `bus_voltage` | `C_OUT - Voltage` | V | `24.05 V` nominal discharge (`V_REF * (1 + 115k/4.99k)`); `CD08/CD10` droop min `22.94 V` |
| `inductor_current` | `L1 - Current` | A | `27.57 A` (`CD01` Boost 18 V), `21.85 A` (`CD02` 4SBB 24 V), `20.04 A` (`CD03` Buck 30 V), clamped `50.13 A` (`S12c`) |
| `battery_current` | `R_ISNS - Current` | A | `-5.00 A` during CC charge (`CD04..CD07`), tapers to `< 0.17 A` in CV (`CD07`) |
| `battery_voltage` | `C_IN - Voltage` | V | `27.62 V` Float (`CD07/S07`) / `28.91 V` Boost (`S08`) |
| `v_comp` / `ic_vcomp_eff` | `C_C2 - Voltage` / `U_LM51770:SC_VCOMP_EFF` | V | Effective clamped `COMP` (`0.2 V` to `1.8 V`; `1.0 V` zero-current midpoint) |
| `ic_regime` | `U_LM51770:SC_REGIME - Value` | enum | `0 = Off`, `1 = Buck`, `2 = Buck-Boost`, `3 = Boost` |
| `ic_state` | `U_LM51770:SC_STATE - Value` | enum | `0 = Tri-state`, `1 = Charge (Q1+Q4)`, `2 = Pass (Q1+Q3)`, `3 = Demag (Q2+Q3)` |
| `ic_fsw_hz` | `U_LM51770:SC_FSW - Value` | Hz | `201.2 kHz` nominal with DRSS triangular+LFSR modulation (`±7.8%`, `185.5–216.9 kHz`) |
| `ic_fault_mask` | `U_LM51770:SC_FAULT - Value` | bitmask | `bit0=UVLO(1)`, `bit1=VDET(2)`, `bit2=OVP1(4)`, `bit3=OVP2(8)`, `bit4=OCP(16)`, `bit5=PG_BAD(32)` |
| `v_nflt` | `SCOPE_nflt - Value` | V | `5.0 V` healthy (`PG OK`), `0.01 V` pulled low during fault/OVP1 |
