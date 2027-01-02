"""ET-Notes - your day plan, notes, screenshots, clipboard and codes in one small window.

Press Ctrl+Alt+N in any program and ET-Notes opens, with these panels:
  Today       the plan for the day as a checklist; what isn't done moves to the next day by itself
  Notes       quick notes that save themselves; Ctrl + the mouse wheel makes the text bigger or smaller (as Notepad)
  Quick view  draw mode's pictures, videos and GIFs, and pictures copied anywhere (Win+Shift+S), each with a little
              picture of it: open it, copy it, show it in its folder, or move it to the Recycle Bin
  Clipboard   the last texts you copied (Ctrl+C), to copy again or to keep in Codes
  Codes       commands and code to copy with one click; secret ones (passwords, API keys) locked with a PIN. It is
              closed at first: the ⋯ menu opens it, as a window of its own
Every panel moves (Qt's dock widgets): drag its title to another place in the window, onto another panel (they
become tabs) or out of the window (a window of its own); close it, and open it again from the ⋯ menu. The layout
can be saved as a workspace with a name, to switch between layouts.
Ctrl+Alt+D (or the pen button) is draw mode: drawing and typing on the screen or on a board, to show something; its
area tool copies or saves just one part, its mouse button gives the normal mouse back while the drawing and the bar
stay, its house button opens ET-Notes, and its record and GIF buttons record a video, or a GIF of up to 5 seconds, of
the screen or the area (draw.py, record.py). Pictures are saved as PNG, JPG or whichever is smaller (pictures.py).

It waits in the tray (near the clock) and keeps everything on this PC, in %APPDATA%\\T-Notes\\t-notes.db, with a
copy each day in backups\\. Run it with  .venv\\Scripts\\pythonw.exe tnotes.py [--tray]; setup.cmd builds the small
T-Notes.exe launcher and puts it on the desktop and in the Start menu. The ET-Notes.exe for downloads is different:
tnotes.spec (tools\\build_exe.cmd) packs everything into that one file, so it runs without Python.
New versions install themselves (see "updates" below). For that ET-Notes starts the new version with --check first, to
see that it runs here, and then with --updated and where its window was (--tray, --minimized or --behind).
Test helpers: --screenshot DIR (pictures of the window in every language with sample data; needs T_NOTES_HOME),
T_NOTES_HOME=DIR (data, settings and log in another folder), T_NOTES_TEST=1 (test commands over the local socket).
"""
from __future__ import annotations

import ctypes
import datetime as dt
import functools
import getpass
import hashlib
import html
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import unicodedata
from pathlib import Path

APP_NAME = "ET-Notes"
OLD_NAME = "T-Notes"              # the name until 1.6.0: the data folder and the start-with-Windows entry keep it
STARTER = "T-Notes.exe"           # a copy from GitHub: the small starter setup.cmd builds (setup.cmd, launcher/)
APP_ID = "TProduction.TNotes"
VERSION = "1.9.2"
IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
FROZEN = bool(getattr(sys, "frozen", False))          # the built ET-Notes.exe / ET-Notes.app (tnotes.spec)
APP_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
RESOURCES = Path(getattr(sys, "_MEIPASS", APP_DIR))   # the texts and the icon: inside the built app when frozen


def default_home() -> Path:
    """%APPDATA%\\T-Notes on Windows, ~/Library/Application Support/T-Notes on a Mac: the folder keeps the old name,
    so the notes, codes and settings of T-Notes are simply there after the update to ET-Notes."""
    if IS_MAC:
        return Path.home() / "Library" / "Application Support" / OLD_NAME
    return Path(os.environ.get("APPDATA") or Path.home()) / OLD_NAME


HOME = Path(os.environ["T_NOTES_HOME"]).resolve() if os.environ.get("T_NOTES_HOME") else default_home()
DB_PATH = HOME / "t-notes.db"
SETTINGS_PATH = HOME / "settings.json"
LOG_PATH = HOME / "t-notes.log"
BACKUP_DIR = HOME / "backups"
ICON_PATH = RESOURCES / "assets" / ("t-notes.ico" if IS_WINDOWS else "t-notes.png")
TEST = os.environ.get("T_NOTES_TEST") == "1"
CAN_AUTOSTART = (IS_WINDOWS or IS_MAC) and not os.environ.get("T_NOTES_HOME")   # test copies never touch it
SERVER_NAME = "T-Notes-" + hashlib.sha1(f"{getpass.getuser()}|{HOME}".lower().encode()).hexdigest()[:12]

from PySide6.QtCore import (QByteArray, QDate, QLocale, QMimeData, QObject, QPoint, QPointF, QRect, QRectF, QSize,
                            QStandardPaths, QTimer, QUrl, Qt, Signal, qInstallMessageHandler)
from PySide6.QtGui import (QActionGroup, QColor, QCursor, QDesktopServices, QFont, QFontDatabase, QGuiApplication,
                           QIcon, QImage, QImageReader, QKeySequence, QLinearGradient, QPainter, QPalette, QPen,
                           QPixmap, QPolygonF, QShortcut, QSyntaxHighlighter, QTextCharFormat)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QDockWidget, QFrame, QHBoxLayout, QKeySequenceEdit,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QPlainTextEdit,
                               QPushButton, QScrollArea, QSizePolicy, QSplitter, QSystemTrayIcon, QTabWidget,
                               QTextEdit, QToolButton, QVBoxLayout, QWidget)

import draw
import icons
import pictures
import record
import store as st
import vault as vt

if IS_MAC:
    import mackeys as keys     # Carbon shortcuts, AppKit windows and focus
else:
    import winkeys as keys     # RegisterHotKey, Win32 windows and focus

LANGUAGE_ORDER = ["en", "ug", "tr", "ar", "nl"]
RTL_LANGUAGES = {"ug", "ar"}
QT_LOCALES = {"en": "en_GB", "ug": "ug_CN", "tr": "tr_TR", "ar": "ar_EG", "nl": "nl_NL"}
UYGHUR_FONTS = ["UKIJ Tuz Tom", "ALKATIP Basma Tom", "Microsoft Uighur"]
UYGHUR_LETTERS = re.compile("[ەۆۇۈۋېڭھ]")   # letters only Uyghur uses
_ARABIC = "؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿"
ARABIC_RUN = re.compile(f"[{_ARABIC}](?:[{_ARABIC}\\s\\d.,!?:;()«»\\-]*[{_ARABIC}])?")
UI_FAMILY = "Segoe UI" if IS_WINDOWS else ""      # a Mac: its own system font
SIZE_SCALE = 1.3 if IS_MAC else 1.0   # macOS counts 72 points per inch, Windows 96: the same text looks smaller there
GLYPH_FAMILIES = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]
MONO_FAMILIES = ["Cascadia Mono", "Consolas", "Menlo", "Monaco", "Courier New"]
DEFAULTS = {"language": "ug", "shortcut": "Ctrl+Alt+N", "keep_copies": True, "clip_limit": 50, "on_top": False,
            "geometry": "", "splits": {}, "expanded": "", "autostart_done": False,
            "draw_shortcut": "Ctrl+Alt+D", "draw": {}, "draw_hint_done": False, "note_zoom": 100,
            "picture_type": "png", "panels": "", "workspaces": {}, "workspace": "", "updated_to": "", "open_note": None}
NOTE_SIZE = 11.0                  # the text of a note at 100 %
ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 10, 500, 10    # Ctrl + the mouse wheel in a note, as in Notepad
HOTKEY_OPEN, HOTKEY_DRAW = 1, 2            # the two system-wide shortcuts, by their setting
HOTKEYS = {"shortcut": HOTKEY_OPEN, "draw_shortcut": HOTKEY_DRAW}
CLIP_MAX_CHARS = 200_000
SECRET_CLEAR_MS = 30_000          # a copied secret leaves the clipboard after 30 seconds
SECRET_SHOW_MS = 20_000           # a shown secret hides itself again
COPIED_MS = 1500
SEARCH_PAUSE_MS = 150
BLUE, LIGHT_BLUE, GREEN, GREY, WHITE = "#0099ff", "#66c2ff", "#8fd19e", "#c9cbd3", "#ffffff"
G = {"calendar": "", "note": "", "code": "", "clipboard": "", "search": "",
     "pin": "", "more": "", "add": "", "delete": "", "copy": "", "view": "",
     "lock": "", "unlock": "", "expand": "", "collapse": "", "left": "",
     "right": "", "close": "", "save": "", "check": ""}
G["update"] = ""         # Sync: the blue button when a new version is ready
G["draw"] = ""           # a pen drawing a line: draw mode
G["quick"] = "\ueb9f"          # Photo2: Quick view
G["folder"] = "\ued25"         # OpenFolderHorizontal: show it in its folder
G["popout"] = "\ue8a7"         # OpenInNewWindow: a panel in a window of its own
G["popin"] = "\ue944"          # ... and back into ET-Notes' window
G["panels"] = "\uf0e2"         # GridView: the panels and workspaces
LTR, RTL = Qt.LayoutDirection.LeftToRight, Qt.LayoutDirection.RightToLeft


# ---------------------------------------------------------------- logging and settings

def log(text: str) -> None:
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text}\n")
    except OSError:
        pass
    if sys.stderr:
        try:
            print(text, file=sys.stderr)
        except (OSError, UnicodeError):
            pass


def start_log() -> None:
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > 512_000:
            LOG_PATH.unlink()
    except OSError:
        pass
    log(f"{APP_NAME} {VERSION} starting")
    qInstallMessageHandler(lambda mode, context, message: log(f"Qt: {message}"))
    sys.excepthook = lambda kind, value, tb: log("".join(traceback.format_exception(kind, value, tb)))


class Settings:
    """settings.json in the data folder. Writes are bundled, so moving the window doesn't hammer the disk."""

    def __init__(self, path: Path):
        self.path = path
        self.data = dict(DEFAULTS)
        self.saved: set = set()          # the settings settings.json already had (a first start has none)
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.data.update(loaded)
                self.saved = set(loaded)
        except (OSError, ValueError):
            pass
        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self.save_now)

    def get(self, key):
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key, value) -> None:
        if self.data.get(key) != value:
            self.data[key] = value
            self._timer.start()

    def save_now(self) -> None:
        self._timer.stop()
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as error:
            log(f"settings not saved: {error}")


def system_language(available) -> str:
    """The language the computer shows itself in (Windows' display language), when ET-Notes has it: Uyghur, Arabic,
    Turkish, Dutch or English. Any other language gets English."""
    for name in QLocale.system().uiLanguages():          # e.g. ["ug-CN", "en-US"], the first is the one in use
        code = name.replace("_", "-").split("-")[0].lower()
        if code in available:
            return code
    return "en"


# ---------------------------------------------------------------- start with Windows (or at a Mac's login)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LAUNCH_AGENT = Path.home() / "Library" / "LaunchAgents" / "com.tproduction.tnotes.plist"


def launch_command(*extra: str) -> list[str]:
    if FROZEN:
        return [sys.executable, *extra]           # ET-Notes.exe wherever it was put, or ET-Notes.app/Contents/MacOS
    exe = APP_DIR / STARTER
    if IS_WINDOWS and exe.exists():
        return [str(exe), *extra]
    python = Path(sys.executable).with_name("pythonw.exe") if IS_WINDOWS else Path(sys.executable)
    return [str(python), str(APP_DIR / "tnotes.py"), *extra]


def launch_agent() -> bytes:
    """The LaunchAgent that makes macOS start ET-Notes (in the menu bar) when the user logs in."""
    import plistlib
    return plistlib.dumps({"Label": "com.tproduction.tnotes", "ProgramArguments": launch_command("--tray"),
                           "RunAtLoad": True})


def autostart_value() -> str:
    """The command run at sign-in (Windows) or login (Mac), or "" when ET-Notes doesn't start by itself."""
    if IS_MAC:
        try:
            import plistlib
            return subprocess.list2cmdline(plistlib.loads(LAUNCH_AGENT.read_bytes()).get("ProgramArguments") or [])
        except (OSError, ValueError):
            return ""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return str(winreg.QueryValueEx(key, OLD_NAME)[0])        # (the entry keeps the old name)
    except OSError:
        return ""


def autostart_enabled() -> bool:
    return bool(autostart_value())


def set_autostart(on: bool) -> None:
    if IS_MAC:
        if on:
            LAUNCH_AGENT.parent.mkdir(parents=True, exist_ok=True)
            LAUNCH_AGENT.write_bytes(launch_agent())
        elif LAUNCH_AGENT.exists():
            LAUNCH_AGENT.unlink()
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, OLD_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(launch_command("--tray")))
        else:
            try:
                winreg.DeleteValue(key, OLD_NAME)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------- updates from GitHub (the same way as Terjiman)

REPO = "TahirjanAnwar/t-notes"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases/latest"
UPDATE_CHECK_HOURS = 1
UPDATE_TRIES = 3                  # how often ET-Notes tries to install one new version by itself, until its next start
QUIET_HIDDEN, QUIET_OPEN = 30, 300    # a new version takes over when nobody has touched the keyboard and the mouse for
                                  # so many seconds: while ET-Notes' window is hidden, and while it is open
CHECK_SECONDS = 120               # a new version that doesn't start in this time doesn't start at all
EXE_ASSET = "ET-Notes.exe"                                 # what the built exe downloads from a release
OLD_EXE_ASSET = "T-Notes.exe"     # the same file: T-Notes 1.1.0 to 1.6.0 look for this name (releases carry both)
MAC_ASSET = "ET-Notes-mac-AppleSilicon.dmg" if platform.machine() == "arm64" else "ET-Notes-mac-Intel.dmg"
GIT_COPY = not FROZEN and (APP_DIR / ".git").exists()     # a copy from GitHub updates with git pull
LAUNCHER_SOURCES = {"launcher/TNotesLauncher.cs", "assets/t-notes.ico"}
CSC = Path(os.environ.get("WINDIR", r"C:\Windows")) / r"Microsoft.NET\Framework64\v4.0.30319\csc.exe"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_quiet(args, timeout: int = 120, env=None) -> tuple[int, str, str]:
    """Runs a program without flashing a console window. Returns (exit code, output, errors)."""
    try:
        done = subprocess.run([str(a) for a in args], cwd=str(APP_DIR), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, env=env, creationflags=NO_WINDOW)
        return done.returncode, (done.stdout or "").strip(), (done.stderr or "").strip()
    except subprocess.TimeoutExpired:
        return 124, "", "timed out"
    except OSError as error:
        return 127, "", str(error)


def git(*args, timeout: int = 60) -> tuple[int, str, str]:
    exe = shutil.which("git")
    if not exe:
        return 127, "", "git not found"
    return run_quiet([exe, *args], timeout=timeout,
                     env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never"))


def short(text: str) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= 300 else text[:297] + "..."


def version_tuple(text: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", text or "")[:3])


def version_text() -> str:
    """"1.1.0 (e210a79 · 2026-12-03)" in a copy from GitHub, otherwise just the version."""
    code, out, _ = git("log", "-1", "--format=%h · %cs") if GIT_COPY else (1, "", "")
    return f"{VERSION} ({out})" if code == 0 and out else VERSION


def latest_release() -> dict:
    """The newest release on GitHub (tag_name, html_url, body, assets). Raises an error when GitHub can't be reached.
    A test copy (T_NOTES_TEST=1) may ask its own little server instead (T_NOTES_UPDATE_URL)."""
    import urllib.request
    url = (TEST and os.environ.get("T_NOTES_UPDATE_URL")) or RELEASES_API
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                   "User-Agent": f"ET-Notes/{VERSION}"})
    with urllib.request.urlopen(request, timeout=20) as response:
        release = json.loads(response.read().decode("utf-8"))
    if not isinstance(release, dict):
        raise ValueError("GitHub gave an unexpected answer")
    return release


def release_news(body: str) -> list[str]:
    """The first block of the release notes (up to the first empty line), which says what is new.
    A heading such as "What's new in 1.2.0:" is left out: the dialog shows the version already."""
    lines: list[str] = []
    for line in (body or "").splitlines():
        if not line.strip():
            if lines:
                break
            continue
        line = re.sub(r"\*\*|`", "", line).lstrip("#").strip(" -*•\t")
        if line and not line.endswith(":"):
            lines.append(line[:160])
    return lines[:8]


def release_asset(release: dict) -> dict:
    """The ET-Notes.exe of a release (a Mac: its .dmg), or {} when the release doesn't have one (yet)."""
    assets = [a for a in release.get("assets") or [] if isinstance(a, dict)]
    for wanted in ([MAC_ASSET] if IS_MAC else [EXE_ASSET, OLD_EXE_ASSET]):
        found = next((a for a in assets if a.get("name") == wanted), None)
        if found:
            return found
    return {}


def new_exe_path() -> Path:
    current = Path(sys.executable)
    return current.with_name(current.stem + ".new" + current.suffix)


def download_exe_update(asset: dict) -> str:
    """Downloads the new ET-Notes.exe next to this one (as ET-Notes.new.exe) and checks its size and checksum.
    Returns an error text, or "" when it is ready to be swapped in."""
    import urllib.request
    new = new_exe_path()
    try:
        url = str(asset.get("browser_download_url") or "")
        if not (url.startswith("https://") or (TEST and url.startswith("http://127.0.0.1:"))):
            raise OSError("the release has no ET-Notes.exe to download")
        request = urllib.request.Request(url, headers={"User-Agent": f"ET-Notes/{VERSION}"})
        digest = hashlib.sha256()
        with urllib.request.urlopen(request, timeout=60) as response, new.open("wb") as out:
            while chunk := response.read(1 << 20):
                digest.update(chunk)
                out.write(chunk)
        size = new.stat().st_size
        if size < 5_000_000 or (asset.get("size") and size != int(asset["size"])):
            raise OSError("the download is incomplete")
        wanted = str(asset.get("digest") or "")
        if wanted.startswith("sha256:") and wanted[7:].lower() != digest.hexdigest():
            raise OSError("the download is damaged: its checksum is wrong")
        return ""
    except Exception as error:  # noqa: BLE001 - any failure leaves the old exe as it was
        try:
            new.unlink()
        except OSError:
            pass
        return short(str(error)) or type(error).__name__


def swap_in_new_exe() -> str:
    """Puts the downloaded ET-Notes.new.exe in place of the running exe. A running exe can't be overwritten, but it
    can be renamed: it becomes ET-Notes.old-<time>.exe, which the next start deletes. Returns an error text or ""."""
    current, new = Path(sys.executable), new_exe_path()
    old = current.with_name(f"{current.stem}.old-{int(time.time())}{current.suffix}")
    try:
        current.rename(old)
    except OSError as error:
        return short(str(error))
    try:
        new.rename(current)
    except OSError as error:
        try:
            old.rename(current)
        except OSError:
            pass
        return short(str(error))
    return ""


def start_problem(program: list[str]) -> str:
    """A new version has to show that it runs on this computer before it takes over from this one: it starts once, out
    of sight, with an empty data folder of its own (--check). Returns an error text, or "" when that worked."""
    home = Path(tempfile.mkdtemp(prefix="ET-Notes-check-"))
    messages = home / "messages.txt"
    try:
        with messages.open("wb") as out:
            process = subprocess.Popen([*program, "--check"], cwd=str(APP_DIR), creationflags=NO_WINDOW,
                                       env={**fresh_environment(), "T_NOTES_HOME": str(home)},
                                       stdin=subprocess.DEVNULL, stdout=out, stderr=out)
        try:
            code = process.wait(CHECK_SECONDS)
        except subprocess.TimeoutExpired:
            if IS_WINDOWS:                                 # (the one-file exe is two processes)
                run_quiet(["taskkill", "/T", "/F", "/PID", process.pid])
            process.kill()
            return f"no answer in {CHECK_SECONDS} seconds"
        if code == 0:
            return ""
        said = "\n".join(file.read_text(encoding="utf-8", errors="replace").strip()       # (the exe only writes its log)
                         for file in (home / LOG_PATH.name, messages) if file.exists())
        return short(f"exit code {code}. {said.strip().splitlines()[-1] if said.strip() else ''}")
    except OSError as error:
        return short(str(error))
    finally:
        shutil.rmtree(home, ignore_errors=True)


def pull_update() -> tuple[str, str]:
    """A copy from GitHub: git pull, then what the new version needs (new packages, a new T-Notes.exe starter).
    Returns ("", "") when it worked and the new version starts here, otherwise the name of the text that says what
    failed, and the error; without its packages, or when it doesn't start, the files go back to the old version."""
    _, old, _ = git("rev-parse", "HEAD")
    code, out, err = git("pull", "--ff-only", timeout=300)
    if code != 0:
        return "upd_pull_failed", short(err or out) or f"git pull: exit {code}"
    _, new, _ = git("rev-parse", "HEAD")
    changed = set(git("diff", "--name-only", old, new)[1].splitlines()) if old and new and old != new else set()
    if "requirements.txt" in changed:
        python = Path(sys.executable).with_name("python.exe")
        code, out, err = run_quiet([python if python.exists() else sys.executable, "-m", "pip", "install",
                                    "--disable-pip-version-check", "-r", "requirements.txt"], timeout=1800)
        if code != 0:
            git("reset", "--keep", old)                    # (what was changed by hand in this folder stays)
            return "upd_pip_failed", short(err or out)
    error = start_problem([sys.executable, str(APP_DIR / "tnotes.py")])
    if error:
        git("reset", "--keep", old)
        return "upd_no_start", error
    if changed & LAUNCHER_SOURCES and IS_WINDOWS:
        error = rebuild_launcher()
        if error:
            return "upd_build_failed", error
    log(f"updated {old[:7]} -> {new[:7]} ({len(changed)} files changed)")
    return "", ""


def rebuild_launcher() -> str:
    """Builds the small T-Notes.exe starter of a copy from GitHub again, after an update changed its code or icon.
    Returns an error text, or "" when it worked. The old exe is renamed, not overwritten: Windows may lock it."""
    staging = APP_DIR / "build-new"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        staging.mkdir()
        code, out, err = run_quiet([CSC, "/nologo", "/target:winexe", "/optimize+", r"/win32icon:assets\t-notes.ico",
                                    "/reference:System.Windows.Forms.dll", f"/out:{staging / STARTER}",
                                    r"launcher\TNotesLauncher.cs"])
        if code != 0:
            return short(out or err)
        target = APP_DIR / STARTER
        if target.exists():
            target.rename(target.with_name(f"{target.stem}.old-{int(time.time())}.exe"))
        (staging / STARTER).rename(target)
        return ""
    except OSError as error:
        return short(str(error))
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def fresh_environment() -> dict[str, str]:
    """The environment for a new ET-Notes that this one starts (the restart after an update). The one-file exe's own
    settings stay out of it: where this copy unpacked itself (_PYI_...) and the Qt folders in there. Otherwise the
    new copy would run from this copy's unpack folder, which is deleted when this copy closes."""
    env = dict(os.environ)
    if FROZEN:
        unpacked = str(RESOURCES).lower()
        env = {key: value for key, value in env.items() if not key.upper().startswith("_PYI_")}
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        for key in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
            if env.get(key, "").lower().startswith(unpacked):
                del env[key]
        env["PATH"] = os.pathsep.join(folder for folder in env.get("PATH", "").split(os.pathsep)
                                      if folder and not folder.lower().startswith(unpacked))
    return env


