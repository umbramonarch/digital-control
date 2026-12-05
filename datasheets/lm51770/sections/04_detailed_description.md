# Section 8: Detailed Description `[p.20–43]`

## 8.1 Overview & 8.2 Functional Block Diagram `[p.20–21]`
The LM51770x integrates a wide-input dual-LDO supply selector (`VMAX` + `VCC LDO`, `VIO LDO`, `DVDD LDO`), `R2D` pin-strap decoder (`CFG`), trimmed main oscillator (`RT`) + PLL (`SYNC`) with DRSS, transconductance error amplifier (`FB`/`COMP`), soft-start & analog/digital tracking (`SS/ATRK`, `DTRK`), slope compensation (`SLOPE`), high-side bidirectional peak current sensor (`CSA`/`CSB`), optional high-voltage average current monitor/limiter (`ISNSP`/`ISNSN`/`IMONOUT`), Buck-Boost Core FSM, full-bridge 5 V nMOS gate drivers (`HO1`, `LO1`, `HO2`, `LO2`, `HB1`, `HB2`) plus logic-level outputs (`HO1_LL`, `HO2_LL`), and protection supervisor (`OVP1`, `OVP2`, `IVP`, `OCP`, `UVLO`, `Boot_UV`, `TSD`, `nFLT`) `[p.20–21]`.

## 8.3.1 Power-On Reset (POR System) `[p.22]`
Power-ORing between `VIN` and `BIAS` supplies internal logic even during input or output shorts. `VDET` directly monitors `VIN` (3.4 V rising / 2.7 V falling) to block power stage switching below minimum operating voltage `[p.9–10, p.22]`.

## 8.3.2 Buck-Boost Control Scheme `[p.22–23]`
Three active switching states control the 4-switch bridge `[p.22]`:

| Switch (Fig 8-1) | Switch (Fig 9-1 / Sec 9.2) | Gate Pin | Position | State I (Boost Mag) | State II (Pass-Through / Buck Mag / Boost Demag) | State III (Buck Demag) |
| --- | --- | --- | --- | --- | --- | --- |
| Q1 | Q1 (QH1) | HO1 | Buck High-Side (VIN to SW1) | ON | ON | OFF |
| Q2 | Q2 (QL1) | LO1 | Buck Low-Side (SW1 to PGND) | OFF | OFF | ON |
| Q3 | Q4 (QL2) | LO2 | Boost Low-Side (SW2 to PGND) | ON | OFF | OFF |
| Q4 | Q3 (QH2) | HO2 | Boost High-Side (SW2 to VOUT) | OFF | ON | ON |

> **TI Switch-Numbering Warning**: Figure 8-1 `[p.22]` labels boost low-side (`LO2`) as `Q3` and boost high-side (`HO2`) as `Q4`, whereas Figure 9-1 `[p.44]` and Section 9.2.2.11 `[p.48]` label boost high-side (`HO2`) as `Q3`/`QH2` and boost low-side (`LO2`) as `Q4`/`QL2`. Always refer to gate driver pin names (`HO1`, `LO1`, `LO2`, `HO2`).

- **8.3.2.1 Boost Mode (Fig 8-2 `[p.22–23]`)**: Clock starts **State I** (`HO1+LO2`); peak current comparator trips transition to **State II** (`HO1+HO2`) until next clock.
- **8.3.2.2 Buck Mode (Fig 8-3 `[p.23]`)**: Clock starts **State II** (`HO1+HO2`); peak current comparator trips transition to **State III** (`LO1+HO2`) until next clock. Remains in Buck as long as `t_off >= t_off,min(buck)`.
- **8.3.2.3 Buck-Boost Mode (Fig 8-4 `[p.23]`)**: Entered automatically whenever Boost `t_on < t_on,min(boost)` OR Buck `t_off < t_off,min(buck)`. Executes all 3 states in fixed order every cycle: **Clock → State II (pass-through) → State I (boost magnetization; peak current detected at end of State I) → State III (buck demagnetization) → next Clock**.

#### Unnumbered Design Formula: Buck-Boost Transition Region Voltage Ratio Boundaries (Unnumbered) (`eq_u7_bb_transition`) `[p.10,16,17,23]`

