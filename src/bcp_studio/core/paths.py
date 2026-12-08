"""Where the app keeps its own files. Photos never live here - only settings, logs and caches."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from bcp_studio import APP_ID

_override: Path | None = None


def set_data_dir(path: Path | None) -> None:
    """Point the app at another data folder (used by tests)."""
    global _override
    _override = Path(path) if path else None


def data_dir() -> Path:
    if _override is not None:
        base = _override
    elif env := os.environ.get("BCP_STUDIO_HOME"):
        base = Path(env)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / APP_ID
    else:
        base = Path.home() / ".local" / "share" / APP_ID
    base.mkdir(parents=True, exist_ok=True)
    return base


def logs_dir() -> Path:
    d = data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def cache_dir() -> Path:
    d = data_dir() / "cache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def settings_file() -> Path:
    return data_dir() / "settings.json"


def default_projects_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("USERPROFILE", Path.home())) / "Pictures" / "BCP Projects"
    return Path.home() / "Pictures" / "BCP Projects"
