# Section 9.1–9.4: Application, Detailed Design Procedure, and Bidirectional Power Backup `[p.44–58]`

## 9.1–9.2.1 Typical Application & Design Requirements `[p.44–45]`
Figure 9-1 `[p.44]` shows the standard 4-switch buck-boost schematic (`Q1`/`Q2` on `VIN`–`SW1`, `R_CS` + `L_F` between `SW1`–`SW2`, `Q3`=`HO2` / `Q4`=`LO2` on `SW2`–`VOUT`, `R_ISNS(OUT)` on `VOUT`).

### Table 9-1. Design Parameters (TI Worked Example) `[p.45]`
| Parameter | Value |
| --- | --- |
| VI minimum | 6V |
| VI typical = VI start-up | 13.5V |
| VI maximum | 36V |
| VO nominal | 16V |
| PO maximum | 128W |

## 9.2.2 Detailed Design Procedure (Exact TI Equations 18–48) `[p.45–51]`

### 9.2.2.2 Frequency `[p.45]`
#### Equation 18: Switching Frequency Resistor R(RT) (Design Procedure) (`eq_18`) `[p.45]`

$$
R_{(RT)} = \left(\frac{1}{f_{sw}} - 20\,\text{ns}\right) \times 30.3\,\frac{\text{G}\Omega}{\text{s}}
$$

- **Python (`R_RT`)**: `((1.0 / f_sw) - 20e-9) * 30.3e9`
- **Conditions**: Identical to Eq 2 (p.27).
- **TI Worked Example**: Formula yields 75.14 kOhm (matching Table 9-3 BOM p.51 R_RT = 75 kOhm and Fig 6-2 p.15 showing 400 kHz at 75 kOhm!). Note Sec 9.2.2.2 prose p.45 states 78.7 kOhm (which corresponds to ~382 kHz).


### 9.2.2.3 Feedback Divider `[p.45–46]`
#### Equation 19: External Feedback Divider Upper Resistor R_FB,top (`eq_19`) `[p.45]`

$$
R_{FB,top} = \frac{V_{(VOUT)} - V_{(REF)}}{V_{(REF)}} \times R_{FB,bot}
$$

- **Python (`R_FB_top`)**: `((V_VOUT - V_REF) / V_REF) * R_FB_bot`
- **Conditions**: External feedback divider mode.
- **TI Worked Example**: Sec 9.2.2.3 selects standard R_FB,top = 71.5 kOhm and R_FB,bot = 4.7 kOhm (giving V_OUT = 16.21 V; or with 4.77 kOhm calc / 4.87 kOhm E48 in Table 9-2).

#### Unnumbered Design Formula: Output Voltage from External Feedback Divider (Inverse of Eq 19) (`eq_u3_vout_ext_fb`) `[p.29,45]`

$$
V_{(VOUT)} = V_{(REF)} \times \left(1 + \frac{R_{FB,top}}{R_{FB,bot}}\right)
$$

- **Python (`V_VOUT`)**: `V_REF * (1.0 + (R_FB_top / R_FB_bot))`
- **Conditions**: External FB divider mode (V(FB) < 2.5 V at startup).
- **TI Worked Example**: Exact match to Table 9-2 (p.46) 24V row: VO Nominal = 23.63 V.


#### Table 9-2. FB Pin Resistor Divider Examples with `R_FB,top = 71.5 kΩ` `[p.45–46]`
| VO - Target | RFB,bot - Calculation | RFB,bot - E48 Series | VO Nominal | Error from FB Resistor |
| --- | --- | --- | --- | --- |
| 5V | 17.9kΩ | 17.8kΩ | 5.02V | 0.3% |
| 9V | 8.94kΩ | 9.09kΩ | 8.87V | -1.5% |
| 12V | 6.50kΩ | 6.49kΩ | 12.02V | 0.1% |
| 16V | 4.77kΩ | 4.87kΩ | 15.68V | -2.0% |
| 24V | 3.11kΩ | 3.16kΩ | 23.63V | -1.6% |
| 28V | 2.65kΩ | 2.61kΩ | 28.39V | 1.4% |
| 36V | 2.04kΩ | 2.05kΩ | 35.88V | -0.3% |
| 42V | 1.74kΩ | 1.78kΩ | 41.17V | -2.0% |
| 48V | 1.5kΩ | 1.5kΩ | 47.43V | -1.2% |
| 60V | 1.2kΩ | 1.2kΩ | 60.09V | 0.2% |

