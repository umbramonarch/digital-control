# SIMBA digital-control project
- Windows venv: `.venv\Scripts\python.exe` (Python 3.13, from requirements.txt). WSL venv: `~/venvs/simba` (python 3.12, aesim.simba, numpy, scipy, matplotlib, control, pandas, pypdf).
- Run scripts from WSL: `~/venvs/simba/bin/python <script>.py` in `/mnt/d/projects/digital-control/simba`.
- License: run `~/venvs/simba/bin/python activate_license.py` once (stores the deployment key). Never commit the key.
- Generated `.jsimba` files can be opened in SIMBA Desktop on Windows.
- Spec source: Phoenix Contact QUINT4-UPS/24DC/24DC/20 (battery features ignored).
- All simulation uses the SIMBA solver (aesim.simba); Python builds the designs, runs jobs and does analysis. No custom Python circuit solvers. python-control is only for loop-gain/design math.
- Python build scripts are the source of truth; `.jsimba` files are written at the end of a stage for SIMBA Desktop.
- Layout: production code at the top level (build_current_limit_buck.py, run_scenarios.py, optimize_controller.py, common/); probe/debug scripts in scratch/, logs in logs/ (both gitignored).
- Git: one commit per completed stage.
