"""App settings stored as JSON. Unknown keys are kept, missing keys fall back to defaults,
and a broken file is backed up instead of crashing the app."""
from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from bcp_studio.core import paths

log = logging.getLogger("bcp.settings")


@dataclass
class Settings:
    first_run_done: bool = False
    photographer_name: str = ""
    studio_name: str = "Balloon Connect Photography"
    projects_dir: str = field(default_factory=lambda: str(paths.default_projects_dir()))
    backup_dir: str = ""
    sidebar_collapsed: bool = False
    last_page: str = "dashboard"
    window_geometry: str = ""
    extra: dict = field(default_factory=dict)

    # --- persistence -------------------------------------------------
    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or paths.settings_file()
        if not path.exists():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("settings root is not an object")
        except (OSError, ValueError) as e:
            backup = path.with_suffix(".broken.json")
            log.warning("Settings file unreadable (%s); backing up to %s and using defaults", e, backup)
            try:
                path.replace(backup)
            except OSError:
                pass
            return cls()
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in raw.items() if k in known and k != "extra"}
        extra = dict(raw.get("extra", {}))
        extra.update({k: v for k, v in raw.items() if k not in known})
        s = cls(**kwargs)
        s.extra = extra
        return s

    def save(self, path: Path | None = None) -> None:
        path = path or paths.settings_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(asdict(self), indent=2, ensure_ascii=False)
        # atomic write: a power cut mid-save never leaves a half file
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".settings-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, path)

    @property
    def first_name(self) -> str:
        return self.photographer_name.strip().split(" ")[0] if self.photographer_name.strip() else ""

    @property
    def initials(self) -> str:
        parts = [p for p in self.photographer_name.split() if p]
        if not parts:
            return "B"
        return (parts[0][0] + (parts[1][0] if len(parts) > 1 else "")).upper()