def remove_old_builds() -> None:
    """Deletes what an update renamed away, and a download that was cut off. The built exe may sit in Downloads,
    so only its own files are touched."""
    exe = Path(sys.executable) if FROZEN else APP_DIR / STARTER
    try:
        for file in exe.parent.iterdir():
            name = file.name
            if (name.startswith(exe.stem + ".old-") and name.endswith(exe.suffix)) or \
                    (FROZEN and name == exe.stem + ".new" + exe.suffix):
                try:
                    file.unlink()
                except OSError:
                    pass
    except OSError:
        pass


# ---------------------------------------------------------------- languages, fonts and little helpers

def load_locales() -> dict[str, dict]:
    locales = {}
    for file in sorted((RESOURCES / "locales").glob("*.json")):
        try:
            locales[file.stem] = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            log(f"locale {file.name} not loaded: {error}")
    locales.setdefault("en", {"_language_name": "English"})
    return locales


def is_rtl(text: str) -> bool:
    """True when the first letter with a direction is right-to-left (Uyghur, Arabic)."""
    for ch in text or "":
        kind = unicodedata.bidirectional(ch)
        if kind in ("R", "AL"):
            return True
        if kind == "L":
            return False
    return False


class Fonts:
    def __init__(self):
        families = set(QFontDatabase.families())
        self.uyghur = next((f for f in UYGHUR_FONTS if f in families), "")
        # Microsoft Uighur draws its letters small; Terjiman, Voice Clone and T-Player enlarge it the same way.
        self.scale = 1.45 if self.uyghur == "Microsoft Uighur" else 1.0
        self.mono_family = next((f for f in MONO_FAMILIES if f in families), "")

    def text(self, text: str, size: float) -> QFont:
        """The font for a piece of text: a Uyghur font when it is Uyghur, otherwise Segoe UI (a Mac: its system
        font; for Uyghur without a Uyghur font, macOS picks one itself)."""
        size *= SIZE_SCALE
        if self.uyghur and UYGHUR_LETTERS.search(text or ""):
            font = QFont(self.uyghur)
            font.setPointSizeF(size * self.scale)
        else:
            font = QFont(UI_FAMILY) if UI_FAMILY else QFont()
            font.setPointSizeF(size)
        return font

    def ui(self, lang: str, size: float = 10.0) -> QFont:
        return self.text("ە" if lang == "ug" else "", size)

    def mono(self, size: float = 9.5) -> QFont:
        font = QFont(self.mono_family) if self.mono_family else QFont()
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPointSizeF(size * SIZE_SCALE)
        return font


@functools.lru_cache(maxsize=None)
def glyph_family() -> str:
    families = set(QFontDatabase.families())
    return next((f for f in GLYPH_FAMILIES if f in families), "")


def glyph_pixmap(glyph: str, px: int, color: str) -> QPixmap:
    if not glyph_family() and icons.has(glyph):     # no Windows icon font (a Mac): the same icons, as drawings
        return icons.pixmap(glyph, px, color)
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    font = QFont(glyph_family())
    font.setPixelSize(px)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(QRect(0, 0, px, px), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()
    return pixmap


@functools.lru_cache(maxsize=None)
def glyph_icon(glyph: str, color: str = GREY, on: str = "") -> QIcon:
    """An icon drawn from the Windows icon font (Segoe MDL2 Assets): white under the mouse, `on` when checked."""
    icon = QIcon()
    for px in (16, 20, 24, 32, 40):
        icon.addPixmap(glyph_pixmap(glyph, px, color), QIcon.Mode.Normal, QIcon.State.Off)
        icon.addPixmap(glyph_pixmap(glyph, px, WHITE), QIcon.Mode.Active, QIcon.State.Off)
        if on:
            icon.addPixmap(glyph_pixmap(glyph, px, on), QIcon.Mode.Normal, QIcon.State.On)
            icon.addPixmap(glyph_pixmap(glyph, px, on), QIcon.Mode.Active, QIcon.State.On)
    return icon


def icon_button(glyph: str, tip: str = "", text: str = "", checkable: bool = False, color: str = GREY) -> QToolButton:
    button = QToolButton()
    button.setIcon(glyph_icon(glyph, color, BLUE if checkable else ""))
    button.setIconSize(QSize(16, 16))
    button.setToolTip(tip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setAutoRaise(True)
    button.setCheckable(checkable)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    if text:
        button.setText(text)
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    return button


def plain_label(name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)     # people's own text is never read as HTML
    label.setWordWrap(wrap)
    if name:
        label.setObjectName(name)
    return label


def lead_alignment() -> Qt.AlignmentFlag:
    """Text in a row starts on the side the app reads from (left in English, right in Uyghur and Arabic), whatever
    its own language, so it stays next to its checkbox or time. The text itself still runs in its own direction."""
    side = Qt.AlignmentFlag.AlignRight if QGuiApplication.layoutDirection() == RTL else Qt.AlignmentFlag.AlignLeft
    return side | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter


def isolate(text: str) -> str:
    """Keeps the dots and brackets at the ends of a text in place when it sits in a list of the other direction."""
    mark = "‏" if is_rtl(text) else "‎"
    return mark + text + mark


def screen_pixels(widget: QWidget) -> list[int]:
    """Where a widget is on the screen, in real pixels (for the tests, which use the real mouse)."""
    corner = widget.mapToGlobal(QPoint(0, 0))
    ratio = widget.devicePixelRatioF()
    return [round(corner.x() * ratio), round(corner.y() * ratio), round(widget.width() * ratio),
            round(widget.height() * ratio)]


def show_text(label: QLabel, text: str, fonts: Fonts, size: float) -> None:
    """Puts text in a label with the right font and direction for its language."""
    label.setText(text)                       # a plain-text label runs right-to-left by itself when the text does
    label.setFont(fonts.text(text, size))
    label.setLayoutDirection(RTL if is_rtl(text) else LTR)
    label.setAlignment(lead_alignment())


def fit_input(edit: QLineEdit, fonts: Fonts, size: float, lang: str, turn: bool = True) -> None:
    """Direction and font of a text box follow what is typed (or the app's language while it is empty).
    turn=False keeps the box in the app's direction (the search box: its icons stay where they are)."""
    text = edit.text()
    rtl = is_rtl(text) if text.strip() and turn else lang in RTL_LANGUAGES
    uyghur = bool(UYGHUR_LETTERS.search(text)) or (not text.strip() and lang == "ug")
    edit.setLayoutDirection(RTL if rtl else LTR)
    edit.setFont(fonts.text("ە" if uyghur else "", size))


def first_line(text: str) -> tuple[str, bool]:
    """The first line that has something on it, and whether more lines follow."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return (lines[0] if lines else ""), len(lines) > 1


def plain_tip(text: str, limit: int = 800) -> str:
    """A tooltip that shows text exactly as it is (a tooltip would read <tags> as HTML)."""
    text = text if len(text) <= limit else text[:limit] + " …"
    return "<p style='white-space:pre-wrap'>" + html.escape(text) + "</p>"


def restyle(widget: QWidget, **properties) -> None:
    for name, value in properties.items():
        widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def after(parent: QObject, ms: int, job) -> QTimer:
    """Runs job() once after ms, unless parent is gone by then."""
    timer = QTimer(parent)
    timer.setSingleShot(True)
    timer.timeout.connect(job)
    timer.timeout.connect(timer.deleteLater)
    timer.start(ms)
    return timer


def to_text(data: QByteArray) -> str:
    return bytes(data.toBase64()).decode("ascii")


def from_text(text: str) -> QByteArray:
    return QByteArray.fromBase64(text.encode("ascii"))


def qdate(day: dt.date) -> QDate:
    return QDate(day.year, day.month, day.day)


def parse_shortcut(text: str) -> tuple[int, int] | None:
    sequence = QKeySequence.fromString(text or "", QKeySequence.SequenceFormat.PortableText)
    if sequence.count() != 1:
        return None
    combination = sequence[0]
    key = combination.key()
    key = key.value if hasattr(key, "value") else int(key)
    mods = combination.keyboardModifiers()
    km = Qt.KeyboardModifier
    return keys.shortcut_to_native(key, bool(mods & km.ControlModifier), bool(mods & km.ShiftModifier),
                                    bool(mods & km.AltModifier), bool(mods & km.MetaModifier))


def mac_keys(text: str) -> str:
    """Mac keyboards use Cmd where Windows uses Ctrl: "Ctrl+Z" in a text reads "⌘Z" on a Mac."""
    return text.replace("Ctrl+", "⌘").replace("Ctrl + ", "⌘ + ") if IS_MAC else text


# What Windows calls the Recycle Bin is the Trash on a Mac (in each language as macOS says it; Uyghur's word fits both)
MAC_WORDS = {"en": [("Recycle Bin", "Trash")],
             "tr": [("Geri Dönüşüm Kutusu'na", "Çöp Sepeti'ne"), ("Geri Dönüşüm Kutusu", "Çöp Sepeti")],
             "ar": [("سلة المحذوفات", "سلة المهملات")],
             "nl": [("Prullenbak", "Prullenmand"), ("prullenbak", "prullenmand")]}


def shortcut_label(text: str) -> str:
    label = QKeySequence.fromString(text or "", QKeySequence.SequenceFormat.PortableText).toString(
        QKeySequence.SequenceFormat.NativeText)
    # A Mac writes it as ⌥⌘N: symbols without a direction, which Uyghur and Arabic text would turn round (N⌘⌥).
    # Invisible left-to-right marks keep their order.
    return f"\u200e{label}\u200e" if IS_MAC and label else label


# ---------------------------------------------------------------- the clipboard

WIN_MIME = 'application/x-qt-windows-mime;value="{}"'
PRIVATE_MARKS = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")


def is_private(mime: QMimeData) -> bool | None:
    """True for copies that ask not to be kept: password managers (and ET-Notes' own secrets) mark them. None when
    that can't be seen just now: the clipboard is empty, or another program is reading it at this very moment."""
    if IS_MAC:
        try:
            return keys.pasteboard_private()
        except Exception:  # noqa: BLE001
            return False
    names = mime.formats()
    for name in names:
        if any(mark in name for mark in PRIVATE_MARKS):
            return True
        if "CanIncludeInClipboardHistory" in name:
            data = bytes(mime.data(name))
            if len(data) < 4:
                return None
            if int.from_bytes(data[:4], "little") == 0:
                return True
    return False if names else None


def mark_private(mime: QMimeData) -> None:
    """The same marks password managers use: not in Win+V history, not synced, not kept by clipboard tools. (A Mac
    marks the clipboard itself, after the copy: TNotes.set_clipboard.)"""
    if IS_WINDOWS:
        zero = QByteArray(b"\x00\x00\x00\x00")
        mime.setData(WIN_MIME.format("ExcludeClipboardContentFromMonitorProcessing"), QByteArray(b"\x01"))
        mime.setData(WIN_MIME.format("CanIncludeInClipboardHistory"), zero)
        mime.setData(WIN_MIME.format("CanUploadToCloudClipboard"), zero)


def clipboard_kind(mime: QMimeData | None) -> str:
    """What a copy is to ET-Notes: "picture" (it goes in Quick view), "text" (the Clipboard list) or "" (neither:
    copied files, whose names Qt would give as text, or nothing it keeps). A copy with text and a picture (Excel,
    Word) is text."""
    if mime is None:
        return ""
    plain = mime.hasFormat("text/plain")
    if mime.hasImage() and not plain:
        return "picture"
    return "text" if plain else ""


def clipboard_mime(text: str, secret: bool) -> QMimeData:
    mime = QMimeData()
    mime.setText(text)
    if secret:
        mark_private(mime)
    return mime


# ---------------------------------------------------------------- the look (the same dark colours as Terjiman)

STYLE = """
QWidget#main, QDialog { background: #1b1c22; }
QLabel { color: #f4f4f7; }
QLabel#muted, QLabel#empty, QLabel#time { color: #8a8d99; }
QLabel#chip { color: #9da0ab; background: #24252d; border: 1px solid #30313a; border-radius: 9px; padding: 2px 9px; }
QLabel#tag { color: #66c2ff; }
QLabel#error { color: #ff8a80; }
QLabel#toast { color: #ffffff; background: #0d3a5c; border: 1px solid #0099ff; border-radius: 10px; padding: 7px 14px; }
QLabel[done="true"] { color: #6d707b; }
QLabel#codePreview { color: #b9bcc7; }
QWidget#cardHead { background: #22232a; border: 1px solid #30313a; border-bottom: none;
    border-top-left-radius: 12px; border-top-right-radius: 12px; }
QFrame#card { background: #22232a; border: 1px solid #30313a; border-top: none;
    border-bottom-left-radius: 12px; border-bottom-right-radius: 12px; }
QMainWindow#panels { background: #1b1c22; }
QMainWindow#panels::separator { background: transparent; width: 10px; height: 10px; }
QMainWindow#panels::separator:hover { background: #2a2b33; }
QTabBar::tab { background: #1b1c22; color: #9da0ab; border: 1px solid #30313a; border-bottom: none;
    border-top-left-radius: 8px; border-top-right-radius: 8px; padding: 4px 14px; margin-right: 3px; }
QTabBar::tab:selected { background: #22232a; color: #ffffff; }
QTabBar::tab:hover:!selected { color: #ffffff; }
QLabel#thumb { background: #141519; border: 1px solid #30313a; border-radius: 6px; }
QToolButton#foundChip { color: #66c2ff; border: 1px solid #0d3a5c; border-radius: 9px; padding: 2px 8px; }
QToolButton#foundChip:hover { background: #0d3a5c; color: #ffffff; }
QWidget#row { background: transparent; border: none; border-bottom: 1px solid #2b2c34; }
QWidget#row:hover { background: #272932; }
QWidget#row[age="1"] { border-left: 4px solid #1d4ed8; }
QWidget#row[age="2"] { border-left: 4px solid #e0b000; }
QWidget#row[age="3"] { border-left: 4px solid #f07a1a; }
QWidget#row[age="4"] { border-left: 4px solid #e02424; }
QLabel[age="1"], QLabel#tag[age="1"] { color: #7ea6ff; }
QLabel[age="2"], QLabel#tag[age="2"] { color: #ffd84d; }
QLabel[age="3"], QLabel#tag[age="3"] { color: #ffa24d; }
QLabel[age="4"], QLabel#tag[age="4"] { color: #ff6b6b; }
QScrollArea, QWidget#rowBox { background: transparent; border: none; }
QLineEdit, QPlainTextEdit, QTextEdit, QKeySequenceEdit { background: #141519; color: #f4f4f7; border: 1px solid #30313a;
    border-radius: 8px; padding: 5px 8px; selection-background-color: #0099ff; selection-color: #ffffff; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus { border-color: #0099ff; }
QListWidget { background: transparent; border: none; color: #f4f4f7; outline: 0; }
QListWidget::item { padding: 6px 6px; border-radius: 6px; margin: 1px 0; }
QListWidget::item:selected { background: #0d3a5c; color: #ffffff; }
QListWidget::item:hover:!selected { background: #272932; }
QToolButton { color: #c9cbd3; background: transparent; border: none; padding: 3px 5px; border-radius: 6px; }
QToolButton:hover { background: #30313a; color: #ffffff; }
QToolButton:checked { background: #0d3a5c; }
QToolButton#copyButton { border: 1px solid #3a3b45; padding: 2px 8px; }
QToolButton#copyButton:hover { border-color: #0099ff; }
QToolButton#link { color: #66c2ff; padding: 2px 6px; }
QToolButton::menu-indicator { image: none; width: 0px; }
QToolButton#update { background: #0099ff; color: #ffffff; padding: 3px 10px 3px 8px; }
QToolButton#update:hover { background: #1aa3ff; }
QToolButton#update:disabled { background: #1f5f8f; color: #d6ecff; }
QPushButton { background: #24252d; color: #f4f4f7; border: 1px solid #3a3b45; border-radius: 6px; padding: 5px 14px; }
QPushButton:hover { border-color: #0099ff; }
QPushButton#primary { background: #0099ff; border-color: #0099ff; color: #ffffff; }
QPushButton#primary:hover { background: #1aa3ff; }
QPushButton#flat { background: transparent; border: none; color: #66c2ff; padding: 2px 0px; }
QSplitter::handle { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px 1px; }
QScrollBar::handle:vertical { background: #3a3b45; border-radius: 4px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #4a4c57; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""


def apply_palette(app: QApplication) -> None:
    """Dark colours for menus, dialogs and tooltips (the same as Terjiman and T-Player)."""
    role, group = QPalette.ColorRole, QPalette.ColorGroup
    colours = {role.Window: "#1b1c22", role.WindowText: "#f4f4f7", role.Base: "#141519",
               role.AlternateBase: "#22232a", role.ToolTipBase: "#24252d", role.ToolTipText: "#f4f4f7",
               role.Text: "#f4f4f7", role.Button: "#24252d", role.ButtonText: "#f4f4f7", role.BrightText: "#ffffff",
               role.Highlight: "#0099ff", role.HighlightedText: "#ffffff", role.Light: "#3a3b45",
               role.Midlight: "#30313a", role.Mid: "#2a2b33", role.Dark: "#101114", role.Shadow: "#000000",
               role.PlaceholderText: "#8a8d99", role.Link: "#66c2ff"}
    palette = QPalette()
    for r, colour in colours.items():
        palette.setColor(r, QColor(colour))
    for r in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(group.Disabled, r, QColor("#6d707b"))
    app.setPalette(palette)


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8)]

    def __init__(self, text: str):
        super().__init__()
        ctypes.oledll.ole32.CLSIDFromString(ctypes.c_wchar_p("{" + text + "}"), ctypes.byref(self))


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_ulong)]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("value", ctypes.c_wchar_p), ("pad", ctypes.c_void_p)]


def set_taskbar_identity(widget: QWidget) -> None:
    """Shows the window on the taskbar as ET-Notes with its own icon (not as Python), and makes pinning it pin
    ET-Notes.exe. The same as Terjiman and T-Player do."""
    icon = sys.executable if FROZEN else ICON_PATH          # the built exe carries the icon itself (and stays put)
    values = ((5, APP_ID), (2, subprocess.list2cmdline(launch_command())), (4, APP_NAME), (3, f"{icon},0"))
    shell32 = ctypes.windll.shell32         # 5 ID, 2 RelaunchCommand, 4 RelaunchDisplayName, 3 RelaunchIcon
    shell32.SHGetPropertyStoreForWindow.argtypes = [ctypes.c_void_p, ctypes.POINTER(_GUID),
                                                    ctypes.POINTER(ctypes.c_void_p)]
    store = ctypes.c_void_p()
    if shell32.SHGetPropertyStoreForWindow(int(widget.winId()), _GUID("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"),
                                           ctypes.byref(store)) != 0 or not store:
        return
    vtable = ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    set_value = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_PROPERTYKEY),
                                   ctypes.POINTER(_PROPVARIANT))(vtable[6])
    commit = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtable[7])
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])
    fmtid = _GUID("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3")   # System.AppUserModel.*
    try:
        for pid, text in values:
            variant = _PROPVARIANT()
            variant.vt = 31  # VT_LPWSTR
            variant.value = text
            set_value(store, ctypes.byref(_PROPERTYKEY(fmtid, pid)), ctypes.byref(variant))
        commit(store)
    finally:
        release(store)


def set_dark_title_bar(widget: QWidget) -> None:
    on = ctypes.c_int(1)
    for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (19 on older Windows 10 builds)
        try:
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(widget.winId())), attribute,
                                                          ctypes.byref(on), ctypes.sizeof(on)) == 0:
                return
        except OSError:
            return


def windows_touches(widget: QWidget, taskbar: bool = True) -> None:
    """Dark title bar (and taskbar identity for the main window). Cosmetic, never fatal."""
    if not IS_WINDOWS:
        return
    for step in (set_dark_title_bar, set_taskbar_identity) if taskbar else (set_dark_title_bar,):
        try:
            step(widget)
        except Exception as error:  # noqa: BLE001
            log(f"{step.__name__} failed: {error}")


# ---------------------------------------------------------------- small widgets

class LineEdit(QLineEdit):
    """A text box that can tell when Esc is pressed (to cancel an edit) or when it loses the focus."""
    escapePressed = Signal()
    focusLost = Signal()

    def __init__(self, catch_escape: bool = False):
        super().__init__()
        self.catch_escape = catch_escape

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.catch_escape:
            self.escapePressed.emit()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.focusLost.emit()


class ElidedLabel(QLabel):
    """One line of text that ends in … when it doesn't fit."""

    def __init__(self, name: str = ""):
        super().__init__()
        if name:
            self.setObjectName(name)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._full = ""

    def set_full(self, text: str) -> None:
        self._full = text
        self.setText(text)
        self.update()

    def full(self) -> str:
        return self._full

    def minimumSizeHint(self) -> QSize:
        return QSize(24, super().minimumSizeHint().height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(QPalette.ColorRole.WindowText))
        painter.setFont(self.font())
        rect = self.contentsRect()
        text = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, rect.width())
        # A painter runs text in the app's direction; this text runs in its own (a command stays left-to-right
        # in the Uyghur window, with the … at its end).
        direction = Qt.TextFlag.TextForceRightToLeft if is_rtl(self._full) else Qt.TextFlag.TextForceLeftToRight
        painter.drawText(rect, self.alignment().value | direction.value, text)
        painter.end()


class UyghurHighlighter(QSyntaxHighlighter):
    """Shows Uyghur words in a Uyghur font (bigger, as Microsoft Uighur draws small) inside notes that mix Uyghur
    and English. Only the look changes: the note itself stays plain text."""

    def __init__(self, document, fonts: Fonts, size: float):
        super().__init__(document)
        self.fonts = fonts
        self.uyghur = QTextCharFormat()
        self.set_size(size)

    def set_size(self, size: float) -> None:
        self.uyghur = QTextCharFormat()
        self.uyghur.setFont(self.fonts.text("ە", size))
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        if not self.fonts.uyghur or not UYGHUR_LETTERS.search(text):
            return
        for run in ARABIC_RUN.finditer(text):
            self.setFormat(run.start(), run.end() - run.start(), self.uyghur)


class RowList(QScrollArea):
    """A scrolling column of rows (tasks, codes, copied texts), with a hint when it is empty."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.box = QWidget()
        self.box.setObjectName("rowBox")
        self.rows = QVBoxLayout(self.box)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(0)
        self.rows.addStretch(1)
        self.setWidget(self.box)
        self.empty = plain_label("empty", wrap=True)
        self.empty.setParent(self.box)
        self.empty.setContentsMargins(8, 14, 8, 8)
        self.empty.hide()

    def set_rows(self, widgets: list[QWidget], empty_text: str = "") -> None:
        keep = self.verticalScrollBar().value()
        while self.rows.count() > 1:        # the stretch at the end stays
            widget = self.rows.takeAt(0).widget()
            if widget is self.empty:
                widget.hide()
            elif widget is not None:
                widget.hide()
                widget.deleteLater()
        for index, widget in enumerate(widgets):
            self.rows.insertWidget(index, widget)
        if not widgets and empty_text:
            self.empty.setText(empty_text)
            self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.rows.insertWidget(0, self.empty)
            self.empty.show()
        QTimer.singleShot(0, lambda: self.verticalScrollBar().setValue(keep))

    def scroll_to_end(self) -> None:
        QTimer.singleShot(0, lambda: self.verticalScrollBar().setValue(self.verticalScrollBar().maximum()))


class Row(QWidget):
    """One line in a card. Some buttons only show while the mouse is over it (the row keeps their space)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("row")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._hover: list[QWidget] = []

    def on_hover(self, widget: QWidget) -> None:
        policy = widget.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        widget.setSizePolicy(policy)
        widget.hide()
        self._hover.append(widget)

    def enterEvent(self, event):
        for widget in self._hover:
            widget.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        for widget in self._hover:
            widget.hide()
        super().leaveEvent(event)


# ---------------------------------------------------------------- dialogs

class Dialog(QDialog):
    """A small dark dialog in the app's language and direction."""

    def __init__(self, owner: "TNotes", title: str, parent: QWidget | None = None):
        super().__init__(parent or (owner.window if owner.window.isVisible() else None))
        self.owner = owner
        self.setWindowTitle(title)
        self.setLayoutDirection(QGuiApplication.layoutDirection())
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 14)
        self.body.setSpacing(8)
        self.err = plain_label("error", wrap=True)
        self.err.hide()
        self._touched = False

    def add_text(self, text: str, name: str = "") -> QLabel:
        label = plain_label(name, wrap=True)
        show_text(label, text, self.owner.fonts, 10)
        self.body.addWidget(label)
        return label

    def add_field(self, label_text: str, password: bool = False, value: str = "") -> LineEdit:
        self.add_text(label_text, "muted")
        edit = LineEdit()
        edit.setText(value)
        if password:
            edit.setEchoMode(QLineEdit.EchoMode.Password)
            edit.setLayoutDirection(LTR)
        else:
            refit = lambda: fit_input(edit, self.owner.fonts, 10.5, self.owner.lang)  # noqa: E731
            edit.textChanged.connect(refit)
            refit()
        edit.textChanged.connect(lambda: self.show_error(""))
        self.body.addWidget(edit)
        return edit

    def add_buttons(self, ok_text: str, cancel_text: str = "") -> QPushButton:
        row = QHBoxLayout()
        row.addStretch(1)
        if cancel_text:
            cancel = QPushButton(cancel_text)
            cancel.clicked.connect(self.reject)
            row.addWidget(cancel)
        ok = QPushButton(ok_text)
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        self.body.addSpacing(6)
        self.body.addLayout(row)
        return ok

    def show_error(self, text: str) -> None:
        if text:
            show_text(self.err, text, self.owner.fonts, 9.5)
        self.err.setVisible(bool(text))

    def showEvent(self, event):
        if not self._touched:
            self._touched = True
            windows_touches(self, taskbar=False)
        super().showEvent(event)


def question(owner: "TNotes", text: str, yes: str, parent: QWidget | None = None, no: str = "",
             details: list[str] | None = None) -> Dialog:
    dialog = Dialog(owner, APP_NAME, parent)
    dialog.setMinimumWidth(380)
    dialog.add_text(text)
    if details:
        dialog.add_text("\n".join("•  " + line for line in details), "muted")
    dialog.add_buttons(yes, no or owner.t("cancel"))
    return dialog


def ask(owner: "TNotes", text: str, yes: str, parent: QWidget | None = None, no: str = "",
        details: list[str] | None = None) -> bool:
    return question(owner, text, yes, parent, no, details).exec() == QDialog.DialogCode.Accepted


def tell(owner: "TNotes", text: str, error: bool = False) -> None:
    dialog = Dialog(owner, APP_NAME)
    dialog.setMinimumWidth(380)
    dialog.add_text(text, "error" if error else "")
    dialog.add_buttons(owner.t("ok"))
    dialog.exec()


class PinDialog(Dialog):
    """mode "new" (make the first PIN), "enter" (unlock) or "change"."""

    def __init__(self, owner: "TNotes", mode: str):
        t = owner.t
        super().__init__(owner, {"new": t("pin_new_title"), "enter": t("pin_enter_title"),
                                 "change": t("pin_change")}[mode])
        self.mode = mode
        self.setMinimumWidth(420)
        if mode in ("new", "enter"):
            self.add_text(t("pin_new_text" if mode == "new" else "pin_enter_text"))
        self.old = self.add_field(t("pin_old"), password=True) if mode == "change" else None
        self.pin = self.add_field(t("pin"), password=True)
        self.again = self.add_field(t("pin_again"), password=True) if mode != "enter" else None
        self.body.addWidget(self.err)
        if mode == "enter":
            forgot = QPushButton(t("pin_forgot"))
            forgot.setObjectName("flat")
            forgot.setCursor(Qt.CursorShape.PointingHandCursor)
            forgot.setAutoDefault(False)
            forgot.clicked.connect(self.forgot)
            self.body.addWidget(forgot, 0, Qt.AlignmentFlag.AlignLeading)
        self.add_buttons(t("ok"), t("cancel"))
        (self.old or self.pin).setFocus()

    def accept(self):
        t, vault = self.owner.t, self.owner.vault
        if self.mode == "enter":
            if vault.unlock(self.pin.text()):
                super().accept()
            else:
                self.pin.clear()
                self.show_error(t("pin_wrong"))
                self.pin.setFocus()
            return
        if self.mode == "change" and not vault.unlock(self.old.text()):
            self.old.clear()
            self.show_error(t("pin_wrong"))
            self.old.setFocus()
            return
        pin = self.pin.text()
        if len(pin) < vt.MIN_PIN:
            self.show_error(t("pin_short"))
            self.pin.setFocus()
            return
        if pin != self.again.text():
            self.again.clear()
            self.show_error(t("pin_mismatch"))
            self.again.setFocus()
            return
        try:
            if self.mode == "new":
                vault.create(pin)
            else:
                vault.change(pin)
                self.owner.toast(t("pin_changed"))
        except (OSError, ValueError) as error:
            log(f"PIN not saved: {error}")
            self.show_error(str(error))
            return
        super().accept()

    def forgot(self):
        owner = self.owner
        count = len(owner.store.locked_codes())
        if ask(owner, owner.t("pin_reset_confirm", count=count), owner.t("delete"), parent=self):
            owner.vault.reset()
            self.reject()
            owner.window.codes.refresh()
            owner.toast(owner.t("pin_reset_done"), 7000)


class CodeDialog(Dialog):
    """Add or edit a code: a name, the code itself, and whether it is a secret locked with the PIN."""

    def __init__(self, owner: "TNotes", title: str = "", body: str = "", secret: bool = False, new: bool = True):
        t = owner.t
        super().__init__(owner, t("code_dialog_new") if new else t("code_dialog_edit"))
        self.resize(500, 380)
        self.name = self.add_field(t("code_name"), value=title)
        self.name.setPlaceholderText(t("code_name_ph"))
        self.add_text(t("code_text"), "muted")
        self.code = QPlainTextEdit()
        self.code.setFont(owner.fonts.mono(10))
        self.code.setLayoutDirection(LTR)
        self.code.setPlaceholderText(t("code_text_ph"))
        self.code.setPlainText(body)
        self.code.setMinimumHeight(120)
        self.code.setTabChangesFocus(True)
        self.code.textChanged.connect(lambda: self.show_error(""))
        self.body.addWidget(self.code, 1)
        self.secret = QCheckBox(t("code_secret"))
        self.secret.setChecked(secret)
        self.secret.setCursor(Qt.CursorShape.PointingHandCursor)
        self.body.addWidget(self.secret)
        self.body.addWidget(self.err)
        self.add_buttons(t("save"), t("cancel"))
        (self.code if title and not body else self.name).setFocus()

    def accept(self):
        name, code = self.name.text().strip(), self.code.toPlainText().rstrip("\r\n")
        if not code.strip() or (not name and self.secret.isChecked()):
            self.show_error(self.owner.t("code_missing"))
            return
        if not name:
            self.name.setText(first_line(code)[0][:40])
        super().accept()

    def values(self) -> tuple[str, str, bool]:
        return self.name.text().strip(), self.code.toPlainText().rstrip("\r\n"), self.secret.isChecked()


class ShortcutDialog(Dialog):
    """The two shortcuts: the one that opens ET-Notes and the one for draw mode."""

    def __init__(self, owner: "TNotes"):
        super().__init__(owner, owner.t("shortcut_title"))
        self.setMinimumWidth(400)
        self.add_text(owner.t("shortcut_text"))
        self.edits: dict[str, QKeySequenceEdit] = {}
        for name, label in (("shortcut", "tray_open"), ("draw_shortcut", "draw")):
            self.add_text(owner.t(label), "muted")
            edit = QKeySequenceEdit(QKeySequence.fromString(owner.settings.get(name),
                                                            QKeySequence.SequenceFormat.PortableText))
            edit.setMaximumSequenceLength(1)
            edit.setLayoutDirection(LTR)
            edit.keySequenceChanged.connect(lambda: self.show_error(""))
            self.body.addWidget(edit)
            self.edits[name] = edit
        self.body.addWidget(self.err)
        self.add_buttons(owner.t("save"), owner.t("cancel"))
        self.edits["shortcut"].setFocus()

    def accept(self):
        texts = {name: edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
                 for name, edit in self.edits.items()}
        if texts["shortcut"] and texts["shortcut"] == texts["draw_shortcut"]:
            self.show_error(self.owner.t("shortcut_same"))
            return
        for name, text in texts.items():
            if text == self.owner.settings.get(name):
                continue
            problem = self.owner.try_shortcut(text, name)
            if problem:
                self.show_error(self.owner.t("shortcut_invalid") if problem == "invalid"
                                else self.owner.t("shortcut_taken", key=shortcut_label(text)))
                return
        super().accept()


# ---------------------------------------------------------------- the four cards

class Card(QFrame):
    """A panel's content, in a rounded box. Its title row, self.head (icon, title, a small extra text, the card's own
    buttons, then show-only-this, a window of its own and close), is the panel's title bar: dragging it moves the
    panel (see Panel)."""

    def __init__(self, owner: "TNotes", name: str, glyph: str):
        super().__init__()
        self.owner, self.name, self.glyph = owner, name, glyph
        self.panel: Panel | None = None
        self.found = 0                         # how many match the search (also while the panel is closed)
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(14, 4, 10, 12)
        self.box.setSpacing(8)
        self.head = QWidget()
        self.head.setObjectName("cardHead")
        self.head.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        head = QHBoxLayout(self.head)
        head.setContentsMargins(14, 8, 8, 2)
        head.setSpacing(2)
        self.icon = QLabel()
        self.icon.setPixmap(glyph_icon(glyph, LIGHT_BLUE).pixmap(18, 18))
        self.title = QLabel()
        self.title.setObjectName("cardTitle")
        self.extra = QLabel()
        self.extra.setObjectName("muted")
        head.addWidget(self.icon)
        head.addSpacing(8)
        head.addWidget(self.title)
        head.addSpacing(8)
        head.addWidget(self.extra)
        head.addStretch(1)
        self.tools = QHBoxLayout()
        self.tools.setSpacing(2)
        head.addLayout(self.tools)
        self.expand = icon_button(G["expand"])
        self.expand.clicked.connect(lambda: owner.window.toggle_expanded(self.name))
        self.float_button = icon_button(G["popout"])
        self.float_button.clicked.connect(lambda: owner.window.toggle_floating(self.name))
        self.close_button = icon_button(G["close"])
        self.close_button.clicked.connect(lambda: owner.window.close_panel(self.name))
        for button in (self.expand, self.float_button, self.close_button):
            head.addWidget(button)
        self._refresh_pending = False

    def retranslate(self) -> None:
        t = self.owner.t
        self.title.setFont(self.owner.title_font())
        self.extra.setFont(self.owner.fonts.ui(self.owner.lang, 9))
        self.icon.setToolTip(t("panel_drag"))
        self.title.setToolTip(t("panel_drag"))
        self.close_button.setToolTip(t("panel_close"))
        window = getattr(self.owner, "window", None)
        self.show_expanded(bool(window.expanded) if window is not None else False)
        self.show_floating(self.panel is not None and self.panel.isFloating())

    def show_expanded(self, expanded: bool) -> None:
        self.expand.setIcon(glyph_icon(G["collapse" if expanded else "expand"]))
        self.expand.setToolTip(self.owner.t("show_all" if expanded else "show_one"))

    def show_floating(self, floating: bool) -> None:
        """In a window of its own its button puts it back; showing it alone is for panels in the window."""
        self.float_button.setIcon(glyph_icon(G["popin" if floating else "popout"]))
        self.float_button.setToolTip(self.owner.t("panel_dock" if floating else "panel_float"))
        self.expand.setVisible(not floating)

    def refresh(self) -> None:
        pass

    def refresh_later(self) -> None:
        """Rebuilds the rows once the current click or key press is over (a row can't delete itself mid-click)."""
        if not self._refresh_pending:
            self._refresh_pending = True
            QTimer.singleShot(0, self._do_refresh)

    def _do_refresh(self) -> None:
        self._refresh_pending = False
        self.refresh()


def leftover_age(task) -> int:
    """How long an unfinished task has been carried over, as a colour step: 1 day dark blue, 2 days yellow,
    3 days orange, 4 days or more red. 0 when it is done or was never carried over."""
    if task["done"] or not task["moved_from"]:
        return 0
    try:
        days = (dt.date.fromisoformat(task["day"]) - dt.date.fromisoformat(task["moved_from"])).days
    except ValueError:
        return 0
    return max(0, min(days, 4))


class TaskRow(Row):
    def __init__(self, card: "TodayCard", task, show_day: bool):
        super().__init__()
        self.card, self.owner, self.task = card, card.owner, task
        self._editor: LineEdit | None = None
        t = self.owner.t
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 4, 4)
        layout.setSpacing(8)
        self.check = QCheckBox()
        self.check.setChecked(bool(task["done"]))
        self.check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check.toggled.connect(lambda on: card.set_done(task["id"], on))
        layout.addWidget(self.check)
        self.label = plain_label("taskText", wrap=True)
        show_text(self.label, task["text"], self.owner.fonts, 10.5)
        if task["done"]:
            font = self.label.font()
            font.setStrikeOut(True)
            self.label.setFont(font)
            restyle(self.label, done=True)
        layout.addWidget(self.label, 1)
        tag = ""
        if show_day:
            tag = self.owner.short_day(dt.date.fromisoformat(task["day"]))
        elif task["moved_from"]:
            first = qdate(dt.date.fromisoformat(task["moved_from"]))
            tag = t("moved_from", day=self.owner.qlocale.toString(first, t("short_date_format")))
        age = leftover_age(task)
        if age:
            restyle(self, age=str(age))
            restyle(self.label, age=str(age))
        if tag:
            label = plain_label("tag")
            label.setText(tag)
            label.setFont(self.owner.fonts.ui(self.owner.lang, 8.5))
            if age:
                restyle(label, age=str(age))
            layout.addWidget(label)
        self.remove = icon_button(G["delete"], t("delete"))
        self.remove.clicked.connect(lambda: card.delete(task["id"]))
        layout.addWidget(self.remove)
        self.on_hover(self.remove)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def mouseDoubleClickEvent(self, event):
        self.edit()

    def edit(self) -> None:
        if self._editor is not None:
            return
        editor = LineEdit(catch_escape=True)
        editor.setText(self.task["text"])
        fit_input(editor, self.owner.fonts, 10.5, self.owner.lang)
        self.layout().replaceWidget(self.label, editor)
        self.label.hide()
        self._editor = editor
        editor.returnPressed.connect(self._finish)
        editor.focusLost.connect(self._finish)
        editor.escapePressed.connect(self._cancel)
        editor.setFocus()
        editor.selectAll()

    def _finish(self) -> None:
        if self._editor is None:
            return
        text = self._editor.text().strip()
        self._editor = None
        if text and text != self.task["text"]:
            self.card.rename(self.task["id"], text)
        else:
            self.card.refresh_later()

    def _cancel(self) -> None:
        self._editor = None
        self.card.refresh_later()

    def _menu(self, pos) -> None:
        t = self.owner.t
        today = dt.date.today()
        day = dt.date.fromisoformat(self.task["day"])
        menu = QMenu(self)
        menu.setLayoutDirection(QGuiApplication.layoutDirection())
        menu.addAction(t("edit"), self.edit)
        if day <= today:
            menu.addAction(t("move_tomorrow"), lambda: self.card.move(self.task["id"], today + dt.timedelta(days=1)))
        if day != today:
            menu.addAction(t("move_today"), lambda: self.card.move(self.task["id"], today))
        menu.addSeparator()
        menu.addAction(t("delete"), lambda: self.card.delete(self.task["id"]))
        menu.exec(self.mapToGlobal(pos))