### 9.2.2.4 Inductor and Current Sense Resistor Selection `[p.46–47]`
#### Equation 20: Boost Mode Target Inductance L_BOOST (20% Ripple) (`eq_20`) `[p.46]`

$$
L_{BOOST} = \frac{V_{IN(MIN)}^2 \times \left(V_{OUT} - V_{IN(MIN)}\right)}{0.2 \times I_{OUT(MAX)} \times f_{SW} \times V_{OUT}^2}
$$

- **Python (`L_BOOST`)**: `((V_IN_MIN ** 2) * (V_OUT - V_IN_MIN)) / (0.2 * I_OUT_MAX * f_SW * (V_OUT ** 2))`
- **Conditions**: Boost mode (V_IN_MIN < V_OUT). Targets peak-to-peak inductor ripple Delta_IL = 20% (0.2) of max average inductor current I_OUT_MAX * V_OUT / V_IN_MIN.
- **TI Worked Example**: TI prints 2.21 uH (matches f_SW = 397.7 kHz; exact 400 kHz gives 2.20 uH). TI selects 1.8 uH standard inductor.

#### Equation 21: Boost Mode Peak-to-Peak Inductor Current Ripple (`eq_21`) `[p.46]`

$$
I_{L(PEAK,PEAK)} = \left(1 - \frac{V_{IN(MIN)}}{V_{OUT}}\right) \times \frac{V_{IN(MIN)}}{L \times f_{SW}}
$$

- **Python (`I_L_PEAK_PEAK`)**: `(1.0 - (V_IN_MIN / V_OUT)) * (V_IN_MIN / (L * f_SW))`
- **Conditions**: Boost mode CCM (V_IN_MIN < V_OUT).
- **TI Worked Example**: TI prints 5.23 A (matches f_SW ~ 398 kHz; exact 400 kHz gives 5.21 A).

#### Equation 22: Maximum Average Input (Inductor) Current at Minimum VIN (`eq_22`) `[p.46]`

$$
I_{IN,AVG(MAX)} = \frac{V_{OUT} \times I_{OUT(MAX)}}{95\% \times V_{IN(MIN)}}
$$

- **Python (`I_IN_AVG_MAX`)**: `(V_OUT * I_OUT_MAX) / (eta * V_IN_MIN)`
- **Conditions**: Boost mode worst-case average inductor current occurs at minimum VIN and maximum output power.
- **TI Worked Example**: TI prints 22.5 A.

#### Equation 23: Inductor Peak Current Sense Resistor R_CS (`eq_23`) `[p.46]`

$$
R_{CS} = \frac{V_{th+(CSB-CSA),min}}{\left(I_{IN,AVG(MAX)} + \frac{1}{2} I_{L(PEAK,PEAK)}\right) \times 1.2}
$$

- **Python (`R_CS`)**: `V_th_CS_min / ((I_IN_AVG_MAX + 0.5 * I_L_PEAK_PEAK) * 1.2)`
- **Conditions**: Includes 20% headroom factor (1.2) for dynamic load step transients so peak current limit does not trip at full load.
- **TI Worked Example**: Exact match: TI prints 1.41 mOhm, then selects 1.0 mOhm (3x 3 mOhm in parallel).

#### Equation 24: Maximum Power Dissipation in R_CS (`eq_24`) `[p.46]`

$$
P_{R_{CS}(MAX)} = \left(\frac{V_{th+(CSB-CSA),max}}{R_{CS}}\right)^2 \times R_{CS} \times \left(1 - \frac{V_{OUT}}{V_{IN(MAX)}}\right)
$$

- **Python (`P_RCS_MAX`)**: `((V_th_CS_max / R_CS) ** 2) * R_CS * (1.0 - (V_OUT / V_IN_MAX))`
- **Conditions**: Evaluated at VIN(MAX) in buck current-limit / short-circuit regime. Note: during boost mode continuous full-load operation, R_CS conducts continuously (duty factor = 1), so also check I_L_RMS^2 * R_CS.
- **TI Worked Example**: Exact match: TI prints 1.84 W.

Also apply Equation 16 (`C_DIFF`) with `R_DIFF1 = R_DIFF2 = 10 Ω` (`180 pF` selected in example) `[p.47]`.

