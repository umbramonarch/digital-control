# Buck Digital Overcurrent Protection (`buck_ocp`) — SIMBA Desktop GUI Guide

This directory organizes ready-to-open SIMBA Desktop GUI schematics and project exports across the full **Open-Loop Ideal -> Closed-Loop Digital C99 -> Real Components & Physical Semiconductor Fault** fidelity ladder.

---

## 1. Export & Verification Status (`2026-12-09`)

- **All 14 `buck_ocp` suites (82/82 scenarios)** compile with **0 IR/ERC errors** (`.\psim check`).
- **All 16 SIMBA Desktop GUI `.jsimba` project files** across the 9 progression tiers below (including the flagship complete non-ideal multi-fault `Short / 145 A / 85 A / 50 A + 60 s recovery` simulation) are **exported on disk with textbook left-to-right orthogonal buck schematics and verified via `aesim.simba.JsonProjectRepository`**.
- **Re-Export Command (after any future edit):**

```powershell
powershell -ExecutionPolicy Bypass -File .\projects\buck_ocp\simba_gui\export_all_simba_gui.ps1
```

---

## 2. Fidelity Ladder Progression & `.jsimba` Directory Map

| Step | Folder / Target `.jsimba` | Suite / Scenario | Component Profile | Purpose & Key Physics |
|---|---|---|---|---|
| **1a** | `01_open_loop\pass_through_24v\design.jsimba` | `open_loop` / `pass_through_24v` | `ideal_numeric` | Open-loop `D = 1.0` pass-through at 24 V / 1.18 Ω (`I_L = 20.34 A`, `V_out = 24.00 V`). |
| **1b** | `01_open_loop\half_duty_24v\design.jsimba` | `open_loop` / `half_duty_24v` | `ideal_numeric` | Open-loop 100 kHz buck at `D = 0.50` (`V_out = 12.00 V`, `I_L = 10.17 A`, `ΔI_L = 12.60 A` p-p). |
| **1c** | `01_open_loop\overload_40a_open_loop\design.jsimba` | `open_loop` / `overload_40a_open_loop` | `ideal_numeric` | Unprotected 40 A fault injection at `t = 2 ms` (`I_L` rises to `40.65 A`, `I_fault = 20.33 A`). |
| **2a** | `02_smoke_digital_c99\normal_20a_closed\design.jsimba` | `smoke` / `normal_20a_closed` | `ideal_numeric` | Closed-loop C99 `ocp_control.c` (`CTRL_C`) at 20 A nominal — verifies `state = 0` (never false-trips). |
| **2b** | `02_smoke_digital_c99\short_24v_smoke\design.jsimba` | `smoke` / `short_24v_smoke` | `ideal_numeric` | Closed-loop C99 on `10 mΩ + 1 µH` hard short @ `t = 2 ms` — tracks `120.09 A` Phase-1 -> `60 A` Phase-2, HW clamp `< 240 A`. |
| **3a** | `03_classification_real\overload_40a_class\design.jsimba` | `classification` / `overload_40a_class` | `real_estimate` | Class-3 moderate overload (`1.18 Ω`) with real parasitics/snubbers -> jumps straight to Phase-3 (`30 A`). |
| **3b** | `03_classification_real\overload_80a_class\design.jsimba` | `classification` / `overload_80a_class` | `real_estimate` | Class-2 severe overload (`0.3933 Ω`) -> classifies in `100 µs` and regulates Phase-2 (`60 A`). |
| **3c** | `03_classification_real\short_circuit_class\design.jsimba` | `classification` / `short_circuit_class` | `real_estimate` | Class-1 hard short (`10 mΩ + 1 µH`) -> classifies in `100 µs`, regulates Phase-1 (`120 A`). |
| **4** | `04_final_validation_macro\short_24v\design.jsimba` | `final_validation` / `short_24v` | `real_macro` | Full 0.56 s 3-tier OCP sequence (`120 A` 15 ms -> `60 A` 30 ms -> `30 A` 500 ms -> Latchoff `state=4`). |
| **5** | `05_sil_mcu_quantized\short_24v\design.jsimba` | `sil_mcu_validation` / `short_24v` | `real_macro` (`mcu`) | Exact MCU fixed-resolution tier: 12-bit ADC (`61.05 mA/LSB`, `14.65 mV/LSB`) + 11-bit PWM (`0.0489%/LSB`). |
| **6** | `06_stress_real_estimate\short_30v_stress\design.jsimba` | `stress` / `short_30v_stress` | `real_estimate` | Worst-case 30 V input short-circuit stress audit with cable/ESL/diode inductance & RC snubbers (`dt = 5 ns`). |
| **7a** | `07_stress_detailed_semi\short_30v_stress_detailed\design.jsimba` | `stress_detailed` / `short_30v_stress_detailed` | `real_detailed` | Physical SIMBA `Detailed MOSFET (IPT015N10N5)` + `Diode with Reverse Recovery` + `Saturable Inductor (EK55246)`. |
| **7b** | `07_stress_detailed_semi\short_30v_schottky_detailed\design.jsimba` | `stress_detailed` / `short_30v_schottky_detailed` | `real_detailed` (Schottky) | Physical `IPT015N10N5` + `Detailed Diode (VS-QA400FA10 TMBS Schottky nonlinear C_j)` + `Saturable Inductor`. |
| **8** | `08_recovery\clear_during_off_recovers\design.jsimba` | `recovery` / `clear_during_off_recovers` | `ideal_numeric` | Fault clears during OFF dwell -> automatic 3 ms soft-start ramp (`state=6`) back to normal pass-through (`state=0`). |
| **9a** | `09_complete_nonideal_ocp\multi_fault_active_24v\design.jsimba` | `complete_nonideal_ocp` / `multi_fault_active_24v` | `real_macro` | Complete non-ideal 0.60 s zoom of all 4 fault branches (`Short`, `145 A`, `85 A`, `50 A`) -> 120 / 120 / 60 / 30 A OCP -> Latchoff (`state=4`). |
| **9b** | `09_complete_nonideal_ocp\multi_fault_60s_recovery_24v\design.jsimba` | `complete_nonideal_ocp` / `multi_fault_60s_recovery_24v` | `real_macro` | **Flagship full 60.63 s non-ideal simulation:** Short (`10 mΩ+1 µH`, 5–9 ms) -> 145 A (`0.182 Ω`, 13–18 ms) -> 85 A (`0.358 Ω`, 25–42 ms) -> 50 A (`0.788 Ω`, 80–560 ms) -> **60.0 s Latchoff OFF** (`0.55–60.55 s`) -> 3 ms Soft-Start (`state=6`) -> Normal 24 V / 20.2 A (`state=0`). |