class TodayCard(Card):
    """The plan for one day (today unless you step to another day), or every matching task while searching."""

    def __init__(self, owner: "TNotes"):
        super().__init__(owner, "today", G["calendar"])
        self.day = dt.date.today()
        self.prev = icon_button(G["left"])
        self.prev.clicked.connect(lambda: self.go(-1))
        self.home = QToolButton()
        self.home.setObjectName("link")
        self.home.setCursor(Qt.CursorShape.PointingHandCursor)
        self.home.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.home.clicked.connect(lambda: self.go(0))
        self.next = icon_button(G["right"])
        self.next.clicked.connect(lambda: self.go(1))
        for button in (self.prev, self.home, self.next):
            self.tools.addWidget(button)
        self.list = RowList()
        self.box.addWidget(self.list, 1)
        self.input = LineEdit()
        self.input.setObjectName("addTask")
        self.input.returnPressed.connect(self.add)
        self.input.textChanged.connect(lambda: fit_input(self.input, owner.fonts, 10.5, owner.lang))
        self.box.addWidget(self.input)

    def retranslate(self) -> None:
        super().retranslate()
        t = self.owner.t
        rtl = QGuiApplication.layoutDirection() == RTL
        self.prev.setIcon(glyph_icon(G["right"] if rtl else G["left"]))
        self.next.setIcon(glyph_icon(G["left"] if rtl else G["right"]))
        self.prev.setToolTip(t("prev_day"))
        self.next.setToolTip(t("next_day"))
        self.home.setText(t("today"))
        self.home.setToolTip(t("back_to_today"))
        self.input.setPlaceholderText(t("add_task"))
        fit_input(self.input, self.owner.fonts, 10.5, self.owner.lang)

    def go(self, step: int) -> None:
        self.day = dt.date.today() if step == 0 else self.day + dt.timedelta(days=step)
        self.refresh()

    def refresh(self) -> None:
        o, t = self.owner, self.owner.t
        today = dt.date.today()
        searching = bool(o.query.strip())
        self.prev.setVisible(not searching)
        self.next.setVisible(not searching)
        self.home.setVisible(not searching and self.day != today)
        self.input.setVisible(not searching)
        self.found = 0
        if searching:
            tasks = o.store.search_tasks(o.query)
            self.found = len(tasks)
            self.title.setText(t("plans"))
            self.extra.setText(t("found", count=len(tasks)))
            empty = ""
        else:
            tasks = o.store.tasks_for(self.day.isoformat())
            self.title.setText(o.day_title(self.day))
            done = sum(1 for task in tasks if task["done"])
            self.extra.setText(t("tasks_done", done=done, total=len(tasks)) if tasks else "")
            empty = t("no_tasks") if self.day >= today else t("no_tasks_other")
        self.list.set_rows([TaskRow(self, task, searching) for task in tasks], empty)

    def add(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.owner.store.add_task(self.day.isoformat(), text)
        self.input.clear()
        self.refresh()
        self.list.scroll_to_end()

    def set_done(self, task_id: int, done: bool) -> None:
        self.owner.store.set_task_done(task_id, done)
        self.refresh_later()

    def rename(self, task_id: int, text: str) -> None:
        self.owner.store.set_task_text(task_id, text)
        self.refresh_later()

    def move(self, task_id: int, day: dt.date) -> None:
        self.owner.store.move_task(task_id, day.isoformat())
        self.refresh_later()

    def delete(self, task_id: int) -> None:
        self.owner.store.delete_task(task_id)
        self.refresh_later()


class NoteEditor(QTextEdit):
    """The open note. As in Notepad, Ctrl + the mouse wheel and Ctrl + plus / minus make the text bigger or smaller,
    and Ctrl+0 brings it back to 100 %."""
    zoomed = Signal(int)              # steps: more than 0 bigger, less than 0 smaller
    zoom_reset = Signal()

    def __init__(self):
        super().__init__()
        self._wheel = 0               # a touchpad turns in small steps: they add up to whole ones

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._wheel += event.angleDelta().y()
            steps = int(self._wheel / 120)
            if steps:
                self._wheel -= steps * 120
                self.zoomed.emit(steps)
            event.accept()
            return
        self._wheel = 0
        super().wheelEvent(event)

    def keyPressEvent(self, event):
        mods = event.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier and not mods & Qt.KeyboardModifier.AltModifier:
            key, vk = event.key(), event.nativeVirtualKey()      # the key codes also work with a Uyghur keyboard
            if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal) or vk in (draw.VK_ADD, draw.VK_OEM_PLUS):
                self.zoomed.emit(1)
                return
            if key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore) or vk in (draw.VK_SUBTRACT, draw.VK_OEM_MINUS):
                self.zoomed.emit(-1)
                return
            if key == Qt.Key.Key_0 or vk in (0x30, 0x60):         # 0 above the letters, or on the number pad
                self.zoom_reset.emit()
                return
        super().keyPressEvent(event)


