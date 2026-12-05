# 4SBB Bidirectional LM51770 SIMBA & Zener PCB Contract

## 1. Architecture
Strict high-to-low dependency layers (never import upward or across sibling plugins):
- `projects/<name>/`: Single source of truth in Starlark (`spec.star`, `suites.star`), locked JSON (`lock/spec.lock.json`), and portable C99 Direct-SIL firmware (`firmware/sbb_control.h`, `firmware/sbb_control.c`).
- `hardware/`: Code-first Zener (`.zen`, `pcb.toml`) schematics and KiCad PCB layouts (`eda/`) driven from the same verified BOM/specs in `projects/<name>/` and `datasheets/<part>/`, built and DRC/ERC-verified headlessly before user review.
- `catalog/`: Composable registry-dispatched plugins (`plants/`, `afe/`, `controllers/`, `stimuli/`, `calculators/`, `ics/`), `devices.star`, `common.py`, `registry.py`, and `composer.py` (`compile_scenario`, `calculate_design`). Sibling plugin slots never import each other; only `catalog.registry` and `catalog.composer` wire across slots.
- `datasheets/<part>/`: Verified machine-readable vendor datasheet knowledge packages (`manifest.json`, `raw/`, `sections/`, `structured/`).
- `powersim/engine/`: `simba_runner.py` (deterministic builder, content-addressed `.npz` cache, `.jsimba`/`.svg` export), `fast_sil.py` (MinGW C99 C-SIL verification), `calculator_runner.py`, `metrics.py`, `runner.py`, `optimizer.py`.
- `powersim/ir/`: Net-centric IR (`CircuitBuilder`, `PowerBus`, `SenseBus`, `GateBus`, `SubsystemSpec`, `CircuitBlueprint`) and ERC `inspector.py`.
- `powersim/schema/`: Strict Pydantic v2 `models.py` (`extra="forbid"`, `frozen=True`) and `starlark-pyo3` `loader.py`.
- `powersim/datasheets/`: Read-only datasheet loader, integrity validator, and structured query/search API.
- `powersim/cli.py` & `powersim/lint.py`: Top-level CLI and strict mechanical preflight gates.

## 2. Commands
Tooling: **`uv` only, never `pip`**. Manage `.venv` and `uv.lock` with `uv sync` / `uv add`. Use the repo-root shortcut `.\psim <cmd>` (wrapper for `uv run powersim <cmd>`) from PowerShell:
- `.\psim check [--json] [--fix-lock]` — run all mechanical gates, datasheet checks, Starlark schema/lockfile validation, and IR ERC checks.
- `.\psim inspect [project] [--suite smoke] [--scenario <id>] [--json]` — compile scenario and print IR netlist/ERC summary.
- `.\psim verify-sil [project] [--json]` — compile `firmware/sbb_control.c` with `-Wall -Wextra -Werror` and run fast C-SIL checks.
- `.\psim run [project] --suite <suite> [--scenario <id>] [--no-cache] [--export-jsimba]` — run SIMBA simulation suite.
- `.\psim optimize [project] --suite <suite> [--no-cache]` — run parametric optimization sweep.
- `.\psim export [project] --suite <suite> [--scenario <id>] [--out <dir>]` — export `design.jsimba` and `schematic.svg` for SIMBA Desktop.
- `.\psim calculate [project] [--plugin <name>] [--out <path>] [--json]` — run datasheet-backed design calculator plugin.
- `.\psim datasheet {list|info|validate|pins|specs|equations|search} ...` — inspect and query `datasheets/<part>/`.
- Hardware (Zener + `pcb` CLI, headless): `pcb build <board.zen>`, `pcb layout --no-open <board.zen>`, plus `kicad-cli` headless DRC/ERC/Gerber/SVG/render verification.

## 3. Environment & SIMBA Gotchas
- **Python & `uv`**: Always use `uv` (`pyproject.toml` + `uv.lock` + `.python-version`), never `pip`. Never commit `.env` or license keys.
- **Sandbox scope**: `.\psim check/inspect/calculate/datasheet` run sandboxed; SIMBA solver runs (`run`/`optimize`/`export`, license check), MinGW GCC (`%LOCALAPPDATA%\AESIM_SIMBA\GCC_64_Compiler\`), `pcb`/`kicad-cli` installs, and cold-cache `uv sync` require host sandbox bypass when blocked.
- **Memory cap (16 GB RAM)**: Cap parallel workers at `<= 3` for short jobs and `<= 2` for long jobs.
- **Target system**: Bidirectional 4-switch buck-boost (4SBB) battery charger/discharger around TI LM51770 (DC Bus 18–30 V / 24 V nom / up to 20 A discharge; Battery 18–30 V / 24 V nom / 27.6 V float / 28.8 V max / 5 A CC charge). Locked simulation decisions `D-01`–`D-08` live in `reports/lm51770_simba_integration_brainstorm.md`.
- **Headless PCB workflow**: Build and verify schematics and PCBs end-to-end in code (Zener `.zen` + `pcb` CLI + headless KiCad DRC/ERC/layer renders) without manual GUI intervention until final review.
- **SIMBA C Code block**: Assign `NumberOfInputs` and `NumberOfOutputs` before reading `device.Pins`, and set `Code` via `device.GetNamedParameters()["Code"].UserValue` (never `setattr`, which mangles quotes and newlines).
- **SIMBA signal timebases**: Never assume a shared job timebase; use returned solver timepoints when present, and configured sampling intervals (never endpoint-stretched grids) for uniformly sampled control signals.
- **Strict mechanical rules**: Zero `#` / `//` / `/*` comments, zero docstrings, zero unit tests (`tests/`), and zero domain magic float literals outside `{0.0, 0.5, 1.0, 2.0, -1.0}` in `powersim/` and `catalog/`. All constants live in `projects/<name>/spec.star` or `catalog/devices.star`.
