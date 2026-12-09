"""AI culling for a whole project: measure every photo, group bursts/duplicates, choose the best of each group,
and suggest Pick / Check / Reject with plain-language reasons.

Thresholds are partly relative to the shoot itself (its median sharpness), so a dark reception and a sunny
outdoor shoot are judged fairly. Suggestions never change the photographer's own flags unless they press
"Apply suggestions", and even then only unflagged photos change (undoable).
"""
from __future__ import annotations

import logging
import statistics
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from bcp_studio.core.ai.vision import VERSION, analyse_file, faces_available, hamming
from bcp_studio.core.db import Catalog, Photo

log = logging.getLogger("bcp.culling")

PICK, CHECK, REJECT = "pick", "check", "reject"

# grouping: frames this close in time and this similar are one burst / duplicate set
BURST_SECONDS, BURST_HASH = 3.0, 24
SIMILAR_SECONDS, SIMILAR_HASH = 20.0, 12


@dataclass
class Summary:
    analysed: int = 0
    total: int = 0
    picks: int = 0
    checks: int = 0
    rejects: int = 0
    blurry: int = 0
    eyes: int = 0
    exposure: int = 0
    duplicates: int = 0
    groups: int = 0
    faces_on: bool = True
    cancelled: bool = False
    errors: list[str] = field(default_factory=list)


def _t(p: Photo) -> float | None:
    try:
        return datetime.fromisoformat(p.capture_time).timestamp() if p.capture_time else None
    except ValueError:
        return None


def group_photos(photos: list[Photo], a: dict[int, dict]) -> list[list[Photo]]:
    """Consecutive frames (by capture time) that are close in time and look alike."""
    groups: list[list[Photo]] = []
    prev = None
    for p in sorted(photos, key=lambda x: (x.capture_time or "", x.original_name)):
        m = a.get(p.id)
        if prev is not None and m and a.get(prev.id):
            t1, t2 = _t(prev), _t(p)
            gap = abs(t2 - t1) if t1 is not None and t2 is not None else 999
            dist = hamming(m["dhash"], a[prev.id]["dhash"])
            if (gap <= BURST_SECONDS and dist <= BURST_HASH) or (gap <= SIMILAR_SECONDS and dist <= SIMILAR_HASH):
                groups[-1].append(p)
                prev = p
                continue
        groups.append([p])
        prev = p
    return groups


def _median(vals) -> float | None:
    vals = [v for v in vals if v]
    return statistics.median(vals) if vals else None


