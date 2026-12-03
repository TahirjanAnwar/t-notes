"""Real-window test of T-Notes, with a test copy (its own data folder, test shortcut Ctrl+Alt+F11) and Notepad.

It works them with real keystrokes and checks that:
  - a normal start opens the window in front, with the cursor in the add-task box; typing + Enter adds a task
  - the shortcut opens T-Notes over another program, closes it again when it is in front; Esc hides it
  - copied text lands in the Clipboard list, but not copies marked private, nor T-Notes' own copies
  - a copied secret is marked private (not in Win+V history) and leaves the clipboard after 30 seconds
  - the languages switch, search works, a note saves itself
  - a second start shows the first copy's window; after a restart everything is still there
It waits until nobody has touched the keyboard or mouse for a few seconds and stops at once if the window it is
about to type into isn't in front, so keystrokes never land in another program. It puts back the clipboard text
and never touches the real T-Notes data or the start-with-Windows list.

    .venv\\Scripts\\python.exe tools\\check_app.py [OUT_DIR] [--exe dist\\T-Notes.exe]

With --exe it checks the built one-file T-Notes.exe instead of tnotes.py, and also that the exe would start with
Windows from its own place and leaves no unpacked files behind in the temp folder.
"""
from __future__ import annotations

import ctypes
import getpass
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import winkeys  # noqa: E402

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtNetwork import QLocalSocket  # noqa: E402

ARGS = sys.argv[1:]
EXE = None
if "--exe" in ARGS:
    _index = ARGS.index("--exe")
    EXE = Path(ARGS[_index + 1]).resolve()
    del ARGS[_index:_index + 2]
OUT = Path(ARGS[0] if ARGS else ROOT / "test-output" / ("exe" if EXE else "app")).resolve()
HOME = OUT / "home"
REAL_HOME = Path(os.environ.get("APPDATA") or Path.home()) / "T-Notes"
PYTHON = ROOT / ".venv" / "Scripts" / "pythonw.exe"
VK_F11, VK_ESCAPE, VK_RETURN = 0x7A, 0x1B, 0x0D
UYGHUR_TASK = "قوي گۆشى ئېلىش"

user32, kernel32 = winkeys.user32, winkeys.kernel32
EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [EnumProc, wintypes.LPARAM]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GetTickCount.restype = wintypes.DWORD
CF_UNICODETEXT = 13

results: list[tuple[str, bool, str]] = []


class Stop(Exception):
    pass


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  ({detail})" if detail else ""), flush=True)
    return ok


# ---------------------------------------------------------------- keyboard, mouse and windows

class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def idle_seconds() -> float:
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    user32.GetLastInputInfo(ctypes.byref(info))
    return (kernel32.GetTickCount() - info.dwTime) / 1000


def wait_until_idle(seconds: float = 4, limit: float = 120) -> None:
    end = time.time() + limit
    while idle_seconds() < seconds:
        if time.time() > end:
            raise Stop("the keyboard or mouse kept being used; try again later")
        time.sleep(0.5)


def type_text(text: str) -> None:
    """Types any text (Uyghur too), one UTF-16 unit at a time."""
    units = text.encode("utf-16-le")
    events = []
    for i in range(0, len(units), 2):
        unit = int.from_bytes(units[i:i + 2], "little")
        for up in (False, True):
            event = winkeys.INPUT()
            event.type = winkeys.INPUT_KEYBOARD
            event.u.ki = winkeys.KEYBDINPUT(0, unit, 0x0004 | (winkeys.KEYEVENTF_KEYUP if up else 0), 0, 0)
            events.append(event)
    winkeys.send(events)


