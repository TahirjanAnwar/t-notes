"""Everything ET-Notes keeps, in one SQLite file (t-notes.db): the day plans, notes, codes, copied texts, and what
Quick view lists (the pictures, videos and GIFs themselves are files: this keeps where they are and a little picture
of each).

Every change is written at once. Once a day a copy of the file goes into backups\\ and the last 14 copies are kept.
Only the window thread uses the store, so there is no locking.
"""
from __future__ import annotations

import datetime as dt
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    day         TEXT NOT NULL,              -- YYYY-MM-DD: the day it is planned for
    text        TEXT NOT NULL,
    done        INTEGER NOT NULL DEFAULT 0,
    position    REAL NOT NULL DEFAULT 0,
    moved_from  TEXT,                       -- the day it was first planned for, when it moved on
    created_at  TEXT NOT NULL,
    done_at     TEXT
);
CREATE INDEX IF NOT EXISTS tasks_by_day ON tasks(day);
CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    body        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS codes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL DEFAULT '',
    body        TEXT NOT NULL DEFAULT '',   -- empty when the code is locked
    locked      BLOB,                       -- the code, encrypted (see vault.py), when it is locked
    position    REAL NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clips (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    text        TEXT NOT NULL,
    at          TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shots (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    path        TEXT NOT NULL,              -- the file: a picture, a video or a GIF
    kind        TEXT NOT NULL,              -- picture, video or gif
    origin      TEXT NOT NULL,              -- saved or copied (in draw mode), recorded, or clipboard (copied anywhere)
    width       INTEGER NOT NULL DEFAULT 0,
    height      INTEGER NOT NULL DEFAULT 0,
    seconds     REAL NOT NULL DEFAULT 0,    -- how long a video or GIF is
    digest      TEXT NOT NULL DEFAULT '',   -- a copied picture's fingerprint: the same one copied again is kept once
    thumb       BLOB,                       -- the little picture Quick view shows
    at          TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key         TEXT PRIMARY KEY,
    value
);
"""
BACKUPS_KEPT = 14


def now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today() -> str:
    return dt.date.today().isoformat()


def matches(text: str, query: str) -> bool:
    """True when every word of the query is somewhere in the text (capitals don't matter)."""
    text = (text or "").casefold()
    return all(word in text for word in (query or "").casefold().split())


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(str(path), isolation_level=None)     # autocommit: each change is saved at once
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        if self.db.execute("PRAGMA user_version").fetchone()[0] < 1:
            self.db.execute("PRAGMA user_version = 1")

    def close(self) -> None:
        self.db.close()

    @contextmanager
    def transaction(self):
        """Several changes that must happen together, or not at all."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def _value(self, sql: str, args=()):
        row = self.db.execute(sql, args).fetchone()
        return row[0] if row else None

    # ---------------------------------------------------------------- the day plan
    def tasks_for(self, day: str) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM tasks WHERE day = ? ORDER BY position, id", (day,)).fetchall()

    def search_tasks(self, query: str) -> list[sqlite3.Row]:
        rows = self.db.execute("SELECT * FROM tasks ORDER BY day DESC, position, id").fetchall()
        return [row for row in rows if matches(row["text"], query)]

    def task(self, task_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()

    def _end_of(self, day: str) -> float:
        return (self._value("SELECT MAX(position) FROM tasks WHERE day = ?", (day,)) or 0) + 1

    def add_task(self, day: str, text: str) -> int:
        return self.db.execute("INSERT INTO tasks (day, text, position, created_at) VALUES (?, ?, ?, ?)",
                               (day, text, self._end_of(day), now())).lastrowid

    def set_task_done(self, task_id: int, done: bool) -> None:
        self.db.execute("UPDATE tasks SET done = ?, done_at = ? WHERE id = ?",
                        (1 if done else 0, now() if done else None, task_id))

    def set_task_text(self, task_id: int, text: str) -> None:
        self.db.execute("UPDATE tasks SET text = ? WHERE id = ?", (text, task_id))

    def delete_task(self, task_id: int) -> None:
        self.db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    def move_task(self, task_id: int, day: str) -> None:
        """Puts a task at the end of another day. It remembers the day it was first planned for."""
        task = self.task(task_id)
        if task is None or task["day"] == day:
            return
        first = task["moved_from"] or task["day"]
        self.db.execute("UPDATE tasks SET day = ?, position = ?, moved_from = ? WHERE id = ?",
                        (day, self._end_of(day), None if first == day else first, task_id))

    def roll_over(self, day: str) -> int:
        """Moves every unfinished task of the days before `day` to the top of `day`, oldest first.
        Returns how many moved."""
        with self.transaction():
            rows = self.db.execute("SELECT id FROM tasks WHERE day < ? AND done = 0 ORDER BY day, position, id",
                                   (day,)).fetchall()
            if not rows:
                return 0
            top = self._value("SELECT MIN(position) FROM tasks WHERE day = ?", (day,))
            top = 1 if top is None else top
            for index, row in enumerate(rows):
                self.db.execute("UPDATE tasks SET moved_from = COALESCE(moved_from, day), day = ?, position = ? "
                                "WHERE id = ?", (day, top - len(rows) + index, row["id"]))
            return len(rows)

    # ---------------------------------------------------------------- notes
    def notes(self, query: str = "") -> list[sqlite3.Row]:
        rows = self.db.execute("SELECT * FROM notes ORDER BY updated_at DESC, id DESC").fetchall()
        return [row for row in rows if matches(row["body"], query)]

    def note(self, note_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()

    def add_note(self, body: str = "") -> int:
        stamp = now()
        return self.db.execute("INSERT INTO notes (body, created_at, updated_at) VALUES (?, ?, ?)",
                               (body, stamp, stamp)).lastrowid

    def save_note(self, note_id: int, body: str) -> None:
        self.db.execute("UPDATE notes SET body = ?, updated_at = ? WHERE id = ? AND body != ?",
                        (body, now(), note_id, body))

    def delete_note(self, note_id: int) -> None:
        self.db.execute("DELETE FROM notes WHERE id = ?", (note_id,))

    # ---------------------------------------------------------------- codes
    def codes(self, query: str = "") -> list[sqlite3.Row]:
        """Newest first. A locked code is found by its name only: its text stays encrypted."""
        rows = self.db.execute("SELECT * FROM codes ORDER BY position DESC, id DESC").fetchall()
        return [row for row in rows
                if matches(row["title"] if row["locked"] is not None else row["title"] + "\n" + row["body"], query)]

    def code(self, code_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM codes WHERE id = ?", (code_id,)).fetchone()

    def add_code(self, title: str, body: str, locked: bytes | None = None) -> int:
        stamp = now()
        position = (self._value("SELECT MAX(position) FROM codes") or 0) + 1
        return self.db.execute("INSERT INTO codes (title, body, locked, position, created_at, updated_at) "
                               "VALUES (?, ?, ?, ?, ?, ?)",
                               (title, "" if locked is not None else body, locked, position, stamp, stamp)).lastrowid

    def update_code(self, code_id: int, title: str, body: str, locked: bytes | None = None) -> None:
        self.db.execute("UPDATE codes SET title = ?, body = ?, locked = ?, updated_at = ? WHERE id = ?",
                        (title, "" if locked is not None else body, locked, now(), code_id))

    def delete_code(self, code_id: int) -> None:
        self.db.execute("DELETE FROM codes WHERE id = ?", (code_id,))

    def locked_codes(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT id, locked FROM codes WHERE locked IS NOT NULL").fetchall()

    def set_locked(self, code_id: int, locked: bytes) -> None:
        self.db.execute("UPDATE codes SET locked = ?, body = '' WHERE id = ?", (locked, code_id))

    def delete_locked_codes(self) -> int:
        return self.db.execute("DELETE FROM codes WHERE locked IS NOT NULL").rowcount

    # ---------------------------------------------------------------- copied texts
    def clips(self, query: str = "") -> list[sqlite3.Row]:
        rows = self.db.execute("SELECT * FROM clips ORDER BY id DESC").fetchall()
        return [row for row in rows if matches(row["text"], query)]

    def add_clip(self, text: str, limit: int) -> bool:
        """Puts a copied text on top of the list (once: an older copy of the same text goes) and keeps the
        newest `limit`. False when it already is on top."""
        newest = self.db.execute("SELECT text FROM clips ORDER BY id DESC LIMIT 1").fetchone()
        if newest is not None and newest["text"] == text:
            return False
        with self.transaction():
            self.db.execute("DELETE FROM clips WHERE text = ?", (text,))
            self.db.execute("INSERT INTO clips (text, at) VALUES (?, ?)", (text, now()))
            self.db.execute("DELETE FROM clips WHERE id NOT IN (SELECT id FROM clips ORDER BY id DESC LIMIT ?)",
                            (max(1, int(limit)),))
        return True

    def delete_clip(self, clip_id: int) -> None:
        self.db.execute("DELETE FROM clips WHERE id = ?", (clip_id,))

    def clear_clips(self) -> None:
        self.db.execute("DELETE FROM clips")

    # ---------------------------------------------------------------- Quick view
    COPIES = ("copied", "clipboard")            # files ET-Notes made itself, of copied pictures

    def shots(self, query: str = "") -> list[sqlite3.Row]:
        rows = self.db.execute("SELECT * FROM shots ORDER BY id DESC").fetchall()
        return [row for row in rows if matches(f"{Path(row['path']).name} {row['kind']}", query)]

    def shot(self, shot_id: int) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM shots WHERE id = ?", (shot_id,)).fetchone()

    def add_shot(self, path: str, kind: str, origin: str, width: int = 0, height: int = 0, seconds: float = 0.0,
                 digest: str = "", thumb: bytes | None = None) -> int:
        return self.db.execute("INSERT INTO shots (path, kind, origin, width, height, seconds, digest, thumb, at) "
                               "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                               (str(path), kind, origin, int(width), int(height), float(seconds), digest, thumb,
                                now())).lastrowid

    def newest_copy_digest(self) -> str:
        return self._value("SELECT digest FROM shots WHERE origin = 'clipboard' ORDER BY id DESC LIMIT 1") or ""

    def extra_copies(self, keep: int) -> list[sqlite3.Row]:
        """The copied pictures beyond the newest `keep` (videos and saved pictures are never counted)."""
        return self.db.execute("SELECT * FROM shots WHERE origin IN (?, ?) ORDER BY id DESC LIMIT -1 OFFSET ?",
                               (*self.COPIES, max(0, int(keep)))).fetchall()

    def delete_shot(self, shot_id: int) -> None:
        self.db.execute("DELETE FROM shots WHERE id = ?", (shot_id,))

    # ---------------------------------------------------------------- settings that belong to the data
    def get_meta(self, key: str):
        return self._value("SELECT value FROM meta WHERE key = ?", (key,))

    def set_meta(self, key: str, value) -> None:
        self.db.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (key, value))

    def delete_meta(self, key: str) -> None:
        self.db.execute("DELETE FROM meta WHERE key = ?", (key,))

    # ---------------------------------------------------------------- the daily copy
    def backup(self, folder: Path, keep: int = BACKUPS_KEPT) -> Path | None:
        """Copies the whole file to folder\\t-notes-YYYY-MM-DD.db, once a day, and removes the oldest copies.
        Returns the new copy, or None when today's copy already exists."""
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"t-notes-{today()}.db"
        if target.exists():
            return None
        partial = target.with_suffix(".part")
        copy = sqlite3.connect(str(partial))
        try:
            self.db.backup(copy)
        finally:
            copy.close()
        os.replace(partial, target)
        for old in sorted(folder.glob("t-notes-*.db"))[:-keep]:
            try:
                old.unlink()
            except OSError:
                pass
        return target
