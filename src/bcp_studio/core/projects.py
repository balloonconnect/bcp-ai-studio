"""Project folders on disk: `<projects folder>/<date> <name>/Originals`. Names are made safe for Windows."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from bcp_studio.core.db import Catalog

SHOOT_TYPES = ["Wedding", "Engagement", "Reception", "Pre-wedding", "Maternity", "Baby", "Birthday",
               "Family", "Housewarming", "Corporate", "Event", "Other"]

_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def safe_name(text: str, max_len: int = 80) -> str:
    s = _BAD.sub("-", text).strip().strip(".")
    s = re.sub(r"\s+", " ", s)
    if s.upper() in _RESERVED:
        s = f"_{s}"
    return s[:max_len].rstrip(" .") or "Project"


def project_title(client: str, shoot_type: str) -> str:
    client = client.strip()
    return f"{client} - {shoot_type}" if client else shoot_type


def unique_folder(base: Path) -> Path:
    if not base.exists():
        return base
    i = 2
    while (p := base.with_name(f"{base.name} ({i})")).exists():
        i += 1
    return p


def create_project(catalog: Catalog, projects_root: str | Path, *, client: str, shoot_type: str,
                   shoot_date: str = "", location: str = "", notes: str = "", name: str = "") -> int:
    """Creates the folder tree and the catalog record. Returns the new project id."""
    shoot_date = shoot_date or date.today().isoformat()
    title = name.strip() or project_title(client, shoot_type)
    root = Path(projects_root)
    root.mkdir(parents=True, exist_ok=True)
    folder = unique_folder(root / safe_name(f"{shoot_date} {title}"))
    (folder / "Originals").mkdir(parents=True)
    (folder / "Exports").mkdir()
    return catalog.add_project(name=title, folder=str(folder), client=client.strip(), shoot_type=shoot_type,
                               shoot_date=shoot_date, location=location.strip(), notes=notes.strip())
