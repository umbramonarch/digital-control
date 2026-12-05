# Sections 6–7: Specifications and Parameter Measurement Information `[p.7–19]`

All MIN/TYP/MAX column alignments below have been **visually verified** against rendered PNGs of pages 7–14 (`SNVSCL2A`).

## 6.1 Absolute Maximum Ratings `[p.7]`
Over `T_J = -40°C to 150°C` unless otherwise specified.
| Sub-Section | Parameter | Symbol | MIN | MAX | UNIT | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| Input | BIAS to AGND | — | -0.3 | 50 | V | — |
| Input | VIN to AGND | — | -0.3 | 85 | V | — |
| Input | UVLO/EN to AGND | — | -0.3 | V(VIN) + 0.3 | V | — |
| Input | ATRK/SS, DTRK, RT, SYNC, MODE, SLOPE, CFG to AGND | — | -0.3 | 5.8 | V | Footnote (2): Not specified to have an external voltage applied. |
| Input | FB to AGND | — | -0.3 | 5.8 | V | — |
| Input | CSA, CSB to AGND (DC) | — | -5 | 85 | V | — |
| Input | SW1, SW2 to AGND (DC) | — | -5 | 85 | V | — |
| Input | HB1 to SW1, CSA, CSB (nominal lifetime limit) | — | -0.3 | 5.5 | V | Footnote (5): Operating lifetime is de-rated for voltage bigger than 5.5 V. |
| Input | HB1 to SW1, CSA, CSB (absolute peak limit) | — | -0.3 | 6.4 | V | — |
| Input | HB2 to SW2, CSA, CSB (nominal lifetime limit) | — | -0.3 | 5.5 | V | Footnote (5): Operating lifetime is de-rated for voltage bigger than 5.5 V. |
| Input | HB2 to SW2, CSA, CSB (absolute peak limit) | — | -0.3 | 6.4 | V | — |
| Input | SW1 to CSA, CSB | — | -0.3 | 0.3 | V | — |
| Input | ISNSP to ISNSN | — | -0.3 | 0.3 | V | — |
| Input | PGND to AGND | — | -0.3 | 0.3 | V | — |
| Output | VCC to AGND | — | -0.3 | 5.5 | V | — |
| Output | VOUT to AGND | — | -0.3 | 85 | V | — |
| Output | LO1, LO2 to AGND (DC) | — | -5 | V(VCC) + 0.3 | V | — |
| Output | nFLT to AGND | — | -0.3 | 5.8 | V | — |
| Output | HO1 to SW1 | — | -0.3 | V(HB1) + 0.3 | V | — |
| Output | HO2 to SW2 | — | -0.3 | V(HB2) + 0.3 | V | — |
| Output | HO1, HO2, ISNSP, ISNSN, HB1, HB2 to AGND (DC) | — | -0.3 | 85 | V | — |
| Output | COMP, IMONOUT to AGND | — | -0.3 | 5.8 | V | Footnote (3): Internal max voltage clamp handles up to 1.6 mA. |
| Temperature | Storage temperature | TSTG | -55 | 150 | °C | — |
| Temperature | Operating junction temperature | TJ | -40 | 150 | °C | Footnote (4): Operating lifetime de-rated for TJ > 125°C. |

## 6.2 Handling Ratings (ESD) `[p.7]`
| Parameter | Symbol | Test Conditions | TYP | UNIT |
| --- | --- | --- | --- | --- |
| Electrostatic discharge — Human body model (HBM) | V(ESD) | per ANSI/ESDA/JEDEC JS-001 | ±2000 | V |
| Electrostatic discharge — Charged device model (CDM), corner pins | V(ESD) | per ANSI/ESDA/JEDEC JS-002 | ±750 | V |
| Electrostatic discharge — Charged device model (CDM), other pins | V(ESD) | per ANSI/ESDA/JEDEC JS-002 | ±500 | V |

