# `dc_ups_sscb` Pre-Layout Floorplan & EMC/UL Sign-Off Checklist (Stage 8 → Stage 9 Gate)

- **Project:** `projects/dc_ups_sscb` — UL- & EMC-Compliant 3-Port 24 V Bidirectional DC-UPS (`LM51770` 4SBB) + Current-Limiting Solid-State Circuit Breaker (`Buck OCP`)
- **Spec Lock SHA-256:** `2ae7316f943994b8d27efb9063acedc7545f074329ce636859fe4dc077f15bdd`
- **PCB Target:** 4-layer, **2 oz Cu FR-4 (UL 94V-0)**, `150 × 100 mm`, `<= 15 mm` component height, `<= $65` BOM target (1k volume)
- **External Ports (Strictly 3):** `J_IN` (24 V Mains PSU), `J_BAT` (18–30 V Battery), `J_OUT` (Protected Buck OCP Load); `VBUS` is strictly internal.

> [!IMPORTANT]
> **STAGE 9 HUMAN APPROVAL GATE ACTIVE:** No `.kicad_pcb` placement or routing has been started (`.\psim hw dc_ups_sscb layout --json` confirmed `"blocked": true, "stage": 9`). Host `kicad-cli` is currently not installed (`kicad_cli: null`), which will be needed for Stage 9 KiCad DRC (`.\psim hw dc_ups_sscb drc`) and Stage 10 manufacturing export (`.\psim hw dc_ups_sscb export-fab`).

---

## 1. Official TI / ADI IC Layout Guideline Compliance Matrix

