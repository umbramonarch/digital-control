# TI LM51770 4-Switch Buck-Boost — SIMBA Desktop GUI Guide

This directory holds the SIMBA Desktop GUI assets for `lm51770_4sbb` (480 W bidirectional 24 V / 20 A discharge, 5 A CC / 27.6 V Float / 28.8 V Boost charger).

## Current Status & One-Click `.jsimba` Export

- **Already exported & ready today:**
  - `libs/PowerICs_4SBB.jsimbalib` (308 KB) — genuine SIMBA custom subcircuit library containing the 32-pin `LM51770` symbol, 85 internal devices, and compiled-ready C99 behavioral core (`lm51770_core.c` + `lm51770_core.h`).
  - All 23 vector schematic previews (`<suite>/<scenario>/schematic.svg`) across all 5 suites (`open_loop`, `smoke`, `nonideal_smoke`, `lm51770_core`, `lm51770_full`).
- **Pending SIMBA License Renewal for `.jsimba` project files:**
  - On `2026-12-08`, SIMBA's license check returned `Invalid License (errorCode=118 / LicenseExpired)` when saving via `aesim.simba.JsonProjectRepository`.
  - Immediately after renewing or activating your SIMBA license, run the one-click export script from the repo root:
    ```powershell
    .\projects\lm51770_4sbb\simba_gui\export_all_simba_gui.ps1
    ```
  - This exports every scenario's self-contained `design.jsimba` (with the embedded 32-pin `LM51770` subcircuit + inline design definition and all scopes pre-wired) and automatically validates every file via `aesim.simba.JsonProjectRepository`.

## Opening & Running Any Scenario in SIMBA Desktop GUI

1. Launch **SIMBA Desktop**.
2. Click **File -> Open** and select any scenario's `design.jsimba`, for example:
   - **18 V Boost Discharge (`D1`, 26.7 A ideal / 28.1 A @ 95% eff, Regime 3):** `lm51770_full\S02_discharge_d1_boost_18v\design.jsimba`
   - **24 V 4SBB Crossover Discharge (`D2`, 20 A bus, Regime 2):** `lm51770_full\S01_discharge_d2_bb_24v\design.jsimba` (or `smoke\S01_discharge_d2_bb_24v\design.jsimba`)
   - **30 V Buck Discharge (`D4`, 20 A bus, Regime 1):** `lm51770_full\S03_discharge_d4_buck_30v\design.jsimba`
   - **5 A CC -> 27.6 V Float CV Handover (`Loop 3 -> Loop 4`):** `lm51770_full\S07_cc_cv_float_27p6v\design.jsimba`
   - **5 A CC -> 28.8 V Boost CV Handover:** `lm51770_full\S08_cc_cv_boost_28p8v\design.jsimba`
   - **Dead-Bus Cold Black-Start (`C_SS = 22 nF`, 2.2 ms soft-start + 5 A -> 20 A step):** `lm51770_full\S09_black_start_dead_bus\design.jsimba`
   - **Mains Drop Seamless Failover (Charge -> 20 A Discharge at t = 2 ms):** `lm51770_full\S10_mains_drop_charge_to_discharge\design.jsimba`
   - **Mains Return Reversal (20 A Discharge -> 5 A CC Charge at t = 2 ms):** `lm51770_full\S11_mains_return_discharge_to_charge\design.jsimba`
   - **18 V Boost Load Step (2 A <-> 20 A):** `lm51770_full\S12a_load_step_d1\design.jsimba`
   - **EN/UVLO Shutdown & Hysteresis Restart:** `lm51770_full\S12b_uvlo_hysteresis\design.jsimba`
   - **50 A Peak Current Limit (`R_CS = 1 mOhm`):** `lm51770_full\S12c_peak_ocp_50a\design.jsimba`
   - **Non-Ideal Power Stage (Real `R_DS(on)`, DCR, ESR, gate drive):** `nonideal_smoke\NI01_nonideal_bb_24v\design.jsimba` and `NI02_nonideal_buck_30v\design.jsimba`
   - **Open-Loop Ideal Validation:** `open_loop\OL01_buck_discharge_30v_to_24v\design.jsimba` and `OL02_boost_discharge_18v_to_24v\design.jsimba`
3. Click **Run** (play icon) — solver settings (variable time step, `25 ns` max step, scenario `EndTime`) and all C-Code blocks are already configured inside `design.jsimba`.

## Importing the Custom 32-Pin `LM51770` Library

To inspect or reuse the 32-pin `LM51770` subcircuit in SIMBA's custom library pane:
1. Open the **Library** sidebar in SIMBA Desktop -> **User Libraries** -> **Import Library**.
2. Select `projects\lm51770_4sbb\simba_gui\libs\PowerICs_4SBB.jsimbalib`.
3. Double-click the `LM51770` block on any schematic (or in the library) to view the 32 electrical pins, 14 differential voltage probes, 3 pin-resistor bias/current sense bridges (`RT`, `SLOPE`, `CFG`), `IC_CORE` C99 block (17 inputs, 20 outputs), 4 gate drivers + 2 logic-level mirrors, VCC LDO, bootstrap diodes, open-drain `nFLT`, and 6 internal telemetry scopes.

## Telemetry & Power-Stage Scopes to View

| Scope / Signal | SIMBA Path | Units | Expected Value / Meaning |
| --- | --- | --- | --- |
| `bus_voltage` | `C_OUT - Voltage` | V | `24.05 V` nominal discharge (`V_REF * (1 + 115k/4.99k)`); `S10` droop min `23.02 V` |
| `inductor_current` | `L1 - Current` | A | `27.0 A` (`S02` Boost 18 V), `21.7 A` (`S01` 4SBB 24 V), `20.04 A` (`S03` Buck 30 V), clamped `50.13 A` (`S12c`) |
| `battery_current` | `R_ISNS - Current` | A | `-5.00 A` during CC charge (`S04..S08`), tapers to `< 0.16 A` in CV (`S07/S08`) |
| `battery_voltage` | `C_IN - Voltage` | V | `27.62 V` Float (`S07`) / `28.91 V` Boost (`S08`) |
| `v_comp` / `ic_vcomp_eff` | `C_C2 - Voltage` / `U_LM51770:SC_VCOMP_EFF` | V | Effective clamped `COMP` (`0.2 V` to `1.8 V`; `1.0 V` zero-current midpoint) |
| `ic_regime` | `U_LM51770:SC_REGIME - Value` | enum | `0 = Off`, `1 = Buck`, `2 = Buck-Boost`, `3 = Boost` |
| `ic_state` | `U_LM51770:SC_STATE - Value` | enum | `0 = Tri-state`, `1 = Charge (Q1+Q4)`, `2 = Pass (Q1+Q3)`, `3 = Demag (Q2+Q3)` |
| `ic_fsw_hz` | `U_LM51770:SC_FSW - Value` | Hz | `201.2 kHz` nominal with DRSS triangular+LFSR modulation (`±7.8%`, `185.5–216.9 kHz`) |
| `ic_fault_mask` | `U_LM51770:SC_FAULT - Value` | bitmask | `bit0=UVLO(1)`, `bit1=VDET(2)`, `bit2=OVP1(4)`, `bit3=OVP2(8)`, `bit4=OCP(16)`, `bit5=PG_BAD(32)` |
| `v_nflt` | `SCOPE_nflt - Value` | V | `5.0 V` healthy (`PG OK`), `0.01 V` pulled low during fault/OVP1 |