### 9.2.2.5 Slope Compensation `[p.47]`
#### Equation 25: Slope Compensation Resistor R_SLOPE (Design Procedure) (`eq_25`) `[p.47]`

$$
R_{SLOPE} = \frac{L_1}{R_{CS}} \times 50\,\frac{\text{MV}}{\text{As}}
$$

- **Python (`R_SLOPE`)**: `(L_1 / R_CS) * 50e6`
- **Conditions**: Identical to Eq 12 (p.32). Gives nominal half-dead-beat stability margin; smaller R_SLOPE gives larger slope ramp for better buck-boost transition noise immunity. Must satisfy Eq 13 and Eq 14.
- **TI Worked Example**: Nominal Eq 25 = 90 kOhm; TI selects smaller 69.8 kOhm for improved transition-region noise immunity.

Verify `R_CS / L` satisfies Equations 13 and 14 (`p.32–33`). Smaller `R_SLOPE` yields larger slope signal for better Buck-Boost transition noise immunity (TI selects `69.8 kΩ` vs `90 kΩ` nominal).

### 9.2.2.6 Output Capacitor & 9.2.2.7 Input Capacitor `[p.47]`
#### Equation 26: Output Capacitor RMS Ripple Current (Boost Mode) (`eq_26`) `[p.47]`

$$
I_{COUT(RMS)} = I_{OUT} \times \sqrt{\frac{V_{OUT}}{V_{IN}} - 1}
$$

- **Python (`I_COUT_RMS`)**: `I_OUT * sqrt((V_OUT / V_IN) - 1.0)`
- **Conditions**: Boost mode (V_OUT > V_IN); worst case at minimum VIN.
- **TI Worked Example**: Exact match: TI prints 10.3 A.

#### Equation 27: Output Capacitor ESR Voltage Ripple (Boost Mode) (`eq_27`) `[p.47]`

$$
\Delta V_{RIPPLE(ESR)} = \frac{I_{OUT} \times V_{OUT}}{V_{IN(MIN)}} \times ESR
$$

- **Python (`dV_RIPPLE_ESR`)**: `(I_OUT * V_OUT / V_IN_MIN) * ESR`
- **Conditions**: Boost mode at minimum VIN (pulse current amplitude ~ I_L_avg = I_OUT*V_OUT/V_IN_MIN).
- **TI Worked Example**: Exact match: TI prints 42.6 mV.

#### Equation 28: Output Capacitor Capacitive Voltage Ripple (Boost Mode) (`eq_28`) `[p.47]`

$$
\Delta V_{RIPPLE(COUT)} = \frac{I_{OUT} \times \left(1 - \frac{V_{IN(MIN)}}{V_{OUT}}\right)}{C_{OUT} \times f_{SW}}
$$

- **Python (`dV_RIPPLE_COUT`)**: `(I_OUT * (1.0 - (V_IN_MIN / V_OUT))) / (C_OUT * f_SW)`
- **Conditions**: Boost mode at minimum VIN (duty cycle D = 1 - V_IN_MIN/V_OUT).
- **TI Worked Example**: Exact match: TI prints 96 mV.

#### Equation 29: Input Capacitor RMS Ripple Current (Buck Mode) (`eq_29`) `[p.47]`

$$
I_{CIN(RMS)} = I_{OUT} \times \sqrt{D \times (1 - D)}
$$

- **Python (`I_CIN_RMS`)**: `I_OUT * sqrt(D * (1.0 - D))`
- **Conditions**: Buck mode (V_IN > V_OUT). Maximum occurs at D = 0.5.
- **TI Worked Example**: Exact match: TI prints 4.0 A.


### 9.2.2.8 UVLO Divider & 9.2.2.9 Soft-Start Capacitor `[p.47–48]`
#### Equation 30: UVLO Divider Turn-On Threshold (Design Procedure) (`eq_30`) `[p.48]`

$$
V_{(VIN, IT+, UVLO)} = V_{IT+(UVLO)} \times \left(1 + \frac{R_{UVLO,top}}{R_{UVLO,bot}}\right) + R_{UVLO,top} \times I_{(UVLO,hyst)}
$$

- **Python (`V_VIN_IT_plus_UVLO`)**: `V_IT_plus_UVLO * (1.0 + R_UVLO_top / R_UVLO_bot) + R_UVLO_top * I_UVLO_hyst`
- **Conditions**: Identical to Eq 1 (p.27).
- **TI Worked Example**: Hysteresis R_UVLO_top * I_UVLO_hyst = 0.375 V; turn-on = 6.20 V (see Eq 1 note).