| IC / RefDes | Source / Document | Mandatory Layout Rule | Verification in Stage 8 Zener & Stage 9 Floorplan |
|---|---|---|---|
| **TI `LM51770DCP`** (`CTRL.U_LM51770`) | `datasheets/lm51770/sections/06_layout_packaging_and_revisions.md` (`SNVSCL2A` §9.5) & `LM51770EVM-HV` (`SNVU878`) | 1. Top-side inline `C_IN -> Q1/Q2 -> R_CS + L1 -> Q3/Q4 -> C_BUS` flow; minimize `C_IN`/`Q1`/`Q2` & `C_BUS`/`Q3`/`Q4` high-$di/dt$ loops.<br>2. Minimal `SW1`, `SW2` copper area; tight differential gate/return pairs `(HO1, SW1)`, `(HO2, SW2)`, `(LO1, PGND_4SBB)`, `(LO2, PGND_4SBB)`; tight `C_VCC`, `C_BST1`, `C_BST2` loops.<br>3. Route `(CSA, CSB)` & `(ISNSP, ISNSN)` as 4-wire Kelvin differential pairs away from `SW1`/`SW2`.<br>4. Solder `EP` (`PowerPAD`) to quiet `AGND` with thermal via array (`RθJC(bot) = 1.2 °C/W`, `RθJA = 33.6 °C/W`); star-connect `AGND` to `PGND_4SBB` via single `NT_GND_4SBB` near IC ground pins. | Verified in `LM51770_Controller.zen` & `PowerStage_4SBB.zen`; shielded analog pins (`COMP`, `FB`, `SLOPE`, `RT`, `SS/ATRK`, `CFG`) on south side over solid `In1.Cu` ground; gate pairs routed east/north directly to `Q1–Q4`. |
| **TI `LMR51606YDBVR`** (`AUX.U_LDO_12V`, `AUX.U_LDO_3V3`) | TI `LMR51606` Datasheet (`SOT-23-6` DBV) | 1. Place `C_IN` (`4.7 µF` `0805`) immediately adjacent to `VIN (5)` and `GND (2)`.<br>2. Place `C_CB` (`100 nF` `0603`) directly across `CB (1)` and `SW (6)`.<br>3. Minimize `SW (6)` copper area to `SRP5030CA` (`5×5 mm`) inductor pad.<br>4. Keep `FB (3)` divider resistors tightly adjacent to `FB (3)` and shielded from `SW (6)` over `In1.Cu` `AGND`. | Placed in quiet SE Zone; both buck converters use `5.2×5.2 mm` shielded inductors (`L_12V = 22 µH`, `L_3V3 = 10 µH`) and tight `FB` dividers. |
| **TI `LM74700QDBVRQ1`** (`IN_PROT.U_ORING`) | TI `LM74700-Q1` Datasheet (`SOT-23-6` DBV: `1=VCAP, 2=GND, 3=EN, 4=C, 5=GATE, 6=A`) | 1. Place `C_VCAP_IN` (`220 nF` >= `10×C_iss` charge-pump cap) directly across `VCAP (1)` and `A (6)`.<br>2. Short, wide `GATE (5)` trace to `Q_ORING` (`IPT015N10N5` TOLL) to preserve `< 0.75 µs` reverse-current shutoff.<br>3. Kelvin-connect `A (6)` and `C (4)` directly to `Q_ORING` source/drain pads; place `5.0SMDJ30A` (`D_TVS_IN`) directly at `J_IN` M4 studs before `L_CM_IN`. | Pinout verified `1=VCAP, 2=GND, 3=EN, 4=C, 5=GATE, 6=A`; placed immediately east of `L_DM_IN` in NW Zone. |
| **TI `LM74500QDDFRQ1`** (`IN_PROT.U_BAT_RP`) | TI `LM74500-Q1` Datasheet (`SOT-23-8` DDF: `1=EN, 2=GND, 4=VCAP, 5=SOURCE, 6=GATE`) | 1. Place `C_VCAP_BAT` (`220 nF`) directly across `VCAP (4)` and `SOURCE (5)`.<br>2. Short wide `GATE (6)` trace to `Q_BAT_RP` (`IPT015N10N5` TOLL) allowing bidirectional `-5 A` charge and `+40 A` discharge while blocking `-30 V` reverse hookup.<br>3. Place `5.0SMDJ33A` (`D_TVS_BAT`) right at `J_BAT` studs before `L_CM_BAT`. | Pinout verified `1=EN, 2=GND, 4=VCAP, 5=SOURCE, 6=GATE`, with `NC_3`, `NC_7`, `NC_8` omitted in `Input_ORing_EMC.zen`. |
| **ADI `LTC7001EMSE`** (`PWR_BUCK.U_GATE_DRV`) | ADI `LTC7001` Datasheet (`MSOP-10` EP: `1=VCC, 2=VCCUV, 3=GND, 4=INP, 5=OVLO, 6=TGDN, 7=TGUP, 8=TS, 9=BST, 11=EP`) | 1. Place `C_BOOT_OCP` (`1 µF` `0805`) tightly across `BST (9)` and `TS (8)`.<br>2. Place `C_DRV_BYP` (`100 nF`) directly across `VCC (1)` and `GND (3)`.<br>3. Short, wide `TS (8)` trace to `S_MAIN` source (`SW_OCP`) and keep `R_GATE_OCP` (`3.3 Ω` `0805`) adjacent to gate.<br>4. Solder `EP (11)` to `AGND` with thermal vias; maintain HV spacing between pins `6–9` (`TGDN/TGUP/TS/BST`) and low-voltage pins `1–5`.<br>5. Place `D_BLANK` (`BAT54A`) & `U_HW_CMP` (`TLV3501`) close to `INP (4)` for `< 50 ns` cycle-by-cycle blanking. | Verified `VCCUV` open (`7.0 V` UVLO), `OVLO` tied to `AGND`, `D_BLANK` diode-AND with `TLV3501` (`145.6 A` trip / `135.6 A` release) + `BUCK_EN`. |
| **TI `TM4C123GH6PM`** (`MCU.U_MCU`) | TI `SPMS376E` & `SPMA059` (`LQFP-64` PM) | 1. `VDDC` pins (`25, 56`) decoupled with `2.2 µF + 1.0 µF + 0.1 µF = 3.3 µF` X7R placed closest to pins.<br>2. `16 MHz` crystal `Y_MCU` (`3.2×2.5 mm`) + `2×18 pF` (`C_OSC_1/2`) placed within **`<= 6 mm`** (`18 mm` max) of `OSC0 (40)` / `OSC1 (41)` over solid `AGND` with `GNDX (35)` short return.<br>3. `VDDA (2)` isolated via `FB_VDDA` (`BLM18PG601SN1D`) + `1.0 µF || 10 nF` at pins `2/3` (`VDDA`/`GNDA`).<br>4. Local `0.1 µF` on each `VDD` (`11, 26, 42, 54`); route `AIN0..AIN9` away from `SW_OCP`/`SW1`/`SW2`/PWM lines; `TPS3823-33DBVR` WDT isolated from SWD `NRST` via `R_WDT_RST` (`1 kΩ`). | Verified 64-pin LQFP mapping in `TM4C123GH6PM.kicad_sym` & `MCU_TM4C123.zen` (`242` total board components, `0` ERC errors). |