$$
\text{Boost}\to\text{BB when } 1 - \frac{V_{IN}}{V_{OUT}} < t_{on,min(boost)} \cdot f_{SW}; \quad \text{Buck}\to\text{BB when } 1 - \frac{V_{OUT}}{V_{IN}} < t_{off,min(buck)} \cdot f_{SW}
$$

- **Python (`VOUT_over_VIN_bb_band`)**: `(1.0 - t_off_min_buck * f_SW, 1.0 / (1.0 - t_on_min_boost * f_SW))`
- **Conditions**: Per Sec 8.3.2.3 (p.23): converter transitions into Buck-Boost (3-state: II -> I -> III) as soon as boost on-time < t_on,min(boost) or buck off-time < t_off,min(buck). Returns tuple (M_low_buck_to_bb, M_high_boost_to_bb) for M = V_OUT / V_IN.
- **TI Worked Example**: At 400 kHz, Buck-Boost region spans M = VOUT/VIN in [0.90, 1.085]. At 100 kHz (440 ns / 500 ns), M spans [0.95, 1.046].


## 8.3.3 Power Save Mode (PSM), uSleep, and ACM `[p.23–25]`
- **`MODE = High` (`> 1.19 V`)**: Forced PWM (`fPWM` / CCM) across all loads — required for bidirectional reverse current flow `[p.23, p.55]`.
- **`MODE = Low` (`< 0.41 V`)**: Power Save Mode (`PSM`) `[p.23–25]`:
  - Below `PSM` entry threshold (10% or 15% of peak current limit via `CFG`), enters timer-based discontinuous **SINGLE_PULSE** (`I-II-III`), reducing pulse rate down to `~f_SW / 4`.
  - At ultra-light load (`V_O > V_T+(Sleep)` and `V(COMP) < V(COMP,sleep)`), enters **uSleep** (both low-sides ON to keep `HB1`/`HB2` charged, bias circuits off, `I_Q ≈ 60 µA`) if no `SYNC` clock is applied (otherwise enters **PAUSE** keeping PLL active).
  - **PSM-ACM (Automatic Conduction Mode, `LM51770` only, Fig 8-6 `[p.24–25]`)**: In Buck-Boost mode above PSM entry threshold, holds State II continuous input-to-output pass-through and injects minimum State I or State III pulses only as needed, achieving up to ~99% efficiency while retaining full regulation and OCP.

## 8.3.4 Supply Voltage Selection — VMAX Switch `[p.26]`
`VMAX` selects between `VIN` (up to 78 V) and `BIAS` (up to 42 V) using `VT+(VCC,SUP) = 6.5 V` typ (60 mV min hyst):
- Both `> 6.5 V`: selects the **lower** voltage to minimize linear regulator dissipation.
- Only one `> 6.5 V`: selects that rail.
- Both `< 6.5 V`: selects the **higher** voltage.
Three typical configurations: (1) `BIAS = VOUT` (Fig 8-7), (2) `BIAS = VIN` (Fig 8-8), (3) `BIAS = external 12 V aux` (Fig 8-9).

## 8.3.5 Enable and Undervoltage Lockout `[p.27]`
`EN/UVLO` < 0.6 V → Shutdown (`DEVICE_OFF`, ~3 µA); `0.63 V < EN/UVLO < 1.25 V` → Standby (~60 µA, 5 µA hysteresis sink current ON); `EN/UVLO > 1.25 V` → Active (5 µA hysteresis sink current OFF). Falling below `1.20 V` for `td(UVLO) = 30 µs` stops switching immediately.

#### Equation 1: VIN UVLO Rising Turn-On Threshold (`eq_1`) `[p.27]`

$$
V_{(VIN, IT+, UVLO)} = V_{IT+(UVLO)} \times \left(1 + \frac{R_{UVLO,top}}{R_{UVLO,bot}}\right) + R_{UVLO,top} \times I_{(UVLO,hyst)}
$$

- **Python (`V_VIN_IT_plus_UVLO`)**: `V_IT_plus_UVLO * (1.0 + R_UVLO_top / R_UVLO_bot) + R_UVLO_top * I_UVLO_hyst`
- **Conditions**: EN/UVLO voltage rising from standby (> VT+(EN) = 0.63 V) to active (> VT+(UVLO) = 1.25 V).
- **TI Worked Example**: See Eq 30 (p.47-48): with R_UVLO_top=75 kOhm and R_UVLO_bot=20.5 kOhm, turn-on is 6.20 V and hysteresis R_UVLO_top*I_UVLO_hyst = 0.375 V (note p.47 text says target below 5.5 V, while 20.5 kOhm yields 6.20 V turn-on, ~5.59 V turn-off with VT-=1.20 V).