class NotesCard(Card):
    """A list of notes and the open note. A note's first line is its title; typing saves by itself. Ctrl + the mouse
    wheel zooms the note's text; the zoom shows next to the buttons (click it for 100 %) and is kept."""

    def __init__(self, owner: "TNotes"):
        super().__init__(owner, "notes", G["note"])
        try:
            zoom = int(owner.settings.get("note_zoom"))
        except (TypeError, ValueError):
            zoom = 100
        self.zoom = max(ZOOM_MIN, min(ZOOM_MAX, zoom))
        self.zoom_button = QToolButton()
        self.zoom_button.setObjectName("zoom")
        self.zoom_button.setAutoRaise(True)
        self.zoom_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.zoom_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.zoom_button.clicked.connect(lambda: self.set_zoom(100))
        self.new = icon_button(G["add"])
        self.new.clicked.connect(self.new_note)
        self.remove = icon_button(G["delete"])
        self.remove.clicked.connect(self.delete_note)
        self.tools.addWidget(self.zoom_button)
        self.tools.addWidget(self.new)
        self.tools.addWidget(self.remove)
        self.list = QListWidget()
        self.list.setObjectName("noteList")
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.currentItemChanged.connect(self._picked)
        # A QTextEdit (kept to plain text) lines up each paragraph on its own side: Uyghur right, English left.
        self.editor = NoteEditor()
        self.editor.setAcceptRichText(False)
        self.editor.setObjectName("noteEditor")
        self.highlighter = UyghurHighlighter(self.editor.document(), owner.fonts, self.text_size())
        self.editor.textChanged.connect(self._typed)
        self.editor.zoomed.connect(lambda steps: self.set_zoom(self.zoom + steps * ZOOM_STEP))
        self.editor.zoom_reset.connect(lambda: self.set_zoom(100))
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(8)
        self.split.addWidget(self.list)
        self.split.addWidget(self.editor)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([170, 330])
        self.box.addWidget(self.split, 1)
        self.current: int | None = None
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(700)
        self._timer.timeout.connect(self.save)

    def retranslate(self) -> None:
        super().retranslate()
        t = self.owner.t
        self.title.setText(t("notes"))
        self.new.setToolTip(t("new_note"))
        self.remove.setToolTip(t("delete_note"))
        self.zoom_button.setToolTip(t("zoom_reset"))
        self.zoom_button.setFont(self.owner.fonts.ui(self.owner.lang, 9))
        self._show_zoom()
        self.editor.setPlaceholderText(t("note_placeholder"))
        self.editor.setFont(self.owner.fonts.ui(self.owner.lang, self.text_size()) if not self.editor.toPlainText()
                            else self.owner.fonts.text("", self.text_size()))
        self._auto_direction()

    # ---- zoom
    def text_size(self) -> float:
        return NOTE_SIZE * self.zoom / 100

    def set_zoom(self, percent: int) -> None:
        """The note's text at percent % (10 to 500, in steps of 10), kept for next time."""
        percent = max(ZOOM_MIN, min(ZOOM_MAX, round(percent / ZOOM_STEP) * ZOOM_STEP))
        if percent == self.zoom:
            return
        bar = self.editor.verticalScrollBar()
        share = bar.value() / bar.maximum() if bar.maximum() else 0.0    # the same part of the note stays in view
        self.zoom = percent
        self.owner.settings.set("note_zoom", percent)
        size = self.text_size()
        self.editor.setFont(self.owner.fonts.text("", size) if self.editor.toPlainText() or self.current is not None
                            else self.owner.fonts.ui(self.owner.lang, size))
        self.highlighter.set_size(size)
        bar.setValue(round(share * bar.maximum()))
        self._show_zoom()

    def _show_zoom(self) -> None:
        """"120%" next to the buttons while the note isn't at 100 %, as in Notepad's status bar."""
        self.zoom_button.setText(f"\u200e{self.zoom}%")
        self.zoom_button.setVisible(self.zoom != 100)

    def _auto_direction(self) -> None:
        """Each paragraph of a note goes left-to-right or right-to-left by its own first letter."""
        option = self.editor.document().defaultTextOption()
        option.setTextDirection(Qt.LayoutDirection.LayoutDirectionAuto)
        self.editor.document().setDefaultTextOption(option)

    def _fill_item(self, item: QListWidgetItem, body: str) -> None:
        title = first_line(body)[0][:80] or self.owner.t("empty_note")
        item.setText(isolate(title))
        item.setFont(self.owner.fonts.text(title, 10))
        item.setTextAlignment(lead_alignment())

    def open(self, note_id: int | None) -> None:
        item = self._item_for(note_id)
        if item is not None:
            self.list.setCurrentItem(item)                   # opens it (_picked)

    def _item_for(self, note_id: int | None) -> QListWidgetItem | None:
        for row in range(self.list.count()):
            item = self.list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == note_id:
                return item
        return None

    def refresh(self) -> None:
        self.save()
        o, t = self.owner, self.owner.t
        notes = o.store.notes(o.query)
        self.found = len(notes) if o.query.strip() else 0
        self.title.setText(t("notes"))
        self.extra.setText(t("found", count=len(notes)) if o.query.strip() else "")
        self.list.blockSignals(True)
        self.list.clear()
        for note in notes:
            item = QListWidgetItem()
            self._fill_item(item, note["body"])
            item.setData(Qt.ItemDataRole.UserRole, note["id"])
            item.setToolTip(o.when(note["updated_at"]))
            self.list.addItem(item)
        keep = self._item_for(self.current) if self.current is not None else None
        if keep is not None:
            self.list.setCurrentItem(keep)
        self.list.blockSignals(False)
        if keep is None:
            first = self.list.item(0)
            if first is not None:
                self.list.setCurrentItem(first)          # opens it (_picked)
            else:
                self._load(None)
        self.remove.setEnabled(self.current is not None)

    def _picked(self, item: QListWidgetItem | None, previous=None) -> None:
        self.leave()
        self._load(item.data(Qt.ItemDataRole.UserRole) if item is not None else None)

    def _load(self, note_id: int | None) -> None:
        note = self.owner.store.note(note_id) if note_id is not None else None
        self.current = note["id"] if note is not None else None
        self._loading = True
        self.editor.setPlainText(note["body"] if note is not None else "")
        self._loading = False
        self.editor.setFont(self.owner.fonts.text("", self.text_size()) if note is not None else
                            self.owner.fonts.ui(self.owner.lang, self.text_size()))
        self._auto_direction()
        cursor = self.editor.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.editor.setTextCursor(cursor)
        self.remove.setEnabled(self.current is not None)

    def _typed(self) -> None:
        if self._loading:
            return
        text = self.editor.toPlainText()
        if self.current is None:
            if not text.strip():
                return
            self.current = self.owner.store.add_note(text)
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, self.current)
            self.list.blockSignals(True)
            self.list.insertItem(0, item)
            self.list.setCurrentItem(item)
            self.list.blockSignals(False)
            self.editor.setFont(self.owner.fonts.text("", self.text_size()))
            self.remove.setEnabled(True)
        item = self._item_for(self.current)
        if item is not None:
            self._fill_item(item, text)
        self._timer.start()

    def save(self) -> None:
        self._timer.stop()
        if self.current is not None and not self._loading:
            self.owner.store.save_note(self.current, self.editor.toPlainText())

    def leave(self) -> None:
        """Saves the open note; a note left empty is removed."""
        self.save()
        if self.current is not None and not self.editor.toPlainText().strip():
            self.owner.store.delete_note(self.current)
            item = self._item_for(self.current)
            if item is not None:
                self.list.blockSignals(True)
                self.list.takeItem(self.list.row(item))
                self.list.blockSignals(False)
            self.current = None

    def new_note(self) -> None:
        self.leave()
        self.list.blockSignals(True)
        self.list.setCurrentItem(None)
        self.list.clearSelection()
        self.list.blockSignals(False)
        self._load(None)
        self.editor.setFocus()

    def delete_note(self) -> None:
        if self.current is None:
            return
        o = self.owner
        title = first_line(self.editor.toPlainText())[0][:60] or o.t("empty_note")
        if not self.editor.toPlainText().strip() or ask(o, o.t("confirm_delete_note", title=title), o.t("delete")):
            o.store.delete_note(self.current)
            self.current = None
            self.refresh()


class CodeRow(Row):
    def __init__(self, card: "CodesCard", code):
        super().__init__()
        self.card, self.owner, self.code = card, card.owner, code
        self.locked = code["locked"] is not None
        t, fonts = self.owner.t, self.owner.fonts
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 5, 4, 5)
        layout.setSpacing(8)
        if self.locked:
            lock = QLabel()
            lock.setPixmap(glyph_icon(G["lock"], "#e3b341").pixmap(14, 14))
            lock.setToolTip(t("locked_tip"))
            layout.addWidget(lock)
        self.name = ElidedLabel("codeName")
        self.name.set_full(code["title"])
        self.name.setFont(fonts.text(code["title"], 10.5))
        self.name.setAlignment(lead_alignment())
        layout.addWidget(self.name, 2)
        self.preview = ElidedLabel("codePreview")
        self.preview.setFont(fonts.mono(9.5))
        self.preview.setAlignment(lead_alignment())
        layout.addWidget(self.preview, 3)
        self.eye = None
        if self.locked:
            self.eye = icon_button(G["view"], t("show"), checkable=True)
            self.eye.toggled.connect(self._reveal)
            layout.addWidget(self.eye)
        else:
            self.setToolTip(plain_tip(code["body"]))
        self.copy = icon_button(G["copy"], t("copy"), text=t("copy"))
        self.copy.setObjectName("copyButton")
        self.copy.clicked.connect(lambda: card.copy(self))
        layout.addWidget(self.copy)
        self.more = icon_button(G["more"], t("more"))
        self.more.clicked.connect(self._menu)
        layout.addWidget(self.more)
        self._show_preview(None)

    def _show_preview(self, secret: str | None) -> None:
        if self.locked and secret is None:
            self.preview.set_full("•" * 12)
            return
        line, more = first_line(secret if secret is not None else self.code["body"])
        self.preview.set_full(line + ("  …" if more else ""))

    def _reveal(self, on: bool) -> None:
        if not on:
            self._show_preview(None)
            return

        def show():
            secret = self.owner.vault.decrypt(self.code["locked"])
            self._show_preview(secret if secret is not None else "?")
            after(self, SECRET_SHOW_MS, lambda: self.eye.setChecked(False))

        if not self.owner.with_vault(show):
            self.eye.blockSignals(True)
            self.eye.setChecked(False)
            self.eye.blockSignals(False)

    def flash_copied(self) -> None:
        self.copy.setText(self.owner.t("copied"))
        self.copy.setIcon(glyph_icon(G["check"], GREEN))
        after(self, COPIED_MS, self._unflash)

    def _unflash(self) -> None:
        self.copy.setText(self.owner.t("copy"))
        self.copy.setIcon(glyph_icon(G["copy"]))

    def mouseDoubleClickEvent(self, event):
        self.card.edit(self.code["id"])

    def _menu(self) -> None:
        t = self.owner.t
        menu = QMenu(self)
        menu.setLayoutDirection(QGuiApplication.layoutDirection())
        menu.addAction(t("edit"), lambda: self.card.edit(self.code["id"]))
        if self.locked:
            menu.addAction(t("unlock"), lambda: self.card.set_lock(self.code["id"], False))
        else:
            menu.addAction(t("lock"), lambda: self.card.set_lock(self.code["id"], True))
        menu.addSeparator()
        menu.addAction(t("delete"), lambda: self.card.delete(self.code["id"]))
        menu.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))


class CodesCard(Card):
    def __init__(self, owner: "TNotes"):
        super().__init__(owner, "codes", G["code"])
        self.lock_now = icon_button(G["unlock"], color="#e3b341")
        self.lock_now.clicked.connect(self.lock)
        self.add = icon_button(G["add"])
        self.add.clicked.connect(lambda: self.add_code())
        self.tools.addWidget(self.lock_now)
        self.tools.addWidget(self.add)
        self.list = RowList()
        self.box.addWidget(self.list, 1)

    def retranslate(self) -> None:
        super().retranslate()
        t = self.owner.t
        self.title.setText(t("codes"))
        self.lock_now.setToolTip(t("lock_now"))
        self.add.setToolTip(t("add_code"))

    def refresh(self) -> None:
        o, t = self.owner, self.owner.t
        codes = o.store.codes(o.query)
        self.found = len(codes) if o.query.strip() else 0
        self.title.setText(t("codes"))
        self.extra.setText(t("found", count=len(codes)) if o.query.strip() else "")
        self.list.set_rows([CodeRow(self, code) for code in codes], "" if o.query.strip() else t("no_codes"))
        self.refresh_lock()

    def refresh_lock(self) -> None:
        self.lock_now.setVisible(self.owner.vault.is_unlocked())

    def lock(self) -> None:
        self.owner.vault.lock()
        self.refresh()

    def copy(self, row: CodeRow) -> None:
        o = self.owner
        code = o.store.code(row.code["id"])
        if code is None:
            return
        if code["locked"] is None:
            o.copy_text(code["body"])
            row.flash_copied()
            return

        def copy_secret():
            secret = o.vault.decrypt(code["locked"])
            if secret is not None:
                o.copy_text(secret, secret=True)
                row.flash_copied()
                o.toast(o.t("secret_copied"))
            self.refresh_lock()

        o.with_vault(copy_secret)

    def add_code(self, title: str = "", body: str = "") -> None:
        dialog = CodeDialog(self.owner, title, body, new=True)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.save(None, *dialog.values())

    def edit(self, code_id: int) -> None:
        o = self.owner
        code = o.store.code(code_id)
        if code is None:
            return

        def open_dialog(body: str):
            dialog = CodeDialog(o, code["title"], body, code["locked"] is not None, new=False)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.save(code_id, *dialog.values())

        if code["locked"] is None:
            open_dialog(code["body"])
        else:
            o.with_vault(lambda: open_dialog(o.vault.decrypt(code["locked"]) or ""))

    def save(self, code_id: int | None, title: str, body: str, secret: bool) -> None:
        o = self.owner

        def write(locked: bytes | None):
            if code_id is None:
                o.store.add_code(title, body, locked)
            else:
                o.store.update_code(code_id, title, body, locked)
            self.refresh()

        if secret:
            o.with_vault(lambda: write(o.vault.encrypt(body)))
        else:
            write(None)

    def set_lock(self, code_id: int, lock: bool) -> None:
        o = self.owner
        code = o.store.code(code_id)
        if code is None:
            return
        if lock:
            o.with_vault(lambda: (o.store.update_code(code_id, code["title"], "", o.vault.encrypt(code["body"])),
                                  self.refresh()))
        else:
            def unlock():
                plain = o.vault.decrypt(code["locked"])
                if plain is not None:
                    o.store.update_code(code_id, code["title"], plain, None)
                self.refresh()
            o.with_vault(unlock)

    def delete(self, code_id: int) -> None:
        o = self.owner
        code = o.store.code(code_id)
        if code is not None and ask(o, o.t("confirm_delete_code", name=code["title"]), o.t("delete")):
            o.store.delete_code(code_id)
            self.refresh_later()


class ClipRow(Row):
    def __init__(self, card: "ClipsCard", clip):
        super().__init__()
        self.card, self.owner, self.clip = card, card.owner, clip
        t = self.owner.t
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 4, 4)
        layout.setSpacing(8)
        when = plain_label("time")
        when.setText(self.owner.when(clip["at"]))
        when.setFont(self.owner.fonts.ui(self.owner.lang, 8.5))
        layout.addWidget(when)
        line, more = first_line(clip["text"])
        self.text = ElidedLabel("clipText")
        self.text.set_full(line + ("  …" if more else ""))
        self.text.setFont(self.owner.fonts.text(line, 10))
        self.text.setAlignment(lead_alignment())
        layout.addWidget(self.text, 1)
        self.setToolTip(plain_tip(clip["text"]))
        self.copy = icon_button(G["copy"], t("copy"))
        self.copy.clicked.connect(lambda: card.copy(clip))
        self.keep = icon_button(G["save"], t("save_to_codes"))
        self.keep.clicked.connect(lambda: card.save_to_codes(clip))
        self.remove = icon_button(G["close"], t("delete"))
        self.remove.clicked.connect(lambda: card.delete(clip["id"]))
        for button in (self.copy, self.keep, self.remove):
            layout.addWidget(button)
        self.on_hover(self.remove)

    def mouseDoubleClickEvent(self, event):
        self.card.copy(self.clip)


class ClipsCard(Card):
    def __init__(self, owner: "TNotes"):
        super().__init__(owner, "clips", G["clipboard"])
        self.clear = icon_button(G["delete"])
        self.clear.clicked.connect(self.clear_all)
        self.tools.addWidget(self.clear)
        self.list = RowList()
        self.box.addWidget(self.list, 1)
        self.dirty = False

    def retranslate(self) -> None:
        super().retranslate()
        self.title.setText(self.owner.t("clipboard"))
        self.clear.setToolTip(self.owner.t("clear_all"))

    def refresh(self) -> None:
        o, t = self.owner, self.owner.t
        self.dirty = False
        clips = o.store.clips(o.query)
        self.found = len(clips) if o.query.strip() else 0
        keeping = bool(o.settings.get("keep_copies"))
        self.title.setText(t("clipboard"))
        if o.query.strip():
            self.extra.setText(t("found", count=len(clips)))
        else:
            self.extra.setText("" if keeping else t("paused"))
        self.clear.setVisible(bool(clips) and not o.query.strip())
        empty = "" if o.query.strip() else (t("no_clips") if keeping else t("clips_paused"))
        self.list.set_rows([ClipRow(self, clip) for clip in clips], empty)

    def copy(self, clip) -> None:
        o = self.owner
        o.copy_text(clip["text"])
        o.store.add_clip(clip["text"], o.settings.get("clip_limit"))     # it is the newest copy now
        o.toast(o.t("copied"))
        self.refresh_later()

    def save_to_codes(self, clip) -> None:
        self.owner.window.codes.add_code(first_line(clip["text"])[0][:40], clip["text"])

    def delete(self, clip_id: int) -> None:
        self.owner.store.delete_clip(clip_id)
        self.refresh_later()

    def clear_all(self) -> None:
        o = self.owner
        if ask(o, o.t("confirm_clear"), o.t("clear_all")):
            o.store.clear_clips()
            self.refresh_later()


class ClickLabel(QLabel):
    """A label that can be clicked (Quick view's little pictures open their file)."""
    clicked = Signal()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()


SHOT_SIZE = QSize(96, 60)                  # Quick view's little pictures, as shown


class ShotRow(Row):
    """One picture, video or GIF in Quick view: a little picture of it (a click opens it), what it is and when, its
    type, size and how big the file is, and buttons to copy it, show it in its folder or move it to the Recycle Bin."""

    def __init__(self, card: "QuickCard", shot):
        super().__init__()
        self.card, self.owner, self.shot = card, card.owner, shot
        o, t = self.owner, self.owner.t
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 5, 4, 5)
        layout.setSpacing(10)
        self.picture = ClickLabel()
        self.picture.setObjectName("thumb")
        self.picture.setFixedSize(SHOT_SIZE + QSize(2, 2))
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setPixmap(card.thumb_pixmap(shot))
        self.picture.setCursor(Qt.CursorShape.PointingHandCursor)
        self.picture.setToolTip(t("quick_open"))
        self.picture.clicked.connect(lambda: card.open(shot))
        layout.addWidget(self.picture)
        texts = QVBoxLayout()
        texts.setContentsMargins(0, 0, 0, 0)
        texts.setSpacing(2)
        self.name = ElidedLabel()
        self.name.set_full(card.title_of(shot))
        self.name.setFont(o.fonts.ui(o.lang, 10))
        self.name.setAlignment(lead_alignment())
        self.details = ElidedLabel("muted")
        self.details.set_full(card.details_of(shot))
        self.details.setFont(o.fonts.ui(o.lang, 8.5))
        self.details.setAlignment(lead_alignment())
        texts.addStretch(1)
        texts.addWidget(self.name)
        texts.addWidget(self.details)
        texts.addStretch(1)
        layout.addLayout(texts, 1)
        self.copy = icon_button(G["copy"], t("copy"))
        self.copy.clicked.connect(lambda: card.copy(shot))
        self.folder = icon_button(G["folder"], t("quick_folder"))
        self.folder.clicked.connect(lambda: card.show_in_folder(shot))
        self.remove = icon_button(G["delete"], t("quick_delete"))
        self.remove.clicked.connect(lambda: card.delete(shot["id"]))
        for button in (self.copy, self.folder, self.remove):
            layout.addWidget(button)
        self.setToolTip(plain_tip(shot["path"]))

    def mouseDoubleClickEvent(self, event):
        self.card.open(self.shot)