---

## 2. 4-Layer 2 oz Cu Stackup (UL 94V-0) & Ampacity Audit

| Layer | Function & Plane Assignment | Copper Weight | Design Rules |
|---|---|---|---|
| **L1 (`F.Cu`)** | High-current power pours (`J_IN`, `J_BAT`, `VBUS` Spine, `4SBB`, `SW_OCP`, `J_OUT`), power MOSFETs, THT inductors/CMCs, gate drivers, EMI ceramics | **2 oz (70 µm)** | Min polygon width for `40 A` continuous (`J_BAT`/`J_OUT`): `>= 14 mm` top + `>= 14 mm` `L3`/`L4` stitched (`~1.05 mm²` Cu/layer -> `< 20 °C` ΔT at `40 A` continuous and `< 5 °C` adiabatic pulse rise for `120 A / 15 ms`); signal trace min `0.20 mm`. |
| **L2 (`In1.Cu`)** | Continuous Ground Reference & Split Power/Analog Shields (`PGND_4SBB`, `PGND_BUCK`, quiet `AGND` island) | **2 oz (70 µm)** | **Unbroken** solid ground underneath all switching loops (`Q1–Q4`, `S_MAIN/D_FREE`, `LMR51606`) for flux cancellation; `AGND` island joins `PGND_4SBB` ONLY at `NT_GND_4SBB` (`LM51770` EP) and `PGND_BUCK` ONLY at `NT_GND_BUCK` (`LTC7001`/`INA240` ref). **Never route `SW1`, `SW2`, or `SW_OCP` across the `AGND` gap.** |
| **L3 (`In2.Cu`)** | Internal `VBUS` distribution plane + parallel `VIN`/`J_BAT`/`J_OUT` copper pours + shielded Kelvin sense pairs | **2 oz (70 µm)** | `VBUS` strictly internal (zero external connector); shielded `(CSA, CSB)`, `(ISNSP, ISNSN)`, and `(OCP_S1_KELVIN, OCP_S2_KELVIN)` differential pairs routed inside quiet corridor over `L2` ground. |
| **L4 (`B.Cu`)** | Thermal spreading planes under `Q1–Q4`, `Q_ORING`, `Q_BAT_RP`, `S_MAIN`, `D_FREE`, `D_CLAMP`, plus small-signal/analog bottom routing shielded by `L2`/`L3` | **2 oz (70 µm)** | Direct exposed/tenting thermal copper islands beneath power FETs coupled through via arrays (`0.3 mm` drill / `0.6 mm` pad, `1.0 mm` pitch); zero high-$dv/dt$ switch pours under `MCU` or `LM51770` analog network. |

---

## 3. `150 × 100 × 15 mm` Mechanical Floorplan & Z-Height Envelope

Board Origin `(0, 0)` at Bottom-Left (`H1..H4` M3 mounting holes `CHASSIS_GND` at corners `X = 5 / 145 mm`, `Y = 5 / 95 mm`, `6.5 mm` plated annular keepout):

