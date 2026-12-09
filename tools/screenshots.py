"""Render each screen to PNG without showing a window - used to review a stage against the Figma file.
Usage:  python tools/screenshots.py [out_dir] [folder_of_sample_photos]
With a sample folder, a demo project is created and imported so the screens show real photos."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bcp_studio.core import paths  # noqa: E402

TMP = Path(tempfile.mkdtemp())
paths.set_data_dir(TMP / "appdata")

from bcp_studio.app import create_app  # noqa: E402
from bcp_studio.core.db import THUMB_DONE, Catalog  # noqa: E402
from bcp_studio.core.settings import Settings  # noqa: E402


class SyncThumbs:
    def wake(self):
        pass


def make_thumbs(cat: Catalog) -> None:
    from bcp_studio.core.thumbs import make_thumbnail, thumb_path

    for ph in cat.pending_thumbs(limit=10000):
        make_thumbnail(ph.file_path, thumb_path(ph.id), ph.orientation)
        cat.set_thumb_status(ph.id, THUMB_DONE)


def main(out: Path, sample: Path | None) -> None:
    out.mkdir(parents=True, exist_ok=True)
    app = create_app(["shots"])
    from bcp_studio.core.importer import ImportOptions, run_import, scan
    from bcp_studio.core.projects import create_project
    from bcp_studio.ui.context import AppContext
    from bcp_studio.ui.dialogs import ImportDialog, NewProjectDialog
    from bcp_studio.ui.main_window import MainWindow

    def shot(widget, name):
        app.processEvents()
        widget.grab().save(str(out / name))

    s = Settings(first_run_done=True, photographer_name="Vignesh Kannan", projects_dir=str(TMP / "BCP Projects"))
    cat = Catalog()
    ctx = AppContext(s, cat, SyncThumbs())
    if sample:
        demo = [("Vignesh & Priya", "Wedding", "2026-11-27", 0.5), ("Arjun & Meera", "Reception", "2026-11-21", 1.0),
                ("Baby Aaradhya", "Maternity", "2026-11-15", 0.3)]
        files = sorted(p for p in sample.rglob("*") if p.is_file())
        for client, kind, day, share in demo:
            pid = create_project(cat, s.projects_dir, client=client, shoot_type=kind, shoot_date=day, location="Coimbatore")
            sub = TMP / f"src_{pid}"
            sub.mkdir()
            for f in files[: max(2, int(len(files) * share))]:
                (sub / f.name).symlink_to(f)
            run_import(cat, cat.project(pid), scan(sub), ImportOptions())
            ph = cat.photos(pid)
            cat.update_project(pid, cover_photo_id=ph[(pid * 3) % len(ph)].id)  # vary the demo covers
        make_thumbs(cat)

    w = MainWindow(ctx)
    w.resize(1440, 900)
    w.show()
    for i, key in enumerate(["dashboard", "projects"], start=1):
        w.go(key)
        shot(w, f"{i:02d}_{key}.png")
    projects = cat.projects()
    if projects:
        import time

        big = max(projects, key=lambda p: p.photo_count)
        w.open_project(big.id)
        page = w.project_page
        m = page.model
        rows = m.rows
        if len(rows) >= 6:  # some realistic culling marks
            m.set_mark([rows[0].id, rows[3].id], "flag", 1)
            m.set_mark([rows[1].id], "flag", -1)
            m.set_mark([rows[0].id], "rating", 5)
            m.set_mark([rows[3].id, rows[5].id], "rating", 3)
            m.set_mark([rows[5].id], "color_label", "green")
        page.select_row(3)
        shot(w, "03_project.png")

        def settle(views):
            t = time.time()
            while any(v.status for v in views) and time.time() - t < 20:
                app.processEvents()
                time.sleep(0.03)

        page.set_mode("loupe")
        settle([page.loupe])
        shot(w, "06_loupe.png")
        page.set_mode("compare")
        settle([page.compare_a, page.compare_b])
        shot(w, "07_compare.png")
        page.set_mode("grid")

        from bcp_studio.core.ai.culling import run_analysis

        run_analysis(cat, big.id)
        cp = w.culling_page
        cp.project_id = big.id
        w.go("culling")
        rej = next((i for i, p in enumerate(cp.model.rows) if cp.model.ai[p.id]["suggestion"] == "reject"), 0)
        cp.selection.setCurrentIndex(cp.model.index(rej), cp.selection.SelectionFlag.ClearAndSelect)
        shot(w, "08_culling.png")
        cp.set_view("dup")
        shot(w, "09_culling_similar.png")

    d = NewProjectDialog(ctx, w)
    d.client.setText("Karthik & Divya")
    d.location.setText("Ooty")
    d.show()
    shot(d, "04_new_project.png")
    d.close()

    if projects and sample:
        imp = ImportDialog(ctx, projects[0].id, w)
        imp.show()
        imp._scanned(scan(sample, cat.known_hashes(projects[0].id)))
        imp.folder_btn.setText(f"{sample}\nFolder")
        imp.folder_btn.setChecked(True)
        shot(imp, "05_import.png")
        imp.close()
    print("saved to", out)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "screenshots"),
         Path(sys.argv[2]) if len(sys.argv) > 2 else None)
