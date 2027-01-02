"""Checks draw mode (draw.py) without touching the real screen: a hidden draw window on a made-up screen, worked
with made-up mouse and key events. It checks the tools, undo and redo, the eraser, the boards, the laser, pasting,
moving, resizing, turning and deleting (lines, shapes, texts and pictures), copy, save (PNG, JPG or the smaller one: the save
button's right-click menu), the area (copy or save one part; its button turns it off again), the mouse button (it clears everything; the
bar stays over the screen; drawing again pictures the screen anew), the house button (the drawing stays), the box
button that is held for round corners, the colours' and the laser's wheel, the language sign at a text, recording a
video and a GIF (3, 2, 1, the stop button and its time, the bar kept out of the recording, Esc, closing; the frames
come from made-up pictures, never from the real screen; each leaves a little picture for Quick view) and what is
remembered for next time. It also leaves pictures of the tool bar and the area (English and Uyghur) and of a drawing
in test-output\\draw, to look at. Its copies are marked private (a real ET-Notes doesn't keep them), and the clipboard
is put back as it was at the end.

    .venv\\Scripts\\python.exe tools\\check_draw.py [OUT_DIR] [--part drawing|moving|bar|texts|recording|languages]

Without --part it does all six, one after the other. The parts don't need each other, so they can also run at the same
time, each with its own OUT_DIR; only "drawing" uses the clipboard. "moving" is the move tool with lines and shapes;
"bar" is the held box button, the colours and the laser; "texts" is the mouse wheel's sizes and text boxes.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ARGS = sys.argv[1:]
PART = ""
if "--part" in ARGS:
    PART = ARGS[ARGS.index("--part") + 1]
    del ARGS[ARGS.index("--part"):ARGS.index("--part") + 2]
OUT = Path(ARGS[0] if ARGS else ROOT / "test-output" / (f"draw-{PART}" if PART else "draw")).resolve()
os.environ["T_NOTES_HOME"] = str(OUT / "home")       # tnotes is only imported for its look and texts

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRect, QRectF, QSize, QTimer, QUrl, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QDragEnterEvent, QDropEvent, QGuiApplication, QImage,  # noqa: E402
                           QKeyEvent, QLinearGradient, QMouseEvent, QPainter, QPixmap, QTextCursor, QWheelEvent)
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

import draw  # noqa: E402
import pictures  # noqa: E402
import record  # noqa: E402
import tnotes  # noqa: E402

W, H = 1600, 900
LEFT, RIGHT, NONE = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton, Qt.MouseButton.NoButton
NEW_SCREENS = ["#2d6a4f", "#7f1d1d", "#1e3a8a", "#6b21a8"]    # the made-up screen each time it is pictured anew
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  ({detail})" if detail else ""), flush=True)
    return ok


class Settings:
    def __init__(self):
        self.data: dict = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value) -> None:
        self.data[key] = value


class Host:
    """What ET-Notes gives draw mode: texts, fonts, settings, the pictures folder, the log, the screen as it is now,
    the focus, opening ET-Notes and the shortcuts."""

    def __init__(self, lang: str):
        locales = tnotes.load_locales()
        self.strings = {**locales["en"], **locales.get(lang, {})}
        self.fonts = tnotes.Fonts()
        self.settings = Settings()
        self.logged: list[str] = []
        self.grabs = 0
        self.opened = 0
        self.languages = ["English", "ئۇيغۇرچە"]                  # the keyboards of this made-up computer
        self.seen = QImage(64, 64, QImage.Format.Format_RGB32)    # what a recording "sees" (the checks set it)
        self.seen.fill(QColor("#000000"))
        self.files: list[tuple[str, str]] = []                    # recordings saved
        self.failures: list[str] = []
        self.copies: list[QImage] = []                            # what Copy gave ET-Notes (for Quick view)
        self._recorder: record.Recorder | None = None

    def screen_picture(self, window) -> QImage:
        """The screen "as it is now", after mouse mode: another colour each time, so the checks can tell."""
        self.grabs += 1
        image = QImage(W, H, QImage.Format.Format_RGB32)
        image.fill(QColor(NEW_SCREENS[(self.grabs - 1) % len(NEW_SCREENS)]))
        return image

    def focus(self, window) -> None:
        pass

    def open_tnotes(self) -> None:
        self.opened += 1

    def shortcut_text(self, name: str) -> str:
        return {"shortcut": "Ctrl+Alt+N", "draw_shortcut": "Ctrl+Alt+D"}.get(name, "")

    def t(self, name: str, /, **args) -> str:
        text = self.strings.get(name, name)
        for key, value in args.items():
            text = text.replace("{" + key + "}", str(value))
        return text

    def text_font(self, text: str, size: float):
        return self.fonts.text(text, size)

    def typing_language(self) -> str:
        return self.languages[0] if len(self.languages) > 1 else ""

    def next_typing_language(self) -> None:
        self.languages.append(self.languages.pop(0))

    def pictures_folder(self) -> Path:
        return OUT / "saved"

    def log(self, text: str) -> None:
        self.logged.append(text)

    def videos_folder(self) -> Path:
        return OUT / "videos"

    def save_picture(self, image: QImage) -> Path:
        """As ET-Notes does: PNG, JPG or the smaller one, as the picture type setting says."""
        kind = self.settings.get("picture_type") or "png"
        return pictures.save(image, self.pictures_folder(), time.strftime("ET-Notes %Y-%m-%d %H.%M.%S"), kind)

    def copy_picture(self, image: QImage) -> None:
        put_on_clipboard(image=image)
        self.copies.append(image)

    def recorder(self) -> record.Recorder:
        """A real recorder, but its frames are self.seen (the real screen is never read)."""
        if self._recorder is None:
            self._recorder = record.Recorder(source=self.frame, log=self.log)
            self._recorder.saved.connect(lambda path, kind: self.files.append((path, kind)))
            self._recorder.failed.connect(self.failures.append)
        return self._recorder

    def frame(self, width: int, height: int) -> bytes:
        """(In the recorder's thread.) The picture the checks set, at the recorded size."""
        image = self.seen
        if image.size() != QSize(width, height):
            image = image.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        image = image.convertToFormat(QImage.Format.Format_RGB32)   # (kept in a name: its pixels are read next)
        return bytes(image.constBits())


def put_on_clipboard(text: str = "", image: QImage | None = None) -> None:
    """The test's own copies, marked private: a real ET-Notes (and Win+V history) doesn't keep them. A program that
    watches the clipboard may still be reading the copy before this one, which can keep it shut: then it tries again."""
    for _ in range(20):
        mime = QMimeData()
        if image is not None:
            mime.setImageData(image)
        else:
            mime.setText(text)
        tnotes.mark_private(mime)
        QGuiApplication.clipboard().setMimeData(mime)
        there = QGuiApplication.clipboard().mimeData()
        if there is not None and (there.hasImage() if image is not None else there.hasText() and there.text() == text):
            return
        QApplication.processEvents()                         # (the other program waits for an answer from this one)
        time.sleep(0.05)


def clipboard_copy() -> QMimeData:
    """What is on the clipboard now, to put it back at the end."""
    mime, copy = QGuiApplication.clipboard().mimeData(), QMimeData()
    if mime is not None:
        for name in mime.formats():
            copy.setData(name, mime.data(name))
    return copy


def desktop() -> QImage:
    """A made-up screen: a dark wallpaper with the ET-Notes window on it."""
    image = QImage(W, H, QImage.Format.Format_RGB32)
    p = QPainter(image)
    gradient = QLinearGradient(0, 0, W, H)
    gradient.setColorAt(0, QColor("#16324f"))
    gradient.setColorAt(1, QColor("#3b1d4f"))
    p.fillRect(image.rect(), gradient)
    window = QImage(str(ROOT / "docs" / "screenshot-en.png"))
    if not window.isNull():
        window = window.scaledToWidth(1180, Qt.TransformationMode.SmoothTransformation)
        p.drawImage(QPoint((W - window.width()) // 2, (H - window.height()) // 2 + 20), window)
    p.end()
    return image


def settle(app: QApplication, seconds: float = 0.0) -> None:
    end = time.monotonic() + seconds
    while True:
        app.processEvents()
        if time.monotonic() >= end:
            return
        time.sleep(0.01)


def mouse(w, kind, point, button, buttons, mods=Qt.KeyboardModifier.NoModifier) -> None:
    QApplication.sendEvent(w, QMouseEvent(kind, QPointF(*point), QPointF(*point), button, buttons, mods))


def drag(w, points, button=LEFT, mods=Qt.KeyboardModifier.NoModifier) -> None:
    mouse(w, QEvent.Type.MouseButtonPress, points[0], button, button, mods)
    for point in points[1:]:
        mouse(w, QEvent.Type.MouseMove, point, NONE, button, mods)
    mouse(w, QEvent.Type.MouseButtonRelease, points[-1], button, NONE, mods)


def line(start, end, steps: int = 12) -> list[tuple[float, float]]:
    return [(start[0] + (end[0] - start[0]) * i / steps, start[1] + (end[1] - start[1]) * i / steps)
            for i in range(steps + 1)]


def key(w, qt_key, text: str = "", mods=Qt.KeyboardModifier.NoModifier) -> None:
    QApplication.sendEvent(w, QKeyEvent(QEvent.Type.KeyPress, qt_key, mods, text))


def wheel(w, steps: int) -> None:
    QApplication.sendEvent(w, QWheelEvent(QPointF(800, 450), QPointF(800, 450), QPoint(0, 0), QPoint(0, 120 * steps),
                                          NONE, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))


def wait_for(app: QApplication, condition, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return bool(condition())


def video_facts(path: Path) -> dict:
    """What ffprobe says about a video (if FFmpeg is on this PC), and its last frame as a picture."""
    probe = shutil.which("ffprobe")
    if not probe:
        return {}
    import json
    import subprocess
    out = subprocess.run([probe, "-v", "error", "-show_entries", "stream=codec_name,width,height:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, timeout=60).stdout
    data = json.loads(out or "{}")
    stream = (data.get("streams") or [{}])[0]
    last = path.with_suffix(".last.png")
    subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-v", "error", "-y", "-sseof", "-0.2", "-i", str(path),
                    "-frames:v", "1", str(last)], capture_output=True, timeout=60)
    return {"codec": stream.get("codec_name"), "size": (stream.get("width"), stream.get("height")),
            "seconds": float(data.get("format", {}).get("duration", 0)), "last": QImage(str(last))}


def reddish(colour: QColor) -> bool:
    return colour.red() > 170 and colour.green() < 130 and colour.blue() < 130


def items(w, page: str = "") -> list[str]:
    return w.state()["items"][page or w.page.name]


def open_window(host: Host, app: QApplication) -> draw.DrawWindow:
    w = draw.DrawWindow(None, desktop(), host, QRect(0, 0, W, H))
    w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    w.open(hint=True)
    settle(app)
    return w


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    app = QApplication(sys.argv)
    tnotes.apply_palette(app)
    app.setStyleSheet(tnotes.STYLE)
    parts = {"drawing": check_drawing, "moving": check_moving, "bar": check_bar, "texts": check_texts,
             "recording": check_recording, "languages": check_languages}
    chosen = [PART] if PART else list(parts)
    original_clipboard = clipboard_copy() if "drawing" in chosen else None
    try:
        for name in chosen:
            app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
            app.setFont(Host("en").fonts.ui("en"))
            parts[name](app)
    finally:
        if original_clipboard is not None:
            QGuiApplication.clipboard().setMimeData(original_clipboard)
    failed = [name for name, ok, _ in results if not ok]
    print()
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED: {', '.join(failed)}")
    print(f"Pictures: {OUT}")
    return 1 if failed else 0


def check_drawing(app: QApplication) -> None:
    host = Host("en")
    w = open_window(host, app)
    ctrl = Qt.KeyboardModifier.ControlModifier
    shift = Qt.KeyboardModifier.ShiftModifier

    check("it covers the whole (made-up) screen", w.state()["geometry"] == [0, 0, W, H], str(w.state()["geometry"]))
    check("the first time it shows a hint", "Esc" in w.state()["toast"], w.state()["toast"])
    bar = w.state()["bar"]
    check("the tool bar sits at the top in the middle", bar[1] == 14 and abs(bar[0] + bar[2] / 2 - W / 2) <= 1,
          str(bar))
    check("it starts with the red pen", (w.tool, w.colour) == ("pen", "red"))

    # lines and shapes
    drag(w, line((200, 300), (420, 360)))
    check("dragging draws a pen line", items(w) == ["pen"], str(items(w)))
    check("the hint goes away when drawing starts", w.state()["toast"] == "")
    key(w, Qt.Key.Key_A, "a")
    key(w, Qt.Key.Key_4, "4")
    check("A picks the arrow, 4 the blue colour", (w.tool, w.colour) == ("arrow", "blue"), f"{w.tool} {w.colour}")
    drag(w, line((240, 520), (520, 430)))
    check("dragging with the arrow draws an arrow", items(w) == ["pen", "arrow"], str(items(w)))
    key(w, Qt.Key.Key_R, "r")
    drag(w, line((700, 200), (900, 260)), mods=shift)
    box = w.page.items[-1]
    rect = box.path.boundingRect()
    check("Shift makes a box square", box.kind == "box" and abs(rect.width() - rect.height()) < 0.5,
          f"{rect.width():.1f} x {rect.height():.1f}")
    key(w, Qt.Key.Key_C, "c")
    drag(w, line((1000, 560), (1180, 660)))
    key(w, Qt.Key.Key_H, "h")
    key(w, Qt.Key.Key_2, "2")
    drag(w, line((300, 700), (700, 705)))
    check("C draws a circle, H highlights", items(w)[-2:] == ["circle", "marker"], str(items(w)))
    key(w, Qt.Key.Key_R, "r")
    drag(w, [(50, 50), (51, 51)])
    check("a click with the box tool adds nothing", len(items(w)) == 5, str(items(w)))
    key(w, Qt.Key.Key_P, "p")
    drag(w, [(80, 820)])
    check("a click with the pen makes a dot", items(w)[-1] == "pen" and len(items(w)) == 6, str(items(w)))
    w.snapshot().save(str(OUT / "drawing.png"))

    # undo, redo, the eraser
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("Ctrl+Z takes the dot away", len(items(w)) == 5, str(items(w)))
    key(w, Qt.Key.Key_Y, "", ctrl)
    check("Ctrl+Y brings it back", len(items(w)) == 6)
    key(w, Qt.Key.Key_E, "e")
    drag(w, line((300, 250), (300, 420)))
    check("the eraser rubs out only the line it touches", items(w) == ["arrow", "box", "circle", "marker", "pen"],
          str(items(w)))
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("Ctrl+Z brings the rubbed-out line back", items(w)[0] == "pen" and len(items(w)) == 6)
    key(w, Qt.Key.Key_P, "p")
    drag(w, line((1090, 500), (1090, 720)), button=RIGHT)
    check("the right mouse button rubs out too", "circle" not in items(w) and w.tool == "pen", str(items(w)))
    key(w, Qt.Key.Key_Z, "", ctrl)
    key(w, Qt.Key.Key_Delete)
    check("Delete with no picture chosen clears the page", items(w) == [])
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("... and Ctrl+Z brings it all back", len(items(w)) == 6, str(items(w)))

    # sizes
    before = w.sizes["line"]
    wheel(w, 2)
    check("the mouse wheel makes the line thicker", w.sizes["line"] > before, f"{before} -> {w.sizes['line']:.2f}")
    wheel(w, 40)
    check("... up to a limit", w.sizes["line"] == draw.SIZES["line"][2])
    wheel(w, -60)
    check("... and thinner down to a limit", w.sizes["line"] == draw.SIZES["line"][1])
    wheel(w, 4)

    # boards
    key(w, Qt.Key.Key_W, "w")
    check("W shows the white board, with its own empty page", w.page.name == "white" and items(w) == [])
    drag(w, line((400, 400), (800, 420)))
    key(w, Qt.Key.Key_W, "w")
    check("W again goes back to the screen and its drawing",
          w.page.name == "screen" and len(items(w)) == 6 and items(w, "white") == ["pen"])
    key(w, Qt.Key.Key_6, "6")
    key(w, Qt.Key.Key_K, "k")
    check("K shows the black board, and the black pen turns white there",
          w.page.name == "black" and w.colour == "white",
          f"{w.page.name} {w.colour}")
    drag(w, line((300, 300), (900, 500)))
    w.snapshot().save(str(OUT / "black-board.png"))
    key(w, Qt.Key.Key_K, "k")
    key(w, Qt.Key.Key_1, "1")

    # the laser
    key(w, Qt.Key.Key_L, "l")
    mouse(w, QEvent.Type.MouseButtonPress, (500, 500), LEFT, LEFT)
    for point in line((500, 500), (900, 600), 20):
        mouse(w, QEvent.Type.MouseMove, point, NONE, LEFT)
    settle(app, 0.05)
    check("the laser draws a line", w.state()["laser"] > 10, str(w.state()["laser"]))
    w.snapshot().save(str(OUT / "laser.png"))
    mouse(w, QEvent.Type.MouseButtonRelease, (900, 600), LEFT, NONE)
    check("... that isn't kept", len(items(w)) == 6)
    settle(app, draw.LASER_FADE + 0.3)
    check("... and fades away", w.state()["laser"] == 0 and not w.laser_timer.isActive(), str(w.state()["laser"]))

    # pictures
    picture = QImage(400, 300, QImage.Format.Format_RGB32)
    picture.fill(QColor("#2d7d46"))
    put_on_clipboard(image=picture)
    settle(app)
    key(w, Qt.Key.Key_V, "", ctrl)
    state = w.state()
    check("Ctrl+V pastes the copied picture in the middle, chosen, with the move tool",
          state["pictures"] == [[600.0, 300.0, 400.0, 300.0]] and state["selected"] == state["pictures"][0]
          and w.tool == "move", f"{state['pictures']} {state['selected']} {w.tool}")
    drag(w, line((700, 400), (800, 450)))          # (not at its very middle: the round arrow there turns it)
    check("dragging moves it", w.state()["pictures"] == [[700.0, 350.0, 400.0, 300.0]], str(w.state()["pictures"]))
    drag(w, line((1100, 650), (1300, 700)))
    x, y, width, height = w.state()["pictures"][0]
    check("a corner resizes it, keeping its shape and the other corner",
          (x, y) == (700.0, 350.0) and abs(width / height - 4 / 3) < 0.01 and width > 400, f"{x} {y} {width} {height}")
    key(w, Qt.Key.Key_P, "p")
    drag(w, line((750, 400), (1000, 600)))
    check("the pen draws over the picture", items(w)[-2:] == ["picture", "pen"], str(items(w)))
    w.snapshot().save(str(OUT / "picture.png"))
    key(w, Qt.Key.Key_M, "m")
    drag(w, [(720, 380)])
    check("a click with the move tool chooses a picture", w.state()["selected"] is not None)
    key(w, Qt.Key.Key_Delete)
    check("Delete removes the chosen picture only", "picture" not in items(w) and items(w)[-1] == "pen", str(items(w)))
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("... and Ctrl+Z brings it back", "picture" in items(w))
    file_picture = OUT / "drop.png"
    picture.save(str(file_picture))
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(file_picture))])
    QApplication.sendEvent(w, QDragEnterEvent(QPoint(300, 250), Qt.DropAction.CopyAction, mime, LEFT,
                                              Qt.KeyboardModifier.NoModifier))
    QApplication.sendEvent(w, QDropEvent(QPointF(300, 250), Qt.DropAction.CopyAction, mime, LEFT,
                                         Qt.KeyboardModifier.NoModifier))
    check("a picture file dropped on it lands where it was dropped",
          w.state()["pictures"][-1] == [100.0, 100.0, 400.0, 300.0], str(w.state()["pictures"]))
    put_on_clipboard("just text")
    settle(app)
    key(w, Qt.Key.Key_V, "", ctrl)
    check("Ctrl+V with no picture says so", "no picture" in w.state()["toast"], w.state()["toast"])

    # copy and save
    key(w, Qt.Key.Key_C, "", ctrl)
    settle(app)
    copied = QGuiApplication.clipboard().image()
    check("Ctrl+C copies the whole page as one picture", copied.width() == W and copied.height() == H,
          f"{copied.width()} x {copied.height()}")
    key(w, Qt.Key.Key_S, "", ctrl)
    saved = w.state()["saved"]
    check("Ctrl+S saves it as a PNG in the pictures folder",
          len(saved) == 1 and Path(saved[0]).parent == OUT / "saved" and QImage(saved[0]).size() == copied.size(),
          str(saved))
    check("... and says where", "Saved" in w.state()["toast"], w.state()["toast"])
    check("Copy also gives the picture to ET-Notes, for Quick view",
          len(host.copies) == 1 and host.copies[0].size() == copied.size(), str(len(host.copies)))

    # the picture type: the save button's right-click menu
    check("the save button's tip says it saves a PNG, and that right-click changes it",
          "PNG" in w.state()["save_tip"] and "Right-click" in w.state()["save_tip"], w.state()["save_tip"])
    seen: dict = {}

    def pick(index: int) -> None:
        seen["menu"] = w.state()["type_menu"]
        w.type_menu.actions()[index].trigger()
        w.type_menu.close()

    QTimer.singleShot(150, lambda: pick(1))
    w.bar.save.customContextMenuRequested.emit(QPoint(5, 5))            # what a right-click does
    check("right-click on the save button offers PNG, JPG and the smaller one (PNG ticked)",
          [text.split(" ")[0] for text, _ in seen.get("menu", [])] == ["PNG", "JPG", "Smallest"]
          and [on for _, on in seen["menu"]] == [True, False, False], str(seen.get("menu")))
    check("choosing JPG says so, and the tip shows it",
          host.settings.get("picture_type") == "jpg" and "JPG" in w.state()["toast"]
          and "JPG" in w.state()["save_tip"], f"{host.settings.get('picture_type')} {w.state()['toast']!r}")
    key(w, Qt.Key.Key_S, "", ctrl)
    saved = w.state()["saved"]
    jpg = QImage(saved[-1]) if saved else QImage()
    check("Ctrl+S now saves a JPG of the same size", len(saved) == 2 and saved[-1].endswith(".jpg")
          and jpg.size() == copied.size(), str(saved))
    page = copied.convertToFormat(QImage.Format.Format_RGB32)
    worst = max(max(abs(page.pixelColor(x, y).red() - jpg.pixelColor(x, y).red()),
                    abs(page.pixelColor(x, y).green() - jpg.pixelColor(x, y).green()),
                    abs(page.pixelColor(x, y).blue() - jpg.pixelColor(x, y).blue()))
                for x in range(0, W, 37) for y in range(0, H, 41))
    check("... which looks the same (no colour more than 48 steps off where it was checked)", worst <= 48, str(worst))
    QTimer.singleShot(150, lambda: pick(2))
    w.crop_bar.save.customContextMenuRequested.emit(QPoint(5, 5))      # the area's save button has it too
    key(w, Qt.Key.Key_S, "", ctrl)
    saved = w.state()["saved"]
    png, jpg = len(pictures.png_bytes(copied)), len(pictures.jpg_bytes(copied))
    want = ".png" if png <= jpg else ".jpg"
    check("with Smallest it saves whichever file is smaller", host.settings.get("picture_type") == "smallest"
          and len(saved) == 3 and saved[-1].endswith(want), f"PNG {png} JPG {jpg}: {saved[-1:]}")
    host.settings.set("picture_type", "png")
    w.set_picture_type("png")

    # the area: copy or save only one part
    full = w.picture()
    key(w, Qt.Key.Key_S, "s")
    state = w.state()
    check("S picks the area tool, with a hint", w.tool == "crop" and "Drag" in state["toast"],
          f"{w.tool} {state['toast']!r}")
    check("... where the mouse wheel changes nothing", w.size_kind() is None)
    drag(w, line((300, 200), (700, 500)))
    state = w.state()
    check("dragging makes the area", state["crop"] == [300.0, 200.0, 400.0, 300.0], str(state["crop"]))
    bar = state["crop_bar"]
    check("its little bar shows under it, at its right end",
          bar is not None and abs(bar[0] + bar[2] - 700) <= 1 and abs(bar[1] - 508) <= 1, str(bar))
    grab = w.grab().toImage()
    inside, outside = grab.pixelColor(400, 300), grab.pixelColor(150, 150)
    check("around the area the page is darker, inside it is as it was",
          inside == full.pixelColor(400, 300) and outside.lightness() < full.pixelColor(150, 150).lightness() - 20,
          f"inside {inside.name()} / {full.pixelColor(400, 300).name()}, outside {outside.name()} / "
          f"{full.pixelColor(150, 150).name()}")
    w.snapshot().save(str(OUT / "area-en.png"))
    key(w, Qt.Key.Key_C, "", ctrl)
    settle(app)
    copied = QGuiApplication.clipboard().image()
    check("Ctrl+C copies only the area", (copied.width(), copied.height()) == (400, 300),
          f"{copied.width()} x {copied.height()}")
    check("... with what is on the page there (and not darker)",
          copied.pixelColor(100, 100) == full.pixelColor(400, 300),
          f"{copied.pixelColor(100, 100).name()} / {full.pixelColor(400, 300).name()}")
    key(w, Qt.Key.Key_S, "", ctrl)
    saved = w.state()["saved"]
    check("Ctrl+S saves only the area", len(saved) == 4 and QImage(saved[-1]).size() == copied.size(), str(saved))
    put_on_clipboard("just text")
    settle(app)
    w.crop_bar.copy.click()
    settle(app)
    copied = QGuiApplication.clipboard().image()
    check("the Copy button next to the area copies it", (copied.width(), copied.height()) == (400, 300),
          f"{copied.width()} x {copied.height()}")
    mouse(w, QEvent.Type.MouseMove, (500, 350), NONE, NONE)
    inside_cursor = w.state()["cursor"]
    mouse(w, QEvent.Type.MouseMove, (700, 500), NONE, NONE)
    corner_cursor = w.state()["cursor"]
    mouse(w, QEvent.Type.MouseMove, (1000, 800), NONE, NONE)
    check("the mouse shows what a drag will do: move, resize, or a new area",
          (inside_cursor, corner_cursor, w.state()["cursor"]) == ("SizeAllCursor", "SizeFDiagCursor", "CrossCursor"),
          f"{inside_cursor} {corner_cursor} {w.state()['cursor']}")
    drag(w, line((500, 350), (560, 390)))
    check("dragging inside moves the area", w.state()["crop"] == [360.0, 240.0, 400.0, 300.0], str(w.state()["crop"]))
    drag(w, line((760, 540), (800, 600)))
    check("a corner resizes it, the other corner stays", w.state()["crop"] == [360.0, 240.0, 440.0, 360.0],
          str(w.state()["crop"]))
    drag(w, line((360, 420), (330, 420)))
    check("a side resizes it too", w.state()["crop"] == [330.0, 240.0, 470.0, 360.0], str(w.state()["crop"]))
    drag(w, line((800, 420), (300, 420), 25))
    check("... but never smaller than a few points", w.crop is not None and w.crop.width() >= draw.CROP_MIN,
          str(w.state()["crop"]))
    drag(w, line((1500, 800), (1700, 1000)))
    state = w.state()
    check("a new area stops at the edge of the screen", state["crop"] == [1500.0, 800.0, 100.0, 100.0],
          str(state["crop"]))
    bar = state["crop_bar"]
    check("... and its bar goes above it when there is no room below",
          bar is not None and bar[1] + bar[3] <= 800 and bar[0] + bar[2] <= W, str(bar))
    drag(w, [(100, 850)])
    check("a click beside the area takes it away", w.state()["crop"] is None and w.state()["crop_bar"] is None,
          str(w.state()["crop"]))
    drag(w, line((300, 200), (700, 500)))
    mouse(w, QEvent.Type.MouseButtonPress, (500, 350), LEFT, LEFT)
    mouse(w, QEvent.Type.MouseMove, (650, 450), NONE, LEFT)
    key(w, Qt.Key.Key_Escape)
    mouse(w, QEvent.Type.MouseButtonRelease, (650, 450), LEFT, NONE)
    check("Esc while moving the area puts it back", w.state()["crop"] == [300.0, 200.0, 400.0, 300.0]
          and w.isVisible(), str(w.state()["crop"]))
    key(w, Qt.Key.Key_W, "w")
    check("the area stays on the white board", w.page.name == "white" and w.state()["crop"] == [300.0, 200.0, 400.0,
                                                                                                300.0])
    key(w, Qt.Key.Key_W, "w")
    key(w, Qt.Key.Key_2, "2")
    check("a colour picks the pen again, and the area stays",
          (w.tool, w.colour) == ("pen", "yellow") and w.state()["crop"] is not None, f"{w.tool} {w.colour}")
    drag(w, line((450, 300), (550, 380)))
    check("the pen draws as before, also in the area", items(w)[-1] == "pen", str(items(w)))
    check("... and the area's button is lit as long as there is an area", w.state()["lit"] == ["pen", "crop"],
          str(w.state()["lit"]))
    w.bar.tools["crop"].click()
    state = w.state()
    check("pressing it again turns it off: the area is gone, the pen stays", state["crop"] is None
          and state["crop_bar"] is None and w.tool == "pen" and state["lit"] == ["pen"], f"{state['crop']} {state['lit']}")
    key(w, Qt.Key.Key_H, "h")
    w.bar.tools["crop"].click()
    drag(w, line((300, 200), (700, 500)))
    state = w.state()
    w.bar.tools["crop"].click()
    check("also right after making an area: the tool from before is back", state["crop"] is not None
          and state["lit"] == ["crop"] and w.state()["crop"] is None and w.state()["lit"] == ["marker"],
          f"{state['crop']} {state['lit']} -> {w.state()['crop']} {w.state()['lit']}")
    key(w, Qt.Key.Key_S, "s")
    hint = w.state()["toast"]
    key(w, Qt.Key.Key_S, "s")
    check("the S key does the same, also when there is no area yet (and its hint goes)", w.tool == "marker"
          and hint != "" and w.state()["toast"] == "" and w.state()["lit"] == ["marker"], f"{w.tool} {hint!r}")
    key(w, Qt.Key.Key_S, "s")
    drag(w, line((300, 200), (700, 500)))
    w.crop_bar.clear.click()
    check("the x next to the area takes it away", w.state()["crop"] is None)
    key(w, Qt.Key.Key_P, "p")
    key(w, Qt.Key.Key_C, "", ctrl)
    settle(app)
    copied = QGuiApplication.clipboard().image()
    check("without an area Ctrl+C copies the whole page again", (copied.width(), copied.height()) == (W, H),
          f"{copied.width()} x {copied.height()}")
    key(w, Qt.Key.Key_S, "s")
    drag(w, line((300, 200), (700, 500)))

    # Esc and what is remembered
    finished = []
    w.finished.connect(lambda: finished.append(True))
    key(w, Qt.Key.Key_M, "m")
    drag(w, [(720, 380)])
    key(w, Qt.Key.Key_Escape)
    check("the first Esc only lets go of the chosen picture", not finished and w.state()["selected"] is None)
    key(w, Qt.Key.Key_Escape)
    check("the next Esc takes the area away", not finished and w.state()["crop"] is None)
    key(w, Qt.Key.Key_P, "p")
    key(w, Qt.Key.Key_3, "3")
    key(w, Qt.Key.Key_Escape)
    settle(app)
    check("the next Esc ends draw mode", finished == [True])
    prefs = host.settings.get("draw")
    check("the tool, colour and sizes are remembered", prefs.get("tool") == "pen" and prefs.get("colour") == "green"
          and prefs.get("line") == round(w.sizes["line"], 1), str(prefs))
    again = open_window(host, app)
    check("the next draw mode starts with them, and without the old drawing",
          (again.tool, again.colour) == ("pen", "green") and all(not v for v in again.state()["items"].values()),
          f"{again.tool} {again.colour}")
    again.finish()

    # typing a text, and the clipboard
    host = Host("en")
    w = open_window(host, app)
    drag(w, line((200, 300), (420, 360)))
    before = items(w)
    key(w, Qt.Key.Key_T, "t")
    drag(w, [(300, 820)])
    type_in(w, "see ")
    put_on_clipboard("these words")
    settle(app)
    key(w.editor, Qt.Key.Key_V, "", ctrl)
    check("Ctrl+V while typing pastes copied words into the text", w.writing is not None
          and w.writing.text == "see these words", w.writing.text if w.writing else "finished")
    taken: list[str] = []
    w.editor.copy = lambda: taken.append(w.editor.textCursor().selectedText())      # (not on the real clipboard)
    key(w.editor, Qt.Key.Key_A, "", ctrl)
    key(w.editor, Qt.Key.Key_C, "", ctrl)
    check("Ctrl+C with words chosen copies those words", taken == ["see these words"] and w.writing is not None, str(taken))
    w.editor.moveCursor(QTextCursor.MoveOperation.End)
    copies = len(host.copies)
    key(w.editor, Qt.Key.Key_C, "", ctrl)
    check("... with none chosen the whole page, and the text is finished", len(host.copies) == copies + 1
          and host.copies[-1].width() == W and items(w) == before + ["text"] and w.writing is None)
    drag(w, [(300, 760)])
    type_in(w, "and a picture")
    put_on_clipboard(image=picture)
    settle(app)
    key(w.editor, Qt.Key.Key_V, "", ctrl)
    check("Ctrl+V with a copied picture puts it on the page, not in the text", items(w) == before + ["text", "text", "picture"]
          and w.tool == "move" and w.writing is None, str(items(w)[len(before):]))
    for _ in range(3):
        key(w, Qt.Key.Key_Z, "", ctrl)
    check("... and Ctrl+Z takes them away one by one", items(w) == before, str(items(w)))
    put_on_clipboard("just text")
    settle(app)
    w.finish()

    # speed: many lines
    w = open_window(host, app)
    for n in range(300):
        y = 80 + n * 2.5
        drag(w, line((100, y), (1500, y + 10), 30))
    tries = []
    for _ in range(3):                                       # the quickest counts: a busy machine has slow moments
        started = time.perf_counter()
        w.rebuild()
        w.repaint()
        tries.append(time.perf_counter() - started)
    check("drawing 300 long lines again takes little time", min(tries) < 0.5,
          ", ".join(f"{took * 1000:.0f}" for took in tries) + " ms")
    key(w, Qt.Key.Key_E, "e")
    started = time.perf_counter()
    drag(w, line((800, 60), (820, 900), 40))
    erase = time.perf_counter() - started
    check("rubbing through 300 lines is quick", erase < 1.5 and len(items(w)) == 0, f"{erase * 1000:.0f} ms, "
          f"{len(items(w))} left")
    w.finish()

    # the mouse button: the normal mouse for other windows, on a clean screen; the bar stays
    host = Host("en")
    w = open_window(host, app)
    check("the tool bar is a little window of its own, over the drawing", w.bar.isWindow() and w.bar.isVisible())
    drag(w, line((200, 300), (420, 300)))
    drag(w, line((200, 500), (420, 500)))
    key(w, Qt.Key.Key_W, "w")
    drag(w, line((400, 400), (800, 420)))                    # the white board has a drawing too
    key(w, Qt.Key.Key_S, "s")
    drag(w, line((600, 200), (1000, 500)))                   # and there is an area
    w.bar.mouse.click()
    settle(app)
    state = w.state()
    check("the mouse button lets the drawing window go; the bar stays, and only the mouse button is lit",
          state["mouse"] and not w.isVisible() and state["ink"] and state["bar_shown"] and w.page.name == "screen"
          and state["lit"] == ["mouse"] and not w.bar.boards["white"].isChecked(),
          f"mouse {state['mouse']}, window {w.isVisible()}, bar {state['bar_shown']}, lit {state['lit']}")
    check("... everything drawn is gone, on the board too, and so is the area", state["crop"] is None
          and state["crop_bar"] is None and not any(state["items"].values()), f"{state['items']} {state['crop']}")
    check("the first time it says so, and how to draw again", w.ink.toast.isVisible() and "Ctrl+Alt+D" in
          w.ink.toast.text() and "cleared" in w.ink.toast.text(), w.ink.toast.text())
    ratio = w.ink.devicePixelRatioF()

    def alpha(x: float, y: float) -> int:
        return w.ink.picture().pixelColor(round(x * ratio), round(y * ratio)).alpha()

    def lines() -> tuple[bool, bool]:
        """Do the two lines show over the real screen?"""
        return alpha(300, 300) > 200, alpha(300, 500) > 200

    check("... nothing is left over the real screen", lines() == (False, False) and alpha(300, 300) == 0
          and w.bar.undo.isEnabled() and not w.bar.clear.isEnabled(), str(lines()))
    w.bar.undo.click()
    settle(app)
    check("undo brings the drawing back, over the real screen: see-through everywhere but its lines",
          items(w, "screen") == ["pen", "pen"] and lines() == (True, True) and alpha(300, 400) == 0
          and alpha(1200, 800) == 0 and w.mouse_mode, f"{items(w, 'screen')} {lines()}")
    look = w.pages["screen"].background.copy()            # how it looks: the screen, the drawing over it, the bar
    p = QPainter(look)
    p.drawPixmap(QPoint(0, 0), w.ink.grab())
    p.drawPixmap(w.bar.pos() - w.geometry().topLeft(), w.bar.grab())
    p.end()
    look.save(str(OUT / "mouse-mode.png"))
    w.bar.mouse.click()
    settle(app)
    check("the mouse button in mouse mode clears again, and mouse mode stays", items(w, "screen") == []
          and lines() == (False, False) and w.mouse_mode and w.state()["lit"] == ["mouse"], str(w.state()["lit"]))
    w.bar.undo.click()
    w.bar.undo.click()
    settle(app)
    check("... and undo goes on from there", items(w, "screen") == ["pen"] and lines() == (True, False),
          f"{items(w, 'screen')} {lines()}")
    w.bar.home.click()
    settle(app)
    check("the house button opens ET-Notes; mouse mode and the drawing stay", host.opened == 1 and w.mouse_mode
          and items(w, "screen") == ["pen"], f"{host.opened} {items(w, 'screen')}")
    w.bar.tools["marker"].click()
    state = w.state()
    check("a pen on the bar draws again: first the drawing and the bar step aside",
          state["returning"] and not state["ink"] and not state["bar_shown"] and not w.isVisible())
    settle(app, 0.4)
    state = w.state()
    check("... then the screen is pictured anew, as it is now, and the marker draws over it",
          host.grabs == 1 and not state["mouse"] and w.isVisible() and state["bar_shown"] and not state["ink"]
          and w.tool == "marker" and w.bar.tools["marker"].isChecked()
          and w.pages["screen"].background.pixelColor(5, 5) == QColor(NEW_SCREENS[0]),
          f"grabs {host.grabs}, mouse {state['mouse']}, tool {w.tool}")
    check("... with the drawing that was there, and no old area", items(w, "screen") == ["pen"]
          and items(w, "white") == [] and state["crop"] is None and state["crop_bar"] is None,
          f"{state['items']} {state['crop']}")
    drag(w, line((300, 700), (700, 720)))
    check("the marker draws on the new picture of the screen", items(w, "screen") == ["pen", "marker"],
          str(items(w, "screen")))
    key(w, Qt.Key.Key_S, "s")
    drag(w, line((600, 200), (1000, 500)))
    w.bar.home.click()
    settle(app)
    check("the house button from drawing keeps the drawing too, but not the area", w.mouse_mode and host.opened == 2
          and items(w, "screen") == ["pen", "marker"] and w.state()["crop"] is None and w.state()["lit"] == ["mouse"],
          f"{host.opened} {items(w, 'screen')} {w.state()['crop']}")
    w.bar.boards["white"].click()
    settle(app, 0.4)
    check("a board button in mouse mode draws again, on that board",
          w.page.name == "white" and not w.mouse_mode and host.grabs == 2 and items(w) == [],
          f"{w.page.name} {w.mouse_mode} {host.grabs}")
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("... where Ctrl+Z brings back what the mouse button cleared there", items(w) == ["pen"]
          and items(w, "screen") == ["pen", "marker"], str(w.state()["items"]))
    key(w, Qt.Key.Key_W, "w")
    w.bar.home.click()
    settle(app)
    put_on_clipboard("just text")
    settle(app)
    w.bar.copy.click()
    settle(app, 0.4)
    copied = QGuiApplication.clipboard().image()
    check("Copy in mouse mode pictures the screen as it is then, with the drawing on it",
          (copied.width(), copied.height()) == (W, H) and copied.pixelColor(5, 5) == QColor(NEW_SCREENS[2])
          and copied.pixelColor(300, 300) != QColor(NEW_SCREENS[2]) and not w.mouse_mode,
          f"{copied.width()} x {copied.height()}, {copied.pixelColor(5, 5).name()}")
    key(w, Qt.Key.Key_S, "s")
    drag(w, line((600, 200), (1000, 500)))
    w.bar.mouse.click()
    settle(app)
    check("the hint shows only the first time", not w.ink.toast.isVisible(), w.ink.toast.text())
    w.bar.tools["box"].click()                               # what brought a big old area back before 1.9.0
    settle(app, 0.4)
    check("the box button after the mouse button: a clean page, the box tool, and no old area on it",
          w.state()["crop"] is None and items(w, "screen") == [] and w.tool == "box" and w.state()["lit"] == ["box"]
          and w.isVisible(), f"{w.state()['crop']} {w.state()['lit']}")
    mouse(w, QEvent.Type.MouseButtonPress, (300, 300), LEFT, LEFT)
    mouse(w, QEvent.Type.MouseMove, (400, 380), NONE, LEFT)
    w.bar.mouse.click()                                      # with a line still being drawn
    mouse(w, QEvent.Type.MouseButtonRelease, (400, 380), LEFT, NONE)
    check("the mouse button while a line is being drawn changes nothing", items(w, "screen") == ["box"]
          and not w.mouse_mode and w.state()["lit"] == ["box"], f"{items(w, 'screen')} {w.state()['lit']}")
    w.bar.mouse.click()
    settle(app)
    w.set_tool("arrow")
    w.set_colour("blue")
    settle(app, 0.4)
    check("two choices while the screen is pictured anew: one picture, and both count",
          host.grabs == 5 and (w.tool, w.colour) == ("arrow", "blue") and not w.mouse_mode,
          f"grabs {host.grabs}, {w.tool} {w.colour}")
    w.bar.mouse.click()
    settle(app)
    finished = []
    w.finished.connect(lambda: finished.append(True))
    w.bar.close_button.click()
    check("the close button ends draw mode from mouse mode too: the drawing and the bar go",
          finished == [True] and not w.bar.isVisible() and not w.ink.isVisible())
    settle(app)


def type_in(w, text: str) -> None:
    """Types into the text being written, a key at a time."""
    for ch in text:
        qt_key = Qt.Key.Key_Return if ch == "\n" else Qt.Key(ord(ch.upper())) if ch.isascii() else Qt.Key.Key_unknown
        QApplication.sendEvent(w.editor, QKeyEvent(QEvent.Type.KeyPress, qt_key, Qt.KeyboardModifier.NoModifier,
                                                   "\r" if ch == "\n" else ch))


def moved_pixels(a: QImage, b: QImage, rect: QRect, leave_out: QRect = QRect()) -> int:
    """How many pixels inside rect are clearly different in the two pictures."""
    return sum(1 for y in range(rect.top() + 2, rect.bottom() - 2) for x in range(rect.left() + 2, rect.right() - 2)
               if not leave_out.contains(x, y)
               and abs(a.pixelColor(x, y).lightness() - b.pixelColor(x, y).lightness()) > 40)


def dot_width(w) -> float:
    """How wide the coloured dot at the mouse is (the red pen's cursor), in pixels; half-covered ones count half."""
    image = w.cursor().pixmap().toImage().convertToFormat(QImage.Format.Format_ARGB32)
    row = image.height() // 2
    red = QColor(draw.COLOURS["red"])
    return round(sum(max(0, colour.red() - max(colour.green(), colour.blue())) * colour.alpha()
                     for colour in (image.pixelColor(x, row) for x in range(image.width())))
                 / 255 / (red.red() - max(red.green(), red.blue())), 1)


def wheel_on(widget, turns: float) -> None:
    QApplication.sendEvent(widget, QWheelEvent(QPointF(5, 5), QPointF(widget.mapToGlobal(QPoint(5, 5))), QPoint(0, 0),
                                               QPoint(0, round(120 * turns)), NONE, Qt.KeyboardModifier.NoModifier,
                                               Qt.ScrollPhase.NoScrollPhase, False))


def check_texts(app: QApplication) -> None:
    """The mouse wheel's sizes, which show next to the mouse, and the text boxes."""
    ctrl = Qt.KeyboardModifier.ControlModifier
    host = Host("en")
    w = open_window(host, app)

    # the wheel: every turn changes the pen, and shows
    seen = [(w.sizes["line"], dot_width(w))]
    for turns in (1, 1, 1, 1, -1, -1, -1, -1, -1, -1):
        wheel(w, turns)
        seen.append((w.sizes["line"], dot_width(w)))
    check("each turn of the wheel makes the pen at least 1 thicker or thinner (4 to 8, down to 2)",
          [size for size, _ in seen] == [4, 5, 6, 7, 8, 7, 6, 5, 4, 3, 2], str([size for size, _ in seen]))
    check("... and the dot at the mouse is as big as the line, every time", all(abs(dot - size) <= 0.6 for size, dot in seen),
          str(seen))
    wheel(w, 1)
    tip = w.size_tip.geometry()
    check("the new size shows next to the mouse (not under it)", w.state()["size_tip"] == "3"
          and not tip.contains(QPoint(800, 450)) and abs(tip.center().x() - 800) < 120
          and abs(tip.center().y() - 450) < 120, f"{w.state()['size_tip']!r} {tip}")
    places = [QPoint(x, y) for x in (2, 800, W - 3) for y in (2, 450, H - 3)]
    inside = []
    for spot in places:
        w.change_size(1, spot)
        inside.append(QRect(0, 0, W, H).contains(w.size_tip.geometry()) and not w.size_tip.geometry().contains(spot))
    check("... also at every edge of the screen", all(inside), str(inside))
    settle(app, draw.SIZE_TIP_MS / 1000 + 0.3)
    check("... and goes away by itself", w.state()["size_tip"] == "")
    before = w.sizes["line"]
    wheel_on(w.bar, 1)                                       # (over its buttons: check_app, with the real mouse)
    check("the wheel works over the bar too", w.sizes["line"] > before and w.state()["size_tip"] != "",
          f"{before} {w.sizes['line']}")
    w.sizes["line"] = 4.0
    mouse(w, QEvent.Type.MouseButtonPress, (200, 300), LEFT, LEFT)
    mouse(w, QEvent.Type.MouseMove, (300, 300), NONE, LEFT)
    wheel(w, 3)
    mouse(w, QEvent.Type.MouseMove, (400, 300), NONE, LEFT)
    mouse(w, QEvent.Type.MouseButtonRelease, (400, 300), LEFT, NONE)
    check("turning the wheel while drawing changes that line at once", w.state()["widths"] == [7.0], str(w.state()["widths"]))
    drag(w, line((200, 400), (400, 400)))
    check("... and the next line has the new width too", w.state()["widths"] == [7.0, 7.0], str(w.state()["widths"]))
    key(w, Qt.Key.Key_Plus, "+")
    key(w, Qt.Key.Key_Minus, "-")
    key(w, Qt.Key.Key_Minus, "-")
    check("the + and - keys do the same", w.sizes["line"] == 6 and w.state()["size_tip"] == "6", str(w.sizes["line"]))
    key(w, Qt.Key.Key_H, "h")
    wheel(w, 1)
    check("the highlighter has its own size", w.sizes["marker"] == 29 and w.sizes["line"] == 6, str(w.sizes))
    key(w, Qt.Key.Key_P, "p")
    for _ in range(8):
        QApplication.sendEvent(w, QWheelEvent(QPointF(800, 450), QPointF(800, 450), QPoint(0, 0), QPoint(0, 15), NONE,
                                              Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    check("a touchpad's small steps add up to a turn", 7 <= w.sizes["line"] <= 7.4, f"{w.sizes['line']:.2f}")
    before = w.sizes["line"]
    QApplication.sendEvent(w, QWheelEvent(QPointF(800, 450), QPointF(800, 450), QPoint(0, 0), QPoint(0, 240), NONE,
                                          Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollMomentum, False))
    check("... and its rolling on after the fingers left does nothing", w.sizes["line"] == before)
    w.size_tip.hide()
    sizes = dict(w.sizes)
    for letter in "MS":
        key(w, Qt.Key(ord(letter)), letter.lower())
        wheel(w, 1)
    check("with the move tool and the area the wheel changes nothing", w.sizes == sizes
          and w.state()["size_tip"] == "" and w.laser_hue == 0)
    key(w, Qt.Key.Key_P, "p")
    w.rec_kind, w.rec_count = "video", 3
    wheel(w, 1)
    check("while recording the size changes, but nothing shows (it would be in the recording)",
          w.sizes["line"] > sizes["line"] and w.state()["size_tip"] == "")
    w.rec_kind, w.rec_count = "", 0
    tips = {name: button.toolTip() for name, button in w.bar.tools.items()}
    check("the pens' tips say that the wheel changes the size", all("bigger" in tips[name] for name in
          ("pen", "marker", "arrow", "box", "circle", "text", "eraser")) and "bigger" not in tips["laser"], tips["pen"])
    size = w.sizes["line"]
    w.clear()
    w.finish()
    w = open_window(host, app)
    check("the size is remembered for the next time", abs(w.sizes["line"] - size) < 0.06, f"{size} {w.sizes['line']}")

    # a text box: click, type, finish
    key(w, Qt.Key.Key_T, "t")
    state = w.state()
    check("T picks the text tool, with a hint and a text cursor", w.tool == "text" and "type" in state["toast"]
          and state["cursor"] == "IBeamCursor" and w.bar.tools["text"].isChecked(), f"{state['toast']!r} {state['cursor']}")
    drag(w, [(300, 300)])
    check("a click opens a place to type, right there, and it has the keys", w.state()["writing"] is not None
          and w.writing.rect.contains(QPointF(302, 300)) and w.focusWidget() is w.editor and items(w) == [],
          str(w.state()["writing"]))
    key(w.editor, Qt.Key.Key_Escape)
    check("Esc with nothing typed leaves nothing behind, and draw mode stays", items(w) == [] and w.writing is None
          and w.isVisible() and not w.page.undo)
    drag(w, [(300, 300)])
    type_in(w, "Pick 4 W")
    check("letters and digits are typed, they don't pick tools, colours or boards", w.writing.text == "Pick 4 W"
          and (w.tool, w.colour, w.page.name) == ("text", "red", "screen"), f"{w.writing.text!r} {w.tool} {w.colour}")
    height, size = w.writing.rect.height(), w.writing.size
    wheel_on(w.editor.viewport(), 2)
    check("the wheel makes the text being typed bigger", w.writing.size > size + 1 and w.writing.rect.height() > height,
          f"{size} -> {w.writing.size}")
    w.bar.colours["blue"].click()
    check("a colour of the bar colours it", w.state()["writing"]["colour"] == draw.COLOURS["blue"] and w.tool == "text")
    height = w.writing.rect.height()
    type_in(w, "\nsecond line")
    check("Enter starts a new line", w.writing.text == "Pick 4 W\nsecond line" and w.writing.rect.height() > height * 1.5)
    w.editor.setCursorWidth(0)                               # (without the blinking line, to compare)
    settle(app)
    typing, rect = w.grab().toImage(), w.writing.rect.toRect()
    typing.save(str(OUT / "typing.png"))
    drag(w, [(1200, 700)])
    settle(app)
    done = w.grab().toImage()
    moved = moved_pixels(typing, done, rect)
    check("a click beside it finishes the text (and starts no other)", items(w) == ["text"] and w.writing is None)
    check("... which looks exactly as it did while typing", moved == 0, f"{moved} pixels differ")
    w.editor.setCursorWidth(2)
    w.snapshot().save(str(OUT / "text.png"))
    blue = sum(1 for y in range(rect.top(), rect.bottom()) for x in range(rect.left(), rect.right())
               if done.pixelColor(x, y).blue() > 200 and done.pixelColor(x, y).red() < 90)
    white = sum(1 for y in range(rect.top(), rect.bottom()) for x in range(rect.left(), rect.right())
                if done.pixelColor(x, y).lightness() > 240)
    check("its letters are blue with a light edge, readable on the dark screen", blue > 300 and white > 300,
          f"blue {blue} light {white}")

    # changing, moving, resizing, undo
    first = w.state()["texts"][0]
    drag(w, [(first[1][0] + 12, first[1][1] + 18)])
    check("a click on a text changes it again", w.writing is not None and w.writing.text == first[0] and items(w) == [])
    key(w.editor, Qt.Key.Key_A, "", ctrl)
    type_in(w, "New words")
    key(w.editor, Qt.Key.Key_Return, "\r", ctrl)
    check("Ctrl+Enter finishes it too", [t[0] for t in w.state()["texts"]] == ["New words"], str(w.state()["texts"]))
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("Ctrl+Z brings the old words back", [t[0] for t in w.state()["texts"]] == [first[0]]
          and w.state()["texts"][0][1] == first[1])
    key(w, Qt.Key.Key_Y, "", ctrl)
    check("... and Ctrl+Y the new ones", [t[0] for t in w.state()["texts"]] == ["New words"])
    steps = len(w.page.undo)
    x, y, width, height = w.state()["texts"][0][1]
    drag(w, [(x + 20, y + 20)])
    key(w.editor, Qt.Key.Key_Escape)
    check("opening a text and leaving it as it was is no step for Ctrl+Z", len(w.page.undo) == steps
          and items(w) == ["text"])
    drag(w, line((x + 20, y + 20), (x + 170, y + 120)))
    check("dragging a text with the text tool moves it", w.state()["texts"][0][1] == [x + 150, y + 100, width, height]
          and w.writing is None, str(w.state()["texts"][0][1]))
    key(w, Qt.Key.Key_M, "m")
    x, y = x + 150, y + 100
    drag(w, line((x + 20, y + 20), (x + 40, y + 60)))
    x, y = x + 20, y + 40
    check("the move tool moves it too", w.state()["texts"][0][1][:2] == [x, y] and w.state()["selected"] is not None)
    small = w.state()["texts"][0]
    drag(w, line((x + width, y + height), (x + width * 2, y + height * 2)))
    big = w.state()["texts"][0]
    check("... and a corner makes its letters bigger, while the other corner stays", big[3] > small[3] * 1.7
          and big[1][:2] == [x, y] and big[1][2] > width * 1.7, f"{small[1]} {small[3]} -> {big[1]} {big[3]}")
    key(w, Qt.Key.Key_Delete)
    check("Delete removes the chosen text", items(w) == [])
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("... and Ctrl+Z brings it back as it was", w.state()["texts"] == [big])
    centre = QPointF(big[1][0] + big[1][2] / 2, big[1][1] + big[1][3] / 2)
    QApplication.sendEvent(w, QMouseEvent(QEvent.Type.MouseButtonDblClick, centre, centre, LEFT, LEFT,
                                          Qt.KeyboardModifier.NoModifier))
    check("a double-click with the move tool changes a text", w.writing is not None and w.tool == "text")
    key(w.editor, Qt.Key.Key_A, "", ctrl)
    key(w.editor, Qt.Key.Key_Delete)
    w.finish_text()
    check("a text with all its words taken out goes away", items(w) == [])
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("... until Ctrl+Z", w.state()["texts"] == [big])
    key(w, Qt.Key.Key_E, "e")
    drag(w, line((big[1][0] - 60, centre.y()), (big[1][0] + 40, centre.y())))
    check("the eraser rubs a text out", items(w) == [])
    key(w, Qt.Key.Key_T, "t")

    # width, the edges of the screen, other tools while typing
    drag(w, line((300, 500), (520, 560)))
    type_in(w, "a long text that goes on for quite some time in its box")
    rect = w.writing.rect
    check("dragging makes a box: the text gets lines of that width", rect.x() == 300 and abs(rect.width() - 220) <= 1
          and rect.height() > w.writing.size * 3, str(rect))
    key(w, Qt.Key.Key_P, "p")                                # (a tool of the bar, as if its button was clicked)
    check("another tool finishes the text first", w.tool == "pen" and items(w) == ["text"])
    key(w, Qt.Key.Key_T, "t")
    drag(w, [(W - 20, H - 6)])
    type_in(w, "next to the corner of the screen")
    check("next to the edge of the screen a text stays on it", QRectF(0, 0, W, H).contains(w.writing.rect), str(w.writing.rect))
    mouse(w, QEvent.Type.MouseButtonPress, (350, 520), RIGHT, RIGHT)
    mouse(w, QEvent.Type.MouseButtonRelease, (350, 520), RIGHT, NONE)
    check("a right click while typing only finishes it: nothing is rubbed out", items(w) == ["text", "text"])
    drag(w, [(700, 200)])
    drag(w, [(900, 250)])
    check("a click elsewhere with nothing typed yet moves the place to type there", w.writing is not None
          and w.writing.rect.contains(QPointF(902, 250)) and items(w) == ["text", "text"])
    type_in(w, "saved")
    key(w.editor, Qt.Key.Key_S, "", ctrl)
    check("Ctrl+S while typing saves the picture with the text in it", len(w.state()["saved"]) == 1
          and items(w)[-1] == "text" and w.writing is None)
    picture = QImage(w.state()["saved"][0]) if w.state()["saved"] else QImage()
    x, y, width, height = w.state()["texts"][-1][1]
    check("... really", any(picture.pixelColor(int(x) + i, int(y) + j).blue() > 200 and
                            picture.pixelColor(int(x) + i, int(y) + j).red() < 90
                            for i in range(int(width)) for j in range(int(height))))

    # keys while the mouse button is down, a text under a picture, Shift+Enter
    old, before = w.state()["texts"][-1][1], items(w)
    mouse(w, QEvent.Type.MouseButtonPress, (old[0] + 10, old[1] + 10), LEFT, LEFT)
    key(w, Qt.Key.Key_W, "w")
    mouse(w, QEvent.Type.MouseButtonRelease, (old[0] + 10, old[1] + 10), LEFT, NONE)
    board = (w.page.name, w.writing, items(w))
    key(w, Qt.Key.Key_W, "w")
    mouse(w, QEvent.Type.MouseButtonPress, (1000, 600), LEFT, LEFT)
    mouse(w, QEvent.Type.MouseMove, (1100, 650), NONE, LEFT)
    key(w, Qt.Key.Key_P, "p")
    mouse(w, QEvent.Type.MouseMove, (1150, 660), NONE, LEFT)
    mouse(w, QEvent.Type.MouseButtonRelease, (1150, 660), LEFT, NONE)
    check("another board or tool picked with the mouse button down on a text: nothing goes wrong",
          board == ("white", None, []) and w.tool == "pen" and w.writing is None and items(w) == before
          and w.state()["texts"][-1][1] == old, f"{board} {w.tool} {items(w)}")
    cover = QImage(200, 120, QImage.Format.Format_RGB32)
    cover.fill(QColor("#88aadd"))
    w.add_pictures([cover])
    w.page.items[-1].rect.moveTo(old[0] - 20, old[1] - 20)
    w.rebuild()
    key(w, Qt.Key.Key_T, "t")
    drag(w, [(old[0] + 10, old[1] + 10)])
    check("on a pasted picture a new text starts, also where an old one is under it", w.writing is not None
          and w.writing.text == "" and items(w) == before + ["picture"], str(w.state()["writing"]))
    type_in(w, "one")
    key(w.editor, Qt.Key.Key_Return, "\r", Qt.KeyboardModifier.ShiftModifier)
    type_in(w, "two")
    check("Shift+Enter starts a new line too", w.writing.text == "one\ntwo" and w.editor.document().blockCount() == 2)
    key(w.editor, Qt.Key.Key_Escape)
    for _ in range(3):                                        # the text, the picture's place, the picture
        if items(w) != before:
            key(w, Qt.Key.Key_Z, "", ctrl)
    check("... and Ctrl+Z takes both away", items(w) == before, str(items(w)))

    # the boards, and the real desktop
    drag(w, [(900, 600)])
    type_in(w, "on the desktop")
    w.bar.home.click()
    x, y, width, height = w.state()["texts"][-1][1]
    ink = w.ink.picture()
    check("the house button keeps the text over the real desktop", w.mouse_mode and w.state()["texts"][-1][0] ==
          "on the desktop" and any(ink.pixelColor(int(x) + i, int(y) + j).alpha() > 200 and
                                   ink.pixelColor(int(x) + i, int(y) + j).blue() > 200
                                   for i in range(int(width)) for j in range(int(height))))
    w.bar.mouse.click()
    gone = items(w, "screen")
    w.bar.undo.click()
    check("... the mouse button clears it, and undo brings it back", gone == [] and w.state()["texts"][-1][0] ==
          "on the desktop" and w.mouse_mode, str(gone))
    w.size_tip.hide()
    before = dict(w.sizes)
    wheel_on(w.bar, 1)
    check("the wheel over the bar works in mouse mode too", w.sizes["text"] > before["text"]
          and w.state()["size_tip"] != "")
    w.bar.tools["text"].click()
    settle(app, 0.4)
    check("the text button there draws again, ready for a text", not w.mouse_mode and w.tool == "text"
          and w.state()["size_tip"] == "")
    drag(w, [(500, 120)])
    type_in(w, "one")
    w.bar.boards["white"].click()
    check("a board finishes the text on the screen, and has its own", w.page.name == "white" and items(w) == []
          and items(w, "screen")[-1] == "text" and w.writing is None)
    drag(w, [(500, 120)])
    type_in(w, "two")
    w.bar.undo.setEnabled(True)
    w.bar.undo.click()
    check("the undo button takes away the text being typed", items(w) == [] and w.writing is None)
    drag(w, [(500, 120)])
    type_in(w, "three")
    w.finish()
    check("closing draw mode while typing works", not w.isVisible())
    settle(app)

    # the typing language: a sign at the text shows it, and changes it
    host = Host("en")
    w = open_window(host, app)
    check("without a text being typed there is no sign for the language", w.state()["language"] is None)
    key(w, Qt.Key.Key_T, "t")
    drag(w, [(300, 300)])
    sign, frame = w.state()["language"], w.writing.rect
    check("the typing language shows at the text: a small sign over its left end", sign is not None and sign[0] == "English"
          and sign[1][0] == frame.left() and 0 < frame.top() - (sign[1][1] + sign[1][3]) < 12, f"{sign} {frame}")
    type_in(w, "Hello ")
    QGuiApplication.inputMethod().localeChanged.emit()       # (nothing changed)
    host.next_typing_language()                              # what Alt+Shift or Win+Space do ...
    QGuiApplication.inputMethod().localeChanged.emit()       # ... and what Qt says then
    check("changing the language with the keyboard changes the sign at once", w.state()["language"][0] == "ئۇيغۇرچە",
          str(w.state()["language"]))
    QTest.mouseClick(w.language, LEFT)                       # (as a real click: Qt may give the keys to something else)
    check("a click on it changes the language, and the keys stay with the text", w.state()["language"][0] == "English"
          and w.focusWidget() is w.editor and w.writing is not None and w.writing.text == "Hello ",
          f"{w.state()['language']} {w.state()['writing']} keys: {type(w.focusWidget()).__name__}")
    key(w.editor, Qt.Key.Key_Space, " ", ctrl)
    check("... so does Ctrl+Space (and types no space)", w.state()["language"][0] == "ئۇيغۇرچە"
          and w.writing.text == "Hello ", f"{w.state()['language']} {w.writing.text!r}")
    check("... the sign says so when the mouse is on it", "Ctrl+Space" in w.language.toolTip(), w.language.toolTip())
    w.snapshot().save(str(OUT / "language.png"))
    for kind, held in ((QEvent.Type.MouseButtonPress, RIGHT), (QEvent.Type.MouseButtonRelease, NONE)):
        spot = QPointF(w.language.rect().center())
        QApplication.sendEvent(w.language, QMouseEvent(kind, spot, QPointF(w.language.mapToGlobal(spot.toPoint())), RIGHT,
                                                       held, Qt.KeyboardModifier.NoModifier))
    check("a right click on it changes nothing", w.writing is not None and w.state()["language"][0] == "ئۇيغۇرچە"
          and not w.erasing)
    key(w.editor, Qt.Key.Key_Escape)
    check("it goes when the text is finished", w.state()["language"] is None and items(w) == ["text"])
    drag(w, [(900, 500)])
    type_in(w, "بۇ يەر")
    sign, frame = w.state()["language"], w.writing.rect
    check("over a Uyghur text it is at the right end", abs(sign[1][0] + sign[1][2] - frame.right()) <= 1, f"{sign} {frame}")
    key(w.editor, Qt.Key.Key_Escape)
    signs = []
    for spot in ((W // 2, 5), (W // 2, 75), (5, 5), (W - 5, H - 5), (5, H // 2)):
        drag(w, [spot])
        type_in(w, "x")
        sign = QRect(*(round(v) for v in w.state()["language"][1]))
        signs.append(QRect(0, 0, W, H).contains(sign) and not sign.intersects(w.writing.rect.toRect().adjusted(1, 1, -1, -1))
                     and not sign.intersects(w.bar.geometry()))
        key(w.editor, Qt.Key.Key_Escape)
    check("it is never off the screen, over the text or under the bar", all(signs), str(signs))
    drag(w, [(300, 600)])
    w.rec_kind, w.rec_count = "video", 3
    w.language.refresh()
    hidden = w.state()["language"]
    w.rec_kind, w.rec_count = "", 0
    w.language.refresh()
    check("while recording it isn't there (it would be in the recording)", hidden is None
          and w.state()["language"] is not None, str(hidden))
    host.languages = ["English"]
    w.language.refresh()
    check("with one keyboard language only there is no sign", w.state()["language"] is None)
    w.finish()

    # Uyghur: from the right, in its own font; the shortcuts with a Uyghur keyboard
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    host = Host("ug")
    app.setFont(host.fonts.ui("ug"))
    w = open_window(host, app)
    key(w, Qt.Key.Key_T, "t")
    drag(w, [(800, 300)])
    type_in(w, "بۇ يەرنى چېكىڭ")
    rect = w.writing.rect
    check("Uyghur is written to the left of the click", abs(rect.right() - 806) <= 1 and rect.width() > 100, str(rect))
    if host.fonts.uyghur:
        check("... in a Uyghur font", w.text_font(w.writing.text, 28).family() == host.fonts.uyghur
              and w.text_font("abc", 28).family() != host.fonts.uyghur, w.text_font(w.writing.text, 28).family())
    if draw.IS_WINDOWS:                                       # the A key of a Uyghur keyboard types ھ
        QApplication.sendEvent(w.editor, QKeyEvent(QEvent.Type.KeyPress, 0x6BE, ctrl, 0, 0x41, 0, ""))
        check("Ctrl+A works with a Uyghur keyboard", w.editor.textCursor().selectedText() == w.writing.text)
        w.editor.moveCursor(QTextCursor.MoveOperation.End)
    type_in(w, "\nET-Notes 😀 دېگەن 2 app بار")
    w.editor.setCursorWidth(0)
    settle(app)
    typing, rect = w.grab().toImage(), w.writing.rect.toRect()
    caret = w.editor.cursorRect().translated(w.editor.geometry().topLeft()).adjusted(-7, -4, 7, 4)   # (it has an arrow)
    typing.save(str(OUT / "text-ug.png"))
    if host.fonts.uyghur:
        look, families = QTextCursor(w.writing.doc), {}
        for word in ("چېكىڭ", "ET-Notes", "دېگەن", "app", "بار"):
            look.setPosition(len(w.writing.text[:w.writing.text.index(word) + 2].encode("utf-16-le")) // 2)
            families[word] = look.charFormat().fontFamilies() or [w.writing.doc.defaultFont().family()]
        plain = w.text_font("", 28).family()
        check("English words in a Uyghur text keep the normal font", list(families.values()) ==
              [[f] for f in (host.fonts.uyghur, plain, host.fonts.uyghur, plain, host.fonts.uyghur)], str(families))
    key(w.editor, Qt.Key.Key_Escape)
    check("Esc finishes it", items(w) == ["text"] and w.isVisible())
    settle(app)
    moved = moved_pixels(typing, w.grab().toImage(), rect, caret)
    check("... and it looks exactly as it did while typing", moved == 0, f"{moved} pixels differ")
    w.finish()
    app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)

    # small screens: the whole bar still fits, also while recording
    fits = []
    for width, height in ((2560, 1080), (1366, 768), (1097, 617), (960, 540)):
        shot = QImage(width, height, QImage.Format.Format_RGB32)
        shot.fill(QColor("#335577"))
        w = draw.DrawWindow(None, shot, Host("en"), QRect(0, 0, width, height))
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        w.open()
        w.rec_kind = "video"
        w.bar.show_recording("video", "00:00")
        settle(app)
        fits.append((width, w.bar.width()))
        w.rec_kind = ""
        w.finish()
    check("the bar fits on small screens too", all(bar <= width for width, bar in fits), str(fits))


def hold(app: QApplication, button, seconds: float, to: QPoint | None = None, which=LEFT) -> None:
    """Holds the mouse button down on a button of the bar, slides to a place (desktop points), and lets go there."""
    spot = QPointF(button.rect().center())

    def send(kind, pressed, held) -> None:
        QApplication.sendEvent(button, QMouseEvent(kind, spot, QPointF(button.mapToGlobal(spot.toPoint())), pressed, held,
                                                   Qt.KeyboardModifier.NoModifier))

    send(QEvent.Type.MouseButtonPress, which, which)
    settle(app, seconds)
    if to is not None:
        spot = QPointF(button.mapFromGlobal(to))
        send(QEvent.Type.MouseMove, NONE, which)
    send(QEvent.Type.MouseButtonRelease, which, NONE)
    settle(app)


def wheel_bar(w, button, turns: float, phase=Qt.ScrollPhase.NoScrollPhase) -> None:
    """The wheel over a button of the bar (Windows' wheel goes from the button to the bar; a made-up one doesn't)."""
    spot = QPointF(button.geometry().center())
    QApplication.sendEvent(w.bar, QWheelEvent(spot, QPointF(w.bar.mapToGlobal(spot.toPoint())), QPoint(0, 0),
                                              QPoint(0, round(120 * turns)), NONE, Qt.KeyboardModifier.NoModifier, phase,
                                              False))


def pixel_beside(picture: QPixmap, right: float) -> QColor:
    """The colour of the pixel so many points to the right of a picture's middle."""
    image, ratio = picture.toImage(), picture.devicePixelRatio()
    return image.pixelColor(round(image.width() / 2 + right * ratio), image.height() // 2)


def hue_near(colour: QColor, hue: float) -> bool:
    away = abs(colour.hslHueF() * 360 - hue) % 360
    return colour.hslSaturationF() > 0.3 and min(away, 360 - away) <= 14


def check_moving(app: QApplication) -> None:
    """The move tool with everything that is drawn: lines, the highlighter, arrows, boxes and circles."""
    host = Host("en")
    w = open_window(host, app)
    ctrl, shift = Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier
    shapes: dict[str, draw.Stroke] = {}
    clean = w.picture()

    def draw_one(name: str, letter: str, points, width: float = 4.0) -> None:
        key(w, Qt.Key(ord(letter)), letter.lower())
        w.sizes["marker" if letter == "H" else "line"] = width
        drag(w, points)
        shapes[name] = w.page.items[-1]

    def rect(name: str) -> list[float]:
        r = shapes[name].rect
        return [round(v, 2) for v in (r.x(), r.y(), r.width(), r.height())]

    def hover(x: float, y: float):
        """What the move tool would take there, and the mouse pointer."""
        mouse(w, QEvent.Type.MouseMove, (x, y), NONE, NONE)
        return w.hovered, w.state()["cursor"]

    def line_at(x: int, y: int) -> bool:
        return w.picture().pixelColor(x, y) == shapes["thick"].colour

    def bare(x: int, y: int) -> bool:
        return w.picture().pixelColor(x, y) == clean.pixelColor(x, y)

    # the thick line that couldn't be moved (the user's own way of trying it, 2026-12-28)
    draw_one("thick", "P", line((200, 300), (900, 270), 30), 36)
    draw_one("thin", "P", [(300 + 5 * i, 450 + 30 * ((i // 10) % 2)) for i in range(61)])
    draw_one("marker", "H", line((200, 600), (560, 600)), 30)
    draw_one("arrow", "A", line((1000, 300), (1200, 200)), 8)
    draw_one("box", "R", line((1000, 400), (1300, 560)))
    w.set_box("rbox")
    drag(w, line((700, 620), (900, 800)))
    shapes["rbox"] = w.page.items[-1]
    draw_one("circle", "C", line((1100, 640), (1400, 840)))
    everything = {name: rect(name) for name in shapes}
    key(w, Qt.Key.Key_M, "m")
    tip = w.bar.tools["move"].toolTip()
    check("the move button's tip says that it moves lines and shapes too", "lines" in tip and "shapes" in tip, tip)
    found, pointer = hover(560, 285)
    check("the mouse over a line becomes a hand, and the line gets a frame", found is shapes["thick"]
          and pointer == "OpenHandCursor", f"{found and found.kind} {pointer}")
    mouse(w, QEvent.Type.MouseButtonPress, (560, 285), LEFT, LEFT)
    for point in line((560, 285), (440, 245)):
        mouse(w, QEvent.Type.MouseMove, point, NONE, LEFT)
    held = w.state()["cursor"]
    mouse(w, QEvent.Type.MouseButtonRelease, (440, 245), LEFT, NONE)
    x, y, width, height = everything["thick"]
    check("dragging a line moves it with the mouse, as it is", rect("thick") == [x - 120, y - 40, width, height]
          and line_at(85, 260) and line_at(440, 250) and bare(895, 271) and held == "ClosedHandCursor",
          f"{everything['thick']} -> {rect('thick')} {held}")
    check("... and leaves everything else where it was", all(rect(name) == everything[name] for name in shapes
                                                             if name != "thick"))
    check("... it is chosen then, with a frame", w.selected is shapes["thick"] and w.state()["selected"] == [
        round(v, 1) for v in rect("thick")], str(w.state()["selected"]))
    w.snapshot().save(str(OUT / "moved-line.png"))
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("Ctrl+Z puts it back exactly", rect("thick") == everything["thick"] and line_at(895, 271) and bare(85, 260))
    key(w, Qt.Key.Key_Y, "", ctrl)
    check("... and Ctrl+Y moves it again", rect("thick") == [x - 120, y - 40, width, height])
    key(w, Qt.Key.Key_Z, "", ctrl)

    # every kind, each taken at its line
    grabs = {"thin": (320, 450), "marker": (380, 603), "arrow": (1080, 260), "box": (1150, 400), "rbox": (700, 700),
             "circle": (1250, 640)}
    wrong = []
    for name, (gx, gy) in grabs.items():
        steps = len(w.page.undo)
        drag(w, line((gx, gy), (gx + 37, gy - 22)))
        x, y, width, height = everything[name]
        if rect(name) != [round(x + 37, 2), round(y - 22, 2), width, height] or len(w.page.undo) != steps + 1:
            wrong.append(f"{name}: {everything[name]} -> {rect(name)}")
        key(w, Qt.Key.Key_Z, "", ctrl)
        if any(rect(other) != everything[other] for other in shapes):
            wrong.append(f"{name}: not back after Ctrl+Z")
    check("pen, highlighter, arrow, box, round box and circle all move, one step for Ctrl+Z each", not wrong,
          "; ".join(wrong) or ", ".join(grabs))

    # what is taken where
    w.selected = None
    check("a thin line is taken from close beside it too, but not from further away",
          hover(322, 443)[0] is shapes["thin"] and hover(322, 430) == (None, "ArrowCursor"))
    check("an empty box or circle also moves from inside; beside everything there is nothing to take",
          hover(1200, 480)[0] is shapes["box"] and hover(800, 700)[0] is shapes["rbox"]
          and hover(1250, 740)[0] is shapes["circle"] and hover(60, 860) == (None, "ArrowCursor"))
    draw_one("small", "R", line((1050, 440), (1150, 520)))
    draw_one("inside", "P", line((1080, 480), (1120, 480)))
    key(w, Qt.Key.Key_M, "m")
    check("of a box in a box the inner one is taken, and of a line in it the line", hover(1070, 460)[0] is shapes["small"]
          and hover(1100, 480)[0] is shapes["inside"] and hover(1250, 480)[0] is shapes["box"])
    drag(w, [(1150, 400)])
    check("... also when the outer one was just moved", w.selected is shapes["box"] and hover(1070, 460)[0] is
          shapes["small"] and hover(1250, 480)[0] is shapes["box"])
    for _ in range(2):
        key(w, Qt.Key.Key_Z, "", ctrl)
    drag(w, [(60, 860)])
    drag(w, [(320, 450)])
    lies = shapes["thin"].rect.center()                      # in its frame, between its two levels
    check("what is chosen can be dragged anywhere in its frame", w.selected is shapes["thin"]
          and not shapes["thin"].touches(QPointF(330, 465), 8) and hover(330, 465)[0] is shapes["thin"], str(lies))
    drag(w, [(60, 860)])
    check("a click beside everything lets it go", w.selected is None and w.drag is None)

    # pictures and texts on top of lines, and under them
    green = QImage(300, 200, QImage.Format.Format_RGB32)
    green.fill(QColor("#2d7d46"))
    w.add_pictures([green], QPointF(300, 480))                 # covers a part of the thin line
    drag(w, [(60, 860)])
    check("a picture on top of a line is taken there, not the line under it", hover(325, 450)[0] is w.page.items[-1]
          and hover(500, 450)[0] is shapes["thin"])
    draw_one("over", "P", line((200, 520), (400, 520)))
    key(w, Qt.Key.Key_M, "m")
    check("... but a line on top of the picture is", hover(300, 520)[0] is shapes["over"]
          and hover(300, 526)[0] is shapes["over"] and hover(300, 560)[0] is w.page.items[-2])
    for _ in range(2):
        key(w, Qt.Key.Key_Z, "", ctrl)
    key(w, Qt.Key.Key_T, "t")
    w.write_at(QPointF(250, 720))
    w.editor.insertPlainText("Words")
    w.finish_text()
    words = w.page.items[-1]
    middle = words.rect.center()
    draw_one("strike", "P", line((middle.x() - 60, middle.y()), (middle.x() + 60, middle.y())))
    key(w, Qt.Key.Key_M, "m")
    QApplication.sendEvent(w, QMouseEvent(QEvent.Type.MouseButtonDblClick, middle, middle, LEFT, LEFT,
                                          Qt.KeyboardModifier.NoModifier))
    mouse(w, QEvent.Type.MouseButtonRelease, (middle.x(), middle.y()), LEFT, NONE)
    check("a double-click on a line over a text takes the line", w.writing is None and w.selected is shapes["strike"])
    key(w, Qt.Key.Key_T, "t")
    drag(w, [(middle.x(), middle.y())])
    check("the text tool still changes a text that a line goes over", w.writing is words)
    w.finish_text()
    for _ in range(2):
        key(w, Qt.Key.Key_Z, "", ctrl)

    # bigger and smaller
    def corner(name: str, number: int) -> tuple[float, float]:
        spot = shapes[name].handles()[number]
        return spot.x(), spot.y()

    def shape(name: str) -> list[float]:
        r = shapes[name].path.boundingRect()
        return [round(v, 1) for v in (r.left(), r.top(), r.right(), r.bottom())]

    def pull(name: str, number: int, by: tuple[float, float], mods=Qt.KeyboardModifier.NoModifier) -> list[float]:
        """Chooses it, drags one of its handles, and says where the shape is then; Ctrl+Z puts it back."""
        w.selected = shapes[name]
        spot = corner(name, number)
        drag(w, line(spot, (spot[0] + by[0], spot[1] + by[1])), mods=mods)
        after = shape(name)
        w.grab()
        key(w, Qt.Key.Key_Z, "", ctrl)
        return after

    key(w, Qt.Key.Key_M, "m")
    check("a corner makes a box wider and higher as you like; the other corner stays",
          pull("box", 2, (60, -40)) == [1000, 400, 1360, 520] and pull("box", 0, (-50, 30)) == [950, 430, 1300, 560]
          and pull("rbox", 1, (30, -20)) == [700, 600, 930, 800], f"{shape('box')} {pull('box', 2, (60, -40))}")
    check("... a circle too, and also past its other side", pull("circle", 3, (-100, 20)) == [1000, 640, 1400, 860]
          and pull("circle", 2, (-400, 0)) == [1000, 640, 1100, 840], str(pull("circle", 2, (-400, 0))))
    left, top, right, bottom = pull("box", 2, (60, 0), shift)
    round_ = pull("circle", 2, (0, 50), shift)
    check("Shift makes a box square and a circle round", (left, top) == (1000, 400) and right - left == bottom - top == 360
          and round_[2] - round_[0] == round_[3] - round_[1], f"{right - left} x {bottom - top}, {round_}")
    before = shape("thin")
    after = pull("thin", 2, (300, 30))
    check("a pen line keeps its shape", after[:2] == before[:2] and after[2] > before[2] + 200 and abs(
        (after[2] - after[0]) / (after[3] - after[1]) - (before[2] - before[0]) / (before[3] - before[1])) < 0.2,
          f"{before} -> {after}")
    flat = pull("marker", 2, (5, 60))
    check("... and a flat one doesn't jump when the mouse goes down", abs(flat[2] - 560) < 15, f"{shape('marker')} -> {flat}")
    check("it can't get so small that it is lost", pull("thin", 2, (-900, -200))[2] - before[0] > 8
          and pull("box", 2, (-300, -160))[2:] != [1000, 400])
    w.selected = shapes["arrow"]
    ends = [(round(p.x()), round(p.y())) for p in shapes["arrow"].handles()]
    pointer = hover(*ends[1])[1]
    check("an arrow has a handle at each end", ends == [(1000, 300), (1200, 200)] and pointer == "CrossCursor",
          f"{ends} {pointer}")
    drag(w, line(ends[1], (1240, 330)))
    drag(w, line(ends[0], (980, 330)))
    points = [(p.x(), p.y()) for p in shapes["arrow"].points]
    check("... each end moves alone, and the head stays at the front", points == [(980, 330), (1240, 330)]
          and shapes["arrow"].head.containsPoint(QPointF(1230, 330), Qt.FillRule.OddEvenFill), str(points))
    w.snapshot().save(str(OUT / "chosen-arrow.png"))
    drag(w, line((1240, 330), (1200, 120)), mods=shift)
    end = shapes["arrow"].points[1]
    check("... with Shift straight, or at half a right angle", abs((end.x() - 980) - (330 - end.y())) < 0.01, str(end))
    for _ in range(3):
        key(w, Qt.Key.Key_Z, "", ctrl)
    check("Ctrl+Z takes it all back", all(rect(name) == everything[name] for name in everything))

    # dots, deleting, the eraser, mouse mode
    draw_one("dot", "P", [(60, 60)], 20)
    key(w, Qt.Key.Key_M, "m")
    drag(w, line((60, 60), (90, 100)))
    check("a dot moves, and has nothing to resize", shapes["dot"].points == [QPointF(90, 100)]
          and shapes["dot"].handles() == [] and w.selected is shapes["dot"])
    draw_one("tiny", "P", [(60, 300), (62, 301), (64, 300)])
    draw_one("little arrow", "A", line((60, 400), (72, 400)))
    key(w, Qt.Key.Key_M, "m")
    moves = []
    for name, spot in (("tiny", (62, 301)), ("little arrow", (66, 400))):
        first = shapes[name].points[0]
        for turn in range(3):
            drag(w, line((spot[0] + 50 * turn, spot[1] + 20 * turn), (spot[0] + 50 * turn + 50, spot[1] + 20 * turn + 20)))
        moves.append(shapes[name].points[0] - first)
    check("tiny things move again and again (their handles don't get in the way)", moves == [QPointF(150, 60)] * 2, str(moves))
    x, y = corner("tiny", 2)
    grown = pull("tiny", 2, (40, 40))
    check("... and still get bigger at a corner", grown[2] - grown[0] > 30 and hover(x, y) == (None, "SizeFDiagCursor"),
          f"{grown} {hover(x, y)}")
    for _ in range(8):
        key(w, Qt.Key.Key_Z, "", ctrl)
    w.selected = shapes["dot"]
    count = len(items(w))
    key(w, Qt.Key.Key_Delete)
    check("Delete takes only the chosen line away", len(items(w)) == count - 1 and shapes["dot"] not in w.page.items)
    key(w, Qt.Key.Key_Z, "", ctrl)
    check("... and Ctrl+Z brings it back", shapes["dot"] in w.page.items and len(items(w)) == count)
    drag(w, line((560, 285), (560, 85)))
    key(w, Qt.Key.Key_E, "e")
    drag(w, line((700, 240), (700, 320)))
    there = shapes["thick"] in w.page.items
    drag(w, line((700, 40), (700, 120)))
    check("the eraser finds a line where it is now, not where it was", there and shapes["thick"] not in w.page.items)
    key(w, Qt.Key.Key_Z, "", ctrl)
    w.go_home()
    check("mouse mode shows the line where it was moved to", reddish(w.ink.picture().pixelColor(700, 79))
          and w.ink.picture().pixelColor(700, 279).alpha() == 0)
    w.bar.tools["move"].click()
    settle(app, 0.4)
    drag(w, line((560, 85), (560, 185)))
    check("the move button in mouse mode draws again, and the line moves", not w.mouse_mode and w.tool == "move"
          and rect("thick") == [everything["thick"][0], everything["thick"][1] - 100, *everything["thick"][2:]],
          f"{w.mouse_mode} {w.tool} {rect('thick')}")
    key(w, Qt.Key.Key_Escape)
    check("Esc lets go of the line first", w.selected is None and w.isVisible())
    w.finish()

    # turning: a little outside a corner, or the round arrow in the middle (lines, shapes, pictures and texts)
    w = open_window(host, app)
    clean = w.picture()

    def around(centre: QPointF, start: QPointF, degrees: float, steps: int = 12) -> list[tuple[float, float]]:
        """The way of the mouse from start around centre, so many degrees clockwise."""
        spots = [draw.turned(start, centre, degrees * step / steps) for step in range(steps + 1)]
        return [(spot.x(), spot.y()) for spot in spots]

    def beside(item, number: int, far: float = 14.0) -> QPointF:
        """A point a little outside one of its corners (or past an arrow's end), where it is on the page."""
        spot, middle = item.on_page(item.handles()[number]), item.pivot()
        way = spot - middle
        return spot + way * (far / (abs(way.x()) + abs(way.y())) * 1.4)

    def close(a: QPointF, b: QPointF, by: float = 0.6) -> bool:
        return abs(a.x() - b.x()) <= by and abs(a.y() - b.y()) <= by

    key(w, Qt.Key.Key_R, "r")
    w.sizes["line"] = 4.0
    drag(w, line((400, 300), (700, 460)))
    box = w.page.items[-1]
    key(w, Qt.Key.Key_M, "m")
    drag(w, [(550, 300)])
    frame, middle, steps = QRectF(box.rect), box.rect.center(), len(w.page.undo)
    start = beside(box, 1)
    found, pointer = hover(start.x(), start.y())
    corner_pointer = hover(box.handles()[1].x(), box.handles()[1].y())[1]
    check("a little outside a corner of the chosen shape the mouse becomes a round arrow; on the corner it still resizes",
          w.selected is box and found is None and pointer == "BitmapCursor" and w.turn_at(start)
          and corner_pointer == "SizeBDiagCursor" and not w.turn_at(QPointF(550, 380 - draw.GRIP - 4))
          and not w.turn_at(start + QPointF(40, -40)), f"{pointer} {corner_pointer}")
    drag(w, around(middle, start, 30))
    picture = w.picture()
    check("dragging there turns it around its middle", w.state()["angles"] == [30.0] and box.rect == frame
          and close(box.on_page(frame.topLeft()), draw.turned(frame.topLeft(), middle, 30))
          and reddish(picture.pixelColor(590, 311)) and picture.pixelColor(550, 300) == clean.pixelColor(550, 300)
          and len(w.page.undo) == steps + 1, f"{w.state()['angles']} {picture.pixelColor(590, 311).name()}")
    w.snapshot().save(str(OUT / "turned-box.png"))
    key(w, Qt.Key.Key_Z, "", ctrl)
    back = w.state()["angles"]
    key(w, Qt.Key.Key_Y, "", ctrl)
    check("Ctrl+Z turns it back, Ctrl+Y turns it again", back == [0.0] and w.state()["angles"] == [30.0], str(back))
    start = beside(box, 1)
    drag(w, around(middle, start, 40), mods=shift)
    stepped = w.state()["angles"]
    key(w, Qt.Key.Key_Z, "", ctrl)
    drag(w, around(middle, start, -28.5))
    check("Shift turns in steps of 15 degrees; without it, it stops at straight when it is close", stepped == [75.0]
          and w.state()["angles"] == [0.0], f"{stepped} {w.state()['angles']}")
    key(w, Qt.Key.Key_Z, "", ctrl)
    spot = draw.turned(QPointF(550, 300), middle, 30)          # the middle of its upper line, where that is now
    check("a turned shape is taken, and rubbed out, where it is now", hover(spot.x(), spot.y())[0] is box
          and box.touches(spot, 3) and not box.touches(QPointF(550, 300), 3) and not box.touches(QPointF(400, 300), 3))
    across, pulled = box.on_page(box.handles()[0]), box.on_page(box.handles()[2])
    found, pointer = hover(pulled.x(), pulled.y())
    way = pulled - middle
    drag(w, line((pulled.x(), pulled.y()), (pulled.x() + way.x() * 0.3, pulled.y() + way.y() * 0.3)))
    check("a corner of a turned shape still makes it bigger, and the corner across stays where it is", found is None
          and pointer.startswith("Size") and box.rect.width() > frame.width() + 20
          and box.rect.height() > frame.height() + 10 and close(box.on_page(box.handles()[0]), across)
          and w.state()["angles"] == [30.0], f"{pointer} {box.rect} {box.on_page(box.handles()[0])} {across}")
    key(w, Qt.Key.Key_Z, "", ctrl)
    drag(w, line((spot.x(), spot.y()), (spot.x() + 50, spot.y() + 20)))
    check("... and it moves as it is", box.rect == frame.translated(50, 20) and w.state()["angles"] == [30.0],
          f"{box.rect} {w.state()['angles']}")
    key(w, Qt.Key.Key_Z, "", ctrl)
    found, pointer = hover(middle.x(), middle.y())
    drag(w, [(middle.x(), middle.y()), *around(middle, middle + QPointF(40, 0), 45)])
    check("the round arrow in its middle turns it too", w.has_grip(box) and found is None and pointer == "BitmapCursor"
          and w.state()["angles"] == [75.0], f"{pointer} {w.state()['angles']}")
    w.snapshot().save(str(OUT / "turned-grip.png"))
    key(w, Qt.Key.Key_Z, "", ctrl)
    key(w, Qt.Key.Key_Z, "", ctrl)

    key(w, Qt.Key.Key_R, "r")
    drag(w, line((900, 600), (950, 650)))
    small = w.page.items[-1]
    key(w, Qt.Key.Key_M, "m")
    drag(w, [(925, 600)])
    place = QRectF(small.rect)
    drag(w, line((925, 625), (965, 655)))
    start = beside(small, 2)
    drag(w, around(small.rect.center(), start, 90))
    check("a small shape has no round arrow in its middle (there it moves), and turns outside a corner",
          not w.has_grip(small) and small.rect == place.translated(40, 30) and small.angle == 90.0,
          f"{small.rect} {small.angle}")

    key(w, Qt.Key.Key_A, "a")
    drag(w, line((900, 300), (1100, 300)))
    arrow = w.page.items[-1]
    key(w, Qt.Key.Key_M, "m")
    drag(w, [(1000, 300)])
    found, pointer = hover(1118, 300)
    drag(w, around(QPointF(1000, 300), QPointF(1118, 300), 90))
    check("an arrow turns past one of its ends: its ends go around its middle", pointer == "BitmapCursor"
          and close(arrow.points[0], QPointF(1000, 200)) and close(arrow.points[-1], QPointF(1000, 400))
          and arrow.angle == 0.0, f"{pointer} {arrow.points}")
    drag(w, [(1000, 300), *around(QPointF(1000, 300), QPointF(1000, 340), -90)])
    check("... and at the round arrow in its middle", w.has_grip(arrow) and close(arrow.points[0], QPointF(900, 300))
          and close(arrow.points[-1], QPointF(1100, 300)), str(arrow.points))

    key(w, Qt.Key.Key_P, "p")
    drag(w, line((150, 700), (450, 780)))
    pen = w.page.items[-1]
    key(w, Qt.Key.Key_M, "m")
    drag(w, [(300, 740)])
    drag(w, around(pen.rect.center(), beside(pen, 0), 45))
    check("a pen line turns too", w.selected is pen and round(pen.angle, 3) == 45.0, f"{pen.angle}")

    image = QImage(200, 120, QImage.Format.Format_RGB32)
    image.fill(QColor("#2d7d46"))
    w.add_pictures([image])
    photo = w.selected
    drag(w, around(photo.rect.center(), beside(photo, 3), 90))
    picture, green = w.picture(), QColor("#2d7d46")
    check("a picture turns: on the page, and in what Copy and Save give", photo.angle == 90.0
          and photo.rect == QRectF(700, 390, 200, 120) and picture.pixelColor(800, 365) == green
          and picture.pixelColor(800, 535) == green and picture.pixelColor(715, 450) != green
          and picture.pixelColor(885, 450) != green, f"{photo.angle} {photo.rect} {picture.pixelColor(800, 365).name()}")
    drag(w, line((800, 380), (800, 300)))
    check("... and it is taken where it shows now", photo.rect == QRectF(700, 310, 200, 120) and photo.angle == 90.0,
          str(photo.rect))

    key(w, Qt.Key.Key_T, "t")
    drag(w, [(1100, 620)])
    type_in(w, "Turn me")
    key(w.editor, Qt.Key.Key_Escape)
    text = w.page.items[-1]
    key(w, Qt.Key.Key_M, "m")
    drag(w, [(text.rect.center().x(), text.rect.center().y())])
    drag(w, around(text.rect.center(), beside(text, 1), 90))
    middle, size = text.rect.center(), text.rect.size()
    upright = w.picture()
    mouse(w, QEvent.Type.MouseButtonDblClick, (middle.x(), middle.y()), LEFT, LEFT)
    mouse(w, QEvent.Type.MouseButtonRelease, (middle.x(), middle.y()), LEFT, NONE)
    typing = w.writing is text
    type_in(w, "!")
    key(w.editor, Qt.Key.Key_Escape)
    ink = [upright.pixelColor(round(middle.x()), round(middle.y() + dy)).name() != clean.pixelColor(
        round(middle.x()), round(middle.y() + dy)).name() for dy in range(-40, 41)]
    check("a text turns; a double click still changes it, and it stays turned", w.selected is None and typing
          and text.angle == 90.0 and text.text.replace("!", "", 1) == "Turn me" and text in w.page.items and text.rect.height() == size.height()
          and sum(ink) > 12 and text.touches(middle + QPointF(0, 35), 2) and not text.touches(middle + QPointF(35, 0), 2),
          f"{text.angle} {text.text!r} {typing} {sum(ink)}")
    w.snapshot().save(str(OUT / "turned.png"))
    key(w, Qt.Key.Key_E, "e")
    drag(w, line((middle.x() - 30, middle.y() + 35), (middle.x() + 30, middle.y() + 35)))
    check("the eraser finds a turned text where it shows", text not in w.page.items)
    w.go_home()
    check("mouse mode shows things turned", w.ink.picture().pixelColor(800, 300) == green
          and w.ink.picture().pixelColor(715, 370).alpha() == 0)
    w.finish()


def check_bar(app: QApplication) -> None:
    """The box button that is held for its other shape, the colours that the wheel makes lighter or darker, and the
    laser's colour."""
    host = Host("en")
    w = open_window(host, app)
    box, more = w.bar.tools["box"], w.bar.more

    # the box button: held, it shows its other shape
    box.click()
    drag(w, line((200, 200), (400, 350)))
    check("a click on the box button draws boxes as always; nothing opens", items(w) == ["box"] and not more.isVisible())
    key(w, Qt.Key.Key_P, "p")
    check("its tip says that holding it gives more shapes", "Hold" in box.toolTip() and box.toolTip().startswith("Box"),
          box.toolTip())
    hold(app, box, 0.6)
    state = w.state()
    spot, place = state["bar_buttons"]["box"], more.geometry()
    check("holding it opens the box with round corners, right below the button", state["more"] is not None
          and state["more"]["shape"] == "rbox" and abs(place.center().x() - (spot[0] + spot[2] / 2)) <= 1
          and 0 < place.top() - (state["bar"][1] + state["bar"][3]) < 12, f"{state['more']} {place} {spot}")
    check("... letting go of the button isn't a click: it stays open, and the pen stays", w.tool == "pen"
          and state["lit"] == ["pen"], str(state["lit"]))
    picture = w.snapshot()
    p = QPainter(picture)
    p.drawPixmap(more.pos(), more.grab())
    p.end()
    picture.save(str(OUT / "more-shapes.png"))
    more.button.click()
    state = w.state()
    check("a click on it picks the box tool with round corners, and it goes", state["more"] is None
          and (w.tool, w.box) == ("box", "rbox") and state["lit"] == ["box"] and "round" in box.toolTip(),
          f"{w.tool} {w.box} {box.toolTip()!r}")
    w.sizes["line"] = 4.0
    drag(w, line((600, 200), (900, 400)))
    page = w.picture()

    def red(x: int, y: int) -> bool:
        return reddish(page.pixelColor(x, y))

    check("it draws a box with round corners", items(w) == ["box", "rbox"] and red(750, 200) and red(600, 300)
          and red(900, 300) and red(750, 400) and not any(red(x, y) for x in (601, 899) for y in (201, 399)),
          str(items(w)))
    check("... and the square one still has square corners", red(200, 200) and red(400, 350))
    drag(w, line((1000, 200), (1200, 260)), mods=Qt.KeyboardModifier.ShiftModifier)
    rect = w.page.items[-1].path.boundingRect()
    check("Shift makes it as wide as high", abs(rect.width() - rect.height()) < 0.5, f"{rect.width()} {rect.height()}")
    for start, end, width in (((100, 600), (108, 606), 4.0), ((200, 600), (500, 620), 24.0), ((600, 600), (900, 602), 80.0)):
        w.sizes["line"] = width                              # tiny, flat, and with a line as thick as can be
        drag(w, line(start, end))
    check("tiny and flat ones and very thick lines work too", items(w)[-3:] == ["rbox"] * 3 and w.grab().width() == W)
    w.sizes["line"] = 4.0
    key(w, Qt.Key.Key_E, "e")
    before = len(items(w))
    drag(w, line((740, 300), (760, 300)))
    inside = len(items(w))
    drag(w, line((740, 180), (740, 220)))
    check("the eraser takes it by its line, not by its middle", (before, inside, len(items(w))) == (6, 6, 5),
          f"{before} {inside} {len(items(w))}")
    hold(app, box, 0.6)
    offered = w.state()["more"]
    key(w, Qt.Key.Key_Escape)
    check("then holding the button offers the square one; Esc closes that and nothing else", offered is not None
          and offered["shape"] == "box" and w.state()["more"] is None and w.isVisible() and w.box == "rbox", str(offered))
    hold(app, box, 0.6, to=more.geometry().center())
    check("holding, sliding onto the other shape and letting go there chooses it", (w.tool, w.box) == ("box", "box")
          and w.state()["more"] is None, f"{w.tool} {w.box}")
    key(w, Qt.Key.Key_P, "p")
    hold(app, box, 0.6, to=QPoint(300, 700))
    check("letting go somewhere else chooses nothing", (w.tool, w.box) == ("pen", "box") and w.state()["more"] is None)
    ways = {}
    for name, close in (("a click on the drawing", lambda: drag(w, [(300, 700)])),
                        ("a tool's key", lambda: key(w, Qt.Key.Key_H, "h")),
                        ("another button", lambda: w.bar.colours["red"].click()),
                        ("the mouse button", lambda: w.bar.mouse.click()),
                        ("the mouse away from it", lambda: (QApplication.sendEvent(box, QEvent(QEvent.Type.Leave)),
                                                            settle(app, draw.MORE_AWAY_MS / 1000 + 0.3)))):
        hold(app, box, 0.6, which=RIGHT if name == "a tool's key" else LEFT)
        opened = w.state()["more"] is not None
        close()
        settle(app)
        ways[name] = (opened, w.state()["more"] is None)
    check("it closes with a click on the drawing, a key, another button, or when the mouse goes away; a right click "
          "opens it too", all(way == (True, True) for way in ways.values()), str(ways))
    check("... in mouse mode it can be opened as well", w.mouse_mode)
    hold(app, box, 0.6)
    more.button.click()
    settle(app, 0.4)
    check("... and choosing there draws again, with that shape", not w.mouse_mode and (w.tool, w.box) == ("box", "rbox"),
          f"{w.mouse_mode} {w.tool} {w.box}")
    w.finish()
    w = open_window(host, app)
    w.set_tool("box")
    drag(w, line((200, 200), (400, 350)))
    check("the shape is remembered for the next time", w.box == "rbox" and items(w) == ["rbox"]
          and "round" in w.bar.tools["box"].toolTip(), f"{w.box} {items(w)}")
    w.finish()

    # the colours: the wheel over one makes it lighter or darker
    host = Host("en")
    w = open_window(host, app)
    dots, plain = w.bar.colours, {name: QColor(value).name() for name, value in draw.COLOURS.items()}
    check("the colours start as they always were", all(w.shade(name).name() == plain[name] for name in plain)
          and w.state()["shades"] == {})
    drag(w, line((200, 300), (420, 300)))
    wheel_bar(w, dots["red"], 1)
    up = (w.state()["size_tip"], w.colour_value())
    wheel_bar(w, dots["red"], 1)
    wheel_bar(w, dots["red"], 1)
    state = w.state()
    red_, light = QColor(plain["red"]), w.colour_value()
    check("the wheel over a colour makes it lighter, a tenth each turn, and says how much", up[0] == "+10 %"
          and state["size_tip"] == "+30 %" and state["shades"] == {"red": 3.0}
          and red_.lightness() < up[1].lightness() < light.lightness(), f"{up[0]} {state['size_tip']} {light.name()}")
    check("... its dot on the bar shows it", pixel_beside(dots["red"].grab(), 0) == light,
          f"{pixel_beside(dots['red'].grab(), 0).name()} {light.name()}")
    drag(w, line((200, 400), (420, 400)))
    page = w.picture()
    check("... the pen draws with it, and what was drawn before keeps its colour", page.pixelColor(300, 400) == light
          and page.pixelColor(300, 300) == red_ and w.sizes["line"] == 4, page.pixelColor(300, 400).name())
    wheel_bar(w, dots["red"], -5)
    dark, tip = w.colour_value(), w.state()["size_tip"]
    check("the other way it gets darker", tip == "−20 %" and dark.lightness() < red_.lightness(), f"{tip} {dark.name()}")
    wheel_bar(w, dots["red"], 2)
    check("... and in the middle it is the colour itself again", w.colour_value().name() == plain["red"]
          and w.state()["size_tip"] == "0 %" and w.state()["shades"] == {}, w.state()["size_tip"])
    ends = {}
    for name in plain:
        wheel_bar(w, dots[name], 30)
        lightest = w.shades[name]
        wheel_bar(w, dots[name], -60)
        ends[name] = (w.shades[name], lightest, w.colour == name)
        wheel_bar(w, dots[name], -w.shades[name])
    check("there is a lightest and a darkest one of each, never plain white or black (white only gets darker, black "
          "lighter); the wheel picks the colour, too", ends == {name: (*draw.SHADES.get(name, draw.SHADE_RANGE), True)
                                                                for name in plain}, str(ends))
    key(w, Qt.Key.Key_E, "e")
    wheel_bar(w, dots["blue"], 1)
    check("with the eraser it also picks the pen, as a click on a colour does", (w.tool, w.colour) == ("pen", "blue"),
          f"{w.tool} {w.colour}")
    for _ in range(8):
        wheel_bar(w, dots["blue"], 0.125)
    wheel_bar(w, dots["blue"], 3, Qt.ScrollPhase.ScrollMomentum)
    check("a touchpad's small steps add up, and its rolling on does nothing", abs(w.shades["blue"] - 2) < 0.01,
          str(w.shades["blue"]))
    key(w, Qt.Key.Key_T, "t")
    drag(w, [(300, 600)])
    type_in(w, "light blue")
    wheel_bar(w, dots["blue"], 2)
    check("the text being typed changes at once", w.tool == "text" and w.state()["writing"]["colour"] ==
          draw.shaded("blue", 4).name(), str(w.state()["writing"]))
    key(w.editor, Qt.Key.Key_Escape)
    wheel_bar(w, dots["blue"], -6)
    x, y, width, height = w.state()["texts"][0][1]
    kept = w.state()["texts"][0][2]
    drag(w, [(x + width / 2, y + height / 2)])
    check("a finished text keeps its colour, and opened again it gives it to the bar", kept == draw.shaded("blue", 4).name()
          and w.writing is not None and w.shades["blue"] == 4 and w.state()["writing"]["colour"] == kept
          and pixel_beside(dots["blue"].grab(), 0).name() == kept, f"{kept} {w.shades['blue']}")
    key(w.editor, Qt.Key.Key_Escape)
    w.bar.mouse.click()
    settle(app)
    wheel_bar(w, dots["green"], 2)
    state = w.state()
    check("it works in mouse mode too, and stays in it", w.mouse_mode and state["size_tip"] == "+20 %"
          and (w.colour, w.shades["green"]) == ("green", 2.0) and not state["returning"], state["size_tip"])
    w.size_tip.hide()
    w.rec_kind, w.rec_count = "video", 3
    wheel_bar(w, dots["green"], 1)
    check("while recording nothing shows at the mouse (it would be in the recording)", w.shades["green"] == 3
          and w.state()["size_tip"] == "")
    w.rec_kind, w.rec_count = "", 0
    check("the colours' tips say so", all("lighter or darker" in dot.toolTip() for dot in dots.values()),
          dots["red"].toolTip())
    w.bar.tools["pen"].click()
    settle(app, 0.4)
    w.shades["white"], w.colour = -9.0, "white"              # a white as dark as can be ...
    key(w, Qt.Key.Key_W, "w")
    white = w.colour
    key(w, Qt.Key.Key_W, "w")
    w.shades["white"], w.colour = 0.0, "white"
    key(w, Qt.Key.Key_W, "w")
    check("a pen that can be seen on a board keeps its colour there; plain white on white becomes black",
          (white, w.colour) == ("white", "black"), f"{white} {w.colour}")
    w.shades.update(red=-2.0)
    w.finish()
    w = open_window(host, app)
    check("the shades are remembered for the next time, also on the bar", w.state()["shades"] ==
          {"red": -2.0, "green": 3.0, "blue": 4.0} and pixel_beside(w.bar.colours["red"].grab(), 0) == draw.shaded("red", -2),
          str(w.state()["shades"]))
    w.finish()

    # the laser: the wheel goes through the colours of the colour circle
    host = Host("en")
    w = open_window(host, app)
    laser, sizes = w.bar.tools["laser"], dict(w.sizes)
    check("the laser starts red", w.laser_hue == 0 and hue_near(pixel_beside(laser.grab(), 4), 0),
          pixel_beside(laser.grab(), 4).name())
    key(w, Qt.Key.Key_L, "l")
    wheel(w, 1)
    first = (w.laser_hue, w.state()["size_tip"])
    wheel(w, 7)
    check("with the laser the wheel changes its colour, 15 of the circle's 360 degrees each turn, and shows it",
          first == (15.0, "15°") and w.laser_hue == 120 and w.state()["size_tip"] == "120°" and w.sizes == sizes,
          f"{first} {w.laser_hue} {w.state()['size_tip']}")
    check("... the dot at the mouse is green now", hue_near(pixel_beside(w.cursor().pixmap(), 5), 120),
          pixel_beside(w.cursor().pixmap(), 5).name())
    mouse(w, QEvent.Type.MouseButtonPress, (300, 700), LEFT, LEFT)
    for point in line((300, 700), (700, 700), 20):
        mouse(w, QEvent.Type.MouseMove, point, NONE, LEFT)
    green = w.grab().toImage().pixelColor(500, 703)
    w.snapshot().save(str(OUT / "laser-green.png"))
    wheel(w, 8)
    blue = w.grab().toImage().pixelColor(500, 703)
    mouse(w, QEvent.Type.MouseButtonRelease, (700, 700), LEFT, NONE)
    check("... and so is its line, which changes while it is drawn (here to blue)", hue_near(green, 120)
          and hue_near(blue, 240) and w.laser_hue == 240, f"{green.name()} {blue.name()}")
    wheel(w, 9)
    round_ = w.laser_hue
    wheel(w, -1)
    check("the colours go round: after pink comes red again, both ways", (round_, w.laser_hue) == (15.0, 0.0),
          f"{round_} {w.laser_hue}")
    wheel(w, -1)
    check("... backwards from red it is pink", w.laser_hue == 345, str(w.laser_hue))
    for _ in range(8):
        QApplication.sendEvent(w, QWheelEvent(QPointF(800, 450), QPointF(800, 450), QPoint(0, 0), QPoint(0, 15), NONE,
                                              Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
    check("a touchpad's small steps add up to a turn", w.laser_hue in (0.0, 360.0) or w.laser_hue < 0.01, str(w.laser_hue))
    key(w, Qt.Key.Key_Plus, "+")
    key(w, Qt.Key.Key_Plus, "+")
    key(w, Qt.Key.Key_Minus, "-")
    check("the + and - keys do the same", w.laser_hue == 15, str(w.laser_hue))
    key(w, Qt.Key.Key_P, "p")
    wheel_bar(w, laser, 3)
    check("the wheel over the laser's button changes it too, and the pen stays as it is", w.laser_hue == 60
          and w.tool == "pen" and w.sizes == sizes and hue_near(pixel_beside(laser.grab(), 4), 60),
          f"{w.laser_hue} {w.tool} {pixel_beside(laser.grab(), 4).name()}")
    w.bar.mouse.click()
    settle(app)
    wheel_bar(w, laser, 4)
    check("... in mouse mode as well", w.laser_hue == 120 and w.mouse_mode and not w.state()["returning"])
    check("its tip says so", "another colour" in laser.toolTip(), laser.toolTip())
    laser.click()
    settle(app, 0.4)
    w.finish()
    w = open_window(host, app)
    check("the laser's colour is remembered for the next time", w.laser_hue == 120 and w.tool == "laser"
          and hue_near(pixel_beside(w.cursor().pixmap(), 5), 120), f"{w.laser_hue} {w.tool}")
    w.finish()


def check_recording(app: QApplication) -> None:
    """Recording a video and a GIF (the frames are made-up pictures: the checks never read the real screen)."""
    host = Host("en")
    w = open_window(host, app)
    rec = host.recorder()
    bar = w.bar
    mask = bar.mask()
    check("the bar isn't see-through (only such windows can be kept out of recordings); a mask rounds its corners",
          not bar.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground) and not mask.isEmpty()
          and not mask.contains(QPoint(0, 0)) and mask.contains(QPoint(bar.width() // 2, 1))
          and mask.contains(QPoint(bar.width() // 2, bar.height() // 2)))
    check("the bar has a record button and a GIF button, with tips",
          "video" in bar.record.toolTip() and "GIF" in bar.gif.toolTip(),
          f"{bar.record.toolTip()} | {bar.gif.toolTip()}")
    drag(w, line((200, 300), (420, 300)))
    key(w, Qt.Key.Key_S, "s")
    drag(w, line((600, 200), (1001, 501)))                   # an area of 401 x 301: a video makes it even
    host.seen = w.render(w.pages["screen"], 1.0).copy(600, 200, 401, 301)    # what that part of the screen shows
    spot = bar.record.mapToGlobal(QPoint(0, 0))
    w._rec_timer.setInterval(5000)                           # (a slow machine: the 3 stays while it is checked)
    bar.record.click()
    settle(app)
    state = w.state()
    check("the record button on the screen page gives the mouse back first, so what moves is recorded",
          state["mouse"] and state["ink"] and not w.isVisible(), f"mouse {state['mouse']}")
    centre = w.countdown.geometry().center()
    check("... then 3, 2, 1: big in the middle of the area, and on the button, which now cancels it",
          state["recording"] == "countdown" and state["rec_count"] == 3 and state["countdown"]
          and abs(centre.x() - 800) <= 2 and abs(centre.y() - 350) <= 2
          and state["rec_buttons"]["record"] == ["3", True, True] and not state["rec_buttons"]["gif"][1]
          and bar.record.toolTip() == "Cancel", f"{state['recording']} {state['rec_count']} {centre} "
                                                f"{state['rec_buttons']}")
    check("... the button under the mouse stays where it was (the bar grows on its other side)",
          bar.record.mapToGlobal(QPoint(0, 0)) == spot and bar.record.width() > 34,
          f"{spot} -> {bar.record.mapToGlobal(QPoint(0, 0))}")
    check("... the area waits without its bar; the bar is kept out of the recording; no messages",
          state["crop"] == [600.0, 200.0, 401.0, 301.0] and state["crop_bar"] is None
          and (state["bar_kept_out"] or QGuiApplication.platformName() == "offscreen")      # (no real windows)
          and not w.ink.toast.isVisible(), f"{state['crop']} {state['crop_bar']} kept out {state['bar_kept_out']}")
    class QTipLabel(QLabel):                                 # as Qt's own (a real tip would show on the real screen)
        pass

    tip = QTipLabel("a tip")
    tip.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    tip.show()
    w._rec_timer.setInterval(80)                             # the checks don't wait whole seconds for 3, 2, 1
    w.rec_count = 1
    w._count_down()
    check("just before it records, a tip that shows is away at once, and no new one can come",
          w.recording() == "countdown" and not tip.isVisible() and not w.state()["tips"], w.recording())
    # (the recorder's thread says "recording" first; draw mode hears it a moment later, through Qt's event loop)
    wait_for(app, lambda: rec.phase == "recording" and w.state()["recording"] == "recording"
             and not w.state()["tips"], 5)
    state = w.state()
    check("after 3, 2, 1 it records: the button is a stop button with the time, the bar has no tips",
          state["recording"] == "recording" and not state["countdown"] and state["rec_buttons"]["record"][0] == "0:00"
          and not state["tips"] and rec.size == (400, 300), f"{state['recording']} {state['rec_buttons']} {rec.size}")
    bar.grab().save(str(OUT / "toolbar-recording-en.png"))
    settle(app, 1.2)
    check("... the time goes on", w.state()["rec_buttons"]["record"][0] == "0:01",
          str(w.state()["rec_buttons"]["record"]))
    frames, kept_out = rec.frames, record.kept_out(bar)
    bar.tools["pen"].click()                                 # drawing again, while recording
    settle(app, 0.05)
    check("a pen clicked while recording: the bar stays where it is (after hiding it Windows 10 records a black box)",
          bar.isVisible() == kept_out and (kept_out or QGuiApplication.platformName() == "offscreen"),
          f"{bar.isVisible()} {kept_out}")
    check("... it draws again, on a new picture of the screen; meanwhile the recording keeps its last picture",
          w.state()["returning"] and rec._hold_until > time.perf_counter())
    settle(app, 0.5)
    check("... and the recording goes on", rec.phase == "recording" and rec.frames > frames and not w.mouse_mode
          and w.recording() == "recording", f"{rec.phase} {rec.frames - frames} frames")
    drag(w, line((700, 300), (900, 400)))                    # a line in the area, while recording
    host.seen = w.render(w.pages["screen"], 1.0).copy(600, 200, 401, 301)
    key(w, Qt.Key.Key_S, "s")
    drag(w, line((700, 300), (760, 340)))                    # would move the area
    check("the area stays put while it is recorded", w.state()["crop"] == [600.0, 200.0, 401.0, 301.0],
          str(w.state()["crop"]))
    w.show_toast("a message")
    check("no messages while recording (they would be in it)", w.state()["toast"] == "")
    settle(app, 0.3)
    key(w, Qt.Key.Key_Escape)                                # Esc stops it, and it is saved

    def done() -> bool:                                      # the recorder, and draw mode heard it too
        return not rec.busy() and not w.rec_kind

    wait_for(app, done, 10)
    settle(app)
    state = w.state()
    path = Path(host.files[-1][0]) if host.files else OUT
    check("Esc stops the recording; the video is saved in the videos folder (and ET-Notes is told)",
          bool(host.files) and host.files[-1][1] == "video" and path.parent == OUT / "videos"
          and path.suffix == ".mp4" and path.exists() and path.stat().st_size > 500, f"{host.files} {host.failures}")
    thumb = QImage.fromData(rec.thumb)
    check("... and leaves a little picture of its last frame, for Quick view",
          not thumb.isNull() and thumb.width() <= pictures.THUMB.width() and thumb.height() <= pictures.THUMB.height()
          and abs(thumb.width() / thumb.height() - 400 / 300) < 0.05, f"{thumb.width()} x {thumb.height()}")
    check("... the bar is as before (tips too, not kept out of recordings); the area has its bar again",
          state["recording"] == "" and state["rec_buttons"]["record"] == ["", True, False]
          and state["rec_buttons"]["gif"][1] and state["tips"] and not state["bar_kept_out"]
          and state["crop_bar"] is not None, f"{state['rec_buttons']} tips {state['tips']}")
    facts = video_facts(path)
    if facts:
        last = facts["last"]
        check("... an H.264 video of the area (made even: 400 x 300), as long as the recording, with the new line",
              facts["codec"] == "h264" and facts["size"] == (400, 300) and abs(facts["seconds"] - rec.seconds) < 0.25
              and not last.isNull() and reddish(last.pixelColor(200, 150)) and not reddish(last.pixelColor(30, 30)),
              f"{facts['codec']} {facts['size']} {facts['seconds']:.2f} s (recorded {rec.seconds:.2f} s), "
              f"{last.pixelColor(200, 150).name() if not last.isNull() else 'no frame'}")
    else:
        print("note  FFmpeg isn't on this PC: the video itself isn't looked into")

    key(w, Qt.Key.Key_Escape)                                # the area goes
    key(w, Qt.Key.Key_W, "w")
    key(w, Qt.Key.Key_P, "p")
    host.seen = w.render(w.pages["white"], 1.0)
    w._rec_timer.setInterval(5000)                           # (a slow machine: the 3 stays while it is checked)
    bar.gif.click()
    settle(app)
    state = w.state()
    check("the GIF button on a board stays on the board, and records the whole screen",
          not state["mouse"] and w.page.name == "white" and state["recording"] == "countdown"
          and state["rec_buttons"]["gif"] == ["3", True, True] and not state["rec_buttons"]["record"][1]
          and rec.size == (1280, 720), f"{state['mouse']} {state['rec_buttons']} {rec.size}")
    w._rec_timer.setInterval(80)
    wait_for(app, lambda: rec.phase == "recording", 5)
    bar.record.click()
    check("the record button waits while a GIF is made", rec.kind == "gif" and rec.phase == "recording")
    settle(app, 0.5)
    drag(w, line((300, 300), (700, 600)))
    host.seen = w.render(w.pages["white"], 1.0)
    wait_for(app, done, 12)
    settle(app)
    path = Path(host.files[-1][0]) if host.files else OUT
    check("a GIF stops by itself after 5 seconds, and is saved with the pictures",
          host.files[-1][1] == "gif" and path.parent == OUT / "saved" and path.suffix == ".gif"
          and 4.9 <= rec.seconds <= 5.05, f"{host.files[-1]} {rec.seconds:.2f} s")
    from PIL import Image
    gif = Image.open(path)
    durations = []
    for index in range(gif.n_frames):
        gif.seek(index)
        durations.append(gif.info.get("duration", 0))
    gif.seek(0)
    first = gif.convert("RGB").getpixel((400, 360))
    gif.seek(gif.n_frames - 1)
    last = gif.convert("RGB").getpixel((400, 360))
    check("... 1280 x 720 (made smaller), lasting 5 seconds; the line drawn meanwhile shows up in it",
          gif.size == (1280, 720) and abs(sum(durations) - 5000) <= 30 and first == (255, 255, 255)
          and reddish(QColor(*last)), f"{gif.size}, {sum(durations)} ms in {gif.n_frames} frames, {first} -> {last}")

    count = len(host.files)
    bar.gif.click()
    settle(app)
    key(w, Qt.Key.Key_Escape)                                # during 3, 2, 1
    wait_for(app, done, 5)
    settle(app)
    check("Esc during 3, 2, 1 stops it: nothing is saved, the bar is as before",
          len(host.files) == count and w.recording() == "" and not w.countdown.isVisible()
          and w.state()["rec_buttons"]["gif"] == ["", True, False] and not host.failures,
          f"{len(host.files) - count} files, {w.recording()}, {host.failures}")
    bar.record.click()
    w._rec_timer.setInterval(80)
    wait_for(app, lambda: rec.phase == "recording", 5)
    settle(app, 0.4)
    w.finish()
    wait_for(app, lambda: not rec.busy() and len(host.files) > count, 10)
    settle(app)
    check("closing draw mode while recording still saves the video", len(host.files) == count + 1
          and host.files[-1][1] == "video" and Path(host.files[-1][0]).exists(), str(host.files[count:]))


def check_languages(app: QApplication) -> None:
    """Pictures of the tool bar in English and Uyghur (right to left), and every text in every language."""
    for lang in ("en", "ug"):
        host = Host(lang)
        app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lang in tnotes.RTL_LANGUAGES
                               else Qt.LayoutDirection.LeftToRight)
        app.setFont(host.fonts.ui(lang))
        w = open_window(host, app)
        w.bar.grab().save(str(OUT / f"toolbar-{lang}.png"))
        w.set_tool("crop")
        w.set_crop(QRectF(300, 200, 400, 300))
        bar = w.state()["crop_bar"]
        end = 300 if lang in tnotes.RTL_LANGUAGES else 700
        check(f"the area's bar sits at its end in {lang}", bar is not None and abs((bar[0] if end == 300 else
                                                                                   bar[0] + bar[2]) - end) <= 1,
              str(bar))
        if lang != "en":
            w.snapshot().save(str(OUT / f"area-{lang}.png"))
        missing = [name for name in [f"draw_{n}" for n in list(draw.COLOURS) + list(draw.TOOLS)]
                   + ["draw_undo", "draw_clear", "draw_white_board", "draw_black_board", "draw_paste", "draw_copy",
                      "draw_save", "draw_close", "draw_hint", "draw_grip", "draw_copied", "draw_saved",
                      "draw_save_failed", "draw_no_picture", "draw_crop_hint", "draw_crop_clear", "draw_mouse",
                      "draw_mouse_hint", "draw_home", "draw_record", "draw_gif", "draw_rec_cancel", "rec_saved_video",
                      "rec_saved_gif", "rec_failed", "rec_no_media", "draw_save_type", "picture_type_now",
                      "draw_text_hint", "draw_wheel", "draw_rbox", "draw_box_more", "draw_shade", "draw_hue",
                      "draw_crop_off", "draw_language"]
                   + [f"picture_{kind}{end}" for kind in pictures.TYPES for end in ("", "_short")]
                   if name not in tnotes.load_locales().get(lang, {})]
        check(f"every draw mode text is there in {lang}", not missing, ", ".join(missing))
        w.finish()
    for lang in ("ug", "tr", "ar", "nl"):
        missing = [name for name in tnotes.load_locales()["en"] if name not in tnotes.load_locales().get(lang, {})]
        check(f"every text is there in {lang}", not missing, ", ".join(missing))


if __name__ == "__main__":
    result = main()
    if sys.platform == "darwin":       # (Python's clean-up after Qt and pyobjc can crash on a Mac: all is done here)
        sys.stdout.flush()
        os._exit(result)
    sys.exit(result)