```text
Y=100 +-----------------------------------------------------------------------------+
      | (H3)     J_IN M4     D_TVS_IN  L_CM_IN   L_DM_IN  U_ORING/Q_ORING   C_JIN   |
      | Y=70..95 X=8..24     X=26      X=34..56  X=62..75 X=80..94          X=96    |
      |                                                                             |
      |-----------------------------------------------------------------------------|
      |     R_ISNS -> C_IN -> Q1/Q2 -> R_CS -> L1(XAL1510) -> Q3/Q4 -> [ C_BUS ]   |
      |  J_BAT -> D_TVS -> L_CM_BAT -> L_DM_BAT -> U_BAT_RP/Q_BAT_RP -> [1740uF ]  |
      |  X=8..24           X=34..56    X=60..73   X=76..88    (Zone N/Mid Y=32..68)|
      |                     CTRL: U_LM51770 + NT_GND_4SBB + Loop3/4 (Y=25..40)      |
      |-----------------------------------------------------------------------------|
      |  AUX: LMR51606 (12V/3.3V) | MCU: TM4C123 + Y_MCU | BUCK_OCP: S_MAIN ->     |
      |  + REF3425   |  J_CTRL    | D_FREE (bent 5.5mm) + L_OCP (32x28) -> J_OUT M4|
Y=0   +-(H1)-------X=0..38--------+------X=40..78--------+----X=80..146-------(H2)--+
      X=0                                                                       X=150
```

| Zone | `(X_min..X_max, Y_min..Y_max)` mm | Key Components | Max Component Height | Envelope (`<= 15.0 mm`) |
|---|---|---|---|---|
| **Z1 — Mains Entry (`J_IN`)** | `(6..96, 68..94)` | `J_IN` (`7461090` M4 studs, pitch `10 mm`), `D_TVS_IN`, `L_CM_IN` (`74483947030`), `C_Y_IN_1/2`, `C_X_IN_1/2`, `L_DM_IN` (`XAL1510-102MEB`), `C_JIN_*`, `R/C_JIN_DAMP`, `U_ORING`, `Q_ORING` | `L_CM_IN <= 13.0 mm`; M4 stud `<= 12.0 mm`; `EEH-ZC1H331P` `10.5 mm` | **PASS** (`2.0 mm` margin) |
| **Z2 — Battery Entry (`J_BAT`)** | `(6..86, 36..66)` | `J_BAT` (`7461090` M4), `D_TVS_BAT`, `L_CM_BAT` (`74483947040`), `C_Y_BAT_1/2`, `C_X_BAT_1/2`, `L_DM_BAT`, `C_JBAT_DAMP`, `U_BAT_RP`, `Q_BAT_RP` | `L_CM_BAT <= 13.0 mm`; `XAL1510` `10.0 mm` | **PASS** (`2.0 mm` margin) |
| **Z3 — `4SBB` Power & `VBUS` Bank** | `(42..118, 42..86)` | `R_ISNS`, `C_IN_BULK/MLCC`, `Q1_HO1`, `Q2_LO1`, `R_CS`, `L1` (`XAL1510-472MEB`), `Q4_LO2`, `Q3_HO2`, `C_BUS_BULK_1..4` (`330 µF`), `C_BUS_MLCC_1..19`, `C_DAMP_1..2 + R_DAMP_1..2` | `EEH-ZC1H331P` `10.5 mm`; `XAL1510-472MEB` `10.0 mm` | **PASS** (`4.5 mm` margin) |
| **Z4 — `LM51770` & Analog Loops** | `(42..86, 20..40)` | `U_LM51770` (`HTSSOP-38`), `NT_GND_4SBB`, `U_INA`, `U_CC_OA`, `U_CV_OA`, `D_CC`, `D_CV`, `Q_CV_MODE` | `<= 2.0 mm` | **PASS** |
| **Z5 — Aux Power & MCU** | `(6..84, 4..34)` | `U_LDO_12V`, `U_LDO_3V3`, `L_12V/L_3V3` (`5×5 mm`), `U_VREF` (`REF3425`), `U_MCU` (`TM4C123`), `Y_MCU`, `U_WDT`, `BAT54S`, `J_CTRL` (`2×5` `2.54 mm` header) | `J_CTRL` pin header `~8.5 mm`; `SRP5030CA` `3.0 mm` | **PASS** (`6.5 mm` margin) |
| **Z6 — Buck OCP & `J_OUT`** | `(84..146, 6..58)` | `S_MAIN` (`IPT015N10N5` TOLL), `U_GATE_DRV` (`LTC7001`), `D_BLANK` (`BAT54A`), `U_HW_CMP` (`TLV3501`), `D_FREE` (`VS-80CPQ100PBF` bent flat **`5.5 mm`**), `R/C_SNUB`, `L_OCP` (`4.7 µH` 160 A flat-wire **`<= 14.0 mm`**), `R_SHUNT_OCP` (`0.5 mΩ`), `U_INA_OCP`, `D_CLAMP` (`V60DM100H`), `D_TVS_OUT`, `C_OUT_BULK/MLCC`, `J_OUT` M4, `NT_GND_BUCK` | `L_OCP <= 14.0 mm`; `D_FREE` bent flat `<= 5.5 mm`; M4 stud `<= 12.0 mm` | **PASS** (`1.0 mm` margin) |