## 6.3 Recommended Operating Conditions `[p.8]`
| Parameter | Symbol | Test Conditions | MIN | TYP | MAX | UNIT | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Input Voltage Sense | V(VIN) | — | 2.9 | — | 78 | V | Features p.1 also notes 3.5 V to 78 V, min 2.8 V when V(BIAS) > 3.5 V. |
| Output Voltage Sense | V(VOUT) | — | 3.3 | — | 78 | V | — |
| ISNSP; ISNSN common-mode voltage | V(ISNSx) | — | 2.8 | — | 78 | V | — |
| Bias Input Voltage Supply | V(BIAS) | — | 3.5 | — | 42 | V | — |
| VCC Voltage | V(VCC) | — | 3.6 | — | 5.3 | V | — |
| VCC regulator effective output capacitance | C(VCC) | — | 10 | — | — | µF | — |
| FB Input | VFB | — | 0 | — | V(VCC) + 0.3 | V | — |
| Logic pin low-level | VIL | — | — | — | 0.4 | V | — |
| Logic pin high-level | VIH | — | 1.3 | — | — | V | — |
| Typical Switching Frequency | fSW | — | 100 | — | 1800 | kHz | — |
| Synchronization switching frequency limits | f(SYNC) | — | 100 | — | 1800 | kHz | — |
| Maximum recommended gate charge per driver output at 600 kHz | — | fsw = 600 kHz, V(BIAS) = 12 V | — | 42 | — | nC | Printed in NOM column. |
| Maximum recommended gate charge per driver output at 1.8 MHz | — | fsw = 1.8 MHz, V(BIAS) = 12 V | — | 13 | — | nC | Printed in NOM column. |
| Synchronization frequency range relative to RT center frequency | — | — | — | — | ±45 | % | Printed in MAX column; Section 8.3.7 mentions ±50%. |
| Synchronization input minimum off- or on-time | — | — | 120 | — | — | ns | — |
| Tracking input frequency range | f(DTRK) | — | 150 | 500 | — | kHz | 150 kHz MIN, 500 kHz NOM. |
| Tracking input minimum off- or on-time | — | — | 120 | — | — | ns | — |
| Differential voltage for ISNSN to ISNSP | — | — | — | 50 | 55 | mV | 50 mV NOM, 55 mV MAX. |
| Operating Junction Temperature | TJ | — | -40 | — | 125 | °C | Lifetime de-rated for TJ > 125°C. |

## 6.4 Thermal Information (38-Pin DCP HTSSOP) `[p.8]`
| Symbol | Parameter | TYP | UNIT |
| --- | --- | --- | --- |
| RθJA | Junction-to-ambient thermal resistance | 33.6 | °C/W |
| RθJC(top) | Junction-to-case (top) thermal resistance | 18.4 | °C/W |
| RθJB | Junction-to-board thermal resistance | 15.2 | °C/W |
| ψJT | Junction-to-top characterization parameter | 0.5 | °C/W |
| ψJB | Junction-to-board characterization parameter | 15.0 | °C/W |
| RθJC(bot) | Junction-to-case (bottom) thermal resistance | 1.2 | °C/W |

