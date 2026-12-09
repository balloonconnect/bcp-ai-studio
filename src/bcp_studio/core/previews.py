"""Large previews for the loupe and fullscreen views.

- `preview`: 2560 px long edge JPEG in the app cache, made once and reused. Sharp on a 4K screen at fit size.
- `full`: the full-resolution image for 100% zoom, never cached (JPG originals are read directly;
  RAW files use the full-size JPEG the camera embedded, e.g. 6048 x 4032 on a Nikon Z5).
"""
from __future__ import annotations

import io
import logging
from pathlib import Path

from PIL import Image, ImageOps

from bcp_studio.core import paths
from bcp_studio.core.media import RAW_EXTS
from bcp_studio.core.thumbs import _TRANSPOSE

log = logging.getLogger("bcp.previews")

PREVIEW_SIZE = 2560


def preview_path(photo_id: int) -> Path:
    d = paths.cache_dir() / "previews" / f"{photo_id // 1000:04d}"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{photo_id}.jpg"


def open_full(src: str | Path, orientation: int = 1, max_size: int | None = None) -> Image.Image:
    """Opens the photo upright as RGB. With max_size, JPEG decoding is done at reduced size (much faster)."""
    src = Path(src)
    if src.suffix.lower() in RAW_EXTS:
        import rawpy

        with rawpy.imread(str(src)) as raw:
            try:
                th = raw.extract_thumb()
            except (rawpy.LibRawNoThumbnailError, rawpy.LibRawUnsupportedThumbnailError):
                th = None
            if th is not None and th.format == rawpy.ThumbFormat.JPEG:
                im = Image.open(io.BytesIO(th.data))
                if max_size:
                    im.draft("RGB", (max_size, max_size))
                im = im.convert("RGB")
                t = _TRANSPOSE.get(orientation)
                im = im.transpose(t) if t else im
            else:
                im = Image.fromarray(raw.postprocess(use_camera_wb=True, output_bps=8, half_size=bool(max_size)))
    else:
        im = Image.open(src)
        if max_size:
            im.draft("RGB", (max_size, max_size))
        im = ImageOps.exif_transpose(im).convert("RGB")
    if max_size:
        im.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    return im


def ensure_preview(photo_id: int, src: str | Path, orientation: int = 1) -> Path:
    out = preview_path(photo_id)
    if out.exists() and out.stat().st_size > 0:
        return out
    im = open_full(src, orientation, PREVIEW_SIZE)
    tmp = out.with_suffix(".tmp")
    im.save(tmp, "JPEG", quality=88, optimize=False, progressive=False)
    tmp.replace(out)
    return out