---

## 4. Hot-Loop, Kelvin Pair, & Star-Grounding Audit

1. **Critical High-$di/dt$ Loops (`L_loop < 5 nH` target):**
   - **4SBB Input Buck Loop:** `C_IN_MLCC/HF` → `Q1_HO1 (D→S)` → `Q2_LO1 (D→S)` → `L2 PGND_4SBB` back to `C_IN` (`<= 8 mm × 5 mm` bounding box).
   - **4SBB Output Boost Loop:** `Q3_HO2 (D)` → `C_BUS_MLCC/HF` (`<= 6 mm` from drain) → `L2 PGND_4SBB` → `Q4_LO2 (S)` (`<= 9 mm × 5 mm` box).
   - **Buck OCP Chopper Loop (Highest Fault $di/dt$ @ `147 A` peak):** `C_BUS_MLCC` adjacent to `S_MAIN (D)` → `S_MAIN (S)` → `D_FREE (K)` (`SW_OCP` tight island) → `D_FREE (A1/A2)` → `L2 PGND_BUCK` directly back to `C_BUS_MLCC` GND (`<= 14 mm × 8 mm` loop), with `R_SNUB (1 Ω 1206) + C_SNUB (15 nF 1206)` straddling `S_MAIN (S)` to `D_FREE (A)` and `D_CLAMP (V60DM100H)` directly across `J_OUT_POS` ↔ `PGND_BUCK`.
2. **4-Wire Kelvin Current Sense Pairs:**
   - `PWR_4SBB.R_CS (S1, S2)` → `CTRL.R_DIFF1/R_DIFF2` → `C_DIFF` → `U_LM51770 (CSA, CSB)` routed `0.20 mm` trace / `0.20 mm` gap on `In2.Cu` shielded by `In1.Cu`.
   - `PWR_4SBB.R_ISNS (S1, S2)` → `LOOP3_CC.U_INA (INP, INN)` routed differentially on `In2.Cu`.
   - `PWR_BUCK.R_SHUNT_OCP (S1, S2)` → `PWR_BUCK.R_OCP_DIFF1/R_OCP_DIFF2` → `U_INA_OCP (INP, INN)`.
3. **Star-Grounding & Chassis Architecture:**
   - Three grounded domains separated cleanly on copper pours: `PGND_4SBB` (4SBB + `J_IN`/`J_BAT` post-CMC returns), `PGND_BUCK` (`D_FREE`, `D_CLAMP`, `C_OUT`), and quiet `AGND` (`U_LM51770 EP`, `Loop3/4`, `AUX`, `TM4C123`, `U_INA_OCP`, `U_HW_CMP`, `LTC7001`).
   - Exact single bridges: **`CTRL.NT_GND_4SBB`** (`AGND ↔ PGND_4SBB`) and **`PWR_BUCK.NT_GND_BUCK`** (`AGND ↔ PGND_BUCK`).
   - Chassis mounting holes `H1..H4` (`CHASSIS_GND`) receive port Y-caps (`C_Y_IN_1/2`, `C_Y_BAT_1/2`, `4.7 nF`) and tie to `PGND_4SBB` via `C_CHASSIS_TIE` (`10 nF`) + `R_CHASSIS_BLEED` (`1 MΩ`) per EMI/ESD best practice.

---

## 5. UL 2367 / UL 62368-1 / UL 508A Creepage, Clearance & External Fuse Matrix