#### Unnumbered Design Formula: UVLO Hysteresis Voltage (Unnumbered) (`eq_u1_uvlo_hyst`) `[p.27,47]`

$$
\Delta V_{UVLO,hyst} = R_{UVLO,top} \times I_{(UVLO,hyst)}
$$

- **Python (`dV_UVLO_hyst`)**: `R_UVLO_top * I_UVLO_hyst`
- **Conditions**: Additional comparator threshold difference (VT+(UVLO) - VT-(UVLO) = 50 mV) also adds 50 mV * (1 + R_UVLO_top / R_UVLO_bot) to total VIN hysteresis.
- **TI Worked Example**: Exact match to Sec 9.2.2.8 (p.47): 'Selecting R_UVLO,top = 75 kOhm gives a UVLO hysteresis of 0.375 V'.


## 8.3.6 Oscillator Frequency Selection & 8.3.7 Frequency Synchronization `[p.27–29]`
- Open `RT` = 75 kHz; Grounded `RT` = 2.5 MHz max; recommended 100 kHz–1.8 MHz. `V(RT) = 0.75 V` typ regulated; avoid capacitance on `RT`.
- `SYNC` internal PLL tracks external clock over ±45% (Sec 6.3) / ±50% (Sec 8.3.7) of `RT` center frequency (locks in 10 cycles typ, detected in ≤3 cycles ≥99 kHz). Valid `SYNC` disables `uSleep` to keep PLL locked.
- **Secondary `SYNC` function `[p.29]`**: Pulled LOW during start-up latches **negative** average current limit polarity; HIGH/clock latches **positive** polarity.

#### Equation 2: Oscillator Frequency Programming Resistor R(RT) (`eq_2`) `[p.27]`

$$
R_{(RT)} = \left(\frac{1}{f_{(sw)}} - 20\,\text{ns}\right) \times 30.3\,\frac{\text{G}\Omega}{\text{s}}
$$

- **Python (`R_RT`)**: `((1.0 / f_sw) - 20e-9) * 30.3e9`
- **Conditions**: Resistor connected from RT pin to AGND. Open RT = 75 kHz; grounded RT = 2.5 MHz max. No external capacitance recommended on RT.
- **TI Worked Example**: EC table p.10 gives R_RT = 16.2 kOhm for f_sw = 1800 kHz typ (formula gives 16.23 kOhm). At 100 kHz formula gives 302.4 kOhm (EC table tests 316 kOhm).

#### Unnumbered Design Formula: Switching Frequency from RT Resistor (Inverse of Eq 2/18) (`eq_u2_fsw_from_rt`) `[p.27,45]`

$$
f_{(sw)} = \frac{1}{\frac{R_{(RT)}}{30.3 \times 10^9\,\Omega/\text{s}} + 20\,\text{ns}}
$$

- **Python (`f_sw`)**: `1.0 / ((R_RT / 30.3e9) + 20e-9)`
- **Conditions**: Exact algebraic inverse of Eq 2 / Eq 18.
- **TI Worked Example**: Matches Fig 6-2 (p.15) and Table 9-3 (p.51): R_RT = 75 kOhm -> 400.8 kHz.


## 8.3.8 Voltage Regulation Loop `[p.29–31]`
Transconductance error amplifier (`gm(ea) = 600 µS`, `VREF = 1.0 V`, `COMP` clamps `0.240 V` to `1.25 V`) sets the bidirectional peak inductor current command (Fig 8-14, Fig 8-15 `[p.30–31]`). Tying `FB > 2.5 V` (`VCC`) at startup latches internal `K = 1/20` divider mode.

#### Equation 3: Voltage Loop Compensation Resistor R(COMP) — External Feedback (`eq_3`) `[p.30]`

$$
R_{(COMP)} = \frac{2\pi \times f_{(BW)}}{gm_{(ea)}} \times \frac{R_{(FB,bot)} + R_{(FB,top)}}{R_{(FB,bot)}} \times \frac{10 \times R_{(CS)} \times C_O}{1 - D_{max}}
$$

