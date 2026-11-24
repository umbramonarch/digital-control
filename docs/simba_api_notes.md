# SIMBA Python API (aesim.simba 2026.11.12) — discovery notes

Discovered offline (no license) via the bundled stub `__init__.pyi`
(`<venv>/lib/python3.12/site-packages/aesim/simba/__init__.pyi`) and live
introspection. The stub lists every device name as a `Literal` on
`Circuit.AddDevice` overloads and per-device classes (`_Resistor`, `_CCode`, ...)
with real pin names and settable parameters — it is the authoritative reference.

## License behaviour (important for offline work)

- `aesim.simba.License.IsLicenseValid(updateStoredLicense: bool) -> bool`
- `License.GetLicenseStatusString()`, `License.Activate(deployment_key)`
- `Design()`, `Device.CreateDeviceFromName(name)`, `circuit.Devices.Add(dev)`,
  `AddConnection`, property assignment, `Circuit.SaveAsSvg(path)` all work
  WITHOUT a license.
- `Circuit.AddDevice(name, x, y)` is race-prone offline: an async license
  check resolves ~1 s after first use; while it is resolving AddDevice returns
  `None` even for valid names. It usually works again afterwards, but the
  deterministic path that always works is:
  `dev = simba.Device.CreateDeviceFromName("Resistor");
   circuit.Devices.Add(dev); dev.UnrotatedLeft = x; dev.UnrotatedTop = y`
- `ProjectRepository()` / `JsonProjectRepository(path)` ctor and any job run
  throw `System.Exception: Invalid License (InvalidLicence)` when unlicensed.
- Deployment key is read from env `SIMBA_DEPLOYMENT_KEY` at import time — set it
  BEFORE `import aesim.simba` (see `common/simba_env.py`).

## Core objects

- `simba.Design()` -> `d.Circuit`, `d.TransientAnalysis`, `d.Name/SetName`
- `Circuit.Devices` (ObservableCollection: `.Add`), `.Connectors`,
  `AddConnection(pinA, pinB) -> Connector|None`,
  `GetDeviceByName(name)`, `GetDevicesByLibraryItemName(name)`,
  `GetConnectorsConnectedTo(dev)`, `SaveAsSvg(path)`
- Multi-pin nets: repeated pin-to-pin `AddConnection` calls merge into the same
  net (3 wire calls -> 2 Connector objects when one pin is shared).
  `AddConnection(pin, x, y)` coordinate overload returned `None` — avoid it.
- `Device`: `SetName(s)`/`GetName()` (devices created via factory have EMPTY
  names — always SetName explicitly, names drive signal naming),
  `UnrotatedLeft/UnrotatedTop` (absolute position), `Move(dx,dy)`,
  `RotationAngle`, `Pins` (DevicePin: `.Name`, `.Position` w/ `.X/.Y`),
  `Scopes` (`s.Name`, `s.Enabled = True`), `GetNamedParameters()`,
  `Serialize()`, `CreateDeviceFromName(name)` (static).
- Parameters: `dev.Param = "value"` (string or number both accepted).
- `TransientSolver` (`d.TransientAnalysis`): `TimeStep` (fixed step, or MIN step
  for predictive), `EndTime`, `FixedTimeStep` (bool), `StopAtSteadyState`,
  `BaseFrequency`, `CompressScopes`, `NumberOfPointsToSimulate`,
  `NewJob() -> TransientAnalysisJob`.
- `TransientAnalysisJob`: `Run() -> Status`, `TimePoints`, `Signals`
  (enumerable — use it to resolve signal names), `GetSignalByName(name)`.
- `Signal`: `TimePoints`, `DataPoints`, `Name`, `Unit`, `SamplingTime`.
- `JsonProjectRepository(path)`: `AddDesign(design)`, `Save()`, `GetDesigns()`,
  `GetDesignByName(name)`. .jsimba = JSON; note "excluding C code and
  sub-circuit data" per docstring — verify C Code survives the reload.

## Device library (196 names; grep the .pyi for `Literal\[` to enumerate)

Used / verified at runtime (pin names are real, probed):

