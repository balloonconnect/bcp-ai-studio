"""Thumbnails: 512 px WebP previews in the app cache. RAW files use the JPEG preview the camera
already embedded, which is about 50x faster than developing the RAW."""
from __future__ import annotations

import io
import logging
from pathlib import Path

from PIL import Image, ImageOps

from bcp_studio.core import paths
from bcp_studio.core.media import RAW_EXTS

log = logging.getLogger("bcp.thumbs")

THUMB_SIZE = 512
Image.MAX_IMAGE_PIXELS = 300_000_000  # large panoramas are real photos, not attacks

# EXIF orientation -> PIL transpose
_TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


def thumb_path(photo_id: int) -> Path:
    d = paths.cache_dir() / "thumbs" / f"{photo_id // 1000:04d}"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{photo_id}.webp"


def _open_raw_preview(src: Path, orientation: int) -> Image.Image:
    import rawpy

    with rawpy.imread(str(src)) as raw:
        try:
            th = raw.extract_thumb()
        except (rawpy.LibRawNoThumbnailError, rawpy.LibRawUnsupportedThumbnailError):
            th = None
        if th is not None and th.format == rawpy.ThumbFormat.JPEG:
            im = Image.open(io.BytesIO(th.data))
            im.draft("RGB", (THUMB_SIZE * 2, THUMB_SIZE * 2))
            im = im.convert("RGB")
            # embedded previews ignore orientation; apply the RAW's own
            t = _TRANSPOSE.get(orientation)
            return im.transpose(t) if t else im
        if th is not None and th.format == rawpy.ThumbFormat.BITMAP:
            im = Image.fromarray(th.data)
        else:
            im = Image.fromarray(raw.postprocess(half_size=True, use_camera_wb=True, output_bps=8))
        return im  # postprocess already applies orientation


def make_thumbnail(src: str | Path, out: Path, orientation: int = 1) -> Path:
    src = Path(src)
    if src.suffix.lower() in RAW_EXTS:
        im = _open_raw_preview(src, orientation)
    else:
        im = Image.open(src)
        im.draft("RGB", (THUMB_SIZE * 2, THUMB_SIZE * 2))  # fast JPEG decode at reduced size
        im = ImageOps.exif_transpose(im)
        im = im.convert("RGB")
    im.thumbnail((THUMB_SIZE, THUMB_SIZE), Image.Resampling.LANCZOS)
    tmp = out.with_suffix(".tmp")
    im.save(tmp, "WEBP", quality=82, method=4)
    tmp.replace(out)
    return out
