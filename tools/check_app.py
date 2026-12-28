"""Real-window test of ET-Notes, with a test copy (its own data folder, test shortcut Ctrl+Alt+F11) and Notepad.

It works them with real keystrokes and checks that:
  - a normal start opens the window in front, with the cursor in the add-task box; typing + Enter adds a task
  - the shortcut opens ET-Notes over another program, closes it again when it is in front; Esc hides it
  - copied text lands in the Clipboard list, but not copies marked private, nor ET-Notes' own copies
  - a copied secret is marked private (not in Win+V history) and leaves the clipboard after 30 seconds
  - the languages switch, search works, a note saves itself; Ctrl + the real mouse wheel, Ctrl + plus / minus and
    Ctrl+0 change the note's text size (as in Notepad)
  - a second start shows the first copy's window; after a restart everything is still there, the text size too
  - draw mode (test shortcut Ctrl+Alt+F12), with the real mouse and keys: lines, keys for tools and colours, the
    right button rubs out, Ctrl+Z, moving a line, the white board, pasting and moving a picture, Ctrl+C, Ctrl+S, the
    area (make,
    move and resize it; Ctrl+C, its Copy button and Ctrl+S take only that part; its remove button, its button on the
    bar and Esc take it away), Esc and the pen button (ET-Notes steps aside and comes back). Copy and save only run on
    the white board, so no picture of the real screen is copied or saved; the mouse goes back where it was.
  - the real mouse wheel changes the pen's size, over the board and over the bar's buttons, and the new size shows next
    to the mouse; over a colour it makes that lighter or darker, and with the laser it changes the laser's colour; the
    box button held down offers the box with round corners
  - the text button, a click on the white board and real typing (Uyghur too) make a text box; the wheel and a colour
    change it while typing; the language sign at it changes the keyboard's language (and back again; only where
    Windows has more than one); Esc finishes it, a click opens it again, dragging moves it
  - the draw bar's mouse button over Notepad clears the drawing and the area; undo brings the drawing back, over the
    real screen: a real click goes through it to Notepad and typing goes there; a pen on the bar draws again. The house
    button and the ET-Notes shortcut open ET-Notes and keep the drawing; the draw shortcut draws again; no old area
    comes back; the close button ends it all.
  - recording, for real: a GIF of the white board (3, 2, 1; a line drawn meanwhile is in it, the bar and the 3, 2, 1
    are not; it stops by itself after 5 seconds and lands on the clipboard as a file); a GIF of an area strictly
    inside the test's own Notepad with the bar over it (neither the bar nor its tip is ever in it, also not when a pen
    is clicked meanwhile and the screen is pictured again); and a video of that area while typing there (the
    typing and the drawing are in it, the bar and the red frame around the area are not). Only draw mode's own board
    and that Notepad are ever recorded: the area is used only when Windows says Notepad is what shows at its corners
    and middle.
  - Quick view: draw mode's saved and copied pictures and both recordings are in it, with little pictures; real
    clicks on a row's copy button (a video as a file; a picture as a file and a picture) and delete button (into the
    Recycle Bin); the ⋯ menu's picture type (draw mode then saves a JPG); how copies are read (files from Explorer
    are neither text nor picture; with private copies, so it runs always); a picture copied anywhere lands in it once,
    copied files don't land in the Clipboard list (both only when the real ET-Notes isn't running); Clean all asks,
    then moves everything to the Recycle Bin. The test's files are taken out of the Recycle Bin again at the end
    (only files that came from the test folder).
  - the panels: the ⋯ menu's Codes, Panels and Workspace; Codes as a window of its own that hides and comes back
    with ET-Notes; real clicks on its put-back and close buttons; the Clipboard dragged by its title (the real mouse)
    onto Notes makes tabs; a workspace saved with its dialog (real keys), Default, and the workspace again; while
    searching, a real click on the button for the closed Codes opens it; after a restart the layout is still there.
  - an update by itself: when ET-Notes would restart for it (not while something is open, half typed or a copied secret
    is on the clipboard), and that its window then comes back behind Notepad, which keeps the keys, or minimised.
It waits until nobody has touched the keyboard or mouse for a few seconds and stops at once if the window it is
about to type into isn't in front, so keystrokes never land in another program. It puts back the clipboard (text
or picture) and never touches the real ET-Notes data or the start-with-Windows list.

    .venv\\Scripts\\python.exe tools\\check_app.py [OUT_DIR] [--exe dist\\ET-Notes.exe] [--only text] [--idle 60]

With --exe it checks the built one-file ET-Notes.exe instead of tnotes.py, and also that the exe would start with
Windows from its own place and leaves no unpacked files behind in the temp folder.
--only text checks just the mouse wheel, the box button and the text boxes (under a minute), --only recording just
the recordings (with its own Notepad).
--idle 60 starts only after nobody has touched the keyboard or mouse for 60 seconds (instead of 4), so that it doesn't
take the mouse from somebody who is just reading. It also waits while the real ET-Notes is in draw mode.
"""
from __future__ import annotations

import ctypes
import getpass
import hashlib
import json
import os
import shutil
import struct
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
ONLY = ""
if "--only" in ARGS:
    _index = ARGS.index("--only")
    ONLY = ARGS[_index + 1]
    del ARGS[_index:_index + 2]
IDLE = 4.0
if "--idle" in ARGS:
    _index = ARGS.index("--idle")
    IDLE = float(ARGS[_index + 1])
    del ARGS[_index:_index + 2]
OUT = Path(ARGS[0] if ARGS else ROOT / "test-output" / ("exe" if EXE else "app")).resolve()
HOME = OUT / "home"
REAL_HOME = Path(os.environ.get("APPDATA") or Path.home()) / "T-Notes"
PYTHON = ROOT / ".venv" / "Scripts" / "pythonw.exe"
VK_F11, VK_F12, VK_ESCAPE, VK_RETURN = 0x7A, 0x7B, 0x1B, 0x0D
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
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
CF_UNICODETEXT, CF_DIB, CF_HDROP = 13, 8, 15
INPUT_MOUSE = 0
MOUSE_MOVE, MOUSE_ABSOLUTE, MOUSE_VIRTUALDESK = 0x0001, 0x8000, 0x4000
MOUSE_BUTTONS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010)}     # down, up
MOUSE_WHEEL, WHEEL_STEP = 0x0800, 120
VK_OEM_PLUS, VK_OEM_MINUS = 0xBB, 0xBD
SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010
GWL_EXSTYLE, WS_EX_TOPMOST, WS_EX_TRANSPARENT = -20, 0x0008, 0x0020
DWMWA_CLOAKED = 14
SRCCOPY, CAPTUREBLT = 0x00CC0020, 0x40000000
WM_GETTEXT = 0x000D
BLUE = (0x0a, 0x84, 0xff)                         # draw mode's blue (key 4)
DRAW_WINDOWS = ("ET-Notes - draw bar", "ET-Notes - drawing", "ET-Notes - shapes")
gdi32 = ctypes.WinDLL("gdi32")
dwmapi = ctypes.WinDLL("dwmapi")
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                wintypes.UINT]
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HDC,
                         ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.GetPixel.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.GetPixel.restype = wintypes.DWORD
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]

results: list[tuple[str, bool, str]] = []


class Stop(Exception):
    pass


class Done(Exception):
    """--only: the chosen part is done."""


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


def mouse(flags: int, x: int = 0, y: int = 0) -> None:
    """One real mouse event; x and y are screen pixels (the whole desktop, all screens)."""
    left, top = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    width, height = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
    event = winkeys.INPUT(type=INPUT_MOUSE)
    dx = round((x - left) * 65535 / max(1, width - 1)) if flags & MOUSE_MOVE else 0
    dy = round((y - top) * 65535 / max(1, height - 1)) if flags & MOUSE_MOVE else 0
    extra = MOUSE_ABSOLUTE | MOUSE_VIRTUALDESK if flags & MOUSE_MOVE else 0
    event.u.mi = winkeys.MOUSEINPUT(dx, dy, 0, flags | extra, 0, 0)
    winkeys.send([event])


def mouse_drag(points: list[tuple[int, int]], button: str = "left") -> None:
    """Presses a mouse button at the first point, moves through the others and lets go (always)."""
    down, up = MOUSE_BUTTONS[button]
    mouse(MOUSE_MOVE, *points[0])
    time.sleep(0.05)
    mouse(down)
    try:
        for point in points[1:]:
            time.sleep(0.012)
            mouse(MOUSE_MOVE, *point)
        time.sleep(0.05)
    finally:
        mouse(up)
    time.sleep(0.2)


def cursor_position() -> tuple[int, int]:
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def ctrl_wheel(clicks: int) -> None:
    """Holds Ctrl and turns the real mouse wheel click by click, as a hand does; clicks > 0: up (away from you)."""
    winkeys.send([winkeys._key(winkeys.VK_CONTROL)])
    try:
        for _ in range(abs(clicks)):
            time.sleep(0.1)
            event = winkeys.INPUT(type=INPUT_MOUSE)
            event.u.mi = winkeys.MOUSEINPUT(0, 0, (WHEEL_STEP if clicks > 0 else -WHEEL_STEP) & 0xFFFFFFFF, MOUSE_WHEEL,
                                            0, 0)
            winkeys.send([event])
        time.sleep(0.2)
    finally:
        winkeys.send([winkeys._key(winkeys.VK_CONTROL, True)])


def wheel_at(x: int, y: int, clicks: int, window: int) -> None:
    """Turns the real mouse wheel over x, y (clicks > 0: away from you), only when window is what is there."""
    if root_at(x, y) != window:
        raise Stop(f"another window is where the wheel should turn, so it wasn't turned (there: {describe(root_at(x, y))})")
    mouse(MOUSE_MOVE, x, y)
    time.sleep(0.1)
    for _ in range(abs(clicks)):
        event = winkeys.INPUT(type=INPUT_MOUSE)
        event.u.mi = winkeys.MOUSEINPUT(0, 0, (WHEEL_STEP if clicks > 0 else -WHEEL_STEP) & 0xFFFFFFFF, MOUSE_WHEEL, 0,
                                        0)
        winkeys.send([event])
        time.sleep(0.05)
    time.sleep(0.2)


def root_at(x: int, y: int) -> int:
    """The window a click at x, y would reach (a see-through drawing lets clicks through, so it isn't one)."""
    return winkeys.top_level(user32.WindowFromPoint(wintypes.POINT(x, y)) or 0)


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def windows_from_the_top() -> list[int]:
    """The windows that show, the one on top first."""
    found = []

    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            found.append(int(hwnd))
        return True

    user32.EnumWindows(EnumProc(visit), 0)
    return found


def windows_on_top() -> list[tuple[int, int, int, int]]:
    """Where other programs' windows are that always stay on top (left, top, right, bottom)."""
    own = winkeys.window_pid(command("state")["window"])
    found = []

    def visit(hwnd, _):
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if style & WS_EX_TOPMOST and not style & WS_EX_TRANSPARENT and user32.IsWindowVisible(hwnd) \
                and not user32.IsIconic(hwnd) and winkeys.window_pid(hwnd) != own:
            cloaked = wintypes.DWORD()
            dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            left, top, width, height = window_rect(hwnd)
            if not cloaked.value and width > 1 and height > 1:
                found.append((left, top, left + width, top + height))
        return True

    user32.EnumWindows(EnumProc(visit), 0)
    return found


def open_notepad() -> tuple[subprocess.Popen, int]:
    """The test's own Notepad: its process and its window."""
    process = subprocess.Popen(["notepad.exe"])
    end = time.time() + 10
    while time.time() < end:
        pad = next(iter(windows_of(process.pid)), 0)
        if pad:
            time.sleep(0.5)
            return process, pad
        time.sleep(0.1)
    process.kill()
    raise Stop("Notepad didn't open")


