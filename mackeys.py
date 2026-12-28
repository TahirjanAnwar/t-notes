"""macOS helpers for ET-Notes, the same functions as winkeys.py: the two system-wide shortcuts (Carbon hot keys, which
need no permission), bringing ET-Notes to the front (AppKit), and what draw mode needs from the window server: its
windows over the menu bar and the Dock, kept out of screen recordings (NSWindow sharingType), and the Screen
Recording permission. Also the clipboard's private marks of password managers (nspasteboard.org).

A "window" here is a Qt window id (an NSView); foreground() gives the frontmost app's process id.
Needs pyobjc (pyobjc-framework-Cocoa and -Quartz); see requirements-mac.txt. Adapted from Terjiman's mackeys.py.
"""
from __future__ import annotations

import ctypes
import os
import time

import AppKit
import Quartz

# Window levels (NSWindow.h): the menu bar is at 24 and the Dock at 20, so draw mode sits just above both; popup menus
# (101) and tooltips stay above it.
DRAW_LEVEL = 25                         # NSStatusWindowLevel
DRAW_TOP_LEVEL = 26                     # the draw bar and the 3, 2, 1, over the drawing
CAN_JOIN_ALL_SPACES, FULL_SCREEN_AUXILIARY = 1 << 0, 1 << 8
PRIVATE_TYPES = ("org.nspasteboard.ConcealedType", "org.nspasteboard.TransientType",
                 "com.agilebits.onepassword", "de.petermaurer.TransientPasteboardType")


# ---------------------------------------------------------------- apps, windows and focus

def foreground() -> int:
    app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    return int(app.processIdentifier()) if app is not None else 0


def window_pid(window: int) -> int:
    return os.getpid() if window else 0


def allow_others_to_focus() -> None:
    """Only Windows needs this (see winkeys.py)."""


def ns_window(window_id: int):
    """The NSWindow of a Qt window id (its NSView), or None (also under Qt's offscreen platform, which has none)."""
    from PySide6.QtGui import QGuiApplication
    if not window_id or QGuiApplication.platformName() != "cocoa":
        return None
    try:
        import objc
        view = objc.objc_object(c_void_p=ctypes.c_void_p(int(window_id)))
        return view.window()
    except Exception:  # noqa: BLE001
        return None


def focus_window(window_id: int, timeout: float = 0.6) -> bool:
    """Brings ET-Notes and this window of it to the front, with the keyboard. True when ET-Notes is the active app."""
    app = AppKit.NSApplication.sharedApplication()
    app.activateIgnoringOtherApps_(True)
    window = ns_window(window_id)
    if window is not None:
        window.makeKeyAndOrderFront_(None)
    from PySide6.QtCore import QCoreApplication, QEventLoop
    end = time.monotonic() + timeout
    while time.monotonic() < end and not app.isActive():
        QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 10)
        time.sleep(0.005)
    return bool(app.isActive())


def put_behind(window_id: int) -> None:
    """Puts a window behind the others; the app in front keeps the keys."""
    window = ns_window(window_id)
    if window is not None:
        window.orderBack_(None)


def idle_seconds() -> float:
    """How long nobody has touched the keyboard or the mouse."""
    return float(Quartz.CGEventSourceSecondsSinceLastEventType(0, 0xFFFFFFFF))     # this login, any key or movement


def over_everything(window_id: int, level: int = DRAW_LEVEL) -> bool:
    """Draw mode's windows: over the menu bar and the Dock, on every desktop (Space) and over full-screen apps, and
    still shown when another app is in front (mouse mode). Qt sets the level again when it shows a window, so call
    this after showing it."""
    window = ns_window(window_id)
    if window is None:
        return False
    window.setLevel_(level)
    window.setCollectionBehavior_(window.collectionBehavior() | CAN_JOIN_ALL_SPACES | FULL_SCREEN_AUXILIARY)
    window.setHidesOnDeactivate_(False)
    return True


def keep_out_of_recordings(window_id: int, on: bool) -> bool:
    """A window that shows on the screen but not in screenshots and recordings (NSWindowSharingNone)."""
    window = ns_window(window_id)
    if window is None:
        return False
    window.setSharingType_(0 if on else 1)          # NSWindowSharingNone / NSWindowSharingReadOnly
    return True


