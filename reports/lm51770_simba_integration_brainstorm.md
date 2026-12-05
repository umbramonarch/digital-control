# TI LM51770 Bidirectional 4-Switch Buck-Boost — SIMBA Integration & Architecture Brainstorm

**Target System:** QUINT4-UPS/24DC/24DC/20 Bidirectional Battery Charger / Discharger (Ideal Baseline → Modular Detailed Tiers)  
**Controller Silicon:** Texas Instruments **LM51770 / LM517701** (`SNVSCL2A`, Rev A, Aug 2025, 38-pin DCP HTSSOP, 70 pp., verified package in [datasheets/lm51770/](file:///D:/projects/digital-control/4sbb/datasheets/lm51770/manifest.json))  
**Simulation Platform:** `aesim.simba` `2026.11.12` + `4sbb` Starlark/IR/Plugin Framework  
**Status:** **SIGNED OFF FOR NEXT-SESSION IMPLEMENTATION** — Approved defaults on `D-01, D-02, D-04, D-05, D-07`; **Alternative route selected on `D-03` (`2.0 mΩ` + ext `5×` INA CC loop), `D-06` (Approach B: All-in-C99 `C Code` core with analytical ramp prediction inside `Subcircuit` / `.jsimbalib`), and `D-08` (`R_CFG = 3.83 kΩ`, R2D #5: DRSS ON, Hiccup OFF, PSM 10%, CL ON)**. See Section 6 for the locked decision table.  
**Author:** `simba-architect` (Step 3 Architectural Design & Datasheet Analysis)

---

## Executive Summary & Key Engineering Decisions

This report establishes the physics, datasheet sizing, and SIMBA software architecture required to model TI's **LM51770** bidirectional 4-switch buck-boost (4SBB) controller inside the `4sbb` verification framework as a **first-class, selectable, pin-accurate reusable IC component** (usable both programmatically via `powersim run` and interactively in SIMBA Desktop via a standalone `.jsimbalib` user library).

### Summary of Decisive Recommendations

| Area | Recommendation | Primary Engineering Justification |
|---|---|---|
| **Port Orientation** | **Orientation A: `VIN = Battery (V_BAT)`, `VOUT = DC Bus (V_SYS)`, `BIAS = V_SYS`** | Matches TI Sec 9.3.1 (`Fig 9-16`, `Fig 9-17`, p.54–56): native `±1%` `FB` regulation of the mission-critical `24.0 V / 20 A` UPS bus, **battery black-start** into a `0 V` dead bus (`VDET` requires `V(VIN) > 3.4 V`), zero-latency mains-loss failover, and native `SYNC = LOW` negative average current limit for `5 A` CC charging. |
| **Switching Frequency (`f_SW`)** | **`200 kHz`** (`L = 4.7 µH`, `R_CS = 1.0 mΩ`, `C_OUT = 330 µF`, `C_IN = 220 µF`) *(Runner-up: `300 kHz`, `L = 3.3 µH`)* | Passes TI **`Eq 14`** (`R_CS/L = 212.8 Hz ∈ (100, 8000) Hz`, `2.1×` margin) and **`Eq 13`** (`< 666.7 Hz` at `30 V`, `3.1×` margin), yields clean `4.5 kHz` bandwidth (`f_RHP = 22.86 kHz`), keeps internal LDO rise `< 25 °C`, and runs `~2×` faster in SIMBA than `400 kHz`. |
| **LM51770 SIMBA Architecture** | **Approach C — Hybrid First-Class `Subcircuit` IC** (Native SIMBA Analog `g_m` OTAs & Zero-Crossing PWM Comparator + C99 `C Code` 3-State FSM/Protections/Timing Core) | Exposes every active IC pin as a real SIMBA `Electrical Pin` with custom SVG artwork and `.jsimbalib` export; external passives (`R_FB`, `R_C1/C_C1/C_C2`, `R_RT`, `R_SLOPE`, `C_SS`, `R_CFG`, `R_ISNS`, `R_CS`, `Q1–Q4`) wire directly onto the IC symbol with zero algebraic loops, sub-step zero-crossing PWM precision (eliminating `buck-ocp` fixed-`dt` quantization artifacts), and shared C99 FSM logic for host `verify-sil`. |
| **Power-Stage Baseline Fidelity** | **Tier 0 Ideal Stage (`Voltage Controlled Switch` + Ideal `L`/`C`/Shunts)** | `Voltage Controlled Switch` has floating electrical gate pins (`CP`/`CN`), so it plugs directly onto `LM51770` electrical pins `HO1/SW1`, `LO1/PGND`, `HO2/SW2`, `LO2/PGND` — letting Tier 1 (`VCS` + `Ideal Diode`, or `Ideal MOSFET with Diode` via an internal gate voltage probe in the plant) and Tier 2 (`Detailed MOSFET (Datasheet)`, electrical `Drain/Source/Gate`) swap in later **with zero changes to the LM51770 IC symbol**. |

### Four Critical Datasheet & Physics Catches Uncovered in This Analysis

1. **Catch #1 — `R_ISNS` Forward-Discharge Stress at `20 A` (`18 V` Battery):** Sizing `R_ISNS = 50 mV / 5.0 A = 10.0 mΩ` (`eq_u5`, p.11/34/54) gives exact `4.90–5.17 A` CC charging (`0.25 W`), **but** during worst-case `18 V → 24 V @ 20 A` discharge (`I_BAT = 26.67 A` ideal / `28.07 A` at `95%` efficiency), the shunt develops **`+280.7 mV`** and dissipates **`7.88 W`** (`1.6%` efficiency hit). This exceeds the `55 mV` Recommended Operating Max (p.8) by `5.1×` and sits at `93.6%` of the `±300 mV` Absolute Maximum Rating (p.7)! **Mitigation:** Keep `10 mΩ` in the **ideal SIMBA baseline** to validate LM51770's native `SYNC = LOW` negative current limiter, while adopting **`R_ISNS = 2.0 mΩ`** (`56.1 mV` max, `1.58 W` max) + external `5×` INA/op-amp CC loop (or `IMON` monitor mode) for production hardware.
2. **Catch #2 — TI `Eq 14` Rules Out Large-Inductance `100 kHz` Designs:** At `480 W` / `18 V` minimum input (`I_L,peak ≈ 30.5 A`), `Eq 23` (p.46) forces `R_CS ≤ 1.16 mΩ → 1.0 mΩ`. TI's internal slope-compensation limit **`Eq 14` (`100 Hz < R_CS / L < 8000 Hz`, p.33)** immediately caps **`L < 10.0 µH`**. A `100 kHz` design using `15 µH` violates `Eq 14` (`66.7 Hz`), `10 µH` sits on the zero-margin `100.0 Hz` boundary, and even `8.2 µH` (`122 Hz`) leaves only `22%` tolerance margin.
3. **Catch #3 — Charging Across the Full `18–30 V` Mains Window Requires `SS/ATRK` (or `DTRK`) Bias:** Because the UPS regulates `V_BUS = 24.0 V` via `FB`, a static `24.0 V` setpoint would *discharge* the battery into an `18 V` mains supply instead of charging! Pulling `SS/ATRK` to `0.65 V` (effective `V_BUS,target = 15.6 V < 18.0 V`, Sec 8.3.9, p.31–32) whenever mains is present forces `V_FB > V_REF,eff` across the entire `18–30 V` mains band, driving `COMP` negative to engage `5 A` CC charging; releasing `SS/ATRK` upon mains loss instantly restores `24.0 V` regulated discharge.
4. **Catch #4 — `SCP_Hiccup_Mode` MUST Be Disabled, While `OVP1` at `30 V` Is Safe:** Per Sec 8.3.13 (p.34), enabled Hiccup protection triggers directly on the average current-limit threshold — which would repeatedly shut down a `5 A` CC charger! Therefore `CFG` must select **Hiccup OFF + Current Limit ON** (`R_CFG = 2.74 kΩ`, R2D #4 / Table 8-1 #5, p.14/38). Conversely, when `V_BUS = 30 V` (`125%` of `24 V` `FB`), `OVP1` (`110%` rising / `105%` falling, p.12/36–37) **only pulls `nFLT` low and does NOT stop switching** (only `OVP2 = 83.5 V` on `VOUT` tri-states the bridge).

---

## Section 1: System Operating Envelope & Mode Map

### 1.1 Confirmed System Specifications (QUINT4-UPS/24DC/24DC/20)

| Parameter | DC Bus Port (`V_BUS` / Mains Input / Offline Output) | Battery Port (`V_BAT`) | Notes |
|---|---|---|---|
| **Operating Voltage Window** | `18.0 V – 30.0 V` (`24.0 V` nominal) | `18.0 V – 30.0 V` (`24.0 V` nominal) | Symmetric `18–30 V` bidirectional rails |
| **Discharge Mode (Battery → Bus)** | Regulated **`24.0 V`**, up to **`20.0 A`** (`480 W`) | `18.0 V – 30.0 V` source (`16.0 – 26.67 A` ideal; `16.84 – 28.07 A` @ `95%` eff) | Normal continuous UPS load (no boost overload required) |
| **Charge Mode (Bus → Battery)** | `18.0 V – 30.0 V` mains source (`3.0 – 8.0 A` ideal; `3.16 – 8.42 A` @ `95%` eff) | **`5.0 A` CC** up to **`27.6 V` float** / **`28.8 V` boost CV** (`144 W` max) | External Loop 4 CV clamp (LM51770 has no internal `VIN` CV loop, Table 4-1, p.3) |
| **Starting Simulation Fidelity** | Ideal voltage source / ideal load | Ideal battery source + series `R_bat` | Ideal switches, ideal `L`, `C_IN`, `C_OUT`, `R_CS`, `R_ISNS` |

### 1.2 Bidirectional Duality: Power-Flow Ratio (`M_pwr`) vs. IC Bridge Ratio (`M_IC`)

A subtle but critical property of synchronous 4SBB controllers in forced-PWM (CCM) bidirectional operation is that **the active switching topology (Buck, Buck-Boost, or Boost) is governed strictly by the static port-voltage ratio seen by the IC (`M_IC = V_OUT / V_IN`), NOT by the direction of power flow!**

Under our recommended **Orientation A (`VIN = V_BAT`, `VOUT = V_BUS`)**:
- **Power-flow conversion ratio:** $M_{\text{pwr}} = V_{\text{dst}} / V_{\text{src}}$ ($V_{\text{BUS}} / V_{\text{BAT}}$ in Discharge; $V_{\text{BAT}} / V_{\text{BUS}}$ in Charge).
- **IC bridge voltage ratio:** $M_{\text{IC}} = V_{\text{OUT}} / V_{\text{IN}} = V_{\text{BUS}} / V_{\text{BAT}}$ in **both** directions.
- Therefore, when charging a `28.8 V` battery from an `18.0 V` mains bus (**power step-up**, $M_{\text{pwr}} = 1.600$), the LM51770 sees $V_{\text{OUT}} < V_{\text{IN}}$ ($M_{\text{IC}} = 0.625$) and runs in **IC Buck topology with negative inductor current** (switching the `HO1/LO1` buck half-bridge while holding `HO2 = ON` continuously!). Conversely, when charging an `18.0 V` battery from a `30.0 V` mains bus (**power step-down**, $M_{\text{pwr}} = 0.600$), the LM51770 sees $M_{\text{IC}} = 1.667$ and runs in **IC Boost topology with negative inductor current** (switching `HO2/LO2` while holding `HO1 = ON` continuously).

### 1.3 LM51770 3-State Switching Scheme & Pin Mapping

Per Section 8.3.2 (p.22–23), LM51770 modulates all three operating regions using three active bridge states:

| Gate Pin (Pin #) | Position | `Fig 8-1` Label (p.22) | `Fig 9-1` / Sec 9.2 Label (p.44, 48) | State I (Boost Mag) | State II (Pass-Through / Buck Mag / Boost Demag) | State III (Buck Demag) |
|---|---|---|---|---|---|---|
| **`HO1` (Pin 34)** | Buck HS (`VIN`–`SW1`) | `Q1` | `Q1 (QH1)` | **ON** | **ON** | OFF |
| **`LO1` (Pin 32)** | Buck LS (`SW1`–`PGND`) | `Q2` | `Q2 (QL1)` | OFF | OFF | **ON** |
| **`LO2` (Pin 29)** | Boost LS (`SW2`–`PGND`) | `Q3` *(swapped!)* | `Q4 (QL2)` | **ON** | OFF | OFF |
| **`HO2` (Pin 27)** | Boost HS (`SW2`–`VOUT`) | `Q4` *(swapped!)* | `Q3 (QH2)` | OFF | **ON** | **ON** |

> **Datasheet Ambiguity Flag:** TI's `Fig 8-1` (p.22) labels the boost low-side FET `Q3` and boost high-side `Q4`, whereas `Fig 9-1` (p.44) and Sec 9.2.2.11 (p.48–49) swap them (`Q3 = QH2`, `Q4 = QL2`). Throughout `4sbb`, all code, IR nets, and documentation MUST refer to switches exclusively by **gate pin name (`HO1`, `LO1`, `LO2`, `HO2`)** or explicit role (`QH1`, `QL1`, `QL2`, `QH2`).

- **Pure Boost ($M_{\text{IC}} > M_{\text{BB,hi}}$):** Cycles `State I → State II` (`HO1 = 1` continuously; $I_{L,\text{avg}} \equiv I_{\text{VIN}}$ exactly, regardless of efficiency $\eta$).
- **Pure Buck ($M_{\text{IC}} < M_{\text{BB,lo}}$):** Cycles `State II → State III` (`HO2 = 1` continuously; $I_{L,\text{avg}} \equiv I_{\text{VOUT}}$ exactly, regardless of efficiency $\eta$).
- **3-State Buck-Boost ($M_{\text{BB,lo}} \le M_{\text{IC}} \le M_{\text{BB,hi}}$):** Cycles `State II → State I → State III` every switching period (peak current sampled at the end of State I, Sec 8.3.2.3, p.23). Entered whenever boost $t_{\text{on}} < t_{\text{on,min(boost)}}$ or buck $t_{\text{off}} < t_{\text{off,min(buck)}}$ (`eq_u7`, `Fig 6-12` & `Fig 6-13`, p.16–17):

$$M_{\text{BB,lo}} = 1 - t_{\text{off,min(buck)}} \cdot f_{\text{SW}}, \qquad M_{\text{BB,hi}} = \frac{1}{1 - t_{\text{on,min(boost)}} \cdot f_{\text{SW}}} \qquad (\text{eq\_u7})$$

| `f_SW` | `t_on,min(boost)` (`Fig 6-12`) | `t_off,min(buck)` (`Fig 6-13`) | Buck-Boost Band `M_IC = V_OUT / V_IN` | `V_BAT` BB Band at `V_BUS = 24.0 V` |
|---|---|---|---|---|
| `100 kHz` | `440 ns` | `500 ns` | `[0.9500, 1.0460]` | `22.94 V – 25.26 V` |
| **`200 kHz`** | **`300 ns`** | **`355 ns`** | **`[0.9290, 1.0638]`** | **`22.56 V – 25.83 V`** |
| `300 kHz` | `235 ns` | `290 ns` | `[0.9130, 1.0758]` | `22.31 V – 26.29 V` |
| `400 kHz` | `195 ns` | `250 ns` | `[0.9000, 1.0846]` | `22.13 V – 26.67 V` |

### 1.4 Complete 16-Corner Operating Map (Orientation A, `f_SW = 200 kHz`)

Sign convention: positive current flows **Battery (`VIN`) → Inductor → DC Bus (`VOUT`)** (Discharge); negative current flows **DC Bus → Battery** (Charge). Both **ideal lossless** ($\eta = 100\%$) and **realistic design** ($\eta = 95\%$, matching TI `Eq 22`) averages are shown; `D_HO1`/`D_LO2` columns list ideal ($\eta = 100\%$) duties, while `95%`-efficiency Buck-Boost `I_L,avg` accounts for duty shift under losses (in `C10`, `D_HO1 = 0.929` holds as `D_LO2` drops `0.108 → 0.061 > 0.060` min boost on-time, keeping `I_L,avg = -5.38 A`; in `C3`/`C5`, `D_LO2` clamps at the `0.060` floor [`300 ns · 200 kHz`], shifting `D_HO1` from `0.929 → 0.893` so `I_L,avg = -5.00/0.893 = -5.263/0.940 = -5.60 A`). Note exact charge balance: $I_{L,\text{avg}} = I_{\text{VOUT}}$ in Pure Buck and $I_{L,\text{avg}} = I_{\text{VIN}}$ in Pure Boost regardless of $\eta$, whereas in 3-State Buck-Boost $I_{L,\text{avg}} = I_{\text{VIN}} / D_{\text{HO1}} = I_{\text{VOUT}} / (1 - D_{\text{LO2}})$ rises by $\approx 7.6\%$ above port current due to `State III` off-time!

| ID | Operating Corner | `V_BAT` (`VIN`) | `V_BUS` (`VOUT`) | `M_pwr` | `M_IC` | IC Regime (`200 kHz`) | `P_dst` | `I_BAT` (ideal / `95%`) | `I_BUS` (ideal / `95%`) | `I_L,avg` (ideal / `95%`) | `D_HO1` | `D_LO2` |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| **D1** | **Discharge Max Boost (Low Bat)** | `18.0 V` | `24.0 V` | `1.333` | `1.333` | **Boost** | `480 W` | `+26.67 / +28.07 A` | `+20.00 / +20.00 A` | **`+26.67 / +28.07 A`** | `1.000` | `0.250` |
| **D2** | **Discharge Nominal (`1:1` BB)** | `24.0 V` | `24.0 V` | `1.000` | `1.000` | **Buck-Boost** | `480 W` | `+20.00 / +21.05 A` | `+20.00 / +20.00 A` | `+21.53 / +22.66 A` | `0.929` | `0.071` |
| **D3** | **Discharge Float Bat (Buck)** | `27.6 V` | `24.0 V` | `0.870` | `0.870` | **Buck** | `480 W` | `+17.39 / +18.31 A` | `+20.00 / +20.00 A` | `+20.00 / +20.00 A` | `0.870` | `0.000` |
| **D4** | **Discharge Max Bat (Deep Buck)** | `30.0 V` | `24.0 V` | `0.800` | `0.800` | **Buck** | `480 W` | `+16.00 / +16.84 A` | `+20.00 / +20.00 A` | `+20.00 / +20.00 A` | `0.800` | `0.000` |
| D5* | *Ext. Boundary (`18 V → 30 V`)* | `18.0 V` | `30.0 V` | `1.667` | `1.667` | Boost | `600 W` | `+33.33 / +35.09 A` | `+20.00 / +20.00 A` | `+33.33 / +35.09 A` | `1.000` | `0.400` |
| D6* | *Ext. Boundary (`30 V → 18 V`)* | `30.0 V` | `18.0 V` | `0.600` | `0.600` | Buck | `360 W` | `+12.00 / +12.63 A` | `+20.00 / +20.00 A` | `+20.00 / +20.00 A` | `0.600` | `0.000` |
| **C1** | **Charge Low Mains → Max Bat** | `28.8 V` | `18.0 V` | `1.600` | `0.625` | **Buck** *(rev)* | `144 W` | `-5.00 / -5.00 A` | `-8.00 / -8.42 A` | **`-8.00 / -8.42 A`** | `0.625` | `0.000` |
| **C2** | **Charge Low Mains → Float Bat** | `27.6 V` | `18.0 V` | `1.533` | `0.652` | **Buck** *(rev)* | `138 W` | `-5.00 / -5.00 A` | `-7.67 / -8.07 A` | `-7.67 / -8.07 A` | `0.652` | `0.000` |
| **C3** | **Charge Low Mains → Low Bat** | `18.0 V` | `18.0 V` | `1.000` | `1.000` | **Buck-Boost** | `90 W` | `-5.00 / -5.00 A` | `-5.00 / -5.26 A` | `-5.38 / -5.60 A` | `0.929` | `0.071` |
| **C4** | **Charge Nom Mains → Low Bat** | `18.0 V` | `24.0 V` | `0.750` | `1.333` | **Boost** *(rev)* | `90 W` | `-5.00 / -5.00 A` | `-3.75 / -3.95 A` | `-5.00 / -5.00 A` | `1.000` | `0.250` |
| **C5** | **Charge Nom Mains → Nom Bat** | `24.0 V` | `24.0 V` | `1.000` | `1.000` | **Buck-Boost** | `120 W` | `-5.00 / -5.00 A` | `-5.00 / -5.26 A` | `-5.38 / -5.60 A` | `0.929` | `0.071` |
| **C6** | **Charge Nom Mains → Float Bat** | `27.6 V` | `24.0 V` | `1.150` | `0.870` | **Buck** *(rev)* | `138 W` | `-5.00 / -5.00 A` | `-5.75 / -6.05 A` | `-5.75 / -6.05 A` | `0.870` | `0.000` |
| **C7** | **Charge Nom Mains → Max Bat** | `28.8 V` | `24.0 V` | `1.200` | `0.833` | **Buck** *(rev)* | `144 W` | `-5.00 / -5.00 A` | `-6.00 / -6.32 A` | `-6.00 / -6.32 A` | `0.833` | `0.000` |
| **C8** | **Charge Max Mains → Low Bat** | `18.0 V` | `30.0 V` | `0.600` | `1.667` | **Boost** *(rev)* | `90 W` | `-5.00 / -5.00 A` | `-3.00 / -3.16 A` | `-5.00 / -5.00 A` | `1.000` | `0.400` |
| **C9** | **Charge Max Mains → Float Bat** | `27.6 V` | `30.0 V` | `0.920` | `1.087` | **Boost** *(rev)* | `138 W` | `-5.00 / -5.00 A` | `-4.60 / -4.84 A` | `-5.00 / -5.00 A` | `1.000` | `0.080` |
| **C10** | **Charge Max Mains → Max Bat** | `28.8 V` | `30.0 V` | `0.960` | `1.042` | **Buck-Boost** | `144 W` | `-5.00 / -5.00 A` | `-4.80 / -5.05 A` | `-5.38 / -5.38 A` | `0.929` | `0.108` |

*\*Corners D5/D6 represent theoretical programmable-bus extremes outside normal fixed `24.0 V` UPS regulation; component sizing uses the normal rated envelope `D1–D4` and `C1–C10`, while checking `V_BUS = 30 V` for `Eq 13` slope limit and voltage ratings.*

### 1.5 Worst-Case Stress Corners Summary

| Stress Metric | Worst-Case Corner | Value (`f_SW = 200 kHz, L = 4.7 µH`) | Governing TI Equation / Spec |
|---|---|---|---|
| **Max Average Inductor Current `I_L,avg`** | **D1** (`18 V → 24 V @ 20 A`) | `+26.67 A` (ideal) / **`+28.07 A`** (`95%` eff) | `Eq 22` (p.46) |
| **Max Peak Inductor Current `I_L,peak`** | **D1** (`18 V → 24 V @ 20 A`) | `+29.06 A` (ideal) / **`+30.46 A`** (`95%` eff) | `Eq 21–23` (p.46) |
| **Max Reverse (Charge) Inductor Current** | **C1** (`18 V bus → 28.8 V bat @ 5 A`) | `-8.00 A` (ideal) / **`-8.42 A`** (`95%` eff) | Reverse Buck charge balance |
| **Max Peak-to-Peak Ripple `ΔI_L`** | **C8** (`30 V bus → 18 V bat`, Boost) | **`7.66 A`** (`5.11 A` in `D4`, `4.79 A` in `D1`) | `ΔI_L = 18(1 - 18/30)/(Lf)` |
| **Lowest (Worst) RHP Zero `f_RHP`** | **D1** (`18 V → 24 V @ 20 A`, `R_OUT = 1.2 Ω`) | **`22.86 kHz`** (vs `76.19 kHz` in `C1` charge!) | `Eq 7 / 42` (p.31, 49) |
| **Max Output Cap RMS Current `I_COUT(RMS)`** | **D1** (`18 V → 24 V @ 20 A`) | **`11.55 A`** | `Eq 26` (p.47) |
| **Max Input Cap RMS Current `I_CIN(RMS)`** | **D4** (`30 V → 24 V @ 20 A`, `D = 0.80`) | **`8.00 A`** (`10.0 A` theoretical at `D = 0.5`) | `Eq 29` (p.47) |
| **Worst `R_ISNS` Differential Voltage** | **D1** (`28.07 A` forward through `10 mΩ`) | **`+280.7 mV`** (`7.88 W`!) — **See Sec 2.2** | Rec Max `55 mV` (p.8), Abs `±300 mV` (p.7) |

---

## Section 2: Port Orientation Analysis (`VIN = Battery` vs. `VIN = DC Bus`)

### 2.1 Side-by-Side Datasheet-Grounded Comparison Matrix

| Engineering Criterion | **Orientation A: `VIN = Battery`, `VOUT = DC Bus`** *(TI Sec 9.3.1, Fig 9-16/9-17)* | **Orientation B: `VIN = DC Bus`, `VOUT = Battery`** | Winner |
|---|---|---|---|
| **1. UPS `24.0 V / 20 A` Bus Regulation Accuracy** | **Native internal `FB` voltage loop** (`V_REF = 1.00 V ±1%`, `gm_EA = 600 µS`, p.11–12). Regulates `V_BUS = 24.0 V` directly with zero external loop complexity. | **No native `VIN` voltage loop!** (`Table 4-1`, p.3: *"Input voltage regulation: with external circuit"*). Mission-critical `20 A` UPS bus would rely on an external op-amp overriding `COMP`! | **A (Decisive)** |
| **2. Battery Black-Start into Dead `0 V` DC Bus** | **Native & effortless:** Battery (`18–30 V`) powers `VIN` directly (`V(VIN) > 3.4 V` satisfies `VDET` p.9–10/42), powers `VCC` LDO, and soft-starts `V_BUS` from `0 V → 24.0 V` via `C_SS`. | **BLOCKER / FAILS:** When DC Bus is `0 V`, `V(VIN) = 0 V < V_VDET (3.4 V)` and `V(EN/UVLO) = 0 V` — the IC **cannot start** without an external diode-OR startup bootstrap rail from the battery into `VIN` & `EN/UVLO`! | **A (Fatal for B)** |
| **3. Mains-Loss Switchover Latency (Charge → Discharge)** | **Sub-millisecond hardware continuity:** Mains present holds `SS/ATRK = 0.65 V` (or `V_BUS > 24 V` naturally keeps `COMP < 0.745 V`). When mains drops below `24 V` (and `SS/ATRK` releases), the native `FB` loop immediately swings `COMP` positive to hold `24.0 V` without stopping PWM. | Requires external `V_BUS` comparator + external `V_BUS` CV op-amp to wake up and drive `COMP` negative while fighting the internal `FB` loop (which is trying to hold `V_BAT = 27.6 V`!). High risk of `V_BUS` brown-out dip during handover. | **A (Decisive)** |
| **4. `5 A` CC Charge vs. `20 A` Discharge Limit (`ISNSP/ISNSN`)** | **`SYNC = LOW` at startup latches negative average limit** (p.6, 29, 34–35): regulates `-5.0 A` CC charging accurately (`49.0–51.7 mV` @ 25 °C, `≈ ±3%`), while leaving `+20 A` forward discharge completely unimpeded (protected by `CSA/CSB` peak OCP at `50 A` typ). *Caveat: `R_ISNS` forward stress at `28.1 A` — solved in Sec 2.2.* | **`SYNC = HIGH` latches positive average limit** for `+5.0 A` CC charging. Forward `5 A` works natively, and `-20 A` reverse discharge is unimpeded by `IMONOUT`, **but** faces the exact same `28.1 A` (`-280.7 mV`) shunt stress in reverse discharge PLUS lacks `V_BUS` CV! | **A (Tie on shunt; A wins on loop)** |
| **5. Battery CV Regulation (`27.6 V` Float / `28.8 V` Boost)** | Requires simple external **Loop 4** `V_BAT` CV op-amp + diode pulling **UP** on `COMP` (TI `Fig 9-16/9-17`, p.54–56). Battery CV is slow (tens of milliseconds, `5 A` max), easy to stabilize, and easily switches `27.6 V ↔ 28.8 V` externally. | Native `FB` regulates `V_BAT` directly (`±1%`), **but** swapping `27.6 V ↔ 28.8 V` still needs `SS/ATRK`/`DTRK` or a switched FB tap, and forces the *fast `480 W / 20 A` bus loop* to be external! | **A (Right loop is native)** |
| **6. `OVP1` Behavior at `30 V` Rail (`125%` of `24 V`)** | At `V_BUS = 30 V` during mains charging (`V_FB = 1.25 V > 1.10 V`), `OVP1` asserts `nFLT = LOW` after `10 µs`, **but does NOT stop switching** (Sec 8.3.15, p.36–37 verbatim: *"The converter maintains in regulation even the OVP1 threshold triggers"*). `OVP2` is at `83.5 V` (p.12). | At `V_BAT = 30 V` against `27.6 V` float `FB`, `V_FB = 1.087 V` (borderline against `107%` `OVP1` min, p.12); `nFLT` is also benign. | **Tie (Both safe)** |
| **7. `BIAS` / `VMAX` LDO Efficiency (p.9, 26)** | Tie `BIAS = V_SYS (V_BUS)` (`18–30 V < 42 V` rec max, p.8). Internal `VMAX` (`6.5 V` threshold) automatically selects `min(V_BAT, V_BUS)` to power the `5 V` `VCC` LDO — **minimizing IC LDO heat across all corners!** | Tie `BIAS = V_BAT` (`18–30 V < 42 V`). Same `VMAX` benefit, **except** if `V_BUS = 0 V` at black-start, `V(VIN)` still fails `VDET`. | **A (Cleaner)** |
| **8. `CSA/CSB` Peak Current Sense (`HB1`-Powered)** | Senses inductor current on the `SW1` (battery) side where `I_L,max = +28.07 A` in Boost discharge (`D1`); `HB1` is always refreshed via cross-bridge bootstrap sharing (Sec 8.3.18, p.39). | Identical `CSA/CSB` capability on `SW1` side (`±50 mV` bidirectional, p.11). | **Tie** |
| **9. `EN/UVLO` Battery Deep-Discharge Cutoff** | **`EN/UVLO` divider on `VIN = V_BAT`** natively protects the battery against deep discharge (`V_on = 17.63 V`, `V_off = 16.45 V` via `Eq 1/30`). | `EN/UVLO` senses `V_BUS`, so a mains dropout below `16.5 V` would **shut down the entire UPS** instead of switching to battery backup! | **A (Fatal for B)** |

### 2.2 Deep Dive on Orientation A's Three System-Level Design Requirements

Choosing **Orientation A (`VIN = Battery`, `VOUT = DC Bus`, `BIAS = V_SYS`)** is an open-and-shut engineering win — Orientation B fails both **black-start into a dead bus** and **UVLO behavior during mains dropout**, and puts the fast `480 W` UPS bus loop outside the IC. However, Orientation A introduces three concrete design details that we must engineer explicitly:

#### Requirement A1 — Solving `R_ISNS` Forward Stress (`+280.7 mV` / `7.88 W`) During `20 A` Discharge
Placing `R_ISNS` on the battery (`VIN`) port guarantees true constant-current `I_BAT = 5.0 A` charging across all `V_BUS` and `V_BAT` combinations. (Placing `R_ISNS` on `V_BUS` would regulate *bus* current instead, causing `I_BAT` to swing from `3.1 A` to `8.3 A` as `V_BUS/V_BAT` varies!)

However, the `4:1` discharge-to-charge current asymmetry (`28.07 A` max discharge vs `5.0 A` charge) creates a major hardware constraint on `R_ISNS`:

| Shunt Sizing Strategy | `R_ISNS` | `V_ISNS` @ `-5 A` Charge | `V_ISNS` @ `+28.07 A` Discharge (`D1`) | `P_shunt` @ `D1` | Compliance vs TI Limits (`55 mV` Rec / `±300 mV` Abs) | Recommended Usage |
|---|---:|---:|---:|---:|---|---|
| **Option 1: Native Direct Shunt** | **`10.0 mΩ`** | **`-50.0 mV`** (exact TI `ΔV_ISNS`) | **`+280.7 mV`** (`+266.7 mV` ideal) | **`7.88 W`** (`7.11 W` ideal) | Exceeds `55 mV` rec op (`5.1×`); `93.6%` of `±300 mV` abs max! | **Ideal SIMBA Baseline ONLY** (validates native LM51770 `SYNC=LOW` negative CC loop directly) |
| **Option 2: Low-Loss Shunt + External `5×` CC Loop** *(Production HW)* | **`2.0 mΩ`** | `-10.0 mV` (amplified `5×` → `-50 mV` or direct CC op-amp into `COMP`) | **`+56.1 mV`** (`+53.3 mV` ideal) | **`1.58 W`** (`1.42 W` ideal) | **Compliant!** (`5.3×` below abs max; `≈` rec op max) | **Recommended Production Hardware** (also cuts power loss by `6.3 W` = `+1.3%` efficiency!) |
| **Option 3: `2.0 mΩ` + `IMON` Monitor Mode (`gm = 1 mS`)** | **`2.0 mΩ`** | `I_IMON = 10 µA` (`V_IMON` across `100 kΩ` = `1.0 V`) | `+56.1 mV` | `1.58 W` | Compliant, but `IMON` offset (`±1 mV` max @ `25 °C` = `±10%` of `10 mV`; `1–8.1 µA` at `5 mV` over `-40..125 °C`, p.11) degrades low-signal accuracy vs a dedicated zero-drift INA | Secondary alternative (verify full-temp accuracy if used) |

**Engineering Decision:** In `4sbb`, we model **`R_ISNS = 10.0 mΩ`** as the default **Ideal SIMBA Baseline** so we thoroughly verify LM51770's built-in `ISNSP/ISNSN/IMONOUT` (`SYNC = LOW`) negative current-limit engine, while keeping `r_isns_ohm` and `ext_cc_loop_enable` parameterized in `spec.star` so Option 2 (`2.0 mΩ` + external `5×` INA CC loop) can be toggled cleanly for hardware-accurate verification.

#### Requirement A2 — Charging Across Low Mains (`18.0 V ≤ V_BUS < 24.0 V`) via `SS/ATRK`
In a standard `24.0 V` backup converter (`Fig 9-16`, p.54), charging only happens naturally when the mains supply sits *above* the backup target (e.g. `V_BUS = 24.5–30.0 V > 24.0 V`, forcing `V_FB > 1.00 V` so the EA sinks `COMP` toward `0.240 V`, driving reverse/charging current until `IMONOUT` caps `I_BAT = -5.0 A`).

In our confirmed QUINT4-UPS envelope, **mains input can drop down to `18.0 V` while still charging the battery!** If `V_REF,eff` remained at `1.00 V` (`V_BUS,target = 24.0 V`), an `18.0 V` mains rail would produce `V_FB = 0.75 V < 1.00 V`, causing the LM51770 to **discharge** the battery into the `18 V` mains!

LM51770 solves this cleanly via its built-in **analog tracking input `SS/ATRK` (Pin 16, Sec 8.3.9, `Fig 8-16`, p.31–32)**:
- The internal error amplifier selects $V_{\text{REF,eff}} = \min(V_{\text{REF}} = 1.00\text{ V},\; V_{\text{SS/ATRK}},\; V_{\text{DTRK,LPF}})$.
- **Mains-Present (`CHARGE` mode):** The UPS supervisory detector (or MCU DAC / `DTRK` PWM at `D = 0.65`, `eq_u4`, p.32) clamps `SS/ATRK` to **`0.65 V`** → effective bus regulation target drops to **`15.6 V`** (`< 18.0 V` min mains!). Thus for *every* mains voltage `18.0–30.0 V`, `V_FB ∈ [0.75 V, 1.25 V] > 0.65 V`, the EA cleanly drives `COMP` below `0.745 V`, and LM51770 charges the battery smoothly at `-5.0 A` CC across `18–30 V`!
- **Mains-Lost (`DISCHARGE` / Backup mode):** The supervisory clamp releases `SS/ATRK` (which charges quickly or switches cleanly via `DTRK`/analog mux to `> 1.00 V`), restoring `V_REF,eff = 1.00 V` (`V_BUS = 24.0 V`) immediately. (Note: if `C_SS = 22 nF` is on `SS/ATRK`, pulling it down to `0.65 V` means releasing it with `10 µA` internal `I_SS` takes $\Delta t = C_{\text{SS}}(1.00 - 0.65)/10\ \mu\text{A} = 0.77\text{ ms}$; using **`DTRK` (Pin 10, `35 kHz` LPF, `τ ≈ 4.5 µs`)** or an active pull-up to `1.2 V` on `SS/ATRK` eliminates even that `0.77 ms` ramp for **sub-`50 µs` UPS failover**!)

#### Requirement A3 — External Battery CV Loop (`Loop 4`) Polarity & `Fig 9-17` Correction
Because LM51770 has no internal `VIN` CV loop (`Table 4-1`, p.3), battery overcharge protection at **`27.6 V` (float)** or **`28.8 V` (boost)** uses an external `V_BAT` CV error amplifier wired to `COMP` (Pin 18), following TI Sec 9.3.1 (`Fig 9-16` / `Fig 9-17`, p.54–56):
- **Polarity physics (`eq_u8`, `Fig 8-15`, p.31):** $I_{L,\text{peak}} = \frac{V_{\text{COMP}} - V_{\text{COMP,CL0}}}{A_{\text{CS}} R_{\text{CS}}}$ where $V_{\text{COMP,CL0}} \approx 0.745\text{ V}$. Charging is **negative** current ($V_{\text{COMP}} < 0.745\text{ V}$). As `V_BAT` rises to its target (`27.6 V` or `28.8 V`), Loop 4 must **PULL UP on `COMP`** (toward `0.745 V`) through a forward-biased blocking diode (`Anode` on op-amp output, `Cathode` on `COMP`, overriding the EA's `150 µA` sink current) to taper charging current smoothly to `0 A`!
- **Datasheet Caution (`Fig 9-17`, p.56):** The simplified schematic in TI's `Fig 9-17` shows the `V_IN` divider on the op-amp's non-inverting `+` input (correct for pull-up polarity!), *but* draws its feedback RC network back to the `+` input (which would create positive feedback in SPICE/SIMBA!). In our `4sbb` model and circuit, we implement Loop 4 properly as a **compensated non-inverting transconductance/difference error amplifier** (e.g., inverting `V_BAT` integrator followed by unity inverter, OR a true OTA sourcing current $I_{\text{CV}} = g_{m,\text{CV}}(V_{\text{BAT,fb}} - V_{\text{ref,CV}})$ through an ideal diode into `COMP`, with RC pole-zero stabilization to `AGND`), guaranteeing unconditionally stable negative feedback during CC→CV handover!
- **Dual Target (`27.6 V` Float / `28.8 V` Boost):** Using a `1.00 V` precision reference (or `2.5 V` TL431), best E96 dividers for `1.00 V` reference are `107 kΩ / 4.02 kΩ` → **`27.617 V` (`+0.06%`)** and `115 kΩ / 4.12 kΩ` → **`28.913 V` (`+0.39%`)** (or switching a parallel trim resistor on the lower leg).

---

## Section 3: Switching Frequency (`f_SW`) Selection & Exact TI Datasheet Sizing

### 3.1 Critical Constraint Analysis: Why `Eq 14` Constrains Low-Frequency `L`

Before comparing candidate switching frequencies (`100`, `200`, `300`, `400 kHz` — all within LM51770's `100 kHz – 1.8 MHz` recommended range, p.8), evaluate the peak current sense and internal slope-compensation constraints at worst-case discharge corner **D1** (`V_IN,min = 18.0 V`, `V_OUT = 24.0 V`, `I_OUT = 20.0 A`, `D_MAX = 1 - 18/24 = 0.25`, `η = 95%`):

1. **Maximum average inductor current (`Eq 22`, p.46):**
   $$I_{\text{IN,AVG(MAX)}} = \frac{V_{\text{OUT}} \cdot I_{\text{OUT}}}{\eta \cdot V_{\text{IN,MIN}}} = \frac{24.0 \times 20.0}{0.95 \times 18.0} = \mathbf{28.07\text{ A}} \quad (\text{ideal lossless: } 26.67\text{ A})$$
2. **Peak inductor current & `R_CS` upper bound (`Eq 23`, p.46):** With ~`17–20%` ripple (`ΔI_L ≈ 4.8–5.5 A`), $I_{L,\text{peak}} = 28.07 + \Delta I_L/2 \approx 30.5\text{ A}$. Using LM51770's worst-case full-temperature threshold `V_th+(CSB-CSA) min = 42.5 mV` (p.11) and TI's `1.2×` margin factor:
   $$R_{\text{CS}} \le \frac{42.5\text{ mV}}{30.46\text{ A} \times 1.2} = \mathbf{1.163\text{ m}\Omega} \implies \text{Select standard } \mathbf{R_{\text{CS}} = 1.00\text{ m}\Omega}$$
   This sets cycle-by-cycle peak OCP at `42.5 A` min / `50.0 A` typ / `57.5 A` max (`1.40×` to `1.89×` above `30.5 A` peak).
3. **Slope-compensation quotient limits (`Eq 13` p.32 & `Eq 14` p.33):**
   $$100\text{ Hz} < \frac{R_{\text{CS}}}{L} < 8000\text{ Hz} \quad (\text{Eq 14}), \qquad \frac{R_{\text{CS}}}{L} < \frac{1.0\text{ V} \cdot f_{\text{SW}}}{10 \cdot V_{\text{O}}} \quad (\text{Eq 13})$$
   Substituting **`R_CS = 1.0 mΩ`** into **`Eq 14`** yields an **absolute hard inductance ceiling of `L < 10.0 µH`!**
   - At `f_SW = 100 kHz`, choosing a textbook `15 µH` inductor gives `R_CS/L = 66.7 Hz` (**FAILS `Eq 14`**). Even `10 µH` sits on the zero-margin `100.0 Hz` edge, forcing `L ≤ 8.2 µH` (`122.0 Hz`, only `22%` margin above the floor) while cutting `f_RHP` to `13.1 kHz`!

### 3.2 Quantitative 4-Frequency Comparison Table (`R_CS = 1.0 mΩ`, `D1–D4` & `C1–C10`)

All numbers below were independently computed and verified in Python against [datasheets/lm51770/structured/equations.json](file:///D:/projects/digital-control/4sbb/datasheets/lm51770/structured/equations.json). Gate-drive LDO power assumes four `35 nC` MOSFETs switching in worst-case Buck-Boost (`4 × 35 nC × f_SW + 1.8 mA` $I_Q$) fed from `24 V` / `30 V` (`V_VCC = 5.0 V`, `R_θJA = 33.6 °C/W`, p.8). SIMBA runtime estimates scale linearly from `buck-ocp`'s verified `100 kHz` closed-loop benchmarks (`13–19 s` for `56,000` switching cycles at `dt = 5 ns`, `~2–4 s` for `10,000` cycles with event-driven predictive stepping).

| Metric / TI Equation | `100 kHz` *(Feasible `8.2 µH`)* | **`200 kHz` [RECOMMENDED]** | `300 kHz` *[Runner-Up]* | `400 kHz` |
|---|---:|---:|---:|---:|
| **`R_RT` exact / E96 (`Eq 2 / 18`, p.27, 45)** | `302.4 kΩ` / `301 kΩ` (`100.5 kHz`) | **`150.9 kΩ` / `150 kΩ` (`201.2 kHz`)** | `100.4 kΩ` / `100 kΩ` (`301.2 kHz`) | `75.14 kΩ` / `75.0 kΩ` (`400.8 kHz`) |
| **Target `L_BOOST` 20% rip (`Eq 20`, p.46)** | `8.44 µH` | **`4.22 µH`** | `2.81 µH` | `2.11 µH` |
| **Selected Standard `L`** | `8.2 µH` *(15 µH fails Eq 14!)* | **`4.7 µH`** | `3.3 µH` | `2.2 µH` |
| **`ΔI_L,boost` @ `D1` (`Eq 21`, p.46)** | `5.49 A` (`19.6%`) | **`4.79 A` (`17.1%`)** | `4.55 A` (`16.2%`) | `5.11 A` (`18.2%`) |
| **`ΔI_L,buck` (`D4`) / `ΔI_L,chg,max` (`C8`)** | `5.85 A` / `8.78 A` | **`5.11 A` / `7.66 A`** | `4.85 A` / `7.27 A` | `5.45 A` / `8.18 A` |
| **Worst `I_L,peak` (`D1`, `95%` eff)** | `30.81 A` | **`30.46 A`** | `30.34 A` | `30.63 A` |
| **`R_CS,max` (`Eq 23`, p.46) / Selected `R_CS`** | `1.149 mΩ` / `1.0 mΩ` | **`1.163 mΩ` / `1.0 mΩ`** | `1.167 mΩ` / `1.0 mΩ` | `1.156 mΩ` / `1.0 mΩ` |
| **`R_CS / L` vs `Eq 14` `(100, 8000)` Hz** | `122.0 Hz` *(tight: `1.22×` floor)* | **`212.8 Hz` (`2.13×` margin — PASS)** | `303.0 Hz` (`3.03×` — PASS) | `454.5 Hz` (`4.55×` — PASS) |
| **`Eq 13` Upper Bound (`@ 24 V` / `@ 30 V`)** | `< 416.7` / `< 333.3 Hz` (`2.7×`) | **`< 833.3` / `< 666.7 Hz` (`3.1×`)** | `< 1250` / `< 1000 Hz` (`3.3×`) | `< 1667` / `< 1333 Hz` (`2.9×`) |
| **`R_SLOPE` nom (`Eq 12/25`) / `0.78×` E96** | `410 kΩ` / `316 kΩ` | **`235 kΩ` / `182 kΩ`** | `165 kΩ` / `130 kΩ` | `110 kΩ` / `86.6 kΩ` |
| **`C_DIFF` (`Eq 16`, `R_DIFF = 10 Ω`, p.33)** | `350 pF` (`330 pF` std) | **`239 pF` (`220 pF` std)** | `187 pF` (`180 pF` std) | `155 pF` (`150 pF` std) |
| **Selected `C_OUT` / `C_IN`** | `470 µF` / `330 µF` | **`330 µF` / `220 µF`** | `220 µF` / `150 µF` | `220 µF` / `150 µF` |
| **`ΔV_COUT,cap` @ `D1` (`Eq 28`, p.47)** | `106.4 mV` (`0.44%`) | **`75.8 mV` (`0.32%`)** | `75.8 mV` (`0.32%`) | `56.8 mV` (`0.24%`) |
| **Boost Pole `f_p1` (`Eq 11/40`) / Buck `f_p1` (`Eq 43`)** | `564.4 Hz` / `282.2 Hz` | **`803.8 Hz` / `401.9 Hz`** | `1205.7 Hz` / `602.9 Hz` | `1205.7 Hz` / `602.9 Hz` |
| **RHP Zero `f_RHP` Discharge (`D1`) / Charge (`C1`)** | `13.10 kHz` / `43.67 kHz` | **`22.86 kHz` / `76.19 kHz`** | `32.55 kHz` / `108.5 kHz` | `48.83 kHz` / `162.8 kHz` |
| **Chosen Crossover `f_BW` (`≤ Eq 8/9/44`)** | `2.50 kHz` *(cap `4.37 kHz`)* | **`4.50 kHz` *(cap `7.62 kHz`)*** | `6.50 kHz` *(cap `10.85 kHz`)* | `10.0 kHz` *(cap `16.28 kHz`)* |
| **`R_C1` (`Eq 46`) / `C_C1` (`Eq 47`) / `C_C2` (`Eq 48`)** | `3.87 kΩ` / `48.6 nF` / `1.65 nF` | **`4.88 kΩ` / `27.0 nF` / `0.72 nF`** | `4.70 kΩ` / `18.7 nF` / `0.52 nF` | `7.22 kΩ` / `12.2 nF` / `0.22 nF` |
| **BB Transition Band (`V_BAT` @ `24 V` Bus)** | `22.94 – 25.26 V` (`2.32 V` wide) | **`22.56 – 25.83 V` (`3.27 V` wide)** | `22.31 – 26.29 V` (`3.98 V` wide) | `22.13 – 26.67 V` (`4.54 V` wide) |
| **IC LDO Power & `ΔT_JA` (`24 V` / `30 V`, BB)** | `0.30 / 0.40 W` (`10 / 13 °C`) | **`0.57 / 0.74 W` (`19 / 25 °C`)** | `0.83 / 1.10 W` (`28 / 37 °C`) | `1.10 / 1.45 W` (`37 / 49 °C`) |
| **SIMBA Cycles per `20 ms` Transient / Est. Runtime** | `2,000` cycles (`~0.8–1.5 s`) | **`4,000` cycles (`~1.5–3.0 s`)** | `6,000` cycles (`~2.3–4.5 s`) | `8,000` cycles (`~3.2–6.0 s`) |

**Why `200 kHz` Is the Decisive Winner:**
1. **`100 kHz` is boxed in by `Eq 14`:** Only `22%` margin above the `100 Hz` floor (`8.2 µH`), bulky magnetics/capacitors, and slow `2.5 kHz` loop bandwidth (`f_RHP = 13.1 kHz`).
2. **`400 kHz` penalizes both silicon & simulation:** Doubles SIMBA switching cycles (and wall-clock time on multi-scenario sweeps) compared to `200 kHz`, widens the lossy 4-FET Buck-Boost transition zone around `24 V` to `4.54 V`, and pushes internal LDO junction rise to **`+49 °C`** at `30 V` (leaving limited thermal headroom in a `60–70 °C` DIN-rail UPS enclosure!).
3. **`200 kHz` hits the Pareto sweet spot:** `2.13×` `Eq 14` margin and `3.13×` `Eq 13` margin, compact standard `4.7 µH` power inductor with healthy `17.1%` ripple (`4.79 A`), `4.5 kHz` crossover (`>5×` below `f_RHP = 22.86 kHz`), low `0.32%` (`75.8 mV`) output ripple, cool `+19/+25 °C` LDO rise, and fast `~1.5–3 s` SIMBA transient runs (`2×` faster than `400 kHz`). **`300 kHz` (`3.3 µH`)** is an excellent runner-up if PCB inductor footprint dominates over LDO thermal margin.

### 3.3 Exact Verified Baseline BOM & Calculations (`f_SW = 200 kHz`, Ideal Baseline)

Every value below is verified verbatim against `datasheets/lm51770/structured/equations.json`:

| RefDes / Parameter | Governing TI Equation (Page) | Exact Formula & Substitution | Calculated Value | Selected Baseline Value | Verification / Actual Result |
|---|---|---|---|---|---|
| **`R_RT`** | `Eq 2` (p.27), `Eq 18` (p.45), `eq_u2` | $((1/200\text{ kHz}) - 20\text{ ns}) \times 30.3\text{ G}\Omega/\text{s}$ | `150.89 kΩ` | **`150 kΩ`** (E96) | `f_SW,act = 201.19 kHz` (`+0.60%`) |
| **`L1`** | `Eq 20` (p.46), `Eq 21` (p.46) | $\frac{18^2(24-18)}{0.2 \cdot 20 \cdot 200\text{k} \cdot 24^2} = 4.22\ \mu\text{H}$ | `4.22 µH` (20% rip) | **`4.7 µH`** (ideal `DCR=0`) | `ΔI_L,boost = 4.79 A` (`17.1%`), `ΔI_L,buck = 5.11 A` |
| **`R_CS`** | `Eq 22–24` (p.46) | $R_{\text{CS}} \le \frac{42.5\text{ mV}}{30.46\text{ A} \times 1.2} = 1.163\text{ m}\Omega$ | `≤ 1.163 mΩ` | **`1.00 mΩ`** | OCP `42.5 / 50.0 / 57.5 A`; `P(Eq 24)=0.66 W`, `P(D1 cont)=0.79 W` |
| **`R_SLOPE`** | `Eq 12` (p.32), `Eq 25` (p.47), `Eq 13–14` | $(4.7\ \mu\text{H} / 1.0\text{ m}\Omega) \times 50\text{ M}\Omega/\text{s} = 235\text{ k}\Omega$ | `235.0 kΩ` nom | **`182 kΩ`** (`0.78×` stronger, like TI's `69.8k/90k`) | `R_CS/L = 212.8 Hz` (`PASS` Eq 13 & Eq 14); stronger slope improves BB noise immunity |
| **`R_DIFF1,2` / `C_DIFF`** | `Eq 16` (p.33) | $\frac{300\text{ ns}}{2\pi \cdot 20 \cdot 10\ \Omega} = 238.7\text{ pF}$ | `10 Ω` / `238.7 pF` | **`10 Ω` / `220 pF`** | `f_c = 36.2 MHz` (`t_on,min = 300 ns`) |
| **`C_OUT` (`V_BUS`)** | `Eq 26–28` (p.47) | $I_{\text{RMS}} = 20\sqrt{24/18 - 1} = 11.55\text{ A}$; $\Delta V_{\text{cap}} = \frac{20 \cdot 0.25}{330\mu \cdot 200\text{k}}$ | `75.8 mV` (`0.32%`) | **`330 µF`** (ideal `ESR=0`) | `ΔV_ESR` = `53.3 mV` at `2 mΩ` in Tier 1 (`Eq 27`) |
| **`C_IN` (`V_BAT`)** | `Eq 29` (p.47) | $I_{\text{RMS}}(D=0.80) = 20\sqrt{0.8 \cdot 0.2} = 8.00\text{ A}$ (`10 A` @ `D=0.5`) | `8.00 A` RMS | **`220 µF`** (ideal `ESR=0`) | Low-impedance battery decoupling |
| **`R_FB,top` / `R_FB,bot`** | `Eq 19` (p.45), `eq_u3`, `Table 9-2` (p.46) | $V_{\text{OUT}} = 1.00(1 + R_{\text{top}}/R_{\text{bot}}) = 24.0\text{ V}$ | `115 kΩ / 5.00 kΩ` *(or TI `71.5 kΩ / 3.11 kΩ`)* | **`115 kΩ` / `4.99 kΩ`** *(E96)* | **`V_OUT = 24.046 V` (`+0.19%`)** *(vs TI E48 `71.5k/3.16k = 23.63 V` `-1.56%`)* |
| **`R_C1` (`R_COMP`)** | `Eq 3` (p.30), `Eq 40–46` (p.49–50) | $f_{\text{p1}}=803.8\text{ Hz}, f_{\text{RHP}}=22.86\text{ kHz}, f_{\text{BW}}=4.50\text{ kHz}$, nominal $V_{\text{OUT}}/V_{\text{REF}}=24.0$; $R_{\text{C1}}=\frac{4.98\text{ k}\Omega}{\sqrt{1+(4.5/22.86)^2}}$ | `4.88 kΩ` (`4882.6 Ω`; `4.89 kΩ` w/ E96 `115k/4.99k`) | **`4.87 kΩ`** (E96) | Matches `Eq 46` within `-0.26%` |
| **`C_C1` (`C_COMP`)** | `Eq 5` (p.30), `Eq 10` (p.31), `Eq 45, 47` (p.50) | $f_{\text{ZC}} = 1.5 \cdot f_{\text{p1}} = 1205.7\text{ Hz}$; $C_{\text{C1}} = \frac{1}{2\pi \cdot 1205.7 \cdot 4882.6}$ | `27.04 nF` (`27.05 nF` at `4.88 kΩ`) | **`27 nF`** | `f_ZC,act = 1210.4 Hz` (`+0.4%`) |
| **`C_C2` (`C_PCOMP`)** | `Eq 6` (p.30), `Eq 48` (p.50) | $f_{\text{pc2}} = 10 \cdot f_{\text{BW}} = 45.0\text{ kHz}$; $C_{\text{C2}} = \frac{1}{2\pi \cdot 45\text{k} \cdot 4882.6}$ | `0.72 nF` | **`680 pF`** | `f_pc2,act = 48.06 kHz` (`10.68× f_BW`) |
| **`R_ISNS`** | `eq_u5` (p.11, 34, 54) | $R_{\text{ISNS}} = \Delta V_{\text{ISNS}} / I_{\text{CHG}} = 50\text{ mV} / 5.0\text{ A}$ | `10.0 mΩ` | **`10.0 mΩ`** *(Ideal baseline)* / **`2.0 mΩ` + ext 5×** *(HW)* | Native `4.90–5.17 A` CC @ 25 °C (`SYNC = LOW`); see Sec 2.2 |
| **`R_IMON` / `C_IMON1,2`** | Sec 8.3.13 (p.35) (`gm_ILIM = 200 µS`) | Current loop `3×–5×` faster than voltage loop (`13.5–22.5 kHz`) | RC network | **`10 kΩ`, `10 nF` // `1 nF`** | `f_z = 1.59 kHz`, `f_p = 15.92 kHz` (verify phase margin in SIMBA) |
| **`R_UVLO,top` / `R_UVLO,bot`** | `Eq 1` (p.27), `Eq 30` (p.48), `eq_u1` | $V_{\text{on}} = 1.25(1+100/7.87) + 100\text{k}\cdot 5\mu\text{A}$ | `17.63 V` on / `16.45 V` off | **`100 kΩ` / `7.87 kΩ`** | `ΔV_hyst(I_UVLO) = 0.50 V`, total hyst `1.185 V` (safely below `18.0 V`) |
| **`C_SS`** | `Eq 15` (p.33), `Eq 31` (p.48) | $C_{\text{SS}} = (10\ \mu\text{A} \times 2.0\text{ ms}) / 1.00\text{ V}$ | `20.0 nF` | **`22 nF`** | `t_SS = 2.20 ms` (clean fast startup for SIMBA transients) |
| **`R_CFG`** | `Table 8-1` (p.14, 38) | R2D #4 / Table 8-1 #5: **DRSS OFF, Hiccup OFF, PSM 10%, Current Limit ON** | `2.74 kΩ` (EC typ) | **`2.74 kΩ`** (`2.66–2.82 kΩ`) | Deterministic `f_SW` for SIMBA; Hiccup OFF mandatory for CC! |
| **`C_VCC` / `C_BST1,2`** | Sec 6.3 (p.8), `Table 9-3` (p.51) | `C_VCC ≥ 10 µF` effective; `C_BST = 0.1 µF` | `≥ 10 µF` / `0.1 µF` | **`47 µF` / `0.1 µF`** | Matches TI reference BOM (`Table 9-3`) |
| **Mode / Sync / DTRK Straps** | Pin Table (p.4–6) | `MODE = VCC` (fPWM for bidirectional CCM!), `SYNC = GND` (neg limit latch) | Hard-strapped | **`MODE=VCC`, `SYNC=AGND`** | `DTRK` driven by `0.65` PWM in charge / `VCC` in discharge (or `SS/ATRK` clamp) |

### 3.4 Documented TI Datasheet Typos Noted During Verification

For audit transparency (and so our `catalog/calculators/lm51770_ti.py` implements exact physics rather than copy-paste typos), four minor inconsistencies in `SNVSCL2A` Rev A were identified and verified against the rendered PDF pages:
1. **`Eq 33` (p.48, `Q_H1` buck conduction loss):** Printed formula retains `(V_OUT/V_IN)^2` copied from boost `Eq 32` instead of `(V_OUT/V_IN)` (`D_buck · I_OUT² · R_DS(on)`).
2. **`Eq 46` (p.50, `R_C1` worked example):** Plugging TI's printed numbers with `g_m,ea = 600 µS` evaluates to `2.89 kΩ`, whereas TI printed `1.9 kΩ` (consistent with an earlier `900 µS` draft silicon value). Our calculator uses the exact EC value **`g_m,ea = 600 µS` (p.12)**.
3. **`Eq 48` (p.50, `C_C2` worked example):** Accompanying prose writes `f_pc2 = 6 kHz`, while the printed result `1.68 nF` actually evaluates `f_pc2 = 50 kHz = 10 × f_bw` (consistent with `Eq 6`, p.30).
4. **Sec 9.2.2.2 (p.45) vs `Table 9-3` (p.51):** Prose quotes `R_RT = 78.7 kΩ` (`382 kHz` per `Eq 18`), whereas `Table 9-3` uses **`75 kΩ`** (`400.76 kHz` per `Eq 18`).

---

## Section 4: LM51770-in-SIMBA Modeling Architecture (First-Class Reusable IC Component)

### 4.1 Empirically Verified `aesim.simba 2026.11.12` Capabilities & `buck-ocp` Lessons

Before choosing an internal model structure, we verified `aesim.simba 2026.11.12` directly via live Python probes and cross-referenced every hard-won lesson from `buck-ocp`'s verification dossier (`D:\projects\digital-control\buck-ocp\reports\simba_evaluation_and_meeting_dossier.md`):

1. **First-Class Reusable IC `Subcircuit` + Custom Symbol + `.jsimbalib` Library (EMPIRICALLY VERIFIED):**
   - `sub_circuit = simba.Circuit()` accepts `Electrical Pin`, `Control In Pin`, and `Control Out Pin` devices; wrapping it via `sub = simba.Subcircuit(sub_circuit)` creates a single selectable IC component that behaves identically to built-in SIMBA components (`Resistor`, `MOSFET`, etc.).
   - **Per-Instance Parameterization:** `sub.SetVariableValue(name, value_str)` overrides definition defaults and propagates directly into child device parameter expressions inside the subcircuit (verified live).
   - **Custom Pin-Accurate Vector IC Symbol:** `sym = sub.EnsureEditableSymbol()` (`Simba.Data.SubcircuitSymbol`) supports setting `sym.Width`, `sym.Height`, per-pin `Direction` (`West`/`East`/`North`/`South`), exact grid `Location = Simba.Data.PointI(x, y)`, `ShowLabel = True`, and rich vector package artwork via `sym.ContentMode = CustomSvg` + `sym.CustomSvgMarkup = "<svg ...>"`. Validated with `Simba.Data.SubcircuitSymbolService.Validate(sub.Definition, sym)` (`HasErrors == False`) and embedded verbatim into `SaveAsSvg()` schematic exports.
   - **User Library & `.jsimba` Round-Trip Persistence:** Wrapping `sub` inside `lib = Simba.Data.Library()` enables BOTH standalone **`Simba.Data.LibrarySerializer.Save(lib, "PowerICs_4SBB.jsimbalib")`** (importable directly into SIMBA Desktop's component palette for drag-and-drop placement!) AND embedded project storage via `JsonProjectRepository.AddLibrary(lib)`. *(Empirical finding: contrary to the outdated `.pyi` docstring, `aesim.simba 2026.11.12` `JsonProjectRepository` `.jsimba` DOES cleanly serialize and round-trip `Subcircuit`, `C Code`, `CustomSvg`, and `Libraries` — verified with `TransientAnalysis` reload `Status: OK`!)*
   - **Hierarchical Internal Telemetry:** Any enabled scope inside `sub_circuit` automatically surfaces in `TransientAnalysis.GetSignalByName("<Instance>:<InternalDev> - <Scope>")` (e.g., `U1_LM51770:IC_CORE - outputs[0]`), giving full internal observability (`mode_state`, `i_peak_cmd`, `d_ho1`, `d_lo2`, `v_slope`, `fault_flags`) without polluting the IC's external hardware pins!
2. **SIMBA `C Code` Block Event-Scheduling & Rollback API (`simba_library.h` Verified Verbatim):**
   - Assign `NumberOfInputs` and `NumberOfOutputs` **before** reading `device.Pins`; assign `Code` via `device.GetNamedParameters()["Code"].UserValue` (never `setattr`, which corrupts escapes/newlines); create devices via `Device.CreateDeviceFromName()` + `circuit.Devices.Add()` (never `AddDevice(x, y)`, which silently returns `None` on overlap/offline).
   - **Critical `buck-ocp` Lesson — PWM Edge Quantization vs. Solver Speed:** In `buck-ocp`, a naive fixed-step `C Code` PWM generator (`SamplingTime > 0`) suffered severe narrow-pulse quantization (`-15%` DC error at `dt = 250 ns` and limit-cycle ripple at `dt = 25 ns`), forcing `FixedTimeStep = True, dt = 5 ns` (`13–19 s` per run).
   - **Exact Solution Verified in `simba_library.h`:** When `SamplingTime = 0` under SIMBA's predictive solver (`FixedTimeStep = False`), a `C Code` block exposes three native solver hooks:
     - `double next_discontinuity_event(double time, double time_step)` — returns the exact timestamp of the next scheduled edge (oscillator clock, `t_on,min`, `t_off,min`, dead-time completion), forcing SIMBA's solver to land **directly on the switching edge** while taking large steps between edges!
     - `void discontinuity_event(void)` — notifies the solver when an asynchronous threshold trips.
     - `void* snapshot(snapshot_mode mode, void* snapshot)` (`SNAPSHOT_CREATE / UPDATE / LOAD / DELETE`) — preserves internal C state cleanly across SIMBA predictor-corrector step rejections!
3. **Verified Native SIMBA Analog/Power Primitives:**
   - `Voltage Controlled Switch` (pins `P, N, CP, CN` — **all `Electrical`**!) accepts floating gate-to-source voltage across `HO1–SW1` and `HO2–SW2` directly, matching `Detailed MOSFET (Datasheet)` (`Drain/Source/Gate`, all `Electrical`) pin semantics for zero-friction fidelity upgrades!
   - `Nonlinear Current Source (Generic)` (default electrical pins `P, N, V1, I1p, I1n`, with pin counts set via `NumberOfVoltageVariables` / `NumberOfCurrentVariables` before pin lookup, expression-based) and `Voltage Controlled Current Source` (`K, L, M, N`, verified polarity: `V_K - V_L > 0` drives current **OUT of `M` into `N`**) allow exact electrical `g_m` OTA modeling of `FB → COMP` and `ISNSP/ISNSN → IMONOUT` with **zero algebraic loops** when wired to external `R`/`C` networks!
   - Vendor SPICE `.SUBCKT` models are explicitly avoided (`buck-ocp` proved SPICE `.SUBCKT` thermal runaway to `9.5e14 °C` while SIMBA falsely returned `status = OK`, plus `5–10×` runtime penalty).

### 4.2 First-Class Reusable `LM51770` IC Symbol & External Schematic Contract

To satisfy the requirement that LM51770 behave as a **genuine selectable SIMBA IC component** whose external passives wire directly onto the chip's pins, the `LM51770` `Subcircuit` exposes all **32 active electrical pins** (omitting the 6 `NC` pins `2, 5, 21, 24, 28, 33` and merging thermal `PowerPAD` with `AGND`), grouped cleanly by functional domain onto the four edges of a custom SVG package (`Width = 18`, `Height = 32` SIMBA grid units):

| Symbol Edge | Exposed SIMBA `Electrical Pin`s (TI Pin #) | Functional Domain | External Components Wired on Top-Level Schematic |
|---|---|---|---|
| **North (Top)** | `VIN` (3), `BIAS` (1), `VCC` (31), `VOUT` (20) | Power Supply & Rail Sense | `VIN` ← `V_BAT` rail; `BIAS` ← `V_BUS`; `C_VCC = 47 µF` (`VCC–PGND`); `VOUT` ← `V_BUS` rail |
| **West (Left)** | `EN_UVLO` (4), `SS_ATRK` (16), `DTRK` (10), `FB` (19), `COMP` (18), `IMONOUT` (6), `RT` (15), `SLOPE` (14), `CFG` (13), `MODE` (12), `SYNC` (11), `nFLT` (7) | Control, Compensation, Timing & Configuration | `R_UVLO1/2`; `C_SS` (+ optional `ATRK` clamp); `DTRK` source; `R_FB1/2`; `R_C1/C_C1/C_C2` (+ Loop 4 CV diode); `R_IMON/C_IMON1/2`; `R_RT`; `R_SLOPE`; `R_CFG`; `MODE`/`SYNC` straps; `R_nFLT` pull-up |
| **East (Right)** | `CSA` (37), `CSB` (38), `HB1` (35), `HO1` (34), `SW1` (36), `LO1` (32), `HB2` (26), `HO2` (27), `SW2` (25), `LO2` (29), `ISNSP` (23), `ISNSN` (22), `HO1_LL` (8)*, `HO2_LL` (9)* | Current Sensing & Floating Gate Drives | `R_CS` (`1.0 mΩ`) + `R_DIFF/C_DIFF` across `CSA/CSB`; `C_BST1` (`HB1–SW1`); `C_BST2` (`HB2–SW2`); `Q1–Q4` gates (`HO1/SW1`, `LO1/PGND`, `HO2/SW2`, `LO2/PGND`); `R_ISNS` (`10 mΩ`) across `ISNSP/ISNSN` |
| **South (Bottom)** | `AGND` (17/PAD), `PGND` (30) | Analog & Power Ground | Star-connected to system `GND` |

*\*`HO1_LL` and `HO2_LL` are optional logic-level outputs (exposed on East bottom edge or toggled via `Subcircuit` variant) for future external gate-driver stages.*

**Per-Instance `Subcircuit` Variables (`sub.SetVariableValue`):**
`variant` (`"LM51770"` = `50 mV` CS / `"LM517701"` = `75 mV` CS), `v_ref` (`1.0`), `gm_ea` (`600e-6`), `i_ea_max` (`150e-6`), `a_cs` (`10.0`), `v_cs_th` (`0.050`), `dv_isns_th` (`0.050`), `gm_ilim` (`200e-6`), `gm_imon` (`1.0e-3`), `r_hs_pu` (`1.3`), `r_hs_pd` (`0.7`), `r_ls_pu` (`1.6`), `r_ls_pd` (`0.6`, p.12–13), `ideal_ldo` (`1` in Tier 0). Because `RT`, `SLOPE`, and `CFG` pins apply a calibrated internal probe bias (e.g., `1.0 V` model sense rail) and measure external resistor current directly, **changing `R_RT`, `R_SLOPE`, `R_CFG`, `R_FB`, `R_C1/C_C1/C_C2`, `C_SS`, or `R_ISNS` on the top-level schematic automatically reprograms the IC's live behavior — exactly like real silicon!**

```mermaid
flowchart LR
  subgraph BAT_SIDE["Battery Side (VIN = V_BAT, 18–30 V)"]
    VBAT["V_BAT Source + R_bat"] --> RISNS["R_ISNS (10 mΩ ideal / 2 mΩ HW)"]
    RISNS --> CIN["C_IN (220 µF)"]
  end

  subgraph EXT_CTRL["External Analog Passives & Loop 4 CV"]
    RFB["R_FB1/2 (115k/4.99k)"]
    RCOMP["R_C1/C_C1/C_C2 (4.87k/27n/680p)"]
    LOOP4["Loop 4: V_BAT CV Op-Amp + Pull-Up Diode"]
    RIMON["R_IMON/C_IMON (10k/10n//1n)"]
    RPASS["R_RT (150k) · R_SLOPE (182k) · R_CFG (2.74k) · C_SS (22n) · R_UVLO"]
    ATRK_SW["Mains Detector -> SS/ATRK (0.65 V) or DTRK PWM"]
  end

  subgraph IC["U1: LM51770 Reusable SIMBA Subcircuit IC (PowerICs_4SBB.jsimbalib)"]
    direction TB
    OTA_FB["Native Analog OTA: FB -> COMP (600 µS, ±150 µA, 0.24–1.25 V clamp)"]
    OTA_IM["Native Analog OTA: ISNSP/N -> IMONOUT (200 µS Limiter / 1 mS Monitor)"]
    CMP_PWM["Native Zero-Crossing Current Comparator: A_CS*(CSA-CSB) + V_slope vs I_cmd"]
    FSM_C99["C99 Core (SamplingTime=0, next_discontinuity_event, snapshot):<br/>Oscillator(R_RT) · 3-State Buck/BB/Boost Sequencer · t_on/off,min · Dead-Time<br/>SYNC Neg-Limit Latch · CFG R2D · UVLO/VDET/OVP1/OVP2/nFLT · Telemetry"]
    GDRV["Floating Gate Drivers: HO1/SW1, LO1/PGND, HO2/SW2, LO2/PGND"]
    OTA_FB --> CMP_PWM
    OTA_IM --> CMP_PWM
    CMP_PWM --> FSM_C99
    FSM_C99 --> GDRV
  end

  subgraph PWR["4SBB Power Stage (Tier 0 Ideal Switches -> Tier 2 Detailed MOSFETs)"]
    Q12["Buck Leg: Q1(HO1) / Q2(LO1)"] --> RCS["R_CS (1.0 mΩ)"]
    RCS --> L1["L1 (4.7 µH)"]
    L1 --> Q34["Boost Leg: Q4(LO2) / Q3(HO2)"]
  end

  subgraph BUS_SIDE["DC Bus Side (VOUT = V_BUS, 18–30 V / 24 V Reg @ 20 A)"]
    COUT["C_OUT (330 µF)"] --> VBUS["Mains Source / 20 A Load Stimulus"]
  end

  CIN --> Q12
  Q34 --> COUT
  RISNS -. "ISNSP / ISNSN" .-> OTA_IM
  RCS -. "CSA / CSB" .-> CMP_PWM
  GDRV == "HO1, LO1, LO2, HO2" ==> PWR
  RFB --> OTA_FB
  RCOMP --> OTA_FB
  LOOP4 -. "Pull-Up on COMP" .-> OTA_FB
  RIMON --> OTA_IM
  RPASS --> FSM_C99
  ATRK_SW --> OTA_FB
```

### 4.3 Deep Comparison of Three Internal Modeling Approaches (Inside the `LM51770` `Subcircuit`)

All three approaches share the **exact same external `Subcircuit` pinout and `.jsimbalib` symbol**, so swapping the internal core never breaks any schematic, plant, or stimulus plugin!

#### Approach A: Pure Native SIMBA Analog & Control Blocks
- **Architecture:** Every internal block of LM51770 is assembled from native SIMBA library blocks: `Nonlinear Current Source (Generic)` for OTAs/clamps, `Sawtooth Wave` + `Multiplier` for slope ramp, `Comparator` + `SR Flip-Flop` + `AND`/`OR`/`NOT` gates + `Dead time` blocks for the 3-state Buck/BB/Boost modulator, plus comparator trees for `UVLO`, `VDET`, `OVP1/2`, `nFLT`, `SYNC`, and `CFG` R2D.
- **Strengths:** Zero GCC compilation dependency; natively inherits SIMBA's continuous-time zero-crossing event detection on every comparator; trivial for an analog engineer to click inside the subcircuit in SIMBA Desktop and probe nodes visually.
- **Weaknesses:** **Severe complexity explosion (~90–130 internal blocks!)** to accurately model LM51770's 3-state `II → I → III` Buck-Boost transition logic (`t_on,min`, `t_off,min` lookup vs `f_SW`, peak sampling at end of State I, negative-current `SYNC=LOW` polarity latch, 16-state R2D `CFG` decoder, `10 µs` OVP1 de-glitch, `PSM/ACM` zero-cross blanking, and cross-bridge bootstrap refresh). Difficult to version-control or diff in Git; **zero C-SIL portability** (`verify-sil` cannot compile or unit-verify it); slow schematic build/solver matrix size (~100+ extra nodes/events per cycle).

#### Approach B: Cycle-by-Cycle C99 `C Code` Behavioral IC Core + Thin Pin Transducers
- **Architecture:** Inside the `Subcircuit`, lightweight SIMBA `Differential Voltage Probe`s read all electrical pins (`VIN, VOUT, FB, COMP, ISNSP-ISNSN, CSA-CSB, SS/ATRK, DTRK, EN_UVLO, RT, SLOPE, CFG, MODE, SYNC`) into a single non-sampled (`SamplingTime = 0`) C99 `C Code` block, which drives `Controlled Current Source`s on `COMP`, `IMONOUT`, `SS/ATRK`, `nFLT` and `Controlled Voltage Source`s on `HO1/SW1`, `LO1/PGND`, `HO2/SW2`, `LO2/PGND`.
- **Strengths:** Ultra-compact (~20 internal SIMBA primitives + 1 clean C99 source module); **100% deterministic, readable, diffable C99 state machine** for every datasheet nuance (3-state BB, R2D `CFG`, `SYNC` polarity latch, `OVP1/OVP2/IVP/VDET`, `PSM/ACM`, soft-start, telemetry); **maximum C-SIL portability** (the exact same C99 core compiles standalone under MinGW GCC `-Wall -Wextra -Werror` in `powersim verify-sil` for sub-second verification!); fast solver matrix (tiny electrical circuit).
- **Weaknesses:** **Sub-cycle current-comparator edge accuracy requires care!** Because SIMBA does NOT perform root-finding inside `C Code` `calculate_outputs()`, a naive C99 peak-current trip (`i_sense + v_slope >= i_cmd`) only fires at solver evaluation points — recreating `buck-ocp`'s `dt` quantization jitter *unless* either (a) `FixedTimeStep` is tightened to `5–10 ns` (slowing runs `3–5×`), or (b) `next_discontinuity_event()` analytically predicts the linear inductor-ramp crossing time $t_{\text{trip}} = t + \frac{I_{\text{cmd}} - I_{\text{sense}} - V_{\text{slope}}}{m_{\text{ind}} + m_{\text{slope}}}$ at each step (which works cleanly for ideal piecewise-linear `L`, but degrades slightly under nonlinear/saturable `L` or ringing parasitics in Tier 2!). Also, feeding `V(COMP)` into `C Code` and driving `I(COMP)` back via a `Controlled Current Source` requires careful `snapshot()` handling so the `COMP` clamp doesn't create a stiff algebraic oscillation.

#### Approach C: Hybrid IC Core (Native Analog OTAs & Zero-Crossing Current Comparator + C99 3-State FSM Core) — **[RECOMMENDED]**
- **Architecture:** Best-of-both-worlds division of labor inside the `LM51770` `Subcircuit`:
  1. **Native SIMBA Continuous-Time Analog Front-End (~12 blocks):**
     - `FB → COMP` OTA (`Nonlinear Current Source (Generic)`, `gm = 600 µS`, `±150 µA` smooth `tanh` saturation, `[0.240 V, 1.25 V]` soft clamp against `AGND`) — couples continuously into external `R_C1/C_C1/C_C2` and external Loop 4 `V_BAT` CV diode with **zero algebraic loops** and exact small-signal loop gain!
     - `ISNSP/ISNSN → IMONOUT` OTA (`Nonlinear Current Source (Generic)`, `200 µS` limiter or `1.0 mS` monitor selected by `CFG` latch) — couples directly into external `R_IMON/C_IMON`!
     - `SS/ATRK` (`10 µA` `Controlled Current Source` + discharge switch) & `DTRK` (`35 kHz` 1st-order RC LPF) feeding `min(V_REF, V_SS, V_DTRK)` into the `FB` OTA reference.
     - **Fast Current-Mode PWM Comparator (`Comparator`):** Continuously compares $A_{\text{CS}}(V_{\text{CSA}} - V_{\text{CSB}}) + V_{\text{slope}}(t)$ against the effective peak-current threshold `min/max(V_COMP, V_IMON_lim)`! SIMBA's predictive ODE solver performs **exact continuous-time zero-crossing root-finding** on this comparator output — hitting every switching turn-off edge to `< 1 ns` precision even with `TimeStep = 100–200 ns` AND even with nonlinear saturable inductors or switching-node ringing in Tier 2!
  2. **Portable C99 `C Code` Digital/Timing/Supervisor Core (`SamplingTime = 0`, `next_discontinuity_event()`, `snapshot()`):**
     - Receives the clean binary comparator trip bit + sampled slow analog signals (`VIN, VOUT, EN_UVLO, V_FB, I_RT, I_SLOPE, I_CFG, MODE, SYNC`).
     - Schedules exact deterministic time events via `next_discontinuity_event()`: oscillator period `T_SW(R_RT)`, `t_on,min(boost)`, `t_off,min(buck)`, adaptive dead-time `t_dead` (`26/44 ns` @ `100 kHz` interpolated to `19/36 ns` @ `1.8 MHz`), `10 µs` `OVP1` de-glitch, and `C_SS` discharge sequencing.
     - Executes the exact **3-State Buck / Buck-Boost / Boost FSM** (`State I/II/III`), `SYNC = LOW` negative-limit polarity latch, 16-row R2D `CFG` decoder, `VDET/UVLO/OVP1/OVP2/IVP/BST_UV/nFLT` state machine, and exports clean internal diagnostic telemetry (`mode_id`, `state_id`, `i_cmd_a`, `f_sw_hz`, `fault_mask`) to hierarchical SIMBA scopes!
  3. **Floating Electrical Gate Drivers (4× `Controlled Voltage Source` + `R_drv`):** Drive `HO1–SW1`, `LO1–PGND`, `HO2–SW2`, `LO2–PGND` cleanly at `0 V / V_VCC` (`5.0 V`).

### 4.4 Quantitative Architecture Trade-Off Matrix (6 Axes)

| Evaluation Axis | Approach A: Pure Native SIMBA | Approach B: All-in-C99 `C Code` Core | **Approach C: Hybrid Native Analog/Cmp + C99 FSM [RECOMMENDED]** |
|---|---|---|---|
| **1. Fidelity to Real LM51770 Silicon** | **Medium** — exact analog OTAs, but approximating 3-state BB, R2D `CFG`, `SYNC` polarity latch, and `PSM/ACM` in raw logic gates is brittle and error-prone. | **High (Ideal) / Medium-High (Tier 2)** — exact FSM/protections, but peak-current trip relies on analytical ramp prediction (less accurate with nonlinear `L` or ringing). | **Highest (9.5/10)** — exact continuous-time OTAs & external RC loading + exact zero-crossing current comparator + exact C99 3-state FSM, R2D, and protections! |
| **2. PWM Edge Timing & Predictive `dt` Interaction (`buck-ocp` lesson)** | **Excellent** — native comparators trigger exact solver zero-crossings. | **Good with `next_discontinuity_event()` prediction; Poor without** — naive C99 trips suffer `buck-ocp` `dt`-quantization limit cycles unless `dt ≤ 5–10 ns`. | **Excellent** — native comparator provides exact root-finding on asynchronous current trips; C99 `next_discontinuity_event()` lands exact clock, `t_on/off,min`, and `t_dead` edges! |
| **3. Simulation Wall-Clock Speed (`20 ms` @ `200 kHz` = `4000` cycles)** | **Slow (`~8–15 s`)** — ~100+ internal blocks & extra solver events bloat Jacobian and timestep overhead. | **Fastest (`~1.5–2.5 s`)** — minimal electrical nodes, single C99 call (~2.3% overhead per `buck-ocp`). | **Very Fast (`~2.0–3.5 s`)** — only ~12 analog blocks + 1 C99 core; predictive solver cruises between edges without needing `5 ns` fixed steps! |
| **4. C-SIL Portability (`powersim verify-sil`)** | **None (`0%`)** — locked inside SIMBA graphical blocks; cannot be tested under MinGW GCC. | **Complete (`100%`)** — entire IC behavioral model compiles and runs in `verify-sil` in `< 0.2 s`. | **High (`~85%`)** — the entire C99 3-state FSM, `CFG` R2D, `SYNC` latch, protection supervisor, and digital MCU supervisory code share identical C99 headers compiled in `verify-sil`! |
| **5. Debuggability & Observability** | Visually browsable in SIMBA Desktop, but 100-block spaghetti is hard to trace or code-review in Git. | Easy Git review & hierarchical C99 telemetry outputs (`mode`, `state`, `fault_mask`); analog loops hidden inside C code. | **Best of both** — top-level & internal analog pins (`COMP`, `IMONOUT`, `V_slope`, `cmp_out`) are real electrical nodes AND C99 emits structured hierarchical telemetry! |
| **6. Future Digital-Control Extensibility (MCU / I²C / DAC on `ATRK`/`DTRK`)** | Awkward to couple external MCU firmware onto pure-analog schematic. | Excellent — external MCU `C Code` block drives `SS/ATRK` or `DTRK` cleanly. | **Excellent** — external MCU supervisory `C Code` block (or future `LM51772` I²C register layer) plugs directly into electrical `SS/ATRK`, `DTRK`, `MODE`, `EN_UVLO`, and `nFLT` pins! |

### 4.5 Modular Fidelity Progression (Zero IC Symbol Churn)

Because the `LM51770` `Subcircuit` outputs true floating electrical gate drives (`HO1–SW1`, `LO1–PGND`, `HO2–SW2`, `LO2–PGND`), upgrading power-stage fidelity across future phases requires swapping **only** the `plant` plugin in `spec.star` — **zero changes to `catalog/ics/lm51770.py`**:

| Fidelity Tier | Plant Plugin | Switches | Passive Elements | Purpose & Target Runtime (`20 ms`) |
|---|---|---|---|---|
| **Tier 0 (Start Here)** | `sbb_4switch_ideal` | 4× `Voltage Controlled Switch` (`R_on = 1 mΩ`, `R_off = 10 MΩ`, `V_t = 2.5 V`) | Ideal `L`, `C_IN`, `C_OUT`, `R_CS`, `R_ISNS` | Loop stability, 3-state BB transitions, CC→CV, Charge↔Discharge handover (`~2–3 s`) |
| **Tier 1 (Lossy Macro)** | `sbb_4switch_macro` | 4× `Voltage Controlled Switch` + anti-parallel `Ideal Diode` (pure electrical `CP/CN` gates directly on `HOx/LOx`, `V_df`, `R_ds,on = 4.3 mΩ`), *or* 4× `Ideal MOSFET with Diode` (`Gate` is `ControlIn`, fed by an internal `Differential Voltage Probe` on `HOx - SWx` inside `sbb_4switch_macro`) | `L` with `DCR`, `C` with `ESR`/`ESL`, real `R_ISNS = 2 mΩ` | Realistic efficiency (`~95%`), dead-time body-diode conduction, `R_ISNS` dissipation (`~3–5 s`) |
| **Tier 2 (Semiconductor Stress)** | `sbb_4switch_detailed` | 4× `Detailed MOSFET (Datasheet)` (e.g., `40 V / 60 V` OptiMOS/SQJ422EP) + `R_g` | `Saturable Inductor`, ceramic+electrolytic banks | Short `2–3 ms` switching loss, `V_DS` overshoot, bootstrap droop & gate-drive stress (`~4–8 s`, per `buck-ocp` lesson) |

---

## Section 5: Universal Plugin & API Mapping in `4sbb`

### 5.1 High-to-Low Architecture Mapping

Our `4sbb` strict layered architecture (`projects/` → `catalog/` → `datasheets/` → `powersim/engine/` → `powersim/ir/` → `powersim/schema/`) maps the LM51770 ecosystem cleanly with **zero upward or sibling imports**:

```mermaid
flowchart TD
  SPEC["projects/lm51770_4sbb/<br/>spec.star · suites.star · lock/spec.lock.json<br/>firmware/sbb_control.{h,c} (C99 FSM & UPS Supervisor)"]
  DS["datasheets/lm51770/<br/>manifest.json · structured/{pins,electrical_specs,equations,tables}.json"]

  subgraph CAT["catalog/ (Registry-Dispatched Plugins — Zero Cross-Slot Imports)"]
    CALC["calculators/lm51770_ti.py<br/>Computes exact BOM via Eq 1–49 + eq_u1–u8<br/>Validates Eq 13/14, R_ISNS stress, f_RHP, thermal"]
    IC_MOD["ics/lm51770.py<br/>Builds reusable LM51770 SubsystemSpec<br/>Custom SVG symbol · Hybrid Analog+C99 core · .jsimbalib"]
    PLANT["plants/sbb_4switch_ideal.py<br/>4x Voltage Controlled Switch (CP/CN gates)<br/>L, R_CS, R_ISNS, C_IN, C_OUT -> PowerBus"]
    AFE["afe/sbb_lm51770_afe.py<br/>External passives wired to IC pins:<br/>R_FB, R_COMP/C_C1/C_C2, R_RT, R_SLOPE, C_SS, R_CFG, Loop 4 CV"]
    CTRL["controllers/ups_supervisor.py<br/>External UPS mains detector (drives SS/ATRK or DTRK)<br/>+ C-SIL host verification wrapper"]
    STIM["stimuli/ups_bidirectional.py<br/>Battery source+R_bat · Bidirectional DC Bus mains/load profiles<br/>Charge, Discharge, Black-Start, Mains-Drop, Load-Step"]
    COMP["composer.py + registry.py<br/>Wires PowerBus / SenseBus / GateBus + LM51770 IC Subcircuit"]
  end

  subgraph CORE["powersim/ Core Engine"]
    IR["powersim/ir/{builder,inspector}.py<br/>CircuitBuilder · SubsystemSpec · ERC checks"]
    RUN["powersim/engine/{simba_runner,fast_sil,metrics,runner}.py<br/>Builds Subcircuit + LibrarySerializer .jsimbalib + .jsimba + .npz cache"]
  end

  SPEC --> COMP
  DS --> CALC
  DS --> IC_MOD
  CALC -. "Verified BOM constants" .-> SPEC
  IC_MOD --> COMP
  PLANT --> COMP
  AFE --> COMP
  CTRL --> COMP
  STIM --> COMP
  COMP --> IR
  IR --> RUN
```

### 5.2 Exact Surgical Framework Upgrades Required for Step 4

Inspecting the freshly scaffolded `4sbb` core ([powersim/ir/builder.py](file:///D:/projects/digital-control/4sbb/powersim/ir/builder.py), [powersim/engine/simba_runner.py](file:///D:/projects/digital-control/4sbb/powersim/engine/simba_runner.py), [catalog/devices.star](file:///D:/projects/digital-control/4sbb/catalog/devices.star)) reveals that the IR already defines `SubsystemPinSpec`, `SubsystemSpec`, and `CircuitBlueprint.subsystems` (including content-addressed hashing!). Only **four clean, minimal upgrades** are needed in Step 4 to unlock first-class reusable SIMBA IC components:

1. **`catalog/devices.star`** — Add verified `aesim.simba 2026.11.12` library names and pin maps:
   - `electrical_pin` (`"Electrical Pin"`, pin `P`), `control_in_pin` (`"Control In Pin"`, pin `P`), `control_out_pin` (`"Control Out Pin"`, pin `P`)
   - `voltage_controlled_switch` (`"Voltage Controlled Switch"`, pins `P, N, CP, CN`)
   - `voltage_controlled_current_source` (`"Voltage Controlled Current Source"`, pins `K, L, M, N`)
   - `nonlinear_current_source_generic` (`"Nonlinear Current Source (Generic)"`, default electrical pins `P, N, V1, I1p, I1n`; set `NumberOfVoltageVariables` / `NumberOfCurrentVariables` before pin lookup, like `C Code`)
   - `opamp_internal_supplies` (`"Operational Amplifier (Internal Supplies)"`, electrical pins `V1, V2, P`; `Vccp` and `Vccn` are parameters, not pins)
   - `dead_time` (`"Dead time"`, pins `In, Out`), `sawtooth_wave` (`"Sawtooth Wave"`, pin `Out`), `ideal_mosfet_with_diode` (`"Ideal MOSFET with Diode"`, pins `Drain, Source` [`Electrical`], `Gate` [`ControlIn`])
2. **`powersim/ir/builder.py` & `powersim/ir/inspector.py`** — Enrich `SubsystemPinSpec` & `SubsystemSpec` (all backward-compatible optional fields):
   - `SubsystemPinSpec`: add `location: tuple[int, int] | None = None`, `show_label: bool = True`.
   - `SubsystemSpec`: add `position: tuple[float, float] | None = None`, `symbol_size: tuple[int, int] | None = None`, `custom_svg_markup: str | None = None`, `scopes: tuple[ScopeSpec, ...] = ()`, `variables: dict[str, Any] = field(default_factory=dict)` (all included in `blueprint_hash()`!).
   - `inspector.py` ERC: register every `SubsystemSpec.key` as a valid top-level endpoint target (`U1_LM51770.<pin_name>`), validate internal subcircuit nets/devices recursively, and assert every declared `SubsystemPinSpec` maps to an internal pin device.
3. **`powersim/engine/simba_runner.py`** — Materialize `Subcircuit`s, fix electrical/control net classification, and support `.jsimbalib` export:
   - **Fix `_is_control_net(pins: list[Any])`:** Replace hardcoded `_POWER_PINS` string set with actual SIMBA pin-type inspection: `any(str(pin.Type) in ("ControlIn", "ControlOut") for pin in pins)`. This automatically supports arbitrary IC pin names (`VIN`, `FB`, `COMP`, `HO1`, `SW1`, `CSA`, `CSB`, `CP`, `CN`)!
   - **Add `_build_subsystem(circuit, sub_spec)`:** Builds inner `simba.Circuit()`, instantiates internal devices/pins/nets/scopes, wraps in `simba.Subcircuit(sub_circuit)`, applies `SetVariableValue`, builds & validates `SubcircuitSymbol` (`Width`, `Height`, `Direction`, `Location`, `CustomSvgMarkup`), adds `sub` to parent `circuit`, and returns it in `instances[sub_spec.key]`.
   - **Add `export_library(sub_spec, path)` & library embedding in `export_jsimba()`:** Uses `Simba.Data.Library()` + `LibrarySerializer.Save(lib, str(path))` to emit standalone `artifacts/libraries/lm51770.jsimbalib` AND calls `repo.AddLibrary(lib)` inside `export_jsimba()` so opening `design.jsimba` in SIMBA Desktop shows `LM51770` both placed on the schematic AND reusable in the project's component library!
4. **`catalog/ics/lm51770.py` & `catalog/calculators/lm51770_ti.py`** — Register `"ic"` plugin slot in `catalog/registry.py` (`register_ic("lm51770", ...)`), wire in `catalog/composer.py`, and upgrade `catalog/calculators/lm51770_ti.py` to execute all verified TI `Eq 1–49` + `eq_u1–eq_u8` sizing checks and emit the exact BOM report (`powersim calculate lm51770_4sbb --json`).

### 5.3 Bus, Signal & Timebase Contracts

| Bus / Contract | Keys / Signals | Domain & Sampling Rule |
|---|---|---|
| **`PowerBus` (`sbb_4switch_ideal`)** | Ports: `vin_bat`, `vout_bus`; Nodes: `sw1`, `sw2`, `cs_l`, `isns_n`; Ground: `gnd`; Floating Gate Targets: `ho1: (Q1.CP, Q1.CN)`, `lo1: (Q2.CP, Q2.CN)`, `lo2: (Q4.CP, Q4.CN)`, `ho2: (Q3.CP, Q3.CN)` | Pure electrical nets; `Q1.CN = sw1`, `Q3.CN = sw2`, `Q2.CN = Q4.CN = gnd` |
| **`SenseBus` (`sbb_lm51770_afe`)** | External IC pin nets: `fb`, `comp`, `imonout`, `ss_atrk`, `dtrk`, `en_uvlo`, `nflt`, `vcc`, `hb1`, `hb2` | Pure electrical nets wired directly to `U1_LM51770.<pin>` |
| **Top-Level Recorded Signals** | `v_bus` (`V`), `v_bat` (`V`), `i_l` (`A`), `i_bat` (`A`), `i_bus` (`A`), `v_comp` (`V`), `v_imon` (`V`), `v_fb` (`V`), `v_nflt` (`V`) | Returned solver `TimePoints` (`uniform_sampling_time_s = None`) |
| **Hierarchical IC Telemetry** | `U1_LM51770:IC_CORE - outputs[k]`: `ic_regime` (`0=OFF, 1=Buck, 2=BB, 3=Boost`), `bridge_state` (`0..3`), `i_peak_cmd_a`, `f_sw_act_hz`, `fault_mask` (bitfield: `UVLO, VDET, OVP1, OVP2, IVP, OCP`) | Solver `TimePoints` (non-sampled `C Code` with `SamplingTime = 0`; never endpoint-stretch!) |

### 5.4 Validation Test Matrix (`projects/lm51770_4sbb/suites.star`)

| ID | Suite | Scenario | Port Conditions | Pass Criteria (Automated in `metrics.py`) |
|---|---|---|---|---|
| **S01** | `smoke` | **Discharge Nominal 1:1 BB (`D2`)** | `V_BAT = 24.0 V`, `I_load = 20.0 A`, Mains OFF | `V_BUS = 24.05 ± 0.25 V`, `ic_regime == BB (2)`, `ΔV_rip < 150 mV`, `nFLT == HIGH`, stable steady-state |
| **S02** | `smoke` | **Discharge Boost Corner (`D1`)** | `V_BAT = 18.0 V`, `I_load = 20.0 A` (`480 W`) | `V_BUS = 24.05 ± 0.25 V`, `ic_regime == Boost (3)`, `I_L,avg = 26.7 ± 0.8 A`, `ΔI_L = 4.8 ± 0.6 A`, no sub-harmonic oscillation |
| **S03** | `smoke` | **Discharge Buck Corner (`D4`)** | `V_BAT = 30.0 V`, `I_load = 20.0 A` | `V_BUS = 24.05 ± 0.25 V`, `ic_regime == Buck (1)`, `I_L,avg = 20.0 ± 0.5 A`, `ΔI_L = 5.1 ± 0.6 A` |
| **S04** | `charge` | **Charge Nom Mains CC (`C5`)** | `V_BUS = 24.0 V`, `V_BAT = 24.0 V`, `DTRK = 0.65` *(or `ATRK = 0.65 V`)* | `I_BAT = -5.00 ± 0.20 A`, `ic_regime == BB (2)`, no Hiccup shutdown |
| **S05** | `charge` | **Charge Low Mains → Float Bat (`C2`)** | `V_BUS = 18.0 V`, `V_BAT = 27.6 V`, `DTRK = 0.65` *(or `ATRK = 0.65 V`)* | `I_BAT = -5.00 ± 0.20 A` CC, `ic_regime == Buck (1)` (rev), `I_L,avg = -7.67 ± 0.4 A` |
| **S06** | `charge` | **Charge High Mains → Low Bat (`C8`)** | `V_BUS = 30.0 V`, `V_BAT = 18.0 V`, `DTRK = 0.65` *(or `ATRK = 0.65 V`)* | `I_BAT = -5.00 ± 0.20 A` CC, `ic_regime == Boost (3)` (rev), **`nFLT == LOW` (`OVP1` active)** while **switching continues normally!** |
| **S07** | `charge` | **CC → CV Float Handover (`27.6 V`)** | `V_BUS = 24.0 V`, `C_bat` ramp `26.8 → 27.6 V` | Smooth monotonic taper `-5.0 A → 0 A`, Loop 4 pulls `V_COMP → 0.745 V`, `V_BAT,overshoot < 150 mV` |
| **S08** | `charge` | **CC → CV Boost Handover (`28.8 V`)** | `V_BUS = 24.0 V`, `C_bat` ramp `28.0 → 28.8 V`, Boost target | Smooth monotonic taper `-5.0 A → 0 A` at `28.8 ± 0.25 V` |
| **S09** | `transients` | **Battery Black-Start into Dead Bus** | `V_BAT = 24.0 V`, `V_BUS(0) = 0 V`, `I_load = 5 A → 20 A` | Clean `C_SS` monotonic ramp (`t_SS ≈ 2.2 ms`), `V_BUS` overshoot `< 2%`, `nFLT` releases HIGH within `±10%` window |
| **S10** | `transients` | **Mains Drop-Out: Charge → Discharge (`20 A`)** | Start `C5` (`-5 A` charge), open Mains @ `t = 5 ms` with `20 A` bus load (`DTRK`/`ATRK` release) | Seamless `I_L` reversal `-5.4 A → +21.5 A`, `V_BUS` droop `< 1.5 V` (`> 22.5 V`), recovery `< 2 ms`, zero PWM dropout |
| **S11** | `transients` | **Mains Return: Discharge → Charge** | Start `D2` (`+20 A` discharge), apply `26 V` Mains @ `t = 5 ms` | Smooth transition to `-5.0 A` CC charge without `V_BUS` surge `> 30 V` or `I_L` OCP trip |
| **S12** | `faults` | **Load Step (`2 A ↔ 20 A`) & Peak OCP / UVLO** | (a) `2 A → 20 A → 2 A` step at `D1` (`18 V`); (b) `V_BAT` ramp `18 → 16 → 18 V`; (c) `R_load` overload | (a) Phase-margin verified (`< 5%` droop, no ringing); (b) Clean UVLO cutoff at `16.45 V`, restart at `17.63 V`; (c) Peak OCP clamps `I_L,peak` at `50 A` (`±50 mV / 1 mΩ`) |

---

## Section 6: Signed-Off Engineering Decisions (Locked for Implementation)

The user reviewed and locked all **8 engineering decisions** for the next implementation session (approved defaults on `D-01, D-02, D-04, D-05, D-07`; **alternative route selected on `D-03, D-06, D-08`**):

| ID | Decision Topic | Locked Choice (User Sign-Off) | Status | Key Impact for Implementation |
|---|---|---|---|---|
| **D-01** | **Port Orientation** | **Orientation A: `VIN = Battery`, `VOUT = DC Bus`, `BIAS = V_BUS`** | **LOCKED (Default)** | Native `24 V / 20 A` bus regulation, battery black-start (`VDET`), and battery UVLO. |
| **D-02** | **Switching Frequency (`f_SW`)** | **`200 kHz`** (`L = 4.7 µH`, `C_OUT = 330 µF`, `C_IN = 220 µF`) | **LOCKED (Default)** | Satisfies `Eq 13/14` with margin, `f_BW = 4.5 kHz`, cool LDO, fast SIMBA runtime. |
| **D-03** | **`R_ISNS` Shunt & CC Architecture** | **Jump straight to `2.0 mΩ` + external `5×` INA CC loop even in Tier 0** | **LOCKED (Alternative)** | Eliminates the `+280.7 mV / 7.88 W` `D1` forward-discharge stress from day 1 (`56.1 mV / 1.58 W` max at `28.07 A`); keeps `50 mV` equivalent `-5 A` CC threshold. |
| **D-04** | **Low-Mains (`18–24 V`) Charge Tracking Pin** | **Drive `DTRK` (Pin 10, `250 kHz` PWM, `D = 0.65` in Charge / `VCC` in Discharge)** | **LOCKED (Default)** | Sub-`50 µs` UPS failover (`35 kHz` LPF, `τ ≈ 4.5 µs`) without fighting `C_SS` recharge time. |
| **D-05** | **Silicon Variant (`LM51770` vs `LM517701`)** | **`LM51770` (`±50 mV` peak CS, `PSM ACM`, external `FB`)**; parameterize `LM517701` too | **LOCKED (Default)** | Standard `LM51770` baseline (`R_CS = 1.0 mΩ`) with `LM517701` (`±75 mV`) selectable via parameter. |
| **D-06** | **Internal SIMBA IC Architecture** | **Approach B: All-in-C99 `C Code` core with analytical ramp prediction** inside reusable `Subcircuit` / `.jsimbalib` | **LOCKED (Alternative)** | Single portable C99 IC engine wrapped in a first-class 32-pin electrical SIMBA `Subcircuit` with custom SVG symbol; uses `next_discontinuity_event()` / analytical ramp prediction for sub-step PWM accuracy and direct host C-SIL verification (`verify-sil`). |
| **D-07** | **Battery CV Target Mode (`Loop 4`)** | **Selectable `27.6 V` Float (default) / `28.8 V` Boost** via linear compensated external Loop 4 CV amp + pull-up diode on `COMP` | **LOCKED (Default)** | Smooth CC→CV taper with zero bus disturbance, correcting `Fig 9-17` feedback polarity. |
| **D-08** | **`CFG` Pin Setting (`Table 8-1`)** | **`R_CFG = 3.83 kΩ` (R2D #5: DRSS ON, Hiccup OFF, PSM 10%, Current Limit ON)** | **LOCKED (Alternative)** | Hiccup stays OFF for continuous `5 A` CC charging (p.34); DRSS spread-spectrum (`±7%` triangle modulation) enabled in the LM51770 C99 oscillator model to match hardware EMI configuration. |

---

*Next session implementation plan (locked to `D-01`–`D-08` above): Upgrade `powersim/` for `Subcircuit` / `.jsimbalib` export, implement datasheet-backed `catalog/calculators/lm51770_ti.py`, build the first-class reusable Approach-B C99 `Subcircuit` IC in `catalog/ics/lm51770.py` (`R_CFG = 3.83 kΩ` with DRSS ON, `2.0 mΩ` + external `5×` INA CC loop, `DTRK` tracking, Loop 4 CV), and validate across `S01–S12` using `uv`.*
