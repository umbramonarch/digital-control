# SIMBA Desktop GUI Quickstart — Tomorrow's Live Demo Guide

**Workspace:** `d:\projects\digital-control` · **Companion Hub:** [`reports/tomorrow_presentation_and_verification_hub.html`](./tomorrow_presentation_and_verification_hub.html) · **Final Deck:** [`reports/presentation_slides_final.html`](./presentation_slides_final.html)

---

## 1. Pre-Demo License Check & One-Click `.jsimba` Export (2 Minutes)

> **Status on 2026-12-08:** All 3 projects compile with **`0` ERC errors** (`psim check` = `ok: true`), **23/23 C-SIL checks PASS**, **42/42 cached SIMBA suites PASS**, and the custom 32-pin **`PowerICs_4SBB.jsimbalib`** (308 KB) + **34 vector schematic `.svg` previews** are already exported offline. However, SIMBA's license check returned `Invalid License (errorCode=118 / LicenseExpired)` on `2026-12-08`, gating new `.jsimba` writes until the license is refreshed.

**Immediately after renewing/activating your SIMBA Desktop license**, run these 3 scripts sequentially from `d:\projects\digital-control` (keep sequential for 16 GB RAM):

```powershell
# 1) Export 14 Buck Digital OCP progression circuits (.jsimba) + validate via JsonProjectRepository
powershell -ExecutionPolicy Bypass -File .\projects\buck_ocp\simba_gui\export_all_simba_gui.ps1

# 2) Export all 23 LM51770 4-Switch Buck-Boost scenarios (.jsimba + PowerICs_4SBB.jsimbalib)
powershell -ExecutionPolicy Bypass -File .\projects\lm51770_4sbb\simba_gui\export_all_simba_gui.ps1

# 3) Export all 30 Integrated UPS + Buck SSCB scenarios (add -RunDvt to also solve the 16-scenario industry DVT suite live)
powershell -ExecutionPolicy Bypass -File .\projects\dc_ups_sscb\simba_gui\export_all_simba_gui.ps1
```

*(If running completely offline without renewing the license first, open any of the **34 pre-exported vector schematics** under `projects/*/simba_gui/` and inspect the interactive SVG waveforms in [`tomorrow_presentation_and_verification_hub.html`](./tomorrow_presentation_and_verification_hub.html).)*

---

## 2. How to Open & Run Any Circuit in SIMBA Desktop GUI