def windows_of(pid: int) -> list[int]:
    found = []

    def visit(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(EnumProc(visit), 0)
    return found


def describe(hwnd: int) -> str:
    title = ctypes.create_unicode_buffer(200)
    user32.GetWindowTextW(hwnd, title, 200)
    return f"'{title.value[:40]}' pid {winkeys.window_pid(hwnd)}"


def must_be_front(hwnd: int, what: str) -> None:
    front = winkeys.foreground()
    if front != hwnd:
        raise Stop(f"{what} isn't in front, so no keys were sent (in front: {describe(front)}, "
                   f"idle {idle_seconds():.1f} s)")


# ---------------------------------------------------------------- the clipboard (straight through Windows)

def open_clipboard() -> None:
    for _ in range(60):
        if user32.OpenClipboard(None):
            return
        time.sleep(0.05)
    raise Stop("the clipboard stayed busy")


def global_copy(data: bytes) -> int:
    handle = kernel32.GlobalAlloc(0x0002, len(data))
    pointer = kernel32.GlobalLock(handle)
    ctypes.memmove(pointer, data, len(data))
    kernel32.GlobalUnlock(handle)
    return handle


def read_format(fmt: int) -> bytes | None:
    handle = user32.GetClipboardData(fmt)
    if not handle:
        return None
    pointer = kernel32.GlobalLock(handle)
    try:
        return ctypes.string_at(pointer, kernel32.GlobalSize(handle))
    finally:
        kernel32.GlobalUnlock(handle)


def get_clipboard() -> str:
    open_clipboard()
    try:
        data = read_format(CF_UNICODETEXT)
    finally:
        user32.CloseClipboard()
    return data.decode("utf-16-le", "replace").split("\0", 1)[0] if data else ""


def set_clipboard(text: str, private: bool = False) -> None:
    open_clipboard()
    try:
        user32.EmptyClipboard()
        user32.SetClipboardData(CF_UNICODETEXT, global_copy(text.encode("utf-16-le") + b"\0\0"))
        if private:      # how password managers mark a copy that clipboard tools must not keep
            fmt = user32.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
            user32.SetClipboardData(fmt, global_copy(b"\x01"))
    finally:
        user32.CloseClipboard()


def clipboard_mark(name: str) -> bytes | None:
    """The data of a marker format on the clipboard, or None when it isn't there."""
    fmt = user32.RegisterClipboardFormatW(name)
    if not user32.IsClipboardFormatAvailable(fmt):
        return None
    open_clipboard()
    try:
        return read_format(fmt) or b""
    finally:
        user32.CloseClipboard()


# ---------------------------------------------------------------- talking to the test copy

def server_for(home: Path) -> str:
    return "T-Notes-" + hashlib.sha1(f"{getpass.getuser()}|{home}".lower().encode()).hexdigest()[:12]


SERVER = server_for(HOME)


def command(line: str, timeout_ms: int = 3000, server: str = SERVER):
    socket = QLocalSocket()
    socket.connectToServer(server)
    if not socket.waitForConnected(timeout_ms):
        raise ConnectionError("the test copy of T-Notes doesn't answer")
    socket.write((line + "\n").encode("utf-8"))
    socket.flush()
    socket.waitForBytesWritten(timeout_ms)
    data, end = b"", time.time() + timeout_ms / 1000
    while not data.endswith(b"\n") and time.time() < end:
        if socket.waitForReadyRead(100):
            data += bytes(socket.readAll())
    socket.disconnectFromServer()
    return json.loads(data.decode("utf-8")) if data.strip() else None


def wait_for(test, timeout: float, what: str):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = command("state")
            if last and test(last):
                return last
        except ConnectionError:
            pass
        time.sleep(0.1)
    raise Stop(f"timed out waiting for: {what} (last state: {json.dumps(last, ensure_ascii=False)[:300]})")


def in_front(state) -> bool:
    return state["visible"] and state["foreground"] == state["window"]


def start(*extra: str) -> subprocess.Popen:
    env = dict(os.environ, T_NOTES_HOME=str(HOME), T_NOTES_TEST="1")
    program = [str(EXE)] if EXE else [str(PYTHON), str(ROOT / "tnotes.py")]
    return subprocess.Popen([*program, *extra], env=env, cwd=str(ROOT))


def stop(process: subprocess.Popen) -> None:
    try:
        command("quit")
    except Exception:  # noqa: BLE001
        pass
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:      # the exe runs T-Notes in a second process: end both
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            pass


def unpacked_folders() -> set[str]:
    """The _MEI... folders in the temp folder, where a one-file exe unpacks itself while it runs."""
    buffer = ctypes.create_unicode_buffer(400)
    kernel32.GetTempPathW(400, buffer)
    return {folder.name for folder in Path(buffer.value).glob("_MEI*")}


def real_tnotes_running() -> bool:
    socket = QLocalSocket()
    socket.connectToServer(server_for(REAL_HOME))
    running = socket.waitForConnected(400)
    socket.disconnectFromServer()
    return running


def run_key_value() -> str:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
            return winreg.QueryValueEx(key, "T-Notes")[0]
    except OSError:
        return ""


# ---------------------------------------------------------------- the test

def main() -> int:
    app = QCoreApplication(sys.argv)  # noqa: F841 - QLocalSocket needs it
    if HOME.exists():
        shutil.rmtree(HOME)
    HOME.mkdir(parents=True)
    (HOME / "settings.json").write_text(json.dumps({"shortcut": "Ctrl+Alt+F11", "language": "en"}),
                                        encoding="utf-8")
    real_running = real_tnotes_running()
    if real_running:
        print("The real T-Notes is running: it would keep the test copies in your list, so the clipboard steps "
              "are skipped (quit it to test them too).")
    run_before = run_key_value()
    real_before = REAL_HOME.exists()
    if EXE:
        if not EXE.exists():
            print(f"{EXE} doesn't exist: build it with tools\\build_exe.cmd")
            return 1
        print(f"Checking the built {EXE}")
        unpacked_before = unpacked_folders()

    print("Waiting until the keyboard and mouse are idle...", flush=True)
    wait_until_idle()
    original_window = winkeys.foreground()
    original_clipboard = get_clipboard()
    process = start()
    notepad = None
    try:
        # 1. A normal start opens the window in front, ready to type a task
        started = time.time()
        state = wait_for(in_front, 15, "the window to open in front")
        check("a normal start opens the window in front", True, f"{time.time() - started:.1f} s")
        check("the test shortcut works", state["hotkey_ok"] is True)
        if EXE:
            reply = command("launch_command") or {}
            wanted = subprocess.list2cmdline([str(EXE), "--tray"])
            check("the exe would start with Windows from its own place",
                  reply.get("frozen") is True and str(reply.get("command", "")).lower() == wanted.lower(),
                  str(reply.get("command")))
        window = state["window"]
        must_be_front(window, "T-Notes")
        type_text("Buy milk")
        winkeys.combo(VK_RETURN)
        type_text(UYGHUR_TASK)
        winkeys.combo(VK_RETURN)
        state = wait_for(lambda s: len(s["tasks"]) == 2, 5, "the typed tasks")
        check("typing + Enter adds tasks (English and Uyghur)",
              state["tasks"] == [["Buy milk", False], [UYGHUR_TASK, False]], json.dumps(state["tasks"],
                                                                                    ensure_ascii=False))
        command(f"grab {OUT / 'typed.png'}")

        # 2. The shortcut over another program, again to close; Esc hides
        notepad = subprocess.Popen(["notepad.exe"])
        end = time.time() + 10
        pad = 0
        while time.time() < end and not pad:
            pad = next(iter(windows_of(notepad.pid)), 0)
            time.sleep(0.1)
        if not pad:
            raise Stop("Notepad didn't open")
        time.sleep(0.5)
        if not winkeys.focus_window(pad, 2.0):
            raise Stop("couldn't bring Notepad to the front")
        must_be_front(pad, "Notepad")
        winkeys.combo(VK_F11, winkeys.VK_CONTROL, winkeys.VK_MENU)
        wait_for(in_front, 5, "the shortcut to bring T-Notes to the front")
        check("the shortcut brings T-Notes over another program", True)
        must_be_front(window, "T-Notes")
        winkeys.combo(VK_F11, winkeys.VK_CONTROL, winkeys.VK_MENU)
        wait_for(lambda s: not s["visible"], 3, "the shortcut to hide T-Notes")
        check("the shortcut hides T-Notes when it is in front", True)
        time.sleep(0.4)
        front = winkeys.foreground()
        if front != pad and not winkeys.focus_window(pad, 2.0):
            raise Stop("couldn't bring Notepad back to the front")
        must_be_front(pad, "Notepad")
        winkeys.combo(VK_F11, winkeys.VK_CONTROL, winkeys.VK_MENU)
        wait_for(in_front, 5, "T-Notes to open again")
        must_be_front(window, "T-Notes")
        winkeys.combo(VK_ESCAPE)
        wait_for(lambda s: not s["visible"], 3, "Esc to hide T-Notes")
        check("Esc hides T-Notes", True)

        # 3. The clipboard list
        command("add_code Test command|git status")      # outside the clipboard steps: the restart checks it too
        if real_running:
            print("SKIP  clipboard steps (the real T-Notes is running)", flush=True)
        else:
            set_clipboard("T-Notes test copy 1")
            state = wait_for(lambda s: s["clips"][:1] == ["T-Notes test copy 1"], 3, "the copy in the list")
            check("a copied text lands in the Clipboard list", True)
            set_clipboard("T-Notes test secret (private)", private=True)
            time.sleep(0.8)
            state = command("state")
            check("a copy marked private is not kept", "T-Notes test secret (private)" not in state["clips"],
                  json.dumps(state["clips"][:3]))
            command("copy_code 0")
            time.sleep(0.8)
            state = command("state")
            check("one click copies a code", get_clipboard() == "git status", repr(get_clipboard()[:40]))
            check("T-Notes' own copies are not added to the list", "git status" not in state["clips"])
            command("copy_secret sk-test-123456")
            time.sleep(0.8)
            state = command("state")
            check("a copied secret is on the clipboard", get_clipboard() == "sk-test-123456")
            history = clipboard_mark("CanIncludeInClipboardHistory")
            check("a copied secret is kept out of Win+V history", history is not None and history[:4] == b"\0\0\0\0",
                  repr(history))
            check("a copied secret is marked private for clipboard tools",
                  clipboard_mark("ExcludeClipboardContentFromMonitorProcessing") is not None)
            check("a copied secret is not added to the list", "sk-test-123456" not in state["clips"])
            print("      waiting 31 s for the secret to leave the clipboard...", flush=True)
            time.sleep(31)
            check("a copied secret leaves the clipboard after 30 s", get_clipboard() == "",
                  repr(get_clipboard()[:40]))

        # 4. Languages, search and a note
        command("show")
        wait_for(lambda s: s["visible"], 3, "the window")
        command("lang ug")
        state = command("state")
        check("the language switches to Uyghur", state["lang"] == "ug")
        command(f"grab {OUT / 'window-ug.png'}")
        command("lang en")
        command("search milk")
        state = command("state")
        check("search filters", state["query"] == "milk")
        command(f"grab {OUT / 'search.png'}")
        command("search ")
        command("type_note Shopping list: milk, bread")       # one line: each command is one line
        state = command("state")
        check("a note saves itself", "Shopping list: milk, bread" in state["notes"], json.dumps(state["notes"]))
        command("hide")

        # 5. A second start shows the first window; after a restart everything is still there
        second = start()
        try:
            code = second.wait(15 if EXE else 8)
        except subprocess.TimeoutExpired:
            second.kill()
            code = None
        check("a second start ends at once", code == 0, f"exit {code}")
        wait_for(lambda s: s["visible"], 5, "the second start to show the first window")
        check("a second start shows the first copy's window", True)
        stop(process)
        process = start("--tray")
        state = wait_for(lambda s: s is not None, 15, "the restart")
        check("a start with --tray stays in the tray", not state["visible"])
        check("tasks, notes and codes are still there after a restart",
              len(state["tasks"]) == 2 and "Shopping list: milk, bread" in state["notes"]
              and "Test command" in state["codes"],
              json.dumps({key: state[key] for key in ("tasks", "notes", "codes")}, ensure_ascii=False))
    except Stop as problem:
        check("test run", False, str(problem))
    finally:
        stop(process)
        if notepad:
            notepad.kill()
        set_clipboard(original_clipboard)
        if original_window:
            winkeys.focus_window(original_window, 1.0)

    if EXE:
        end = time.time() + 10
        while unpacked_folders() - unpacked_before and time.time() < end:
            time.sleep(0.3)
        left = unpacked_folders() - unpacked_before
        check("the exe leaves no unpacked files in the temp folder", not left, ", ".join(sorted(left)))
    check("the start-with-Windows list is not touched", run_key_value() == run_before)
    check("the real data folder is not touched", REAL_HOME.exists() == real_before)
    log = HOME / "t-notes.log"
    problems = [line for line in log.read_text(encoding="utf-8").splitlines()
                if "Traceback" in line or "Error" in line] if log.exists() else []
    check("no errors in the log", not problems, "; ".join(problems[:3]))
    failed = [name for name, ok, _ in results if not ok]
    print()
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
