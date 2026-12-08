"""File types, fast duplicate fingerprints and camera metadata (EXIF) for JPG and RAW files."""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from pathlib import Path

log = logging.getLogger("bcp.media")

RAW_EXTS = {".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".raf", ".dng",
            ".orf", ".rw2", ".pef", ".srw", ".x3f", ".3fr", ".iiq", ".rwl"}
JPEG_EXTS = {".jpg", ".jpeg"}
OTHER_EXTS = {".png", ".tif", ".tiff", ".heic", ".heif"}
PHOTO_EXTS = RAW_EXTS | JPEG_EXTS | OTHER_EXTS

_CHUNK = 64 * 1024


def is_photo(p: Path) -> bool:
    return p.suffix.lower() in PHOTO_EXTS and not p.name.startswith(("._", "."))


def is_raw(p: Path) -> bool:
    return p.suffix.lower() in RAW_EXTS


def quick_hash(p: Path, size: int | None = None) -> str:
    """Fingerprint from file size + first and last 64 KB. Reads ~128 KB per file, so 3,000 RAWs hash in seconds.
    Two different photos sharing size and both ends is practically impossible for camera files."""
    size = p.stat().st_size if size is None else size
    h = hashlib.blake2b(digest_size=16)
    h.update(str(size).encode())
    with open(p, "rb") as f:
        h.update(f.read(_CHUNK))
        if size > 2 * _CHUNK:
            f.seek(-_CHUNK, 2)
            h.update(f.read(_CHUNK))
    return h.hexdigest()


def _val(tags, key):
    v = tags.get(key)
    if v is None:
        return None
    vals = getattr(v, "values", None)
    if isinstance(vals, list) and vals:
        return vals[0]
    return vals if vals is not None else str(v)


def _num(x) -> float | None:
    try:
        if hasattr(x, "num") and hasattr(x, "den"):
            return float(x.num) / float(x.den) if x.den else None
        return float(x)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _shutter(x) -> str | None:
    f = _num(x)
    if not f:
        return None
    if f >= 1:
        return f"{f:g}s"
    return f"1/{round(1 / f)}"


def read_metadata(p: Path) -> dict:
    """Best-effort EXIF. Never raises - a photo without readable EXIF still imports."""
    out: dict = {}
    try:
        import exifread

        with open(p, "rb") as f:
            tags = exifread.process_file(f, details=False)
    except Exception as e:  # unsupported or damaged file
        log.debug("No EXIF for %s: %s", p.name, e)
        tags = {}

    dt = _val(tags, "EXIF DateTimeOriginal") or _val(tags, "Image DateTime")
    if isinstance(dt, str):
        try:
            out["capture_time"] = datetime.strptime(dt.strip()[:19], "%Y:%m:%d %H:%M:%S").isoformat()
        except ValueError:
            pass
    make = str(_val(tags, "Image Make") or "").strip()
    model = str(_val(tags, "Image Model") or "").strip()
    if model:
        brand = make.split(" ")[0].upper() if make else ""
        out["camera"] = model if not brand or model.upper().startswith(brand) else f"{make.split(' ')[0].title()} {model}"
    lens = _val(tags, "EXIF LensModel")
    if lens:
        out["lens"] = str(lens).strip()
    iso = _val(tags, "EXIF ISOSpeedRatings") or _val(tags, "EXIF PhotographicSensitivity")
    if iso is not None and _num(iso):
        out["iso"] = int(_num(iso))
    if (s := _shutter(_val(tags, "EXIF ExposureTime"))) is not None:
        out["shutter"] = s
    if (a := _num(_val(tags, "EXIF FNumber"))) is not None:
        out["aperture"] = round(a, 1)
    if (fl := _num(_val(tags, "EXIF FocalLength"))) is not None:
        out["focal_length"] = round(fl, 1)
    o = _val(tags, "Image Orientation")
    if isinstance(o, int) and 1 <= o <= 8:
        out["orientation"] = o
    w = _val(tags, "EXIF ExifImageWidth") or _val(tags, "Image ImageWidth")
    h = _val(tags, "EXIF ExifImageLength") or _val(tags, "Image ImageLength")
    if isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
        out["width"], out["height"] = w, h

    if "capture_time" not in out:  # fall back to the file's own date
        try:
            out["capture_time"] = datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")
        except OSError:
            pass
    return out


def format_exposure(photo) -> str:
    parts = []
    if photo.focal_length:
        parts.append(f"{photo.focal_length:g} mm")
    if photo.aperture:
        parts.append(f"f/{photo.aperture:g}")
    if photo.shutter:
        parts.append(photo.shutter)
    if photo.iso:
        parts.append(f"ISO {photo.iso}")
    return " · ".join(parts)


def human_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"

