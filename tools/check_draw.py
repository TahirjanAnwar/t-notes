"""Checks draw mode (draw.py) without touching the real screen: a hidden draw window on a made-up screen, worked
with made-up mouse and key events. It checks the tools, undo and redo, the eraser, the boards, the laser, pasting,
moving, resizing and deleting pictures, copy, save (PNG, JPG or the smaller one: the save button's right-click
menu), the area (copy or save one part), the mouse button (the
drawing and the bar stay over the screen; drawing again pictures the screen anew), the house button, recording a
video and a GIF (3, 2, 1, the stop button and its time, the bar kept out of the recording, Esc, closing; the frames
come from made-up pictures, never from the real screen; each leaves a little picture for Quick view) and what is
remembered for next time. It also leaves pictures of the tool bar and the area (English and Uyghur) and of a drawing
in test-output\\draw, to look at. Its copies are marked private (a real ET-Notes doesn't keep them), and the clipboard
is put back as it was at the end.

    .venv\\Scripts\\python.exe tools\\check_draw.py [OUT_DIR]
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
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "test-output" / "draw").resolve()
os.environ["T_NOTES_HOME"] = str(OUT / "home")       # tnotes is only imported for its look and texts

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRect, QRectF, QSize, QTimer, QUrl, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QDragEnterEvent, QDropEvent, QGuiApplication, QImage,  # noqa: E402
                           QKeyEvent, QLinearGradient, QMouseEvent, QPainter, QWheelEvent)
from PySide6.QtWidgets import QApplication  # noqa: E402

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
        mime = QMimeData()
        mime.setImageData(image)
        tnotes.mark_private(mime)
        QGuiApplication.clipboard().setMimeData(mime)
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
    """The test's own copies, marked private: a real ET-Notes (and Win+V history) doesn't keep them."""
    mime = QMimeData()
    if image is not None:
        mime.setImageData(image)
    else:
        mime.setText(text)
    tnotes.mark_private(mime)
    QGuiApplication.clipboard().setMimeData(mime)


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
    original_clipboard = clipboard_copy()
    try:
        return checks(app)
    finally:
        QGuiApplication.clipboard().setMimeData(original_clipboard)


def checks(app: QApplication) -> int:
    tnotes.apply_palette(app)
    app.setStyleSheet(tnotes.STYLE)
    host = Host("en")
    app.setFont(host.fonts.ui("en"))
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
    drag(w, line((800, 450), (900, 500)))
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
    w.crop_bar.clear.click()
    check("the x next to the area takes it away", w.state()["crop"] is None)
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

    # speed: many lines
    w = open_window(host, app)
    for n in range(300):
        y = 80 + n * 2.5
        drag(w, line((100, y), (1500, y + 10), 30))
    started = time.perf_counter()
    w.rebuild()
    w.repaint()
    redraw = time.perf_counter() - started
    check("drawing 300 long lines again takes little time", redraw < 0.5, f"{redraw * 1000:.0f} ms")
    key(w, Qt.Key.Key_E, "e")
    started = time.perf_counter()
    drag(w, line((800, 60), (820, 900), 40))
    erase = time.perf_counter() - started
    check("rubbing through 300 lines is quick", erase < 1.5 and len(items(w)) == 0, f"{erase * 1000:.0f} ms, "
          f"{len(items(w))} left")
    w.finish()

    # the mouse button: the normal mouse for other windows, while the drawing and the bar stay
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
    check("the mouse button lets the drawing window go; the drawing and the bar stay",
          state["mouse"] and not w.isVisible() and state["ink"] and state["bar_shown"],
          f"mouse {state['mouse']}, window {w.isVisible()}, drawing {state['ink']}, bar {state['bar_shown']}")
    check("... with the screen's drawing (the board's waits) and the mouse button chosen",
          w.page.name == "screen" and w.bar.mouse.isChecked() and not any(b.isChecked() for b in w.bar.tools.values())
          and not w.bar.boards["white"].isChecked(), w.page.name)
    check("... the area waits too, without its bar", state["crop"] == [600.0, 200.0, 400.0, 300.0]
          and state["crop_bar"] is None, f"{state['crop']} {state['crop_bar']}")
    check("the first time it says how to draw again", w.ink.toast.isVisible() and "Ctrl+Alt+D" in w.ink.toast.text(),
          w.ink.toast.text())
    look = w.pages["screen"].background.copy()            # how it looks: the screen, the drawing over it, the bar
    p = QPainter(look)
    p.drawPixmap(QPoint(0, 0), w.ink.grab())
    p.drawPixmap(w.bar.pos() - w.geometry().topLeft(), w.bar.grab())
    p.end()
    look.save(str(OUT / "mouse-mode.png"))
    ratio = w.ink.devicePixelRatioF()

    def alpha(x: float, y: float) -> int:
        return w.ink.picture().pixelColor(round(x * ratio), round(y * ratio)).alpha()

    check("the drawing shows over the real screen: see-through everywhere but its lines",
          alpha(300, 300) > 200 and alpha(300, 500) > 200 and alpha(300, 400) == 0 and alpha(1200, 800) == 0,
          f"{alpha(300, 300)} {alpha(300, 500)} {alpha(300, 400)} {alpha(1200, 800)}")
    w.bar.undo.click()
    settle(app)
    check("undo works in mouse mode, and the drawing over the screen follows",
          items(w, "screen") == ["pen"] and alpha(300, 500) == 0 and alpha(300, 300) > 200, str(items(w, "screen")))
    w.bar.home.click()
    settle(app)
    check("the house button opens ET-Notes, and mouse mode stays", host.opened == 1 and w.mouse_mode, str(host.opened))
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
    check("... the drawing, the board's drawing and the area are as they were",
          items(w, "screen") == ["pen"] and items(w, "white") == ["pen"]
          and state["crop"] == [600.0, 200.0, 400.0, 300.0] and state["crop_bar"] is not None,
          f"{state['items']} {state['crop']}")
    drag(w, line((300, 700), (700, 720)))
    check("the marker draws on the new picture of the screen", items(w, "screen") == ["pen", "marker"],
          str(items(w, "screen")))
    w.crop_bar.clear.click()
    w.bar.mouse.click()
    settle(app)
    w.bar.boards["white"].click()
    settle(app, 0.4)
    check("a board button in mouse mode draws again, on that board",
          w.page.name == "white" and not w.mouse_mode and host.grabs == 2 and items(w) == ["pen"],
          f"{w.page.name} {w.mouse_mode} {host.grabs}")
    key(w, Qt.Key.Key_W, "w")
    w.bar.mouse.click()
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
    w.bar.mouse.click()
    settle(app)
    check("the hint shows only the first time", not w.ink.toast.isVisible(), w.ink.toast.text())
    w.set_tool("arrow")
    w.set_colour("blue")
    settle(app, 0.4)
    check("two choices while the screen is pictured anew: one picture, and both count",
          host.grabs == 4 and (w.tool, w.colour) == ("arrow", "blue") and not w.mouse_mode,
          f"grabs {host.grabs}, {w.tool} {w.colour}")
    w.bar.mouse.click()
    settle(app)
    finished = []
    w.finished.connect(lambda: finished.append(True))
    w.bar.close_button.click()
    check("the close button ends draw mode from mouse mode too: the drawing and the bar go",
          finished == [True] and not w.bar.isVisible() and not w.ink.isVisible())
    settle(app)

    # recording: a video and a GIF (the frames are made-up pictures: the checks never read the real screen)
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
    w._rec_timer.setInterval(80)                             # the checks don't wait whole seconds for 3, 2, 1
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
    frames = rec.frames
    bar.tools["pen"].click()                                 # drawing again, while recording
    settle(app, 0.05)
    check("a pen draws again (on a new picture of the screen); meanwhile the recording keeps its last picture",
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

    # pictures of the tool bar in English and Uyghur (right to left)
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
                      "rec_saved_gif", "rec_failed", "rec_no_media", "draw_save_type", "picture_type_now"]
                   + [f"picture_{kind}{end}" for kind in pictures.TYPES for end in ("", "_short")]
                   if name not in tnotes.load_locales().get(lang, {})]
        check(f"every draw mode text is there in {lang}", not missing, ", ".join(missing))
        w.finish()
    for lang in ("ug", "tr", "ar", "nl"):
        missing = [name for name in tnotes.load_locales()["en"] if name not in tnotes.load_locales().get(lang, {})]
        check(f"every text is there in {lang}", not missing, ", ".join(missing))

    failed = [name for name, ok, _ in results if not ok]
    print()
    print("ALL PASSED" if not failed else f"{len(failed)} FAILED: {', '.join(failed)}")
    print(f"Pictures: {OUT}")
    return 1 if failed else 0


if __name__ == "__main__":
    result = main()
    if sys.platform == "darwin":       # (Python's clean-up after Qt and pyobjc can crash on a Mac: all is done here)
        sys.stdout.flush()
        os._exit(result)
    sys.exit(result)