- **Python (`R_COMP`)**: `(2.0 * pi * f_BW / gm_ea) * ((R_FB_bot + R_FB_top) / R_FB_bot) * (10.0 * R_CS * C_O / (1.0 - D_max))`
- **Conditions**: External FB divider mode (V(FB) < VT+(SEL,iFB) = 2.5 V at startup). Current sense amplifier gain A_CS = 10 V/V is embedded as the factor 10. For RHPZ-corrected version see Eq 46.

#### Equation 4: Voltage Loop Compensation Resistor R(COMP) — Internal Feedback (`eq_4`) `[p.30]`

$$
R_{(COMP)} = \frac{2\pi \times f_{(BW)}}{gm_{(ea)}} \times 20 \times \frac{10 \times R_{(SNS1)} \times C_O}{1 - D_{max}}
$$

- **Python (`R_COMP`)**: `(2.0 * pi * f_BW / gm_ea) * 20.0 * (10.0 * R_SNS1 * C_O / (1.0 - D_max))`
- **Conditions**: Internal FB mode (FB tied > 2.5 V e.g. to VCC at startup), internal divider K = 1/20 (reciprocal 20), default VOUT = 24 V on LM517701.

#### Equation 5: Voltage Loop Compensation Zero Capacitor C(COMP) (`eq_5`) `[p.30]`

$$
C_{(COMP)} = \frac{1}{2\pi \times f_{(CZ)} \times R_{(COMP)}}
$$

- **Python (`C_COMP`)**: `1.0 / (2.0 * pi * f_CZ * R_COMP)`
- **Conditions**: Common for both internal and external feedback configurations.

#### Equation 6: Voltage Loop High-Frequency Pole Capacitor C(PCOMP) (`eq_6`) `[p.30]`

$$
C_{(PCOMP)} = \frac{1}{2\pi \times 10 \times f_{(BW)} \times R_{(COMP)}}
$$

- **Python (`C_PCOMP`)**: `1.0 / (2.0 * pi * 10.0 * f_BW * R_COMP)`
- **Conditions**: Places high-frequency pole at 10 * f_BW to attenuate switching ripple on COMP. Common for internal and external feedback.

#### Equation 7: Boost Mode Right-Half-Plane Zero Frequency f_RHPZ (`eq_7`) `[p.31]`

$$
f_{RHPZ} = \frac{1}{2\pi} \times \frac{V_{(VOUT)} \times (1 - D_{max})^2}{I_{o,max} \times L}
$$

- **Python (`f_RHPZ`)**: `(1.0 / (2.0 * pi)) * (V_VOUT * ((1.0 - D_max) ** 2)) / (I_o_max * L)`
- **Conditions**: Worst-case (lowest) RHPZ occurs in Boost mode at minimum VIN (maximum D_max) and maximum load current I_o_max.
- **TI Worked Example**: Matches Eq 42 (p.49) worked example: 24.87 kHz (since V_VOUT/I_o_max = R_OUT = 2.0 Ohm).

#### Equation 8: Maximum Recommended Loop Bandwidth — RHPZ Limit (`eq_8`) `[p.31]`

$$
f_{(BW)} < \frac{1}{3} \times f_{RHPZ}
$$

- **Python (`f_BW_max_rhpz`)**: `(1.0 / 3.0) * f_RHPZ`
- **Conditions**: Upper bound inequality: select f_BW strictly below (1/3) * f_RHPZ.
- **TI Worked Example**: Upper bound is 8.29 kHz; Sec 9.2.2.12 Eq 44 selects f_bw = 5 kHz.

#### Equation 9: Maximum Recommended Loop Bandwidth — Switching Frequency Limit (`eq_9`) `[p.31]`

$$
f_{(BW)} < \frac{1}{10} \times (1 - D_{max}) \times f_{(SW)}
$$

- **Python (`f_BW_max_fsw`)**: `(1.0 / 10.0) * (1.0 - D_max) * f_SW`
- **Conditions**: Upper bound inequality: select f_BW strictly below (1/10)*(1 - D_max)*f_SW. Sec 9.2.2.12 (p.50) also notes comparing f_RHP/3 against f_SW/20.

#### Equation 10: Compensation Zero Frequency Placement (`eq_10`) `[p.31]`

$$
f_{CZ} = 1.5 \times f_{pole,boost}
$$

