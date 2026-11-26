# SIMBA redesign operating contract

- Windows venv: `.venv\Scripts\python.exe` from `requirements.txt`. All SIMBA jobs must run through the powershell shell flavor from the repository root.
- License: only the Windows venv is licensed. Never commit `.env` or deployment keys.
- Solver: all circuit simulation uses `aesim.simba`. Do not create a Python circuit solver. Python is the orchestration, construction, analysis, and experiment layer.
- Plant: nonsynchronous buck only — one controlled high-side switch and one freewheeling diode. Do not use a synchronous half-bridge, complementary gate logic, or dead-time logic.
- Control progression: MIL first using native SIMBA blocks and no C Code block. SIL may be introduced only after the MIL model is validated end-to-end.
- Required rates: 100 kHz switching, 20 kHz controller sampling/update unless a validated specification artifact explicitly says otherwise.
- Source of truth: TOML specifications, Python framework code, end-to-end simulation artifacts, and git history. Legacy implementation details are available in git history before the redesign cleanup and must not be restored as production code.
- Production implementation rules: no comments, no implementation docstrings, no unit-test tree, no stale prose documentation, no hardcoded product/domain/tuning/acceptance values in implementation logic.
- Verification: schema/build preflight may gate execution, but a stage passes only through actual end-to-end SIMBA solver runs and machine-readable checks.
- Artifacts: `artifacts/` and `scratch/` are gitignored experiment output. Promote only deliberately reviewed reference artifacts.
- SIMBA construction: use deterministic `Device.CreateDeviceFromName`, `circuit.Devices.Add`, explicit `dev.Circuit`, explicit names, validated pin-to-pin connections, and connector labels where direct routing is fragile.
- SIMBA signals: do not assume a shared job timebase. Solver signals use returned solver timepoints when present; uniformly sampled control signals must use their configured sampling interval, never an endpoint-stretched grid.
- Machine memory is 16 GB. Use at most 3 parallel workers for short jobs and 2 for long jobs.
- Thermal analysis is deprioritized and disabled by default.