def place_notepad(pad: int) -> None:
    """Puts the test's Notepad at its place. When a window that always stays on top would cover it there, it goes
    beside that window, narrower if it has to."""
    screen_w, screen_h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    usual, y, height = (screen_w // 10, screen_w * 45 // 100), screen_h * 3 // 10, screen_h * 45 // 100
    beside = [(left, right) for left, top, right, bottom in windows_on_top() if top < y + height and bottom > y]
    free = [(x, width) for width in (usual[1], screen_w * 37 // 100, screen_w * 30 // 100)
            for x in (usual[0], *range(0, screen_w - width + 1, 10))
            if all(x + width <= left or x >= right for left, right in beside)]
    x, width = min(free, key=lambda place: (-place[1], abs(place[0] - usual[0])), default=usual)
    user32.SetWindowPos(pad, None, x, y, width, height, SWP_NOZORDER | SWP_NOACTIVATE)
    time.sleep(0.5)


def screen_pixel(x: int, y: int) -> tuple[int, int, int]:
    """One pixel of the screen as you see it, see-through windows included. It is only read, never kept."""
    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(screen)
    bitmap = gdi32.CreateCompatibleBitmap(screen, 1, 1)
    old = gdi32.SelectObject(memory, bitmap)
    gdi32.BitBlt(memory, 0, 0, 1, 1, screen, x, y, SRCCOPY | CAPTUREBLT)
    colour = gdi32.GetPixel(memory, 0, 0)
    gdi32.SelectObject(memory, old)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory)
    user32.ReleaseDC(None, screen)
    return colour & 0xFF, (colour >> 8) & 0xFF, (colour >> 16) & 0xFF


def near_colour(got: tuple[int, int, int], want: tuple[int, int, int], slack: int = 40) -> bool:
    return all(abs(a - b) <= slack for a, b in zip(got, want))


def notepad_text(pad: int) -> str:
    edit = user32.FindWindowExW(pad, None, "Edit", None)
    buffer = ctypes.create_unicode_buffer(4000)
    user32.SendMessageW(edit, WM_GETTEXT, 4000, ctypes.addressof(buffer))
    return buffer.value


def draw_windows_shown() -> list[str]:
    """Draw mode's own windows (the bar, the drawing over the screen) that are still on the screen."""
    found = []

    def visit(hwnd, _):
        title = ctypes.create_unicode_buffer(100)
        user32.GetWindowTextW(hwnd, title, 100)
        if title.value in DRAW_WINDOWS and user32.IsWindowVisible(hwnd):
            found.append(title.value)
        return True

    user32.EnumWindows(EnumProc(visit), 0)
    return found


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


def set_clipboard_picture(width: int, height: int, private: bool = True) -> None:
    """A green test picture on the clipboard, the way Win+Shift+S puts a screenshot there (a DIB). Unless private is
    False it is kept out of the Win+V history (and so out of ET-Notes' Quick view)."""
    header = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 32, 0, width * height * 4, 2835, 2835, 0, 0)
    pixels = bytes((0x46, 0x7D, 0x2D, 0xFF)) * (width * height)
    open_clipboard()
    try:
        user32.EmptyClipboard()
        user32.SetClipboardData(CF_DIB, global_copy(header + pixels))
        if private:
            user32.SetClipboardData(user32.RegisterClipboardFormatW("CanIncludeInClipboardHistory"),
                                    global_copy(b"\0\0\0\0"))
    finally:
        user32.CloseClipboard()


def save_clipboard() -> dict[int, bytes]:
    """The clipboard's text and picture, to put back after the test."""
    open_clipboard()
    try:
        return {fmt: data for fmt in (CF_UNICODETEXT, CF_DIB) if (data := read_format(fmt))}
    finally:
        user32.CloseClipboard()


def restore_clipboard(saved: dict[int, bytes]) -> None:
    open_clipboard()
    try:
        user32.EmptyClipboard()
        for fmt, data in saved.items():
            user32.SetClipboardData(fmt, global_copy(data))
    finally:
        user32.CloseClipboard()


def clipboard_picture_size() -> tuple[int, int] | None:
    open_clipboard()
    try:
        data = read_format(CF_DIB)
    finally:
        user32.CloseClipboard()
    if not data or len(data) < 12:
        return None
    width, height = struct.unpack_from("<ii", data, 4)
    return width, abs(height)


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
        raise ConnectionError("the test copy of ET-Notes doesn't answer")
    socket.write((line + "\n").encode("utf-8"))
    socket.flush()
    socket.waitForBytesWritten(timeout_ms)
    data, end = bytes(socket.readAll()), time.time() + timeout_ms / 1000      # (a fast answer is here already)
    while not data.endswith(b"\n") and time.time() < end:
        socket.waitForReadyRead(100)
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


def state_when(test, timeout: float = 3) -> dict:
    """The state as soon as it is as expected, or as it is after a while: the check after it then says what is wrong."""
    end = time.time() + timeout
    while not test(state := command("state")) and time.time() < end:
        time.sleep(0.1)
    return state


def in_front(state) -> bool:
    return state["visible"] and state["foreground"] == state["window"]


def wait_draw(test, timeout: float, what: str):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = command("draw_state")
            if last and test(last):
                return last
        except ConnectionError:
            pass
        time.sleep(0.1)
    raise Stop(f"timed out waiting for: {what} (last: {json.dumps(last, ensure_ascii=False)[:300]})")


def drawing_in_front(state) -> bool:
    return bool(state.get("open")) and state["foreground"] == state["window"]


def wait_command(name: str, test, timeout: float, what: str):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = command(name)
            if last and test(last):
                return last
        except ConnectionError:
            pass
        time.sleep(0.1)
    raise Stop(f"timed out waiting for: {what} (last: {json.dumps(last, ensure_ascii=False)[:300]})")


def centre_of(d: dict, box: list[float]) -> tuple[int, int]:
    """The middle of something draw mode told the place of, in screen pixels."""
    return tuple(round((d["geometry"][i] + box[i] + box[i + 2] / 2) * d["ratio"]) for i in (0, 1))


def bar_spot(name: str) -> tuple[int, int]:
    """Where a button of the draw bar is on the screen, when Windows says the bar is what is there."""
    d = command("draw_state")
    x, y = centre_of(d, d["bar_buttons"][name])
    there = root_at(x, y)
    if not d["bar_window"] or there != d["bar_window"]:
        raise Stop(f"the draw bar isn't where its {name} button should be (there: {describe(there)})")
    return x, y


def click_bar(name: str) -> None:
    """A real click on a button of the draw bar."""
    mouse_drag([bar_spot(name)])


def drag_bar(x: float, y: float) -> dict:
    """Drags the draw bar by its edge until its corner is at x, y (draw mode's points), and says what is so then."""
    d = command("draw_state")
    left, top, _, height = d["bar"]
    way = [(left + 8 + (x - left) * i / 12, top + height / 2 + (y - top) * i / 12) for i in range(13)]
    points = [tuple(round((d["geometry"][i] + spot[i]) * d["ratio"]) for i in (0, 1)) for spot in way]
    if root_at(*points[0]) != d["bar_window"]:
        raise Stop(f"the draw bar isn't where its edge should be (there: {describe(root_at(*points[0]))})")
    mouse_drag(points)
    return command("draw_state")


def tip_shown(pid: int) -> tuple[int, int, int, int] | None:
    """Where a tip of the test copy shows now (left, top, width, height)."""
    for hwnd in windows_of(pid):
        name = ctypes.create_unicode_buffer(200)
        user32.GetClassNameW(hwnd, name, 200)
        if "ToolTip" in name.value:
            return window_rect(hwnd)
    return None


def hold_bar(name: str, seconds: float, to: tuple[int, int] | None = None) -> None:
    """Holds the real mouse button down on a button of the draw bar, and lets it go there or somewhere else."""
    mouse(MOUSE_MOVE, *bar_spot(name))
    time.sleep(0.05)
    mouse(MOUSE_BUTTONS["left"][0])
    try:
        time.sleep(seconds)
        if to is not None:
            mouse(MOUSE_MOVE, *to)
            time.sleep(0.1)
    finally:
        mouse(MOUSE_BUTTONS["left"][1])
    time.sleep(0.2)