- **Python (`f_CZ`)**: `1.5 * f_pole_boost`
- **Conditions**: Places zero at 1.5x boost output pole (which equals 3x buck output pole).
- **TI Worked Example**: Matches Eq 45 (p.50): f_ZC = 1.8 kHz.

#### Equation 11: Boost Mode Dominating Output Pole Frequency (`eq_11`) `[p.31]`

$$
f_{pole,boost} = \frac{1}{2\pi} \times \frac{2 \times I_{o,max}}{V_{(VOUT)} \times C_o}
$$

- **Python (`f_pole_boost`)**: `(1.0 / (2.0 * pi)) * (2.0 * I_o_max) / (V_VOUT * C_o)`
- **Conditions**: Equivalent to Eq 40 with R_OUT = V_VOUT / I_o_max.
- **TI Worked Example**: Matches Eq 40 (p.49): 1.22 kHz.

#### Unnumbered Design Formula: COMP Voltage to Bidirectional Peak Inductor Current Transfer (Fig 8-15) (`eq_u8_comp_to_ipeak`) `[p.11,12,30,31]`

$$
I_{L(peak,cmd)} = \frac{\text{clamp}\left(\frac{V_{(COMP)} - V_{(COMP,CL0)}}{A_{CS}},\, V_{th-},\, V_{th+}\right)}{R_{CS}}
$$

- **Python (`I_L_peak_cmd`)**: `max(V_th_neg, min(V_th_pos, (V_COMP - V_COMP_CL0) / A_CS)) / R_CS`
- **Conditions**: Active in fPWM (MODE=High). V_COMP > V_COMP_CL0 commands positive (VIN->VOUT) peak current; V_COMP < V_COMP_CL0 commands negative (VOUT->VIN reverse) peak current! Note (1.25 - 0.24)/2 / 10 = 50.5 mV matching LM51770 50 mV limit.
- **TI Worked Example**: At V_COMP = 1.25 V (upper clamp), peak inductor current command hits +50 mV / 1 mOhm = +50 A; at 0.24 V hits -50 A; at 0.745 V commands 0 A.


## 8.3.9 Output Voltage Tracking `[p.31–32]`
Error amplifier selects `min(VREF, V(SS/ATRK), V(DTRK_LPF))` (Fig 8-16 `[p.32]`). Neither tracking pin can raise `VOUT` above the `FB` divider setpoint.
- **Analog (`SS/ATRK`)**: Apply external DAC voltage after soft-start finishes.
- **Digital PWM (`DTRK`)**: 150–500 kHz PWM (≥120 ns min on/off) filtered by 35 kHz internal LPF (±10 mV offset).

#### Unnumbered Design Formula: Digital PWM Tracking Scaled Output Voltage (Unnumbered) (`eq_u4_dtrk_vout`) `[p.32]`

$$
V_{OUT,trk} = D_{DTRK} \times V_{OUT,nom}
$$

- **Python (`V_OUT_trk`)**: `D_DTRK * V_OUT_nom`
- **Conditions**: Active when valid 150-500 kHz PWM signal (>120 ns min on/off) is present on DTRK. Output cannot exceed V_OUT_nom.
- **TI Worked Example**: Sec 8.3.9 (p.32): 'a duty cycle of 30% causes an output voltage of 30% of the selected voltage by the FB divider resistors.'


## 8.3.10 Slope Compensation `[p.32–33]`
Required for duty cycle > 50%. External `R(SLOPE)` between `SLOPE` and `AGND`.

#### Equation 12: Slope Compensation Programming Resistor R(SLOPE) (`eq_12`) `[p.32]`

$$
R_{(SLOPE)} = \frac{L}{R_{(CS)}} \times 50 \times 10^6\,\frac{\text{V}}{\text{As}}
$$

- **Python (`R_SLOPE`)**: `(L / R_CS) * 50e6`
- **Conditions**: Connected between SLOPE pin and AGND. Required for duty cycle > 50%. Identical to Eq 25 (p.47). Note 50e6 V/(A*s) = 50e6 Ohm/s, so (H/Ohm)*(Ohm/s) = Ohm.
- **TI Worked Example**: In Sec 9.2.2.5 (p.47), L=1.8 uH and R_CS=1 mOhm gives 90 kOhm nominal; TI selects smaller R_SLOPE = 69.8 kOhm for stronger slope and better Buck-Boost transition noise immunity.

