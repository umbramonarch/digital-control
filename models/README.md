# SIMBA Physical Component Model Cards

Datasheet-backed physical model cards used across Stages 3 and 7.

## Modeling Policy
- **Known Parts (MOSFETs, Diodes, Inductors, Shunts)**: Map exclusively to SIMBA's built-in physical models (`Detailed MOSFET (Datasheet)`, `Diode with Reverse Recovery`, `Saturable Inductor`, `Resistor` + parasitic ESL/Coss). Never wrap discrete passive or semiconductor parts in custom C-Code blocks.
- **Custom / Missing Control ICs**: Modeled via SIMBA C-Code blocks (`catalog/ics/`) synchronized 1:1 with portable host C99 firmware verified by `.\psim verify-sil`.
