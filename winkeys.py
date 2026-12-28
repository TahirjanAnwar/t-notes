"""Windows helpers for ET-Notes: the system-wide shortcuts, bringing a window to the front, and the typing language.
The same code as in Terjiman, with room for a second shortcut (draw mode). Everything talks to user32 through
ctypes, so no extra packages are needed.
"""
from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
WM_APP = 0x8000
PM_NOREMOVE = 0x0000
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x0001, 0x0002, 0x0004, 0x0008, 0x4000
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_BACK, VK_TAB, VK_SHIFT, VK_CONTROL, VK_MENU, VK_SPACE = 0x08, 0x09, 0x10, 0x11, 0x12, 0x20
SW_RESTORE = 9
ASFW_ANY = 0xFFFFFFFF

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
                                wintypes.UINT]
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
user32.VkKeyScanW.restype = ctypes.c_short
user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.GetTickCount.restype = wintypes.DWORD
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                wintypes.UINT]
user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
user32.GetKeyboardLayout.restype = ctypes.c_void_p
user32.GetKeyboardLayoutList.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)]
user32.ActivateKeyboardLayout.argtypes = [ctypes.c_void_p, wintypes.UINT]
user32.ActivateKeyboardLayout.restype = ctypes.c_void_p
kernel32.GetLocaleInfoW.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.LPWSTR, ctypes.c_int]


# ---------------------------------------------------------------- windows and focus

def foreground() -> int:
    return user32.GetForegroundWindow() or 0


def is_window(hwnd: int) -> bool:
    return bool(hwnd) and bool(user32.IsWindow(hwnd))


def top_level(hwnd: int) -> int:
    return user32.GetAncestor(hwnd, 2) or hwnd if hwnd else 0   # GA_ROOT


def window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def allow_others_to_focus() -> None:
    """Lets the running ET-Notes bring its window forward when a second copy is started."""
    user32.AllowSetForegroundWindow(ASFW_ANY)


def focus_window(hwnd: int, timeout: float = 0.6) -> bool:
    """Brings hwnd to the front with the keyboard focus. True when it really is the foreground window."""
    if not is_window(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    if not user32.SetForegroundWindow(hwnd):
        # Windows only lets the foreground program hand over the focus. Borrowing its input queue for a moment
        # counts as that, and is what most launchers do.
        current = foreground()
        theirs = user32.GetWindowThreadProcessId(current, None) if current else 0
        mine = kernel32.GetCurrentThreadId()
        attached = bool(theirs and theirs != mine and user32.AttachThreadInput(mine, theirs, True))
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(mine, theirs, False)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if foreground() == hwnd:
            return True
        time.sleep(0.01)
    return foreground() == hwnd


def put_behind(hwnd: int) -> None:
    """Puts a window right behind the one in front, which keeps the keys."""
    front = foreground()
    if front != hwnd:
        always_on_top = front and user32.GetWindowLongW(front, -20) & 0x8      # (behind such a window: before the rest)
        user32.SetWindowPos(hwnd, None if always_on_top else front, 0, 0, 0, 0, 0x0013)     # same place, not activated


def idle_seconds() -> float:
    """How long nobody has touched the keyboard or the mouse."""
    last = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(last)):
        return 0.0
    return ((kernel32.GetTickCount() - last.dwTime) & 0xFFFFFFFF) / 1000


# ---------------------------------------------------------------- the typing language

def keyboards() -> list[int]:
    """The keyboards set up in Windows (English, Uyghur ...), in its order."""
    found = (ctypes.c_void_p * 64)()
    return [found[i] or 0 for i in range(user32.GetKeyboardLayoutList(64, found))]


def typing_language() -> str:
    """The language the keys type in ET-Notes now, by its own name ("English", "Türkçe"); "" when Windows has one
    keyboard only: then there is nothing to change."""
    if len(keyboards()) < 2:
        return ""
    name = ctypes.create_unicode_buffer(85)
    language = (user32.GetKeyboardLayout(0) or 0) & 0xFFFF
    kernel32.GetLocaleInfoW(language, 0x0004, name, 85)          # LOCALE_SNATIVELANGUAGENAME
    return name.value


def next_typing_language() -> None:
    """The next keyboard, as Windows' own keys (Alt+Shift, Win+Space) do. ET-Notes' window has the keys then, so Windows
    takes it over for the taskbar and the other programs too."""
    every, now = keyboards(), user32.GetKeyboardLayout(0) or 0
    if len(every) > 1:
        user32.ActivateKeyboardLayout(every[(every.index(now) + 1) % len(every)] if now in every else every[0], 0)


# ---------------------------------------------------------------- keystrokes (the tests press the shortcut)

def _key(vk: int, up: bool = False) -> INPUT:
    event = INPUT(type=INPUT_KEYBOARD)
    event.u.ki = KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, 0)
    return event


