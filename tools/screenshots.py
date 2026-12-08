"""Render each screen to PNG without showing a window - used to review a stage against the Figma file.
Usage:  python tools/screenshots.py [out_dir]"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bcp_studio.core import paths  # noqa: E402

paths.set_data_dir(Path(tempfile.mkdtemp()))

from bcp_studio.app import create_app  # noqa: E402
from bcp_studio.core.settings import Settings  # noqa: E402


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    app = create_app(["shots"])
    from bcp_studio.ui.first_launch import FirstLaunchDialog
    from bcp_studio.ui.main_window import MainWindow

    d = FirstLaunchDialog(Settings())
    d.show()
    app.processEvents()
    d.grab().save(str(out / "00_first_launch.png"))
    d.close()

    s = Settings(first_run_done=True, photographer_name="Vignesh Kannan", projects_dir=str(Path.home()))
    w = MainWindow(s)
    w.resize(1440, 900)
    w.show()
    for i, key in enumerate(["dashboard", "projects", "culling", "settings"], start=1):
        w.go(key)
        app.processEvents()
        w.grab().save(str(out / f"{i:02d}_{key}.png"))
    w.sidebar.set_collapsed(True)
    w.go("dashboard")
    w.show_toast("Creating projects arrives in Stage 1")
    app.processEvents()
    w.grab().save(str(out / "05_collapsed_toast.png"))
    print("saved to", out)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots"))