#### Equation 13: Slope Compensation Upper Bound on R(CS)/L Ratio (`eq_13`) `[p.32]`

$$
\frac{R_{(CS)}}{L} < \frac{1\,\text{V} \times f_{(SW)}}{V_o \times 10}
$$

- **Python (`R_CS_over_L_max`)**: `(1.0 * f_SW) / (V_o * 10.0)`
- **Conditions**: Design constraint: R_CS / L (in Ohm/H = Hz) must be strictly less than f_SW / (10 * V_o).
- **TI Worked Example**: For Sec 9.2 example (f_SW=400 kHz, V_o=16 V), upper bound is 2500 Hz; selected R_CS/L = 1e-3 / 1.8e-6 = 555.6 Hz < 2500 Hz (passes).

#### Equation 14: Slope Compensation Absolute Limits on R(CS)/L Quotient (`eq_14`) `[p.33]`

$$
100\,\text{Hz} < \frac{R_{(CS)}}{L} < 8000\,\text{Hz}
$$

- **Python (`R_CS_over_L_in_range`)**: `100.0 < (R_CS / L) < 8000.0`
- **Conditions**: Hard silicon range for internal slope generator compatibility: 100 Hz < R_CS / L < 8000 Hz (equivalent to 6.25 kOhm < R_SLOPE < 500 kOhm via Eq 12).
- **TI Worked Example**: R_CS / L = 555.6 Hz is well inside (100 Hz, 8000 Hz).


## 8.3.11 Configurable Soft Start `[p.33]`
`10 µA` current source charges `C_SS` from 0 V to `VREF = 1.0 V` in forced DCM (`PWR_UP`). Discharged (`≥500 µs`) on `EN/UVLO` low, `VCC` UVLO, Hiccup OCP, or `TSD`.

#### Equation 15: Soft-Start Capacitor Selection C_SS (`eq_15`) `[p.33]`

$$
C_{SS} = \frac{I_{SS} \times t_{SS}}{V_{Ref}}
$$

- **Python (`C_SS`)**: `(I_SS * t_SS) / V_Ref`
- **Conditions**: Capacitor connected between SS/ATRK and AGND. Identical to Eq 31 (p.48).
- **TI Worked Example**: Matches Eq 31 (p.48): C_SS = 18 nF for t_SS = 1.8 ms.


## 8.3.12 Peak Current Sensor (`CSA`/`CSB`) `[p.33–34]`
Series with main inductor on `SW1` side (`CSA` = `SW1` side, `CSB` = inductor side, supplied from `HB1`, Fig 8-17 `[p.34]`). Senses bidirectional peak current in all modes. Recommend `R(DIFF1) = R(DIFF2) = 10 Ω` with `C(DIFF)` set to 1/10th of minimum on-time.

#### Equation 16: CSA/CSB Differential Current Sense Filter Capacitor C(DIFF) (`eq_16`) `[p.33]`

$$
C_{(DIFF)} = \frac{t_{on,min}}{2\pi \cdot \left(R_{(DIFF1)} + R_{(DIFF2)}\right) \cdot 10}
$$

- **Python (`C_DIFF`)**: `t_on_min / (2.0 * pi * (R_DIFF1 + R_DIFF2) * 10.0)`
- **Conditions**: Sets differential RC filter time constant to 1/10th of the minimum on-time of Buck or Boost mode.
- **TI Worked Example**: Sec 9.2.2.4 (p.47) uses R_DIFF1=R_DIFF2=10 Ohm and C_DIFF=180 pF (corresponds to t_on_min ~ 226 ns at 400 kHz).


## 8.3.13 Current Monitoring and Current Limit Control Loop (`ISNSP`/`ISNSN`/`IMONOUT`) `[p.34–35]`
Optional high-voltage (2.8–78 V common-mode) current sensor can be placed on EITHER input OR output side (Fig 8-18 `[p.35]`). Disable by tying `IMONOUT` to `VCC` at start-up.
- **Monitor Mode (`CFG` Current Limit = DISABLED)**: `gm(IMON) = 1.0 mS` typ, BW 2 MHz.
- **Limiter Mode (`CFG` Current Limit = ENABLED)**: `gm(ILIM) = 200 µS` typ, regulates `|ΔV(ISNS)| = 50 mV` (49–51.7 mV @ 25°C, ~3% accuracy) by clamping the inner peak current command. Compensate `IMONOUT` with an RC network **3× to 5× faster** than the outer voltage loop. Direction latched at startup via `SYNC` (`LOW` = negative limit, `HIGH`/clock = positive limit). If Hiccup is enabled, current limit can trigger hiccup.

