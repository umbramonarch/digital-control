# Industry DVT Standards & Verification Test Plan Research: 24 V Bidirectional DC-UPS (LM51770) + Digital Buck SSCB (`dc_ups_sscb`)

**Document Purpose:** Authoritative Design Verification Test (DVT) standards crosswalk, acceptance criteria specification, Virtual SIMBA DVT blueprint (for `projects/dc_ups_sscb/suites.star`), and Physical Lab Bench DVT test plan (PyVISA/SCPI prototype validation).  
**Target System:** `dc_ups_sscb` — Integrated 3-Port 24 V / 20 A (480 W) Bidirectional DC-UPS (`TI LM51770` 4-Switch Buck-Boost) + Downstream 100 kHz Non-Synchronous Buck Solid-State Circuit Breaker (SSCB / Digital C99 OCP on `TM4C123GH6PM`).  
**Baseline Configuration:** [spec.star](file:///d:/projects/digital-control/projects/dc_ups_sscb/spec.star), [suites.star](file:///d:/projects/digital-control/projects/dc_ups_sscb/suites.star), [dc_ups_sscb_control.h](file:///d:/projects/digital-control/projects/dc_ups_sscb/firmware/dc_ups_sscb_control.h), [lm51770_core.h](file:///d:/projects/digital-control/projects/dc_ups_sscb/firmware/lm51770_core.h), and [models/](file:///d:/projects/digital-control/models/README.md).

---

## 1. Integrated System Baseline & Electrical Architecture

### 1.1 System Ratings & Protection Architecture (`spec.star`)

| Subsystem / Parameter | Locked Specification Value | Design / Verification Notes |
|---|---|---|
| **External Ports** | `J_IN` (24 V Mains PSU), `J_BAT` (18–30 V Battery), `J_OUT` (Protected Load) | External UL DC fuses: 30 A (`J_IN`), 45 A (`J_BAT`); TVS `5.0SMDJ30A`/`33A`; Ideal-diode ORing `LM74700-Q1` (`J_IN`) & reverse-polarity `LM74500-Q1` (`J_BAT`) with `IPT015N10N5` |
| **Internal DC Bus (`VBUS`)** | 24.0 V nominal (18.0–30.0 V window), 20 A nominal (480 W) + 5 W Aux reserve | Bulk bank: `1740 µF` (`4×330 µF` EEHZC + `19×22 µF` MLCC, `1.5 mΩ` ESR) + Middlebrook RC damper **`660 µF + 80 mΩ`** |
| **Upstream 4SBB (`LM51770`)** | `f_sw = 200 kHz` (`R_RT = 150 kΩ`), `L1 = 4.7 µH` (`XAL1510-472MEB`, `I_sat = 42 A`, `2.5 mΩ` DCR), `4× NTMFS5C604NL` (60 V, `1.7 mΩ` max @ 4.5 V) | `R_CFG = 511 Ω` (R2D slot #1: Monitor Mode, DRSS ON, Hiccup OFF); `R_CS = 1.0 mΩ` Kelvin; `R_ISNS = 1.5 mΩ` Kelvin + `INA240A1` (`20 V/V`); Dynamic `SYNC` (DRSS normal / 200 kHz fault) |
| **Battery Charge Profile** | `I_chg = 5.0 A` CC (`0.15 V` ref on Loop 3 `CC_OTA`), `V_float = 27.6 V` (`107k/4.02k`), `V_boost = 28.8 V` (`115k/4.12k`) on Loop 4 `CV_OTA` | `DTRK` pin driven at `500 kHz / 65%` PWM in charge (`dtrk_select = 1`) and `5.0 V` (`VCC`) in discharge (`dtrk_select = 2`) |
| **Downstream Buck SSCB / OCP** | `f_sw_buck = 100 kHz`, `f_ctrl = 20 kHz` C99 ISR (`TM4C123GH6PM`, 12-bit ADC / 11-bit PWM), `I_nom = 20 A` (`R_base = 1.18 Ω`), `L_out = 4.7 µH` (`OCP-4U7-160A-FLAT`, `I_sat = 160 A`), `C_out = 540 µF` (`5 mΩ` ESR) | Single `IPT015N10N5` (100 V, `1.5 mΩ`, `LTC7001` 12 V drive) + `VS-80CPQ100PBF` (100 V, 80 A dual Schottky) + `0.5 mΩ` `WSK2512L5000FEA` Kelvin shunt |
| **Hardware Fast Blanking** | `TLV3501` comparator: **145 A trip / 135 A release** | Cycle-by-cycle hardware blanking limits peak surge `< 155 A` before 20 kHz MCU ISR responds |
| **3-Tier Digital OCP Profile** | Trip `30 A` / Release `27 A`; Detection `100 µs`; **Phase 1:** `120 A / 15 ms` -> **Phase 2:** `60 A / 30 ms` -> **Phase 3:** `30 A / 500 ms` -> Latch-off (`545 ms` total thermal pulse) | Fault classification: Class 1 (`≥ 115 A`), Class 2 (`≥ 55 A`), Class 3 (`30–55 A`); Recovery: `1 ms` release debounce -> `5 ms` off -> `3 ms` soft-start |
| **Battery Source-Aware Foldback** | `sbb_inductor_ocp_wca_a = 42 A`, `η = 0.90`, margin `0.88`, `VBUS` droop guard `22.0 V` start -> `18.5 V` floor (`0.35` min scale) | Dynamically folds back downstream OCP reference when mains absent (`V_mains < 12 V`) to keep `VBUS ≥ 18.0 V` and prevent MCU/4SBB UVLO collapse |
| **Ambient & Thermal Envelope** | `-40 °C` to `+85 °C` board rating (`-40 / +25 / +65 °C` WCA/thermal corners); `T_j,max = 175 °C` rated, derated `≤ 125 °C` steady (`≤ 140 °C` SSCB fault peak) | Max height `15 mm`, 4-layer 2 oz Cu PCB (`≤ 150×100 mm`), CISPR 25 Class 3 conducted EMI mask (`150 kHz–30 MHz`) |

### 1.2 Physical Component Model Cards (`models/`)

| Role | MPN | Key Ratings | SIMBA Physical Model | Foster Thermal Network ($R_{th}$ K/W, $C_{th}$ J/K) |
|---|---|---|---|---|
| 4SBB Switches (`Q1–Q4`) | `NTMFS5C604NL` (onsemi) | 60 V, 287 A, `1.7 mΩ` max @ 4.5 V, `Q_g = 41 nC` | `Detailed MOSFET (Datasheet)` / VCS | `R=[0.35, 0.85, 3.8, 15.0]`, `C=[0.8m, 8m, 0.15, 2.5]` |
| ORing, Bat-RP, Buck Main | `IPT015N10N5` (Infineon) | 100 V, 250 A cont / 1412 A pulse, `1.5 mΩ` max | `Detailed MOSFET (Datasheet)` | `R=[0.06, 0.12, 0.22, 0.65, 2.2]`, `C=[0.5m, 3m, 15m, 90m, 0.8]` |
| Buck Freewheel Diode | `VS-80CPQ100PBF` (Vishay) | 100 V, 80 A avg, 1900 A `I_FSM`, `V_F = 0.65 V` @ 40 A | `Detailed Diode` (`Vf_If` + `C_Vr` matrix) | `R=[0.12, 0.33, 1.8, 12.75]`, `C=[2m, 20m, 0.25, 4.2]` |
| 4SBB Main Inductor (`L1`) | `XAL1510-472MEB` (Coilcraft) | `4.7 µH ±20%`, `2.5 mΩ` max, `I_sat = 42 A`, `I_rms = 36 A` | `Inductor` + DCR | `R=[1.5, 6.0, 12.0]`, `C=[0.05, 0.4, 2.5]` |
| Buck OCP Inductor (`L_out`) | `OCP-4U7-160A-FLAT` | `4.7 µH ±15%`, `1.0 mΩ`, `I_rms = 45 A`, soft-sat `160 A` | `Saturable Inductor` (`4.70u @ 20A` -> `3.35u @ 160A`) | `R=[0.8, 3.2, 8.0]`, `C=[0.08, 0.6, 3.5]` |
| Kelvin Current Shunts | `WSK2512` (Vishay Dale) | `1.0 mΩ` (`R_CS`), `1.5 mΩ` (`R_ISNS`), `0.5 mΩ` (`R_SHUNT_OCP`), 1%, 3 W, `≤ 2 nH` ESL | `Resistor` (+ `3 nH` ESL in real/detailed) | `R=[1.5, 6.0]` to `[3.0, 14.0]`, `C=[0.01–0.02, 0.2–0.4]` |

### 1.3 Existing Suite Coverage vs. DVT Gaps (`suites.star`)

Existing `suites.star` contains 4 suites (`open_loop`: 2 scenarios, `smoke`: 7 ideal scenarios, `nonideal_smoke`: 3 real+MCU scenarios, `stress_detailed`: 2 detailed-semiconductor fault scenarios). Key **industry DVT gaps** to close in the new executable `dvt` suite (`_STAGE_REAL_MCU`):
1. **No 24 V Buck-Boost Transition (`ic_regime == 2`) steady-state regulation & ripple check** under real parasitics (`18 V` Boost, `24 V` 4SBB Crossover, `30 V` Buck grid + light-load 10% regulation).
2. **No Cold Black-Start / Soft-Start Inrush & Overshoot** (`cold_start=True`, `initialize_from_operating_point=False`, `VBUS(0)=0 V`) verification.
3. **No Dynamic Load-Step Transient** (`10% -> 90% -> 10%` nominal load step across Boost `18 V`, Crossover `24 V`, and Buck `30 V` operating points) with undershoot/overshoot and `settling_time_s` checks.
4. **No Full Bidirectional Mains Dropout -> Battery Holdup -> Mains Return Reversal** sequence verifying bumpless `0 ms` transfer without OVP surge upon mains restoration.
5. **No Boost-Charge (28.8 V) CC-to-CV Handover** check alongside Float (27.6 V) CC-to-CV handover under active downstream load.
6. **No Subharmonic Oscillation FFT (`subharmonic_ratio_db`)** or explicit steady-state bus/output ripple (`peak_to_peak`) verification in Buck, Buck-Boost, and Boost regimes.
7. **No Multi-Phase OCP Progression & Fault Telemetry (`UVLO` / `nFLT` / `ic_fault_mask`)** verification (e.g., `vbat_pwl_events` dropping below `EN_UVLO` threshold and recovering, plus Phase 1 -> Phase 2 stepping on battery backup).

---

## 2. Authoritative Industry Standards Crosswalk

| Standard / Reference | Governing Scope | Specific Requirements Applied to `dc_ups_sscb` |
|---|---|---|
| **IPC-9592B** (*Power Conversion Devices for Computer & Telecom*) | **§5.1.6–5.1.12** Electrical DVT (DC input, line/load reg, ripple, transient, holdup, OVP/OCP/OTP/SCP, signals); **§5.2** EST (HALT, HTOB, TC, THB, S&V); **§5.3** EMC; **Appendix A** Derating | **Voltage derating:** MOSFET `V_DS ≤ 80%` rated (`≤ 48 V` on 60 V `NTMFS5C604NL`, `≤ 80 V` on 100 V `IPT015N10N5`); MLCC/electrolytic `≤ 80%` (`≤ 40 V` on 50 V caps), polymer `≤ 70–80%`. **Current/Power:** `≤ 80–85%` continuous (`75%` power derating in `spec.star`). **Thermal:** Silicon `T_j ≤ 125 °C` (`≥ 25–50 °C` below `175 °C` abs max), magnetics hotspot `≥ 25 °C` below insulation class (`≤ 125 °C` vs `155 °C`), capacitors `≥ 10–20 °C` below rating (`≤ 105 °C` vs `125 °C`). **No repetitive MOSFET avalanche.** |
| **IEC 62040-5-3** (*DC-Output UPS — Performance & Test Requirements*) & **IEC 62040-3** | Complete DC-UPS system DVT: normal-to-stored-energy transfer, static/dynamic output tolerances, recharge behavior, efficiency, overload/short-circuit coordination | **Transfer time:** `0 ms` bumpless transition on mains loss via active ORing (`LM74700-Q1` cutoff `< 0.75 µs`) + `VBUS` holdup capacitor bank (`2400 µF` total) feeding continuous 4SBB boost. Output must remain inside dynamic tolerance band without load reset during mains loss and mains return. |
| **IEC 61131-2** & **DIN 19240** (*Industrial PLC 24 V DC Power Interface*) | Industrial 24 V DC bus steady-state window, ripple, and voltage drop-out immunity | **Steady-state industrial 24 V bus window:** `20.4 V – 28.8 V` (`-15% / +20%`); tighter power-supply DVT target at `VBUS`/`VOUT`: `24.0 V ± 2.5%` (`±0.6 V`) steady-state, `≥ 18.0 V` absolute floor during severe short-circuit / mains-loss transients so auxiliary `12 V` / `3.3 V` (`LMR51606`) and MCU (`TM4C123`) never brown out. **Ripple:** `≤ 5%` peak-to-peak max per IEC 61131-2 (`1.2 Vpp`), tightened to `≤ 0.5 Vpp` (`~2%`) at `-40 °C` cold ESR and `≤ 0.25 Vpp` (`~1%`) nominal. |
| **IEC 61000-4-29** (*DC Input Power Port Dips, Interruptions & Variations*) | Low-frequency DC mains disturbances (`0.5–50 µs` transition edges) | Mains dips to `70%` (`16.8 V`) and `40%` (`9.6 V`) and `0%` short interruptions (`1 ms – 1 s`), plus `85%–120%` (`20.4–28.8 V`) variations. Verifies `V_mains < 12 V` detection, ORing reverse-blocking, and clean transfer without oscillation. |
| **UL 2367** (*Solid-State Overcurrent Protectors*) & **IEC 60947-2** (*Low-Voltage Circuit Breakers*) | Secondary-side 20–30 V DC electronic OCP/SSCB: active current limiting, selective tripping, $I^2t$ energy limitation, capacitive load startup, short-circuit breaking | Active clamp (`145 A` HW blanking + `120 A / 60 A / 30 A` digital profile) must clear bolted (`10 mΩ + 1 µH`) and partial (`50 mΩ`, `0.39 Ω`) faults **without collapsing upstream `VBUS` below `18.0 V`**, preserving selective power to auxiliary/sibling rails. Must support capacitive load soft-start (`3 ms` ramp) without nuisance tripping. |
| **CISPR 25 Class 3** & **IEC 61000-4-2/4/5** (*EMC Emissions & Immunity*) | Conducted current-probe emissions (`150 kHz–30 MHz`), ESD, EFT/Burst, Surge | Conducted current mask (`118 dBµA` @ `150 kHz` -> `92 dBµA` @ `5.9–30 MHz`) aided by `LM51770` DRSS (`±5.8%` LF + `±2%` HF spread spectrum) and `47 µH` CMC + `Y/DM` Pi filters. Physical bench immunity: ±8 kV air / ±4 kV contact ESD, ±2 kV EFT, ±1 kV/2 kV Surge (clamped by `5.0SMDJ30A`/`33A` TVS). |
| **TI / Analog Devices / Vicor DVT Best Practices** | Buck-boost crossover stability, CC-to-CV knee behavior, Bode/Middlebrook impedance, 20 MHz tip-and-barrel ripple | Test all 3 operating zones (`Vin < Vout` Boost, `Vin ≈ Vout` 4SBB Transition, `Vin > Vout` Buck); verify **PM ≥ 45°**, **GM ≥ 10 dB** (`≥ 6 dB` digital buck), **$M_s ≤ 2.0$** (`≤ 2.5` buck), **Middlebrook margin ≥ 10 dB** across `VBUS`, `J_BAT`, `J_IN`; measure ripple with 20 MHz BW-limited tip-and-barrel ground spring directly across output capacitor; check COMP-pin spike/chattering at CC-to-CV handover. |

---

## 3. Comprehensive Industry DVT Test Categories & Concrete Pass/Fail Criteria (24 V / 20 A System)

Every test category below defines exact electrical conditions, measurement methods, and pass/fail acceptance criteria for `dc_ups_sscb`, explicitly marking whether it is verified in **Virtual DVT (SIMBA / `psim`)**, **Physical Lab Bench DVT**, or **Both**.

### DVT-01: Static Input/Line & Load Regulation Matrix (Boost / Buck-Boost / Buck)
- **Standards:** IPC-9592B §5.1.7–5.1.8, IEC 61131-2, TI Buck-Boost DVT Checklist.
- **Operating Grid:**
  - Battery voltage corners (discharge mode, mains off): **`18.0 V` (Boost, `ic_regime == 3`)**, **`24.0 V` (4SBB Transition, `ic_regime == 2`)**, **`30.0 V` (Buck, `ic_regime == 1`)**.
  - Mains passthrough + charge mode: `V_mains = 21.6 V / 24.0 V / 26.4 V` (nominal `24.0 V`, `V_bat = 24.0 V`, `I_chg = 5.0 A`).
  - Load sweep: `10%` (`2 A`, `12.0 Ω`), `50%` (`10 A`, `2.4 Ω`), `100%` (`20 A`, `1.18 Ω`) nominal output current (`J_OUT`).
- **Concrete Pass/Fail Criteria:**
  - **Steady-state `VBUS` regulation:** `24.0 V ± 0.6 V` (`±2.5%` under real parasitics/MCU quantization; tighter `±1.5%` bench spec after trim).
  - **Steady-state `VOUT` regulation (through Buck SSCB at `D=0.98–1.0`):** `24.0 V ± 0.8 V` (`-3.3% / +3.3%`, accounting for `R_ds(on) + R_dcr + R_shunt` drop at `20 A` ≈ `60–100 mV` plus `VBUS` tolerance).
  - **Line Regulation ($\Delta V_{BUS} / \Delta V_{BAT}$ across `18–30 V` at 100% load):** `≤ 1.0%` (`≤ 240 mV` total shift across Boost/4SBB/Buck crossover).
  - **Load Regulation ($\Delta V_{OUT}$ from `10%` to `100%` load at fixed `V_bat`):** `≤ 2.0%` (`≤ 480 mV` total droop).
  - **Regime Lock Verification:** `ic_regime == 3` @ `18 V`, `ic_regime == 2` @ `24 V`, `ic_regime == 1` @ `30 V`, with zero `ic_fault_mask` flags (`== 0`) and `v_nflt ≥ 4.0 V`.
- **Execution Domain:** **Virtual SIMBA DVT** (`dvt_reg_*` scenarios) + **Physical Lab Bench DVT** (PyVISA automated PSU × Chroma E-Load grid).

### DVT-02: Cold Black-Start, Soft-Start Ramp, Pre-Biased Startup & Inrush Current
- **Standards:** IPC-9592B §5.1.8, TI Startup & Sequencing Checklist, UL 2367 capacitive startup.
- **Test Conditions:**
  - **Cold Black-Start on Battery (`18 V` worst-case boost & `24 V` nominal):** `VBUS(0) = 0 V`, `VOUT(0) = 0 V`, `V_SS(0) = 0 V`, `V_VCC(0) = 0 V`, `C_SS = 22 nF` (`t_ss ≈ 2 ms` target), starting into nominal (`20 A`) or light (`2–10 A`) load.
  - **Pre-Biased Startup (Bench & Virtual):** Energize `LM51770` when `VBUS` is already pre-charged (e.g., `12 V` or `24 V` from mains) to verify zero reverse-discharge glitch.
  - **Capacitive Load Startup (Bench):** `J_OUT` connected to external industrial PLC bulk capacitance (`1000–4700 µF`) to verify Buck SSCB `3 ms` soft-start prevents nuisance OCP trip.
- **Concrete Pass/Fail Criteria:**
  - **Monotonicity & Settling:** `VBUS` rises smoothly to `24.0 V ± 0.8 V` within `≤ 10 ms` (target `2–6 ms` soft-start ramp) with zero stair-stepping or dip > `5%`.
  - **Turn-On Overshoot:** `VBUS_max ≤ 26.0 V` (`< +8.3%`, safely below `LM51770` `OVP1 = 26.4 V` / `110%`).
  - **Inrush Current Containment:** 4SBB peak inductor current `I_L1,peak ≤ 42.0 A` (below `XAL1510-472MEB` `I_sat = 42 A` / `LM51770` peak current limit); Buck `I_Lout,peak ≤ 35 A` during normal startup (no false Class 1/2 trip).
  - **No Fault Latch:** `v_nflt ≥ 4.0 V` after soft-start completes; `state == 0` (`OCP_STATE_NORMAL`).
- **Execution Domain:** **Virtual SIMBA DVT** (`dvt_cold_blackstart_18v` / `24v`) + **Physical Lab Bench DVT** (single-shot scope capture + capacitive load bank).

### DVT-03: Dynamic Load-Step Transient, Slew Rate & Settling Time
- **Standards:** IPC-9592B §5.1.8, IEC 62040-5-3 dynamic load step, TI Load Transient Checklist.
- **Test Conditions:**
  - Step `J_OUT` load between **`10%` (`2 A`, `12.0 Ω`) and `90%` (`18–20 A`, parallel `1.33–1.5 Ω`)** — below the `30 A` OCP threshold — across all 3 upstream operating regimes:
    - **`18 V` Battery (Boost — worst-case RHPZ!)**
    - **`24 V` Battery (4SBB Transition — worst-case mode-crossover check!)**
    - **`30 V` Battery (Buck)**
  - Bench slew rate: `1.0 A/µs` (Chroma E-Load CCD dynamic mode) and fast step `2.5 A/µs`.
- **Concrete Pass/Fail Criteria:**
  - **Undershoot (Load Step-Up `10% -> 90%`):** `ΔV_undershoot ≤ 1.8 V` (`VBUS_min ≥ 22.2 V`, `VOUT_min ≥ 22.0 V`; absolute IEC 61131-2 limit `≥ 20.4 V`).
  - **Overshoot (Load Step-Down `90% -> 10%`):** `ΔV_overshoot ≤ 1.8 V` (`VBUS_max ≤ 25.8 V`, safely below `26.4 V` OVP1).
  - **Settling Time (`settling_time_s` into `24.0 V ± 0.5 V` band):** `≤ 2.0 ms` (target `< 1.0 ms` given `f_bw ≈ 4.5 kHz` loop).
  - **Damping / No Nuisance Trip:** Critically/well-damped response (`≤ 2` visible ring cycles), zero `OCP` state entry (`state == 0`), and no sustained mode chattering in 24 V 4SBB transition.
- **Execution Domain:** **Virtual SIMBA DVT** (`dvt_loadstep_18v_boost`, `dvt_loadstep_24v_bb`, `dvt_loadstep_30v_buck`) + **Physical Lab Bench DVT** (Chroma dynamic load + scope envelope).

### DVT-04: Mains Dropout -> Battery Backup Transfer & Mains Return Reversal
- **Standards:** IEC 62040-5-3 (zero-break transfer), IEC 61000-4-29 (0% / 40% / 70% DC interruptions), IEC 61131-2 ride-through.
- **Test Conditions:**
  - **Mains Dropout (`J_IN` 24 V -> 0 V):** System running in charge+passthrough (`20 A` load on `J_OUT` + `5 A` battery charging) at worst-case **`18 V` depleted battery** (and `24 V` / `30 V`). Mains abruptly removed (`mode_events: 1 -> 2`).
  - **Mains Return (`J_IN` 0 V -> 24 V):** While discharging `20 A` from `18 V` or `24 V` battery, mains supply restores (`mode_events: 2 -> 1`). Verify smooth transition back to mains passthrough + `5 A` CC battery recharge without bus overvoltage spike.
  - **Brownout / Partial Dip (Bench IEC 61000-4-29):** Mains dipped to `16.8 V` (70%) and `9.6 V` (40%) for `10 ms – 1 s`.
- **Concrete Pass/Fail Criteria:**
  - **Transfer Continuity:** `0 ms` interruption; `VBUS_min ≥ 20.4 V` (nominal droop target `< 2.0 V` -> `≥ 22.0 V` during non-fault mains drop, per `spec.star` bench checklist; hard floor `≥ 19.5 V` at `18 V` low-battery full load).
  - **Downstream `VOUT` Continuity:** `VOUT_min ≥ 20.0 V` throughout dropout and return; `state == 0` (no nuisance OCP trip).
  - **Mains Return Surge:** `VBUS_max ≤ 26.2 V` (`< 26.4 V` OVP1); `DTRK` switches cleanly (`dtrk_select: 1 -> 2 -> 1`), and battery current smoothly reverses from `+27 A` discharge back to `-5.0 A ± 0.5 A` CC charge within `≤ 3 ms`.
  - **ORing Cutoff Speed (Bench):** `LM74700-Q1` reverse-current gate turn-off `< 0.75 µs` when `J_IN` is shorted to GND.
- **Execution Domain:** **Virtual SIMBA DVT** (`dvt_mains_drop_return_18v`, `dvt_mains_drop_return_24v`) + **Physical Lab Bench DVT** (fast programmable PSU / MOSFET mains-interrupt fixture + `LM74700-Q1` reverse-short test).

### DVT-05: Battery CC-to-CV Charge Handover & Float/Boost Regulation
- **Standards:** TI LM5177/LM51770 Bidirectional Charger DVT Guide, IPC-9592B §5.1.8, battery manufacturer SLA/LiFePO4 2-stage charge spec.
- **Test Conditions:**
  - **Float CV Handover (`27.6 V`):** Mains `24 V` powering `20 A` downstream load (`R_base = 1.18 Ω`), battery charging at `5.0 A` CC (`R_ISNS = 1.5 mΩ` + `INA240A1` Loop 3) approaching `27.6 V` (`R_CV_TOP=107k / R_CV_BOT=4.02k`, Loop 4 `CV_OTA` with anti-windup).
  - **Boost CV Handover (`28.8 V`):** Same under boost charge selection (`charge_voltage_target_v = 28.8`, `R_CV_TOP=115k / R_CV_BOT=4.12k`).
  - **Deeply Discharged CC Regulation (`18.0 V` battery):** Verify `5.0 A ± 0.4 A` CC accuracy when `V_bat < V_bus` (reverse buck mode) and `V_bat > V_bus` (`26 V`, reverse boost mode).
- **Concrete Pass/Fail Criteria:**
  - **CC Accuracy:** `I_bat = -5.0 A ± 0.4 A` (`±8%` virtual / `±5%` bench) across `18 V – 27 V` battery range.
  - **CV Accuracy:** `V_bat = 27.6 V ± 0.25 V` (Float) and `28.8 V ± 0.30 V` (Boost) with smooth current taper toward `0 A` (`I_bat ∈ [-5.5 A, +0.5 A]`, no reverse discharge oscillation).
  - **Handover Smoothness:** Zero `VBUS` disturbance (`24.0 V ± 0.8 V`), zero `V_bat` overshoot `> 0.35 V` above CV target, and zero CC/CV mode chattering on `COMP` pin (`v_comp` smooth).
- **Execution Domain:** **Virtual SIMBA DVT** (`dvt_cc_to_cv_float_27v6`, `dvt_cc_to_cv_boost_28v8` using `battery_cap_test_f = 0.015`) + **Physical Lab Bench DVT** (bidirectional battery simulator sweeping `18 -> 29 V` across `-40 / +25 / +65 °C`).

### DVT-06: Output & Bus Ripple, Switching Node Stress & Subharmonic FFT
- **Standards:** IPC-9592B §5.1.8, IEC 61131-2 ripple, TI 20 MHz Tip-and-Barrel Ripple & SW-Node Stress Guide.
- **Test Conditions:**
  - Steady-state `20 A` load across `18 V` (Boost), `24 V` (4SBB), `30 V` (Buck), plus `-40 °C` cold-ESR (`4×` ESR) corner and fault-mode `200 kHz` fixed `SYNC` vs normal DRSS.
- **Concrete Pass/Fail Criteria:**
  - **Nominal Bus & Output Ripple (20 MHz BW):** `VBUS_pp ≤ 0.25 V` (`~1.0%`), `VOUT_pp ≤ 0.25 V` at `25 °C` nominal (`≤ 0.50 V` at `-40 °C` cold-ESR WCA limit).
  - **Subharmonic Oscillation Margin (`subharmonic_ratio_db` at `f_sw/2 = 100 kHz` vs `f_sw = 200 kHz` on 4SBB `inductor_current`):** `≤ -15 dB` (proving `R_SLOPE = 182 kΩ` slope compensation eliminates period-doubling in `18 V` boost duty > 50%).
  - **Switching Node Voltage Stress (`stress_detailed` & Bench full-BW 200+ MHz probe):**
    - 4SBB `SW1` / `SW2` peak `≤ 48.0 V` (`≤ 80%` of `60 V` `NTMFS5C604NL` rating; design peak `42 V`).
    - Buck OCP `S_main` `V_DS,max ≤ 80.0 V` (`≤ 80%` of `100 V` `IPT015N10N5` rating).
    - Buck `VOUT` negative inductive kick clamped to `≥ -1.5 V` by `D_clamp`.
- **Execution Domain:** **Virtual SIMBA DVT** (`peak_to_peak` + `subharmonic_ratio_db` in `dvt` + `stress_detailed` + `psim thermal` cold-ESR) + **Physical Lab Bench DVT** (20 MHz tip-and-barrel for ripple; full-BW low-inductance spring for `SW1/SW2/VDS` ringing).

### DVT-07: Efficiency & Loss Budget Across Operating Grid
- **Standards:** IPC-9592B §5.1.8, IEC 62040-5-3 efficiency reporting, TI Buck-Boost Efficiency Curve Guide.
- **Test Conditions:**
  - Full-system efficiency ($\eta = P_{OUT} / P_{IN}$) across `V_bat ∈ {18 V, 24 V, 30 V}` × `I_OUT ∈ {2 A, 5 A, 10 A, 15 A, 20 A}` (discharge) and Mains passthrough (`24 V`, `20 A` + `5 A` charge), plus no-load standby / shutdown quiescent draw.
- **Concrete Pass/Fail Criteria:**
  - **Nominal Full-Load Efficiency (24 V -> 24 V @ 20 A, Battery Discharge):** `≥ 93.5%` (target `94.5%` per `spec.star` `design_efficiency = 0.945` for 4SBB, ~`93.5–94.0%` cascaded with Buck SSCB in `D≈1.0` pass-through `R_path ≈ 3 mΩ` -> `~1.2 W` loss).
  - **Worst-Case Low-Line Boost Efficiency (`18 V` -> `24 V` @ `20 A`):** `≥ 91.5%` (high RMS inductor current `~29 A`).
  - **Mains Passthrough Efficiency (`J_IN` -> `J_OUT` @ `20 A`, battery float):** `≥ 98.0%` (only `LM74700-Q1` ORing FET + Buck SSCB pass-through FET + `0.5 mΩ` shunt + `1 mΩ` `L_out` DCR ≈ `4.5 mΩ` total -> `~1.8 W` conduction + `5 W` aux).
  - **No-Load Standby Power (Bench):** Aux rail + LM51770 FPWM quiescent `< 6.5 W` (`≤ 5 W` aux reserve + switching/gate loss).
- **Execution Domain:** **Virtual DVT** (steady-state `P_out / P_in` loss audit in `dvt` + `psim calculate`/`thermal` analytical loss budget) + **Physical Lab Bench DVT** (4-wire Kelvin DMMs / Yokogawa WT500/WT3000 power analyzer across 3×5 grid).

### DVT-08: Multi-Class Short-Circuit / OCP Fault, Source-Aware Foldback & Bus Holdup
- **Standards:** UL 2367, IEC 60947-2 selectivity, IPC-9592B §5.1.9–5.1.11, `spec.star` FMEA-03.
- **Test Conditions:**
  1. **Class 1 Bolted Short (`10 mΩ + 1 µH`) on Mains (`24 V`):** Verify `TLV3501` `145 A` hardware blanking, `120 A` Phase-1 regulation, dynamic `200 kHz SYNC` activation (`sync_active == 1`), `VBUS ≥ 21.0 V`.
  2. **Class 1 Bolted Short (`10 mΩ + 1 µH`) on `18 V` Low-Battery Boost Backup:** Verify `120 A` Phase-1 regulation, `I_peak ≤ 155 A`, and Middlebrook damper (`660 µF + 80 mΩ`) holding `VBUS ≥ 19.0 V`.
  3. **Class 1 Partial Fault (`50 mΩ`) on `18 V` Battery Backup (Source-Aware Foldback):** High $P_{out} = I^2 R$ would overload `L1` (`42 A` WCA limit) at `120 A`; verify C99 firmware folds back `current_reference` (`40–118 A`) to keep `VBUS ≥ 19.5 V` and `I_L1` safe.
  4. **Class 2 Moderate Overload (`0.393 Ω` ≈ `60 A`):** Verify direct classification into `OCP_STATE_CLASS_TWO` (`state == 2`) regulating `60 A ± 8 A` (and stepping down on mains or battery).
  5. **Class 3 Sustained Overload (`0.65 Ω` ≈ `36 A`):** Verify `OCP_STATE_CLASS_THREE` (`state == 3`) regulating `30 A ± 4 A`.
  6. **Compound Fault — Mains Drop DURING Active Short-Circuit (`50 mΩ` fault @ `0.5 ms`, mains fails @ `3.0 ms` onto `18 V` battery):** Verify live transition from `120 A` mains reference to battery-foldback reference while holding **`VBUS ≥ 18.0 V`** (no MCU UVLO reset!).
  7. **Multi-Phase Stepdown (`15 ms` Phase 1 -> Phase 2) & Fault Removal Auto-Recovery:** Verify Phase 1 (`120 A`) steps cleanly to Phase 2 (`60 A`) at `t_fault + 15 ms`, and upon fault clearance enters `OCP_STATE_RECOVERY_PENDING` (`5`) -> `5 ms` off -> `3 ms` soft-start (`6`) -> `OCP_STATE_NORMAL` (`0`) with `VOUT = 24.0 V ± 1.0 V`.
- **Concrete Pass/Fail Criteria:**
  - **Peak Current Clamp:** `I_Lout,peak ≤ 155.0 A` under all hard shorts (`145 A` HW blanking active).
  - **Bus Holdup (No UVLO Collapse):** `VBUS_min ≥ 21.0 V` (mains), `≥ 19.0 V` (battery steady short), `≥ 18.0 V` (compound mains drop during short).
  - **Regulation Accuracy:** Phase 1 `120 A ± 10 A` (mains) / `±12 A` (18 V battery); Phase 2 `60 A ± 8 A`; Phase 3 `30 A ± 4 A`; Foldback `40–118 A` tracking available battery power.
  - **Stress & Recovery (`stress_detailed` & Bench):** `V_DS,max ≤ 80.0 V`, `V_out,min ≥ -1.5 V`, clean soft-start recovery on fault clear, full latch-off (`state == 4`, `enable == 0`) after `545 ms` persistent fault.
- **Execution Domain:** **Virtual SIMBA DVT** (`dvt` + `smoke` + `nonideal_smoke` + `stress_detailed` + `verify-sil` full 545 ms latch-off FSM) + **Physical Lab Bench DVT** (low-inductance MOSFET shorting fixture `10 mΩ + 1 µH`, `50 mΩ` high-power resistor bank, and `545 ms` thermal capture).

### DVT-09: OVP, UVLO, `nFLT`, Reverse Polarity & Thermal Shutdown Fault Injection
- **Standards:** IPC-9592B §5.1.9–5.1.12, `spec.star` FMEA-02/03, TI LM51770 Fault Modes.
- **Test Conditions:**
  - **Battery UVLO Injection:** Ramp `V_bat` down from `18.0 V` below `EN_UVLO` falling threshold (`R_UVLO = 100k / 7.87k`, `V_UVLO,rise ≈ 16.45 V`, hysteresis via `I_UVLO`) -> e.g., drop to `13.0 V` then recover to `19.0 V` via `vbat_pwl_events`. Verify clean shutdown (`ic_fault_mask` UVLO bit `1`, `v_nflt < 0.8 V`) and automatic non-latched recovery above `V_UVLO,rise`.
  - **Bus OVP1 Injection (Bench & Virtual):** Force `VBUS > 26.4 V` (`110%` of `24 V`) past de-glitch timer (`td_ovp1`); verify switching stops / `ic_fault_mask` OVP1 bit (`4`) asserts and `nFLT` pulls low.
  - **Reverse Polarity (`-30 V` on `J_BAT`, `-65 V` on `J_IN`) — Bench Only:** Verify `LM74500-Q1` & `LM74700-Q1` block reverse current with zero damage.
  - **OTP / Watchdog (`NTC_4SBB`, `NTC_OCP`, `TPS3823` WDT) — Bench Only:** Heat NTC / simulate MCU stall to verify hardware watchdog reset and firmware OTP derating/shutdown at `≥ 125 °C`.
- **Concrete Pass/Fail Criteria:**
  - **UVLO Trip & Recovery:** Clean shutdown when `V_bat < 14.5 V` (`ic_fault_mask > 0` or `v_nflt < 1.0 V`), automatic restart when `V_bat ≥ 18.0 V` with `VBUS` returning to `24.0 V ± 0.8 V` and `v_nflt ≥ 4.0 V`.
  - **OVP1 Clamp:** Protects downstream loads `< 28.8 V` (IEC 61131-2 max); zero permanent damage.
  - **Reverse Polarity (Bench):** Leakage `< 1 mA`, zero fuse blow or semiconductor damage.
- **Execution Domain:** **Virtual SIMBA DVT** (`dvt_uvlo_nflt_recovery` + `verify-sil` LM51770 OVP1/OVP2/UVLO/OCP tests) + **Physical Lab Bench DVT** (OVP injection, reverse polarity, NTC OTP, TPS3823 WDT).

### DVT-10: Control Loop Bode Stability & Middlebrook Impedance Criterion
- **Standards:** TI / Picotest / Middlebrook Input-Filter Stability Criterion, IPC-9592B stability verification.
- **Test Conditions:**
  - **Analytical & SIMBA Switching `ACSweep`:**
    - Upstream 4SBB voltage loop across `18 V` Boost (RHPZ corner), `24 V` 4SBB, `30 V` Buck (`10 Hz – 100 kHz`).
    - Downstream Buck OCP digital current loop (`20 kHz` sampling, `1.5`-sample delay, `50 mΩ` fault load).
    - **Inter-stage & Port Middlebrook Impedance Ratios:** $|Z_{out,4SBB}(j\omega)| \ll |Z_{in,Buck}(j\omega)|$ at `VBUS` (with `660 µF + 80 mΩ` RC damper), plus input EMI filter stability at `J_BAT` (`640 W` CPL) and `J_IN` (`600 W` CPL @ `21.6 V`).
  - **Physical Bench FRA:** Omicron Bode 100 + Picotest J2101A injection transformer across `20 Ω` injection resistor in `R_FB_TOP`, plus 2-port shunt-through $Z_{out}$ measurement.
- **Concrete Pass/Fail Criteria (from `spec.star`):**
  - **4SBB Loop:** Phase Margin **`PM ≥ 45°`** (`≥ 42°` WCA), Gain Margin **`GM ≥ 10 dB`** (`≥ 8 dB` WCA), Sensitivity Peak **`M_s ≤ 2.0`**.
  - **Buck Digital OCP Loop:** **`PM ≥ 45°`** (`≥ 40°` WCA), **`GM ≥ 6.0 dB`**, **`M_s ≤ 2.5`**.
  - **Middlebrook Margins (`VBUS`, `J_BAT`, `J_IN`):** **`≥ 10.0 dB`** nominal (`≥ 8.0 dB` WCA on `VBUS`, `≥ 10.0 dB` on `J_BAT`).
  - **SIMBA Switching `ACSweep` vs. Analytical Overlay:** Magnitude delta **`≤ 4.0 dB`**, Phase delta **`≤ 20.0°`** across `200 Hz – 20 kHz`.
- **Execution Domain:** **Virtual DVT** (`.\psim control dc_ups_sscb --json` & `.\psim ac-sweep dc_ups_sscb --mode both --json`) + **Physical Lab Bench DVT** (Bode 100 + J2101A).

### DVT-11: WCA Monte Carlo, Foster RC Transient $T_j(t)$, Component Derating & EMI FFT
- **Standards:** IPC-9592B Appendix A (derating), MIL-HDBK-217 / Arrhenius thermal stress, CISPR 25 Class 3 conducted emissions.
- **Test Conditions:**
  - **WCA (`200`-trial Latin-Hypercube Monte Carlo + EVA corners + Tornado sensitivity):** Component tolerances (`L ±15%`, `C ±20%` with `0.70` MLCC DC-bias & `0.85` temp factors, `R_fb/R_cs/R_rt/R_shunt ±1%`, `g_m ±15%`, `R_ds(on) +45%`, `ESR +50%`, `-40 °C` cold ESR `4×`).
  - **Foster RC Transient $T_j(t)$:** Full `545 ms` 3-tier fault pulse (`120 A/15 ms -> 60 A/30 ms -> 30 A/500 ms`) across all 14 modeled power components at `T_a ∈ {-40, +25, +65} °C`.
  - **Conducted EMI FFT:** Input current spectrum compared against CISPR 25 Class 3 mask (`150 kHz – 30 MHz`, `50 Ω` ref).
- **Concrete Pass/Fail Criteria (from `spec.star`):**
  - **WCA Yield:** **`100%`** across 200 trials: `V_bus ∈ [23.0, 25.0] V`, `f_sw ∈ [185, 215] kHz`, `VBUS_ripple_cold ≤ 0.50 V`, `T_j,4SBB ≤ 125 °C`, `T_j,Buck_fault ≤ 145 °C`.
  - **IPC-9592B Derating (all 32 checks):** Voltage stress `≤ 80%`, Current stress `≤ 85%`, Power stress `≤ 75%`, Steady `T_j ≤ 125 °C` (`≤ 105 °C` `C_BUS_BANK`), Fault peak `T_j ≤ 140 °C` (`S_MAIN_MOSFET`, `D_FREE_SCHOTTKY`, `R_SHUNT_OCP`).
  - **EMI Compliance:** Peak conducted current below CISPR 25 Class 3 mask (`118 dBµA` @ `150 kHz` down to `92 dBµA` @ `5.9–30 MHz`) with `≥ 6 dB` pre-compliance margin targeted on physical bench.
- **Execution Domain:** **Virtual DVT** (`.\psim wca dc_ups_sscb --mode analytical --json` + `.\psim thermal dc_ups_sscb --json`) + **Physical Lab Bench DVT** (thermal chamber `-40/+25/+65/+85 °C` + FLIR IR/thermocouples + LISN/current-probe EMC pre-compliance).

---

## 4. Virtual DVT vs. Physical Lab Bench DVT Execution Split

### Part A: Virtual DVT Tests Executable RIGHT NOW in SIMBA & `.\psim`

#### A.1 Recommended Executable `dvt` Suite Blueprint for `projects/dc_ups_sscb/suites.star`
> **Implementation Notes for `@ups-dvt` (verified directly against `catalog/stimuli/ups_sscb_stimulus.py`, `catalog/afe/ups_4sbb_buck_ocp_afe.py`, `catalog/plants/ups_4sbb_buck_ocp.py`, and `packages/powersim/powersim/engine/metrics.py`):**
> - Use **`_STAGE_REAL_MCU`** (`component_profile: "real_estimate"`, `sil_tier: "mcu"`, `max_workers: 2`) so every DVT test runs with real ESR/DCR/shunt parasitics, snubbers, gate-drive tau, and quantized 12-bit ADC / 11-bit PWM C99 firmware.
> - **Dynamic load step trick:** `ups_sscb_stimulus.py` wires `S_fault` + `R_fault` to `fault_events` (not `load_events`). To run a clean `10% -> 90% -> 10%` nominal load step (`2 A -> 20 A -> 2 A`, staying below `30 A` OCP trip), set `base_load_ohm: 12.0` (`2 A` light load), `fault_resistance_ohm: 1.33` (`+18 A` step -> `20 A` total), and `fault_events: [{"time_s": 0.001, "value": 1.0}, {"time_s": 0.003, "value": 0.0}]`.
> - **Cold black-start trick:** Set `"initialize_from_operating_point": False`, `"initial_bus_voltage_v": 0.0`, `"initial_buck_output_voltage_v": 0.0`, and `"params": {"cold_start": True}` (sets `C_SS`, `C_VCC`, `C_BST`, `C_C1/2` to `0 V` and `init_steady_state = 0` in `lm51770.py`).
> - **UVLO fault injection trick:** Use `"params": {"vbat_pwl_events": [[0.0, 18.0], [0.001, 18.0], [0.0012, 13.0], [0.0035, 13.0], [0.0037, 19.0], [0.008, 19.0]]}` to drop `V_bat` below `EN_UVLO` (~14–16.5 V) and recover.
> - **Available `metrics.py` types:** `mean`, `min`, `max`, `peak_to_peak`, `final`, `rms`, `first_gte_time`, `first_lte_time`, `first_eq_time`, `duration_eq`, `duration_gte`, `transition_count`, `settling_time_s`, `subharmonic_ratio_db`.

| DVT ID | Proposed Scenario ID (`suites.star`) | Mode & Key Stimulus Parameters | End Time | Primary Signals & Metrics | Pass/Fail Acceptance Criteria |
|---|---|---|---|---|---|
| **DVT-01a** | `dvt_reg_18v_boost_full` | `discharge`, `V_bat=18.0`, `R_base=1.18` (20 A) | `3.5 ms` | `bus_voltage` (mean, pp), `output_voltage` (mean), `ic_regime` (final), `inductor_current` (`subharmonic_ratio_db` @ `200e3`), `v_nflt` (min) | `VBUS = 24.0 ± 0.6 V`, `VOUT = 24.0 ± 0.8 V`, `VBUS_pp ≤ 0.35 V`, `ic_regime == 3.0`, `subharm ≤ -15 dB`, `v_nflt ≥ 4.0 V` |
| **DVT-01b** | `dvt_reg_24v_bb_crossover` | `discharge`, `V_bat=24.0`, `R_base=1.18` (20 A) | `3.5 ms` | `bus_voltage` (mean, pp), `output_voltage` (mean), `ic_regime` (final), `inductor_current` (`subharmonic_ratio_db` @ `200e3`) | `VBUS = 24.0 ± 0.6 V`, `VOUT = 24.0 ± 0.8 V`, `VBUS_pp ≤ 0.35 V`, `ic_regime == 2.0`, `subharm ≤ -15 dB` |
| **DVT-01c** | `dvt_reg_30v_buck_full` | `discharge`, `V_bat=30.0`, `R_base=1.18` (20 A) | `3.5 ms` | `bus_voltage` (mean, pp), `output_voltage` (mean), `ic_regime` (final), `v_nflt` (min) | `VBUS = 24.0 ± 0.6 V`, `VOUT = 24.0 ± 0.8 V`, `VBUS_pp ≤ 0.35 V`, `ic_regime == 1.0`, `v_nflt ≥ 4.0 V` |
| **DVT-01d** | `dvt_reg_24v_light_load` | `discharge`, `V_bat=24.0`, `base_load_ohm=12.0` (2 A, 10% load) | `3.5 ms` | `bus_voltage` (mean, pp), `output_voltage` (mean), `state` (final) | `VBUS = 24.0 ± 0.6 V`, `VOUT = 24.0 ± 0.6 V`, `VBUS_pp ≤ 0.30 V`, `state == 0.0` |
| **DVT-02** | `dvt_cold_blackstart_18v` | `discharge`, `V_bat=18.0`, `initialize_from_operating_point=False`, `initial_bus_voltage_v=0.0`, `initial_buck_output_voltage_v=0.0`, `params={"cold_start": True}`, `base_load_ohm=2.4` (10 A) | `8.0 ms` | `bus_voltage` (max, mean `@6.5–8ms`), `output_voltage` (mean `@6.5–8ms`), `inductor_current` (max), `v_nflt` (final) | `VBUS_final = 24.0 ± 0.8 V`, `VOUT_final = 24.0 ± 1.0 V`, `VBUS_max ≤ 26.2 V`, `I_L1_max ≤ 45.0 A`, `v_nflt ≥ 4.0 V` |
| **DVT-03a** | `dvt_loadstep_18v_boost` | `discharge`, `V_bat=18.0`, `base_load_ohm=12.0`, `fault_resistance_ohm=1.33`, `fault_events=[1ms->1, 3.5ms->0]` (`2 A -> 20 A -> 2 A`) | `6.0 ms` | `bus_voltage` (min, max, `settling_time_s` tol `0.6 V`), `output_voltage` (min, max), `state` (max) | `VBUS_min ≥ 21.5 V`, `VBUS_max ≤ 26.0 V`, `VOUT_min ≥ 21.0 V`, `t_settle ≤ 2.0 ms`, `state == 0.0` |
| **DVT-03b** | `dvt_loadstep_24v_bb` | `discharge`, `V_bat=24.0`, `base_load_ohm=12.0`, `fault_resistance_ohm=1.33`, `fault_events=[1ms->1, 3.5ms->0]` | `6.0 ms` | `bus_voltage` (min, max, `settling_time_s`), `output_voltage` (min, max), `state` (max) | `VBUS_min ≥ 22.0 V`, `VBUS_max ≤ 26.0 V`, `VOUT_min ≥ 21.5 V`, `t_settle ≤ 2.0 ms`, `state == 0.0` |
| **DVT-03c** | `dvt_loadstep_30v_buck` | `discharge`, `V_bat=30.0`, `base_load_ohm=12.0`, `fault_resistance_ohm=1.33`, `fault_events=[1ms->1, 3.5ms->0]` | `6.0 ms` | `bus_voltage` (min, max, `settling_time_s`), `output_voltage` (min, max), `state` (max) | `VBUS_min ≥ 22.0 V`, `VBUS_max ≤ 26.0 V`, `VOUT_min ≥ 21.5 V`, `t_settle ≤ 2.0 ms`, `state == 0.0` |
| **DVT-04** | `dvt_mains_drop_return_18v` | `bidirectional`, `V_bus=24.0`, `V_bat=18.0`, `params={"initial_mains_present": 1.0, "initial_mode_code": 1.0}`, `mode_events=[1.5ms->2.0, 5.0ms->1.0]` | `8.5 ms` | `bus_voltage` (min, max, mean `@3.5–4.9ms` & `@7–8.5ms`), `output_voltage` (min), `battery_current` (mean `@7–8.5ms`), `dtrk_select` (final `@3.5–4.9ms` & `@7–8.5ms`) | `VBUS_min ≥ 20.0 V`, `VBUS_max ≤ 26.2 V`, `VOUT_min ≥ 19.5 V`, `I_bat_ret = -5.0 ± 0.6 A`, `dtrk = 2.0` on drop -> `1.0` on return |
| **DVT-05a** | `dvt_cc_to_cv_float_27v6` | `charge`, `V_bus=24.0`, `V_bat=27.55`, `params={"battery_cap_test_f": 0.015}` (20 A load on `J_OUT`) | `4.5 ms` | `bus_voltage` (mean), `battery_voltage` (final, max), `battery_current` (mean `@3.5–4.5ms`) | `VBUS = 24.0 ± 0.8 V`, `V_bat ∈ [27.4, 27.85] V`, `V_bat_max ≤ 28.0 V`, `I_bat ∈ [-5.5, 0.5] A` |
| **DVT-05b** | `dvt_cc_to_cv_boost_28v8` | `charge`, `V_bus=24.0`, `V_bat=28.75`, `charge_voltage_target_v=28.8`, `params={"battery_cap_test_f": 0.015}` | `4.5 ms` | `bus_voltage` (mean), `battery_voltage` (final, max), `battery_current` (mean `@3.5–4.5ms`) | `VBUS = 24.0 ± 0.8 V`, `V_bat ∈ [28.6, 29.1] V`, `V_bat_max ≤ 29.3 V`, `I_bat ∈ [-5.5, 0.5] A` |
| **DVT-08a** | `dvt_ocp_bolted_short_18v_bat` | `discharge`, `V_bat=18.0`, `fault_resistance_ohm=0.01`, `fault_inductance_h=1e-6`, `fault_events=[0.5ms->1.0]` | `8.0 ms` | `buck_inductor_current` (mean `@3–7.5ms`, max), `bus_voltage` (min), `sync_active` (final) | `I_p1 = 120 ± 12 A`, `I_peak ≤ 155 A`, `VBUS_min ≥ 18.5 V`, `sync_active == 1.0` |
| **DVT-08b** | `dvt_ocp_phase1_to_phase2_18v` | `discharge`, `V_bat=18.0`, `fault_resistance_ohm=0.01`, `fault_inductance_h=1e-6`, `fault_events=[0.5ms->1.0]` | `20.0 ms` | `buck_inductor_current` (mean `@5–14ms` P1, mean `@17–19.8ms` P2), `phase` (final), `bus_voltage` (min) | `I_p1 = 120 ± 12 A`, `I_p2 = 60 ± 8 A`, `phase == 2.0`, `VBUS_min ≥ 18.5 V` |
| **DVT-08c** | `dvt_ocp_compound_drop_short` | `bidirectional`, `V_bat=18.0`, `fault_resistance_ohm=0.05`, `fault_events=[0.5ms->1]`, `mode_events=[3ms->2]` | `10.0 ms` | `current_reference` (final `@2–2.8ms` & `@7–9.5ms`), `bus_voltage` (min), `buck_inductor_current` (max) | `I_ref_mains = 120 ± 5 A`, `I_ref_fold ∈ [38, 118] A`, `VBUS_min ≥ 18.0 V`, `I_peak ≤ 155 A` |
| **DVT-08d** | `dvt_ocp_class2_and_recovery` | `charge`, `V_bat=24.0`, `fault_resistance_ohm=0.3933`, `fault_events=[0.5ms->1, 4.5ms->0]` | `15.0 ms` | `buck_inductor_current` (mean `@2.5–4.3ms`), `output_voltage` (mean `@13–15ms`), `state` (final), `enable` (final) | `I_c2 ∈ [52, 68] A`, `VOUT_rec = 24.0 ± 1.0 V`, `state == 0.0` (or `6->0`), `enable == 1.0` |
| **DVT-09** | `dvt_uvlo_nflt_recovery` | `discharge`, `V_bat=18.0`, `params={"vbat_pwl_events": [[0.0,18.0],[1e-3,18.0],[1.2e-3,13.0],[3.5e-3,13.0],[3.7e-3,19.0],[8e-3,19.0]]}` | `8.0 ms` | `ic_fault_mask` (max `@1.3–3.5ms`), `v_nflt` (min `@1.3–3.5ms`, final `@7–8ms`), `bus_voltage` (mean `@7–8ms`) | `ic_fault_mask ≥ 1.0` during UVLO, `v_nflt_min ≤ 1.0 V` during UVLO, `v_nflt_end ≥ 4.0 V`, `VBUS_rec = 24.0 ± 0.8 V` |

#### A.2 Companion Non-Transient Virtual DVT Gates (`.\psim` Toolchain)
- **`.\psim verify-sil dc_ups_sscb --json`:** Validates full 545 ms 3-tier OCP FSM latch-off, float32 parity, and LM51770 datasheet pin/fault/R2D state machine (7 host C-SIL checks).
- **`.\psim control dc_ups_sscb --json`:** Small-signal `python-control` Bode PM/GM/$M_s$ + Middlebrook impedance margin across `VBUS`, `J_BAT`, `J_IN`.
- **`.\psim ac-sweep dc_ups_sscb --mode both --json`:** SIMBA switching `ACSweep` (`200 Hz – 20 kHz`, 12 log points) overlaid against analytical plant/loop Bode.
- **`.\psim wca dc_ups_sscb --mode analytical --json`:** EVA extreme corners, 200-trial Latin-Hypercube Monte Carlo yield (`100%` target), Tornado parameter sensitivity.
- **`.\psim thermal dc_ups_sscb --json`:** 545 ms Foster RC transient $T_j(t)$ for all 14 components, 32 IPC-9592B derating checks (`-40/+25/+65 °C`), `-40 °C` cold-ESR ripple, CISPR 25 Class 3 EMI FFT.
- **`.\psim run dc_ups_sscb --suite stress_detailed`:** `2 ns` step detailed datasheet MOSFET/Diode + saturable inductor verification (`V_DS ≤ 80 V`, `V_out ≥ -1.5 V`, `I_peak ≤ 155 A`).

---

### Part B: Physical Lab Bench DVT Tests Required on Prototype Hardware

SIMBA Virtual DVT verifies topology, control loops, firmware C99 logic, Foster thermal pulses, and lumped parasitics, but **cannot replace prototype hardware DVT** for PCB trace inductance/ringing, real semiconductor avalanche/SOA, magnetic core saturation vs temperature, 3D thermal coupling/airflow, UL fuse clearing, and radiated/conducted EMC & immunity.

#### B.1 Required Bench Instrumentation & PyVISA/SCPI Automation Rack
| Instrument | Representative Hardware | Role & Automated Control |
|---|---|---|
| **Mains PSU (`J_IN`)** | Keysight N8925A / EA-PSI 9080-60 (0–80 V, 60 A) + fast N-MOS disconnect fixture | Programmable `21.6–26.4 V` supply & IEC 61000-4-29 `0% / 40% / 70%` dips (SCPI via PyVISA) |
| **Bidirectional Battery Simulator (`J_BAT`)** | EA-PSB 10080-60 / Chroma 62050D-100 (source + sink, 0–60 V, 60 A) | Simulates `18–30 V` battery discharge (`35 A`) & `5 A` CC-CV charge soak (`27.6 V / 28.8 V`) |
| **Electronic Load (`J_OUT`)** | Chroma 63204A / 63600-5 (60 V, 100+ A, CCD dynamic up to `2.5 A/µs`) | Static grid, dynamic load steps (`10% <-> 90%`), Class 2/3 overloads (`36 A`, `60 A`) |
| **Short-Circuit Injection Fixture** | Low-inductance parallel MOSFET crowbar + calibrated `10 mΩ + 1 µH` & `50 mΩ` high-energy resistors | Bolted short (`145 A` peak / `120 A` Phase 1) and `545 ms` full thermal latch-off |
| **Oscilloscope & Probes** | 4-ch `≥ 200 MHz` (`≥ 2 GS/s`) scope + 10× tip-and-barrel ground springs + Rogowski/Hall `150 A` DC-30 MHz current probe | Ripple (`20 MHz` BW limit, tip-and-barrel); `SW1/SW2/VDS` ringing (full BW); transfer & OCP capture |
| **FRA / VNA** | Omicron Lab Bode 100 + Picotest J2101A injection transformer + J2111A current injector | Closed-loop Bode (PM/GM) & 2-port shunt-through $Z_{out}$ / Middlebrook verification |
| **Power Analyzer / DMMs** | Yokogawa WT500 or 4× 6.5-digit DMMs (4-wire Kelvin on `J_IN`, `J_BAT`, `J_OUT`) | Accurate efficiency curves (`±0.1%`) and standby quiescent power |
| **Thermal & Environmental** | Environmental chamber (`-40 °C` to `+85 °C`), FLIR E8/T540 IR camera (matte black paint `ε=0.95`), K-type thermocouples | Steady-state thermal soak, `-40 °C` cold-ESR startup/ripple, `545 ms` fault hotspot capture |
| **EMC Pre-Compliance** | 50 µH LISN / RF current probe + Spectrum Analyzer (`9 kHz – 1 GHz`), ESD/EFT/Surge generator | CISPR 25 Class 3 conducted, IEC 61000-4-2/4/5 immunity |

#### B.2 Pre-Energize Safety Bring-Up Checklist (from `spec.star`)
1. Confirm external **30 A UL DC fuse** on `J_IN` and **45 A UL DC fuse** on `J_BAT` are installed before energizing.
2. Unpowered ohmmeter check: verify zero shorts on `J_IN`, `J_BAT`, `VBUS`, `J_OUT`, `12 V`, `3.3 V`; verify `R_CFG = 511 Ω`, `R_RT = 150 kΩ`, `R_FB = 115 kΩ / 4.99 kΩ`, `R_ISNS = 1.5 mΩ`, `R_SHUNT_OCP = 0.5 mΩ`.
3. Current-limited bring-up on `J_IN` (`24.0 V`, `1.0 A` limit): confirm `VBUS = 24.0 V`, Aux `12.0 V` & `3.3 V` (`LMR51606`), `REF3425 = 2.500 V ± 0.1%`, `MCU` heartbeat, and `DTRK = 500 kHz / 65%` PWM.

#### B.3 Physical-Only Hardware DVT Test Matrix
| Bench ID | Test Category | Physical Procedure | Concrete Pass/Fail Criteria |
|---|---|---|---|
| **LAB-01** | **Full-BW Switching Node Ringing & Gate Integrity** | Probe `SW1`, `SW2`, `HO1/LO1/HO2/LO2`, `buck_switch_node`, `S_main` `V_GS/V_DS` at `30 V` / `20 A` and `145 A` short with full scope BW (`≥ 200 MHz`) + coaxial spring | `SW1/SW2 ≤ 48 V`, `S_main V_DS ≤ 80 V`, `V_GS` overshoot within MOSFET limits (`< 18 V` on `IPT015N10N5`, `< 16 V` on `NTMFS5C604NL`), zero shoot-through or Miller re-turn-on |
| **LAB-02** | **20 MHz Tip-and-Barrel Ripple & Cold-ESR (`-40 °C`)** | Cold-soak UUT at `-40 °C` for `2 hr`; measure `VBUS` & `VOUT` ripple with `20 MHz` BW limit tip-and-barrel directly across output MLCCs at `18 V / 20 A` | `VBUS_pp ≤ 0.50 V` and `VOUT_pp ≤ 0.50 V` at `-40 °C`; `≤ 0.25 V` at `+25 °C`; monotonic cold black-start without UVLO chatter |
| **LAB-03** | **Thermal Soak (`+65 °C` / `+85 °C`) & 545 ms Fault IR Scan** | Soak in chamber at `+65 °C` (`18 V` -> `24 V @ 20 A` steady) until `ΔT < 1 °C / 15 min`; record IR + thermocouples on `Q1–Q4`, `L1`, `U_LM51770`, `C_BUS`, `S_main`, `D_free`, `L_out`, `R_shunt`. Repeat with `545 ms` full 3-tier short | All steady components `T_j ≤ 125 °C` (`C_BUS ≤ 105 °C`), board-rated up to `+85 °C` with airflow/derating; `545 ms` fault peak `T_j ≤ 140 °C` on `S_main`/`D_free`; zero thermal runaway |
| **LAB-04** | **Bode 100 Loop & 2-Port Middlebrook Impedance** | Inject `10 Hz – 100 kHz` via `J2101A` across `20 Ω` injection resistor in `R_FB_TOP` at `18 V / 24 V / 30 V` @ `2 A` & `20 A`; measure `Z_out,4SBB` vs `Z_in,Buck` at `VBUS` | `PM ≥ 45°`, `GM ≥ 10 dB`, Middlebrook separation `≥ 10 dB` across entire `10 Hz – 100 kHz` band |
| **LAB-05** | **ORing Reverse-Short & Reverse-Polarity Survival** | (a) Hard-short `J_IN` to GND while running `20 A` on `18 V` battery; measure `LM74700-Q1` turn-off & `VBUS` droop. (b) Apply `-30 V` to `J_BAT` and `-65 V` to `J_IN` (fused) | (a) `LM74700-Q1` cutoff `< 0.75 µs`, `VBUS` droop `< 2.0 V`. (b) Zero reverse conduction (`< 1 mA`), zero damage |
| **LAB-06** | **Capacitive Load Startup & Full 545 ms Latch-Off / WDT** | (a) Connect `2200–4700 µF` load bank to `J_OUT` and power on. (b) Sustain bolted short `> 550 ms`. (c) Inject MCU clock stall to trigger `TPS3823` WDT | (a) Clean `3 ms` soft-start, zero nuisance trip. (b) Clean latch-off at `545 ms` (`enable == 0`), zero smoke/fuse blow. (c) WDT resets MCU into safe state `< 2 s` |
| **LAB-07** | **CISPR 25 Class 3 Conducted EMI & IEC 61000-4 Immunity** | Measure conducted current on `J_IN` and `J_BAT` (`150 kHz – 30 MHz`) with DRSS ON vs fixed `SYNC`; run IEC 61000-4-2 (ESD ±4/±8 kV), -4-4 (EFT ±2 kV), -4-5 (Surge ±1/±2 kV), -4-29 (DC dips) | Conducted emissions `≥ 6 dB` below CISPR 25 Class 3 mask; Performance Criterion A/B (no permanent damage or unrecoverable lockup) under ESD/EFT/Surge/Dips |
| **LAB-08** | **IPC-9592B Qualification & Reliability (EST)** | Temperature Cycling (`-40 °C <-> +85 °C`, `100–500` cycles), HTOB (`+65 °C`, `1000 hr`), HALT step-stress (thermal + 6-DOF vibration) on DVT lot | Zero solder-joint fatigue on `DFN5x6`, `TOLL`, `2512` shunts, or `TO-247` bent-flat leads; parametric drift `< 2%` post-EST |

---

## 5. Summary Hand-Off Checklist for `@ups-dvt` & `@deck-hub`

1. **Executable SIMBA `dvt` Suite (`projects/dc_ups_sscb/suites.star`):** Implement the 16 scenarios in **Section 4, Part A.1** (`dvt_reg_*`, `dvt_cold_blackstart_18v`, `dvt_loadstep_*`, `dvt_mains_drop_return_18v`, `dvt_cc_to_cv_*`, `dvt_ocp_*`, `dvt_uvlo_nflt_recovery`) using `_STAGE_REAL_MCU` and `max_workers: 2`, keeping existing `open_loop`, `smoke`, `nonideal_smoke`, and `stress_detailed` suites untouched.
2. **Gate Integration:** Pair the SIMBA `dvt` suite with `verify-sil`, `control`, `ac-sweep`, `wca`, `thermal`, and `stress_detailed` to achieve **100% Virtual DVT coverage across DVT-01 through DVT-11**.
3. **Lab Bench Traceability:** Include **Part B (`LAB-01` through `LAB-08`)** and the `spec.star` pre-energize safety checklist in the Integrated DVT Report so prototype bring-up directly continues where SIMBA Virtual DVT ends.
