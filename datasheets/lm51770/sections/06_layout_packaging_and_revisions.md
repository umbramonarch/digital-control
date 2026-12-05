# Sections 9.5–12: Layout, Support, Revision History, and Packaging `[p.59–70]`

## 9.5 Layout Guidelines `[p.59–60]`
- **9.5.1.1 Power Stage Layout `[p.59]`**: Place `CIN`, `COUT`, and MOSFETs `Q1–Q4` on top side; small-signal components on bottom side shielded by at least one inner ground plane. Minimize the two critical high-di/dt loops: (1) `CIN` → `Q1` → `Q2` → `CIN` GND, and (2) `COUT` → `Q3` → `Q4` → `COUT` GND.
- **9.5.1.2 Gate Driver Layout `[p.59]`**: Keep `HO1`/`HO2` and `LO1`/`LO2` traces ultra-short. Route `(HO1, SW1)`, `(HO2, SW2)`, `(LO1, PGND)`, and `(LO2, PGND)` as tight differential pairs for flux cancellation. Minimize `VCC`, `HB1`, `HB2` decoupling capacitor loop areas.
- **9.5.1.3 Controller Layout `[p.59–60]`**:
  - Keep sensitive analog nodes (`COMP`, `FB`, `SLOPE`, `SS/ATRK`, `RT`) away from noisy switch/gate nodes (`SW1`, `SW2`, `HO1`, `HO2`, `LO1`, `LO2`, `HB1`, `HB2`).
  - Route `(CSA, CSB)` and `(ISNSP, ISNSN)` as differential pairs with dedicated **Kelvin connections** to their shunt resistors.
  - Separate `PGND` and `AGND` and star-connect at a single point near the IC ground pins.
  - Solder the exposed HTSSOP **PowerPAD** to `AGND` with thermal lands and thermal vias into the internal ground plane (`RθJC(bot) = 1.2 °C/W`, `RθJA = 33.6 °C/W`).
- **9.5.2 Layout Example (Fig 9-20 `[p.60]`)**: Shows symmetrical inline `CIN` → `Q1/Q2` → `R_SNS` + `L1` → `Q3/Q4` → `COUT` top-layer power path adjacent to the 38-pin HTSSOP package.

## 10. Device and Documentation Support `[p.61]`
- WEBENCH® Power Designer support (`www.ti.com/webench`) and `LM51770-QUICKSTART-CALC` Excel calculator referenced in Section 9.1 `[p.44]` and metadata.
- TI E2E™ Support Forums (`e2e.ti.com`), ESD handling caution (`±2000 V` HBM, `±750 V` corner / `±500 V` other CDM).

## 11. Revision History `[p.62]`
Document `SNVSCL2A` — Initial release **December 2024 (Rev. *)**, revised **August 2025 (Rev. A)**:

| Change | Page |
| --- | --- |
| Added LM517701 throughout the document | 1 |
| Add LM517701 to device comparison table | 3 |
| Added differential rating for ISNSP/N | 7 |
| Added Symbol Vth+(CSB-CSA) | 9 |
| Added Symbol Vth-(CSB-CSA) | 9 |
| Changed TBD to 22us for Minimum time low EN toggle | 14 |
| Added internal feedback divider description | 29 |
| Added details about Hiccup | 34 |
| Added description for external gate driver outputs | 39 |
| Added design requirements section | 45 |
| Added missing denominator in Formula | 45 |
| Updated formula with over current sense limits | 46 |
| Added system examples | 54 |

## 12. Mechanical, Packaging, and Orderable Information `[p.62–70]`
- **Package**: `DCP` (R-PDSO-G38), 38-pin PowerPAD™ Plastic Small Outline (HTSSOP), `9.7 mm × 4.4 mm` nominal body, `0.50 mm` lead pitch, exposed thermal pad.
- **Orderable Part Numbers found in Addendum `[p.63–70]`**: `LM517701`, `LM517701DCPR`, `LM51770DCPR` (RoHS, Reel of 2000 / 2500, `-40°C to 125°C` `T_J`).