| Library name | Pins | Parameters |
|---|---|---|
| DC Voltage Source | P, N | Voltage |
| Resistor | P, N | Value |
| Inductor | P, N | Value, Iinit |
| Capacitor | P, N | Value, Vinit (no ESR/ESL — use series R/L) |
| Ideal MOSFET | P, N, In | Ron |
| Ideal MOSFET with Diode | Drain, Source, Gate | Ron, Rdon, Vdf |
| Ideal Diode | Anode, Cathode | Rd, Vf |
| Controlled Switch | P, N, In | (ideal, Ron=0) |
| Controlled Switch with Threshold | P, N, In | OnValue, OffValue, Ron |
| Voltage Controlled Switch | P, N, CP, CN | On/OffResistance, Vt, Vh |
| Current Probe | P, N, Out | Gain (iL -> control signal) |
| Current Meter | P, N | (scope only, no Out pin) |
| Voltage Probe | P, Out | Gain (V -> control signal) |
| Voltage Meter | P | (scope only) |
| C Code | inputs[0..n-1], outputs[0..m-1] | NumberOfInputs, NumberOfOutputs, SamplingTime, Code, OptionalAdditionalIncludeDirectory |
| Controlled PWM Generator | Frequency, DutyCycle, PhaseShift (input pins!), Out | RiseTime, FallTime, MinimalFrequency |
| Triangular Wave | Out | Amplitude, Frequency, DutyCycle, Offset, PhaseShift |
| Sawtooth Wave | Out | similar |
| Square Wave | Out | similar |
| Comparator | In1, In2, Out | (none; boolean compare) |
| Comparator (Hysteresis) | In1, In2, Out | thresholds |
| Compare To Constant | In, Out | Operator (int enum), Threshold |
| Relational Operator | In1, In2, Out | Operator (int enum 0-5), SamplingTime |
| Dead time | In, Out | RisingEdgeDelay, FallingEdgeDelay |
| Not | In, Out | — |
| Step | Out | InitialValue, FinalValue, StepTime |
| Voltage Step Source | P, N | InitialValue, FinalValue, StepTime |
| Piecewise Linear Voltage Source | P, N | table |
| Constant | Out | Value |
| Sum | inputs[0..n-1], Out | NumberOfInputs, Gains |
| Gain | In, Out | Value |
| Zero Order Hold | In, Out | SamplingTime |
| Memory | In, Out | InitialValue (unit delay) |
| Delay | In, Out | DelayLength |
| Digital Integrator | In, Out | InitialValue, Lower, Upper, WrappedMode |
| Discrete Transfer Function | In, Out | num/den |
| Discrete PID | In, Out | gains |
| Limiter / Range Limiter | In, Out | LowLimit, HighLimit |
| Control Scope | In | (records a control signal) |
| Ground | G | — |
| Signal Selector | — | pick one of vector pins |

`SamplingTime` appears on most control blocks; leave `nan` for continuous.

## C Code block contract (from the default `Code` template)

Must define, keeping the boilerplate:

```c
#include "simba_library.h"
#include <stdlib.h>
typedef struct { /* persistent state vars */ } model_data;
model_data data;
void initialize();                                        // once at start
void calculate_outputs(double* outputs, double* inputs,   // each sampling step
                       double time, double time_step);
void terminate();                                         // once at end
double next_discontinuity_event(double t, double ts);     // predictive solver only
void* snapshot(snapshot_mode mode, void* ptr);            // DO NOT MODIFY —
                                                          // snapshots `data`
```

- Keep ALL persistent state in `model_data data` so snapshot/time-travel works.
- `SamplingTime` on the block = call period (set e.g. "10e-6"); with predictive
  solver keep `next_discontinuity_event` returning `SIMBA_EVENT_TIME_UNDEFINED`.
- Pins auto-generate from NumberOfInputs/Outputs as `inputs[i]` / `outputs[i]`.
- Config works fully OFFLINE (set Code/SamplingTime/pins w/o license); actual
  C compilation happens at job start — unverified until licensed run.

## Misc

- `DevicePin.Position` is absolute design coords after placement
  (e.g. Resistor at (100,200): P@(100,201), N@(106,201)); useful for wiring
  and readable layout. MOSFET-with-diode: Drain(2,0) Source(2,6) Gate(0,3).
- `Circuit.SaveAsSvg(path)` renders the schematic offline — good for checking
  layout before opening in SIMBA Desktop.
- Scope signal names in results look like "<DevName> - <ScopeName>"
  (e.g. "R1 - Instantaneous Voltage" in examples); enumerate `job.Signals`
  rather than hard-coding.

## Runtime findings (licensed runs, Windows venv, Nov 2026)