def send(events: list[INPUT]) -> bool:
    if not events:
        return True
    array = (INPUT * len(events))(*events)
    return user32.SendInput(len(events), array, ctypes.sizeof(INPUT)) == len(events)


def combo(vk: int, *modifiers: int) -> bool:
    """Presses modifier(s) + key, like a person would."""
    return send([_key(m) for m in modifiers] + [_key(vk), _key(vk, True)] + [_key(m, True) for m in reversed(modifiers)])


# ---------------------------------------------------------------- the system-wide shortcut

# Qt key codes for keys that aren't printable characters, and their Windows virtual-key codes.
_QT_SPECIAL = {
    0x01000030 + i: 0x70 + i for i in range(24)          # F1 ... F24
}
_QT_SPECIAL.update({
    0x01000006: 0x2D, 0x01000007: 0x2E,                   # Insert, Delete
    0x01000010: 0x24, 0x01000011: 0x23,                   # Home, End
    0x01000016: 0x21, 0x01000017: 0x22,                   # PageUp, PageDown
    0x01000012: 0x25, 0x01000013: 0x26, 0x01000014: 0x27, 0x01000015: 0x28,   # arrows
    0x01000008: 0x13, 0x01000026: 0x91, 0x01000009: 0x2C,  # Pause, ScrollLock, Print
    0x01000001: VK_TAB, 0x01000003: VK_BACK,
})
_NO_MODIFIER_OK = {0x70 + i for i in range(24)} | {0x13, 0x91}   # F-keys, Pause and Scroll Lock may stand alone


def shortcut_to_windows(key: int, ctrl: bool, shift: bool, alt: bool, win: bool) -> tuple[int, int] | None:
    """(modifiers, virtual key) for RegisterHotKey, or None if the key can't be a shortcut."""
    if key in _QT_SPECIAL:
        vk = _QT_SPECIAL[key]
    elif key == 0x20:
        vk = VK_SPACE
    elif 0x41 <= key <= 0x5A or 0x30 <= key <= 0x39:      # A-Z and 0-9 are the same in Qt and Windows
        vk = key
    elif 0x21 <= key <= 0xFFFF:
        scan = user32.VkKeyScanW(chr(key))                # punctuation: depends on the keyboard layout
        if scan == -1:
            return None
        vk = scan & 0xFF
    else:
        return None
    mods = (MOD_CONTROL if ctrl else 0) | (MOD_SHIFT if shift else 0) | (MOD_ALT if alt else 0) | (MOD_WIN if win else 0)
    if not (mods & (MOD_CONTROL | MOD_ALT | MOD_WIN)) and vk not in _NO_MODIFIER_OK:
        return None                                       # Shift+letter alone would stop people typing capitals
    return mods, vk


shortcut_to_native = shortcut_to_windows        # the name tnotes.py uses on every system (see mackeys.py)


class HotkeyListener(threading.Thread):
    """Owns the system-wide shortcuts, by number (ET-Notes: 1 opens the window, 2 starts draw mode). RegisterHotKey
    belongs to a thread, so this thread runs its own message loop and calls callback(number) (on this thread) each
    time a shortcut is pressed."""

    _SET = WM_APP + 1

    def __init__(self, callback):
        super().__init__(name="t-notes-hotkey", daemon=True)
        self._callback = callback
        self._ready = threading.Event()
        self._answered = threading.Event()
        self._wanted: dict[int, tuple[int, int]] = {}
        self._results: dict[int, bool] = {}
        self._thread_id = 0
        self.start()
        self._ready.wait(3)

    def run(self):
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)   # makes the message queue
        self._thread_id = kernel32.GetCurrentThreadId()
        self._ready.set()
        registered: set[int] = set()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam in registered:
                try:
                    self._callback(int(msg.wParam))
                except Exception:   # noqa: BLE001 - never let the shortcut thread die
                    pass
            elif msg.message == self._SET:
                number = int(msg.wParam)
                if number in registered:
                    user32.UnregisterHotKey(None, number)
                    registered.discard(number)
                mods, vk = self._wanted.get(number, (0, 0))
                if vk and user32.RegisterHotKey(None, number, mods | MOD_NOREPEAT, vk):
                    registered.add(number)
                self._results[number] = number in registered or not vk
                self._answered.set()
        for number in registered:
            user32.UnregisterHotKey(None, number)

    def set(self, mods: int, vk: int, number: int = 1) -> bool:
        """Switches shortcut `number` to new keys (vk 0 = none). False if another program already uses them."""
        self._answered.clear()
        self._wanted[number] = (mods, vk)
        user32.PostThreadMessageW(self._thread_id, self._SET, number, 0)
        return self._answered.wait(3) and self._results.get(number, False)

    def stop(self):
        user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self.join(2)
