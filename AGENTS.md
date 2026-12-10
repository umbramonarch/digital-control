# Digital-Control Monorepo

## Stack
- **Language & Runtime:** Python 3.12 (`uv` only, never `pip`), Starlark specs (`starlark-pyo3`), C99 firmware (MinGW GCC), SIMBA (`aesim.simba`), Starlette + SSE, plain ES modules + Plotly + KaTeX (offline).

## Commands
- `uv sync` — install/sync environment from `pyproject.toml` and `uv.lock`.
- `.\lab check` — run all lint gates, Starlark schema validation, statechart model checker, and C-table freshness.
- `.\lab verify <project> [--sil]` — compile C99 firmware (`-Wall -Wextra -Werror`), check statechart conformance, and verify all requirements.
- `.\lab run <project> --feature <id> [--json]` — run a feature headlessly.
- `.\lab tune <project>` — tune digital PI across all operating corners and validate against SIMBA AC sweep.
- `.\lab export <project> --slide <id>` — export `.jsimba` and `schematic.svg`.
- `.\lab serve` — start the local web backend and presentation deck.

## Project Map
- `lab/cli/` — CLI entrypoint (`main.py`) and one file per subcommand (`check`, `verify`, `run`, `tune`, `export`, `serve`).
- `lab/features/` — Vertical feature slices (`contract.py`, `service.py`, `route.py`, `view.js`, `view.css`).
- `lab/plugins/` — Registry-dispatched domain plugins (`topology/`, `controller/`, `component/`, `stimulus/`, `analysis/`).
- `lab/core/` — Topology-agnostic primitives (`starlark/`, `schema/`, `registry/`, `statechart/`, `simba/`, `csil/`, `control/`, `signals/`, `jobs/`, `cache/`, `server/`, `lint/`).
- `apps/deck/` — Zero-build offline HTML presentation shell, theme tokens, and vendored assets (`plotly`, `katex`, `fonts`).
- `projects/<name>/` — Project truth in Starlark (`spec.star`, `statechart.star`, `components.star`, `scenarios.star`, `deck.star`) and modular C99 firmware (`firmware/<module>/*.{c,h}`).

## Architecture Rules
- **Strict downward DAG:** `cli -> features -> plugins -> core`. Sibling features never import each other; sibling plugins never import each other; `projects/` is data/firmware only and never imported by Python.
- **Stepdown order:** Within every module, define the public high-level entrypoint first and private helpers below it.
- **Registry by id:** Features and plugins are discovered via `lab.core.registry` and selected from Starlark by string id.
- **Statechart-first:** Model behavior in `statechart.star` -> prove invariants with `.\lab check` -> generate C tables -> implement -> prove C-SIL conformance.

## Working Agreements
- **Code is the sole truth:** No ADRs and no markdown docs outside `AGENTS.md` and `.agents/skills/`. Commit messages (`<area>: <what>` + `Why: <reason>`) and session transcripts carry design rationale.
- **Zero comments or docstrings:** No `#` comments or docstrings in `.py`, no `//` or `/*` in `.c`/`.h`/`.js`/`.css`, no `<!--` in `.html`, no `#` in `.star`.
- **No unit tests & no magic floats:** Never add `tests/`; verify via `.\lab check` and `.\lab verify`. Float literals in `lab/core/` and `lab/plugins/` are restricted to `{0.0, 0.5, 1.0, 2.0, -1.0}`.
- **Small sequential commits:** Complete, verify, and commit one step at a time.

## Environment & SIMBA Gotchas
- **Sandbox scope:** `.\lab check` runs sandboxed. SIMBA solver runs, MinGW GCC (`%LOCALAPPDATA%\AESIM_SIMBA\GCC_64_Compiler\`), network `uv sync`, and `git` writes need host sandbox bypass when blocked.
- **Memory cap:** Cap parallel workers at `<= 3` for short jobs and `<= 2` for SIMBA/long jobs.
- **SIMBA C Code block:** Assign `NumberOfInputs` and `NumberOfOutputs` before reading `device.Pins`, and set `Code` via `device.GetNamedParameters()["Code"].UserValue`.
- **SIMBA timebases:** Always read returned `TimePoints` from solver signals when present; use configured sample period for uniformly sampled control signals.

## Verification
- Every commit must pass `.\lab check`.
- Firmware, control, and simulation changes must pass `.\lab verify buck_ocp` before committing.
