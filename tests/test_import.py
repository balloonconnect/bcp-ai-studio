import threading

import pytest

from bcp_studio.core.db import THUMB_DONE, Catalog
from bcp_studio.core.importer import RENAME_DATE, RENAME_SEQUENCE, ImportOptions, run_import, scan
from bcp_studio.core.media import quick_hash, read_metadata
from bcp_studio.core.projects import create_project, safe_name
from bcp_studio.core.thumbs import make_thumbnail, thumb_path
from tests.helpers import make_card, make_jpeg


@pytest.fixture
def cat():
    c = Catalog()
    yield c
    c.close()


@pytest.fixture
def project(cat, tmp_path):
    pid = create_project(cat, tmp_path / "projects", client="Vignesh & Priya", shoot_type="Wedding",
                         shoot_date="2026-11-27")
    return cat.project(pid)


def test_project_folder(project):
    assert project.originals_dir.is_dir()
    assert project.originals_dir.parent.name == "2026-11-27 Vignesh & Priya - Wedding"


def test_safe_names():
    assert safe_name('A/B:C*?"<>|') == "A-B-C------"
    assert safe_name("CON") == "_CON"
    assert safe_name("  ...  ") == "Project"


def test_duplicate_folder_names(cat, tmp_path):
    a = create_project(cat, tmp_path, client="X", shoot_type="Baby", shoot_date="2026-01-01")
    b = create_project(cat, tmp_path, client="X", shoot_type="Baby", shoot_date="2026-01-01")
    assert cat.project(a).folder != cat.project(b).folder
    assert cat.project(b).folder.endswith("(2)")


def test_scan_ignores_junk(tmp_path):
    card = make_card(tmp_path / "card", 4)
    res = scan(card)
    assert len(res.files) == 4
    assert res.raw_count == 0


def test_import_copies_and_records(cat, project, tmp_path):
    card = make_card(tmp_path / "card", 5)
    before = {p: p.read_bytes() for p in card.rglob("*.JPG")}
    res = run_import(cat, project, scan(card), ImportOptions())
    assert (res.copied, res.failed) == (5, 0)
    assert len(list(project.originals_dir.glob("*.JPG"))) == 5
    assert not list(project.originals_dir.glob("*.part"))
    # the card is untouched
    assert {p: p.read_bytes() for p in card.rglob("*.JPG")} == before
    photos = cat.photos(project.id)
    assert photos[0].camera == "NIKON Z5_2"
    assert photos[0].capture_time == "2026-11-20T12:00:00"
    assert photos[0].iso == 400
    p = cat.project(project.id)
    assert p.status == "Imported" and p.cover_photo_id == photos[0].id and p.photo_count == 5


def test_reimport_skips_duplicates(cat, project, tmp_path):
    card = make_card(tmp_path / "card", 3)
    run_import(cat, project, scan(card), ImportOptions())
    again = scan(card, cat.known_hashes(project.id))
    assert again.duplicate_count == 3 and not again.new_files
    res = run_import(cat, project, again, ImportOptions())
    assert res.copied == 0 and res.skipped == 3
    assert cat.project(project.id).photo_count == 3


def test_same_photo_twice_in_one_source(cat, project, tmp_path):
    card = make_card(tmp_path / "card", 2)
    copy = card / "DCIM" / "copy" / "DSC_1000.JPG"
    copy.parent.mkdir()
    copy.write_bytes((card / "DCIM" / "100NZ5_2" / "DSC_1000.JPG").read_bytes())
    res = scan(card)
    assert res.duplicate_count == 1
    assert run_import(cat, project, res, ImportOptions()).copied == 2


def test_backup_copy(cat, project, tmp_path):
    card = make_card(tmp_path / "card", 3)
    res = run_import(cat, project, scan(card), ImportOptions(backup_dir=str(tmp_path / "backup")))
    assert res.backed_up == 3
    bdir = tmp_path / "backup" / project.originals_dir.parent.name / "Originals"
    assert len(list(bdir.glob("*.JPG"))) == 3


def test_rename_patterns(cat, project, tmp_path):
    card = make_card(tmp_path / "card", 2)
    run_import(cat, project, scan(card), ImportOptions(rename=RENAME_DATE))
    names = sorted(p.name for p in project.originals_dir.iterdir())
    assert names[0] == "2026-11-20_120000_DSC_1000.JPG"

    card2 = tmp_path / "card2"
    make_jpeg(card2 / "a.jpg", 9)
    run_import(cat, project, scan(card2), ImportOptions(rename=RENAME_SEQUENCE))
    assert (project.originals_dir / "Vignesh & Priya - Wedding_0003.jpg").exists()


def test_name_clash_never_overwrites(cat, project, tmp_path):
    make_jpeg(tmp_path / "c1" / "DSC_0001.JPG", 1)
    make_jpeg(tmp_path / "c2" / "DSC_0001.JPG", 2)  # same name, different photo
    run_import(cat, project, scan(tmp_path / "c1"), ImportOptions())
    run_import(cat, project, scan(tmp_path / "c2", cat.known_hashes(project.id)), ImportOptions())
    assert sorted(p.name for p in project.originals_dir.iterdir()) == ["DSC_0001.JPG", "DSC_0001_2.JPG"]


def test_cancel(cat, project, tmp_path):
    card = make_card(tmp_path / "card", 5)
    stop = threading.Event()
    stop.set()
    res = run_import(cat, project, scan(card), ImportOptions(), cancel=stop)
    assert res.cancelled and res.copied == 0


def test_unreadable_source_file_is_reported(cat, project, tmp_path, monkeypatch):
    card = make_card(tmp_path / "card", 2)
    s = scan(card)
    s.files[0].path.unlink()  # card pulled out mid-import
    res = run_import(cat, project, s, ImportOptions())
    assert res.failed == 1 and res.copied == 1 and res.errors


def test_quick_hash_differs(tmp_path):
    a = make_jpeg(tmp_path / "a.jpg", 1)
    b = make_jpeg(tmp_path / "b.jpg", 2)
    assert quick_hash(a) != quick_hash(b)


def test_metadata_never_raises(tmp_path):
    p = tmp_path / "broken.JPG"
    p.write_bytes(b"\xff\xd8 not really a jpeg")
    m = read_metadata(p)
    assert "capture_time" in m  # falls back to the file date


def test_thumbnail_respects_orientation(tmp_path):
    src = make_jpeg(tmp_path / "rot.jpg", 1, orientation=6)  # camera held upright
    out = make_thumbnail(src, tmp_path / "t.webp")
    from PIL import Image

    w, h = Image.open(out).size
    assert h > w  # portrait after rotation


def test_thumb_status(cat, project, tmp_path):
    card = make_card(tmp_path / "card", 1)
    run_import(cat, project, scan(card), ImportOptions())
    ph = cat.pending_thumbs()[0]
    make_thumbnail(ph.file_path, thumb_path(ph.id), ph.orientation)
    cat.set_thumb_status(ph.id, THUMB_DONE)
    assert not cat.pending_thumbs()
    assert thumb_path(ph.id).exists()


def test_thumb_service_runs_in_background(qapp, cat, project, tmp_path):
    import time

    from bcp_studio.ui.workers import ThumbService

    run_import(cat, project, scan(make_card(tmp_path / "card", 3)), ImportOptions())
    ready = []
    svc = ThumbService(cat.path)
    svc.thumb_ready.connect(lambda pid, prj: ready.append(pid))
    t = time.time()
    while len(ready) < 3 and time.time() - t < 10:
        qapp.processEvents()
        time.sleep(0.02)
    svc.stop()
    assert len(ready) == 3
    assert not cat.pending_thumbs()
