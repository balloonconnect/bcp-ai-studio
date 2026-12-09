import cv2
import numpy as np
import pytest
from PIL import Image

from bcp_studio.core.ai import vision
from bcp_studio.core.ai.culling import PICK, REJECT, decide, group_photos, run_analysis
from bcp_studio.core.db import Catalog, Photo
from bcp_studio.core.importer import ImportOptions, run_import, scan
from bcp_studio.core.projects import create_project


def _scene(seed=0, size=(1200, 800)):
    rng = np.random.default_rng(seed)
    img = np.full((size[1], size[0], 3), 120, np.uint8)
    for _ in range(60):  # lots of edges = detail
        x, y = rng.integers(0, size[0]), rng.integers(0, size[1])
        cv2.rectangle(img, (int(x), int(y)), (int(x + rng.integers(20, 120)), int(y + rng.integers(20, 120))),
                      tuple(int(c) for c in rng.integers(0, 255, 3)), -1)
    return img


def test_blur_lowers_sharpness():
    sharp = _scene()
    soft = cv2.GaussianBlur(sharp, (0, 0), 6)
    a, b = vision.analyse(sharp, with_faces=False), vision.analyse(soft, with_faces=False)
    assert b.sharpness < a.sharpness * 0.2


def test_exposure_measures():
    dark = (_scene() * 0.1).astype(np.uint8)
    white = np.full((800, 1200, 3), 255, np.uint8)
    assert vision.analyse(dark, with_faces=False).brightness < 0.08
    assert vision.analyse(white, with_faces=False).clipped_high > 0.99


def test_dhash_similarity():
    a = _scene(1)
    b = np.clip(a.astype(int) + 8, 0, 255).astype(np.uint8)  # same frame, a touch brighter
    c = _scene(2)
    ha, hb, hc = (vision.dhash(vision._gray(x)) for x in (a, b, c))
    assert vision.hamming(ha, hb) <= 6
    assert vision.hamming(ha, hc) > 15


def _photo(i, t):
    return Photo(id=i, project_id=1, file_path="", original_name=f"DSC_{i}.JPG", file_size=1, ext="jpg", is_raw=0,
                 capture_time=t, camera=None, lens=None, iso=None, shutter=None, aperture=None, focal_length=None,
                 width=None, height=None, orientation=1, rating=0, flag=0, color_label="", thumb_status=1)


def _m(sharp, face=None, b=0.5, hi=0.02, faces=0, closed=0, h="0f0f0f0f0f0f0f0f"):
    return {"sharpness": sharp, "face_sharpness": face, "brightness": b, "clipped_high": hi, "clipped_low": 0,
            "faces": faces, "eyes_closed": closed, "eyes_checked": faces, "smile": None, "dhash": h}


def test_decisions():
    ph = [_photo(1, "2026-11-20T12:00:00"), _photo(2, "2026-11-20T12:00:01"), _photo(3, "2026-11-20T12:05:00"),
          _photo(4, "2026-11-20T12:10:00"), _photo(5, "2026-11-20T12:15:00"), _photo(6, "2026-11-20T12:20:00")]
    a = {1: _m(400, 300, faces=1), 2: _m(380, 120, faces=1),          # burst: 1 is clearly better
         3: _m(400, 20, faces=2, h="ffff0000ffff0000"),               # missed focus
         4: _m(400, 280, b=0.04, h="00ff00ff00ff00ff"),               # far too dark
         5: _m(400, 290, faces=4, closed=1, h="f0f0f0f0f0f0f0f0"),   # someone blinked
         6: _m(400, 260, faces=2, closed=1, h="0ff00ff00ff00ff0")}    # couple, eyes closed: check
    rows = {r["photo_id"]: r for r in decide(ph, a)}
    assert rows[1]["suggestion"] == PICK and rows[1]["is_best"] and rows[1]["group_size"] == 2
    assert rows[2]["suggestion"] == REJECT and "Similar to DSC_1.JPG" in rows[2]["reasons"]
    assert rows[3]["suggestion"] == REJECT and "Out of focus" in rows[3]["reasons"]
    assert rows[4]["suggestion"] == REJECT and "Very dark" in rows[4]["reasons"]
    assert rows[5]["suggestion"] == REJECT and "blinked" in rows[5]["reasons"]
    assert rows[6]["suggestion"] == "check" and "Eyes closed" in rows[6]["reasons"]


def test_grouping_needs_time_and_look():
    ph = [_photo(1, "2026-11-20T12:00:00"), _photo(2, "2026-11-20T12:00:02"), _photo(3, "2026-11-20T12:00:03")]
    a = {1: _m(1), 2: _m(1), 3: _m(1, h="ffffffffffffffff")}
    assert [len(g) for g in group_photos(ph, a)] == [2, 1]


def test_run_analysis_end_to_end(tmp_path):
    cat = Catalog()
    pid = create_project(cat, tmp_path / "p", client="T", shoot_type="Wedding", shoot_date="2026-11-20")
    card = tmp_path / "card"
    card.mkdir()
    for i, img in enumerate([_scene(5), cv2.GaussianBlur(_scene(6), (0, 0), 8), _scene(7)]):
        Image.fromarray(img).save(card / f"DSC_{i}.JPG", quality=90)
    run_import(cat, cat.project(pid), scan(card), ImportOptions())
    done = []
    s = run_analysis(cat, pid, progress=lambda d, t, n: done.append(d))
    assert s.analysed == 3 and done[-1] == 3
    a = cat.analyses(pid)
    blurred = next(p for p in cat.photos(pid) if p.original_name == "DSC_1.JPG")
    assert a[blurred.id]["suggestion"] == REJECT
    assert cat.project(pid).status == "Culling"
    # resumable: a second run measures nothing new
    assert not cat.unanalysed(pid, vision.VERSION)
    cat.close()


@pytest.mark.skipif(not vision.faces_available(), reason="MediaPipe not installed (Python 3.13)")
def test_face_models_load():
    assert vision.analyse(_scene(), with_faces=True).faces == 0
