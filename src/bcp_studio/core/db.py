"""SQLite catalog. One database for the whole app (projects + photos + import history).
Photos themselves stay as files in each project's folder; the catalog only describes them.

Threading: each thread opens its own `Catalog` on the same file (WAL mode allows readers while one writer works)."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator

from bcp_studio.core import paths

SCHEMA_VERSION = 2

MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE projects (
        id            INTEGER PRIMARY KEY,
        name          TEXT NOT NULL,
        client        TEXT NOT NULL DEFAULT '',
        shoot_type    TEXT NOT NULL DEFAULT 'Wedding',
        shoot_date    TEXT NOT NULL DEFAULT '',
        location      TEXT NOT NULL DEFAULT '',
        notes         TEXT NOT NULL DEFAULT '',
        folder        TEXT NOT NULL,
        status        TEXT NOT NULL DEFAULT 'New',
        cover_photo_id INTEGER,
        created_at    TEXT NOT NULL,
        updated_at    TEXT NOT NULL,
        archived      INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE photos (
        id            INTEGER PRIMARY KEY,
        project_id    INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        file_path     TEXT NOT NULL,
        original_name TEXT NOT NULL,
        source_path   TEXT NOT NULL DEFAULT '',
        file_size     INTEGER NOT NULL,
        quick_hash    TEXT NOT NULL,
        ext           TEXT NOT NULL,
        is_raw        INTEGER NOT NULL DEFAULT 0,
        capture_time  TEXT,
        camera        TEXT,
        lens          TEXT,
        iso           INTEGER,
        shutter       TEXT,
        aperture      REAL,
        focal_length  REAL,
        width         INTEGER,
        height        INTEGER,
        orientation   INTEGER NOT NULL DEFAULT 1,
        rating        INTEGER NOT NULL DEFAULT 0,
        flag          INTEGER NOT NULL DEFAULT 0,
        color_label   TEXT NOT NULL DEFAULT '',
        thumb_status  INTEGER NOT NULL DEFAULT 0,
        imported_at   TEXT NOT NULL,
        import_id     INTEGER,
        UNIQUE(project_id, quick_hash)
    );
    CREATE INDEX idx_photos_project ON photos(project_id, capture_time);
    CREATE INDEX idx_photos_thumb ON photos(thumb_status);
    CREATE TABLE imports (
        id          INTEGER PRIMARY KEY,
        project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        source      TEXT NOT NULL,
        backup_dir  TEXT NOT NULL DEFAULT '',
        started_at  TEXT NOT NULL,
        finished_at TEXT,
        found       INTEGER NOT NULL DEFAULT 0,
        copied      INTEGER NOT NULL DEFAULT 0,
        skipped     INTEGER NOT NULL DEFAULT 0,
        failed      INTEGER NOT NULL DEFAULT 0,
        backed_up   INTEGER NOT NULL DEFAULT 0,
        cancelled   INTEGER NOT NULL DEFAULT 0
    );
    """,
    2: """
    CREATE TABLE ai_analysis (
        photo_id       INTEGER PRIMARY KEY REFERENCES photos(id) ON DELETE CASCADE,
        version        INTEGER NOT NULL,
        sharpness      REAL,
        face_sharpness REAL,
        brightness     REAL,
        clipped_high   REAL,
        clipped_low    REAL,
        faces          INTEGER NOT NULL DEFAULT 0,
        eyes_closed    INTEGER NOT NULL DEFAULT 0,
        eyes_checked   INTEGER NOT NULL DEFAULT 0,
        smile          REAL,
        dhash          TEXT,
        group_id       INTEGER,
        group_size     INTEGER NOT NULL DEFAULT 1,
        is_best        INTEGER NOT NULL DEFAULT 0,
        score          REAL,
        suggestion     TEXT NOT NULL DEFAULT '',
        reasons        TEXT NOT NULL DEFAULT '',
        confidence     REAL,
        analysed_at    TEXT NOT NULL
    );
    CREATE INDEX idx_ai_group ON ai_analysis(group_id)
    """,
}

# thumbnail states
THUMB_PENDING, THUMB_DONE, THUMB_FAILED = 0, 1, 2


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Project:
    id: int
    name: str
    client: str
    shoot_type: str
    shoot_date: str
    location: str
    notes: str
    folder: str
    status: str
    cover_photo_id: int | None
    created_at: str
    updated_at: str
    archived: int
    photo_count: int = 0
    raw_count: int = 0
    total_bytes: int = 0

    @property
    def originals_dir(self) -> Path:
        return Path(self.folder) / "Originals"


@dataclass
class Photo:
    id: int
    project_id: int
    file_path: str
    original_name: str
    file_size: int
    ext: str
    is_raw: int
    capture_time: str | None
    camera: str | None
    lens: str | None
    iso: int | None
    shutter: str | None
    aperture: float | None
    focal_length: float | None
    width: int | None
    height: int | None
    orientation: int
    rating: int
    flag: int
    color_label: str
    thumb_status: int


