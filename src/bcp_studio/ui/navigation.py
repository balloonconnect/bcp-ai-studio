"""One list that defines every screen in the sidebar - order, section, icon and the build stage that delivers it."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NavEntry:
    key: str
    title: str
    icon: str
    section: str
    stage: int  # build stage that makes this screen real (0 = available now)
    summary: str = ""


NAV: list[NavEntry] = [
    NavEntry("dashboard", "Dashboard", "home", "WORKSPACE", 0),
    NavEntry("projects", "Projects", "folder", "WORKSPACE", 0,
             "Create a project per shoot, import from a memory card and keep a backup copy."),
    NavEntry("culling", "AI Culling", "sparkles", "AI WORKFLOW", 3,
             "Find blurry shots, closed eyes and duplicates, and pick the best of every burst."),
    NavEntry("editing", "AI Editing", "sliders", "AI WORKFLOW", 5,
             "Exposure, white balance, tone curve, HSL and colour grading with batch sync."),
    NavEntry("profiles", "AI Profiles", "user", "AI WORKFLOW", 6,
             "Teach the app the BCP editing style from past Lightroom edits."),
    NavEntry("retouching", "AI Retouching", "wand", "AI WORKFLOW", 7,
             "Heal, smooth skin, brighten eyes and remove distractions."),
    NavEntry("album", "Album Designer", "book", "OUTPUT", 8,
             "Auto-fill spreads from picks, design the cover and export for the print lab."),
    NavEntry("galleries", "Client Galleries", "users", "OUTPUT", 9,
             "Share a web gallery; clients favourite photos and the picks sync back here."),
    NavEntry("delivery", "Delivery", "send", "OUTPUT", 4,
             "Export presets, Lightroom XMP sidecars and final client downloads."),
]

SETTINGS = NavEntry("settings", "Settings", "settings", "", 0)

BY_KEY = {e.key: e for e in NAV + [SETTINGS]}
