"""Checks store.py and vault.py without a window: the day plan moving on, notes, codes, copied texts, Quick view's
list (newest first, search, only the newest copied pictures kept), search, the daily backup, and the PIN lock (wrong
PIN, right PIN, after a restart, change, forgot). Also an old t-notes.db (from before Quick view) opening with it, and
that a copy marked private is never taken for a normal one (Windows).
Uses a temporary folder, never the real t-notes.db.

    .venv\\Scripts\\python.exe tools\\check_store.py
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("T_NOTES_HOME", tempfile.mkdtemp(prefix="tnotes-store-check-"))   # a Mac: a test Keychain key

import store as st  # noqa: E402
import vault as vt  # noqa: E402

failures: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok    " if ok else "FAIL  ") + name + (f"   ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def texts(rows, field="text") -> list:
    return [row[field] for row in rows]


def check_tasks(s: st.Store) -> None:
    a = s.add_task("2026-12-01", "write the plan")
    b = s.add_task("2026-12-01", "done already")
    s.set_task_done(b, True)
    s.add_task("2026-12-02", "old two")
    t = s.add_task("2026-12-03", "today's own")
    check("roll over moves the 2 unfinished tasks", s.roll_over("2026-12-03") == 2)
    rows = s.tasks_for("2026-12-03")
    check("moved tasks come first, oldest first", texts(rows) == ["write the plan", "old two", "today's own"], texts(rows))
    check("they remember their first day", [r["moved_from"] for r in rows] == ["2026-12-01", "2026-12-02", None])
    check("finished tasks stay on their day", texts(s.tasks_for("2026-12-01")) == ["done already"])
    check("a second roll over moves nothing", s.roll_over("2026-12-03") == 0)
    s.roll_over("2026-12-04")
    row = s.task(a)
    check("moving again keeps the first day", row["day"] == "2026-12-04" and row["moved_from"] == "2026-12-01")
    s.move_task(t, "2026-12-05")
    row = s.task(t)
    check("move to another day", row["day"] == "2026-12-05" and row["moved_from"] == "2026-12-03")
    s.move_task(t, "2026-12-03")
    row = s.task(t)
    check("moving back home forgets the move", row["day"] == "2026-12-03" and row["moved_from"] is None)
    new = s.add_task("2026-12-04", "added last")
    check("new tasks go to the end", texts(s.tasks_for("2026-12-04"))[-1] == "added last")
    s.set_task_text(new, "renamed")
    check("edit a task", s.task(new)["text"] == "renamed")
    s.delete_task(new)
    check("delete a task", s.task(new) is None)
    check("search finds tasks on any day", texts(s.search_tasks("PLAN")) == ["write the plan"])


def check_notes_codes_clips(s: st.Store) -> None:
    n1 = s.add_note("Teaser ideas\ncalm piano, 1.5 minutes")
    n2 = s.add_note("سىن ئىدىيەلىرى\nكەچتە پىيادە مېڭىش")
    check("newest note first", [r["id"] for r in s.notes()] == [n2, n1])
    check("note search", [r["id"] for r in s.notes("Piano")] == [n1])
    check("Uyghur note search", [r["id"] for r in s.notes("ئىدىيە")] == [n2])
    s.save_note(n1, "Teaser ideas\ncalm piano, 2 minutes")
    check("save a note", "2 minutes" in s.note(n1)["body"])
    s.delete_note(n2)
    check("delete a note", s.note(n2) is None)

    c1 = s.add_code("Push to GitHub", "git push origin main")
    c2 = s.add_code("Check the GPU", "nvidia-smi")
    check("newest code first", [r["id"] for r in s.codes()] == [c2, c1])
    check("code found by its text", [r["id"] for r in s.codes("origin")] == [c1])
    check("words from name and text together", [r["id"] for r in s.codes("github main")] == [c1])
    s.update_code(c2, "GPU", "nvidia-smi -l 1")
    check("edit a code", s.code(c2)["title"] == "GPU" and s.code(c2)["body"] == "nvidia-smi -l 1")

    for i in range(60):
        s.add_clip(f"copied {i}", 50)
    rows = s.clips()
    check("only the newest 50 copies are kept", len(rows) == 50 and rows[0]["text"] == "copied 59", len(rows))
    check("copying the same text again changes nothing", s.add_clip("copied 59", 50) is False)
    s.add_clip("copied 30", 50)
    rows = s.clips()
    check("an older copy moves to the top, once", rows[0]["text"] == "copied 30"
          and sum(r["text"] == "copied 30" for r in rows) == 1)
    check("clip search", texts(s.clips("COPIED 30")) == ["copied 30"])
    s.delete_clip(rows[0]["id"])
    check("delete one copy", "copied 30" not in texts(s.clips()))


def check_backup(s: st.Store, folder: Path) -> None:
    made = s.backup(folder)
    check("daily backup made", made is not None and made.exists())
    check("only one backup a day", s.backup(folder) is None)
    copy = sqlite3.connect(str(made))
    count = copy.execute("SELECT COUNT(*) FROM clips").fetchone()[0]
    copy.close()
    check("the backup holds the data", count == len(s.clips()), count)
    for i in range(20):
        (folder / f"t-notes-2025-01-{i + 1:02d}.db").write_bytes(b"old")
    made.unlink()
    s.backup(folder)
    check("only the newest 14 backups stay", len(list(folder.glob("t-notes-*.db"))) == 14)
    check("today's backup is one of them", (folder / f"t-notes-{st.today()}.db").exists())


def check_vault(s: st.Store) -> None:
    v = vt.Vault(s)
    check("no PIN at first", not v.has_pin() and not v.is_unlocked())
    v.create("1234")
    check("make a PIN: it is open right away", v.has_pin() and v.is_unlocked())
    secret = "kie-secret-ئاچقۇچ-123"
    k = s.add_code("KIE API key", "", v.encrypt(secret))
    row = s.code(k)
    check("a locked code has no readable text", row["body"] == "" and b"kie" not in bytes(row["locked"]))
    check("a locked code isn't found by its text", s.codes("kie-secret") == [])
    check("a locked code is found by its name", [r["id"] for r in s.codes("KIE")] == [k])
    v.lock()
    check("lock now", not v.is_unlocked())
    try:
        v.decrypt(row["locked"])
        check("locked secrets can't be read", False)
    except PermissionError:
        check("locked secrets can't be read", True)
    check("a wrong PIN is refused", v.unlock("1235") is False and not v.is_unlocked())
    check("the right PIN opens it", v.unlock("1234") and v.decrypt(s.code(k)["locked"]) == secret)
    check("the PIN works after a restart", vt.Vault(s).unlock("1234"))
    started = time.perf_counter()
    vt.Vault(s).unlock("0000")
    took = time.perf_counter() - started
    check("guessing a PIN is slow (scrypt)", took > 0.03, f"{took:.3f} s")
    v.change("98765")
    check("change PIN: the old one stops working", vt.Vault(s).unlock("1234") is False)
    fresh = vt.Vault(s)
    check("change PIN: the new one opens the same secret",
          fresh.unlock("98765") and fresh.decrypt(s.code(k)["locked"]) == secret)
    short = vt.Vault(s, idle_seconds=0.2)
    short.unlock("98765")
    time.sleep(0.3)
    check("it locks itself when not used", not short.is_unlocked())
    check("another key can't open a secret", vt.unprotect(bytes(s.code(k)["locked"]), b"x" * 32) is None)
    plain = s.add_code("Plain one", "echo hi")
    count = fresh.reset()
    check("forgot PIN: locked codes and the PIN go, the rest stays",
          count == 1 and not fresh.has_pin() and s.code(k) is None and s.code(plain) is not None, count)


def check_shots(s: st.Store) -> None:
    saved = s.add_shot(r"C:\Pictures\ET-Notes\ET-Notes 2026-12-18 10.00.00.png", "picture", "saved", 1920, 1080,
                       thumb=b"jpg")
    video = s.add_shot(r"C:\Videos\ET-Notes\ET-Notes 2026-12-18 10.01.00.mp4", "video", "recorded", 1280, 720, 12.5)
    copies = [s.add_shot(f"C:\\quick\\Copied {i}.jpg", "picture", "clipboard", 800, 600, digest=f"d{i}")
              for i in range(5)]
    rows = s.shots()
    check("Quick view lists the newest first", [row["id"] for row in rows] == copies[::-1] + [video, saved])
    check("... and keeps what it is", rows[-1]["width"] == 1920 and bytes(rows[-1]["thumb"]) == b"jpg"
          and s.shot(video)["seconds"] == 12.5 and s.shot(video)["origin"] == "recorded")
    check("search finds files by name and kind", [row["id"] for row in s.shots("mp4")] == [video]
          and [row["id"] for row in s.shots("video")] == [video] and len(s.shots("copied")) == 5)
    check("the newest copied picture's fingerprint", s.newest_copy_digest() == "d4", s.newest_copy_digest())
    extra = s.extra_copies(3)
    check("beyond the newest 3 copies: the 2 oldest copies (never the video or the saved picture)",
          [row["id"] for row in extra] == copies[:2][::-1], str([row["id"] for row in extra]))
    for row in extra:
        s.delete_shot(row["id"])
    check("deleting leaves the rest", len(s.shots()) == 5 and s.shot(copies[0]) is None)


def check_old_file(folder: Path) -> None:
    """A t-notes.db made before Quick view: it opens, keeps its data and gets the new list."""
    path = folder / "old.db"
    db = sqlite3.connect(str(path))
    db.executescript("CREATE TABLE clips (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL, at TEXT NOT NULL);"
                     "INSERT INTO clips (text, at) VALUES ('kept from before', '2026-12-01 10:00:00');"
                     "PRAGMA user_version = 1;")
    db.commit()
    db.close()
    s = st.Store(path)
    check("an older data file opens, keeps its data and gets Quick view's list",
          texts(s.clips()) == ["kept from before"] and s.shots() == [])
    s.close()


def check_private_copies() -> None:
    from PySide6.QtCore import QByteArray, QMimeData
    import tnotes

    class Clipboard(QMimeData):
        """What Windows shows of a copy: its formats, and the data of those that can be read at this moment."""
        def __init__(self, **shown):
            super().__init__()
            self.shown = {f'application/x-qt-windows-mime;value="{name}"': data for name, data in shown.items()}

        def formats(self):
            return list(self.shown)

        def retrieveData(self, name, kind):
            return QByteArray(self.shown[name]) if name in self.shown else None

    history = "CanIncludeInClipboardHistory"
    for what, copy, wanted in (
            ("a normal copy isn't private", Clipboard(Text=b"x"), False),
            ("a copy that may be in the history isn't either", Clipboard(**{history: b"\1\0\0\0"}), False),
            ("one that may not be in the history is", Clipboard(Text=b"x", **{history: b"\0\0\0\0"}), True),
            ("a password manager's copy is", Clipboard(ExcludeClipboardContentFromMonitorProcessing=b""), True),
            ("nothing readable (another program has the clipboard): can't tell", Clipboard(), None),
            ("a mark that can't be read: can't tell", Clipboard(Text=b"x", **{history: b""}), None)):
        seen = tnotes.is_private(copy)
        check(f"private copies: {what}", seen is wanted, f"{seen}, not {wanted}")


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        s = st.Store(folder / "t-notes.db")
        check_tasks(s)
        check_notes_codes_clips(s)
        check_shots(s)
        check_old_file(folder)
        check_backup(s, folder / "backups")
        if vt.AVAILABLE:
            check_vault(s)
        s.close()
        reopened = st.Store(folder / "t-notes.db")
        check("everything is still there after reopening", len(reopened.clips()) > 0 and len(reopened.notes()) == 1)
        reopened.close()
    if sys.platform == "win32":
        check_private_copies()
    if vt.IS_MAC:
        vt.forget_mac_key()                       # the test's own Keychain key goes again
    print()
    print("all good" if not failures else f"{len(failures)} failed: {', '.join(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
