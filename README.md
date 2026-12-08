# BCP AI Studio

Local-first photo post-production for **Balloon Connect Photography**: import, AI culling, editing,
retouching, albums, client proofing and delivery. Everything runs on your Windows PC. There's no cloud AI
and no per-photo cost, and the app never changes your original files.

**Current build:** Stage 0 · Foundation (v0.0.1)

## Run it on Windows

1. Install **Python 3.12** from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"** during setup.
2. Optional: install the **Inter** font (https://rsms.me/inter/) so the app matches the Figma design. Without it, the app uses Segoe UI.
3. Unzip this folder anywhere, for example `D:\Dev\bcp-ai-studio`.
4. Double-click **`run.bat`**.
   - The first run takes 1–2 minutes to set up its Python environment.
   - Later runs open the app straight away.

On first launch, the app asks for your name, studio name and projects folder.

## What Stage 0 contains

| Area | Status |
| --- | --- |
| App shell: top bar, sidebar, navigation | Done. Matches Figma pages 05 and 06 |
| Dark theme from Figma tokens (colours, spacing, type) | Done (`ui/theme/tokens.py`) |
| First-launch welcome | Done |
| Dashboard, Projects (empty states) | Done |
| Settings: name, studio, projects and backup folders, About | Done |
| Sidebar collapse, window size and last page remembered | Done |
| Real local-storage meter for the projects drive | Done |
| Logging and crash dialog (logs in `%LOCALAPPDATA%\BCPAIStudio\logs`) | Done |
| AI Culling, Editing, Profiles, Retouching, Album, Galleries, Delivery | Placeholders showing their stage number |

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| Ctrl+1 … Ctrl+9 | Jump to a sidebar screen |
| Ctrl+K | Search |
| Ctrl+, | Settings |
| [ | Collapse or expand the sidebar |

## Stage 0 checks (please test)

- [ ] `run.bat` opens the app on your PC
- [ ] The first-launch screen saves your name and folder
- [ ] Every sidebar item opens its screen
- [ ] Settings changes are kept after closing and reopening the app
- [ ] The storage meter shows the right drive

## For development

```
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-dev.txt
set PYTHONPATH=src
python -m pytest           # 13 tests
python tools\screenshots.py  # renders every screen to .\screenshots
```

Code layout:

```
src/bcp_studio/
  app.py              entry point, crash dialog
  core/               settings, paths, logging (no UI)
  ui/theme/           Figma tokens -> Qt stylesheet
  ui/widgets/         top bar, sidebar, cards, toast
  ui/pages/           one file per screen
  ui/navigation.py    sidebar list + which stage builds each screen
```

## Next: Stage 1 · Projects and import

SQLite catalog, New Project modal, import from a folder or memory card with a backup copy, RAW and JPG
reading, EXIF, and background thumbnails.
