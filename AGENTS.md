# Buck-OCP SIMBA Verification Contract

## 1. Architecture
Strict high-to-low dependency layers (never import upward or across sibling plugins):
- `projects/<name>/`: Single source of truth in Starlark (`spec.star`, `suites.star`), locked JSON (`lock/spec.lock.json`), and portable C99 Direct-SIL firmware (`firmware/`).
- `catalog/`: Composable 4-slot circuit plugins (`plants/`, `afe/`, `controllers/`, `stimuli/`), `devices.star`, and `composer.py` (`compile_scenario`). Sibling plugins never import one another.
- `powersim/engine/`: `simba_runner.py` (deterministic builder, content-addressed `.npz` cache, `.jsimba`/`.svg` export), `fast_sil.py` (MinGW C-SIL verification), `metrics.py`, `runner.py`, `optimizer.py`.
- `powersim/ir/`: Net-centric IR (`CircuitBuilder`, `PowerBus`, `SenseBus`, `GateBus`, `CircuitBlueprint`) and ERC `inspector.py`.
- `powersim/schema/`: Strict Pydantic v2 `models.py` (Option A) and `starlark-pyo3` `loader.py` (Option B).
- `powersim/cli.py` & `powersim/lint.py`: Top-level CLI and mechanical preflight gates.

## 2. Commands
Run all commands from repo root in PowerShell using `.venv\Scripts\python.exe`:
- `.venv\Scripts\python.exe -m powersim check [--json] [--fix-lock]` — run all 7 mechanical gates, Starlark schema/lockfile validation, and IR ERC checks.
- `.venv\Scripts\python.exe -m powersim inspect [project] [--suite smoke] [--scenario <id>] [--json]` — compile scenario and print IR netlist/ERC summary.
- `.venv\Scripts\python.exe -m powersim verify-sil [project] [--json]` — compile `firmware/ocp_control.c` with `-Wall -Wextra -Werror` and run fast C-SIL verification.
- `.venv\Scripts\python.exe -m powersim run [project] --suite <suite> [--scenario <id>] [--no-cache] [--export-jsimba]` — run SIMBA simulation suite.
- `.venv\Scripts\python.exe -m powersim optimize [project] --suite <suite> [--no-cache]` — run parametric optimization sweep.
- `.venv\Scripts\python.exe -m powersim export [project] --suite <suite> [--scenario <id>] [--out <dir>]` — export `design.jsimba` and `schematic.svg` for SIMBA Desktop.

## 3. Environment & SIMBA Gotchas
- **Windows license & shell**: Only `.venv\Scripts\python.exe` is licensed for `aesim.simba`. Run all jobs via PowerShell from repo root. Never commit `.env` or keys.
- **Sandbox bypass scope**: Only MinGW GCC (`%LOCALAPPDATA%\AESIM_SIMBA\GCC_64_Compiler\...`) and SIMBA `C Code` compilation need host sandbox bypass if blocked; keep Python/schema/check work sandboxed.
- **Memory cap (16 GB RAM)**: Cap parallel workers at `<= 3` for short jobs and `<= 2` for long jobs.
- **Plant & control rules**: Nonsynchronous buck only (one high-side switch + freewheeling diode; no half-bridge or dead-time). Default 100 kHz switching, 20 kHz control update.
- **SIMBA C Code block**: Assign `NumberOfInputs` and `NumberOfOutputs` before reading `device.Pins`, and set `Code` via `device.GetNamedParameters()["Code"].UserValue` (never `setattr`, which mangles quotes and newlines).
- **SIMBA signal timebases**: Never assume a shared job timebase; use returned solver timepoints when present, and configured sampling intervals (never endpoint-stretched grids) for uniformly sampled control signals.
- **Strict mechanical rules**: Zero `#` / `//` / `/*` comments, zero docstrings, zero unit tests (`tests/`), and zero domain magic float literals outside `{0.0, 0.5, 1.0, 2.0, -1.0}` in `powersim/` and `catalog/`. All constants live in `projects/<name>/spec.star`.