- **Signal time vectors**: device/scope signals carry their own TimePoints (variable-rate, can be
  ~3.6M pts/20ms for ripple-heavy signals like 'V1 - Current'). C Code *output* signals
  (CS_duty/state/iref) have TimePoints EMPTY + SamplingTime/FirstSampleTime = None --
  reconstruct time as t = idx * (block SamplingTime); they hold exactly EndTime/Ts points.
  job.TimePoints is always empty -- there is no shared time base.
- **Decimation**: np.asarray(sig.DataPoints) deep-copies the whole .NET sequence; stride-sample
  via seq[i] indexing for >~1M-pt signals or memory blows up at long EndTime.
- **Controlled PWM Generator at duty=1.0**: special-cased to true continuous ON (verified:
  out=1.0 const). duty>=2 also constant-ON; no D_MAX+epsilon gate hack needed. At 0<d<1 it PWMs.
- **Startup false-trip fix**: with all caps at Vinit=24 but L1.Iinit=0, the 20 A load step at t=0
  forces a real iL ramp that overshoots to ~37 A in the lightly-damped model -> false OCP trip.
  Fix: L1.Iinit = 20 (steady-state pass-through current). Then iL max 20.6 A, state stays 0.
- **Solver stiffness warning**: epsilon parasitics of 1e-9 ohm / 1e-12 H make the ideal model
  extremely stiff (~30 s per 8 ms = >1 h/scenario). 1e-4..1e-9 epsilons are ~20x faster with
  identical results (<0.01% of 1.18 ohm load). See IDEAL_OVERLAY in build_current_limit_buck.py.
- **Runtime**: nonideal 560 ms/scenario ~12-41 s; ideal ~6-130 s (B/C slower, long switching
  phases). Two run_scenarios processes can run in parallel on the trial license.
- **np.float64 leaks into phase_durations_ms CSV cells** (cosmetic).

## ThermalData persistence (fixed 2026-05)
- repo.AddThermalData(td) dedups by td.Name. If each design gets its own
  ThermalData object with the same name, only the FIRST is persisted and
  every other design loses dev.ThermalData (and the thermal scope entries)
  on reload. Fix: share ONE ThermalData object across all designs.
- Reloading a device whose ThermalData was dropped: qd.ThermalData = td
  restores the semiconductor_losses_source pin, but the thermal scope
  selections were lost at load time -> re-enable qd.Scopes manually.
- run_scenarios.py now builds designs in memory (single source of truth);
  --from-jsimba keeps the old load path incl. C-code re-injection + this
  thermal re-attach repair.
- Thermal results: heatsink C=50 J/K with R_HA=1.5 K/W gives tau~75 s, so
  Tj stays ~ambient (60 C) within a 560 ms sim - losses average into the
  heatsink mass. Q1 avg loss over the fault event: 9.4 W (A_40A),
  14.9 W (B_80A), 9.0 W (C_short); Q2 << Q1 (sync FET rarely conducts:
  pass-through is Q1-only, limiting phases are short).

## Thermal wiring gotchas (fixed 2026-05, stage B)
- Thermal Connector Labels join by DEVICE NAME (SetName) - no wire needed
  between same-named labels, but each label needs a wire to its device pin.
- COINCIDENT thermal pins do NOT merge (unlike schematic intuition) - a wire
  or same-named labels are required.
- Auto-routed thermal wires pass THROUGH pins on their path and merge them:
  a vertical drop from Q1.semiconductor_losses_source (52,9) merged Q2's pin
  at (52,17), shorting both case nets (both R_CH in parallel = 0.15 K/W,
  Tj-Check ratio ~0.7). Fix: TH_CASE_<Q> label nets, horizontal-only hops.
- Thermal device "Temperature" scope = drop across the device (like voltage);
  "Heat Flow" = through it (like current). C_heatsink - Temperature = the
  heatsink node temp above thermal ground (absolute degC when Tamb=60 source).
- Thermal Capacitor.Vinit initializes the node temp; default 0 -> junction
  initial temp discharges into a cold network. Always Vinit = T_AMB.
- "Junction Temperature" = true junction: Tj = T_case + P*R_JC verified to
  4 decimals (Tj - T_hs = P*(R_JC+R_CH), ratio 1.00 in all scenarios).
- Losses: switching dominates during current limiting (E~V*I with switch-node
  ringing making V > Vin); Q1 >> Q2 losses (Q2 rarely conducts, only during
  freewheel/blanking).