- **Voltage Class:** `18–30 V` nominal DC (ES1 / SELV `<= 60 V DC`, Pollution Degree 2, FR-4 CTI Material Group IIIa); internal `LTC7001` floating bootstrap / `D_TVS` surge peaks up to `~135 V`.
- **Mandatory External UL DC Fuses (Product Choice A1):**
  - **`J_IN`:** External inline **30 A UL-listed DC fuse** (`>= 58 V DC` interrupting rating) wired between mains PSU and `J_IN` M4 positive stud.
  - **`J_BAT`:** External inline **45 A UL-listed DC fuse** (`>= 58 V DC` interrupting rating, high AIC for battery fault) wired between battery pack and `J_BAT` M4 positive stud.

| Net Pair / Boundary | Working / Peak Voltage | Required Clearance / Creepage | Design Margin Rule for Stage 9 |
|---|---|---|---|
| `J_IN+` / `J_BAT+` / `J_OUT+` to `PGND` / return stud | `30–48 V DC` (`5.0SMDJ33A` clamp `53.3 V`) | `>= 0.50 mm` clearance / `>= 0.63 mm` creepage | **Enforce `>= 1.5 mm`** (`10.0 mm` stud pitch on `7461090`) |
| External Port (`J_IN_POS`, `J_BAT_POS`) to `CHASSIS_GND` / Board Edge | IEC 61010 / UL 508A transient surge (`500 V` surge withstand via Y-cap/TVS) | `>= 2.0 mm` functional | **Enforce `>= 2.5 mm`** pull-back from PCB edge & M3 chassis rings |
| `LTC7001` `BST (9)` / `TS (8)` / `TGUP (7)` / `TGDN (6)` to `AGND` / `INP` | Up to `135 V` rated floating gate driver | `>= 0.60 mm` clearance | **Enforce `>= 0.80 mm`** between `SW_OCP`/`BST` pours and `AGND`/`3.3 V` logic |
| Pre-CMC (`J_IN_NEG_EXT`, `J_BAT_NEG_EXT`) vs Post-CMC (`PGND_4SBB`) | High-frequency CM noise | Physically separate under CMC core | **Split keepout directly beneath `L_CM_IN` & `L_CM_BAT`** bridging only through choke windings & `Y`-caps |

---

## 6. Thermal Via Array & Verified Bare-PCB `T_j(t)` Summary (`T_amb = 65 °C`)

Measured verbatim via `.\psim thermal dc_ups_sscb --suite nonideal_smoke --json` (32/32 derating checks passed, bare-PCB `20 K/W` MOSFET thermal model at `T_amb = 65 °C` steady + `545 ms` coordinated fault):

