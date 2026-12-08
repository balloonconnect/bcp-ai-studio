"""Makes fake memory cards with small JPEGs that carry real-looking EXIF."""
from __future__ import annotations

from pathlib import Path

from PIL import Image


def make_jpeg(path: Path, i: int, orientation: int = 1, model: str = "NIKON Z5_2") -> Path:
    im = Image.new("RGB", (600, 400), (30 + i * 20 % 200, 80, 140))
    ex = Image.Exif()
    ex[0x010F] = "NIKON CORPORATION"      # Make
    ex[0x0110] = model                    # Model
    ex[0x0112] = orientation              # Orientation
    sub = ex.get_ifd(0x8769)
    sub[0x9003] = f"2026:11:20 12:{i:02d}:00"  # DateTimeOriginal
    sub[0x8827] = 400                     # ISO
    sub[0xA434] = "NIKKOR Z 50mm f/1.8 S"  # LensModel
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "JPEG", exif=ex, quality=80)
    return path


def make_card(root: Path, n: int = 5) -> Path:
    for i in range(n):
        make_jpeg(root / "DCIM" / "100NZ5_2" / f"DSC_{1000 + i}.JPG", i)
    (root / "DCIM" / "100NZ5_2" / "._DSC_1000.JPG").write_bytes(b"mac junk")  # must be ignored
    (root / "DCIM" / "notes.txt").write_text("not a photo")
    return root
