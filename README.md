# BCP AI Studio

Local-first photo post-production for **Balloon Connect Photography**: import, AI culling, editing,
retouching, albums, client proofing and delivery. Everything runs on your Windows PC. There's no cloud AI
and no per-photo cost, and the app never changes your original files.

**Current build:** Stage 2 · Library and viewer (v0.2.0)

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
| Project page with thumbnail grid | 1 | Done |
| Grid with stars, pick/reject flags and colour labels; size slider | 2 | Done |
| Loupe: sharp 2560 px preview, click or Z for 100%, drag to pan, filmstrip | 2 | Done |
| Compare: reference vs candidate side by side, zoom stays in sync | 2 | Done |
| Fullscreen (F), black background, culling keys still work | 2 | Done |
| Keyboard culling with auto-advance; marks apply to every selected photo | 2 | Done |
| Undo and redo for every mark (Ctrl+Z, Ctrl+Shift+Z) | 2 | Done |
| Filters: flag, minimum rating, colour label, RAW/JPG, text; sort by time, name or rating | 2 | Done |
| Info panel: clickable stars, flags and labels; camera, lens, exposure, size | 2 | Done |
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

**In a project (library):**

| Keys | Action |
| --- | --- |
| G · E (or Enter) · C · F | Grid · Loupe · Compare · Fullscreen |
| ← → | Previous / next photo (in Compare: next candidate) |
| P · X · U | Pick · Reject · Remove flag (pressing P or X again also clears it) |
| 0 – 5 | Star rating |
| 6 · 7 · 8 · 9 | Red · Yellow · Green · Blue label |
| Z or click | Fit / 100% zoom (drag to pan) |
| I | Show or hide the info panel |
| Esc | Back to grid, or leave fullscreen |
| Ctrl+Z · Ctrl+Shift+Z | Undo · Redo |

In Loupe and Fullscreen, P, X and 1–5 jump to the next photo automatically, so you can cull a whole shoot with one hand.
| [ | Collapse or expand the sidebar |

## Stage 2 checks (please test)

- [ ] Cull a real shoot in Loupe with P / X / 1–5: does auto-advance feel right?
- [ ] Zoom to 100% on a Z5 **RAW** file and check that focus is easy to judge
- [ ] Compare two near-identical frames with the arrows; zoom should stay in sync
- [ ] Fullscreen on your second monitor, if you use one
- [ ] Scroll a 2,000+ photo grid: is it smooth?
- [ ] Still open from Stage 1: import a real NEF card

## For development

```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-dev.txt
set PYTHONPATH=src
python -m pytest           # 41 tests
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

## Next: Stage 3 · AI culling (MVP core)

Blur and focus score, exposure score, closed eyes and smiles per face, duplicate and burst grouping with a
best-photo pick, a background AI queue, and the culling review screens. Everything runs on your PC.