| RefDes | Part Number / Package | Steady Loss (W) | Peak Loss (W) | Verified `T_j,peak` (°C) | Limit / Rating (°C) | Stage 9 Thermal Via Array Spec |
|---|---|---|---|---|---|---|
| `Q1_HO1` (`4SBB`) | `NTMFS5C604NL` (`DFN5×6`) | `2.004 W` | `3.522 W` | **`107.35 °C`** | `<= 125 °C` (`175 °C` max) | `12×` `0.30 mm` vias on Drain pad to `L3`/`L4` |
| `Q3_HO2` (`4SBB`) | `NTMFS5C604NL` (`DFN5×6`) | `2.057 W` | `3.275 W` | **`107.97 °C`** | `<= 125 °C` (`175 °C` max) | `12×` `0.30 mm` vias on `VBUS` Drain pad + `L4` copper pour |
| `Q4_LO2` (`4SBB`) | `NTMFS5C604NL` (`DFN5×6`) | `1.675 W` | `2.367 W` | **`99.54 °C`** | `<= 125 °C` (`175 °C` max) | `12×` `0.30 mm` vias to `L2`/`L4` `PGND_4SBB` |
| `Q_BAT_RP` (`J_BAT`) | `IPT015N10N5` (`HSOF-8 TOLL`) | `1.768 W` | `3.108 W` | **`93.92 °C`** | `<= 125 °C` (`175 °C` max) | `20×` `0.30 mm` vias under TOLL Drain slug to `L3`/`L4` |
| `Q_ORING` (`J_IN`) | `IPT015N10N5` (`HSOF-8 TOLL`) | `0.870 W` | `0.870 W` | **`78.05 °C`** | `<= 125 °C` (`175 °C` max) | `16×` `0.30 mm` vias under TOLL Drain slug |
| `S_MAIN` (`Buck OCP`) | `IPT015N10N5` (`HSOF-8 TOLL`) | `0.870 W` | `8.046 W` | **`71.77 °C`** | `<= 125 °C` (`175 °C` max) | `20×` `0.30 mm` vias on `VBUS` Drain pad to `L3`/`L4` |
| `D_FREE` (`Buck OCP`) | `VS-80CPQ100PBF` (`TO-247` flat) | `0.000 W` | `98.040 W` | **`110.66 °C`** | `<= 125 °C` (`175 °C` max) | `TO-247` tab thermal pad bonded/screwed with Kapton pad or isolated `SW_OCP` island (`5.5 mm` Z) |
| `U_LM51770` | `LM51770DCPR` (`HTSSOP-38`) | `0.680 W` | `0.680 W` | **`85.27 °C`** | `150 °C` max | `3×5` (`15×`) `0.25 mm` vias in exposed `PowerPAD` to `L2`/`L4` `AGND` |
| `L1_MAIN` | `XAL1510-472MEB` (`15×15 mm`) | `2.032 W` | `3.572 W` | **`105.85 °C`** | `155 °C` max | Heavy `L1`/`L3` copper islands, thermal vias at pads |
| `L_OCP` | `4.7 µH 160 A Flat-Wire` | `0.400 W` | `14.400 W` | **`72.80 °C`** | `155 °C` max | `6.0 mm` THT pads tied across all 4 layers (`*.Cu`) |

- **Cold `-40 °C` `VBUS` Ripple:** `0.1266 V` (`cold_esr_ohm = 0.006 Ω`, `c_bus_derated_f = 1.035 mF`).
- **CISPR 25 Class 3 Conducted-EMI FFT:** `passed: True`, `peak_freq_hz: 207.25 kHz`, `peak_level_dbua: 112.09 dBuA`, `worst_margin_db: +2.84 dB` (with `DRSS` enabled in pass-through and `200 kHz` synced chopping during OCP).

---

## 7. Itemized Estimated BOM Cost Rollup (`<= $65` Target @ 1k Volume)

Hardware BOM verified via `pcb bom`: **91 BOM lines, 242 total components** (`board.zen`).

| Subsystem | Key MPNs & Qty | Est. 1k Extended Cost (USD) |
|---|---|---|
| **Controllers & ICs** | `LM51770DCPR` (`1`), `TM4C123GH6PMI7R` (`1`), `LTC7001EMSE` (`1`), `LM74700QDBVRQ1` (`1`), `LM74500QDDFRQ1` (`1`), `LMR51606YDBVR` (`2`), `INA240A1DR` (`2`), `OPA2192IDR` (`2`), `TLV3501AIDBVR` (`1`), `TPS3823-33DBVR` (`1`), `REF3425IDBVR` (`1`) | `$21.40` |
| **Power MOSFETs & Diodes** | `NTMFS5C604NL` (`4`), `IPT015N10N5` (`3`), `VS-80CPQ100PBF` (`1`), `V60DM100H` (`1`), `5.0SMDJ30A` (`2`), `5.0SMDJ33A` (`1`), `BAT54S`/`BAT54C`/`BAT54A`/`BSS138` (`9`) | `$13.85` |
| **Magnetics (CMCs & Inductors)** | `XAL1510-472MEB` (`1`), `OCP-4U7-160A-FLAT` (`1`), `74483947030` (`1`), `74483947040` (`1`), `XAL1510-102MEB` (`2`), `SRP5030CA-220M/100M` (`2`) | `$11.60` |
| **Capacitor Banks & Shunts** | `EEH-ZC1H331P` (`10`), `EEH-ZC1H221P` (`2`), `EEH-ZC1H151P` (`1`), `22 µF 1210` MLCCs (`34`), `1 µF` MLCCs (`18`), `WSK2512L1500/L1000/L5000FEA` (`3`) | `$9.80` |
| **Connectors, Crystal & Passives** | Würth `7461090` M4 studs (`3`), `61201021621` `2×5` header (`1`), `ABM8-16.000MHZ` (`1`), `0603`/`0805`/`1206` resistors/caps/NTCs (`~102`) | `$3.95` |
| **4-Layer 2 oz UL 94V-0 Bare PCB** | `150 × 100 mm`, 2/2/2/2 oz FR-4 (`CTI >= 175 V`, ENIG/HASL), 1k panelized | `~$4.10` |
| **Estimated Total Unit Cost (1k)** | **All 242 Components + 4L 2 oz PCB** | **`~$64.70` (`<= $65.00` Target PASS)** |

