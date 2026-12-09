# BCP AI Studio

Local-first photo post-production for **Balloon Connect Photography**: import, AI culling, editing,
retouching, albums, client proofing and delivery. Everything runs on your Windows PC. There's no cloud AI
and no per-photo cost, and the app never changes your original files.

**Current build:** Stage 3 · AI culling (v0.3.0)

## Run it on Windows

1. Install **Python 3.12** from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"** during setup.
   Use 3.12, not 3.13: the face and eye checks (MediaPipe) only install on 3.12. On 3.13 the app still runs,
   but AI culling checks only focus, exposure and duplicates.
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
| AI culling: focus on faces (or best detail), closed eyes and blinks, exposure, similar frames + best of set | 3 | Done |
| Pick / Check / Reject suggestions with reasons and confidence; tabs by reason | 3 | Done |
| Apply suggestions to unflagged photos in one undoable step; your own flags are never overwritten | 3 | Done |
| Background analysis with progress in the top bar; stop and resume any time | 3 | Done |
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

## How AI culling decides

Everything runs on your PC with open-source models: no internet and no tokens. It takes roughly 1 minute per
300 photos on a typical PC.

| Check | How | Suggestion |
| --- | --- | --- |
| Focus | Sharpness of the faces (or of the sharpest area if there are no faces), compared with the rest of the shoot | Clearly soft → Reject · a little soft → Check |
| Eyes | Eye openness from 468 face landmarks; side-on faces are skipped | Someone blinked in a group of 3+ → Reject · couple with eyes closed → Check (often the pose) |
| Exposure | Brightness and clipped highlights | Very dark or blown out → Reject · dark/bright but fixable → Check |
| Similar frames | Bursts within 3 s, or near-identical frames within 20 s | The best of each set stays; clearly weaker ones → Reject |

The AI only suggests. "Apply suggestions" flags only photos you haven't flagged yourself, and one Ctrl+Z undoes it.

## Stage 3 checks (please test)

- [ ] Run AI Culling on a real wedding of 1,000+ photos. How long does it take, and does the app stay usable?
- [ ] Look through **Suggested rejects**: are any of them real keepers? Send me the file names.
- [ ] Look through **Suggested picks**: are any of them obvious rejects? Send me the file names.
- [ ] Check that couple shots with closed eyes land in "To check", not "Reject"
- [ ] Still open from earlier stages: real NEF import, 100% RAW zoom, scrolling a 2,000+ photo grid

## For development

```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-dev.txt
set PYTHONPATH=src
python -m pytest           # 49 tests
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

## Next: Stage 4 · Export and Lightroom bridge (completes the MVP)

JPG export presets (size, quality, rename, watermark), XMP sidecars so your ratings, picks and labels show up
in Lightroom Classic, and an export history screen.