#### Equation 31: Soft-Start Capacitor Selection C_SS (Design Procedure) (`eq_31`) `[p.48]`

$$
C_{SS} = \frac{I_{SS} \times t_{SS}}{V_{Ref}}
$$

- **Python (`C_SS`)**: `(I_SS * t_SS) / V_Ref`
- **Conditions**: Identical to Eq 15 (p.33).
- **TI Worked Example**: Exact match: TI prints 18 nF for 1.8 ms.


### 9.2.2.10 MOSFETs QH1 (Q1) and QL1 (Q2) `[p.48]`
#### Equation 32: Buck High-Side MOSFET QH1 (HO1) Conduction Loss in Boost Mode (`eq_32`) `[p.48]`

$$
P_{COND(QH1)} = \left(I_{OUT} \times \frac{V_{OUT}}{V_{IN}}\right)^2 \times R_{DS,On(QH1)}
$$

- **Python (`P_COND_QH1_boost`)**: `((I_OUT * (V_OUT / V_IN)) ** 2) * R_DS_On_QH1`
- **Conditions**: Boost mode: QH1 is continuously ON (100% duty) carrying average input current I_OUT * V_OUT / V_IN (ripple term neglected).

#### Equation 33: Buck High-Side MOSFET QH1 (HO1) Conduction Loss in Buck Mode (`eq_33`) `[p.48]`

$$
P_{COND(QH1)} = \left(I_{OUT} \times \frac{V_{OUT}}{V_{IN}}\right)^2 \times R_{DS,On(QH1)}
$$

- **Python (`P_COND_QH1_buck`)**: `((I_OUT * (V_OUT / V_IN)) ** 2) * R_DS_On_QH1`
- **Conditions**: VERBATIM TI PRINTED FORMULA on p.48. CAUTION: TI appears to have copy-pasted Eq 32 here; physically in buck mode QH1 conducts I_OUT for duty D = V_OUT/V_IN, giving P_COND(QH1,buck) = (V_OUT/V_IN) * I_OUT^2 * R_DS_On(QH1) (linear in D, not D^2).

#### Equation 34: Buck High-Side MOSFET QH1 (HO1) Switching Loss in Buck Mode (`eq_34`) `[p.48]`

$$
P_{SW(QH1)} = \frac{1}{2} \times V_{IN} \times I_{OUT} \times (t_r + t_f) \times f_{SW}
$$

- **Python (`P_SW_QH1_buck`)**: `0.5 * V_IN * I_OUT * (t_r + t_f) * f_SW`
- **Conditions**: Buck mode hard-switching overlap loss of QH1.

#### Equation 35: Buck Low-Side MOSFET QL1 (LO1) Conduction Loss in Buck Mode (`eq_35`) `[p.48]`

$$
P_{COND(QL1)} = \left(1 - \frac{V_{OUT}}{V_{IN}}\right) \times I_{OUT}^2 \times R_{DS,On(QL1)}
$$

- **Python (`P_COND_QL1_buck`)**: `(1.0 - (V_OUT / V_IN)) * (I_OUT ** 2) * R_DS_On_QL1`
- **Conditions**: Buck mode synchronous rectifier conduction loss (duty = 1 - V_OUT/V_IN).


### 9.2.2.11 MOSFETs QH2 (Q3/HO2) and QL2 (Q4/LO2) `[p.48–49]`
#### Equation 36: Boost High-Side MOSFET QH2 (HO2) Conduction Loss in Buck Mode (`eq_36`) `[p.48]`

$$
P_{COND(QH2)} = I_{OUT}^2 \times R_{DS,On(QH2)}
$$

- **Python (`P_COND_QH2_buck`)**: `(I_OUT ** 2) * R_DS_On_QH2`
- **Conditions**: Buck mode: QH2 (HO2) is continuously ON (100% duty) conducting I_OUT.

#### Equation 37: Boost Low-Side MOSFET QL2 (LO2) Conduction Loss in Boost Mode (`eq_37`) `[p.49]`

$$
P_{COND(QL2)} = \left(1 - \frac{V_{IN}}{V_{OUT}}\right) \times \left(I_{OUT} \times \frac{V_{OUT}}{V_{IN}}\right)^2 \times R_{DS,On(QL2)}
$$