def decide(photos: list[Photo], a: dict[int, dict]) -> list[dict]:
    """Project-level decisions. `a` maps photo_id -> measured row. Returns rows for Catalog.save_decisions."""
    med_face = _median(m.get("face_sharpness") for m in a.values())
    med_sharp = _median(m.get("sharpness") for m in a.values())
    names = {p.id: p.original_name for p in photos}
    out: dict[int, dict] = {}

    for p in photos:
        m = a.get(p.id)
        if not m:
            continue
        reasons: list[str] = []
        conf = 0.6
        fs = m.get("face_sharpness")
        if fs is not None and med_face:
            rel = fs / med_face
            blurry = fs < 45 or rel < 0.3
            soft = not blurry and rel < 0.55
            what = "faces"
        else:
            rel = (m["sharpness"] / med_sharp) if med_sharp else 1.0
            blurry = rel < 0.25
            soft = not blurry and rel < 0.5
            what = "photo"
        b, hi = m["brightness"], m["clipped_high"]
        very_dark, dark = b < 0.08, b < 0.18 and hi < 0.01
        blown, bright = hi > 0.6, hi > 0.35
        faces, closed = m["faces"], m["eyes_closed"]
        blink = closed > 0 and faces >= 3

        reject = False
        if blurry:
            reasons.append("Out of focus " + ("on faces" if what == "faces" else ""))
            reject, conf = True, 0.85 if rel < 0.2 else 0.7
        elif soft:
            reasons.append("Slightly soft " + ("on faces" if what == "faces" else ""))
        if very_dark:
            reasons.append("Very dark")
            reject, conf = True, max(conf, 0.75)
        elif dark:
            reasons.append("Underexposed (fixable in editing)")
        if blown:
            reasons.append("Highlights blown out")
            reject, conf = True, max(conf, 0.7)
        elif bright:
            reasons.append("Bright highlights (check)")
        if blink:
            reasons.append(f"{closed} of {faces} people blinked")
            reject, conf = True, max(conf, 0.65)
        elif closed:
            reasons.append("Eyes closed (may be the pose)")

        sharp_part = min(rel, 1.2) / 1.2
        expo_part = 0.0 if (very_dark or blown) else 0.6 if (dark or bright) else 1.0
        eyes_part = 1.0 if not closed else (0.3 if blink else 0.6)
        smile = m.get("smile")
        smile_part = min(max(((smile or 0.58) - 0.5) / 0.3, 0), 1)
        score = round(100 * (0.5 * sharp_part + 0.2 * expo_part + 0.2 * eyes_part + 0.1 * smile_part), 1)
        out[p.id] = {"photo_id": p.id, "score": score, "reject": reject, "soft": soft, "closed": bool(closed),
                     "reasons": [r.strip() for r in reasons], "confidence": conf, "flags": (dark or bright),
                     "group_id": None, "group_size": 1, "is_best": 1}

    gid = 0
    for g in group_photos(photos, a):
        gid += 1
        members = [out[p.id] for p in g if p.id in out]
        if not members:
            continue
        best = max(members, key=lambda r: r["score"])
        for r in members:
            r["group_id"], r["group_size"] = gid, len(members)
            r["is_best"] = int(r is best)
            if len(members) > 1 and r is not best:
                gap = best["score"] - r["score"]
                r["reasons"].append(f"Similar to {names[best['photo_id']]}, which scored higher")
                if gap > 5 and not r["reject"]:
                    r["reject"], r["confidence"] = True, 0.6 if gap < 15 else 0.75
                    r["duplicate"] = True
        if len(members) > 1:
            best["reasons"].insert(0, f"Best of {len(members)} similar frames")

    rows = []
    for r in out.values():
        if r["reject"]:
            s = REJECT
        elif r["soft"] or r["closed"] or r["flags"]:
            s, r["confidence"] = CHECK, 0.55
        else:
            s, r["confidence"] = PICK, 0.75 if r["score"] >= 80 else 0.62
            if not r["reasons"]:
                r["reasons"].append("Sharp, well exposed" + (", eyes open" if (a[r["photo_id"]]["faces"]) else ""))
        rows.append({"photo_id": r["photo_id"], "group_id": r["group_id"], "group_size": r["group_size"],
                     "is_best": r["is_best"], "score": r["score"], "suggestion": s,
                     "reasons": " · ".join(r["reasons"]), "confidence": round(r["confidence"], 2)})
    return rows


def run_analysis(catalog: Catalog, project_id: int, progress: Callable[[int, int, str], None] | None = None,
                 cancel: threading.Event | None = None, workers: int = 3) -> Summary:
    """Measures every photo not yet analysed (resumable), then makes project-level decisions."""
    photos = catalog.photos(project_id)
    todo = catalog.unanalysed(project_id, VERSION)
    summ = Summary(total=len(photos), faces_on=faces_available())
    done = len(photos) - len(todo)
    if progress:
        progress(done, len(photos), "")
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futs = {pool.submit(analyse_file, p.file_path, p.orientation): p for p in todo}
        for fut in as_completed(futs):
            p = futs[fut]
            if cancel and cancel.is_set():
                summ.cancelled = True
                for f in futs:
                    f.cancel()
                break
            try:
                catalog.save_analysis(p.id, fut.result().to_row())
            except Exception as e:
                summ.errors.append(f"{p.original_name}: {e}")
                log.warning("Analysis failed for %s: %s", p.file_path, e)
            done += 1
            if progress:
                progress(done, len(photos), p.original_name)

    a = catalog.analyses(project_id)
    summ.analysed = len(a)
    if a:
        rows = decide(photos, a)
        catalog.save_decisions(rows)
        for r in rows:
            summ.picks += r["suggestion"] == PICK
            summ.checks += r["suggestion"] == CHECK
            summ.rejects += r["suggestion"] == REJECT
            reasons = r["reasons"]
            summ.blurry += "Out of focus" in reasons
            summ.eyes += "blinked" in reasons or "Eyes closed" in reasons
            summ.exposure += any(k in reasons for k in ("dark", "Underexposed", "Highlights", "Bright"))
            summ.duplicates += "Similar to" in reasons
        summ.groups = len({r["group_id"] for r in rows if r["group_size"] > 1})
        if not summ.cancelled:
            p = catalog.project(project_id)
            if p and p.status in ("New", "Imported"):
                catalog.update_project(project_id, status="Culling")
    log.info("Culling project %s: %s analysed, %s picks, %s check, %s rejects%s", project_id, summ.analysed,
             summ.picks, summ.checks, summ.rejects, " (cancelled)" if summ.cancelled else "")
    return summ
