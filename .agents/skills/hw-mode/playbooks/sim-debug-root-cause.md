# Playbook: Root-Cause Simulation & Firmware Debugging

Use this playbook whenever `.\psim run`, `.\psim ac-sweep`, or `.\psim verify-sil` fails, diverges, oscillates, or shows subharmonic/quantization limit cycling.

## Diagnostic Triage Order (Do Not Guess)
1. **Isolate Power Stage from Control Loop (Open-Loop Check)**:
   - Run `.\psim run <project> --suite open_loop` (or inspect gate drives & inductor ramp at fixed duty).
   - If open-loop fails, inspect `PowerBus` wiring, switch polarity, port orientation, initial operating point (`Iinit`, `Vinit`), and SIMBA time step — do not tune controller gains to mask a plant bug.
2. **Isolate C99 Firmware from SIMBA Switching Plant**:
   - Run `.\psim verify-sil <project>`. Check `float32_vs_float64_parity` and state-machine boundary transitions offline first under MinGW GCC.
3. **Check Sampling & Delay Effects**:
   - Verify SIMBA C-Code `NumberOfInputs`/`NumberOfOutputs` order and sampling intervals.
   - Compare switching `ACSweep` vs analytical plant (`.\psim ac-sweep <project> --mode both`) to expose unmodeled PWM transport delay, RHPZ in boost mode, or sampling aliasing.
4. **Inspect Mode Handovers & Anti-Windup**:
   - Export `.\psim export <project> --suite <suite> --scenario <id>` to inspect the compiled `.jsimba` schematic structure or capture high-resolution signals (`include_stress_signals = True`).
5. **Fix Root Cause & Re-Verify Full Ladder**:
   - Never relax check bounds blindly. Fix the physics, compensation, slope compensation, or firmware saturation, regenerate `spec.lock.json`, and re-run both C-SIL and SIMBA checks.
