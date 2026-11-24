# SIMBA digital-control project
- Windows venv: `.venv\Scripts\python.exe` (Python 3.13, from requirements.txt). WSL venv: `~/venvs/simba` (python 3.12, aesim.simba, numpy, scipy, matplotlib, control, pandas, pypdf).
- Run scripts from WSL: `~/venvs/simba/bin/python <script>.py` in `/mnt/d/projects/digital-control/simba`.
- License: run `~/venvs/simba/bin/python activate_license.py` once (stores the deployment key). Never commit the key.
- Generated `.jsimba` files can be opened in SIMBA Desktop on Windows.
- Spec source: Phoenix Contact QUINT4-UPS/24DC/24DC/20 (battery features ignored).