def kept_out(window_id: int) -> bool:
    window = ns_window(window_id)
    return window is not None and int(window.sharingType()) == 0


def screen_capture_allowed() -> bool | None:
    """Has ET-Notes the Screen Recording permission (draw mode's picture of the screen, and recording)? None when
    macOS can't tell (10.15: the first picture asks)."""
    check = getattr(Quartz, "CGPreflightScreenCaptureAccess", None)
    return bool(check()) if check is not None else None


def ask_screen_capture() -> None:
    """Lets macOS ask for the Screen Recording permission (it shows its own message, once)."""
    ask = getattr(Quartz, "CGRequestScreenCaptureAccess", None)
    if ask is not None:
        ask()


def open_screen_capture_settings() -> None:
    url = AppKit.NSURL.URLWithString_("x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture")
    AppKit.NSWorkspace.sharedWorkspace().openURL_(url)


# ---------------------------------------------------------------- the clipboard's private marks

def pasteboard_private() -> bool:
    """Did a password manager mark what is on the clipboard as private (concealed or transient)?"""
    types = AppKit.NSPasteboard.generalPasteboard().types() or []
    return any(str(kind) in PRIVATE_TYPES for kind in types)


def copy_private_text(text: str) -> bool:
    """Copies a secret the way password managers do: the text, marked as concealed in the same write (clipboard
    tools and history keep it out)."""
    board = AppKit.NSPasteboard.generalPasteboard()
    board.clearContents()
    board.declareTypes_owner_([AppKit.NSPasteboardTypeString, PRIVATE_TYPES[0]], None)
    ok = bool(board.setString_forType_(text, AppKit.NSPasteboardTypeString))
    board.setData_forType_(AppKit.NSData.data(), PRIVATE_TYPES[0])
    return ok


def mark_pasteboard_private() -> None:
    """Best effort for a copy Qt already made (a test copy's picture): adds the concealed mark to it."""
    board = AppKit.NSPasteboard.generalPasteboard()
    board.addTypes_owner_([PRIVATE_TYPES[0]], None)
    board.setData_forType_(AppKit.NSData.data(), PRIVATE_TYPES[0])


# ---------------------------------------------------------------- the system-wide shortcuts (Carbon hot keys)

CMD_KEY, SHIFT_KEY, OPTION_KEY, CONTROL_KEY = 1 << 8, 1 << 9, 1 << 11, 1 << 12
KVK_SPACE = 49

# Mac virtual key codes of the US layout; shortcuts use these positions on every layout.
_CHARS = {"A": 0, "S": 1, "D": 2, "F": 3, "H": 4, "G": 5, "Z": 6, "X": 7, "C": 8, "V": 9, "B": 11, "Q": 12,
          "W": 13, "E": 14, "R": 15, "Y": 16, "T": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23,
          "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "O": 31, "U": 32, "[": 33, "I": 34,
          "P": 35, "L": 37, "J": 38, "'": 39, "K": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "N": 45, "M": 46,
          ".": 47, "`": 50}
_F_KEYS = [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90]
_QT_SPECIAL = {0x01000030 + i: code for i, code in enumerate(_F_KEYS)}      # Qt F1 ... F20
_QT_SPECIAL.update({
    0x01000010: 115, 0x01000011: 119,                     # Home, End
    0x01000016: 116, 0x01000017: 121,                     # PageUp, PageDown
    0x01000012: 123, 0x01000013: 126, 0x01000014: 124, 0x01000015: 125,   # arrows
    0x01000001: 48, 0x01000003: 51, 0x01000007: 117,      # Tab, Backspace, forward Delete
})


def shortcut_to_native(key: int, ctrl: bool, shift: bool, alt: bool, meta: bool) -> tuple[int, int] | None:
    """(Carbon modifiers, Mac key code), or None. Qt on macOS calls Cmd "Control" and the Control key "Meta", so
    ET-Notes' Ctrl+Alt+N is Cmd+Option+N (⌘⌥N) on a Mac."""
    if key in _QT_SPECIAL:
        code = _QT_SPECIAL[key]
    elif key == 0x20:
        code = KVK_SPACE
    elif 0x20 < key < 0x7F and chr(key).upper() in _CHARS:
        code = _CHARS[chr(key).upper()]
    else:
        return None
    mods = (CMD_KEY if ctrl else 0) | (SHIFT_KEY if shift else 0) | (OPTION_KEY if alt else 0) | \
        (CONTROL_KEY if meta else 0)
    if not (mods & (CMD_KEY | OPTION_KEY | CONTROL_KEY)) and code not in _F_KEYS:
        return None                      # Shift+letter alone would stop people typing capitals
    return mods, code


_carbon = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/Carbon.framework/Carbon")


class _HotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
_carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
_carbon.GetApplicationEventTarget.argtypes = []
_carbon.InstallEventHandler.restype = ctypes.c_int32
_carbon.InstallEventHandler.argtypes = [ctypes.c_void_p, _HANDLER, ctypes.c_ulong, ctypes.POINTER(_EventTypeSpec),
                                        ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_carbon.RegisterEventHotKey.restype = ctypes.c_int32
_carbon.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, _HotKeyID, ctypes.c_void_p, ctypes.c_uint32,
                                        ctypes.POINTER(ctypes.c_void_p)]
_carbon.UnregisterEventHotKey.restype = ctypes.c_int32
_carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
_carbon.GetEventParameter.restype = ctypes.c_int32
_carbon.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                      ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]