1. Launch **SIMBA Desktop**.
2. *(For `lm51770_4sbb` or `dc_ups_sscb` — optional if inspecting inside the 32-pin IC)*: Open **Library → User Libraries → Import Library** and select **`projects\lm51770_4sbb\simba_gui\libs\PowerICs_4SBB.jsimbalib`** (already exported today!).
3. Click **File → Open Project** and select any `design.jsimba` from the Demo Cheat Sheet below.
4. Click **Run** (green play button). All solver settings (variable time step, `25 ns` / `5–100 ns` max step, `EndTime`), initial conditions, and embedded C99 code blocks (`ocp_control.c` / `lm51770_core.c`) compile automatically via MinGW GCC (`%LOCALAPPDATA%\AESIM_SIMBA\GCC_64_Compiler\`).
5. Toggle the recommended scopes in the right-hand **Results** pane.

---

## 3. Recommended Live Demo Sequence & Scope Cheat Sheet

| Demo Order | Project & Scenario | `design.jsimba` Path (relative to repo root) | Click These Scopes in SIMBA GUI | Expected Verified Result |
|---|---|---|---|---|
| **Demo 1** | `buck_ocp` — Open-Loop 50% Duty Sanity | `projects\buck_ocp\simba_gui\01_open_loop\half_duty_24v\design.jsimba` | `C_out - Voltage`, `L_out - Current` | `V_out = 12.00 V`, `I_L = 10.17 A`, `ΔI_L = 12.60 A p-p` |
| **Demo 2** | `buck_ocp` — Digital C99 Hard Short (`10 mΩ`) | `projects\buck_ocp\simba_gui\02_smoke_digital_c99\short_24v_smoke\design.jsimba` | `L_out - Current`, `SCOPE_iref`, `SCOPE_state` | `145 A` HW clamp, regulates `120.09 A` P1 → `60 A` P2 |
| **Demo 3** | `buck_ocp` — Physical `IPT015N10N5` + `VS-QA400FA10` + Saturable `L` | `projects\buck_ocp\simba_gui\07_stress_detailed_semi\short_30v_schottky_detailed\design.jsimba` | `S_main - Voltage`, `S_main - Current`, `L_out - Current` | `V_DS = 65.44 V` (≤ 80 V derated), `I_pk = 145.5 A` |
| **Demo 4** | `lm51770_4sbb` — 18 V Boost Discharge (`D1`) | `projects\lm51770_4sbb\simba_gui\lm51770_full\S02_discharge_d1_boost_18v\design.jsimba` | `C_OUT - Voltage`, `L1 - Current`, `U_LM51770:SC_REGIME`, `SC_FSW` | `V_BUS = 24.05 V`, `Regime = 3` (Boost), DRSS `±7.8%`, subharm `-39.97 dB` |
| **Demo 5** | `lm51770_4sbb` — 24 V 4SBB Crossover (`D2`) | `projects\lm51770_4sbb\simba_gui\lm51770_full\S01_discharge_d2_bb_24v\design.jsimba` | `C_OUT - Voltage`, `L1 - Current`, `U_LM51770:SC_REGIME`, `SC_STATE` | `V_BUS = 24.05 V` (`25.9 mV` ripple), `Regime = 2` (4SBB) |
| **Demo 6** | `lm51770_4sbb` — 5 A CC → 27.6 V Float CV Handover | `projects\lm51770_4sbb\simba_gui\lm51770_full\S07_cc_cv_float_27p6v\design.jsimba` | `C_IN - Voltage`, `R_ISNS - Current`, `C_C2 - Voltage` | `-5.02 A` CC tapers to `< 0.13 A` at `27.62 V` (zero COMP chatter) |
| **Demo 7** | `lm51770_4sbb` — Mains Drop Seamless Failover | `projects\lm51770_4sbb\simba_gui\lm51770_full\S10_mains_drop_charge_to_discharge\design.jsimba` | `C_OUT - Voltage`, `L1 - Current`, `R_ISNS - Current` | `-5 A` charge → `+21.8 A` discharge, `V_BUS,min = 23.02 V`, `0.42 ms` settle |
| **Demo 8** | `dc_ups_sscb` — Compound Mains Drop + Short (MCU) | `projects\dc_ups_sscb\simba_gui\nonideal_smoke\ni_compound_mains_drop_short_mcu\design.jsimba` | `C_OUT - Voltage`, `L_out - Current`, `SCOPE_iref`, `SCOPE_sync_act` | `120 A → 94.4 A` foldback, **`V_BUS,min = 23.07 V` (no UVLO collapse!)** |
| **Demo 9** | `dc_ups_sscb` — Industry `dvt` Suite (16 Scenarios) | `projects\dc_ups_sscb\simba_gui\dvt\dvt_mains_drop_return_18v\design.jsimba` (plus 15 more) | `C_OUT - Voltage`, `C_out - Voltage`, `R_ISNS - Current`, `SCOPE_dtrk_sel` | Full DVT-01..DVT-09 coverage (`16/16` IR/ERC PASS, `82` checks) |

---

## 4. Quick Telemetry Enum Decoder (For Live SIMBA Scopes)

- **`U_LM51770:SC_REGIME`**: `0 = Off` · `1 = Buck (30 V)` · `2 = 4SBB Transition (24 V)` · `3 = Boost (18 V)`
- **`U_LM51770:SC_STATE`**: `0 = Tri-state` · `1 = Charge (Q1+Q4)` · `2 = Pass (Q1+Q3)` · `3 = Demag (Q2+Q3)`
- **`U_LM51770:SC_FAULT` (bitmask)**: `1 = UVLO` · `2 = VDET` · `4 = OVP1` · `8 = OVP2` · `16 = OCP` · `32 = PG_BAD`
- **`SCOPE_state` (Buck OCP FSM)**: `0 = Normal` · `1 = Class1 (120 A)` · `2 = Class2 (60 A)` · `3 = Class3 (30 A)` · `4 = Latchoff` · `5 = RecoveryPending` · `6 = SoftStart`
- **`SCOPE_dtrk_sel` / `SCOPE_sync_act`**: `dtrk_sel`: `1 = Charge (500 kHz 65%)`, `2 = Discharge (5 V)` · `sync_act`: `0 = DRSS`, `1 = 200 kHz Fault Lock`

**Per-Project Detailed SIMBA Guides:**
- [`projects/buck_ocp/simba_gui/README_SIMBA_GUI.md`](../projects/buck_ocp/simba_gui/README_SIMBA_GUI.md)
- [`projects/lm51770_4sbb/simba_gui/README_SIMBA_GUI.md`](../projects/lm51770_4sbb/simba_gui/README_SIMBA_GUI.md)
- [`projects/dc_ups_sscb/simba_gui/README_SIMBA_GUI.md`](../projects/dc_ups_sscb/simba_gui/README_SIMBA_GUI.md)
