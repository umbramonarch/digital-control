# Digital-Control & Headless Power Hardware Monorepo Contract

## 1. Architecture
Strict high-to-low dependency layers (never import upward or across sibling plugins):
- `projects/<name>/`: Project truth in Starlark (`spec.star`, `suites.star`), `lock/spec.lock.json`, portable C99 firmware (`firmware/`), optional Zener/KiCad (`hardware/`), and `reports/`.
- `catalog/`: Composable registry-dispatched plugins (`schemas/`, `plants/`, `afe/`, `controllers/`, `stimuli/`, `calculators/`, `ics/`, `sil_verifiers/`, `analyzers/`, `parity/`), `devices.star`, `common.py`, `registry.py`, and `composer.py`. Sibling plugin slots never import one another.
- `datasheets/<part>/`, `models/`, `libs/zener/`: Verified vendor datasheets (`manifest.json` + SHA-256), physical component model cards, and shared Zener blocks.
- `packages/powersim/powersim/`: Topology-agnostic core (`plugins/`, `schema/`, `ir/`, `backends/`, `sil/`, `engine/`, `datasheets/`, `hardware/`, `api.py`, `cli.py`, `lint.py`).

## 2. Commands
Tooling: **`uv` only, never `pip`**. Run via `.\psim <cmd>` (`uv run powersim <cmd>`):
- `.\psim projects [--json]` — list available projects.
- `.\psim check [--json] [--fix-lock]` — run all mechanical gates, layer DAG, datasheet integrity, Starlark schemas/lockfiles, IR ERC, and hardware parity.
- `.\psim inspect <project> [--suite smoke] [--scenario <id>] [--json]` — compile scenario and print IR netlist/ERC summary.
- `.\psim verify-sil <project> [--json]` — compile project C99 firmware with `-Wall -Wextra -Werror` and run host C-SIL verification.
- `.\psim run <project> --suite <suite> [--scenario <id>] [--no-cache] [--export-jsimba]` — run SIMBA simulation suite.
- `.\psim optimize <project> --suite <suite> [--strategy grid|optuna] [--trials N] [--no-cache]` — parametric grid or Optuna TPE sweep.
- `.\psim export <project> --suite <suite> [--scenario <id>] [--out <dir>]` — export `design.jsimba`, `.jsimbalib`, and `schematic.svg`.
- `.\psim calculate <project> [--plugin <name>] [--out <path>] [--json]` — run datasheet-backed sizing calculator.
- `.\psim control <project> [--json]` — small-signal `python-control` Bode margins + Middlebrook input-filter criterion.
- `.\psim ac-sweep <project> [--mode analytical|simba|both] [--no-cache] [--json]` — SIMBA switching `ACSweep` vs analytical Bode overlay.
- `.\psim wca <project> [--mode analytical|simba|both] [--trials N] [--json]` — EVA corners, Latin-Hypercube Monte Carlo, Tornado sensitivity.
- `.\psim thermal <project> [--suite <id>] [--json]` — Foster RC transient $T_j(t)$, derating, cold-ESR ripple, conducted-EMI FFT.
- `.\psim report <project> [--with-notebook] [--json]` — self-contained offline Stages 0–7 HTML dossier (+ Markdown + optional `.ipynb`).
- `.\psim datasheet {list|info|validate|pins|specs|equations|search|ingest} ...` — inspect, query, and ingest PDFs under `datasheets/<part>/`.
- `.\psim hw <project> {status|inspect|parity|build|erc|drc|layout|export-fab}` — headless `pcb`/`kicad-cli` toolchain (Steps 9–10 gated on explicit `--approve-stage9`/`--approve-stage10`).
- `uv run powersim-mcp` — local MCP server exposing `powersim.api` tools + SEP-2640 skills from `.agents/skills/`.

## 3. Environment & SIMBA Gotchas
- **Python & `uv`**: Always use `uv` (`pyproject.toml` + `uv.lock` + `.python-version`), never `pip`. Never commit `.env` or license keys.
- **Sandbox scope**: `.\psim check/inspect/calculate/datasheet` run sandboxed; SIMBA solver runs, MinGW GCC (`%LOCALAPPDATA%\AESIM_SIMBA\GCC_64_Compiler\`), `pcb`/`kicad-cli`, and PyPI `uv sync` require host sandbox bypass when blocked.
- **Memory cap (16 GB RAM)**: Cap parallel workers at `<= 3` for short jobs and `<= 2` for long jobs.
- **SIMBA C Code block**: Assign `NumberOfInputs` and `NumberOfOutputs` before reading `device.Pins`, and set `Code` via `device.GetNamedParameters()["Code"].UserValue`.
- **SIMBA signal timebases**: Use returned solver `TimePoints` when present, and configured sampling intervals for uniformly sampled control signals.
- **Strict mechanical rules**: Zero `#` / `//` / `/*` comments, zero docstrings, zero unit tests (`tests/`), and zero domain magic float literals outside `{0.0, 0.5, 1.0, 2.0, -1.0}` in `packages/powersim/` and `catalog/`.