---

## 3. How to Run & Which Scopes to Click in SIMBA Desktop GUI

1. Open SIMBA Desktop -> **File -> Open Project** -> select any `design.jsimba` from the table above.
2. Click the green **Run** button (all solver time steps, end times, initial conditions, and embedded C99 `CTRL_C` firmware code are already configured inside the file).
3. In the **Results / Signal Selector** pane on the right, enable these scopes:

### Core Power-Stage Scopes (All Suites)
- `L_out - Current` (`inductor_current`, A): Watch the 100 kHz triangular current ripple (`12.60 A` p-p in `half_duty_24v`; `145 A` hardware comparator ceiling and `120 -> 60 -> 30 A` stepped foldback in short-circuit runs).
- `C_out - Voltage` (`output_voltage`, V): Output bus voltage (`24.0 V` pass-through, `12.0 V` at 50% duty, collapses toward `~1.2 V` during a `10 mΩ` hard short).

### Digital C99 Controller Scopes (`smoke`, `classification`, `final_validation`, `sil_mcu_validation`, `recovery`)
- `SCOPE_iL - Value` (`measured_current`, A): 100 kHz moving-averaged, 20 kHz ZOH-sampled current entering `ocp_step()`.
- `SCOPE_iref - Value` (`current_reference`, A): Active PI target stepping cleanly `120 A -> 60 A -> 30 A`.
- `SCOPE_state - Value` (`state`): FSM state (`0=Normal`, `1=Classify/P1`, `2=Class2/P2`, `3=Class3/P3`, `4=Latchoff`, `5=RecoveryPending`, `6=SoftStart`).
- `SCOPE_phase - Value` (`phase`): Active OCP wall-clock phase (`0=Inactive`, `1=P1`, `2=P2`, `3=P3`, `4=Complete`).
- `SCOPE_iatt - Value` (`attainable_current`, A): KCL capacitor-compensated prospective fault current (`>=115 A` Class 1, `55-115 A` Class 2, `<55 A` Class 3).
- `SCOPE_duty - Value` (`duty`) and `SCOPE_gate - Value` (`gate`): 20 kHz PI duty command and final 100 kHz PWM gate drive after the 145 A / 135 A hardware hysteresis comparator blanking.

### Semiconductor Stress & Parasitic Ringing Scopes (`stress`, `stress_detailed`)
- `S_main - Voltage` (`switch_voltage`, V) and `S_main - Current` (`switch_current`, A): Inspect real `V_DS` turn-off overshoot (`45.96 V` RR / `65.44 V` Schottky vs `80 V` derated limit, `100 V` rating) and switching edges (`30–35 ns` rise).
- `D_free` cathode voltage / `I_diode_probe - Current`: Freewheeling diode current (`~158–164 A` peak, `-30.5 A` capacitive recovery spike on TMBS Schottky) and negative switch-node ringing (`-14.5 V` to `-33.3 V` vs `-40 V` layout limit).

---

## 4. Pre-Exported Offline Schematics (`schematics/`)

Already available immediately without a SIMBA license:
- `schematics/open_loop_pass_through_24v.svg`
- `schematics/open_loop_half_duty_24v.svg`
- `schematics/open_loop_overload_40a.svg`
- `schematics/smoke_normal_20a_closed.svg`
- `schematics/smoke_short_24v_smoke.svg`
- `schematics/ac_sweep_schematic.svg`
