"""Find memory cards: removable drives that hold a DCIM folder (the standard camera folder)."""
from __future__ import annotations

import string
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Card:
    root: Path
    label: str

    @property
    def dcim(self) -> Path:
        return self.root / "DCIM"


def _windows_cards() -> list[Card]:
    import ctypes

    k32 = ctypes.windll.kernel32
    DRIVE_REMOVABLE = 2
    mask = k32.GetLogicalDrives()
    cards = []
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << i):
            continue
        root = f"{letter}:\\"
        if k32.GetDriveTypeW(root) != DRIVE_REMOVABLE:
            continue
        p = Path(root)
        try:
            if not (p / "DCIM").is_dir():
                continue
        except OSError:  # card reader with no card
            continue
        name = ctypes.create_unicode_buffer(261)
        k32.GetVolumeInformationW(root, name, 261, None, None, None, None, 0)
        cards.append(Card(p, f"{name.value or 'Memory card'} ({letter}:)"))
    return cards


def _posix_cards() -> list[Card]:
    cards = []
    for base in (Path("/media"), Path("/run/media"), Path("/Volumes")):
        if not base.is_dir():
            continue
        for p in list(base.glob("*")) + list(base.glob("*/*")):
            try:
                if (p / "DCIM").is_dir():
                    cards.append(Card(p, p.name))
            except OSError:
                continue
    return cards


def find_cards() -> list[Card]:
    try:
        return _windows_cards() if sys.platform == "win32" else _posix_cards()
    except Exception:
        return []