## 6.5 Electrical Characteristics `[p.9–14]`
Typical values at `T_J = 25°C`; MIN/MAX over `T_J = -40°C to 125°C`; `V(BIAS) = 12 V` unless otherwise stated `[p.9]`.
| Sub-Section | Parameter | Symbol | Test Conditions | MIN | TYP | MAX | UNIT | Page |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SUPPLY CURRENT | Shutdown current into VIN | — | V(VIN) = 12 V, V(BIAS) = 0 V, V(EN) = 0 V, TJ = 25°C | — | 2.8 | 4 | µA | p.9 |
| SUPPLY CURRENT | Shutdown current into VIN | — | V(VIN) = 12 V, V(BIAS) = 0 V, V(EN) = 0 V, TJ = -40°C to 125°C | — | 2.8 | 5 | µA | p.9 |
| SUPPLY CURRENT | Shutdown current into VIN | — | V(VIN) = 78 V, V(BIAS) = 0 V, V(EN) = 0 V, TJ = 25°C | — | 4 | 5.5 | µA | p.9 |
| SUPPLY CURRENT | Shutdown current into VIN | — | V(VIN) = 78 V, V(BIAS) = 0 V, V(EN) = 0 V, TJ = -40°C to 125°C | — | 4 | 8 | µA | p.9 |
| SUPPLY CURRENT | Stand-by current into VIN | — | V(VIN) = 78 V, V(BIAS) = 0 V, 0.7 V < V(EN) <= 1.25 V, TJ = 25°C | — | 60 | 80 | µA | p.9 |
| SUPPLY CURRENT | Stand-by current into VIN | — | V(VIN) = 78 V, V(BIAS) = 0 V, 0.7 V < V(EN) <= 1.25 V, TJ = -40°C to 125°C | — | 60 | 100 | µA | p.9 |
| SUPPLY CURRENT | Shutdown current into BIAS | — | V(BIAS) = 12 V, V(VIN) = 0 V, V(EN) = 0 V, TJ = 25°C | — | 2.8 | 4 | µA | p.9 |
| SUPPLY CURRENT | Shutdown current into BIAS | — | V(BIAS) = 12 V, V(VIN) = 0 V, V(EN) = 0 V, TJ = -40°C to 125°C | — | 2.8 | 5 | µA | p.9 |
| SUPPLY CURRENT | Shutdown current into BIAS | — | V(BIAS) = 42 V, V(VIN) = 0 V, V(EN) = 0 V, TJ = 25°C | — | 3.5 | 5.5 | µA | p.9 |
| SUPPLY CURRENT | Shutdown current into BIAS | — | V(BIAS) = 42 V, V(VIN) = 0 V, V(EN) = 0 V, TJ = -40°C to 125°C | — | 3.5 | 7 | µA | p.9 |
| SUPPLY CURRENT | Quiescent current into BIAS (uSleep disabled) | — | V(EN) = 3.3 V, V(FB) > 1 V, uSleep disabled, TJ = 25°C | — | 1.8 | 2.5 | mA | p.9 |
| SUPPLY CURRENT | Quiescent current into BIAS (uSleep disabled) | — | V(EN) = 3.3 V, V(FB) > 1 V, uSleep disabled, TJ = -40°C to 125°C | — | 1.8 | 2.6 | mA | p.9 |
| SUPPLY CURRENT | Quiescent current into BIAS (uSleep enabled) | — | V(EN) = 3.3 V, V(FB) > 1 V, uSleep enabled, TJ = 25°C | — | 60 | 80 | µA | p.9 |
| SUPPLY CURRENT | Quiescent current into BIAS (uSleep enabled) | — | V(EN) = 3.3 V, V(FB) > 1 V, uSleep enabled, TJ = -40°C to 125°C | — | 60 | 90 | µA | p.9 |
| SUPPLY CURRENT | Low-level input current (EN/UVLO) | IIL | V(EN/UVLO) <= 0.55 V | — | ±0.01 | ±0.1 | µA | p.9 |
| VCC REGULATOR | VCC regulation (from BIAS) | — | V(BIAS) = 12.0 V, I(VCC) = 20 mA | 4.75 | 5.0 | 5.25 | V | p.9 |
| VCC REGULATOR | VCC regulation (from VIN) | — | V(VIN) = 12.0 V, I(VCC) = 20 mA | 4.75 | 5.0 | 5.25 | V | p.9 |
| VCC REGULATOR | VCC line regulation (from BIAS) | — | I(VCC) = 1 mA, V(VIN) = 3.5 V, V(BIAS) = 6.7 V to 42 V | — | — | ±1 | % | p.9 |
| VCC REGULATOR | VCC line regulation (from VIN) | — | I(VCC) = 1 mA, V(BIAS) = 0 V, V(VIN) = 6.7 V to 78 V | — | — | ±1 | % | p.9 |
| VCC REGULATOR | BIAS LDO dropout load regulation | — | V(BIAS) = 6.7 V, V(VIN) = 3.5 V, I(VCC) = 1 mA to 200 mA | — | 65 | 120 | mV | p.9 |
| VCC REGULATOR | BIAS LDO dropout load regulation (low BIAS) | — | V(BIAS) = 3.5 V, V(VIN) = 2.8 V, I(VCC) = 35 mA | — | — | 200 | mV | p.9 |
| VCC REGULATOR | VIN LDO dropout load regulation | — | V(BIAS) = 0 V, V(VIN) = 6.7 V, I(VCC) = 1 mA to 175 mA | — | 65 | 120 | mV | p.9 |
| VCC REGULATOR | VIN LDO dropout load regulation (low VIN) | — | V(BIAS) = 0 V, V(VIN) = 3.5 V, I(VCC) = 15 mA | — | 100 | 200 | mV | p.9 |
| VCC REGULATOR | VCC UVLO delay | — | VCC rising | — | 6 | — | µs | p.9 |
| VCC REGULATOR | VCC sourcing current limit (from VIN) | — | VCC >= 4.5 V, V(BIAS) = 0 V, V(VIN) = 12 V | 200 | — | — | mA | p.9 |
| VCC REGULATOR | VCC sourcing current limit (from BIAS) | — | VCC >= 4.5 V, V(VIN) = 3.5 V, V(BIAS) = 12 V | 200 | — | — | mA | p.9 |
| VCC REGULATOR | Positive going threshold (VCC UVLO) | VT+(VCC) | V(VCC) rising | 3.4 | 3.45 | 3.5 | V | p.9 |
| VCC REGULATOR | Negative going threshold (VCC UVLO) | VT-(VCC) | V(VCC) falling | 3.2 | 3.25 | 3.3 | V | p.9 |
| VCC REGULATOR | Positive going threshold for LDO switch-over | VT+(VCC,SUP) | — | 6.35 | 6.5 | 6.7 | V | p.9 |
| VCC REGULATOR | LDO switch-over hysteresis | Vhyst(VCC,SUP) | — | 60 | — | — | mV | p.9 |
| ENABLE | Enable positive-going threshold | VT+(EN) | EN rising | 0.47 | 0.63 | 0.8 | V | p.9 |
| ENABLE | Enable negative-going threshold | VT-(EN) | EN falling | 0.45 | 0.6 | 0.75 | V | p.9 |
| ENABLE | Enable threshold hysteresis | Vhyst(EN) | EN falling | 20 | — | 100 | mV | p.9 |
| ENABLE | Shutdown delay time | td(EN) | — | 14 | 20 | — | µs | p.9 |
| UVLO | VDET positive-going threshold | VDET+ | V(VIN) rising | 3.3 | 3.4 | 3.55 | V | p.9 |
| UVLO | VDET negative-going threshold | VDET- | V(VIN) falling | 2.6 | 2.7 | 2.85 | V | p.10 |
| UVLO | UVLO positive-going threshold | VT+(UVLO) | V(EN/UVLO) rising | 1.22 | 1.25 | 1.28 | V | p.10 |
| UVLO | UVLO negative-going threshold | VT-(UVLO) | V(EN/UVLO) falling | 1.17 | 1.2 | 1.23 | V | p.10 |
| UVLO | UVLO hysteresis sinking current | IUVLO | 0.7 V <= V(EN/UVLO) < 1.22 V | 4 | 5 | 6 | µA | p.10 |
| UVLO | Enable time to start switching | — | VCC = 5 V, VT+(UVLO) > 1.3 V | — | 95 | 100 | µs | p.10 |
| UVLO | UVLO and VDET detection delay time | td(UVLO) | V(EN/UVLO) falling; V(VDET) falling | 25.5 | 30 | 34.5 | µs | p.10 |
| SYNC | Sync input positive going threshold | VT+(SYNC) | — | — | — | 1.19 | V | p.10 |
| SYNC | Sync input negative going threshold | VT-(SYNC) | — | 0.41 | — | — | V | p.10 |
| SYNC | Sync activity detection frequency | — | — | 99 | — | — | kHz | p.10 |
| SYNC | Sync activity detection delay | td(Det,Sync) | referred to f(SYNC) | — | — | 3 | cycles | p.10 |
| SYNC | Sync PLL lock time | — | referred to f(SYNC), until f(SYNC)-5% < f(sw) < f(SYNC)+5% | — | 10 | — | cycles | p.10 |
| SOFT-START | Soft-start current | I(SS) | — | 8.9 | 10 | 11 | µA | p.10 |
| SOFT-START | SS pull-down switch RDS(on) | — | V(SS) = 1 V | — | 23 | 40 | Ω | p.10 |
| SOFT-START | SS Pin discharge time | td(DISCH;SS) | Time from internal SS discharge until soft-start current can charge pin again | 500 | — | — | µs | p.10 |
| SOFT-START | Clamp Voltage for SS pin | V(SS,clamp) | — | 3 | 5 | 5.25 | V | p.10 |
| PULSE WIDTH MODULATION | Switching frequency (high) | fSW | RRT = 16.2 kΩ | 1600 | 1800 | 2000 | kHz | p.10 |
| PULSE WIDTH MODULATION | Switching frequency (low) | fSW | RRT = 316 kΩ | 90 | 100 | 110 | kHz | p.10 |
| PULSE WIDTH MODULATION | Minimum controllable on-time (Boost Mode) | ton,min(boost) | fPWM, RRT = 16.2 kΩ, positive inductor current | — | 88 | — | ns | p.10 |
| PULSE WIDTH MODULATION | Minimum controllable on-time (Buck Mode) | ton,min(buck) | fPWM, RRT = 16.2 kΩ, positive inductor current | — | 128 | — | ns | p.10 |
| PULSE WIDTH MODULATION | Minimum controllable off-time (Boost Mode) | toff,min(boost) | fPWM, RRT = 16.2 kΩ, positive inductor current | — | 152 | — | ns | p.10 |
| PULSE WIDTH MODULATION | Minimum controllable off-time (Buck Mode) | toff,min(buck) | fPWM, RRT = 16.2 kΩ, positive inductor current | — | 148 | — | ns | p.10 |
| PULSE WIDTH MODULATION | RT regulation voltage | V(RT) | — | 0.7 | 0.75 | 0.8 | V | p.10 |
| SPREAD SPECTRUM | Switching frequency modulation range upper limit | — | DRSS enabled | — | 7.8 | — | % | p.10 |
| SPREAD SPECTRUM | Switching frequency modulation range lower limit | — | DRSS enabled | — | -7.8 | — | % | p.10 |
| VOUT TRACKING | DTRK positive-going threshold | VT+(DTRK) | V(DTRK) rising | — | — | 1.19 | V | p.10 |
| VOUT TRACKING | DTRK negative-going threshold | VT-(DTRK) | V(DTRK) falling | 0.41 | — | — | V | p.10 |
| VOUT TRACKING | DTRK activity detection delay | td(Det,DTRK) | referred to f(DTRK) | — | — | 3 | cycles | p.10 |
| VOUT TRACKING | Corner frequency of internal low pass | fc(LPF) | — | — | 35 | — | kHz | p.10 |
| VOUT TRACKING | V(REF) voltage offset error | — | f(DTRK) = 500 kHz, duty = 50% | — | — | ±10 | mV | p.10 |
| MODE SELECTION | Mode input positive going threshold | VT+(MODE) | — | — | — | 1.19 | V | p.10 |
| MODE SELECTION | Mode input negative going threshold | VT-(MODE) | — | 0.41 | — | — | V | p.11 |
| CURRENT SENSE | Positive peak current limit threshold (LM51770, full temp) | Vth+(CSB-CSA) | LM51770, TJ = -40°C to 125°C | 42.5 | 50 | 57.5 | mV | p.11 |
| CURRENT SENSE | Positive peak current limit threshold (LM51770, 25°C to 85°C) | Vth+(CSB-CSA) | LM51770, TJ = 25°C to 85°C | 43.9 | 50 | 54.1 | mV | p.11 |
| CURRENT SENSE | Negative peak current limit threshold (LM51770, full temp) | Vth-(CSB-CSA) | LM51770, TJ = -40°C to 125°C | -57.5 | -50 | -42.5 | mV | p.11 |
| CURRENT SENSE | Negative peak current limit threshold (LM51770, 25°C to 85°C) | Vth-(CSB-CSA) | LM51770, TJ = 25°C to 85°C | -56.3 | -50 | -42.9 | mV | p.11 |
| CURRENT SENSE | PSM entry threshold (LM51770, 10%) | — | LM51770, PSM ENTRY = 10% | 1.2 | 5.0 | 9.2 | mV | p.11 |
| CURRENT SENSE | PSM entry threshold (LM51770, 15%) | — | LM51770, PSM ENTRY = 15% | 3.4 | 7.5 | 11.9 | mV | p.11 |
| CURRENT SENSE | Peak current limit threshold part to part matching (LM51770, full temp) | — | LM51770, TJ = -40°C to 125°C | — | — | ±10 | % | p.11 |
| CURRENT SENSE | Peak current limit threshold part to part matching (LM51770, 25°C to 85°C) | — | LM51770, TJ = 25°C to 85°C | — | — | ±8.5 | % | p.11 |
| CURRENT SENSE | Positive peak current limit threshold (LM517701, full temp) | Vth+(CSB-CSA) | LM517701, TJ = -40°C to 125°C | 65.625 | 75 | 84.375 | mV | p.11 |
| CURRENT SENSE | Positive peak current limit threshold (LM517701, 25°C to 85°C) | Vth+(CSB-CSA) | LM517701, TJ = 25°C to 85°C | 67.2 | 75 | 80.2 | mV | p.11 |
| CURRENT SENSE | Negative peak current limit threshold (LM517701, full temp) | Vth-(CSB-CSA) | LM517701, TJ = -40°C to 125°C | -84.375 | -75 | -65.625 | mV | p.11 |
| CURRENT SENSE | Negative peak current limit threshold (LM517701, 25°C to 85°C) | Vth-(CSB-CSA) | LM517701, TJ = 25°C to 85°C | -83.2 | -75 | -66.5 | mV | p.11 |
| CURRENT SENSE | PSM entry threshold (LM517701, 10%) | — | LM517701, PSM ENTRY = 10% | 3.3 | 7.5 | 12.2 | mV | p.11 |
| CURRENT SENSE | PSM entry threshold (LM517701, 15%) | — | LM517701, PSM ENTRY = 15% | 6.4 | 11.25 | 16.2 | mV | p.11 |
| CURRENT SENSE | Peak current limit threshold part to part matching (LM517701, full temp) | — | LM517701, TJ = -40°C to 125°C | — | — | ±12.75 | % | p.11 |
| CURRENT SENSE | Peak current limit threshold part to part matching (LM517701, 25°C to 85°C) | — | LM517701, TJ = 25°C to 85°C | — | — | ±10.5 | % | p.11 |
| CURRENT MONITOR/LIMITER | Current sense amplifier transconductance (monitor mode) | gm(IMON) | IMON_LIMITER_EN = 0b0, 0 mV <= ΔV(ISNS) <= 50 mV | 0.9 | 1.0 | 1.1 | mS | p.11 |
| CURRENT MONITOR/LIMITER | Offset voltage | — | IMON_LIMITER_EN = 0b0, TJ = 25°C | — | — | ±1 | mV | p.11 |
| CURRENT MONITOR/LIMITER | Current sense amplifier bandwidth | — | — | 1 | 2 | — | MHz | p.11 |
| CURRENT MONITOR/LIMITER | Output current IMONOUT at 45 mV | — | IMON_LIMITER_EN = 0b0, TJ = -40°C to 125°C, ΔV(ISNS) = 45 mV | 39 | 45 | 49.5 | µA | p.11 |
| CURRENT MONITOR/LIMITER | Output current IMONOUT at 5 mV | — | IMON_LIMITER_EN = 0b0, TJ = -40°C to 125°C, ΔV(ISNS) = 5 mV | 1 | 5 | 8.1 | µA | p.11 |
| CURRENT MONITOR/LIMITER | Current sense amplifier transconductance (limiter mode) | gm(ILIM) | IMON_LIMITER_EN = 0b1 | 170 | 200 | 220 | µS | p.11 |
| CURRENT MONITOR/LIMITER | Current sense offset and threshold voltage (limiter mode) | ΔV(ISNS) | IMON_LIMITER_EN = 0b1, TJ = 25°C | 49 | 50 | 51.7 | mV | p.11 |
| CURRENT MONITOR/LIMITER | ISNS pin input bias currents | — | ISNSP = ISNSN = 12 V | — | 80 | 115 | µA | p.11 |
| CURRENT MONITOR/LIMITER | IMONOUT positive output headroom (referred to VCC) | — | V(BIAS) > 6.5 V, I(IMONOUT) = I(IMONOUT)*0.975 at V(IMONOUT) = 1 V, ΔV = 50 mV, referred to VCC | — | 300 | 500 | mV | p.11 |
| CURRENT MONITOR/LIMITER | IMONOUT negative output headroom (referred to GND) | — | V(BIAS) > 6.5 V, I(IMONOUT) = I(IMONOUT)*0.975 at V(IMONOUT) = 1 V, ΔV = -50 mV, referred to GND | — | 300 | 500 | mV | p.11 |
| CURRENT MONITOR/LIMITER | Positive going threshold to disable IMON | VT+(DIS,IMON) | referred to VCC | 55 | 65 | 75 | % | p.11 |
| HICCUP MODE PROTECTION | Hiccup mode on time | — | — | — | 1 | — | ms | p.11 |
| HICCUP MODE PROTECTION | Hiccup mode off time | — | — | — | 24 | — | ms | p.11 |
| ERROR AMPLIFIER | FB reference voltage | VREF | FB reference | 0.99 | 1.0 | 1.01 | V | p.11 |
| ERROR AMPLIFIER | FB reference voltage (forced SS) | VREF | forced V(SS) = 0.95 V | 0.92 | 0.95 | 0.98 | V | p.11 |
| ERROR AMPLIFIER | FB pin leakage current | — | V(FB) = 1 V | — | — | 60 | nA | p.12 |
| ERROR AMPLIFIER | Transconductance | gm(ea) | — | — | 600 | — | µS | p.12 |
| ERROR AMPLIFIER | Output resistance | Ro(ea) | — | 13 | 96 | — | MΩ | p.12 |
| ERROR AMPLIFIER | COMP sourcing current | — | — | 65 | 150 | — | µA | p.12 |
| ERROR AMPLIFIER | COMP sinking current | — | — | 65 | 150 | — | µA | p.12 |
| ERROR AMPLIFIER | COMP upper clamp voltage | V(COMP,CL+) | V(FB) = 990 mV | 1.2 | 1.25 | 1.3 | V | p.12 |
| ERROR AMPLIFIER | COMP lower clamp voltage | V(COMP,CL-) | V(FB) = 1.01 V | 0.225 | 0.24 | 0.255 | V | p.12 |
| ERROR AMPLIFIER | Unity gain bandwidth | — | — | — | 4.5 | — | MHz | p.12 |
| ERROR AMPLIFIER | Positive going threshold to select internal FB operation | VT+(SEL,iFB) | V(FB) rising | 2.45 | 2.5 | 2.55 | V | p.12 |
| OVP | Overvoltage rising threshold (OVP1) | VT+(OVP) | FB rising reference to VREF | 107 | 110 | 115 | % | p.12 |
| OVP | Overvoltage falling threshold (OVP1) | VT-(OVP) | FB falling reference to VREF | 101 | 105 | 109 | % | p.12 |
| OVP | Overvoltage de-glitch time | — | — | 9 | 10 | 12.5 | µs | p.12 |
| OVP | Overvoltage 2 rising threshold (OVP2) | VT+(OVP2) | V(VOUT) rising | 80.5 | 83.5 | 86 | V | p.12 |
| OVP | Input overvoltage rising threshold (IVP) | VT+(IVP) | V(VIN) rising | 80.5 | — | 86 | V | p.12 |
| nFLT | nFLT pull-down switch on resistance | — | 1 mA sinking | — | 100 | — | Ω | p.12 |
| nFLT | Power good positive going threshold | — | FB rising (reference to VREF) | — | 95 | — | % | p.12 |
| nFLT | Power good negative going threshold | — | FB falling (reference to VREF) | — | 90 | — | % | p.12 |
| nFLT | nFLT off-state leakage | — | V(nFLT) = 5 V | — | — | 100 | nA | p.12 |
| nFLT | nFLT pin reaction time | td(nFLT-PIN) | Measured from a fault event until nFLT goes low | — | — | 37 | µs | p.12 |
| MOSFET DRIVER | Rise time | tr | HG1, HG2, LG1, LG2; CG = 3.3 nF | — | 12 | — | ns | p.12 |
| MOSFET DRIVER | Fall time | tf | HG1, HG2, LG1, LG2; CG = 3.3 nF | — | 12 | — | ns | p.12 |
| MOSFET DRIVER | Dead-time (HOx H->L to LOx L->H, 1.8 MHz) | tt | R(RT) = 16.2 kΩ | — | 19 | — | ns | p.12 |
| MOSFET DRIVER | Dead-time (LOx H->L to HOx L->H, 1.8 MHz) | tt | R(RT) = 16.2 kΩ | — | 36 | — | ns | p.12 |
| MOSFET DRIVER | Dead-time (HOx H->L to LOx L->H, 100 kHz) | tt | R(RT) = 316 kΩ | — | 26 | — | ns | p.12 |
| MOSFET DRIVER | Dead-time (LOx H->L to HOx L->H, 100 kHz) | tt | R(RT) = 316 kΩ | — | 44 | — | ns | p.12 |
| MOSFET DRIVER | Gate driver low side PMOS on-resistance | — | LO1, LO2; I(test) = 200 mA | — | 1.6 | — | Ω | p.12 |
| MOSFET DRIVER | Gate driver high side PMOS on-resistance | — | HO1, HO2; I(test) = 200 mA | — | 1.3 | — | Ω | p.13 |
| MOSFET DRIVER | Gate driver low side NMOS on-resistance | — | LO1, LO2; I(test) = 200 mA | — | 0.6 | — | Ω | p.13 |
| MOSFET DRIVER | Gate driver high side NMOS on-resistance | — | HO1, HO2; I(test) = 200 mA | — | 0.7 | — | Ω | p.13 |
| MOSFET DRIVER | Negative going boot-strap UVLO threshold | VTH-(BST_UV) | V(HBx) - V(SWx) falling | 2.4 | 2.8 | 3.1 | V | p.13 |
| MOSFET DRIVER | Positive going boot-strap UVLO threshold | VTH+(BST_UV) | V(HBx) - V(SWx) rising | 2.6 | 3.0 | 3.35 | V | p.13 |
| MOSFET DRIVER | Positive going boot-strap overvoltage threshold | VTH+(BST_OV) | V(HBx) - V(SWx) rising, I(HBx) = 25 µA | 4.8 | 5.5 | 6.3 | V | p.13 |
| MOSFET DRIVER | Low-side gate driver output switching detection | VTH(GATEOUT) | referenced to VCC | — | 37 | — | % | p.13 |
| MOSFET DRIVER | High-side gate driver output switching detection | VTH(GATEOUT) | referenced to V(HBx) - V(SWx) | — | 37 | — | % | p.13 |
| THERMAL SHUTDOWN | Thermal shutdown threshold | TT+J | TJ rising | — | 164 | — | °C | p.13 |
| THERMAL SHUTDOWN | Thermal shutdown hysteresis | — | — | — | 15 | — | °C | p.13 |
| R2D INTERFACE | Internal reference resistor | — | — | 31.77 | 33.0 | 34.23 | kΩ | p.13 |
| R2D INTERFACE | External selection resistor resistance (R2D #0) | RCFG | R2D setting #0 (Table 8-1 #1) | — | 0 | 0.1 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #1) | RCFG | R2D setting #1 (Table 8-1 #2) | 0.49567 | 0.511 | 0.52633 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #2) | RCFG | R2D setting #2 (Table 8-1 #3) | 1.1155 | 1.15 | 1.1845 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #3) | RCFG | R2D setting #3 (Table 8-1 #4) | 1.8139 | 1.87 | 1.9261 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #4) | RCFG | R2D setting #4 (Table 8-1 #5) | 2.6578 | 2.74 | 2.8222 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #5) | RCFG | R2D setting #5 (Table 8-1 #6) | 3.7151 | 3.83 | 3.9449 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #6) | RCFG | R2D setting #6 (Table 8-1 #7) | 4.9567 | 5.11 | 5.2633 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #7) | RCFG | R2D setting #7 (Table 8-1 #8) | 6.2953 | 6.49 | 6.6847 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #8) | RCFG | R2D setting #8 (Table 8-1 #9) | 8.0025 | 8.25 | 8.4975 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #9) | RCFG | R2D setting #9 (Table 8-1 #10) | 10.185 | 10.5 | 10.815 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #10) | RCFG | R2D setting #10 (Table 8-1 #11) | 12.901 | 13.3 | 13.699 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #11) | RCFG | R2D setting #11 (Table 8-1 #12) | 15.714 | 16.2 | 16.686 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #12) | RCFG | R2D setting #12 (Table 8-1 #13) | 19.885 | 20.5 | 21.115 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #13) | RCFG | R2D setting #13 (Table 8-1 #14) | 24.153 | 24.9 | 25.647 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #14) | RCFG | R2D setting #14 (Table 8-1 #15) | 29.197 | 30.1 | 31.003 | kΩ | p.14 |
| R2D INTERFACE | External selection resistor resistance (R2D #15) | RCFG | R2D setting #15 (Table 8-1 #16) | 35.405 | 36.5 | 37.595 | kΩ | p.14 |

## 6.6 Timing Requirements `[p.14]`
| Sub-Section | Parameter | Test Conditions | MIN | UNIT |
| --- | --- | --- | --- | --- |
| OVERALL DEVICE FEATURES | Minimum time low EN toggle | time measured from EN toggle from H to L and from L to H | 22 | µs |

## 6.7 Typical Characteristics Highlights `[p.15–18]`
- **Fig 6-1 & 6-2 `[p.15]`**: `f_SW` vs `R_RT` (exponential inverse curve 100 kHz–1.8 MHz); at `R_RT = 75 kΩ`, `f_SW ≈ 400 kHz` flat within ±2% across `-40°C to 125°C`.
- **Fig 6-3 to 6-6 `[p.15]`**: `VIN` and `BIAS` 5 V LDO load regulation up to >200 mA and dropout curves down to `3.5 V`.
- **Fig 6-7 `[p.16]`**: `VREF` = 1.000 V ± 1 mV across `-40°C to 125°C`.
- **Fig 6-8 & 6-9 `[p.16]`**: Peak current sense threshold `V(CSA)-V(CSB)` drifts gently negative with temperature (~51.8 mV at -40°C, 50 mV at 20°C, ~47 mV at 125°C for `LM51770`; ~78.5 mV to 73.5 mV for `LM517701`).
- **Fig 6-12 & 6-13 `[p.16–17]`**: Minimum controllable on-time and off-time scale inversely with switching frequency (crucial for Buck-Boost transition width!):

| fsw_kHz | ton_min_boost_ns | ton_min_buck_ns | toff_min_boost_ns | toff_min_buck_ns | source |
| --- | --- | --- | --- | --- | --- |
| 100 | 440 | 510 | 500 | 500 | Digitized from Fig 6-12 & Fig 6-13 (approx) |
| 200 | 300 | 360 | 355 | 355 | Digitized from Fig 6-12 & Fig 6-13 (approx) |
| 300 | 235 | 290 | 290 | 290 | Digitized from Fig 6-12 & Fig 6-13 (approx) |
| 400 | 195 | 245 | 250 | 250 | Digitized from Fig 6-12 & Fig 6-13 (approx) |
| 500 | 170 | 220 | 225 | 225 | Digitized from Fig 6-12 & Fig 6-13 (approx) |
| 1000 | 100 | 140 | 152 | 150 | Digitized from Fig 6-12 & Fig 6-13 (approx) |
| 1800 | 88 | 128 | 152 | 148 | EC Table 6.5 (exact typ, RRT=16.2 kOhm) |

## 7. Parameter Measurement Information `[p.19]`
- **7.1 Gate Driver Rise/Fall Time (Fig 7-1 `[p.19]`)**: `t_r` and `t_f` measured between 10% and 90% of `V(LOx)` / `V(HOx)` (12 ns typ into 3.3 nF `[p.12]`).
- **7.2 Gate Driver Dead Time (Fig 7-2 `[p.19]`)**: `t_THL` (HOx falling 10% to LOx rising 10%) and `t_TLH` (LOx falling 10% to HOx rising 10%).
