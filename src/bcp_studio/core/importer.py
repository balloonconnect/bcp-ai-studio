"""Import: scan a folder or memory card, then copy each photo into the project's Originals folder,
optionally make a backup copy, skip duplicates, and record everything in the catalog.

Safety rules
- The source (memory card) is only read, never written or deleted.
- Files are copied to `<name>.part` and renamed only after the size is verified, so a cut-off copy never
  looks like a real photo.
- An existing file in the project is never overwritten; a clashing name gets `_2`, `_3`...
"""
from __future__ import annotations

import logging
import os
import shutil
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from bcp_studio.core.db import Catalog, Project
from bcp_studio.core.media import is_photo, is_raw, quick_hash, read_metadata

log = logging.getLogger("bcp.import")

RENAME_ORIGINAL = "original"
RENAME_DATE = "date"          # 2026-11-20_120335_DSC_1234.NEF
RENAME_SEQUENCE = "sequence"  # Vignesh & Priya - Wedding_0001.NEF
RENAME_OPTIONS = {
    RENAME_ORIGINAL: "Keep camera names (DSC_1234.NEF)",
    RENAME_DATE: "Date and time + camera name",
    RENAME_SEQUENCE: "Project name + number",
}


@dataclass
class SourceFile:
    path: Path
    size: int
    raw: bool
    hash: str = ""
    duplicate: bool = False


@dataclass
class ScanResult:
    source: Path
    files: list[SourceFile] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)

    @property
    def total_bytes(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def new_files(self) -> list[SourceFile]:
        return [f for f in self.files if not f.duplicate]

    @property
    def raw_count(self) -> int:
        return sum(f.raw for f in self.files)

    @property
    def duplicate_count(self) -> int:
        return sum(f.duplicate for f in self.files)


@dataclass
class ImportOptions:
    rename: str = RENAME_ORIGINAL
    backup_dir: str = ""
    skip_duplicates: bool = True


@dataclass
class ImportResult:
    import_id: int
    copied: int = 0
    skipped: int = 0
    failed: int = 0
    backed_up: int = 0
    cancelled: bool = False
    errors: list[str] = field(default_factory=list)
    photo_ids: list[int] = field(default_factory=list)


Progress = Callable[[int, int, str], None]


def scan(source: str | Path, known_hashes: set[str] | None = None, progress: Progress | None = None,
         cancel: threading.Event | None = None) -> ScanResult:
    """Lists photos under `source` (all subfolders) and marks the ones already in the project."""
    src = Path(source)
    res = ScanResult(src)
    paths: list[Path] = []
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.upper() not in {"MISC", "$RECYCLE.BIN"})
        for name in sorted(files):
            p = Path(root) / name
            if is_photo(p):
                paths.append(p)
    known = set(known_hashes or ())
    seen: set[str] = set()
    for i, p in enumerate(paths, 1):
        if cancel and cancel.is_set():
            break
        try:
            size = p.stat().st_size
            h = quick_hash(p, size)
        except OSError as e:
            res.unreadable.append(f"{p.name}: {e.strerror or e}")
            continue
        dup = h in known or h in seen
        seen.add(h)
        res.files.append(SourceFile(p, size, is_raw(p), h, dup))
        if progress:
            progress(i, len(paths), p.name)
    return res


def _target_name(sf: SourceFile, meta: dict, opts: ImportOptions, project: Project, seq: int) -> str:
    ext = sf.path.suffix
    if opts.rename == RENAME_DATE and meta.get("capture_time"):
        stamp = datetime.fromisoformat(meta["capture_time"]).strftime("%Y-%m-%d_%H%M%S")
        return f"{stamp}_{sf.path.stem}{ext}"
    if opts.rename == RENAME_SEQUENCE:
        from bcp_studio.core.projects import safe_name

        return f"{safe_name(project.name, 50)}_{seq:04d}{ext}"
    return sf.path.name


def _free_path(folder: Path, name: str) -> Path:
    p = folder / name
    if not p.exists():
        return p
    stem, ext = Path(name).stem, Path(name).suffix
    i = 2
    while (p := folder / f"{stem}_{i}{ext}").exists():
        i += 1
    return p


def _safe_copy(src: Path, dst: Path, expected: int) -> None:
    part = dst.with_name(dst.name + ".part")
    try:
        shutil.copy2(src, part)
        if part.stat().st_size != expected:
            raise OSError(f"size check failed ({part.stat().st_size} of {expected} bytes)")
        os.replace(part, dst)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def run_import(catalog: Catalog, project: Project, scan_result: ScanResult, opts: ImportOptions,
               progress: Progress | None = None, cancel: threading.Event | None = None) -> ImportResult:
    files = scan_result.new_files if opts.skip_duplicates else scan_result.files
    dest = project.originals_dir
    dest.mkdir(parents=True, exist_ok=True)
    backup = Path(opts.backup_dir) / Path(project.folder).name / "Originals" if opts.backup_dir else None
    if backup:
        backup.mkdir(parents=True, exist_ok=True)

    import_id = catalog.start_import(project.id, str(scan_result.source), str(backup or ""), len(scan_result.files))
    res = ImportResult(import_id, skipped=len(scan_result.files) - len(files))
    seq = len(catalog.known_hashes(project.id))

    for i, sf in enumerate(files, 1):
        if cancel and cancel.is_set():
            res.cancelled = True
            break
        if progress:
            progress(i - 1, len(files), sf.path.name)
        try:
            meta = read_metadata(sf.path)
            seq += 1
            target = _free_path(dest, _target_name(sf, meta, opts, project, seq))
            _safe_copy(sf.path, target, sf.size)
            pid = catalog.add_photo(
                project.id, import_id, file_path=str(target), original_name=sf.path.name,
                source_path=str(sf.path), file_size=sf.size, quick_hash=sf.hash,
                ext=sf.path.suffix.lower().lstrip("."), is_raw=int(sf.raw), **meta,
            )
            if pid is None:  # same photo arrived twice in one import (e.g. card + its copy)
                target.unlink(missing_ok=True)
                res.skipped += 1
                continue
            res.copied += 1
            res.photo_ids.append(pid)
            if backup:
                try:
                    _safe_copy(sf.path, _free_path(backup, target.name), sf.size)
                    res.backed_up += 1
                except OSError as e:
                    res.errors.append(f"Backup of {sf.path.name} failed: {e}")
                    log.warning("Backup failed for %s: %s", sf.path, e)
        except OSError as e:
            res.failed += 1
            res.errors.append(f"{sf.path.name}: {e.strerror or e}")
            log.warning("Import failed for %s: %s", sf.path, e)

    if progress:
        progress(len(files), len(files), "")
    catalog.finish_import(import_id, copied=res.copied, skipped=res.skipped, failed=res.failed,
                          backed_up=res.backed_up, cancelled=res.cancelled)
    if res.copied:
        p = catalog.project(project.id)
        catalog.update_project(project.id, status="Imported",
                               cover_photo_id=p.cover_photo_id or res.photo_ids[0])
    log.info("Import %s into project %s: %s copied, %s skipped, %s failed, %s backed up%s", import_id, project.id,
             res.copied, res.skipped, res.failed, res.backed_up, " (cancelled)" if res.cancelled else "")
    return res