- **Python (`P_COND_QL2_boost`)**: `(1.0 - (V_IN / V_OUT)) * ((I_OUT * (V_OUT / V_IN)) ** 2) * R_DS_On_QL2`
- **Conditions**: Boost mode active switch conduction loss (duty D = 1 - V_IN/V_OUT).

#### Equation 38: Boost Low-Side MOSFET QL2 (LO2) Switching Loss in Boost Mode (`eq_38`) `[p.49]`

$$
P_{SW(QL2)} = \frac{1}{2} \times V_{OUT} \times \left(I_{OUT} \times \frac{V_{OUT}}{V_{IN}}\right) \times (t_r + t_f) \times f_{SW}
$$

- **Python (`P_SW_QL2_boost`)**: `0.5 * V_OUT * (I_OUT * (V_OUT / V_IN)) * (t_r + t_f) * f_SW`
- **Conditions**: Boost mode hard-switching overlap loss of QL2.

#### Equation 39: Boost High-Side MOSFET QH2 (HO2) Conduction Loss in Boost Mode (`eq_39`) `[p.49]`

$$
P_{COND(QH2)} = \frac{V_{IN}}{V_{OUT}} \times \left(I_{OUT} \times \frac{V_{OUT}}{V_{IN}}\right)^2 \times R_{DS,On(QH2)}
$$

- **Python (`P_COND_QH2_boost`)**: `(V_IN / V_OUT) * ((I_OUT * (V_OUT / V_IN)) ** 2) * R_DS_On_QH2`
- **Conditions**: Boost mode synchronous rectifier conduction loss (duty = 1 - D = V_IN / V_OUT).


### 9.2.2.12 Output Voltage Frequency Compensation `[p.49–50]`
#### Unnumbered Design Formula: Boost Mode Maximum Duty Cycle D_MAX (Unnumbered) (`eq_u6_dmax_boost`) `[p.30,49]`

$$
D_{MAX} = 1 - \frac{V_{IN(MIN)}}{V_{OUT}}
$$

- **Python (`D_MAX`)**: `1.0 - (V_IN_MIN / V_OUT)`
- **Conditions**: Ideal CCM boost duty cycle at minimum VIN (used in Eq 3, 4, 7, 9, 42, 46).
- **TI Worked Example**: Matches Eq 42 worked example (D_MAX = 0.625 -> f_RHP = 24.87 kHz).

#### Equation 40: Boost Power Stage Output Pole Frequency f_p1(boost) (`eq_40`) `[p.49]`

$$
f_{p1(boost)} = \frac{1}{2\pi}\left(\frac{2}{R_{OUT} \times C_{OUT}}\right)
$$

- **Python (`f_p1_boost`)**: `(1.0 / (2.0 * pi)) * (2.0 / (R_OUT * C_OUT))`
- **Conditions**: Equivalent to Eq 11 with R_OUT = V_OUT / I_OUT_MAX.
- **TI Worked Example**: Exact match: TI prints 1.22 kHz.

#### Equation 41: Output Capacitor ESR Zero Frequency f_z1 (`eq_41`) `[p.49]`

$$
f_{z1} = \frac{1}{2\pi}\left(\frac{1}{R_{ESR} \times C_{OUT}}\right)
$$

- **Python (`f_z1`)**: `(1.0 / (2.0 * pi)) * (1.0 / (R_ESR * C_OUT))`
- **Conditions**: Same for both boost and buck modes.
- **TI Worked Example**: Exact match: TI prints 61.2 kHz (corresponds to R_ESR = 20 mOhm for C_OUT = 130 uF; note p.47 used 2 mOhm for ESR ripple which would give 612 kHz).

#### Equation 42: Boost Power Stage RHP Zero Frequency f_RHP (`eq_42`) `[p.49]`

$$
f_{RHP} = \frac{1}{2\pi}\left(\frac{R_{OUT} \times (1 - D_{MAX})^2}{L_1}\right)
$$

- **Python (`f_RHP`)**: `(1.0 / (2.0 * pi)) * (R_OUT * ((1.0 - D_MAX) ** 2) / L_1)`
- **Conditions**: Equivalent to Eq 7 (p.31) with R_OUT = V_OUT / I_o_max.
- **TI Worked Example**: Exact match: TI prints 24.87 kHz.