#### Equation 17: Current Monitor Output Voltage V(IMONOUT) (`eq_17`) `[p.34]`

$$
V_{(IMONOUT)} = \left(V_{(ISNSP)} - V_{(ISNSN)}\right) \times gm_{(IMON)} \times R_{(IMONOUT)}
$$

- **Python (`V_IMONOUT`)**: `(V_ISNSP - V_ISNSN) * gm_IMON * R_IMONOUT`
- **Conditions**: Valid when CFG pin selects Current Limit = DISABLED (IMON_LIMITER_EN = 0b0, Current Monitor mode) and 0 mV <= V_ISNSP - V_ISNSN <= 50 mV, within IMONOUT headroom limits.

#### Unnumbered Design Formula: Average Current Limit Sense Resistor R_ISNS (Unnumbered) (`eq_u5_risns_ilim`) `[p.11,34,54]`

$$
R_{ISNS} = \frac{\Delta V_{(ISNS)}}{I_{LIM}}
$$

- **Python (`R_ISNS`)**: `dV_ISNS / I_LIM`
- **Conditions**: CFG selects Current Limit = ENABLED. SYNC high/clock at start-up -> positive limit (V_ISNSP - V_ISNSN = +50 mV); SYNC low at start-up -> negative limit (V_ISNSN - V_ISNSP = +50 mV, e.g. battery charging in Sec 9.3.1).
- **TI Worked Example**: For 5 A CC charge limit: R_ISNS = 50 mV / 5 A = 10 mOhm (accuracy 49..51.7 mV -> 4.90..5.17 A, ~3%).


## 8.3.14 Short Circuit – Hiccup Protection & 8.3.15 nFLT / Protections `[p.35–37]`
- **Cycle-by-Cycle Peak OCP & Hiccup**: If sustained peak OCP (`±50 mV` on `LM51770`, `±75 mV` on `LM517701`) exceeds **1 ms** on-time with Hiccup enabled, controller stops switching, discharges `C_SS`, waits **24 ms** off-time, then soft-starts again.
- **nFLT Open-Drain Logic (Fig 8-19 `[p.36]`)**: De-glitched (≤37 µs) fault/PG flag pulled low on `!R2D_DONE || !BOOT_DONE`, `!(BUBO_EN && PG)`, `OVP1 || OVP2`, `CL_OCP && !PG`, `UVLO`, `TSD`, or `BOOT_ERR`. PG window: 95% rising / 90% falling `VREF` (masked during SS).
- **OVP1 (FB)**: 110% rising / 105% falling `VREF` (10 µs de-glitch, tracks `ATRK`/`DTRK`, disabled in PSM & SS).
- **OVP2 (VOUT)**: Direct `VOUT` pin clamp at `83.5 V` typ (80.5–86 V), tri-stating switch nodes (protects against shorted FB).
- **IVP (VIN)**: Direct `VIN` overvoltage protection (`80.5–86 V`) disables `fPWM` during reverse current flow if input source cannot sink current; restores `fPWM` once `VIN` falls below threshold.
- **Bootstrap UVLO / OV Clamp**: Stops converter if `V(HBx)-V(SWx) < 2.8 V` (restarts >3.0 V); clamps above `5.5 V` typ.
- **Thermal Shutdown (TSD)**: Stops switching and discharges `C_SS` at `164°C` typ; auto-restarts after `15°C` hysteresis (`~149°C`).

## 8.3.16 Device Configuration Pin (`CFG`) — Table 8-1 `[p.37–38, p.14]`
Read and latched during power-up (`READ_R2D` → `HOLD_R2D`) using internal 33 kΩ reference resistor.

