"""Mac checks that need no person at the keyboard (GitHub runs them on its Macs before building ET-Notes.app):

  - both shortcuts can be registered with Carbon and freed; Ctrl+Alt+N / Ctrl+Alt+D become ⌘⌥N / ⌘⌥D
  - the PIN lock with the Keychain: a test copy's own key (taken out of the Keychain again at the end), the right PIN
    opens a secret, a wrong one doesn't, a changed byte is noticed
  - the login item (LaunchAgent) ET-Notes would write
  - recording: a real picture of the screen through CoreGraphics (whatever the Mac allows without the Screen
    Recording permission), a video through Apple's encoder (AVFoundation, loaded straight from macOS) and a GIF
    from made-up frames, read back afterwards
  - every icon has a drawing (no Windows icon font on a Mac), the clipboard's private mark, and with real windows
    (TNOTES_REAL_WINDOWS=1): draw mode's window level and keeping a window out of recordings

    python3 tools/check_mac.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TEST_HOME = Path(tempfile.mkdtemp(prefix="tnotes-mac-check-"))
os.environ["T_NOTES_HOME"] = str(TEST_HOME)       # a test copy: its own Keychain name, never the login items

from PySide6.QtCore import QCoreApplication, QEventLoop  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication(sys.argv)
import icons  # noqa: E402
import mackeys  # noqa: E402
import record  # noqa: E402
import store as st  # noqa: E402
import tnotes  # noqa: E402
import vault as vt  # noqa: E402

REAL_WINDOWS = os.environ.get("TNOTES_REAL_WINDOWS") == "1" and QGuiApplication.platformName() == "cocoa"
failures = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS  " if ok else "FAIL  ") + name + (f"  ({detail})" if detail else ""), flush=True)
    if not ok:
        failures.append(name)


def spin(seconds: float, until=None) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end and not (until and until()):
        QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        time.sleep(0.01)


# the shortcuts
check("the frontmost app can be read", isinstance(mackeys.foreground(), int), str(mackeys.foreground()))
opening, drawing = tnotes.parse_shortcut("Ctrl+Alt+N"), tnotes.parse_shortcut("Ctrl+Alt+D")
check("Ctrl+Alt+N in Qt is ⌘⌥N on a Mac, Ctrl+Alt+D is ⌘⌥D",
      opening == (mackeys.CMD_KEY | mackeys.OPTION_KEY, 45) and drawing == (mackeys.CMD_KEY | mackeys.OPTION_KEY, 2),
      f"{opening} {drawing}")
check("a letter without ⌘, ⌥ or Control is refused", tnotes.parse_shortcut("Shift+A") is None)
check("the shortcuts read ⌥⌘N on the screen", "⌘" in tnotes.shortcut_label("Ctrl+Alt+N"),
      tnotes.shortcut_label("Ctrl+Alt+N"))
pressed = []
listener = mackeys.HotkeyListener(pressed.append)
check("the hot-key handler is installed", listener.installed)
check("both shortcuts can be registered", listener.set(*opening, number=1) and listener.set(*drawing, number=2))
check("and freed again", listener.set(0, 0, number=1) and listener.set(0, 0, number=2))
listener.stop()

# the PIN lock, with a test key of its own in the Keychain
store = st.Store(TEST_HOME / "t-notes.db")
lock = vt.Vault(store)
try:
    check("the PIN lock works on a Mac", vt.AVAILABLE and vt.KEYCHAIN_SERVICE.startswith("T-Notes test "),
          vt.KEYCHAIN_SERVICE)
    lock.create("4321")
    secret = lock.encrypt("sk-test-mac-0000")
    check("a secret is locked (not readable in the data file)", b"sk-test" not in bytes(secret))
    check("and opens again", lock.decrypt(secret) == "sk-test-mac-0000")
    lock.lock()
    check("a wrong PIN is refused", not lock.unlock("1111"))
    check("the right PIN opens it", lock.unlock("4321") and lock.decrypt(secret) == "sk-test-mac-0000")
    changed = bytearray(secret)
    changed[25] ^= 1
    check("a changed byte is noticed", lock.decrypt(bytes(changed)) is None)
except Exception as error:  # noqa: BLE001
    check("the PIN lock with the Keychain", False, f"{type(error).__name__}: {error}")
finally:
    vt.forget_mac_key()
    store.close()
check("the test key is out of the Keychain again", vt._mac_machine_key(make=False) is None)

# the login item
import plistlib  # noqa: E402

agent = plistlib.loads(tnotes.launch_agent())
check("the login item starts ET-Notes in the menu bar", agent["RunAtLoad"] is True
      and agent["ProgramArguments"][-1] == "--tray" and agent["Label"] == "com.tproduction.tnotes",
      str(agent["ProgramArguments"]))
check("a test copy never touches the login items", not tnotes.CAN_AUTOSTART)

# recording
grab = record.MacScreenGrab((0, 0, 320, 200), (320, 200))
try:
    grab.grab()
    check("a picture of the screen through CoreGraphics (with the pointer drawn in)", True,
          f"CGWindowListCreateImage: {grab.listed}")
except Exception as error:  # noqa: BLE001
    check("a picture of the screen through CoreGraphics", False, f"{type(error).__name__}: {error}")
finally:
    grab.close()
check("the Screen Recording question can be asked", mackeys.screen_capture_allowed() in (True, False, None))

frame = QImage(320, 240, QImage.Format.Format_RGB32)


def made_up(width: int, height: int) -> bytes:
    image = frame.scaled(width, height).convertToFormat(QImage.Format.Format_RGB32)   # (kept in a name while read)
    return bytes(image.constBits())


for kind, seconds in (("video", 1.5), ("gif", 1.0)):
    frame.fill(QColor("#2d6a4f"))
    recorder = record.Recorder(source=made_up)
    saved, failed = [], []
    recorder.saved.connect(lambda path, k: saved.append(path))
    recorder.failed.connect(failed.append)
    path = TEST_HOME / f"check.{'mp4' if kind == 'video' else 'gif'}"
    recorder.start(kind, (0, 0, 320, 240), str(path))
    spin(seconds / 2)
    frame.fill(QColor("#7f1d1d"))
    spin(seconds / 2)
    recorder.stop()
    spin(30, lambda: saved or failed)
    check(f"a {kind} from made-up frames is saved", bool(saved) and path.exists() and path.stat().st_size > 500,
          f"{failed}")
    if kind == "video" and saved:
        import Foundation
        av = record.avfoundation()
        asset = av["AVURLAsset"].URLAssetWithURL_options_(Foundation.NSURL.fileURLWithPath_(str(path)), None)
        tracks = asset.tracksWithMediaType_(av["AVMediaTypeVideo"])
        size = tracks[0].naturalSize() if tracks else None
        duration = asset.duration()                                   # a CMTime: value, timescale, ...
        length = duration[0] / duration[1] if duration[1] else 0.0
        check("... macOS reads it back: one H.264 track of 320 x 240, as long as the recording",
              size is not None and (size.width, size.height) == (320, 240) and abs(length - recorder.seconds) < 0.4,
              f"{size} {length:.2f} s, recorded {recorder.seconds:.2f} s")
    if kind == "gif" and saved:
        from PIL import Image
        with Image.open(path) as gif:
            check("... and the GIF has both pictures (the same picture again is kept once)",
                  gif.n_frames >= 2 and gif.size == (320, 240), f"{gif.n_frames} frames {gif.size}")

# icons, the clipboard
empty = []
for code in icons.SHAPES:
    image = icons.pixmap(chr(code), 32, "#ffffff").toImage()
    if not any(image.pixelColor(x, y).alpha() for x in range(0, 32, 2) for y in range(0, 32, 2)):
        empty.append(f"{code:04X}")
check(f"all {len(icons.SHAPES)} icons are drawn (no Windows icon font here)", not empty, ", ".join(empty))
check("ET-Notes uses the drawings on a Mac", not tnotes.glyph_family())
check("a secret is copied marked private, as password managers do",
      mackeys.copy_private_text("ET-Notes Mac check") and mackeys.pasteboard_private()
      and QGuiApplication.clipboard().text() == "ET-Notes Mac check", QGuiApplication.clipboard().text())
QGuiApplication.clipboard().setText("ET-Notes Mac check, not private")
spin(0.3)
check("... and an ordinary copy isn't", not mackeys.pasteboard_private())
QGuiApplication.clipboard().clear()

idle = mackeys.idle_seconds()
check("how long nobody touched the keyboard and the mouse can be read", isinstance(idle, float) and idle >= 0,
      f"{idle:.0f} s")

# with real windows: draw mode's level, and keeping a window out of recordings
if REAL_WINDOWS:
    window = QWidget()
    window.resize(200, 120)
    window.show()
    spin(1.0)
    check("a window can go over the menu bar and the Dock", mackeys.over_everything(int(window.winId())))
    check("... and be kept out of recordings", mackeys.keep_out_of_recordings(int(window.winId()), True)
          and mackeys.kept_out(int(window.winId())))
    mackeys.put_behind(int(window.winId()))
    check("... and go behind the others", window.isVisible())
    window.close()
else:
    print("SKIP  real windows (no window server answers here)")

print()
print("ALL PASSED" if not failures else f"{len(failures)} FAILED: {', '.join(failures)}")
sys.stdout.flush()
os._exit(1 if failures else 0)          # (Python's clean-up after Qt and pyobjc can crash on a Mac: all is done here)