#### Equation 43: Buck Power Stage Output Pole Frequency f_p1(buck) (`eq_43`) `[p.49]`

$$
f_{p1(buck)} = \frac{1}{2\pi}\left(\frac{1}{R_{OUT} \times C_{OUT}}\right)
$$

- **Python (`f_p1_buck`)**: `(1.0 / (2.0 * pi)) * (1.0 / (R_OUT * C_OUT))`
- **Conditions**: Buck mode dominant output pole (half of boost output pole frequency).
- **TI Worked Example**: Exact match: TI prints 612 Hz.

#### Equation 44: Target Loop Crossover Bandwidth f_bw (Worked Example Selection) (`eq_44`) `[p.49]`

$$
f_{bw} = 5\,\text{kHz} \quad \left(\text{rule: } f_{bw} < \min\left(\frac{f_{RHP}}{3},\, \frac{f_{SW}}{20}\right)\right)
$$

- **Python (`f_bw_upper_bound`)**: `min(f_RHP / 3.0, f_SW / 20.0)`
- **Conditions**: Datasheet Eq 44 prints the chosen value f_bw = 5 kHz for the worked example. Prose on p.49-50 specifies choosing f_bw < min(f_RHP/3, f_SW/20) (and Eq 9 also gives f_BW < (1-D_max)*f_SW/10).
- **TI Worked Example**: Upper bound is min(8.29 kHz, 20 kHz) = 8.29 kHz; TI selects 5 kHz conservatively.

#### Equation 45: Compensation Zero Frequency f_ZC (Worked Example Selection) (`eq_45`) `[p.50]`

$$
f_{ZC} = 1.8\,\text{kHz} \quad \left(\text{rule: } f_{ZC} = 1.5 \times f_{p1(boost)}\right)
$$

- **Python (`f_ZC`)**: `1.5 * f_p1_boost`
- **Conditions**: Datasheet Eq 45 prints f_ZC = 1.8 kHz, from prose rule 1.5 * f_p1(boost) (= 3 * f_p1(buck)).
- **TI Worked Example**: 1.5 * 1.22 kHz = 1.83 kHz, rounded to 1.8 kHz in Eq 45.

#### Equation 46: Compensation Gain Resistor R_C1 (with RHPZ Attenuation Factor) (`eq_46`) `[p.50]`

$$
R_{C1} = \frac{2\pi \times f_{bw}}{gm_{EA}} \times \frac{R_{FB1} + R_{FB2}}{R_{FB2}} \times \frac{A_{CS} \times R_{CS} \times C_{OUT}}{1 - D_{MAX}} \times \frac{1}{\sqrt{1 + \left(\frac{f_{bw}}{f_{RHP}}\right)^2}}
$$

- **Python (`R_C1`)**: `(2.0 * pi * f_bw / gm_EA) * ((R_FB1 + R_FB2) / R_FB2) * (A_CS * R_CS * C_OUT / (1.0 - D_MAX)) / sqrt(1.0 + ((f_bw / f_RHP) ** 2))`
- **Conditions**: More accurate version of Eq 3 including the RHPZ magnitude factor 1 / sqrt(1 + (f_bw / f_RHP)^2). Verified visually against p.50 PNG.
- **TI Worked Example**: Note: with gm_EA=600 uS (LM51770 EC p.12), exact formula gives 2.89 kOhm; TI's printed 1.9 kOhm matches gm_EA ~ 900 uS or A_CS*C_OUT scaling from an earlier LM5176/LM5177 example. Always use LM51770's EC gm_EA = 600 uS and A_CS = 10 in new designs!

#### Equation 47: Compensation Zero Capacitor C_C1 (`eq_47`) `[p.50]`

$$
C_{C1} = \frac{1}{2\pi \times f_{ZC} \times R_{C1}}
$$

- **Python (`C_C1`)**: `1.0 / (2.0 * pi * f_ZC * R_C1)`
- **Conditions**: Identical to Eq 5 (p.30).
- **TI Worked Example**: TI prints 45.8 nF (using f_ZC=1.83 kHz -> 1/(2*pi*1830*1900)=45.77 nF!), and selects standard 47 nF.

#### Equation 48: Compensation High-Frequency Pole Capacitor C_C2 (`eq_48`) `[p.50]`

