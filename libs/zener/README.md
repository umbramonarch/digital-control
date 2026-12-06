# Shared Zener Hardware Building Blocks

Reusable Zener (`.zen` Starlark) sub-circuits for power electronics boards under `projects/*/hardware/`.

## Modules
- `kelvin_shunt.zen`: 4-terminal Kelvin current-sense shunt with optional differential RC low-pass filtering (`P1`, `P2`, `S1`, `S2`, `FILT_P`, `FILT_N`).
- `star_gnd_tie.zen`: Single-point star net-tie isolating quiet analog controller ground (`AGND`) from switching power ground (`PGND`).
