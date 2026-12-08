# BCP AI Studio

Local-first photo post-production for **Balloon Connect Photography**: import, AI culling, editing,
retouching, albums, client proofing and delivery. Everything runs on your Windows PC. There's no cloud AI
and no per-photo cost, and the app never changes your original files.

**Current build:** Stage 1 · Projects and import (v0.1.0)

## Run it on Windows

1. Install **Python 3.12** from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"** during setup.
2. Optional: install the **Inter** font (https://rsms.me/inter/) so the app matches the Figma design. Without it, the app uses Segoe UI.
3. Unzip this folder anywhere, for example `D:\Dev\bcp-ai-studio`.
4. Double-click **`run.bat`**.
   - The first run takes 1–2 minutes to set up its Python environment.
   - Later runs open the app straight away.

On first launch, the app asks for your name, studio name and projects folder.

## What's built so far

| Area | Stage | Status |
| --- | --- | --- |
| App shell, Figma theme, first launch, Settings | 0 | Done |
| SQLite catalog (`%LOCALAPPDATA%\BCPAIStudio\catalog.db`) | 1 | Done |
| New Project: client, shoot type, date, location, notes; creates `<date> <name>\Originals` | 1 | Done |
| Projects list with covers, search and status | 1 | Done |
| Import from memory card (auto-detected) or any folder | 1 | Done |
| Copy is checked by size; a cut-off copy never looks like a real photo | 1 | Done |
| Backup copy to a second drive during import | 1 | Done |
| Duplicate skipping (re-importing a card adds only new shots) | 1 | Done |
| Rename options: camera names, date + name, project + number | 1 | Done |
| EXIF: capture time, camera, lens, ISO, shutter, aperture, focal length | 1 | Done |
| Background thumbnails (RAW uses the embedded preview) | 1 | Done |
| Project page with thumbnail grid | 1 | Done (full library views in Stage 2) |
| Dashboard with real project and photo counts | 1 | Done |
| AI Culling, Editing, Profiles, Retouching, Album, Galleries, Delivery | 2–10 | Placeholders |

The app never deletes or changes anything on the memory card or in your project folders.

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| Ctrl+1 … Ctrl+9 | Jump to a sidebar screen |
| Ctrl+K | Search |
| Ctrl+, | Settings |
| Ctrl+N | New project |
| Ctrl+Shift+I | Import into the open project |
| [ | Collapse or expand the sidebar |

## Stage 1 checks (please test)

- [ ] Create a project; its folder appears in your projects folder
- [ ] Import a real **RAW** card (NEF from the Z5) and check thumbnails and capture times
- [ ] Re-import the same card: everything shows as "already in this project"
- [ ] Import with a backup folder on a second drive; files appear in both places
- [ ] Import 2,000+ photos and check the app stays responsive while thumbnails build

## For development

```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-dev.txt
set PYTHONPATH=src
python -m pytest           # 32 tests
python tools\screenshots.py screenshots D:\SomeCard  # renders every screen, with a demo import
```

Code layout:

```
src/bcp_studio/
  app.py              entry point, crash dialog
  core/               settings, paths, logging, catalog (db.py), import, EXIF, thumbnails - no UI
  ui/theme/           Figma tokens -> Qt stylesheet
  ui/widgets/         top bar, sidebar, cards, toast
  ui/pages/           one file per screen
  ui/navigation.py    sidebar list + which stage builds each screen
```

## Next: Stage 2 · Library and viewer

Grid and compact views, loupe, compare and fullscreen, filmstrip, keyboard rating (P, X, 1–5), colour labels,
filters and the metadata panel.
