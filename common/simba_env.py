"""Load the project .env (SIMBA_DEPLOYMENT_KEY etc.) into os.environ.

Must be called BEFORE import aesim.simba — the deployment key is read
at import/first-use time. Never prints or logs the key value.
"""

import os
from pathlib import Path

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def load_simba_env(env_path=None):
    """Parse KEY=VALUE lines from the project-root .env and set any keys that
    are not already present in os.environ. Comments (#) and blank lines are
    ignored; optional export  prefix and surrounding quotes are stripped.

    Returns True if SIMBA_DEPLOYMENT_KEY is set afterwards, else False.
    """
    path = env_path or _ENV_PATH
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[len("export "):].lstrip()
                if "=" not in line:
                    continue
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except FileNotFoundError:
        pass
    return bool(os.environ.get("SIMBA_DEPLOYMENT_KEY"))
