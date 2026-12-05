# Sections 1–4: Overview, Features, Applications, and Device Comparison `[p.1–3]`

## 1. Features `[p.1]`
- **Wide input voltage range**: 3.5 V to 78 V (85 V absolute maximum); minimum 2.8 V when `V(BIAS) > 3.5 V`.
- **Wide output voltage range**: 3.3 V to 78 V.
- **Ultra-low quiescent current**: 3 µA shutdown `I_Q`; 60 µA active operating `I_Q` (uSleep enabled).
- **3% reverse current limit accuracy** for precise battery/capacitor charging currents (`ΔV(ISNS) = 50 mV` typ, 49–51.7 mV @ 25°C `[p.11]`).
- **Integrated average input or output current monitor / limiter** (`ISNSP`, `ISNSN`, `IMONOUT`).
- **Dynamic output voltage tracking**: Analog (`SS/ATRK`) or digital PWM (`DTRK`, 150–500 kHz).
- **Selectable Power Save Mode (PSM)** (`MODE = Low`) for up to ~99% efficiency (including Automatic Conduction Mode on `LM51770`) or **Forced PWM / CCM** (`MODE = High`) for bidirectional operation.
- **Dual integrated HV supply LDOs (`VIN` and `BIAS`)** with automatic `VMAX` switchover (`6.5 V` typ).
- **Fixed switching frequency across Boost, Buck-Boost, and Buck modes**: programmable from 100 kHz to 1.8 MHz via `RT` or external `SYNC` clock.
- **Selectable Dual Random Spread Spectrum (DRSS)** (±7.8% modulation) via `CFG`.
- **Adjustable input UVLO** (`EN/UVLO`), **selectable Hiccup OCP/short-circuit protection**, and **logic-level high-side gate outputs** (`HO1_LL`, `HO2_LL`) for optional external gate drivers.

## 2. Applications `[p.1]`
- Non-isolated DC/DC supplies (merchant DC/DC, remote radio units, motor drive control)
- **Backup power systems (battery backup, UPS, fire safety)** — see Section 9.3.1 `[p.54–56]`
- Industrial PC (SBC), Medical PSU, PoE routers, Solar charge controllers

## 3. Description & Package Information `[p.1]`
The LM51770x (`LM51770`, `LM517701`) is a 78 V wide-VIN synchronous bidirectional 4-switch buck-boost controller that regulates output voltage whether `VIN > VOUT`, `VIN ≈ VOUT`, or `VIN < VOUT` at a fixed switching frequency. Its optional average current monitor/limiter supports constant-current (CC) and constant-voltage (CV) charging of backup storage elements (batteries or supercapacitors) alongside seamless backup discharge `[p.1, p.54]`.

| Part Number | Package | Body Size (NOM) |
| --- | --- | --- |
| LM51770 | DCP038 (38-pin HTSSOP) | 9.7mm x 4.4mm |
| LM517701 | DCP038 (38-pin HTSSOP) | 9.7mm x 4.4mm |

## 4. Device Comparison — Table 4-1 `[p.3]`
| FUNCTION | LM51770 | LM517701 | LM5177 | LM251772 | LM51772 |
| --- | --- | --- | --- | --- | --- |
| Maximum Recommended Input Voltage | 78V | 78V | 60V | 36V | 55V |
| Absolute Maximum Input Voltage | 85V | 85V | 85V | 48V | 59V |
| Maximum Recommended Switching Frequency | 1.8MHz | 1.8MHz | 600kHz | 600kHz | 2.2MHz |
| Peak current sense threshold | 50mV | 75mV | 50mV | 50mV | 50mV |
| Default Output Voltage Value | n/a | 24V | n/a | 5.1V | 12V |
| Default Output Current Limit Value | n/a | n/a | n/a | 900mA | 5A |
| I2C interface | no | no | no | yes | yes |
| Output Start-up State Without Programming | Enabled | Enabled | Enabled | Disabled | Enabled |
| PSM - Automatic Conduction Mode | yes | no | no | yes | yes |
| PSM - Programmable Conduction Mode | no | no | no | no | yes |
| Output Discharge | no | no | no | yes | yes |
| Input voltage regulation | with external circuit | with external circuit | with external circuit | yes | yes |
| Logic output pins for external gate driver | yes | yes | yes | no | no |
| Analog Current Limit Setting Pin | no | no | no | no | yes |
| Tj Temperature Range | -40°C to 125°C | -40°C to 125°C | -40°C to 125°C | 0°C to 70°C | -40°C to 125°C |

> **Key `LM51770` vs `LM517701` differences `[p.3, p.11]`**: `LM51770` has a **50 mV** peak current sense threshold and supports **PSM Automatic Conduction Mode (ACM)**; `LM517701` has a **75 mV** peak sense threshold, **24 V** default internal FB option, and no PSM ACM. Neither has I2C (unlike `LM51772`/`LM251772`), and both require an external circuit for `VIN` (input/battery) voltage regulation.