$$
C_{C2} = \frac{1}{2\pi \times f_{pc2} \times R_{C1}}
$$

- **Python (`C_C2`)**: `1.0 / (2.0 * pi * f_pc2 * R_C1)`
- **Conditions**: Place f_pc2 at 7x to 10x f_bw (matches Eq 6 with 10*f_BW). CAUTION: TI prose on p.50 has a typo saying 'f_pc2 = 6 kHz', while the computed result 1.68 nF uses f_pc2 = 50 kHz = 10 * f_bw!
- **TI Worked Example**: Exact match to TI's 1.68 nF using f_pc2 = 10 * f_bw = 50 kHz (TI prose typo says 6 kHz). TI selects standard 1.8 nF.


### 9.2.2.13 External Component Selection — Table 9-3 `[p.51]`
| Reference | Description | Part Number |
| --- | --- | --- |
| RCOMP | 1.91kΩ | — |
| CCOMP1 | 47nF, 50V Ceramic Capacitor | — |
| CCOMP2 | 1.8nF, 50V Ceramic Capacitor | — |
| CSS | 18nF, 50V Ceramic Capacitor or 20nF, 80V Ceramic Capacitor | GCM21B5C1H183JA16 or GCM21B5C1K203JA16 |
| RFB,top | 71.5kΩ | — |
| RFB,bot | 4.7kΩ | — |
| RnFLT | 10kΩ | — |
| RIMONOUT | 82kΩ | — |
| CIN1 | 2x 10µF, 50V Ceramic Capacitor | GCM32EC71H106KA03 |
| CIN2 | 1x 100µF, 63V Aluminum Capacitor | PCR1J101MCL1GS |
| M1 | N-Channel 40V MOSFET, RDS(on) = 4.3mΩ | SQJ422EP |
| M2 | N-Channel 40V MOSFET, RDS(on) = 4.3mΩ | SQJ422EP |
| M3 | N-Channel 40V MOSFET, RDS(on) = 4.3mΩ | SQJ422EP |
| M4 | N-Channel 40V MOSFET, RDS(on) = 4.3mΩ | SQJ422EP |
| RCS | 1.00mΩ | 3xKRL2012E-C-R003-F |
| L1 | 1.8µH, DCR = 3.2mΩ | IHLP-5050FD-A1 |
| COUT1 | 5x 10µF, 50V Ceramic Capacitor | GCM32EC71H106KA03 |
| COUT2 | 1x 100µF, 63V Aluminum Capacitor | PCR1J101MCL1GS |
| RISNS | 4mΩ | KRL2012E-C-R004-F |
| CBST1 | 0.1µF, 35V Ceramic Capacitor | GRT033R6YA104KE01 |
| CBST2 | 0.1µF, 35V Ceramic Capacitor | GRT033R6YA104KE01 |
| CVCC | 47µF, 6.3V Ceramic Capacitor | GRM188R60J476ME15D |
| RUVLO,top | 75kΩ | — |
| RUVLO,bot | 20.5kΩ | — |
| RSLOPE | 69.8kΩ | — |
| RCFG | 13.3kΩ | — |
| RRT | 75kΩ | — |

## 9.2.3 Application Curves Summary `[p.52–54]`
- **Fig 9-2 to 9-8 `[p.52–53]`**: Start-up, fPWM (`MODE = VCC`) and PSM (`MODE = 0 V`) inductor current waveforms across Boost (`6 V -> 12 V`), Buck-Boost (`12 V -> 12 V`), and Buck (`24 V -> 12 V`).
- **Fig 9-9 `[p.53]`**: Seamless `VIN` ramp from 6 V to 24 V at `VO = 12 V, IO = 6 A` in fPWM with minimal output voltage transition ripple.
- **Fig 9-10 to 9-15 `[p.53–54]`**: Efficiency vs `I_O` and `V_IN`; at `VO = 24 V, IO = 5 A` (Fig 9-15 `[p.54]`, same as front-page curve `[p.1]`), efficiency peaks near **98.8% at `VIN ≈ 24–26 V`** in PSM-ACM (vs ~95% in fPWM Buck-Boost, jumping back to ~97.2% in pure Buck at 32 V).

