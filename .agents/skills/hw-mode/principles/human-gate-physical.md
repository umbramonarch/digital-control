# Iron Law: Hard Human Approval Gate Before Stage 9 & Stage 10

Physical PCB layout (`Stage 9`) and fabrication Gerber/BOM/CPL release (`Stage 10`) have irreversible cost and manufacturing consequences.

- **Always Enforce Hard Stops**:
  - `.\psim hw <project> layout` and `psim_hw_layout` MUST block (`blocked=True`) unless explicitly authorized via `--approve-stage9` / `approve_stage9=True`.
  - `.\psim hw <project> export-fab` and `psim_hw_export_fab` MUST block (`blocked=True`) unless explicitly authorized via `--approve-stage10` / `approve_stage10=True`.
- **Agent Conduct**:
  - Complete Stages 0–8 headlessly (including `report`, `hw parity`, `hw build`, `hw erc`, `hw drc`).
  - Present evidence to the user and **stop to ask for explicit human approval** before touching Stage 9 or Stage 10 approval flags.