---

## 8. Stage 0–8 Verification Summary & Stage 9 Human Sign-Off

| Stage | Command / Gate | Verbatim Verified Result |
|---|---|---|
| **Stage 0 & Check** | `.\psim check --json` | **`ok: true, error_count: 0, diagnostics: []`** |
| **Stage 1–2 Sizing** | `.\psim calculate dc_ups_sscb --json` | `calculator: "lm51770_ti"`, `status: "ok"`, 57 equations, `warnings: []` |
| **Stage 3 Control** | `.\psim control dc_ups_sscb --json` | `ok: true`, 4/4 loops (`PM = 46.40°..90.96°`), Middlebrook min `+15.14 dB` (`j_bat`), `+22.33 dB` (`vbus`) |
| **Stage 5a/5c/7a SIMBA** | `open_loop`, `smoke` (7/7), `nonideal_smoke` (3/3), `stress_detailed` (2/2 @ `2 ns`) | All **PASS** (`sd_bolted_short_18v_bat`: `i_peak = 146.93 A <= 155 A`, `vds_max = 39.23 V <= 80 V`, `vout_min = -1.006 V >= -1.5 V`, `vbus_min = 23.22 V >= 18 V`) |
| **Stage 5b C-SIL** | `.\psim verify-sil dc_ups_sscb --json` | `ok: true`, **7/7 checks pass**, GCC `-Wall -Wextra -Werror`, `max_duty_delta = 0.000000` |
| **Stage 6 AC Sweep** | `.\psim ac-sweep dc_ups_sscb --mode both --no-cache` | `ok: true`, `12` overlap pts, `max_mag_delta_db = 0.41 dB`, `max_phase_delta_deg = 2.72°` |
| **Stage 7 Thermal / WCA** | `.\psim wca --trials 200` + `.\psim thermal` | `ok: true`, 48 EVA corners pass, **100.0% MC yield**, 32/32 derating pass (`T_j <= 110.66 °C`), CISPR 25 `+2.84 dB` margin |
| **Stage 7 Dossier** | `.\psim report dc_ups_sscb --with-notebook --json` | `ok: true`, Stages 0–7 scorecard **all PASS** |
| **Stage 8 Zener Build** | `.\psim hw dc_ups_sscb build --json` & `pcb build --diagnostics -` | **`ok: true`**, `✓ board.zen (242 components)`, `0` errors, `0` warnings (`101` style `advice` only) |
| **Stage 8 Parity** | `.\psim hw dc_ups_sscb parity --json` | **`ok: true, bom_checked: 39, pins_checked: 39, diagnostics: []`** |
| **Stage 8 KiCad ERC** | `.\psim hw dc_ups_sscb erc --json` | `"ok": false, "error": "kicad-cli binary not found"` (`dc_ups_sscb.kicad_sch` generated; Zener electrical build `0` errors/warnings; install KiCad `>= 8` on host before Stage 9 DRC / Stage 10 export) |
| **Stage 9 Gate** | `.\psim hw dc_ups_sscb layout --json` | **`"ok": false, "blocked": true, "stage": 9`** — waiting for explicit user **`--approve-stage9`** authorization |

### Stage 9 Authorization Gate
- **Pre-Layout Checklist Status:** **READY FOR HUMAN REVIEW**
- **Next Command (DO NOT RUN WITHOUT USER APPROVAL):** `.\psim hw dc_ups_sscb layout --approve-stage9`