## 9.3.1 Bi-Directional Power Backup (CRITICAL FOR 4SBB UPS DESIGN) `[p.54–56]`
TI's reference bidirectional battery charger / UPS backup architecture (`Figure 9-16 [p.55]`, `Figure 9-17 [p.56]`):
- **Port Orientation**:
  - **`VIN` = `V(BAT)`** (Battery / supercapacitor storage element on the input port).
  - **`VOUT` = `V(SYS)`** (System DC bus / Main Power Supply + critical load on the output port).
  - **`BIAS` = `V(SYS)`**; **`ISNSP`** on `V(BAT)` side and **`ISNSN`** on converter (`Q1` drain / `CIN`) side of `R_ISNS` (verified visually on `p.55`).
  - **`CSA`** on `SW1` side and **`CSB`** on inductor side of `R_CS`.
  - **`MODE` = High** (fPWM/CCM) for bidirectional current flow; **`SYNC` = Low at start-up** to latch **negative** current limit polarity; **`CFG`** selects Current Limit ENABLED.
- **Four Nested Control Loops (Fig 9-17 `[p.55–56]`)**:
  1. **Loop 1 — Internal Bidirectional Peak Current Loop**: `COMP` sets positive (discharge, `V_BAT -> V_SYS`, `V(COMP) > 0.745 V`) and negative (charge, `V_SYS -> V_BAT`, `V(COMP) < 0.745 V`) peak inductor current targets.
  2. **Loop 2 — Internal `VOUT` (`V_SYS`) Voltage Regulation Loop**: Regulates `V(SYS)` via `FB` whenever Main Power Supply drops below the backup hold-up voltage. During normal mains operation (`V(SYS) > V(SYS,backup)`), the EA pulls `COMP` down to drive reverse charging current into `V(BAT)`. When mains drops out, the EA immediately drives `COMP` up to seamlessly hold up `V(SYS)` with minimal droop and zero direction-switchover dead-time.
  3. **Loop 3 — Internal Constant-Current (CC) Negative Limit Loop (`ISNSP`/`ISNSN`/`IMONOUT`)**: With negative direction latched via `SYNC=LOW` at start-up, clamps negative peak current to regulate average battery charging current at `V(ISNSN) - V(ISNSP) = 50 mV` (±3% accuracy, `R_ISNS = 50 mV / I_CHG`). Crucially, **forward discharge current is NOT limited by `IMONOUT`** (leaving full 20 A discharge headroom bounded only by `CSA`/`CSB` peak OCP!).
  4. **Loop 4 — External `VIN` (`V_BAT`) Constant-Voltage (CV) Loop**: Since `LM51770` has no internal `VIN` CV loop, end-of-charge battery CV regulation is implemented externally either by:
     - **Linear CV Control (Fig 9-16 top-left, Fig 9-17 block 4)**: External op-amp sensing `V(BAT)` drives `COMP` **upward through a blocking diode** as `V(BAT)` reaches the charge/float voltage target, smoothly tapering charging current to 0 A while never interfering when `COMP` rises during discharge!
     - **Hysteretic CV Control (Fig 9-16 bottom-left)**: External hysteretic comparator sensing `V(BAT)` pulls `MODE` LOW (entering PSM) when charged, blocking reverse charging current while still allowing forward backup discharge.

## 9.3.2 Parallel (Multiphase) & 9.3.3 External Gate Driver `[p.57–58]`
- **Parallel (Fig 9-18 `[p.57]`)**: Share `COMP` and `SS`, tie slave `FB` to `GND`/configure master EA, synchronize with phase-shifted clocks on `SYNC` for active current sharing via `COMP`-to-peak-current matching (±8.5% to ±10% part-to-part `[p.11]`).
- **External Gate Drivers (Fig 9-19 `[p.58]`)**: Connect `HO1_LL`/`LO1` and `HO2_LL`/`LO2` to external half-bridge drivers; leave `HO1`/`HO2` floating and keep `C_BOOT1`/`C_BOOT2` on `HB1`/`HB2` for internal current sense amplifier supply.

## 9.4 Power Supply Recommendations `[p.58]`
#### Equation 49: Average Input Supply Current Estimate (`eq_49`) `[p.58]`

$$
I_I = \frac{P_O}{V_I \eta}
$$

- **Python (`I_I`)**: `P_O / (V_I * eta)`
- **Conditions**: General average input current estimate; highest in Boost mode at minimum V_I.

Add aluminum/tantalum electrolytic bulk capacitance in parallel with low-ESR ceramics at `VIN` to damp input cable parasitic inductance resonances.