class QuickCard(Card):
    """Quick view: draw mode's pictures (saved or copied), videos and GIFs, and pictures copied anywhere
    (Win+Shift+S, Copy image in a browser), newest first. A copied picture is kept as a file in the data folder's
    quick\\ folder (the newest 50, like the Clipboard list; older ones go to the Recycle Bin); the others stay where
    they were saved. A file deleted or moved outside ET-Notes leaves the list. Delete and Clean all move the files to
    the Recycle Bin."""

    def __init__(self, owner: "TNotes"):
        super().__init__(owner, "quick", G["quick"])
        self.clear = icon_button(G["delete"])
        self.clear.clicked.connect(self.clear_all)
        self.tools.addWidget(self.clear)
        self.list = RowList()
        self.box.addWidget(self.list, 1)
        self.dirty = False
        self._pixmaps: dict[tuple[int, float], QPixmap] = {}

    def retranslate(self) -> None:
        super().retranslate()
        self.title.setText(self.owner.t("quick"))
        self.clear.setToolTip(self.owner.t("quick_clear_all"))

    def refresh(self) -> None:
        o, t = self.owner, self.owner.t
        self.dirty = False
        shots = []
        for shot in o.store.shots(o.query):
            if Path(shot["path"]).exists():
                shots.append(shot)
            else:
                o.store.delete_shot(shot["id"])          # deleted or moved outside ET-Notes
        searching = bool(o.query.strip())
        self.found = len(shots) if searching else 0
        self.title.setText(t("quick"))
        self.extra.setText(t("found", count=len(shots)) if searching else "")
        self.clear.setVisible(bool(shots) and not searching)
        self.list.set_rows([ShotRow(self, shot) for shot in shots], "" if searching else t("quick_empty"))

    # what a row shows
    def thumb_pixmap(self, shot) -> QPixmap:
        screen = self.screen() or QGuiApplication.primaryScreen()
        ratio = screen.devicePixelRatio() if screen else 1.0
        key = (shot["id"], ratio)
        if key in self._pixmaps:
            return self._pixmaps[key]
        size = QSize(round(SHOT_SIZE.width() * ratio), round(SHOT_SIZE.height() * ratio))
        pixmap = QPixmap(size)
        pixmap.fill(QColor("#141519"))
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        image = QImage.fromData(bytes(shot["thumb"] or b""))
        if not image.isNull():
            image = image.scaled(size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            p.drawImage((size.width() - image.width()) // 2, (size.height() - image.height()) // 2, image)
        else:
            glyph = glyph_pixmap(G["quick"], round(28 * ratio), GREY)
            p.drawPixmap((size.width() - glyph.width()) // 2, (size.height() - glyph.height()) // 2, glyph)
        if shot["kind"] in ("video", "gif"):          # a little label: ▶ 0:12 or GIF
            seconds = round(shot["seconds"] or 0)
            text = f"▶ {seconds // 60}:{seconds % 60:02d}" if shot["kind"] == "video" else "GIF"
            font = QFont(UI_FAMILY) if UI_FAMILY else QFont()
            font.setPixelSize(round(10 * ratio))
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            box = p.fontMetrics().boundingRect(text).adjusted(round(-5 * ratio), round(-2 * ratio),
                                                               round(5 * ratio), round(2 * ratio))
            box.moveTo(round(4 * ratio), size.height() - box.height() - round(4 * ratio))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 175))
            p.drawRoundedRect(box, 4 * ratio, 4 * ratio)
            p.setPen(QColor(WHITE))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        p.end()
        pixmap.setDevicePixelRatio(ratio)
        self._pixmaps[key] = pixmap
        return pixmap

    def title_of(self, shot) -> str:
        o = self.owner
        name = {"video": "quick_video", "gif": "quick_gif"}.get(shot["kind"]) \
            or ("quick_copied_picture" if shot["origin"] == "clipboard" else "quick_screenshot")
        return f"{o.t(name)}  ·  {o.when(shot['at'])}"

    def details_of(self, shot) -> str:
        path = Path(shot["path"])
        parts = [path.suffix[1:].upper() or shot["kind"].upper()]
        if shot["kind"] == "picture":
            parts.append(f"{shot['width']} × {shot['height']}")
        else:
            seconds = round(shot["seconds"] or 0)
            parts.append(f"{seconds // 60}:{seconds % 60:02d}")
        try:
            size = path.stat().st_size
            parts.append(f"{size / 1024:.0f} KB" if size < 1024 * 1024 else f"{size / 1024 / 1024:.1f} MB")
        except OSError:
            pass
        return "  ·  ".join(parts)

    # what its buttons do
    def open(self, shot) -> None:
        path = Path(shot["path"])
        if not path.exists():
            self.owner.toast(self.owner.t("quick_missing"))
            self.refresh_later()
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def copy(self, shot) -> None:
        self.owner.copy_shot(shot)

    def show_in_folder(self, shot) -> None:
        path = Path(shot["path"])
        if not path.exists():
            self.owner.toast(self.owner.t("quick_missing"))
            self.refresh_later()
            return
        if IS_WINDOWS:
            subprocess.Popen(f'explorer.exe /select,"{path}"')         # the folder, with the file chosen
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def delete(self, shot_id: int) -> None:
        o = self.owner
        shot = o.store.shot(shot_id)
        if shot is None:
            return
        gone, where = pictures.to_recycle_bin(Path(shot["path"]))
        if not gone:
            o.toast(o.t("quick_trash_failed", error=where), 6000)
            return
        o.trashed(where)
        o.store.delete_shot(shot_id)
        o.toast(o.t("quick_trashed"))
        self.refresh_later()

    def clear_all(self) -> None:
        o = self.owner
        shots = o.store.shots()
        if not shots or not ask(o, o.t("quick_confirm_clear", count=len(shots)), o.t("quick_clear_all")):
            return
        moved, problem = 0, ""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for shot in shots:
                gone, where = pictures.to_recycle_bin(Path(shot["path"]))
                if gone:
                    o.trashed(where)
                    o.store.delete_shot(shot["id"])
                    moved += 1
                else:
                    problem = problem or where
        finally:
            QApplication.restoreOverrideCursor()
        o.toast(o.t("quick_trash_failed", error=problem) if problem else o.t("quick_trashed_many", count=moved),
                6000)
        self.refresh_later()


# ---------------------------------------------------------------- the window: panels that move

PANEL_ORDER = ("today", "notes", "quick", "clips", "codes")     # the ⋯ menu's order
PANEL_NAMES = {"today": "today", "notes": "notes", "quick": "quick", "clips": "clipboard", "codes": "codes"}
PANELS_VERSION = 1                                             # of the saved panel layout


class Panel(QDockWidget):
    """A card as a panel that moves. Its title row is the handle: dragged, it moves the panel to another place in
    the window, onto another panel (they share the place, as tabs) or out of the window (a window of its own); a
    double-click on it does that too, and back. A closed panel opens again from the ⋯ menu."""

    def __init__(self, card: Card):
        super().__init__()
        self.card = card
        card.panel = self
        self.setObjectName(f"panel-{card.name}")
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetFloatable
                         | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.setTitleBarWidget(card.head)
        self.setWidget(card)
        self.topLevelChanged.connect(card.show_floating)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.isFloating():       # as in the window: Esc hides ET-Notes
            self.card.owner.hide_window()
            return
        super().keyPressEvent(event)


class MainWindow(QWidget):
    def __init__(self, owner: "TNotes"):
        super().__init__()
        self.owner = owner
        self.expanded = ""                                   # the panel shown alone, if one is
        self._before_expand: QByteArray | None = None        # the layout before that
        self._hidden_with_window: list[Panel] = []           # panel windows away while ET-Notes is hidden
        self._default_sizes = False                          # the default layout's sizes, once the window has its own
        self._touched = False
        self.setObjectName("main")
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(owner.icon)
        self.setMinimumSize(700, 460)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 12)
        outer.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(6)
        logo = QLabel()
        logo.setPixmap(owner.icon.pixmap(24, 24))
        name = QLabel(APP_NAME)
        name.setObjectName("appName")
        font = QFont(UI_FAMILY) if UI_FAMILY else QFont()
        font.setPointSizeF(12 * SIZE_SCALE)
        font.setWeight(QFont.Weight.DemiBold)
        name.setFont(font)
        self.hint = QLabel()
        self.hint.setObjectName("chip")
        self.found_box = QHBoxLayout()                       # while searching: closed panels that have matches
        self.found_box.setSpacing(4)
        self.found_chips: list[QToolButton] = []
        self.search = LineEdit()
        self.search.setObjectName("search")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(glyph_icon(G["search"]), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setFixedWidth(270)
        self.search.textChanged.connect(owner.search_changed)
        self.draw_button = icon_button(G["draw"])
        self.draw_button.clicked.connect(lambda: owner.start_drawing(step_aside=True))
        self.pin = icon_button(G["pin"], checkable=True)
        self.pin.toggled.connect(owner.set_on_top)
        self.menu_button = icon_button(G["more"])
        self.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.update_button = icon_button(G["update"], color=WHITE)     # only there while a new version waits
        self.update_button.setObjectName("update")
        self.update_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.update_button.clicked.connect(owner.update_clicked)
        self.update_button.hide()
        head.addWidget(logo)
        head.addWidget(name)
        head.addSpacing(10)
        head.addWidget(self.hint)
        head.addStretch(1)
        head.addLayout(self.found_box)
        head.addWidget(self.update_button)
        head.addSpacing(4)
        head.addWidget(self.search)
        head.addWidget(self.draw_button)
        head.addWidget(self.pin)
        head.addWidget(self.menu_button)
        outer.addLayout(head)

        # The panels live in a QMainWindow inside this window (it does the moving, the tabs and the panel windows).
        self.panels = QMainWindow()
        self.panels.setObjectName("panels")
        self.panels.setWindowFlags(Qt.WindowType.Widget)
        self.panels.setDockNestingEnabled(True)
        self.panels.setDockOptions(QMainWindow.DockOption.AnimatedDocks | QMainWindow.DockOption.AllowNestedDocks
                                   | QMainWindow.DockOption.AllowTabbedDocks)
        self.panels.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)
        self.today = TodayCard(owner)
        self.notes = NotesCard(owner)
        self.quick = QuickCard(owner)
        self.clips = ClipsCard(owner)
        self.codes = CodesCard(owner)
        self.cards: list[Card] = [self.today, self.notes, self.quick, self.clips, self.codes]
        self.docks: dict[str, Panel] = {card.name: Panel(card) for card in self.cards}
        for dock in self.docks.values():
            dock.visibilityChanged.connect(lambda visible: self.update_found())
        self.notes.split.splitterMoved.connect(lambda *args: self.save_layout())
        outer.addWidget(self.panels, 1)

        self.toast = QLabel(self)
        self.toast.setObjectName("toast")
        self.toast.setWordWrap(True)
        self.toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast.hide)

        find = QShortcut(QKeySequence(QKeySequence.StandardKey.Find), self)
        find.activated.connect(lambda: (self.search.setFocus(), self.search.selectAll()))

    def retranslate(self) -> None:
        o, t = self.owner, self.owner.t
        self.hint.setText(t("hotkey_hint", key=shortcut_label(o.settings.get("shortcut"))))
        self.hint.setFont(o.fonts.ui(o.lang, 9))
        self.search.setPlaceholderText(t("search"))
        fit_input(self.search, o.fonts, 10, o.lang, turn=False)
        self.draw_button.setToolTip(f"{t('draw')}  ({shortcut_label(o.settings.get('draw_shortcut'))})")
        self.pin.setToolTip(t("on_top"))
        self.menu_button.setToolTip(t("menu"))
        self.set_update_state(o.update_state)
        for card in self.cards:
            card.retranslate()
        for name, dock in self.docks.items():
            dock.setWindowTitle(f"{t(PANEL_NAMES[name])} - {APP_NAME}")
        self.update_found()

    def set_update_state(self, state: str | None) -> None:
        """The blue button next to the search box: "available" (click to install), "installing" or "restart"."""
        o = self.owner
        names = {"available": "update_ready", "installing": "upd_installing", "restart": "upd_restart"}
        self.update_button.setVisible(state in names)
        if state in names:
            self.update_button.setText(o.t(names[state]))
            self.update_button.setFont(o.fonts.ui(o.lang, 9.5))
            self.update_button.setEnabled(state != "installing")
            self.update_button.setToolTip(o.t("upd_restart_needed" if state == "restart" else "upd_notify"))

    # ---- the panels: where they are, open or closed, one alone, or a window of their own
    def default_panels(self) -> None:
        """Today and Notes on one side, Quick view and Clipboard on the other (sides swapped in Uyghur and Arabic);
        Codes closed, and a window of its own when it opens."""
        host, d = self.panels, self.docks
        if self.expanded:
            self.expanded, self._before_expand = "", None
            for card in self.cards:
                card.show_expanded(False)
            self.owner.settings.set("expanded", "")
        rtl = self.owner.lang in RTL_LANGUAGES
        first, second = Qt.DockWidgetArea.LeftDockWidgetArea, Qt.DockWidgetArea.RightDockWidgetArea
        if rtl:
            first, second = second, first
        for dock in d.values():
            host.removeDockWidget(dock)
            dock.setFloating(False)
        host.addDockWidget(first, d["today"])
        host.splitDockWidget(d["today"], d["notes"], Qt.Orientation.Vertical)
        host.addDockWidget(second, d["quick"])
        host.splitDockWidget(d["quick"], d["clips"], Qt.Orientation.Vertical)
        host.addDockWidget(second, d["codes"])
        for name in ("today", "notes", "quick", "clips"):
            d[name].show()
        codes = d["codes"]
        codes.setFloating(True)
        codes.hide()
        size, centre = QSize(440, 520), self.geometry().center()
        codes.setGeometry(QRect(QPoint(centre.x() - size.width() // 2, centre.y() - size.height() // 2), size))
        self._default_sizes = True
        if self.isVisible():
            QTimer.singleShot(0, self.default_sizes)
        self.update_found()

    def default_sizes(self) -> None:
        """Half of the width for each side; Today a bit higher than Notes, Quick view a bit lower than Clipboard."""
        if not self._default_sizes:
            return
        self._default_sizes = False
        d, width = self.docks, self.panels.width()
        self.panels.resizeDocks([d["today"], d["quick"]], [width // 2, width - width // 2], Qt.Orientation.Horizontal)
        self.panels.resizeDocks([d["today"], d["notes"]], [380, 300], Qt.Orientation.Vertical)
        self.panels.resizeDocks([d["quick"], d["clips"]], [330, 350], Qt.Orientation.Vertical)

    def panel_state(self) -> QByteArray:
        """The panels' layout as it is (with one shown alone: as it was before)."""
        if self.expanded and self._before_expand is not None:
            return self._before_expand
        return self.panels.saveState(PANELS_VERSION)

    def use_panel_state(self, text: str) -> bool:
        """Puts the panels as a saved layout says (a workspace, or the last one). False when it can't be used."""
        if self.expanded:
            self.set_expanded("")
        data = from_text(text) if text else QByteArray()
        if data.isEmpty() or not self.panels.restoreState(data, PANELS_VERSION):
            return False
        self._default_sizes = False
        for dock in self.docks.values():
            dock.card.show_floating(dock.isFloating())
        self.panels_on_screen()
        self.update_found()
        return True

    def panels_on_screen(self) -> None:
        """A panel window that is off every screen (one that was on a screen that is gone) comes back over ET-Notes."""
        for dock in self.docks.values():
            if dock.isFloating() and not any(screen.availableGeometry().intersects(dock.frameGeometry())
                                             for screen in QGuiApplication.screens()):
                dock.move(self.geometry().center() - dock.rect().center())

    def panel_open(self, name: str) -> bool:
        dock = self.docks[name]
        return not dock.isHidden() or dock in self._hidden_with_window

    def set_panel_open(self, name: str, on: bool) -> None:
        if on:
            self.open_panel(name)
        else:
            self.close_panel(name)

    def open_panel(self, name: str) -> None:
        """From the ⋯ menu or a search button: the panel shows where it was (Codes: a window of its own at first)."""
        dock = self.docks[name]
        if not self.isVisible():
            self.owner.show_window()
        if self.expanded and self.expanded != name and not dock.isFloating():
            self.set_expanded("")
        dock.show()
        dock.raise_()
        if dock.isFloating():
            self.panels_on_screen()
            dock.activateWindow()
        self.update_found()

    def close_panel(self, name: str) -> None:
        if self.expanded == name:
            self.set_expanded("")
        self.docks[name].hide()
        self.update_found()

    def toggle_floating(self, name: str) -> None:
        """A window of its own, or back into the window where it was."""
        dock = self.docks[name]
        if self.expanded == name:
            self.set_expanded("")
        dock.setFloating(not dock.isFloating())
        if dock.isFloating():
            self.panels_on_screen()
            dock.raise_()
            dock.activateWindow()

    def toggle_expanded(self, name: str) -> None:
        self.set_expanded("" if self.expanded == name else name)

    def set_expanded(self, name: str) -> None:
        """One panel alone in the window (its expand button), or all again as they were."""
        dock = self.docks.get(name)
        if dock is None or dock.isFloating() or dock.isHidden():
            name = ""
        if name == self.expanded:
            return
        if self.expanded and self._before_expand is not None:
            self.panels.restoreState(self._before_expand, PANELS_VERSION)
        self._before_expand = None
        if name:
            self._before_expand = self.panels.saveState(PANELS_VERSION)
            for other in self.docks.values():
                if other is not dock and not other.isFloating():
                    other.hide()
            dock.show()
            dock.raise_()
        self.expanded = name
        for card in self.cards:
            card.show_expanded(bool(name))
        self.owner.settings.set("expanded", name)
        self.update_found()

    def update_found(self) -> None:
        """While searching: a button for each closed panel that has matches (Codes is closed at first)."""
        o = self.owner
        wanted = [card for card in self.cards if o.query.strip() and card.found and not self.panel_open(card.name)]
        for chip in self.found_chips:
            chip.hide()
            chip.deleteLater()
        self.found_chips = []
        for card in wanted:
            chip = icon_button(card.glyph, o.t("open_panel"), o.t("found_in", name=o.t(PANEL_NAMES[card.name]),
                                                                   count=card.found), color=LIGHT_BLUE)
            chip.setObjectName("foundChip")
            chip.setFont(o.fonts.ui(o.lang, 9))
            chip.clicked.connect(lambda checked=False, n=card.name: self.open_panel(n))
            self.found_box.addWidget(chip)
            self.found_chips.append(chip)

    # ---- size and place, remembered
    def save_layout(self) -> None:
        settings = self.owner.settings
        if self.owner.screenshotting:
            return
        settings.set("geometry", to_text(self.saveGeometry()))
        settings.set("splits", {"notes": to_text(self.notes.split.saveState())})
        if self.isVisible():          # while hidden, the panel windows are away too: the layout saved then stands
            settings.set("panels", to_text(self.panel_state()))

    def restore_layout(self) -> None:
        settings = self.owner.settings
        geometry = settings.get("geometry")
        if not (geometry and self.restoreGeometry(from_text(geometry))):
            screen = QGuiApplication.primaryScreen().availableGeometry()
            self.resize(min(1100, screen.width() - 80), min(720, screen.height() - 80))
            self.move(screen.center() - self.rect().center())
        splits = settings.get("splits") or {}
        if not (splits.get("notes") and self.notes.split.restoreState(from_text(splits["notes"]))):
            self.notes.split.setSizes([170, 330])
        self.default_panels()
        self.use_panel_state(settings.get("panels") or "")
        self.set_expanded(settings.get("expanded") or "")

    # ---- messages
    def show_toast(self, text: str, ms: int = 2600) -> None:
        self.toast.setText(text)
        self.toast.setFont(self.owner.fonts.text(text, 10))
        self.toast.setMaximumWidth(max(200, self.width() - 80))
        self.toast.adjustSize()
        self.toast.move((self.width() - self.toast.width()) // 2, self.height() - self.toast.height() - 20)
        self.toast.raise_()
        self.toast.show()
        self._toast_timer.start(ms)

    # ---- events
    def showEvent(self, event):
        if not self._touched:
            self._touched = True
            windows_touches(self)
        super().showEvent(event)
        if not event.spontaneous():                    # the panel windows come back with ET-Notes
            for dock in self._hidden_with_window:
                dock.show()
            self._hidden_with_window = []
        if self._default_sizes:
            QTimer.singleShot(0, self.default_sizes)

    def hideEvent(self, event):
        super().hideEvent(event)
        if not event.spontaneous():                    # ET-Notes hides (not minimised): its panel windows go too
            self._hidden_with_window = [dock for dock in self.docks.values()
                                        if dock.isFloating() and not dock.isHidden()]
            for dock in self._hidden_with_window:
                dock.hide()

    def closeEvent(self, event):
        if self.owner.quitting:
            event.accept()
            return
        event.ignore()
        self.owner.hide_window()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.search.text():
                self.search.clear()
            else:
                self.owner.hide_window()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.isVisible():
            self.save_layout()
        if self.toast.isVisible():
            self.toast.move((self.width() - self.toast.width()) // 2, self.height() - self.toast.height() - 20)

    def moveEvent(self, event):
        super().moveEvent(event)
        if self.isVisible():
            self.save_layout()


class WorkspaceDialog(Dialog):
    """Saves the panels' layout as a workspace, under a name (the ⋯ menu, Workspace)."""

    def __init__(self, owner: "TNotes", name: str):
        t = owner.t
        super().__init__(owner, t("workspace_save_title"))
        self.setMinimumWidth(400)
        self.add_text(t("workspace_save_text"))
        self.name = self.add_field(t("workspace_name"), value=name)
        self.name.setMaxLength(40)
        self.name.selectAll()
        self.body.addWidget(self.err)
        self.add_buttons(t("save"), t("cancel"))
        self.name.setFocus()

    def accept(self):
        o = self.owner
        name = " ".join(self.name.text().split())
        if not name:
            self.show_error(o.t("workspace_no_name"))
            return
        if name in o.workspaces() and name != (o.settings.get("workspace") or "") \
                and not ask(o, o.t("workspace_replace", name=name), o.t("save"), parent=self):
            return
        self.name.setText(name)
        super().accept()


# ---------------------------------------------------------------- the app

class TNotes(QObject):
    hotkeyPressed = Signal(int)      # which shortcut: HOTKEY_OPEN or HOTKEY_DRAW
    _relay = Signal(object)          # brings a job from a background thread to the window thread (later())

    def __init__(self, app: QApplication, place: str = "front", screenshots: Path | None = None,
                 updated: bool = False, check: bool = False):
        """place: where the window is at the start: in "front", "behind" the other programs, "minimized", or not there
        (only in the "tray")."""
        super().__init__()
        self.app = app
        self.settings = Settings(SETTINGS_PATH)
        self.store = st.Store(DB_PATH)
        self.vault = vt.Vault(self.store)
        self.locales = load_locales()
        if "language" not in self.settings.saved:        # a first start: speak the computer's own language
            self.settings.set("language", system_language(self.locales))
        wanted = self.settings.get("language")
        self.lang = wanted if wanted in self.locales else "en"
        self.strings: dict = {}
        self.qlocale = QLocale(QT_LOCALES["en"])
        self.fonts = Fonts()
        self.icon = QIcon(str(ICON_PATH))
        self.query = ""
        self.quitting = False
        self.screenshotting = bool(screenshots)
        self.hotkey_ok: bool | None = None
        self.draw_hotkey_ok: bool | None = None
        self.hotkeys = None
        self.drawing: draw.DrawWindow | None = None     # draw mode, while it is on
        self._recorder: record.Recorder | None = None    # draw mode's recordings (made the first time one is)
        self.last_recording = ""                        # the last video or GIF saved
        self._draw_waiting = False                      # draw mode starts in a moment (once ET-Notes stepped aside)
        self._screen_permission_missing = False         # a Mac without the Screen Recording permission
        self._show_after_drawing = False                # ET-Notes stepped aside for draw mode and comes back after
        self._first_show = True
        self._told_tray = False
        self._ignore_clipboard_until = 0.0
        self._secret_on_clipboard = ""
        self.trash_log: list[str] = []              # a test copy: where its files went in the Recycle Bin
        self._day = dt.date.today()
        self.update_state: str | None = None    # None, "available" (on GitHub), "installing" or "restart" (on disk)
        self._update_busy = False               # a check runs in the background
        self._install_auto = False              # the install running now started by itself (no dialogs if it fails)
        self._update_tries: dict[str, int] = {}     # how often each new version was tried by itself
        self._new_exe = ""                      # the release whose ET-Notes.exe is downloaded and waits for the restart
        self._head_ok = ""                      # the commit (pulled from outside) that was seen to start here
        self._test_idle: float | None = None    # a test says how long nobody has touched the keyboard and the mouse
        self._update_asked = False              # someone asked to check: say what was found, also "nothing new"
        self._update_news: list[str] = []       # what the install question lists: the version and what is new
        self._release: dict = {}                # the release on GitHub the built exe updates to
        self._started_head = ""                 # the git commit a copy from GitHub started with
        self._version_text = VERSION
        self._relay.connect(self._run_job, Qt.ConnectionType.QueuedConnection)

        self.window = MainWindow(self)
        self.tray = QSystemTrayIcon(self.icon, self)
        self.tray.setToolTip(APP_NAME)
        self.tray.activated.connect(self._tray_clicked)
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self._build_menu)
        self.tray.setContextMenu(self.menu)
        self.window.menu_button.setMenu(self.menu)
        self.window.pin.blockSignals(True)
        self.window.pin.setChecked(bool(self.settings.get("on_top")))
        self.window.pin.blockSignals(False)
        if self.settings.get("on_top"):
            self.window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(SEARCH_PAUSE_MS)
        self._search_timer.timeout.connect(self.search_now)
        self._clip_timer = QTimer(self)
        self._clip_timer.setSingleShot(True)
        self._clip_timer.setInterval(150)        # read a moment later: the program that copied may still be busy
        self._clip_timer.timeout.connect(self.read_clipboard)
        self._clip_tries = 0                     # how often it still looks again, when it couldn't be read
        self._clear_timer = QTimer(self)
        self._clear_timer.setSingleShot(True)
        self._clear_timer.timeout.connect(self.clear_secret)
        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(30_000)
        self._tick_timer.timeout.connect(self.tick)
        self._quiet_timer = QTimer(self)         # a new version waits for a quiet moment to take over
        self._quiet_timer.setInterval(1000 if TEST else 10_000)
        self._quiet_timer.timeout.connect(self._restart_when_quiet)

        self.apply_language(self.lang, refresh=False)
        self.window.restore_layout()
        self.server = QLocalServer(self)
        if check:                                # only to see that this version starts here (start_problem)
            return
        if screenshots:
            QTimer.singleShot(0, lambda: self.take_screenshots(screenshots))
            return

        moved = self.store.roll_over(self._day.isoformat())
        if moved:
            log(f"{moved} unfinished task(s) moved to today")
        self.backup()
        self.refresh_all()
        if updated:
            self.window.notes.open(self.settings.get("open_note"))     # the note that was open before the update
        QLocalServer.removeServer(SERVER_NAME)
        if not self.server.listen(SERVER_NAME):
            log(f"single-instance server not started: {self.server.errorString()}")
        self.server.newConnection.connect(self._on_connection)
        if IS_WINDOWS or IS_MAC:
            self.hotkeys = keys.HotkeyListener(self.hotkeyPressed.emit)
            self.hotkeyPressed.connect(self.on_hotkey)
        self.hotkey_ok = self.register_shortcut()
        self.draw_hotkey_ok = self.register_shortcut("draw_shortcut")
        QGuiApplication.clipboard().dataChanged.connect(self._clipboard_changed)
        self._tick_timer.start()
        self.tray.show()
        if CAN_AUTOSTART:
            self.check_autostart()
        remove_old_builds()
        after(self, 10_000, self._remove_old_builds)      # again, once the old copy has surely closed
        self.tray.messageClicked.connect(self._tray_message_clicked)
        threading.Thread(target=self._remember_version, name="version", daemon=True).start()
        if not TEST:
            after(self, 5000, lambda: self.check_updates(quiet=True))
            self._update_timer = QTimer(self)        # ET-Notes stays in the tray for weeks: it looks again every hour
            self._update_timer.setInterval(UPDATE_CHECK_HOURS * 3600 * 1000)
            self._update_timer.timeout.connect(lambda: self.check_updates(quiet=True))
            self._update_timer.start()
        key = shortcut_label(self.settings.get("shortcut"))
        if place == "front":
            self.show_window()
        elif place != "tray":
            self.show_quietly(place == "minimized")
        if updated:
            log(f"started after an update, version {VERSION}")
            self.toast(self.t("upd_done", version=VERSION), 6000)
        elif place != "tray":
            self.tray.showMessage(APP_NAME, self.t("tray_running", key=key), self.icon, 6000)
        taken = [name for name, ok in (("shortcut", self.hotkey_ok), ("draw_shortcut", self.draw_hotkey_ok)) if not ok]
        if taken:                                    # one message, about the first one: the menu changes both
            text = self.t("shortcut_taken", key=shortcut_label(self.settings.get(taken[0])))
            if self.window.isVisible():
                self.toast(text, 8000)
            else:
                self.tray.showMessage(APP_NAME, text, self.icon, 8000)

    # ---- texts, dates and fonts
    def t(self, name: str, /, **args) -> str:
        if IS_MAC and name + "_mac" in self.strings:       # a Mac's own wording (its login items, Keychain, ...)
            name += "_mac"
        text = self.strings.get(name) or self.locales.get("en", {}).get(name) or name
        for placeholder, value in args.items():
            if isinstance(value, int) and not isinstance(value, bool):
                value = self.qlocale.toString(value)          # Arabic digits in Arabic, like the dates
            text = text.replace("{" + placeholder + "}", str(value))
        if IS_MAC:
            for windows, mac in MAC_WORDS.get(self.lang, []):
                text = text.replace(windows, mac)
        return mac_keys(text)

    def title_font(self) -> QFont:
        font = self.fonts.ui(self.lang, 11.5)
        if self.lang != "ug":
            font.setWeight(QFont.Weight.DemiBold)
        return font

    def day_title(self, day: dt.date) -> str:
        today = dt.date.today()
        text = self.qlocale.toString(qdate(day), self.t("date_format"))
        if day.year != today.year:
            text += f" {day.year}"
        relative = {0: "today", -1: "yesterday", 1: "tomorrow"}.get((day - today).days)
        return self.t("day_title", relative=self.t(relative), date=text) if relative else text

    def short_day(self, day: dt.date) -> str:
        relative = {0: "today", -1: "yesterday", 1: "tomorrow"}.get((day - dt.date.today()).days)
        return self.t(relative) if relative else self.qlocale.toString(qdate(day), self.t("short_date_format"))

    def when(self, stamp: str) -> str:
        """14:05 today, "Tue 14:05" this week, otherwise the date."""
        try:
            moment = dt.datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError):
            return ""
        days = (dt.date.today() - moment.date()).days
        clock = moment.strftime("%H:%M")
        if days == 0:
            return clock
        if 0 < days < 7:
            return f"{self.qlocale.toString(qdate(moment.date()), 'ddd')} {clock}"
        return self.qlocale.toString(qdate(moment.date()), self.t("short_date_format"))

    def apply_language(self, code: str, refresh: bool = True) -> None:
        self.lang = code if code in self.locales else "en"
        self.strings = {**self.locales.get("en", {}), **self.locales.get(self.lang, {})}
        self.qlocale = QLocale(QT_LOCALES.get(self.lang, "en_GB"))
        direction = RTL if self.lang in RTL_LANGUAGES else LTR
        self.app.setLayoutDirection(direction)
        self.app.setFont(self.fonts.ui(self.lang))
        self.window.setLayoutDirection(direction)
        self.menu.setLayoutDirection(direction)
        self.window.retranslate()
        self.settings.set("language", self.lang)
        if refresh:
            self.refresh_all()

    def set_language(self, code: str) -> None:
        QTimer.singleShot(0, lambda: self.apply_language(code))     # not while its menu item is still busy

    def refresh_all(self) -> None:
        for card in self.window.cards:
            card.refresh()
        self.window.update_found()

    # ---- the menu (in the tray and behind the ⋯ button)
    def _build_menu(self) -> None:
        m, t = self.menu, self.t
        m.clear()
        m.setLayoutDirection(self.app.layoutDirection())
        m.addAction(f"{t('tray_open')}  ({shortcut_label(self.settings.get('shortcut'))})", self.show_window)
        m.addAction(glyph_icon(G["draw"]), f"{t('draw')}  ({shortcut_label(self.settings.get('draw_shortcut'))})",
                    lambda: self.start_drawing(step_aside=True))
        m.addAction(glyph_icon(G["code"]), t("codes"), lambda: self.window.open_panel("codes"))
        panels = m.addMenu(glyph_icon(G["panels"]), t("panels"))
        for name in PANEL_ORDER:
            action = panels.addAction(glyph_icon(self.window.docks[name].card.glyph), t(PANEL_NAMES[name]))
            action.setCheckable(True)
            action.setChecked(self.window.panel_open(name))
            action.toggled.connect(lambda on, n=name: self.window.set_panel_open(n, on))
        self._workspace_menu(m.addMenu(t("workspace")))
        m.addSeparator()
        languages = m.addMenu(t("language"))
        group = QActionGroup(languages)
        for code in LANGUAGE_ORDER:
            if code in self.locales:
                action = languages.addAction(self.locales[code].get("_language_name", code))
                action.setCheckable(True)
                action.setChecked(code == self.lang)
                group.addAction(action)
                action.triggered.connect(lambda checked=False, c=code: self.set_language(c))
        if CAN_AUTOSTART:
            action = m.addAction(t("autostart"))
            action.setCheckable(True)
            action.setChecked(autostart_enabled())
            action.toggled.connect(self.set_autostart)
        action = m.addAction(t("keep_copies"))
        action.setCheckable(True)
        action.setChecked(bool(self.settings.get("keep_copies")))
        action.toggled.connect(self.set_keep_copies)
        types = m.addMenu(t("picture_type"))
        group = QActionGroup(types)
        for kind in pictures.TYPES:
            action = types.addAction(t(f"picture_{kind}"))
            action.setCheckable(True)
            action.setChecked(kind == self.picture_type())
            group.addAction(action)
            action.triggered.connect(lambda checked=False, k=kind: self.set_picture_type(k))
        m.addAction(t("change_shortcut"), self.change_shortcut)
        if self.vault.has_pin():
            m.addAction(t("pin_change"), self.change_pin)
        m.addAction(t("open_folder"), self.open_folder)
        m.addAction(t("check_updates"), self.update_clicked)
        m.addSeparator()
        version = m.addAction(t("version", version=self._version_text))
        version.setEnabled(False)
        m.addAction(t("quit"), self.quit)

    def _workspace_menu(self, menu: QMenu) -> None:
        """Default, the saved workspaces (the one in use is ticked), save as new, delete."""
        t = self.t
        saved = self.workspaces()
        current = self.settings.get("workspace") or ""
        group = QActionGroup(menu)
        for name in [""] + sorted(saved, key=str.casefold):
            action = menu.addAction(name or t("workspace_default"))
            action.setCheckable(True)
            action.setChecked(name == (current if current in saved else ""))
            group.addAction(action)
            action.triggered.connect(lambda checked=False, n=name: self.use_workspace(n))
        menu.addSeparator()
        menu.addAction(t("workspace_save"), self.save_workspace)
        if saved:
            remove = menu.addMenu(t("workspace_delete"))
            for name in sorted(saved, key=str.casefold):
                remove.addAction(name, lambda n=name: self.delete_workspace(n))

    # ---- workspaces: the panels' layout, saved under a name
    def workspaces(self) -> dict[str, str]:
        saved = self.settings.get("workspaces")
        return {str(k): v for k, v in saved.items() if isinstance(v, str)} if isinstance(saved, dict) else {}

    def use_workspace(self, name: str) -> None:
        """A saved workspace, or "" for the default layout."""
        w = self.window
        if not w.isVisible():
            self.show_window()
        saved = self.workspaces()
        if name and name in saved and w.use_panel_state(saved[name]):
            self.settings.set("workspace", name)
        else:
            w.default_panels()
            self.settings.set("workspace", "")
        w.save_layout()

    def save_workspace(self, name: str | None = None) -> None:
        """Saves the layout as it is under a name (asked for; the tests give it)."""
        self.show_window()
        if name is None:
            current = self.settings.get("workspace") or ""
            suggestion, number = current or self.t("workspace_new"), 2
            while not current and suggestion in self.workspaces():
                suggestion, number = f"{self.t('workspace_new')} {number}", number + 1
            dialog = WorkspaceDialog(self, suggestion)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            name = dialog.name.text()
        saved = dict(self.workspaces())
        saved[name] = to_text(self.window.panel_state())
        self.settings.set("workspaces", saved)
        self.settings.set("workspace", name)
        self.toast(self.t("workspace_saved", name=name))

    def delete_workspace(self, name: str) -> None:
        if name not in self.workspaces() or not ask(self, self.t("workspace_confirm_delete", name=name),
                                                     self.t("delete")):
            return
        saved = dict(self.workspaces())
        saved.pop(name, None)
        self.settings.set("workspaces", saved)
        if self.settings.get("workspace") == name:
            self.settings.set("workspace", "")

    def set_autostart(self, on: bool) -> None:
        try:
            set_autostart(on)
        except OSError as error:
            log(f"start with Windows not changed: {error}")

    def check_autostart(self) -> None:
        """Turns start-with-Windows on the first time (the shortcut only works while ET-Notes runs). Later starts
        keep it pointing at this copy, so a ET-Notes.exe moved from Downloads to Documents still starts."""
        try:
            if not self.settings.get("autostart_done"):
                self.settings.set("autostart_done", True)
                set_autostart(True)
                return
            value, wanted = autostart_value(), subprocess.list2cmdline(launch_command("--tray"))
            if value and value != wanted:
                set_autostart(True)
                log(f"start with Windows now starts {wanted}")
        except OSError as error:
            log(f"start with Windows not set: {error}")

    def set_keep_copies(self, on: bool) -> None:
        self.settings.set("keep_copies", on)
        self.window.clips.refresh()

    def change_shortcut(self) -> None:
        self.show_window()
        ShortcutDialog(self).exec()

    def change_pin(self) -> None:
        self.show_window()
        PinDialog(self, "change").exec()
        self.window.codes.refresh_lock()

    def open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(HOME)))

    def set_on_top(self, on: bool) -> None:
        self.settings.set("on_top", on)
        visible = self.window.isVisible()
        self.window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
        if visible:
            self.window.show()

    # ---- showing and hiding
    def _fill_window(self) -> None:
        """Before the window shows: what waited while it was hidden (another day, new texts and pictures)."""
        self.check_day()
        if self.window.clips.dirty:
            self.window.clips.refresh()
        if self.window.quick.dirty:
            self.window.quick.refresh()

    def show_window(self) -> None:
        w = self.window
        self._fill_window()
        if w.isMinimized():
            w.showNormal()
        w.show()
        w.raise_()
        w.activateWindow()
        if IS_WINDOWS or IS_MAC:
            keys.focus_window(int(w.winId()), 0.3)
        if self._first_show:
            self._first_show = False
            w.today.input.setFocus()

    def show_quietly(self, minimized: bool = False) -> None:
        """The window is back after an update by itself: right behind the program in front, which keeps the keys, or
        minimised, as it was."""
        w = self.window
        self._fill_window()
        w.winId()                                # makes the window itself, if it isn't there yet
        w.windowHandle().setProperty("_q_showWithoutActivating", True)      # (Qt's WA_ShowWithoutActivating, which
        w.show()                                                            # doesn't reach a window that is there)
        w.windowHandle().setProperty("_q_showWithoutActivating", False)
        if (IS_WINDOWS or IS_MAC) and not self.settings.get("on_top"):
            keys.put_behind(int(w.winId()))
        if minimized:                            # (only now: so the panels with a window of their own go with it)
            w.showMinimized()

    def hide_window(self, quiet: bool = False) -> None:
        self.window.notes.save()
        self.window.save_layout()
        self.settings.save_now()
        self.window.hide()
        if not self._told_tray and not self.screenshotting and not quiet:
            self._told_tray = True
            self.tray.showMessage(APP_NAME, self.t("tray_running", key=shortcut_label(self.settings.get("shortcut"))),
                                  self.icon, 5000)

    def toggle_window(self) -> None:
        if self.window.isVisible():
            self.hide_window()
        else:
            self.show_window()

    def on_hotkey(self, number: int = HOTKEY_OPEN) -> None:
        if number == HOTKEY_DRAW:
            self.toggle_drawing()
        elif self.drawing is not None and not self.drawing.mouse_mode:
            self.drawing.go_home()               # as the house button: ET-Notes opens, the drawing and its bar stay
        elif self.window_in_front():
            self.hide_window()
        else:
            self.show_window()

    def window_in_front(self) -> bool:
        """Asks Windows itself: right after a switch to another program, Qt can still think ET-Notes is in front, and
        the shortcut would hide it instead of bringing it back."""
        w = self.window
        if not w.isVisible():
            return False
        if IS_WINDOWS:
            return keys.foreground() == int(w.winId())
        if IS_MAC:
            return keys.foreground() == os.getpid() and w.isActiveWindow()
        return w.isActiveWindow()

    def _tray_clicked(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_window()

    def toast(self, text: str, ms: int = 2600) -> None:
        if self.window.isVisible():
            self.window.show_toast(text, ms)
        else:
            self.tray.showMessage(APP_NAME, text, self.icon, ms)

    # ---- the shortcuts: "shortcut" opens ET-Notes, "draw_shortcut" starts draw mode
    def register_shortcut(self, name: str = "shortcut") -> bool:
        parsed = parse_shortcut(self.settings.get(name)) or parse_shortcut(DEFAULTS[name])
        ok = bool(self.hotkeys) and bool(parsed) and self.hotkeys.set(*parsed, number=HOTKEYS[name])
        if not ok:
            log(f"{name} {self.settings.get(name)} not registered (used by another program?)")
        return ok

    def try_shortcut(self, text: str, name: str = "shortcut") -> str:
        """"" when the new shortcut works, otherwise "invalid" or "taken" (the old one stays)."""
        parsed = parse_shortcut(text)
        if not parsed:
            return "invalid"
        if not self.hotkeys or not self.hotkeys.set(*parsed, number=HOTKEYS[name]):
            self.register_shortcut(name)
            return "taken"
        self.settings.set(name, text)
        if name == "shortcut":
            self.hotkey_ok = True
        else:
            self.draw_hotkey_ok = True
        self.window.retranslate()
        return ""

    # ---- draw mode (draw.py)
    def start_drawing(self, step_aside: bool = False) -> None:
        """Ctrl+Alt+D, the pen button and the menu come here. The shortcut draws on the screen just as it is; from
        the button and the menu ET-Notes steps aside first, and comes back when draw mode ends. In mouse mode they
        draw again, on the screen as it is then."""
        if self.drawing is not None and self.drawing.mouse_mode and not self.quitting:
            if step_aside and self.window.isVisible():
                self._show_after_drawing = True
                self.hide_window(quiet=True)
                self.drawing.draw_again(wait_ms=350)          # until the window and the menu have faded out
            else:
                self.drawing.draw_again()
            return
        if self.drawing is not None or self._draw_waiting or self.quitting:
            return
        self._draw_waiting = True
        self._show_after_drawing = step_aside and self.window.isVisible()
        if self._show_after_drawing:
            self.hide_window(quiet=True)
        after(self, 350 if step_aside else 0, self._open_drawing)   # until the window and the menu have faded out

    def _open_drawing(self) -> None:
        self._draw_waiting = False
        if self.quitting:
            return
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        self._screen_permission_missing = IS_MAC and keys.screen_capture_allowed() is False
        if self._screen_permission_missing:
            keys.ask_screen_capture()                # macOS shows its own question, once; the boards work anyway
        self.drawing = draw.DrawWindow(screen, screen.grabWindow(0), self)
        self.drawing.finished.connect(self._drawing_finished)
        self.drawing.open(hint=not self.settings.get("draw_hint_done"))
        self.settings.set("draw_hint_done", True)
        if IS_WINDOWS or IS_MAC:
            keys.focus_window(int(self.drawing.winId()), 0.3)
        if IS_MAC and self._screen_permission_missing:
            self.drawing.notify(self.t("mac_screen_permission"), 15000)

    def stop_drawing(self) -> None:
        if self.drawing is not None:
            self.drawing.finish()

    def toggle_drawing(self) -> None:
        """The draw shortcut: draw mode on, off again, or (from mouse mode) back to drawing."""
        if self.drawing is None or self.drawing.mouse_mode:
            self.start_drawing()
        else:
            self.stop_drawing()

    def _drawing_finished(self) -> None:
        self.drawing = None
        if self._show_after_drawing:
            self._show_after_drawing = False
            self.show_window()

    # what draw mode asks of ET-Notes, besides t() and the settings
    def text_font(self, text: str, size: float) -> QFont:
        return self.fonts.text(text, size)

    def typing_language(self) -> str:
        return keys.typing_language()

    def next_typing_language(self) -> None:
        keys.next_typing_language()

    def pictures_folder(self) -> Path:
        """Pictures\\ET-Notes, where Save puts drawings. A test copy keeps them in its own folder instead."""
        if os.environ.get("T_NOTES_HOME"):
            return HOME / "drawings"
        pictures = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        return Path(pictures or Path.home() / "Pictures") / APP_NAME

    def log(self, text: str) -> None:
        log(text)

    def videos_folder(self) -> Path:
        """Videos\\ET-Notes, where draw mode's videos go (GIFs go with the pictures). A test copy keeps them in its own
        folder instead."""
        if os.environ.get("T_NOTES_HOME"):
            return HOME / "videos"
        videos = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MoviesLocation)
        return Path(videos or Path.home() / "Videos") / APP_NAME

    def recorder(self) -> record.Recorder:
        """The one recorder. It outlives draw mode: a recording ended by closing draw mode is still saved."""
        if self._recorder is None:
            self._recorder = record.Recorder(self, log=log)
            self._recorder.saved.connect(self.recording_saved)
            self._recorder.failed.connect(self.recording_failed)
        return self._recorder

    def recording_saved(self, path: str, kind: str) -> None:
        """A video or GIF is saved: it goes on the clipboard as a file (to paste into a chat, an email or a folder),
        into Quick view, and ET-Notes says where it is."""
        self.last_recording = path
        log(f"{kind} saved: {path}")
        r = self._recorder
        self.add_shot(path, kind, "recorded", seconds=r.seconds if r else 0.0, size=tuple(r.size) if r else (0, 0),
                      thumb=r.thumb if r else b"")
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(path)])
        self.set_clipboard(mime)
        self._tell(self.t("rec_saved_video" if kind == "video" else "rec_saved_gif", path=draw.short_path(Path(path))))

    def recording_failed(self, error: str) -> None:
        log(f"recording failed: {error}")
        self._tell(self.t("rec_failed", error=self.t(error) if error.startswith("rec_") else error))

    def _tell(self, text: str) -> None:
        if self.drawing is not None:
            self.drawing.notify(text, 7000)
        else:
            self.toast(text, 7000)

    # ---- pictures: draw mode's Save and Copy, the picture type, and Quick view (QuickCard)
    def picture_type(self) -> str:
        kind = self.settings.get("picture_type")
        return kind if kind in pictures.TYPES else "png"

    def set_picture_type(self, kind: str) -> None:
        if kind not in pictures.TYPES:
            return
        if self.drawing is not None:
            self.drawing.set_picture_type(kind)          # it also says so, and updates its save buttons' tips
        else:
            self.settings.set("picture_type", kind)

    def quick_folder(self) -> Path:
        """Where Quick view keeps copied pictures: quick\\ in the data folder."""
        return HOME / "quick"

    def save_picture(self, image: QImage) -> Path:
        """Draw mode's Save: into Pictures\\ET-Notes as the picture type says, and into Quick view."""
        path = pictures.save(image, Path(self.pictures_folder()), time.strftime("ET-Notes %Y-%m-%d %H.%M.%S"),
                             self.picture_type())
        log(f"picture saved: {path.name}")
        self.add_shot(path, "picture", "saved", image=image)
        return path

    def copy_picture(self, image: QImage) -> None:
        """Draw mode's Copy: the picture goes on the clipboard, and a moment later into Quick view."""
        mime = QMimeData()
        mime.setImageData(image)
        self.set_clipboard(mime)
        after(self, 60, lambda: self.keep_picture(image, "copied"))

    def keep_copied_picture(self) -> None:
        """A picture copied anywhere (Win+Shift+S, Copy image): into Quick view, unless it is the same as the last."""
        image = QGuiApplication.clipboard().image()
        if image.isNull() or image.width() * image.height() > 64_000_000:
            return
        flat = image.convertToFormat(QImage.Format.Format_ARGB32)    # (kept in a name while its pixels are read)
        digest = hashlib.sha1(bytes(flat.constBits())).hexdigest()
        if digest != self.store.newest_copy_digest():
            self.keep_picture(image, "clipboard", digest)

    def keep_picture(self, image: QImage, origin: str, digest: str = "") -> None:
        """A copied picture as a file in quick\\ (as the picture type says) and in Quick view. Only the newest
        copies are kept (as many as copied texts); older ones go to the Recycle Bin."""
        try:
            path = pictures.save(image, self.quick_folder(), time.strftime("Copied %Y-%m-%d %H.%M.%S"),
                                 self.picture_type())
        except OSError as error:
            log(f"copied picture not kept: {error}")
            return
        self.add_shot(path, "picture", origin, image=image, digest=digest)
        for shot in self.store.extra_copies(self.settings.get("clip_limit")):
            gone, where = pictures.to_recycle_bin(Path(shot["path"]))
            if gone:
                self.trashed(where)
                self.store.delete_shot(shot["id"])
            else:
                log(f"an old copied picture didn't go to the Recycle Bin: {where}")

    def add_shot(self, path, kind: str, origin: str, image: QImage | None = None, seconds: float = 0.0,
                 size: tuple = (0, 0), thumb: bytes = b"", digest: str = "") -> None:
        if image is not None:
            size = (image.width(), image.height())
            thumb = thumb or pictures.thumbnail(image)
        self.store.add_shot(str(path), kind, origin, size[0], size[1], seconds, digest, thumb)
        if self.window.isVisible():
            self.window.quick.refresh_later()
        else:
            self.window.quick.dirty = True

    def trashed(self, where: str) -> None:
        """A file went to the Recycle Bin (a test copy remembers where, so its tests can clear it away again)."""
        if TEST and where:
            self.trash_log.append(where)

    def copy_shot(self, shot) -> None:
        """Quick view's copy button: the file (to paste in a chat, an email or a folder), and a picture as a picture
        too (to paste in Paint or a document)."""
        path = Path(shot["path"])
        if not path.exists():
            self.toast(self.t("quick_missing"))
            self.window.quick.refresh_later()
            return
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(path))])
        if shot["kind"] == "picture":
            image = QImage(str(path))
            if not image.isNull():
                mime.setImageData(image)
        self.set_clipboard(mime)
        self.toast(self.t("quick_copied"))

    def screen_picture(self, window: QWidget) -> QPixmap:
        """The screen under draw mode as it is now (after mouse mode; draw mode's own windows have stepped aside)."""
        screen = window.screen() or QGuiApplication.primaryScreen()
        return screen.grabWindow(0)

    def focus(self, window: QWidget) -> None:
        if IS_WINDOWS or IS_MAC:
            keys.focus_window(int(window.winId()), 0.3)

    def open_tnotes(self) -> None:
        """Draw mode's house button."""
        self.show_window()

    def shortcut_text(self, name: str) -> str:
        return shortcut_label(self.settings.get(name))

    # ---- secrets and copying
    def with_vault(self, then) -> bool:
        """Runs then() once the secret codes are open: asks for the PIN, or to make one the first time."""
        if not vt.AVAILABLE:
            return False
        if not self.vault.is_unlocked():
            dialog = PinDialog(self, "enter" if self.vault.has_pin() else "new")
            if dialog.exec() != QDialog.DialogCode.Accepted or not self.vault.is_unlocked():
                return False
        then()
        self.window.codes.refresh_lock()
        return True

    def set_clipboard(self, mime: QMimeData, private: bool = False) -> None:
        """Every copy ET-Notes makes: it doesn't go in ET-Notes' own lists. A secret is marked private, and so is
        everything a test copy copies, so a real ET-Notes running at the same time (and Win+V history) doesn't keep
        the tests' copies."""
        private = private or TEST
        self._ignore_clipboard_until = time.monotonic() + 1.0
        if private and IS_MAC and mime.hasText() and not (mime.hasImage() or mime.hasUrls()):
            try:                                     # a Mac: the text and its private mark in one write
                if keys.copy_private_text(mime.text()):
                    return
            except Exception as error:  # noqa: BLE001
                log(f"the copy couldn't be marked private: {error}")
        if private:
            mark_private(mime)
        QGuiApplication.clipboard().setMimeData(mime)
        if private and IS_MAC:
            try:
                keys.mark_pasteboard_private()
            except Exception as error:  # noqa: BLE001
                log(f"the copy couldn't be marked private: {error}")

    def copy_text(self, text: str, secret: bool = False) -> None:
        self.set_clipboard(clipboard_mime(text, False), private=secret)
        if secret:
            self._secret_on_clipboard = text
            self._clear_timer.start(SECRET_CLEAR_MS)

    def clear_secret(self) -> None:
        """Takes a copied secret off the clipboard again, unless something else was copied since."""
        if self._secret_on_clipboard and QGuiApplication.clipboard().text() == self._secret_on_clipboard:
            self._ignore_clipboard_until = time.monotonic() + 1.0
            QGuiApplication.clipboard().clear()
        self._secret_on_clipboard = ""

    def _clipboard_changed(self) -> None:
        if self.settings.get("keep_copies"):
            self._clip_tries = 5
            self._clip_timer.start()

    def read_clipboard(self) -> None:
        if time.monotonic() < self._ignore_clipboard_until:
            return
        mime = QGuiApplication.clipboard().mimeData()
        private = is_private(mime) if mime is not None else None
        if private is None and self._clip_tries > 0:     # another program is reading it: look again in a moment
            self._clip_tries -= 1
            self._clip_timer.start()
        if private is not False:                         # never keep a copy that could be a private one
            return
        kind = clipboard_kind(mime)
        if kind == "picture":                        # Win+Shift+S, Copy image: it goes in Quick view
            self.keep_copied_picture()
            return
        if kind != "text":
            return
        text = mime.text()
        if not text.strip() or len(text) > CLIP_MAX_CHARS:
            return
        if self.store.add_clip(text, self.settings.get("clip_limit")):
            if self.window.isVisible():
                self.window.clips.refresh()
            else:
                self.window.clips.dirty = True

    # ---- search
    def search_changed(self, text: str) -> None:
        fit_input(self.window.search, self.fonts, 10, self.lang, turn=False)
        self._search_timer.start()

    def search_now(self) -> None:
        self._search_timer.stop()
        query = self.window.search.text()
        if query != self.query:
            self.query = query
            self.refresh_all()

    # ---- time passing
    def tick(self) -> None:
        self.check_day()
        self.window.codes.refresh_lock()

    def check_day(self) -> None:
        today = dt.date.today()
        if today == self._day:
            return
        old, self._day = self._day, today
        moved = self.store.roll_over(today.isoformat())
        log(f"a new day: {moved} unfinished task(s) moved to {today}")
        self.backup()
        if self.window.today.day == old:
            self.window.today.day = today
        self.window.today.refresh()

    def backup(self) -> None:
        try:
            made = self.store.backup(BACKUP_DIR)
            if made:
                log(f"backup: {made.name}")
        except Exception as error:  # noqa: BLE001 - a failed copy must never stop the app
            log(f"backup failed: {error}")

    # ---- updates: a new version is found, downloaded and started by itself, at a quiet moment. Until then, and when
    # that doesn't work, there is the blue button; the ⋯ menu and the tray message come here too.
    def later(self, job) -> None:
        """Runs job() on the window thread. Widgets must never be touched from a background thread."""
        self._relay.emit(job)

    def _run_job(self, job) -> None:
        job()

    def _remember_version(self) -> None:
        """Runs in a background thread at the start. A copy from GitHub remembers the commit it started with: when
        the files on disk are newer (pulled from outside ET-Notes), a restart finishes the update."""
        code, head, _ = git("rev-parse", "HEAD") if GIT_COPY else (1, "", "")
        self._started_head = head if code == 0 else ""
        self._version_text = version_text()

    def _remove_old_builds(self) -> None:
        if self.update_state != "installing" and not self._new_exe:      # not a download that is still needed
            remove_old_builds()

    def update_clicked(self) -> None:
        if self.update_state == "available":
            self._ask_install()
        elif self.update_state == "restart":
            self._ask_restart()
        elif self.update_state == "installing":
            self.toast(self.t("upd_installing"))
        else:
            self.check_updates(quiet=False)

    def _set_update_state(self, state: str | None) -> None:
        self.update_state = state
        self.window.set_update_state(state)

    def check_updates(self, quiet: bool = False) -> None:
        """Looks for a new version in a background thread. quiet (at the start and every hour): nobody asked, so a new
        version is installed without a question. Otherwise a question shows what is new."""
        if not quiet:
            self._update_asked = True
            self.toast(self.t("upd_installing" if self.update_state == "installing" else "upd_checking"))
        if self._update_busy or self.update_state == "installing":
            return
        self._update_busy = True
        threading.Thread(target=self._check_updates, name="update-check", daemon=True).start()

    def _check_updates(self) -> None:
        """Runs in a background thread; what it finds goes to _update_checked on the window thread."""
        try:
            found = self._look_for_release() if FROZEN else self._look_for_commits()
        except Exception as error:  # noqa: BLE001 - no answer from GitHub, a broken answer, ...
            found = ("problem", "upd_fetch_failed", short(f"{type(error).__name__}: {error}"))
        self.later(lambda: self._update_checked(*found))

    def _look_for_release(self) -> tuple:
        """The built ET-Notes.exe: is there a newer release on GitHub, with a ET-Notes.exe to download?"""
        release = latest_release()
        tag = str(release.get("tag_name") or "")
        if version_tuple(tag) <= version_tuple(VERSION) or not release_asset(release):
            return ("latest",)
        return ("new", tag.lstrip("vV"), release_news(str(release.get("body") or "")), release)

    def _look_for_commits(self) -> tuple:
        """A copy from GitHub: are there new commits on GitHub, or is the version on disk newer than this one?"""
        if not shutil.which("git"):
            return ("problem", "upd_no_git", "")
        if not GIT_COPY:
            return ("problem", "upd_not_repo", "")
        code, _, err = git("fetch", "--quiet", "origin", timeout=120)
        if code == 0:
            code, count, err = git("rev-list", "--count", "HEAD..@{u}")
            if code == 0:
                if int(count or "0") > 0:
                    _, subjects, _ = git("log", "--format=%s", "HEAD..@{u}")
                    return ("new", "", subjects.splitlines()[:8], {"commit": git("rev-parse", "@{u}")[1]})
                _, head, _ = git("rev-parse", "HEAD")
                if not self._started_head or not head or head == self._started_head:
                    return ("latest",)
                if head != self._head_ok:                  # pulled from outside ET-Notes: does it start here?
                    error = start_problem([sys.executable, str(APP_DIR / "tnotes.py")])
                    if error:
                        return ("problem", "upd_no_start", error)
                    self._head_ok = head
                return ("restart",)
        return ("problem", "upd_fetch_failed", short(err) or f"git: exit {code}")

    def _update_checked(self, found: str, *info) -> None:
        self._update_busy = False
        asked, self._update_asked = self._update_asked, False
        if self.update_state == "installing":               # an install started meanwhile: it has the last word
            return
        if found == "new":
            version, news, release = info
            if self._new_exe and self._new_exe == release.get("tag_name"):   # here already, it only has to start
                self._wait_for_restart(asked)
                return
            first = self.update_state != "available"
            self._update_news = ([self.t("version", version=version)] if version else []) + news
            self._release = release
            self._set_update_state("available")
            if asked:
                self._ask_install()
            elif self._installs_itself():
                log(f"update found: installing {version or 'the new commits'} by itself")
                self._start_install(auto=True)
            elif first:
                self.tray.showMessage(APP_NAME, self.t("upd_notify"), self.icon, 10000)
        elif found == "restart":
            if self.update_state != "restart":             # pulled from outside ET-Notes: what is new isn't known
                self._update_news = []
            self._wait_for_restart(asked)
        elif found == "problem":
            name, error = info
            log("update check: " + self.locales["en"].get(name, name).replace("{error}", error))
            if asked:
                self.show_window()
                tell(self, self.t(name, error=error), error=True)
        else:
            self._new_exe = ""                             # (a release that was taken back isn't installed any more)
            self._set_update_state(None)
            if asked:
                self.toast(self.t("upd_latest"))

    def _new_version(self) -> str:
        """The new version's name: the release's tag, or the commit."""
        return str(self._release.get("tag_name") or self._release.get("commit") or "")

    def _installs_itself(self) -> bool:
        """Not on a Mac, where the app is downloaded by hand. Not after a few tries that failed. And not the release that
        was installed last: if this copy is still older than that, it would download it again and again."""
        new = self._new_version()
        return not (IS_MAC and FROZEN) and self._update_tries.get(new, 0) < UPDATE_TRIES \
            and new != self.settings.get("updated_to")

    def _tray_message_clicked(self) -> None:
        if self.update_state == "available":
            self._ask_install()

    def _ask_install(self) -> None:
        self.show_window()
        if ask(self, self.t("upd_available"), self.t("upd_install"), no=self.t("upd_later"),
               details=self._update_news):
            self._start_install()

    def _ask_restart(self) -> None:
        self.show_window()
        if ask(self, self.t("upd_restart_needed"), self.t("upd_restart"), no=self.t("upd_later"),
               details=self._update_news):
            self.finish_update()
        else:
            self._quiet_timer.start()                      # later: by itself, at a quiet moment

    def _start_install(self, auto: bool = False) -> None:
        """Gets the new version in the background. auto: nobody asked for it, so nothing pops up, and it takes over at a
        quiet moment. Otherwise it does so as soon as it is here."""
        if self.update_state != "available":
            return
        self._install_auto, self._new_exe = auto, ""
        if IS_MAC and FROZEN:              # a Mac app can't swap itself: the new .dmg is downloaded by hand
            QDesktopServices.openUrl(QUrl(str(self._release.get("html_url") or RELEASES_PAGE)))
            tell(self, self.t("upd_mac_download"))
            return
        self._set_update_state("installing")
        if auto:
            self._update_tries[self._new_version()] = self._update_tries.get(self._new_version(), 0) + 1
        else:
            self.toast(self.t("upd_installing"), 6000)
        threading.Thread(target=self._install_update, args=(dict(self._release),), name="update-install",
                         daemon=True).start()

    def _install_update(self, release: dict) -> None:
        """Runs in a background thread. The built exe downloads its new self; a copy from GitHub runs git pull."""
        try:
            if FROZEN:
                name, error = "upd_download_page", download_exe_update(release_asset(release))
                if not error:
                    name, error = "upd_no_start", start_problem([str(new_exe_path())])
                    if error:
                        remove_old_builds()                # (the download goes too)
            else:
                name, error = pull_update()
        except Exception as problem:  # noqa: BLE001 - whatever happens, this version keeps running
            name, error = "upd_pull_failed", short(f"{type(problem).__name__}: {problem}")
        if error:
            log(f"update failed: {error}")
            self.later(lambda: self._install_failed(name, error))
        else:
            self.later(self._install_ready)

    def _install_ready(self) -> None:
        """The new version is on this computer, and it runs. (The exe waits next to this one: a running ET-Notes still
        reads parts of its own file.)"""
        if FROZEN:
            self._new_exe = self._new_version()
        asked, self._update_asked = self._update_asked, False
        if self._install_auto:
            self._wait_for_restart(asked)
        else:
            self.finish_update()

    def _wait_for_restart(self, asked: bool) -> None:
        self._set_update_state("restart")
        self._ask_restart() if asked else self._restart_when_quiet()

    def quiet(self) -> bool:
        """Would a restart disturb nobody now? Nothing is open or half typed in ET-Notes (only the panels' fields count:
        a closed dialog keeps its text), no copied secret is on the clipboard, and nobody has touched the keyboard and
        the mouse for a while."""
        w = self.window
        if self.drawing is not None or self._draw_waiting or (self._recorder is not None and self._recorder.busy()) \
                or self._secret_on_clipboard or self.open_dialogs() or QApplication.activePopupWidget() is not None \
                or any(field.text().strip() for dock in w.docks.values() for field in dock.findChildren(QLineEdit)):
            return False
        return self.idle() >= (QUIET_OPEN if w.isVisible() and not w.isMinimized() else QUIET_HIDDEN)

    def idle(self) -> float:
        """How many seconds nobody has touched the keyboard and the mouse (or what a test says)."""
        return self._test_idle if self._test_idle is not None else keys.idle_seconds()

    def _restart_when_quiet(self) -> None:
        """A new version waits: it takes over now if that disturbs nobody, else this comes back every ten seconds."""
        if self.update_state != "restart":
            self._quiet_timer.stop()
        elif self.quiet():
            self.finish_update(auto=True)
        elif not self._quiet_timer.isActive():
            self._quiet_timer.start()

    def finish_update(self, auto: bool = False) -> None:
        """The last step of an update: the downloaded exe takes this one's place, and the new version starts."""
        self._quiet_timer.stop()
        self._install_auto = auto
        if self._new_exe:
            new, self._new_exe = self._new_exe, ""
            error = swap_in_new_exe()
            if error:
                log(f"update failed: {error}")
                self._install_failed("upd_download_page", error)
                return
            self.settings.set("updated_to", new)
            log(f"updated to {new}")
        self.restart(auto)

    def _install_failed(self, name: str, error: str) -> None:
        self._set_update_state("available")
        asked, self._update_asked = self._update_asked, False
        if self._install_auto and not asked:     # by itself: no window or dialog, the blue button and a tray message
            self._install_auto = False
            if self._update_tries.get(self._new_version(), 0) <= 1:        # (once, not again after every try)
                self.tray.showMessage(APP_NAME, self.t("upd_notify"), self.icon, 10000)
            return
        self.show_window()
        if name == "upd_download_page" and not TEST:       # the exe: the new one can still be downloaded by hand
            QDesktopServices.openUrl(QUrl(str(self._release.get("html_url") or RELEASES_PAGE)))
        tell(self, self.t(name, error=error), error=True)

    def restart(self, auto: bool = False) -> None:
        """Starts the new version and closes this one. The new copy's window comes where this one's is. (auto: nobody
        clicked, so it only comes to the front if it was there.)"""
        w = self.window
        place = "tray" if not w.isVisible() else "minimized" if w.isMinimized() else \
            "behind" if auto and not self.window_in_front() else "front"
        if not auto:
            self.toast(self.t("upd_restarting"), 3000)
        self.window.notes.save()
        self.window.save_layout()
        self.settings.set("open_note", w.notes.current)
        self.settings.save_now()
        if self.hotkeys:
            self.hotkeys.stop()                  # the new copy takes over the shortcut ...
        self.server.close()                      # ... and the name a second start looks for
        try:
            subprocess.Popen(launch_command(*([] if place == "front" else [f"--{place}"]), "--updated"),
                             cwd=str(APP_DIR), env=fresh_environment())
        except OSError as error:                 # keep running as before
            log(f"restart failed: {error}")
            self.server.listen(SERVER_NAME)
            if IS_WINDOWS or IS_MAC:
                self.hotkeys = keys.HotkeyListener(self.hotkeyPressed.emit)
                self.hotkey_ok = self.register_shortcut()
                self.draw_hotkey_ok = self.register_shortcut("draw_shortcut")
            self._set_update_state("restart")
            if not auto:
                tell(self, self.t("upd_pull_failed", error=short(str(error))), error=True)
            return
        after(self, 300, self.quit)

    def open_dialogs(self) -> list[QDialog]:
        return [w for w in QApplication.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible()]

    # ---- quitting
    def quit(self) -> None:
        self.quitting = True
        self.tray.hide()
        self.app.quit()

    def shutdown(self) -> None:
        """Runs when the app closes, also when Windows shuts down: nothing typed may get lost."""
        try:
            self.window.notes.save()
            self.window.save_layout()
        except Exception as error:  # noqa: BLE001
            log(f"saving on exit failed: {error}")
        self.settings.save_now()
        if self._secret_on_clipboard:
            self.clear_secret()
        if self._recorder is not None and self._recorder.busy():
            self._recorder.finish_now()            # a recording that is still on is saved first
        if self.hotkeys:
            self.hotkeys.stop()
        self.store.close()
        log("closed")

    # ---- the second copy, and test commands
    def _on_connection(self) -> None:
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.readyRead.connect(lambda s=socket: self._on_command(s))
            socket.disconnected.connect(socket.deleteLater)

    def _on_command(self, socket: QLocalSocket) -> None:
        while socket.canReadLine():
            line = bytes(socket.readLine()).decode("utf-8", "replace").strip()
            try:
                reply = self._command(line)
            except Exception as error:  # noqa: BLE001
                reply = {"error": f"{type(error).__name__}: {error}"}
            if reply is not None:
                socket.write((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
                socket.flush()

    def _command(self, line: str):
        name, _, arg = line.partition(" ")
        if name == "show":
            self.show_window()
            return None
        if not TEST:
            return None
        w = self.window
        if name == "state":
            day = w.today.day.isoformat()
            return {"visible": w.isVisible(), "minimized": w.isMinimized(), "active": w.isActiveWindow(),
                    "window": int(w.winId()),
                    "foreground": keys.foreground() if IS_WINDOWS else 0, "lang": self.lang, "query": self.query,
                    "day": day, "expanded": w.expanded, "hotkey_ok": self.hotkey_ok,
                    "draw_hotkey_ok": self.draw_hotkey_ok, "drawing": self.drawing is not None,
                    "tasks": [[task["text"], bool(task["done"])] for task in self.store.tasks_for(day)],
                    "notes": [note["body"] for note in self.store.notes()],
                    "open_note": w.notes.editor.toPlainText(),
                    "codes": [code["title"] for code in self.store.codes()],
                    "clips": [clip["text"] for clip in self.store.clips()][:10],
                    "unlocked": self.vault.is_unlocked(), "toast": w.toast.text() if w.toast.isVisible() else "",
                    "on_top": bool(w.windowFlags() & Qt.WindowType.WindowStaysOnTopHint),
                    "version": VERSION, "version_text": self._version_text, "pid": os.getpid(),
                    "update": self.update_state, "checking": self._update_busy, "quiet": self.quiet(),
                    "idle": round(self.idle(), 1),
                    "update_button": w.update_button.text() if not w.update_button.isHidden() else "",
                    "note_zoom": w.notes.zoom, "note_size": round(w.notes.editor.font().pointSizeF(), 2),
                    "zoom_label": w.notes.zoom_button.text() if not w.notes.zoom_button.isHidden() else "",
                    "note_editor": screen_pixels(w.notes.editor.viewport()),
                    "dialogs": [" | ".join(label.text() for label in dialog.findChildren(QLabel) if label.text())
                                for dialog in self.open_dialogs()]}
        if name == "grab":
            w.grab().save(arg)
            return {"ok": True}
        if name == "add_task":
            w.today.input.setText(arg)
            w.today.add()
            return {"ok": True}
        if name == "search":
            w.search.setText(arg)
            self.search_now()
            return {"ok": True}
        if name == "lang":
            self.apply_language(arg)
            return {"ok": True}
        if name == "expand":
            w.set_expanded(arg)
            return {"ok": True}
        if name == "type_note":
            w.notes.new_note()
            w.notes.editor.setPlainText(arg)
            w.notes.save()
            return {"ok": True}
        if name == "copy_code":
            rows = [w.codes.list.rows.itemAt(i).widget() for i in range(w.codes.list.rows.count() - 1)]
            rows = [row for row in rows if isinstance(row, CodeRow)]
            w.codes.copy(rows[int(arg)])
            return {"ok": True}
        if name == "copy_secret":
            self.copy_text(arg, secret=True)
            return {"ok": True}
        if name == "add_code":
            title, _, body = arg.partition("|")
            self.store.add_code(title, body)
            w.codes.refresh()
            return {"ok": True}
        if name == "launch_command":
            return {"command": subprocess.list2cmdline(launch_command("--tray")), "frozen": FROZEN}
        if name == "image_formats":                      # what pasted and dropped pictures can be
            return {"formats": sorted(bytes(f).decode() for f in QImageReader.supportedImageFormats())}
        if name == "draw":                               # "draw button": as if the pen button was clicked
            if arg == "button":
                w.draw_button.click()
            else:
                self.start_drawing()
            return {"ok": True}
        if name == "draw_state":
            d = self.drawing
            if d is None:
                return {"open": False, "waiting": self._draw_waiting}
            return {"open": True, "window": int(d.winId()), "foreground": keys.foreground() if IS_WINDOWS else 0,
                    **d.state()}
        if name == "draw_grab":                          # the tests only grab the boards: never the real screen
            self.drawing.snapshot().save(arg)
            return {"ok": True}
        if name == "draw_close":
            self.stop_drawing()
            return {"ok": True}
        if name == "draw_record":                        # "draw_record video" / "gif": as if that button was clicked
            if self.drawing is None:
                return {"error": "draw mode is off"}
            (self.drawing.bar.record if arg == "video" else self.drawing.bar.gif).click()
            return {"ok": True}
        if name == "recording":                          # the recorder, also after draw mode
            r = self._recorder
            return {"phase": r.phase if r else "", "kind": r.kind if r else "", "path": r.path if r else "",
                    "seconds": round(r.seconds, 2) if r else 0, "frames": r.frames if r else 0,
                    "size": list(r.size) if r else [0, 0], "saved": self.last_recording,
                    "clipboard": [url.toLocalFile() for url in QGuiApplication.clipboard().mimeData().urls()]}
        if name == "pretend_idle":                       # "pretend_idle 30": nobody touched anything for 30 seconds;
            self._test_idle = float(arg) if arg else None          # "pretend_idle": the real time again
            return {"ok": True}
        if name == "type_task":                          # typed, but not added yet
            w.today.input.setText(arg)
            return {"ok": True}
        if name == "show_quietly":                       # "show_quietly" or "show_quietly minimized"
            self.show_quietly(arg == "minimized")
            return {"ok": True}
        if name == "open_note":                          # by its first letters
            w.notes.open(next((note["id"] for note in self.store.notes() if note["body"].startswith(arg)), None))
            return {"ok": True}
        if name == "update_check":                       # "update_check quiet": as every hour, no questions
            self.check_updates(quiet=arg == "quiet")
            return {"ok": True}
        if name == "update_install":                     # as if "Install update" was clicked
            self._start_install()
            return {"ok": self.update_state == "installing"}
        if name == "close_dialogs":
            dialogs = self.open_dialogs()
            for dialog in dialogs:
                dialog.reject()
            return {"closed": len(dialogs)}
        if name == "accept_dialogs":                     # as if OK / Save / the yes button was clicked
            dialogs = self.open_dialogs()
            for dialog in dialogs:
                dialog.accept()
            return {"accepted": len(dialogs)}
        if name == "quick":                              # Quick view: what it keeps and what its rows show
            rows = [w.quick.list.rows.itemAt(i).widget() for i in range(w.quick.list.rows.count() - 1)]
            rows = [row for row in rows if isinstance(row, ShotRow)]
            mime = QGuiApplication.clipboard().mimeData()
            image = QGuiApplication.clipboard().image()
            return {"shots": [[shot["path"], shot["kind"], shot["origin"], shot["width"], shot["height"],
                               round(shot["seconds"], 2), len(shot["thumb"] or b"")] for shot in self.store.shots()],
                    "rows": [[row.name.full(), row.details.full()] for row in rows],
                    "boxes": [{"row": screen_pixels(row), "picture": screen_pixels(row.picture),
                               "copy": screen_pixels(row.copy), "delete": screen_pixels(row.remove)} for row in rows],
                    "clear": screen_pixels(w.quick.clear) if w.quick.clear.isVisible() else None,
                    "trashed": self.trash_log, "picture_type": self.picture_type(),
                    "clipboard": [url.toLocalFile() for url in mime.urls()] if mime else [],
                    "clipboard_image": [image.width(), image.height()], "toast": w.toast.text()
                    if w.toast.isVisible() else ""}
        if name == "quick_do":                           # "quick_do copy 0", "delete 0", "clear" (asks first)
            action, _, number = arg.partition(" ")
            shots = self.store.shots()
            if action == "clear":
                QTimer.singleShot(0, w.quick.clear_all)
            elif action == "copy":
                w.quick.copy(shots[int(number)])
            elif action == "delete":
                w.quick.delete(shots[int(number)]["id"])
            else:
                return {"error": f"unknown {action}"}
            return {"ok": True}
        if name == "clipboard_kind":                     # how ET-Notes would read what is on the clipboard now
            mime = QGuiApplication.clipboard().mimeData()
            return {"kind": clipboard_kind(mime), "private": bool(mime is not None and is_private(mime))}
        if name == "picture_type":
            self.set_picture_type(arg)
            return {"ok": self.picture_type() == arg}
        if name == "panels":                             # where each panel is, and the workspaces
            host = w.panels
            return {"expanded": w.expanded, "workspace": self.settings.get("workspace") or "",
                    "workspaces": sorted(self.workspaces()), "found": [chip.text() for chip in w.found_chips],
                    "found_boxes": [screen_pixels(chip) for chip in w.found_chips],
                    "host": screen_pixels(host),
                    "panels": {n: {"open": w.panel_open(n), "floating": d.isFloating(), "visible": d.isVisible(),
                                   "area": host.dockWidgetArea(d).name, "box": screen_pixels(d),
                                   "head": screen_pixels(d.card.head), "title": screen_pixels(d.card.title),
                                   "tabs": sorted(o.objectName() for o in host.tabifiedDockWidgets(d)),
                                   "window": int(d.winId()) if d.isFloating() and d.isVisible() else 0,
                                   "float_button": screen_pixels(d.card.float_button),
                                   "close_button": screen_pixels(d.card.close_button)}
                               for n, d in w.docks.items()}}
        if name == "panel":                              # "panel codes open|close|float|dock|alone"
            panel, _, action = arg.partition(" ")
            if action == "open":
                w.open_panel(panel)
            elif action == "close":
                w.close_panel(panel)
            elif action in ("float", "dock"):
                if w.docks[panel].isFloating() != (action == "float"):
                    w.toggle_floating(panel)
            elif action == "alone":
                w.set_expanded(panel)
            else:
                return {"error": f"unknown {action}"}
            return {"ok": True}
        if name == "workspace":                          # "workspace save NAME" / "use NAME" ("" = default) /
            action, _, title = arg.partition(" ")        # "delete NAME" and "dialog" (both ask, a moment later)
            if action == "save":
                self.save_workspace(title)
            elif action == "use":
                self.use_workspace(title)
            elif action == "delete":
                QTimer.singleShot(0, lambda: self.delete_workspace(title))
            elif action == "dialog":
                QTimer.singleShot(0, self.save_workspace)
            else:
                return {"error": f"unknown {action}"}
            return {"ok": True}
        if name == "menu":                               # the ⋯ menu (also the tray's), as it would open now
            self._build_menu()

            def entries(menu: QMenu) -> list:
                out = []
                for action in menu.actions():
                    if action.isSeparator():
                        continue
                    item = {"text": action.text(), "checked": action.isChecked() if action.isCheckable() else None}
                    if action.menu() is not None:
                        item["menu"] = entries(action.menu())
                    out.append(item)
                return out
            return {"menu": entries(self.menu)}
        if name == "menu_do":                            # "menu_do Workspace>Default": as if it was clicked
            self._build_menu()
            menu, found = self.menu, None
            for part in arg.split(">"):
                found = next((a for a in menu.actions() if a.text() == part), None)
                if found is None:
                    return {"error": f"no menu item {part}"}
                if found.menu() is not None:
                    menu = found.menu()
            QTimer.singleShot(0, found.trigger)
            return {"ok": True}
        if name == "hide":
            self.hide_window()
            return {"ok": True}
        if name == "quit":
            QTimer.singleShot(50, self.quit)
            return {"ok": True}
        return {"error": f"unknown command {name}"}

    # ---- pictures for the README and for checking the layout
    def settle(self) -> None:
        for _ in range(4):
            self.app.processEvents()

    def fill_demo(self) -> None:
        """Sample data for the pictures (only into an empty test folder)."""
        s = self.store
        if s.tasks_for(self._day.isoformat()) or s.notes() or s.codes() or s.clips():
            return
        today = self._day
        yesterday = (today - dt.timedelta(days=1)).isoformat()
        s.add_task(yesterday, "توي فىلىمىنىڭ قىسقا كۆرۈنۈشىنى تەييارلاش")
        done = s.add_task(today.isoformat(), "Test Terjiman on the Mac")
        s.set_task_done(done, True)
        s.add_task(today.isoformat(), "Record the voiceover for the reel")
        s.add_task(today.isoformat(), "Send the photos to the couple")
        s.roll_over(today.isoformat())
        s.add_note("Video ideas\nWalk in Rotterdam at night\nSnow in the city centre")
        s.add_note("سىن ئىدىيەلىرى\nكەچتە روتتېردامدا پىيادە مېڭىش\nقار ياغقاندا شەھەر مەركىزى")
        s.add_note("Teaser ideas\nCalm piano, about 1.5 minutes.\nFilm burns at the start, light leaks between "
                   "scenes.\nEnd with the monogram.\n\nئاخىرىدا ئىسىملىرىنى كۆرسىتىش")
        if vt.AVAILABLE:
            self.vault.create("1234")
            s.add_code("KIE API key", "", self.vault.encrypt("kie-demo-key-0000"))
            self.vault.lock()
        s.add_code("Install packages", ".venv\\Scripts\\python.exe -m pip install -r requirements.txt")
        s.add_code("Check the GPU", "nvidia-smi")
        s.add_code("Push to GitHub", "git push origin main")
        for text in ("https://example.com/wedding-music", "ئەتە سائەت 10 دا ئۇچرىشىمىز",
                     "Meeting with the couple at 3 pm", "pip install -r requirements.txt"):
            s.add_clip(text, 50)
        self.demo_shots()

    def demo_shots(self) -> None:
        """Quick view's sample: a drawing, a copied photo, a video and a GIF (made-up pictures, in the test folder)."""
        folder = self.quick_folder()
        folder.mkdir(parents=True, exist_ok=True)

        def picture(top: str, bottom: str, strokes: bool) -> QImage:
            image = QImage(1600, 900, QImage.Format.Format_RGB32)
            p = QPainter(image)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            gradient = QLinearGradient(0, 0, 0, 900)
            gradient.setColorAt(0, QColor(top))
            gradient.setColorAt(1, QColor(bottom))
            p.fillRect(image.rect(), gradient)
            if strokes:
                for index, colour in enumerate(("#ff3b30", "#0a84ff", "#34c759")):
                    p.setPen(QPen(QColor(colour), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    p.drawLine(260, 230 + index * 190, 1340, 330 + index * 150)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#ffd27a"))
                p.drawEllipse(QPointF(1150, 330), 130, 130)
                p.setBrush(QColor("#1d3b2a"))
                p.drawPolygon(QPolygonF([QPointF(0, 900), QPointF(520, 430), QPointF(980, 900)]))
                p.drawPolygon(QPolygonF([QPointF(620, 900), QPointF(1180, 520), QPointF(1600, 900)]))
            p.end()
            return image

        board = picture("#ffffff", "#f1f2f6", True)
        photo = picture("#f08a5d", "#3b1d4f", False)
        frame = picture("#16324f", "#3b1d4f", True)
        for path, kind, origin, image, seconds in (
                (folder / "Sample video.mp4", "video", "recorded", frame, 74.0),
                (folder / "Sample animation.gif", "gif", "recorded", board, 4.8),
                (pictures.save(photo, folder, "Copied sample", "jpg"), "picture", "clipboard", photo, 0.0),
                (pictures.save(board, folder, "ET-Notes sample", "png"), "picture", "saved", board, 0.0)):
            if kind != "picture":
                path.write_bytes(bytes(1_300_000 if kind == "video" else 420_000))     # stand-ins for the files
            self.add_shot(path, kind, origin, image=image, seconds=seconds)

    def take_screenshots(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.fill_demo()
        w = self.window
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        w.resize(1100, 720)
        w.show()

        def grab(widget: QWidget, name: str) -> None:
            self.settle()
            widget.grab().save(str(folder / f"{name}.png"))

        def dialog_picture(dialog: QDialog, name: str) -> None:
            dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            dialog.show()
            grab(dialog, name)
            dialog.close()

        for code in [c for c in LANGUAGE_ORDER if c in self.locales]:
            self.apply_language(code)
            w.search.clear()
            self.search_now()
            w.set_expanded("")
            w.default_panels()                     # the sides as the language reads
            w.notes.list.setCurrentRow(1)
            grab(w, f"main-{code}")
        for code in ("en", "ug"):
            self.apply_language(code)
            w.search.setText("git")
            self.search_now()
            grab(w, f"search-{code}")
            w.search.clear()
            self.search_now()
            w.set_expanded("notes")
            w.notes.list.setCurrentRow(2)
            grab(w, f"notes-{code}")
            w.set_expanded("")
            w.show_toast(self.t("secret_copied"))
            grab(w, f"toast-{code}")
            w.toast.hide()
            dialog_picture(PinDialog(self, "enter"), f"pin-{code}")
            dialog_picture(PinDialog(self, "new"), f"pin-new-{code}")
            dialog_picture(CodeDialog(self, "Push to GitHub", "git push origin main"), f"code-{code}")
            self._update_news = [self.t("version", version="1.2.0"), "Small fixes and improvements"]
            self._set_update_state("available")
            grab(w, f"update-{code}")
            dialog_picture(question(self, self.t("upd_available"), self.t("upd_install"), no=self.t("upd_later"),
                                    details=self._update_news), f"update-dialog-{code}")
            self._set_update_state(None)
            self.draw_picture(folder, code)
        log(f"screenshots saved in {folder}")
        self.app.quit()

    def draw_picture(self, folder: Path, name: str) -> None:
        """Draw mode for the README: the ET-Notes window on a made-up screen, with a few things drawn on it."""
        w = self.window
        self.settle()
        window = w.grab().toImage()
        screen = QImage(1600, 900, QImage.Format.Format_RGB32)
        left, top = (screen.width() - window.width()) // 2, (screen.height() - window.height()) // 2 + 30
        p = QPainter(screen)
        gradient = QLinearGradient(0, 0, screen.width(), screen.height())
        gradient.setColorAt(0, QColor("#16324f"))
        gradient.setColorAt(1, QColor("#3b1d4f"))
        p.fillRect(screen.rect(), gradient)
        p.drawImage(QPoint(left, top), window)
        p.end()

        def box(widget: QWidget) -> QRectF:
            corner = widget.mapTo(w, QPoint(0, 0))
            return QRectF(left + corner.x(), top + corner.y(), widget.width(), widget.height())

        def rows(card: Card) -> list[QWidget]:
            return [card.list.rows.itemAt(i).widget() for i in range(card.list.rows.count() - 1)]

        canvas = draw.DrawWindow(None, screen, self, QRect(0, 0, screen.width(), screen.height()))
        canvas.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        canvas.open()
        task, code, pen, clip = box(rows(w.today)[2]), box(rows(w.quick)[1].name), box(w.draw_button), \
            box(rows(w.clips)[1])
        side = 1 if self.lang in RTL_LANGUAGES else -1           # the arrow comes from outside the window
        edge = task.right() if side > 0 else task.left()
        colour = {name: QColor(value) for name, value in draw.COLOURS.items()}
        canvas.page.items += [
            draw.Stroke("marker", colour["yellow"], 22, [QPointF(code.left() + 4, code.center().y()),
                                                         QPointF(code.right() - 4, code.center().y())]),
            draw.Stroke("arrow", colour["red"], 5, [QPointF(edge + side * 200, task.center().y() + 110),
                                                    QPointF(edge + side * 8, task.center().y() + 4)]),
            draw.Stroke("circle", colour["blue"], 4, [pen.topLeft() + QPointF(-9, -9),
                                                      pen.bottomRight() + QPointF(9, 9)]),
            draw.Stroke("rbox", colour["green"], 4, [clip.topLeft() + QPointF(-4, -3),
                                                     clip.bottomRight() + QPointF(4, 3)]),
            draw.TextBox(canvas.text_font, canvas.page, QRectF(canvas.rect()),
                         QPointF(edge + side * 230, task.center().y() + 122), colour["red"], 26,
                         "ئاۋۋال بۇنى قىلىڭ" if self.lang == "ug" else "Do this first")]
        canvas.rebuild()
        self.settle()
        canvas.snapshot().save(str(folder / f"draw-{name}.png"))
        canvas.set_crop(box(w.docks["quick"]).adjusted(-10, -10, 10, 10))      # the area tool: only Quick view
        canvas.set_tool("crop")
        self.settle()
        canvas.snapshot().save(str(folder / f"area-{name}.png"))
        canvas.bar.hide()
        canvas.hide()
        canvas.deleteLater()


# ---------------------------------------------------------------- start

def another_copy_running(tray_only: bool) -> bool:
    """If ET-Notes already runs, asks it to show its window (unless this is the start-up copy) and returns True."""
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if not socket.waitForConnected(500):
        return False
    if not tray_only:
        if IS_WINDOWS:
            keys.allow_others_to_focus()
        socket.write(b"show\n")
        socket.flush()
        socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


def check_start(app: QApplication) -> int:
    """--check: a new version shows that it starts on this computer. Everything is made as at a real start, but nothing
    shows and nothing runs, and its data folder is an empty one that is deleted afterwards. Every later version has to
    keep this option: the versions before it ask for it, and they don't install a version that has no answer."""
    try:
        notes = TNotes(app, check=True)
        app.processEvents()
        notes.store.close()
        return 0
    except Exception:  # noqa: BLE001 - whatever it is: this version doesn't start here
        log(traceback.format_exc())
        return 1


def main() -> int:
    if IS_WINDOWS:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:  # noqa: BLE001
            pass
    args = sys.argv[1:]
    screenshots = None
    if "--screenshot" in args:
        if not os.environ.get("T_NOTES_HOME"):
            print("--screenshot needs T_NOTES_HOME: the sample data goes into that folder", file=sys.stderr)
            return 2
        index = args.index("--screenshot")
        screenshots = Path(args[index + 1] if index + 1 < len(args) else "screenshots").resolve()
    place = next((name for name in ("tray", "minimized", "behind") if f"--{name}" in args), "front")
    check = "--check" in args
    if check and not os.environ.get("T_NOTES_HOME"):
        print("--check needs T_NOTES_HOME: an empty folder", file=sys.stderr)
        return 2
    HOME.mkdir(parents=True, exist_ok=True)
    start_log()
    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName("T-production")
    QApplication.setApplicationVersion(VERSION)
    QApplication.setStyle("Fusion")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    if not screenshots and not check and another_copy_running(place == "tray"):
        return 0
    app.setWindowIcon(QIcon(str(ICON_PATH)))
    apply_palette(app)
    app.setStyleSheet(STYLE)
    if check:
        os._exit(check_start(app))               # (at once: only the start counts, not how everything is put away)
    notes = TNotes(app, place, screenshots, updated="--updated" in args)
    app.aboutToQuit.connect(notes.shutdown)
    code = app.exec()
    if IS_MAC:
        # Everything is saved (shutdown ran when the app quit). Ending the process here skips Python's own clean-up,
        # where Qt's and pyobjc's objects can go in an order that crashes, and macOS would say ET-Notes quit unexpectedly.
        for stream in (sys.stdout, sys.stderr):
            if stream:
                stream.flush()
        os._exit(code)
    del notes
    return code


if __name__ == "__main__":
    sys.exit(main())