def video_facts(path: Path) -> dict:
    """What ffprobe says about a video, and its first and last frames as pictures (when FFmpeg is on this PC)."""
    probe, ffmpeg = shutil.which("ffprobe"), shutil.which("ffmpeg")
    if not probe or not ffmpeg:
        return {}
    out = subprocess.run([probe, "-v", "error", "-show_entries", "stream=codec_name,width,height:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=60).stdout
    data = json.loads(out or "{}")
    stream = (data.get("streams") or [{}])[0]
    first, last = OUT / f"{path.stem}-first.png", OUT / f"{path.stem}-last.png"
    for where, picture in ((["-ss", "0"], first), (["-sseof", "-0.3"], last)):
        subprocess.run([ffmpeg, "-v", "error", "-y", *where, "-i", str(path), "-frames:v", "1", str(picture)],
                       capture_output=True, timeout=60)
    return {"codec": stream.get("codec_name"), "size": (stream.get("width"), stream.get("height")),
            "seconds": float(data.get("format", {}).get("duration", 0)), "first": first, "last": last}


def reddish(colour) -> bool:
    return colour[0] > 170 and colour[1] < 130 and colour[2] < 130


def check_draw_mode() -> None:
    """Draw mode with the real mouse and keys (see the top of this file)."""
    screen_w, screen_h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    user32.SetCursorPos(screen_w // 2, screen_h // 2)          # draw mode opens on the screen under the mouse
    time.sleep(0.2)
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    d = wait_draw(drawing_in_front, 5, "draw mode to open in front")
    ratio = d["ratio"]
    gx, gy, gw, gh = d["geometry"]
    check("the draw shortcut opens draw mode in front, over the whole screen",
          (round(gw * ratio), round(gh * ratio)) == (screen_w, screen_h), f"{d['geometry']} x {ratio}")
    command("pretend_idle 3600")
    check("no restart for an update while draw mode is open", not command("state")["quiet"])
    command("pretend_idle")
    window = d["window"]

    def at(x: float, y: float) -> tuple[int, int]:
        return round((gx + x) * ratio), round((gy + y) * ratio)

    def track(start, end, steps: int = 14) -> list[tuple[int, int]]:
        return [at(start[0] + (end[0] - start[0]) * i / steps, start[1] + (end[1] - start[1]) * i / steps)
                for i in range(steps + 1)]

    def keys_to_drawing(*vks: int, ctrl: bool = False) -> None:
        must_be_front(window, "draw mode")
        for vk in vks:
            winkeys.combo(vk, *([winkeys.VK_CONTROL] if ctrl else []))
        time.sleep(0.25)

    must_be_front(window, "draw mode")
    mouse_drag(track((300, 400), (580, 470)))
    d = command("draw_state")
    check("dragging the real mouse draws a line", d["items"]["screen"] == ["pen"], str(d["items"]))
    keys_to_drawing(ord("A"), ord("4"))
    mouse_drag(track((300, 620), (700, 520)))
    d = command("draw_state")
    check("A and 4 pick a blue arrow, and it draws one", d["items"]["screen"] == ["pen", "arrow"]
          and (d["tool"], d["colour"]) == ("arrow", "blue"), f"{d['items']} {d['tool']} {d['colour']}")
    must_be_front(window, "draw mode")
    mouse_drag(track((400, 370), (400, 470)), button="right")
    d = command("draw_state")
    check("dragging with the right button rubs a line out", d["items"]["screen"] == ["arrow"], str(d["items"]))
    keys_to_drawing(ord("Z"), ctrl=True)
    d = command("draw_state")
    check("Ctrl+Z brings it back", d["items"]["screen"] == ["pen", "arrow"], str(d["items"]))
    click_bar("move")
    mouse(MOUSE_MOVE, *at(440, 435))
    time.sleep(0.25)
    pointer = command("draw_state")["cursor"]
    must_be_front(window, "draw mode")
    mouse_drag(track((440, 435), (540, 375)))
    after = command("draw_state")
    (x, y, width, height), new = d["lines"][0][1], after["lines"][0][1]
    check("the move button: the mouse over a line is a hand, and dragging moves the line",
          pointer == "OpenHandCursor" and abs(new[0] - x - 100) <= 1 and abs(new[1] - y + 60) <= 1
          and new[2:] == [width, height] and after["selected"] == new and after["lines"][1] == d["lines"][1],
          f"{pointer}, {d['lines'][0][1]} -> {new}")
    keys_to_drawing(ord("A"))

    # The white board: the picture steps happen here, so nothing of the real screen is copied or saved
    keys_to_drawing(ord("W"))
    mouse_drag(track((500, 300), (900, 360)))
    d = command("draw_state")
    check("W shows the white board, with its own drawing", d["page"] == "white" and d["items"]["white"] == ["arrow"]
          and len(d["items"]["screen"]) == 2, f"{d['page']} {d['items']}")
    set_clipboard_picture(320, 200)
    keys_to_drawing(ord("V"), ctrl=True)
    d = wait_draw(lambda s: s["pictures"], 3, "the pasted picture")
    check("Ctrl+V pastes a copied picture (like a Win+Shift+S screenshot), chosen, with the move tool",
          d["tool"] == "move" and d["selected"] is not None and d["pictures"][0][2:] == [round(320 / ratio, 1),
                                                                                       round(200 / ratio, 1)],
          f"{d['pictures']} {d['tool']}")
    x, y, width, height = d["pictures"][0]
    must_be_front(window, "draw mode")
    mouse_drag(track((x + width / 2, y + height / 2), (x + width / 2 + 120, y + height / 2 + 60)))
    d = command("draw_state")
    moved = d["pictures"][0]
    check("dragging it with the mouse moves it", abs(moved[0] - x - 120) <= 1 and abs(moved[1] - y - 60) <= 1,
          f"{[x, y]} -> {moved[:2]}")
    command(f"draw_grab {OUT / 'draw-white-board.png'}")
    keys_to_drawing(ord("C"), ctrl=True)
    time.sleep(0.4)
    size = clipboard_picture_size()
    check("Ctrl+C copies the board as one picture, as big as the screen", size == (screen_w, screen_h), str(size))
    keys_to_drawing(ord("S"), ctrl=True)
    d = wait_draw(lambda s: s["saved"], 3, "the saved picture")
    saved = Path(d["saved"][0])
    check("Ctrl+S saves a PNG, in the test copy's folder (never in your Pictures)",
          saved.exists() and saved.parent == HOME / "drawings" and saved.suffix == ".png", str(saved))

    # The area (S), still on the white board: copy and save take only that part
    def near(got, want, slack: float = 1.5) -> bool:
        return got is not None and len(got) == len(want) and all(abs(a - b) <= slack for a, b in zip(got, want))

    def click(x: float, y: float) -> None:
        must_be_front(window, "draw mode")
        mouse_drag([at(x, y)])

    keys_to_drawing(ord("S"))
    d = command("draw_state")
    check("S picks the area tool (and lets go of the chosen picture)",
          d["tool"] == "crop" and d["crop"] is None and d["selected"] is None,
          f"{d['tool']} {d['crop']} {d['selected']}")
    must_be_front(window, "draw mode")
    mouse_drag(track((200, 150), (600, 450)))
    d = command("draw_state")
    area = d["crop"]
    check("dragging the real mouse makes an area, with its buttons next to it",
          near(area, [200, 150, 400, 300]) and d["crop_buttons"] is not None, f"{area} {d['crop_bar']}")
    x, y, width, height = area or [200, 150, 400, 300]
    mouse(MOUSE_MOVE, *at(x + width / 2, y + height / 2))
    time.sleep(0.25)
    d = command("draw_state")
    check("the mouse over the area shows the move cursor", d["cursor"] == "SizeAllCursor", d["cursor"])
    must_be_front(window, "draw mode")
    mouse_drag(track((x + width / 2, y + height / 2), (x + width / 2 + 60, y + height / 2 + 40)))
    d = command("draw_state")
    area = d["crop"]
    check("dragging inside it moves it", near(area, [x + 60, y + 40, width, height]), f"-> {area}")
    x, y, width, height = area or [x + 60, y + 40, width, height]
    must_be_front(window, "draw mode")
    mouse_drag(track((x + width, y + height), (x + width + 80, y + height + 50)))
    d = command("draw_state")
    area = d["crop"]
    check("dragging its corner makes it bigger", near(area, [x, y, width + 80, height + 50]), f"-> {area}")
    buttons = d["crop_buttons"]
    if area is None or not buttons:
        raise Stop(f"the area or its buttons aren't there ({area} {d['crop_bar']})")
    x, y, width, height = area
    part = (round(width * ratio), round(height * ratio))
    set_clipboard_picture(10, 10)                          # something else on the clipboard first
    keys_to_drawing(ord("C"), ctrl=True)
    time.sleep(0.4)
    size = clipboard_picture_size()
    check("Ctrl+C copies only the area", near(size, part, 1), f"{size}, the area is {part}")
    set_clipboard_picture(10, 10)
    bx, by, bw, bh = buttons["copy"]
    click(bx + bw / 2, by + bh / 2)
    time.sleep(0.4)
    size = clipboard_picture_size()
    check("a real click on the Copy button next to it copies only the area too", near(size, part, 1), str(size))
    keys_to_drawing(ord("S"), ctrl=True)
    d = wait_draw(lambda s: len(s["saved"]) > 1, 3, "the second saved picture")
    saved = Path(d["saved"][1])
    data = saved.read_bytes() if saved.exists() else b""
    size = struct.unpack(">II", data[16:24]) if data[1:4] == b"PNG" else None
    check("Ctrl+S saves only the area", near(size, part, 1), f"{saved.name} {size}")
    bx, by, bw, bh = buttons["clear"]
    click(bx + bw / 2, by + bh / 2)
    d = command("draw_state")
    check("its remove button takes the area away, and draw mode stays",
          d["open"] and d["crop"] is None and d["crop_bar"] is None, f"{d['crop']} {d['crop_bar']}")
    must_be_front(window, "draw mode")
    mouse_drag(track((300, 250), (500, 400)))
    d = command("draw_state")
    made = d["crop"] is not None and d["lit"] == ["crop"]
    click_bar("crop")
    d = command("draw_state")
    check("a real click on the area's button turns it off: the area is gone, the tool from before is back",
          made and d["open"] and d["crop"] is None and d["crop_bar"] is None and d["lit"] == ["move"],
          f"made: {made}, then {d['crop']} {d['lit']}")
    click_bar("crop")
    must_be_front(window, "draw mode")
    mouse_drag(track((300, 250), (500, 400)))
    made = command("draw_state")["crop"] is not None
    keys_to_drawing(VK_ESCAPE)
    d = command("draw_state")
    check("Esc takes a new area away first, and draw mode stays", made and d["open"] and d["crop"] is None,
          f"made: {made}, then {d['crop']}")
    keys_to_drawing(ord("W"))
    d = command("draw_state")
    check("W again goes back to the screen", d["page"] == "screen" and len(d["items"]["screen"]) == 2)
    keys_to_drawing(VK_ESCAPE)
    d = command("draw_state")
    check("Esc ends draw mode", not d["open"])

    # The pen button: ET-Notes steps aside and comes back; the draw shortcut toggles
    command("show")
    wait_for(lambda s: s["visible"], 3, "the window")
    command("draw button")
    d = wait_draw(drawing_in_front, 5, "draw mode from the pen button")
    state = command("state")
    check("the pen button: ET-Notes steps aside for draw mode", not state["visible"] and state["drawing"])
    window = d["window"]
    keys_to_drawing(VK_ESCAPE)
    wait_for(lambda s: s["visible"] and not s["drawing"], 5, "ET-Notes to come back")
    check("... and comes back when draw mode ends", True)
    command("hide")
    time.sleep(0.4)
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    d = wait_draw(drawing_in_front, 5, "draw mode")
    window = d["window"]
    must_be_front(window, "draw mode")
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    d = wait_draw(lambda s: not s["open"], 3, "the draw shortcut to end draw mode")
    check("the draw shortcut ends draw mode again", True)


def check_wheel_and_text() -> None:
    """The mouse wheel's sizes and the text box, with the real mouse and keys, on the white board."""
    screen_w, screen_h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    user32.SetCursorPos(screen_w // 2, screen_h // 2)
    time.sleep(0.2)
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    d = wait_draw(drawing_in_front, 5, "draw mode")
    window, ratio = d["window"], d["ratio"]
    gx, gy, gw, gh = d["geometry"]

    def at(x: float, y: float) -> tuple[int, int]:
        return round((gx + x) * ratio), round((gy + y) * ratio)

    must_be_front(window, "draw mode")
    winkeys.combo(ord("W"))
    winkeys.combo(ord("P"))
    d = wait_draw(lambda s: s["page"] == "white" and s["tool"] == "pen", 3, "the white board and the pen")
    before = d["sizes"]["line"]
    wheel_at(*at(gw / 2, gh / 2), 1, window)
    d = command("draw_state")
    check("one turn of the real mouse wheel makes the pen thicker, and the size shows next to the mouse",
          d["sizes"]["line"] >= before + 1 and d["size_tip"] == str(round(d["sizes"]["line"])),
          f"{before} -> {d['sizes']['line']}, shown: {d['size_tip']!r}")
    middle = d["sizes"]["line"]
    wheel_at(*at(gw / 2, gh / 2), -2, window)
    d = command("draw_state")
    check("... and thinner the other way", d["sizes"]["line"] < middle, f"{middle} -> {d['sizes']['line']}")
    before = d["sizes"]["line"]
    bx, by, bw, bh = d["bar_buttons"]["pen"]
    wheel_at(*at(bx + bw / 2, by + bh / 2), 3, d["bar_window"])
    d = command("draw_state")
    check("the wheel over the bar's pen button does it too", d["sizes"]["line"] >= before + 3 and d["size_tip"] != "",
          f"{before} -> {d['sizes']['line']}, shown: {d['size_tip']!r}")
    must_be_front(window, "draw mode")
    y = gh * 0.3
    mouse_drag([at(gw * 0.2 + i * 20, y) for i in range(15)])
    d = command("draw_state")
    check("a line drawn now is that thick", d["widths"] == [d["sizes"]["line"]], f"{d['widths']} {d['sizes']['line']}")

    wheel_at(*bar_spot("colour-blue"), 3, d["bar_window"])
    d = command("draw_state")
    check("the real wheel over a colour makes it lighter, says how much, and picks it", d["shades"] == {"blue": 3.0}
          and d["colour"] == "blue" and d["size_tip"] == "+30 %" and d["ink_colour"] != "#0a84ff",
          f"{d['shades']} {d['colour']} {d['size_tip']!r} {d['ink_colour']}")
    wheel_at(*bar_spot("colour-blue"), -3, d["bar_window"])
    d = command("draw_state")
    check("... and the other way darker, here to the colour itself again", d["shades"] == {}
          and d["ink_colour"] == "#0a84ff", f"{d['shades']} {d['ink_colour']}")
    must_be_front(window, "draw mode")
    winkeys.combo(ord("L"))
    wheel_at(*at(gw / 2, gh / 2), 4, window)
    d = command("draw_state")
    seen = [(d["laser_hue"], d["size_tip"])]
    for turns in (-2, -2):
        wheel_at(*bar_spot("laser"), turns, d["bar_window"])
        d = command("draw_state")
        seen.append((d["laser_hue"], d["size_tip"]))
    check("with the laser the real wheel changes its colour, over the bar's laser button too", d["tool"] == "laser"
          and seen == [(60, "60°"), (30, "30°"), (0, "0°")], str(seen))

    hold_bar("box", 0.7)
    d = wait_draw(lambda s: s["more"] is not None, 2, "the box button's other shape")
    place = centre_of(d, d["more"]["button"])
    check("the real mouse button held down on the box button shows the box with round corners below it",
          d["more"]["shape"] == "rbox" and d["tool"] == "laser" and root_at(*place) == d["more"]["window"],
          f"{d['more']} {d['tool']} there: {describe(root_at(*place))}")
    if root_at(*place) != d["more"]["window"]:
        raise Stop("something else is where the other shape should be, so no click was made")
    mouse_drag([place])
    d = command("draw_state")
    check("... a real click on it picks it", d["more"] is None and (d["tool"], d["box"], d["lit"]) == ("box", "rbox", ["box"]),
          f"{d['more']} {d['tool']} {d['box']}")
    must_be_front(window, "draw mode")
    mouse_drag([at(gw * 0.6 + i * 15, gh * 0.6 + i * 8) for i in range(15)])
    d = command("draw_state")
    check("... and the mouse draws one (the keys stayed with draw mode)", d["items"]["white"] == ["pen", "rbox"],
          str(d["items"]["white"]))
    hold_bar("box", 0.7, to=place)
    d = command("draw_state")
    check("holding it, sliding onto the other shape and letting go there picks the square one", d["more"] is None
          and (d["tool"], d["box"]) == ("box", "box"), f"{d['more']} {d['tool']} {d['box']}")

    click_bar("colour-red")
    click_bar("text")
    d = wait_draw(lambda s: s["tool"] == "text" and s["colour"] == "red", 3, "the text tool")
    must_be_front(window, "draw mode")
    x, y = gw * 0.3, gh * 0.5
    mouse_drag([at(x, y)])
    d = wait_draw(lambda s: s["writing"] is not None, 3, "the place to type")
    check("the text button and a click on the board: a text can be typed there", d["writing"]["keys"]
          and d["writing"]["rect"][0] <= x <= d["writing"]["rect"][0] + 40, str(d["writing"]))
    must_be_front(window, "draw mode")
    type_text("Press 4 here")
    d = wait_draw(lambda s: s["writing"] and s["writing"]["text"] == "Press 4 here", 3, "the typed text")
    check("real typing goes into it (P and 4 don't pick a tool or a colour)", (d["tool"], d["colour"]) == ("text", "red"),
          f"{d['tool']} {d['colour']}")
    count = len(winkeys.keyboards())
    if count < 2:
        check("with one keyboard language in Windows there is no language sign", d["language"] is None, str(d["language"]))
    else:
        names, text = [d["language"][0] if d["language"] else ""], d["writing"]["text"]
        for _ in range(count):                               # through all of them, back to the first
            d = command("draw_state")
            if not d["language"]:
                break
            place = centre_of(d, d["language"][1])
            if root_at(*place) != window:
                raise Stop(f"the language sign isn't on top (there: {describe(root_at(*place))}), so no click was made")
            mouse_drag([place])
            d = command("draw_state")
            names.append(d["language"][0] if d["language"] else "")
        check("a real click on the language sign at the text changes the keyboard's language, each time; the text stays",
              all(names) and names[0] == names[-1] and names[0] != names[1] and d["writing"] is not None
              and d["writing"]["keys"] and d["writing"]["text"] == text, f"{names} {d['writing']}")
    size = d["writing"]["size"]
    tx, ty, tw, th = d["writing"]["rect"]
    wheel_at(*at(tx + tw / 2, ty + th / 2), 3, window)
    d = command("draw_state")
    check("the real wheel makes the text bigger while typing", d["writing"]["size"] >= size + 3
          and d["writing"]["rect"][2] > tw, f"{size} -> {d['writing']['size']}")
    click_bar("colour-blue")
    winkeys.combo(VK_RETURN)
    type_text("قوي گۆشى")
    d = wait_draw(lambda s: s["writing"] and s["writing"]["text"].endswith("گۆشى"), 3, "the Uyghur line")
    check("a colour of the bar colours it, the keys stay in the text; Enter and Uyghur work",
          d["writing"]["text"] == "Press 4 here\nقوي گۆشى" and d["writing"]["colour"] == "#0a84ff", str(d["writing"]))
    command(f"draw_grab {OUT / 'text-typing.png'}")
    must_be_front(window, "draw mode")
    winkeys.combo(VK_ESCAPE)
    d = wait_draw(lambda s: s["writing"] is None, 3, "Esc to finish the text")
    check("Esc finishes the text, and draw mode stays", d["open"] and d["items"]["white"] == ["pen", "rbox", "text"],
          str(d["items"]["white"]))
    command(f"draw_grab {OUT / 'text-done.png'}")
    tx, ty, tw, th = d["texts"][0][1]
    must_be_front(window, "draw mode")
    mouse_drag([at(tx + tw / 2 + i * 10, ty + 15 + i * 8) for i in range(11)])
    d = command("draw_state")
    moved = d["texts"][0][1]
    check("dragging the text with the real mouse moves it", abs(moved[0] - tx - 100) <= 2 and abs(moved[1] - ty - 80) <= 2
          and d["writing"] is None, f"{[tx, ty]} -> {moved[:2]}")
    must_be_front(window, "draw mode")
    mouse_drag([at(moved[0] + 30, moved[1] + 20)])
    d = wait_draw(lambda s: s["writing"] is not None, 3, "the text to open again")
    check("a click on it opens it again", d["writing"]["text"].startswith("Press 4 here") and d["writing"]["keys"])
    winkeys.combo(VK_ESCAPE)
    wait_draw(lambda s: s["writing"] is None, 3, "Esc to finish the text")
    must_be_front(window, "draw mode")
    winkeys.combo(VK_ESCAPE)
    d = wait_draw(lambda s: not s["open"], 3, "Esc to end draw mode")
    check("the next Esc ends draw mode", not d["open"])
    time.sleep(0.3)


def check_mouse_mode(pad: int) -> None:
    """The draw bar's mouse button (it clears the screen, and gives the normal mouse to the other windows, while the bar
    stays) and its house button (which keeps the drawing), with real clicks, over the test's own Notepad. A click is
    only made where Windows says it lands on Notepad or on the draw bar; keys only go to the window that is in front."""
    screen_w, screen_h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    if not winkeys.focus_window(pad, 2.0):
        raise Stop("couldn't bring Notepad to the front")
    place_notepad(pad)
    ex, ey, ew, eh = window_rect(user32.FindWindowExW(pad, None, "Edit", None))
    user32.SetCursorPos(screen_w // 2, screen_h // 2)
    time.sleep(0.2)
    must_be_front(pad, "Notepad")
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    d = wait_draw(drawing_in_front, 5, "draw mode over Notepad")
    window = d["window"]

    def line(y: int) -> list[tuple[int, int]]:
        return [(ex + ew // 4 + ew // 2 * i // 14, y) for i in range(15)]

    def area_over_notepad() -> bool:
        """Makes an area over Notepad, with S and the mouse."""
        must_be_front(window, "draw mode")
        winkeys.combo(ord("S"))
        time.sleep(0.25)
        must_be_front(window, "draw mode")
        mouse_drag([(ex + ew * n // 8, ey + eh * n // 8) for n in range(1, 8)])
        return command("draw_state")["crop"] is not None

    line_y = ey + eh * 6 // 10
    must_be_front(window, "draw mode")
    winkeys.combo(ord("P"))
    winkeys.combo(ord("4"))
    time.sleep(0.25)
    must_be_front(window, "draw mode")
    mouse_drag(line(line_y))
    d = command("draw_state")
    check("draw mode over Notepad: a blue line on it", d["items"]["screen"] == ["pen"] and d["colour"] == "blue",
          f"{d['items']} {d['colour']}")

    made = area_over_notepad()
    click_bar("mouse")
    d = wait_draw(lambda s: s["mouse"] and s["ink"] and not s["visible"], 3, "mouse mode")
    check("the mouse button: the drawing window goes away, the bar stays; the drawing and the area are cleared",
          made and d["bar_shown"] and d["items"]["screen"] == [] and d["crop"] is None and d["lit"] == ["mouse"],
          f"area made: {made}, then {d['items']} {d['crop']} {d['lit']}")
    time.sleep(0.4)
    on_line = screen_pixel(ex + ew // 2, line_y)
    check("... nothing is left over the real screen: Notepad shows where the line was",
          near_colour(on_line, (255, 255, 255)), str(on_line))
    click_bar("undo")
    time.sleep(0.4)
    d = command("draw_state")
    on_line, beside = screen_pixel(ex + ew // 2, line_y), screen_pixel(ex + ew // 2, line_y + eh // 8)
    check("undo brings the line back, over the real screen, and Notepad shows around it",
          d["mouse"] and d["items"]["screen"] == ["pen"] and near_colour(on_line, BLUE)
          and near_colour(beside, (255, 255, 255)), f"{d['items']} line {on_line}, beside {beside}")
    x, y = ex + ew // 3, ey + eh // 5
    there = root_at(x, y)
    check("Windows sees Notepad under the drawing: the drawing lets the mouse through", there == pad, describe(there))
    if there != pad:
        raise Stop("something other than Notepad is there, so no click was made")
    mouse_drag([(x, y)])
    time.sleep(0.4)
    check("a real click there goes to Notepad, which comes to the front", winkeys.foreground() == pad,
          describe(winkeys.foreground()))
    must_be_front(pad, "Notepad")
    type_text("mouse mode")
    time.sleep(0.3)
    d = command("draw_state")
    check("... typing goes to Notepad too, and the drawing and the bar stay",
          "mouse mode" in notepad_text(pad) and d["mouse"] and d["ink"] and d["bar_shown"],
          repr(notepad_text(pad)[:40]))

    click_bar("pen")
    d = wait_draw(lambda s: drawing_in_front(s) and not s["mouse"], 5, "the pen button to draw again")
    check("a pen on the bar: drawing again, in front, with the drawing that was there",
          d["tool"] == "pen" and d["items"]["screen"] == ["pen"] and not d["ink"] and d["bar_shown"],
          f"{d['tool']} {d['items']}")
    must_be_front(window, "draw mode")
    mouse_drag(line(line_y + eh // 8))
    d = command("draw_state")
    check("... and the mouse draws again", d["items"]["screen"] == ["pen", "pen"], str(d["items"]))

    click_bar("home")
    wait_for(in_front, 5, "ET-Notes from the house button")
    d = command("draw_state")
    check("the house button opens ET-Notes in front; the drawing and the bar stay, with the normal mouse",
          d["open"] and d["mouse"] and d["ink"] and d["bar_shown"] and d["items"]["screen"] == ["pen", "pen"],
          f"{d['open']} {d.get('mouse')} {d.get('items')}")
    command("draw button")
    d = wait_draw(lambda s: drawing_in_front(s) and not s["mouse"], 5, "ET-Notes' pen button to draw again")
    state = command("state")
    check("ET-Notes' pen button then: ET-Notes steps aside and the drawing goes on",
          not state["visible"] and d["items"]["screen"] == ["pen", "pen"], str(d["items"]))
    must_be_front(window, "draw mode")
    winkeys.combo(VK_ESCAPE)
    wait_for(lambda s: s["visible"] and not s["drawing"], 5, "ET-Notes to come back")
    check("... Esc ends draw mode and ET-Notes comes back", not draw_windows_shown(), str(draw_windows_shown()))
    command("hide")
    time.sleep(0.4)

    # The shortcuts: the ET-Notes one opens ET-Notes and keeps the drawing; the draw one draws again
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    d = wait_draw(drawing_in_front, 5, "draw mode")
    window = d["window"]
    winkeys.combo(VK_F11, winkeys.VK_CONTROL, winkeys.VK_MENU)
    state = wait_for(in_front, 5, "the ET-Notes shortcut to open ET-Notes over the drawing")
    d = command("draw_state")
    check("the ET-Notes shortcut while drawing opens ET-Notes in front, and the drawing stays (mouse mode)",
          d["open"] and d["mouse"] and d["ink"] and d["bar_shown"], f"{d['open']} {d.get('mouse')}")
    must_be_front(state["window"], "ET-Notes")
    winkeys.combo(VK_F11, winkeys.VK_CONTROL, winkeys.VK_MENU)
    wait_for(lambda s: not s["visible"], 3, "the ET-Notes shortcut to hide ET-Notes")
    d = command("draw_state")
    check("... the ET-Notes shortcut hides it again, and the drawing stays", d["open"] and d["mouse"])
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    wait_draw(lambda s: drawing_in_front(s) and not s["mouse"], 5, "the draw shortcut to draw again")
    check("the draw shortcut in mouse mode draws again, in front", True)
    made = area_over_notepad()
    click_bar("mouse")
    wait_draw(lambda s: s["mouse"] and s["ink"], 3, "mouse mode")
    click_bar("box")
    d = wait_draw(lambda s: drawing_in_front(s) and not s["mouse"], 5, "the box button to draw again")
    check("the box button after the mouse button: the box tool on a clean screen, and no old area",
          made and d["tool"] == "box" and d["crop"] is None and d["items"]["screen"] == [] and d["lit"] == ["box"],
          f"area made: {made}, then {d['tool']} {d['crop']} {d['items']}")
    click_bar("mouse")
    wait_draw(lambda s: s["mouse"] and s["ink"], 3, "mouse mode")
    click_bar("close")
    wait_draw(lambda s: not s["open"], 3, "the close button to end draw mode")
    time.sleep(0.3)
    check("the close button ends draw mode from mouse mode too: the drawing and the bar go",
          not draw_windows_shown(), str(draw_windows_shown()))


def check_recording(pad: int) -> None:
    """The record and GIF buttons, for real (see the top of this file)."""
    from PIL import Image
    screen_w, screen_h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    # A GIF of the white board: all of the screen is then draw mode's own board
    user32.SetCursorPos(screen_w // 2, screen_h // 2)
    time.sleep(0.2)
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    d = wait_draw(drawing_in_front, 5, "draw mode")
    window, ratio = d["window"], d["ratio"]
    gx, gy, gw, gh = d["geometry"]

    def at(x: float, y: float) -> tuple[int, int]:
        return round((gx + x) * ratio), round((gy + y) * ratio)

    def track(start, end, steps: int = 14) -> list[tuple[int, int]]:
        return [at(start[0] + (end[0] - start[0]) * i / steps, start[1] + (end[1] - start[1]) * i / steps)
                for i in range(steps + 1)]

    must_be_front(window, "draw mode")
    for vk in (ord("W"), ord("P"), ord("1"), *[VK_OEM_PLUS] * 6):         # a red pen, thicker (also for the video)
        winkeys.combo(vk)
    time.sleep(0.3)
    if command("draw_state")["page"] != "white":
        raise Stop("the white board didn't come, so nothing was recorded")
    click_bar("gif")
    d = wait_draw(lambda s: s["recording"] == "countdown", 2, "the 3, 2, 1")
    check("the GIF button on the white board: 3, 2, 1 in the middle and on the button; the bar is kept out of it",
          d["countdown"] and d["page"] == "white" and not d["mouse"] and d["rec_buttons"]["gif"][0] in ("3", "2")
          and not d["rec_buttons"]["record"][1] and d["bar_kept_out"], f"{d['rec_buttons']} {d['bar_kept_out']}")
    wait_draw(lambda s: s["recording"] == "recording", 5, "the GIF to start")
    started = time.time()
    time.sleep(0.3)                                          # the first frame: the board without the line
    must_be_front(window, "draw mode")
    line = ((gw * 0.3, gh * 0.62), (gw * 0.7, gh * 0.72))
    mouse_drag(track(*line))
    d = command("draw_state")
    check("... it records: the button shows the time; the pen draws meanwhile",
          d["recording"] == "recording" and d["rec_buttons"]["gif"][0].startswith("0:")
          and d["items"]["white"] == ["pen"], f"{d['recording']} {d['rec_buttons']} {d['items']}")
    r = wait_command("recording", lambda s: s["phase"] == "" and s["saved"].endswith(".gif"), 12, "the GIF")
    took = time.time() - started
    path = Path(r["saved"])
    check("the GIF stops by itself after 5 seconds, and is saved in the test copy's folder (never in your Pictures)",
          path.exists() and path.parent == HOME / "drawings" and 4.5 <= took <= 9, f"{path.name}, {took:.1f} s")
    check("... it is on the clipboard as a file, to paste", [Path(p) for p in r["clipboard"]] == [path],
          str(r["clipboard"]))
    d = wait_draw(lambda s: not s["recording"], 3, "the bar to be as before")
    check("... draw mode says where it is; the bar is as before",
          "GIF saved" in d["toast"] and d["rec_buttons"]["gif"] == ["", True, False] and not d["bar_kept_out"],
          d["toast"])
    gif = Image.open(path)
    durations = []
    for index in range(gif.n_frames):
        gif.seek(index)
        durations.append(gif.info.get("duration", 0))
    gif.seek(0)
    first = gif.convert("RGB")
    gif.seek(gif.n_frames - 1)
    last = gif.convert("RGB")
    scale = gif.size[0] / (gw * ratio)
    origin = at(0, 0)

    def spot(x: float, y: float) -> tuple[int, int]:
        px, py = at(x, y)
        return (min(gif.size[0] - 1, round((px - origin[0]) * scale)),
                min(gif.size[1] - 1, round((py - origin[1]) * scale)))

    check("... 5 seconds long, at most 1280 wide", gif.size[0] <= 1280 and abs(sum(durations) - 5000) <= 30,
          f"{gif.size}, {sum(durations)} ms in {gif.n_frames} frames")
    centre = first.getpixel(spot(gw / 2, gh / 2))
    check("... the 3, 2, 1 isn't in it: it starts with the white board", near_colour(centre, (255, 255, 255), 20),
          str(centre))
    on_line = [spot(line[0][0] + (line[1][0] - line[0][0]) * t, line[0][1] + (line[1][1] - line[0][1]) * t)
               for t in (0.2, 0.35, 0.5)]
    check("... the line drawn while recording is in it (and not at the start)",
          all(reddish(last.getpixel(xy)) for xy in on_line) and not any(reddish(first.getpixel(xy)) for xy in on_line),
          f"{[last.getpixel(xy) for xy in on_line]}")
    bar = [spot(bx + bw / 2, by + bh / 2) for bx, by, bw, bh in (d["bar_buttons"][name] for name in
                                                                  ("home", "pen", "white", "gif", "close"))]
    check("... the bar isn't in it: the board shows where the bar is",
          all(near_colour(last.getpixel(xy), (255, 255, 255), 20) for xy in bar),
          f"{[last.getpixel(xy) for xy in bar]}")
    must_be_front(window, "draw mode")
    winkeys.combo(VK_ESCAPE)
    wait_draw(lambda s: not s["open"], 3, "Esc to end draw mode")

    # A video of an area strictly inside the test's own Notepad, while typing there
    if not winkeys.focus_window(pad, 2.0):
        raise Stop("couldn't bring Notepad to the front")
    place_notepad(pad)
    ex, ey, ew, eh = window_rect(user32.FindWindowExW(pad, None, "Edit", None))
    left, top, right, bottom = ex + 6, ey + eh // 4, ex + ew * 3 // 4, ey + eh * 3 // 4
    right += (right - left) % 2 == 0                         # an odd width: the video makes it even

    def notepad_shows_there() -> list[str]:
        points = [(left + 2, top + 2), (right - 2, top + 2), (left + 2, bottom - 2), (right - 2, bottom - 2),
                  ((left + right) // 2, (top + bottom) // 2)]
        return [describe(root_at(x, y)) for x, y in points if root_at(x, y) != pad]

    others = notepad_shows_there()
    if others:
        raise Stop(f"something else shows over the test's Notepad, so nothing was recorded: {others}")
    user32.SetCursorPos(screen_w // 2, screen_h // 2)
    time.sleep(0.2)
    must_be_front(pad, "Notepad")
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    d = wait_draw(drawing_in_front, 5, "draw mode over Notepad")
    window, ratio = d["window"], d["ratio"]
    gx, gy = d["geometry"][:2]

    def logical(x: int, y: int) -> tuple[float, float]:
        return x / ratio - gx, y / ratio - gy

    must_be_front(window, "draw mode")
    for vk in (ord("P"), ord("1")):
        winkeys.combo(vk)
    time.sleep(0.25)
    width, height = right - left, bottom - top
    stroke = [(left + width // 2 + width * 2 // 5 * i // 14, top + height * 17 // 20 + height // 20 * i // 14)
              for i in range(15)]
    must_be_front(window, "draw mode")
    mouse_drag(stroke)                                       # a red line in the area's lower part
    must_be_front(window, "draw mode")
    winkeys.combo(ord("S"))
    time.sleep(0.25)
    must_be_front(window, "draw mode")
    mouse_drag([(left, top), ((left + right) // 2, (top + bottom) // 2), (right, bottom)])
    d = command("draw_state")
    area = d["crop"]
    want = [*logical(left, top), width / ratio, height / ratio]
    if area is None or any(abs(a - b) > 1.5 for a, b in zip(area, want)):
        raise Stop(f"the area isn't where it was dragged ({area}, wanted {want}), so nothing was recorded")

    # First a GIF of it with the bar over it. Just before it starts a tip shows, and meanwhile a pen is clicked: the bar
    # went away for a moment then, and Windows 10 had a black box in its place once it was back
    home = d["bar"][:2]
    d = drag_bar(area[0] + 6, area[1] + 6)
    if d["crop"] != area:
        raise Stop(f"moving the bar changed the area ({area} -> {d['crop']}), so nothing was recorded")
    name = next((name for name, box in sorted(d["bar_buttons"].items(), key=lambda item: item[1][0])
                 if area[0] + 20 < box[0] and box[0] + box[2] < area[0] + area[2] - 60), "")
    if not name:
        raise Stop(f"no button of the bar is over the area ({area}, the bar {d['bar']}), so nothing was recorded")
    click_bar("gif")
    d = wait_draw(lambda s: s["recording"] == "countdown" and s["mouse"], 2, "the 3, 2, 1 over Notepad")
    others = notepad_shows_there()
    if others:
        click_bar("gif")                                     # stops the 3, 2, 1: nothing is recorded
        raise Stop(f"something else shows in the area, so the recording was stopped: {others}")
    mouse(MOUSE_MOVE, *bar_spot(name))
    pid, end, tip = winkeys.window_pid(d["bar_window"]), time.time() + 4, None
    while time.time() < end and command("draw_state")["recording"] == "countdown":
        tip = tip_shown(pid) or tip
        time.sleep(0.05)
    wait_draw(lambda s: s["recording"] == "recording", 5, "the GIF to start")
    gone = tip_shown(pid) is None
    time.sleep(0.6)
    click_bar("pen")
    d = wait_draw(lambda s: not s["mouse"] and s["bar_shown"], 5, "the pen to draw again")
    time.sleep(0.8)
    kept = command("draw_state")["bar_kept_out"]
    r = wait_command("recording", lambda s: s["phase"] == "" and s["saved"] not in ("", str(path)), 15, "the GIF")
    check("with the bar over the area: its tip shows during 3, 2, 1 and goes; a pen clicked meanwhile draws again",
          tip is not None and gone and kept and d["tool"] == "pen", f"tip {tip}, gone {gone}, kept out {kept}")
    gif = Image.open(r["saved"])

    def paper(box: tuple[float, float, float, float]) -> list[int]:
        """How much of that part of the screen is as light as Notepad's paper, in each frame of the GIF (percent)."""
        sx, sy = gif.size[0] / width, gif.size[1] / height
        part = (max(0, round((box[0] - left) * sx) + 3), max(0, round((box[1] - top) * sy) + 3),
                min(gif.size[0], round((box[0] + box[2] - left) * sx) - 3),
                min(gif.size[1], round((box[1] + box[3] - top) * sy) - 3))
        found = []
        for index in range(gif.n_frames):
            gif.seek(index)
            pixels = gif.convert("RGB").crop(part).get_flattened_data()
            found.append(round(100 * sum(1 for c in pixels if min(c) > 200) / max(1, len(pixels))))
        return found

    bx, by, bw, bh = d["bar"]
    under_bar = paper(((gx + bx) * ratio, (gy + by) * ratio, bw * ratio, bh * ratio))
    under_tip = paper(tip)[:3] if tip else []
    check("... neither the bar nor a black box is ever in the GIF: Notepad shows there in every frame",
          min(under_bar) > 60, f"light in each of the {len(under_bar)} frames: {under_bar} %")
    check("... nor is the tip: its place looks the same from the first frame on",
          tip is not None and max(under_tip) - min(under_tip) <= 3, f"{under_tip} %")
    d = wait_draw(lambda s: not s["recording"], 3, "the bar to be as before")
    d = drag_bar(*home)
    if d["crop"] != area:
        raise Stop(f"the area changed ({area} -> {d['crop']}), so no video was recorded")

    click_bar("record")
    d = wait_draw(lambda s: s["recording"] == "countdown" and s["mouse"], 2, "the 3, 2, 1 over Notepad")
    others = notepad_shows_there()
    if others:
        click_bar("record")                                  # stops the 3, 2, 1: nothing is recorded
        raise Stop(f"something else shows in the area, so the recording was stopped: {others}")
    check("the record button on the screen: the normal mouse comes back, 3, 2, 1, the area waits without its bar",
          d["countdown"] and d["ink"] and d["bar_kept_out"] and d["crop_bar"] is None
          and d["rec_buttons"]["record"][0] in ("3", "2"), f"{d['rec_buttons']}")
    wait_draw(lambda s: s["recording"] == "recording", 5, "the video to start")
    x, y = left + width * 3 // 5, top + height // 3
    if root_at(x, y) != pad:
        raise Stop(f"Notepad isn't under the mouse there ({describe(root_at(x, y))}), so no click was made")
    mouse_drag([(x, y)])                                     # into Notepad, through the drawing
    time.sleep(0.4)
    must_be_front(pad, "Notepad")
    winkeys.combo(0x23, winkeys.VK_CONTROL)                  # Ctrl+End
    for n in range(1, 15):
        must_be_front(pad, "Notepad")
        winkeys.combo(VK_RETURN)
        type_text(f"recorded line {n}")
    time.sleep(1.2)
    d = command("draw_state")
    check("... while it records, typing goes to Notepad; the drawing and the bar stay",
          d["recording"] == "recording" and d["mouse"] and d["ink"] and "recorded line 14" in notepad_text(pad),
          f"{d['recording']} {d['rec_buttons']}")
    click_bar("record")                                      # the stop button
    r = wait_command("recording", lambda s: s["phase"] == "" and s["saved"].endswith(".mp4"), 15, "the video")
    path = Path(r["saved"])
    check("the stop button saves the video in the test copy's folder (never in your Videos), copied as a file",
          path.exists() and path.parent == HOME / "videos" and path.stat().st_size > 2000
          and [Path(p) for p in r["clipboard"]] == [path], f"{path.name} {r['clipboard']}")
    d = wait_draw(lambda s: not s["recording"], 3, "the bar to be as before")
    check("... the mouse stays normal, the message says where the video is, the area gets its bar back later",
          d["mouse"] and "Video saved" in d["ink_toast"] and not d["bar_kept_out"]
          and d["rec_buttons"]["record"] == ["", True, False], d["ink_toast"])
    facts = video_facts(path)
    if not facts:
        print("SKIP  the video's frames (FFmpeg isn't on this PC)", flush=True)
    else:
        size = tuple(r["size"])
        check("... an H.264 video of the area: even numbers, one pixel less at most",
              facts["codec"] == "h264" and facts["size"] == size and 0 <= width - size[0] <= 2
              and 0 <= height - size[1] <= 2 and size[0] % 2 == 0, f"{facts['codec']} {facts['size']}, the area "
                                                                       f"is {width} x {height}")
        check("... as long as the recording", abs(facts["seconds"] - r["seconds"]) < 0.4,
              f"{facts['seconds']:.2f} s, recorded {r['seconds']:.2f} s")
        first, last = Image.open(facts["first"]).convert("RGB"), Image.open(facts["last"]).convert("RGB")

        def dark(picture) -> int:
            band = picture.crop((0, 0, picture.width // 2, picture.height))
            return sum(1 for r_, g_, b_ in band.get_flattened_data() if r_ < 110 and g_ < 110 and b_ < 110)

        check("... the typing is in it: Notepad's new lines show at the end, not at the start",
              dark(last) > dark(first) + 300, f"dark pixels {dark(first)} -> {dark(last)}")
        line_spots = [(sx - left, sy - top) for sx, sy in stroke[3:12:4]]
        check("... the drawing over Notepad is in it", all(reddish(last.getpixel(xy)) for xy in line_spots),
              str([last.getpixel(xy) for xy in line_spots]))
        edges = [last.getpixel((x, y)) for x in range(0, last.width, 7) for y in (0, last.height - 1)] + \
                [last.getpixel((x, y)) for y in range(0, last.height, 7) for x in (0, last.width - 1)]
        check("... the red frame around the area is not in it", not any(reddish(c) for c in edges),
              str([c for c in edges if reddish(c)][:3]))
        centre = first.getpixel((first.width // 2, first.height // 2))
        check("... nor the 3, 2, 1", near_colour(centre, (255, 255, 255), 25), str(centre))
    click_bar("close")
    wait_draw(lambda s: not s["open"], 3, "the close button to end draw mode")
    time.sleep(0.3)


def set_clipboard_files(paths: list[Path]) -> None:
    """Files on the clipboard, the way Explorer's Copy puts them there (CF_HDROP), marked private."""
    names = "".join(str(path) + "\0" for path in paths) + "\0"
    data = struct.pack("<IiiII", 20, 0, 0, 0, 1) + names.encode("utf-16-le")      # DROPFILES, then the names
    open_clipboard()
    try:
        user32.EmptyClipboard()
        user32.SetClipboardData(CF_HDROP, global_copy(data))
        user32.SetClipboardData(user32.RegisterClipboardFormatW("CanIncludeInClipboardHistory"),
                                global_copy(b"\0\0\0\0"))
    finally:
        user32.CloseClipboard()


def recycle_bin_original(info: Path) -> str:
    """Where a file in the Recycle Bin came from, as its $I record says."""
    data = info.read_bytes()
    if struct.unpack_from("<q", data, 0)[0] == 2:
        length = struct.unpack_from("<i", data, 24)[0]
        return data[28:28 + length * 2].decode("utf-16-le", "replace").rstrip("\0")
    return data[24:24 + 520].decode("utf-16-le", "replace").split("\0")[0]


def clear_from_recycle_bin(places: list[str]) -> int:
    """Takes the test's own files out of the Recycle Bin again: only those whose $I record says they came from the
    test folder. Returns how many."""
    home = os.path.normcase(str(HOME)) + os.sep
    removed = 0
    for place in places:
        content = Path(place)
        if not content.name.startswith("$R") or "$recycle.bin" not in str(content).lower():
            continue
        info = content.with_name("$I" + content.name[2:])
        try:
            if not os.path.normcase(recycle_bin_original(info)).startswith(home):
                continue
            if content.is_dir():
                shutil.rmtree(content)
            else:
                content.unlink()
            info.unlink()
            removed += 1
        except OSError:
            pass
    return removed


def click_at(box: list[int], window: int, what: str) -> None:
    """A real click in the middle of box (screen pixels), made only when Windows says window is what is there."""
    x, y = box[0] + box[2] // 2, box[1] + box[3] // 2
    if root_at(x, y) != window:
        raise Stop(f"{what} isn't where it should be, so no click was made (there: {describe(root_at(x, y))})")
    mouse_drag([(x, y)])


def slow_drag(start: tuple[int, int], end: tuple[int, int], steps: int = 30, hold: float = 0.7) -> None:
    """A slow drag with the left button that holds still at the end for a moment before letting go: a panel shows
    where it will land only then."""
    down, up = MOUSE_BUTTONS["left"]
    mouse(MOUSE_MOVE, *start)
    time.sleep(0.15)
    mouse(down)
    try:
        for i in range(1, steps + 1):
            time.sleep(0.025)
            mouse(MOUSE_MOVE, round(start[0] + (end[0] - start[0]) * i / steps),
                  round(start[1] + (end[1] - start[1]) * i / steps))
        time.sleep(hold)
        mouse(MOUSE_MOVE, end[0] + 2, end[1] + 1)
        time.sleep(0.4)
    finally:
        mouse(up)
    time.sleep(0.6)


def check_quick_view(real_running: bool) -> list[str]:
    """Quick view with the real mouse (see the top of this file). Returns where its files went in the Recycle Bin,
    so the end of the test takes them out again."""
    command("show")
    state = wait_for(in_front, 5, "ET-Notes in front")
    window = state["window"]
    q = command("quick")
    shots = q["shots"]
    check("Quick view has draw mode's saved and copied pictures and all recordings, each with a little picture",
          sorted(shot[2] for shot in shots) == ["copied"] * 3 + ["recorded"] * 3 + ["saved"] * 2
          and {shot[1] for shot in shots} == {"picture", "video", "gif"} and all(shot[6] > 300 for shot in shots),
          json.dumps([[Path(s[0]).name, s[1], s[2], s[6]] for s in shots]))
    check("... newest first (the video), saying what each is",
          shots[0][1] == "video" and q["rows"][0][0].startswith("Video") and "MP4" in q["rows"][0][1],
          json.dumps(q["rows"][:2]))
    check("... the copied ones kept in the test copy's quick folder",
          all(Path(shot[0]).parent == HOME / "quick" for shot in shots if shot[2] == "copied"))
    command(f"grab {OUT / 'quick-view.png'}")

    # Its copy button: a video as a file
    must_be_front(window, "ET-Notes")
    set_clipboard("before the copy button", private=True)
    click_at(q["boxes"][0]["copy"], window, "the video's copy button")
    q = wait_command("quick", lambda q: q["clipboard"], 3, "the copied video")
    check("a real click on a video's copy button puts the file on the clipboard",
          [os.path.normcase(p) for p in q["clipboard"]] == [os.path.normcase(shots[0][0])], str(q["clipboard"]))

    # Its delete button: into the Recycle Bin
    index = next(i for i, shot in enumerate(shots) if shot[1] == "gif")
    gif = Path(shots[index][0])
    must_be_front(window, "ET-Notes")
    click_at(q["boxes"][index]["delete"], window, "the GIF's delete button")
    q = wait_command("quick", lambda q: len(q["shots"]) == len(shots) - 1, 3, "the GIF to leave Quick view")
    check("a real click on delete moves the file to the Recycle Bin, and the row goes",
          not gif.exists() and len(q["trashed"]) == 1 and Path(q["trashed"][0]).exists()
          and "$recycle.bin" in q["trashed"][0].lower(), f"{gif.exists()} {q['trashed']}")

    # A picture's copy button: a file and a picture (now, as a small screen only shows the first rows)
    shots = q["shots"]
    index = next(i for i, shot in enumerate(shots) if shot[2] == "saved")
    must_be_front(window, "ET-Notes")
    click_at(q["boxes"][index]["copy"], window, "a picture's copy button")
    q = wait_command("quick", lambda q: q["clipboard_image"][0] > 0, 3, "the copied picture")
    check("a picture's copy button gives the file and the picture itself",
          q["clipboard_image"] == shots[index][3:5] and len(q["clipboard"]) == 1, f"{q['clipboard_image']}")

    # The picture type from the ⋯ menu; draw mode then saves a JPG (on the white board)
    command("menu_do Picture type>JPG – small file, same look")
    q = wait_command("quick", lambda q: q["picture_type"] == "jpg", 3, "the picture type")
    check("the ⋯ menu's picture type switches to JPG", True)
    command("hide")
    time.sleep(0.4)
    screen_w, screen_h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    user32.SetCursorPos(screen_w // 2, screen_h // 2)
    winkeys.combo(VK_F12, winkeys.VK_CONTROL, winkeys.VK_MENU)
    d = wait_draw(drawing_in_front, 5, "draw mode")
    must_be_front(d["window"], "draw mode")
    winkeys.combo(ord("W"))
    time.sleep(0.3)
    check("the save button's tip says JPG", "JPG" in command("draw_state")["save_tip"])
    must_be_front(d["window"], "draw mode")
    winkeys.combo(ord("S"), winkeys.VK_CONTROL)
    d = wait_draw(lambda s: s["saved"], 3, "the saved picture")
    saved = Path(d["saved"][0])
    check("draw mode now saves a JPG", saved.suffix == ".jpg" and saved.read_bytes()[:3] == b"\xff\xd8\xff",
          saved.name)
    must_be_front(d["window"], "draw mode")
    winkeys.combo(VK_ESCAPE)
    wait_draw(lambda s: not s["open"], 3, "draw mode to end")
    q = command("quick")
    check("... and it shows in Quick view", os.path.normcase(q["shots"][0][0]) == os.path.normcase(str(saved)))

    # How ET-Notes reads a copy, with copies marked private (so a real ET-Notes doesn't keep them): files as
    # Explorer copies them are neither text nor picture, a screenshot is a picture, a text is text
    for what, put, want in (("files copied in Explorer", lambda: set_clipboard_files([saved]), ""),
                            ("a copied screenshot", lambda: set_clipboard_picture(64, 48), "picture"),
                            ("a copied text", lambda: set_clipboard("a copied text", private=True), "text")):
        put()
        time.sleep(0.3)
        reply = command("clipboard_kind")
        check(f"ET-Notes reads {what} as {want or 'neither text nor a picture'}", reply["kind"] == want
              and reply["private"], json.dumps(reply))

    # Pictures copied anywhere (only when the real ET-Notes isn't running: it would keep them too)
    if real_running:
        print("SKIP  a picture copied anywhere (the real ET-Notes is running)", flush=True)
    else:
        count = len(q["shots"])
        set_clipboard_picture(300, 200, private=False)
        wait_command("quick", lambda q: len(q["shots"]) == count + 1, 3, "the copied picture in Quick view")
        command("show")                            # (a hidden window fills its rows when it is shown again)
        q = wait_command("quick", lambda q: len(q["rows"]) == count + 1, 3, "the copied picture's row")
        check("a picture copied anywhere (like Win+Shift+S) lands in Quick view, as the picture type says",
              q["shots"][0][2] == "clipboard" and q["shots"][0][3:5] == [300, 200]
              and q["shots"][0][0].endswith(".jpg") and q["rows"][0][0].startswith("Copied picture"),
              json.dumps(q["shots"][0][:5]))
        set_clipboard("something else", private=True)
        time.sleep(0.4)
        set_clipboard_picture(300, 200, private=False)
        time.sleep(0.8)
        check("... the same picture copied again is kept once", len(command("quick")["shots"]) == count + 1)
        set_clipboard_files([saved])
        time.sleep(0.8)
        state = command("state")
        check("copied files are not added to the Clipboard list as text",
              not any("file:" in clip for clip in state["clips"]), json.dumps(state["clips"][:3]))
    command("picture_type png")

    # Clean all: everything to the Recycle Bin, after a question
    command("show")
    wait_for(in_front, 5, "ET-Notes in front")
    q = command("quick")
    files = [Path(shot[0]) for shot in q["shots"]]
    command("quick_do clear")
    command("pretend_idle 3600")
    state = wait_for(lambda s: s["dialogs"], 3, "Clean all's question")
    check("no restart for an update while a question is open", not state["quiet"])
    command("pretend_idle")
    command("accept_dialogs")
    q = wait_command("quick", lambda q: not q["shots"], 10, "Quick view to be empty")
    check("Clean all asks first, then moves every file to the Recycle Bin",
          not any(path.exists() for path in files) and len(q["trashed"]) == len(files) + 1,
          f"{len(files)} files, {len(q['trashed'])} in the Recycle Bin")
    check("... and Quick view says it is empty", q["rows"] == [] and q["clear"] is None)
    return q["trashed"]


def check_quiet_return(pad: int) -> None:
    """An update by itself: when ET-Notes would restart for it, and how its window comes back: behind the program in
    front (Notepad), which keeps the keys."""
    command("show")
    state = wait_for(in_front, 5, "ET-Notes in front")
    window = state["window"]
    quiet = {}
    for seconds in (299, 300):
        command(f"pretend_idle {seconds}")
        quiet[seconds] = command("state")["quiet"]
    command("type_task half typed")
    quiet["half typed"] = command("state")["quiet"]
    command("type_task ")
    command("panel codes open")
    p = wait_command("panels", lambda p: p["panels"]["codes"]["window"], 3, "Codes to open")
    codes = p["panels"]["codes"]["window"]
    command("hide")
    wait_for(lambda s: not s["visible"], 3, "ET-Notes to hide")
    for seconds in (29, 30):
        command(f"pretend_idle {seconds}")
        quiet[seconds] = command("state")["quiet"]
    command("pretend_idle")
    check("a restart for an update waits 30 seconds with the window hidden, 5 minutes with it open, and for a task that "
          "is half typed", quiet == {299: False, 300: True, "half typed": False, 29: False, 30: True}, str(quiet))

    if not winkeys.focus_window(pad, 2.0):
        raise Stop("couldn't bring Notepad to the front")
    command("show_quietly")
    time.sleep(0.6)
    state, order = command("state"), windows_from_the_top()
    check("a window that comes back by itself leaves the keys to the program in front", state["visible"]
          and winkeys.foreground() == pad and not state["active"], f"in front: {describe(winkeys.foreground())}")
    check("... and it is behind it, with its own panels", pad in order and window in order[order.index(pad):]
          and codes in order[order.index(pad):],
          f"Notepad {order.index(pad)}, ET-Notes {order.index(window)}, Codes {order.index(codes)}")
    command("hide")
    winkeys.focus_window(pad, 2.0)
    command("show_quietly minimized")
    time.sleep(0.6)
    state, order = command("state"), windows_from_the_top()
    check("... or minimised, its panels too", state["minimized"] and winkeys.foreground() == pad
          and bool(user32.IsIconic(window)) and codes not in order,
          f"{state['minimized']}, in front: {describe(winkeys.foreground())}, Codes shows: {codes in order}")
    command("show")
    state = wait_for(in_front, 5, "ET-Notes in front again")
    order = windows_from_the_top()
    check("... and opens as always", not state["minimized"] and codes in order, f"{state['minimized']} {codes in order}")
    command("panel codes close")
    command("hide")


def check_panels() -> None:
    """The panels and workspaces with the real mouse (see the top of this file)."""
    command("show")
    state = wait_for(in_front, 5, "ET-Notes in front")
    window = state["window"]
    menu = command("menu")["menu"]
    names = [item["text"] for item in menu]
    check("the ⋯ menu has Codes, Panels, Workspace and Picture type",
          all(name in names for name in ("Codes", "Panels", "Workspace", "Picture type")), ", ".join(names))
    listed = next(item for item in menu if item["text"] == "Panels")["menu"]
    check("... Panels lists all five, Codes closed",
          [[item["text"], item["checked"]] for item in listed] == [["Today", True], ["Notes", True],
                                                                   ["Quick view", True], ["Clipboard", True],
                                                                   ["Codes", False]], json.dumps(listed))
    p = command("panels")["panels"]
    check("at first Today and Notes are on the left, Quick view and Clipboard on the right",
          [p[n]["area"] for n in ("today", "notes", "quick", "clips")] == ["LeftDockWidgetArea"] * 2
          + ["RightDockWidgetArea"] * 2 and not p["codes"]["open"], str([p[n]["area"] for n in p]))

    # Codes from the menu: a window of its own, which hides and comes back with ET-Notes
    command("menu_do Codes")
    p = wait_command("panels", lambda p: p["panels"]["codes"]["window"], 3, "Codes to open")["panels"]
    check("the menu's Codes opens it as a window of its own", p["codes"]["floating"] and p["codes"]["visible"])
    codes = p["codes"]["window"]
    command("hide")
    wait_for(lambda s: not s["visible"], 3, "ET-Notes to hide")
    p = command("panels")["panels"]
    check("... it hides with ET-Notes", not p["codes"]["visible"] and p["codes"]["open"])
    command("show")
    p = wait_command("panels", lambda p: p["panels"]["codes"]["visible"], 3, "Codes to come back")["panels"]
    check("... and comes back with it", p["codes"]["floating"])
    time.sleep(0.3)
    click_at(p["codes"]["float_button"], codes, "the Codes window's put-back button")
    p = wait_command("panels", lambda p: not p["panels"]["codes"]["floating"], 3, "Codes to go back")["panels"]
    check("a real click on its put-back button puts it into the window", p["codes"]["visible"]
          and p["codes"]["area"] != "NoDockWidgetArea", p["codes"]["area"])

    # The close button, and the ⋯ menu opens it again
    winkeys.focus_window(window, 1.0)
    must_be_front(window, "ET-Notes")
    click_at(p["codes"]["close_button"], window, "Codes' close button")
    p = wait_command("panels", lambda p: not p["panels"]["codes"]["open"], 3, "Codes to close")["panels"]
    check("a real click on a panel's close button closes it", True)

    # A panel dragged by its title onto another: they share the place, as tabs
    must_be_front(window, "ET-Notes")
    title, target = p["clips"]["title"], p["notes"]["box"]
    start = (title[0] + title[2] // 2, title[1] + title[3] // 2)
    end = (target[0] + target[2] // 2, target[1] + target[3] // 2)
    if root_at(*start) != window or root_at(*end) != window:
        raise Stop("the Clipboard's title or the Notes panel isn't where it should be, so no drag was made")
    slow_drag(start, end)
    p = wait_command("panels", lambda p: p["panels"]["clips"]["tabs"], 3, "the panels to become tabs")["panels"]
    check("dragging a panel's title onto another panel (the real mouse) makes them tabs",
          p["clips"]["tabs"] == ["panel-notes"] and p["clips"]["area"] == "LeftDockWidgetArea",
          f"{p['clips']['tabs']} {p['clips']['area']}")
    command(f"grab {OUT / 'panels-tabs.png'}")

    # A workspace: saved with its dialog (real keys), the default again, then the workspace again
    command("workspace dialog")
    state = wait_for(lambda s: s["dialogs"], 3, "the workspace dialog")
    time.sleep(0.4)
    dialog = winkeys.foreground()
    if winkeys.window_pid(dialog) != state["pid"]:
        raise Stop(f"the workspace dialog isn't in front, so no keys were sent (in front: {describe(dialog)})")
    winkeys.combo(ord("A"), winkeys.VK_CONTROL)
    type_text("Editing")
    winkeys.combo(VK_RETURN)
    p = wait_command("panels", lambda p: "Editing" in p["workspaces"], 3, "the saved workspace")
    check("Save as a new workspace: its dialog saves the layout under the typed name", p["workspace"] == "Editing")
    command("pretend_idle 3600")
    check("... what was typed in the closed dialog doesn't stop a restart for an update", command("state")["quiet"])
    command("pretend_idle")
    command("menu_do Workspace>Default")
    p = wait_command("panels", lambda p: not p["panels"]["clips"]["tabs"], 3, "the default layout")
    check("the menu's Default puts the panels back as at first",
          p["panels"]["clips"]["area"] == "RightDockWidgetArea" and p["workspace"] == "", p["panels"]["clips"]["area"])
    command("menu_do Workspace>Editing")
    p = wait_command("panels", lambda p: p["panels"]["clips"]["tabs"], 3, "the workspace again")
    check("... and the saved workspace brings its layout back", p["panels"]["clips"]["tabs"] == ["panel-notes"]
          and p["workspace"] == "Editing")

    # While searching, a button for a closed panel that has matches (Codes is closed)
    command("search git")
    p = wait_command("panels", lambda p: p["found"], 3, "the search button")
    check("searching shows a button for the closed Codes when it has matches", p["found"] == ["Codes: 1 found"],
          str(p["found"]))
    must_be_front(window, "ET-Notes")
    click_at(p["found_boxes"][0], window, "the search button")
    p = wait_command("panels", lambda p: p["panels"]["codes"]["open"], 3, "Codes to open")
    check("... a real click on it opens Codes, and the button goes", p["found"] == [], str(p["found"]))
    command("search ")
    command("panel codes close")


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
    except subprocess.TimeoutExpired:      # the exe runs ET-Notes in a second process: end both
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
    (HOME / "settings.json").write_text(json.dumps({"shortcut": "Ctrl+Alt+F11", "draw_shortcut": "Ctrl+Alt+F12",
                                                    "language": "en"}), encoding="utf-8")
    real_running = real_tnotes_running()
    if real_running:
        print("The real ET-Notes is running: it would keep the test copies in your list, so the clipboard steps "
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
    end = time.time() + max(120, IDLE * 10)
    while draw_windows_shown() or idle_seconds() < IDLE:      # no test copy runs yet: a draw mode is the real one
        if time.time() > end:
            print("The keyboard or mouse kept being used, or the real ET-Notes is in draw mode: try again later.")
            return 1
        time.sleep(0.5)
    original_window = winkeys.foreground()
    original_clipboard = save_clipboard()
    original_cursor = cursor_position()
    process = start()
    notepad = None
    trashed: list[str] = []
    try:
        # 1. A normal start opens the window in front, ready to type a task
        started = time.time()
        state = wait_for(in_front, 15, "the window to open in front")
        check("a normal start opens the window in front", True, f"{time.time() - started:.1f} s")
        check("the test shortcuts work", state["hotkey_ok"] is True and state["draw_hotkey_ok"] is True)
        if ONLY == "text":
            command("hide")
            wait_for(lambda s: not s["visible"], 3, "ET-Notes to hide")
            check_wheel_and_text()
            raise Done
        if ONLY == "recording":
            command("hide")
            wait_for(lambda s: not s["visible"], 3, "ET-Notes to hide")
            notepad, pad = open_notepad()
            check_recording(pad)
            raise Done
        formats = (command("image_formats") or {}).get("formats", [])
        check("pasted pictures can be PNG, JPEG, GIF, WebP and BMP",
              all(f in formats for f in ("png", "jpeg", "gif", "webp", "bmp")), ", ".join(formats))
        if EXE:
            reply = command("launch_command") or {}
            wanted = subprocess.list2cmdline([str(EXE), "--tray"])
            check("the exe would start with Windows from its own place",
                  reply.get("frozen") is True and str(reply.get("command", "")).lower() == wanted.lower(),
                  str(reply.get("command")))
        window = state["window"]
        must_be_front(window, "ET-Notes")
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
        notepad, pad = open_notepad()
        if not winkeys.focus_window(pad, 2.0):
            raise Stop("couldn't bring Notepad to the front")
        must_be_front(pad, "Notepad")
        winkeys.combo(VK_F11, winkeys.VK_CONTROL, winkeys.VK_MENU)
        wait_for(in_front, 5, "the shortcut to bring ET-Notes to the front")
        check("the shortcut brings ET-Notes over another program", True)
        must_be_front(window, "ET-Notes")
        winkeys.combo(VK_F11, winkeys.VK_CONTROL, winkeys.VK_MENU)
        wait_for(lambda s: not s["visible"], 3, "the shortcut to hide ET-Notes")
        check("the shortcut hides ET-Notes when it is in front", True)
        time.sleep(0.4)
        front = winkeys.foreground()
        if front != pad and not winkeys.focus_window(pad, 2.0):
            raise Stop("couldn't bring Notepad back to the front")
        must_be_front(pad, "Notepad")
        winkeys.combo(VK_F11, winkeys.VK_CONTROL, winkeys.VK_MENU)
        wait_for(in_front, 5, "ET-Notes to open again")
        must_be_front(window, "ET-Notes")
        winkeys.combo(VK_ESCAPE)
        wait_for(lambda s: not s["visible"], 3, "Esc to hide ET-Notes")
        check("Esc hides ET-Notes", True)

        # 3. The clipboard list
        command("add_code Test command|git status")      # outside the clipboard steps: the restart checks it too
        if real_running:
            print("SKIP  clipboard steps (the real ET-Notes is running)", flush=True)
        else:
            command("pretend_idle 3600")
            set_clipboard("ET-Notes test copy 1")
            state = wait_for(lambda s: s["clips"][:1] == ["ET-Notes test copy 1"], 3, "the copy in the list")
            check("a copied text lands in the Clipboard list", True)
            set_clipboard("ET-Notes test secret (private)", private=True)
            time.sleep(0.8)
            state = command("state")
            check("a copy marked private is not kept", "ET-Notes test secret (private)" not in state["clips"],
                  json.dumps(state["clips"][:3]))
            command("copy_code 0")
            time.sleep(0.8)
            state = command("state")
            check("one click copies a code", get_clipboard() == "git status", repr(get_clipboard()[:40]))
            check("ET-Notes' own copies are not added to the list", "git status" not in state["clips"])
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
            check("no restart for an update while a secret is on the clipboard", not state["quiet"])
            command("pretend_idle")
            print("      waiting 31 s for the secret to leave the clipboard...", flush=True)
            time.sleep(31)
            check("a copied secret leaves the clipboard after 30 s", get_clipboard() == "",
                  repr(get_clipboard()[:40]))
            state, idle = command("state"), idle_seconds()
            check("ET-Notes knows how long nobody touched the keyboard and the mouse", abs(state["idle"] - idle) < 2,
                  f"{state['idle']} s, really {idle:.1f} s")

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

        # The note's text size, as in Notepad: Ctrl + the real mouse wheel, Ctrl + plus / minus, Ctrl+0
        x, y, width, height = state["note_editor"]
        x, y = x + width // 2, y + height // 2
        if root_at(x, y) != state["window"]:          # another program's window came over it: ET-Notes once more
            command("show")
            time.sleep(0.6)
        if root_at(x, y) != state["window"]:
            raise Stop(f"the note isn't where it should be, so no click was made (there: {describe(root_at(x, y))})")
        mouse_drag([(x, y)])                                  # into the note, which brings ET-Notes to the front
        state = wait_for(in_front, 3, "ET-Notes in front")
        check("a note starts at 100 %, without a zoom label", state["note_zoom"] == 100 and state["zoom_label"] == ""
              and state["note_size"] == 11, f"{state['note_zoom']} {state['note_size']} {state['zoom_label']!r}")
        must_be_front(window, "ET-Notes")
        ctrl_wheel(1)
        state = state_when(lambda s: s["note_zoom"] == 110)
        check("Ctrl + the mouse wheel up makes the note's text bigger, and says how big",
              state["note_zoom"] == 110 and state["note_size"] == 12.1 and state["zoom_label"] == "‎110%",
              f"{state['note_zoom']} {state['note_size']} {state['zoom_label']!r}")
        must_be_front(window, "ET-Notes")
        ctrl_wheel(-3)
        state = state_when(lambda s: s["note_zoom"] == 80)
        check("Ctrl + the mouse wheel down makes it smaller", state["note_zoom"] == 80 and state["note_size"] == 8.8
              and state["zoom_label"] == "‎80%", f"{state['note_zoom']} {state['note_size']}")
        must_be_front(window, "ET-Notes")
        winkeys.combo(ord("0"), winkeys.VK_CONTROL)
        state = state_when(lambda s: s["note_zoom"] == 100)
        check("Ctrl+0 brings it back to 100 %, and the label goes",
              state["note_zoom"] == 100 and state["note_size"] == 11 and state["zoom_label"] == "",
              f"{state['note_zoom']} {state['zoom_label']!r}")
        must_be_front(window, "ET-Notes")
        winkeys.combo(VK_OEM_PLUS, winkeys.VK_CONTROL)
        winkeys.combo(VK_OEM_PLUS, winkeys.VK_CONTROL)
        winkeys.combo(VK_OEM_MINUS, winkeys.VK_CONTROL)
        time.sleep(0.3)                            # (110 % comes twice on the way: up, up, down)
        state = state_when(lambda s: s["note_zoom"] == 110)
        check("Ctrl + plus and Ctrl + minus work too", state["note_zoom"] == 110, str(state["note_zoom"]))
        check("... and the note's text is as it was", "Shopping list: milk, bread" in state["notes"])
        command(f"grab {OUT / 'note-zoom.png'}")
        command("hide")

        # 5. Draw mode, with the real mouse and keyboard; its mouse and house buttons over Notepad
        check_draw_mode()
        check_wheel_and_text()
        check_mouse_mode(pad)
        check_recording(pad)
        check_quiet_return(pad)
        trashed = check_quick_view(real_running)
        check_panels()

        # 6. A second start shows the first window; after a restart everything is still there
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
        check("the note's text size is kept too", state["note_zoom"] == 110 and state["note_size"] == 12.1,
              f"{state['note_zoom']} {state['note_size']}")
        p = command("panels")
        check("the panels' layout and the saved workspace are kept too",
              p["workspace"] == "Editing" and p["workspaces"] == ["Editing"]
              and p["panels"]["clips"]["tabs"] == ["panel-notes"] and not p["panels"]["codes"]["open"],
              f"{p['workspace']} {p['workspaces']} {p['panels']['clips']['tabs']}")
    except Done:
        pass
    except Stop as problem:
        check("test run", False, str(problem))
    finally:
        if not trashed:
            try:
                trashed = (command("quick") or {}).get("trashed", [])
            except Exception:  # noqa: BLE001
                pass
        stop(process)
        if notepad:
            notepad.kill()
        restore_clipboard(original_clipboard)
        user32.SetCursorPos(*original_cursor)
        if original_window:
            winkeys.focus_window(original_window, 1.0)

    if EXE:
        end = time.time() + 10
        while unpacked_folders() - unpacked_before and time.time() < end:
            time.sleep(0.3)
        left = unpacked_folders() - unpacked_before
        check("the exe leaves no unpacked files in the temp folder", not left, ", ".join(sorted(left)))
    if trashed:
        removed = clear_from_recycle_bin(trashed)
        check("the test's own files are taken out of the Recycle Bin again", removed == len(trashed),
              f"{removed} of {len(trashed)}")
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