_PHOTO_COLS = ", ".join(Photo.__dataclass_fields__.keys())


class Catalog:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else paths.data_dir() / "catalog.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self._lock = threading.RLock()
        self._migrate()

    def close(self) -> None:
        self.conn.close()

    # --- schema ------------------------------------------------------
    def _migrate(self) -> None:
        ver = self.conn.execute("PRAGMA user_version").fetchone()[0]
        for v in range(ver + 1, SCHEMA_VERSION + 1):
            with self.tx() as c:  # each migration is all-or-nothing
                for stmt in _split_sql(MIGRATIONS[v]):
                    c.execute(stmt)
                c.execute(f"PRAGMA user_version={v}")

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
                self.conn.execute("COMMIT")
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise

    # --- projects ----------------------------------------------------
    def add_project(self, *, name: str, folder: str, client: str = "", shoot_type: str = "Wedding",
                    shoot_date: str = "", location: str = "", notes: str = "") -> int:
        t = now_iso()
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO projects(name, client, shoot_type, shoot_date, location, notes, folder, status,"
                " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (name, client, shoot_type, shoot_date, location, notes, folder, "New", t, t),
            )
            return cur.lastrowid

    def _project_query(self, where: str = "", args: tuple = ()) -> list[Project]:
        rows = self.conn.execute(
            f"""SELECT p.*, COUNT(ph.id) AS photo_count, COALESCE(SUM(ph.is_raw),0) AS raw_count,
                       COALESCE(SUM(ph.file_size),0) AS total_bytes
                FROM projects p LEFT JOIN photos ph ON ph.project_id = p.id
                {where} GROUP BY p.id ORDER BY COALESCE(NULLIF(p.shoot_date,''), p.created_at) DESC, p.id DESC""",
            args,
        ).fetchall()
        return [Project(**dict(r)) for r in rows]

    def projects(self, include_archived: bool = False) -> list[Project]:
        return self._project_query("" if include_archived else "WHERE p.archived = 0")

    def project(self, project_id: int) -> Project | None:
        r = self._project_query("WHERE p.id = ?", (project_id,))
        return r[0] if r else None

    def update_project(self, project_id: int, **fields) -> None:
        allowed = {"name", "client", "shoot_type", "shoot_date", "location", "notes", "status", "cover_photo_id", "archived"}
        bad = set(fields) - allowed
        if bad:
            raise ValueError(f"Unknown project fields: {bad}")
        if not fields:
            return
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self.tx() as c:
            c.execute(f"UPDATE projects SET {sets}, updated_at = ? WHERE id = ?", (*fields.values(), now_iso(), project_id))

    def delete_project_record(self, project_id: int) -> None:
        """Removes the project from the catalog only. Files on disk are never deleted by the app."""
        with self.tx() as c:
            c.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    # --- photos ------------------------------------------------------
    def known_hashes(self, project_id: int) -> set[str]:
        return {r[0] for r in self.conn.execute("SELECT quick_hash FROM photos WHERE project_id = ?", (project_id,))}

    def add_photo(self, project_id: int, import_id: int | None, **f) -> int | None:
        cols = ["project_id", "import_id", "imported_at", *f.keys()]
        vals = [project_id, import_id, now_iso(), *f.values()]
        with self.tx() as c:
            cur = c.execute(
                f"INSERT OR IGNORE INTO photos({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", vals
            )
            return cur.lastrowid if cur.rowcount else None

    def photos(self, project_id: int) -> list[Photo]:
        rows = self.conn.execute(
            f"SELECT {_PHOTO_COLS} FROM photos WHERE project_id = ? ORDER BY COALESCE(capture_time, ''), original_name",
            (project_id,),
        ).fetchall()
        return [Photo(**dict(r)) for r in rows]

    def photo(self, photo_id: int) -> Photo | None:
        r = self.conn.execute(f"SELECT {_PHOTO_COLS} FROM photos WHERE id = ?", (photo_id,)).fetchone()
        return Photo(**dict(r)) if r else None

    def pending_thumbs(self, project_id: int | None = None, limit: int = 500) -> list[Photo]:
        q = f"SELECT {_PHOTO_COLS} FROM photos WHERE thumb_status = ?"
        args: list = [THUMB_PENDING]
        if project_id is not None:
            q += " AND project_id = ?"
            args.append(project_id)
        q += " ORDER BY project_id, COALESCE(capture_time,''), id LIMIT ?"
        args.append(limit)
        return [Photo(**dict(r)) for r in self.conn.execute(q, args).fetchall()]

    # --- culling marks (rating, pick/reject flag, colour label) --------
    MARK_FIELDS = {"rating", "flag", "color_label"}

    def set_marks(self, photo_ids: list[int], field: str, value) -> dict[int, object]:
        """Sets one mark on many photos in one transaction. Returns the previous values (for undo)."""
        if field not in self.MARK_FIELDS:
            raise ValueError(f"Not a mark field: {field}")
        if not photo_ids:
            return {}
        q = ",".join("?" * len(photo_ids))
        before = {r[0]: r[1] for r in self.conn.execute(f"SELECT id, {field} FROM photos WHERE id IN ({q})", photo_ids)}
        with self.tx() as c:
            c.execute(f"UPDATE photos SET {field} = ? WHERE id IN ({q})", (value, *photo_ids))
        return before

    def restore_marks(self, field: str, values: dict[int, object]) -> None:
        if field not in self.MARK_FIELDS:
            raise ValueError(f"Not a mark field: {field}")
        with self.tx() as c:
            c.executemany(f"UPDATE photos SET {field} = ? WHERE id = ?", [(v, k) for k, v in values.items()])

    def set_thumb_status(self, photo_id: int, status: int) -> None:
        with self.tx() as c:
            c.execute("UPDATE photos SET thumb_status = ? WHERE id = ?", (status, photo_id))

    # --- imports -----------------------------------------------------
    def start_import(self, project_id: int, source: str, backup_dir: str, found: int) -> int:
        with self.tx() as c:
            return c.execute(
                "INSERT INTO imports(project_id, source, backup_dir, started_at, found) VALUES (?,?,?,?,?)",
                (project_id, source, backup_dir, now_iso(), found),
            ).lastrowid

    def finish_import(self, import_id: int, *, copied: int, skipped: int, failed: int, backed_up: int, cancelled: bool) -> None:
        with self.tx() as c:
            c.execute(
                "UPDATE imports SET finished_at=?, copied=?, skipped=?, failed=?, backed_up=?, cancelled=? WHERE id=?",
                (now_iso(), copied, skipped, failed, backed_up, int(cancelled), import_id),
            )

    # --- AI analysis ---------------------------------------------------
    AI_COLS = ["version", "sharpness", "face_sharpness", "brightness", "clipped_high", "clipped_low", "faces",
               "eyes_closed", "eyes_checked", "smile", "dhash", "group_id", "group_size", "is_best", "score",
               "suggestion", "reasons", "confidence"]

    def save_analysis(self, photo_id: int, data: dict) -> None:
        cols = [c for c in self.AI_COLS if c in data]
        with self.tx() as c:
            c.execute(
                f"INSERT INTO ai_analysis(photo_id, analysed_at, {', '.join(cols)}) VALUES (?, ?, {', '.join('?' * len(cols))})"
                f" ON CONFLICT(photo_id) DO UPDATE SET analysed_at = excluded.analysed_at, "
                + ", ".join(f"{k} = excluded.{k}" for k in cols),
                (photo_id, now_iso(), *[data[k] for k in cols]),
            )

    def save_decisions(self, rows: list[dict]) -> None:
        """Bulk update of the project-level results (groups, best, suggestion)."""
        keys = ["group_id", "group_size", "is_best", "score", "suggestion", "reasons", "confidence"]
        with self.tx() as c:
            c.executemany(
                f"UPDATE ai_analysis SET {', '.join(f'{k} = ?' for k in keys)} WHERE photo_id = ?",
                [tuple(r[k] for k in keys) + (r["photo_id"],) for r in rows],
            )

    def analyses(self, project_id: int) -> dict[int, dict]:
        rows = self.conn.execute(
            "SELECT a.* FROM ai_analysis a JOIN photos p ON p.id = a.photo_id WHERE p.project_id = ?", (project_id,)
        ).fetchall()
        return {r["photo_id"]: dict(r) for r in rows}

    def unanalysed(self, project_id: int, version: int) -> list[Photo]:
        rows = self.conn.execute(
            f"SELECT {', '.join('p.' + c for c in Photo.__dataclass_fields__)} FROM photos p"
            " LEFT JOIN ai_analysis a ON a.photo_id = p.id"
            " WHERE p.project_id = ? AND (a.photo_id IS NULL OR a.version < ?)"
            " ORDER BY COALESCE(p.capture_time, ''), p.original_name",
            (project_id, version),
        ).fetchall()
        return [Photo(**dict(r)) for r in rows]

    # --- dashboard ---------------------------------------------------
    def stats(self) -> dict:
        r = self.conn.execute(
            "SELECT (SELECT COUNT(*) FROM projects WHERE archived = 0) AS projects,"
            " (SELECT COUNT(*) FROM photos) AS photos,"
            " (SELECT COUNT(*) FROM photos WHERE thumb_status = 0) AS pending_thumbs,"
            " (SELECT COUNT(*) FROM ai_analysis) AS analysed"
        ).fetchone()
        return dict(r)


def _split_sql(script: str) -> list[str]:
    return [s.strip() for s in script.split(";") if s.strip()]