def _fourcc(text: str) -> int:
    return int.from_bytes(text.encode("ascii"), "big")


K_EVENT_CLASS_KEYBOARD, K_EVENT_HOT_KEY_PRESSED = _fourcc("keyb"), 5
K_PARAM_DIRECT_OBJECT, TYPE_HOT_KEY_ID = _fourcc("----"), _fourcc("hkid")
SIGNATURE = _fourcc("TNTS")


class HotkeyListener:
    """The system-wide shortcuts, by number (1 opens ET-Notes, 2 starts draw mode), through Carbon's
    RegisterEventHotKey. macOS calls callback(number) on the main thread each time one is pressed. Use it from the
    main thread."""

    def __init__(self, callback):
        self._callback = callback
        self._refs: dict[int, ctypes.c_void_p] = {}
        self._handler_ref = ctypes.c_void_p()
        self._handler = _HANDLER(self._on_event)       # kept alive: Carbon calls it for as long as the app runs
        spec = _EventTypeSpec(K_EVENT_CLASS_KEYBOARD, K_EVENT_HOT_KEY_PRESSED)
        self.installed = _carbon.InstallEventHandler(_carbon.GetApplicationEventTarget(), self._handler, 1,
                                                     ctypes.byref(spec), None, ctypes.byref(self._handler_ref)) == 0

    def _on_event(self, call_ref, event, user_data):
        hotkey = _HotKeyID()
        _carbon.GetEventParameter(event, K_PARAM_DIRECT_OBJECT, TYPE_HOT_KEY_ID, None, ctypes.sizeof(hotkey), None,
                                  ctypes.byref(hotkey))
        if hotkey.signature == SIGNATURE and hotkey.id in self._refs:
            try:
                self._callback(int(hotkey.id))
            except Exception:  # noqa: BLE001 - never let an error escape into Carbon
                pass
        return 0

    def set(self, mods: int, code: int, number: int = 1) -> bool:
        """Switches shortcut `number` to new keys ((0, 0): none). False if another app already uses them."""
        self._free(number)
        if mods == 0 and code == 0:
            return True
        ref = ctypes.c_void_p()
        status = _carbon.RegisterEventHotKey(code, mods, _HotKeyID(SIGNATURE, number),
                                             _carbon.GetApplicationEventTarget(), 0, ctypes.byref(ref))
        if status != 0:
            return False
        self._refs[number] = ref
        return True

    def _free(self, number: int) -> None:
        ref = self._refs.pop(number, None)
        if ref:
            _carbon.UnregisterEventHotKey(ref)

    def stop(self) -> None:
        for number in list(self._refs):
            self._free(number)


# ---------------------------------------------------------------- the typing language

def typing_language() -> str:
    """Nothing for draw mode to show: a Mac shows its keyboards itself when they are changed (Ctrl+Space)."""
    return ""


def next_typing_language() -> None:
    pass