| # | R2D_Setting | R(CFG)_Table8_1_kOhm | R(CFG)_EC_TYP_kOhm | R(CFG)_EC_MIN_kOhm | R(CFG)_EC_MAX_kOhm | DRSS | SCP_Hiccup_Mode | PSM_Entry_Threshold | Current_Limit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 0 | 0.0 | 0.0 | — | 0.1 | DISABLED | DISABLED | 10% | DISABLED |
| 2 | 1 | 0.511 | 0.511 | 0.49567 | 0.52633 | ENABLED | DISABLED | 10% | DISABLED |
| 3 | 2 | 1.15 | 1.15 | 1.1155 | 1.1845 | DISABLED | ENABLED | 10% | DISABLED |
| 4 | 3 | 1.9 | 1.87 | 1.8139 | 1.9261 | ENABLED | ENABLED | 10% | DISABLED |
| 5 | 4 | 2.7 | 2.74 | 2.6578 | 2.8222 | DISABLED | DISABLED | 10% | ENABLED |
| 6 | 5 | 3.8 | 3.83 | 3.7151 | 3.9449 | ENABLED | DISABLED | 10% | ENABLED |
| 7 | 6 | 5.1 | 5.11 | 4.9567 | 5.2633 | DISABLED | ENABLED | 10% | ENABLED |
| 8 | 7 | 6.5 | 6.49 | 6.2953 | 6.6847 | ENABLED | ENABLED | 10% | ENABLED |
| 9 | 8 | 8.3 | 8.25 | 8.0025 | 8.4975 | DISABLED | DISABLED | 15% | DISABLED |
| 10 | 9 | 10.5 | 10.5 | 10.185 | 10.815 | ENABLED | DISABLED | 15% | DISABLED |
| 11 | 10 | 13.3 | 13.3 | 12.901 | 13.699 | DISABLED | ENABLED | 15% | DISABLED |
| 12 | 11 | 16.2 | 16.2 | 15.714 | 16.686 | ENABLED | ENABLED | 15% | DISABLED |
| 13 | 12 | 20.5 | 20.5 | 19.885 | 21.115 | DISABLED | DISABLED | 15% | ENABLED |
| 14 | 13 | 24.9 | 24.9 | 24.153 | 25.647 | ENABLED | DISABLED | 15% | ENABLED |
| 15 | 14 | 30.1 | 30.1 | 29.197 | 31.003 | DISABLED | ENABLED | 15% | ENABLED |
| 16 | 15 | 36.5 | 36.5 | 35.405 | 37.595 | ENABLED | ENABLED | 15% | ENABLED |

## 8.3.17 Dual Random Spread Spectrum — DRSS `[p.38]`
Combines low-frequency triangular modulation (with randomized triangle period) and cycle-by-cycle high-frequency random dithering over `±7.8%` (`0.922×` to `1.078× f_SW`, Fig 8-20 `[p.38]`). Automatically disabled when external `SYNC` clock is active.

## 8.3.18 Gate Driver & External Gate Driver Support `[p.39–41]`
- Four 5 V logic-level nMOS drivers (12 ns rise/fall into 3.3 nF; 0.6–1.6 Ω Ron) with integrated HV bootstrap diodes and cross-half-bridge bootstrap refresh enabling 100% duty cycle without charge pump.
- **Shoot-through protection**: Complementary FET turn-on waits for BOTH `tt(dead)` (19/36 ns @ 1.8 MHz; 26/44 ns @ 100 kHz) AND opposing gate falling below `37%` of `VCC` or `V(HBx)-V(SWx)`.
- **External Gate Driver Support (Fig 8-22 `[p.40–41]`)**: Drive external higher-`V_GS` drivers via `HO1_LL`/`LO1` and `HO2_LL`/`LO2` with `HO1`/`HO2` floating, keeping `HB1`/`HB2` bootstrap caps populated to power the `CSA`/`CSB` current sense amp.

## 8.4 Device Functional Modes (Top-Level FSM, Fig 8-23) `[p.42–43]`
`DEVICE_OFF` (`V(EN) < VT-(EN)`) ↔ `MAIN_LOGIC_ON` containing:
1. `POWER_STAGE_OFF` (`HOLD_R2D` ↔ `READ_R2D`; discharges `C_SS`)
2. `POWER_STAGE_ACTIVE` (entered when `r2d_read_done && V(EN/UVLO)>VT+(UVLO) && V(VCC)>VT+(VCC) && BOOT_UV==0`; runs soft-start ramp in forced DCM on every entry)
3. `TSD` (`T_J > 164°C` → discharges `C_SS`; returns to `POWER_STAGE_ACTIVE` when `T_J < 149°C`).
