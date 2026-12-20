"""Draw mode for ET-Notes: draw on the screen, or on a white or black board, to show and explain something.

ET-Notes opens it with Ctrl+Alt+D, the pen button or the menu. It covers the screen under the mouse with a picture of
that screen, so a line never clicks anything underneath, and the drawing shows in screen sharing (Zoom, Teams, Meet)
and in recordings like any other window.
  - pens in six colours, a highlighter, a laser pointer whose line fades away, arrows, boxes, circles, an eraser
    (also: drag with the right mouse button); the mouse wheel makes lines thicker or thinner
  - W and K switch to a white or black board and back; each keeps its own drawing until draw mode ends
  - Ctrl+V pastes a picture (a screenshot made with Win+Shift+S, a copied picture, copied picture files), and picture
    files can be dragged in. The move tool moves them, a corner resizes them, Delete removes the chosen one.
  - Ctrl+C copies the page as one picture, Ctrl+S saves it: as a PNG, a JPG, or whichever of the two is smaller
    (right-click a save button to choose; pictures.py). Both also land in ET-Notes' Quick view. Ctrl+Z undoes; Esc
    ends draw mode
  - the area tool (S) picks one part of the page, to move and resize; then Copy and Save take only that part
  - the mouse button gives the normal mouse back, to click and type in other windows: the drawing stays over the
    real screen (a see-through window that lets every click through) and the bar stays. A pen, a colour or the draw
    shortcut draw again, on a new picture of the screen as it is then. The house button does the same and opens
    ET-Notes.
  - the record button makes a video of the screen (or of the area), the GIF button a GIF of up to 5 seconds, after
    3, 2, 1. On the screen page the mouse is given back first, so what moves on the screen is recorded, with the
    drawing over it; a pen draws on a new picture of the screen meanwhile, and the recording goes on. The bar is
    never in the recording (record.py does the recording).
The bar is a little window of its own, so it can still be clicked while the drawing lets the clicks through. It
isn't see-through (its round corners are a mask): Windows can keep only such windows out of recordings.
It knows nothing else about ET-Notes: the app (the host) gives it its texts, fonts, settings and the folder for
saved pictures, through host.t(), host.text_font(), host.settings, host.pictures_folder() and host.log(); copying
and saving a picture go through host.copy_picture() and host.save_picture() (which add it to Quick view); for
the mouse button host.screen_picture() (the screen as it is now), host.focus(), host.open_tnotes() and
host.shortcut_text(); for recording host.recorder() (ET-Notes' one record.Recorder, which outlives draw mode and
tells ET-Notes when a file is saved) and host.videos_folder().
"""
from __future__ import annotations

import functools
import math
import sys
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, QSizeF, QTimer, Qt, Signal
from PySide6.QtGui import (QActionGroup, QColor, QCursor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication,
                           QIcon, QImage, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap, QPolygonF,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QMenu, QToolButton, QToolTip, QWidget

import icons
import pictures
import record

IS_WINDOWS, IS_MAC = sys.platform == "win32", sys.platform == "darwin"

COLOURS = {"red": "#ff3b30", "yellow": "#ffcc00", "green": "#34c759", "blue": "#0a84ff", "white": "#ffffff",
           "black": "#16171c"}                                    # keys 1 to 6
TOOLS = {"pen": "P", "marker": "H", "laser": "L", "arrow": "A", "box": "R", "circle": "C", "eraser": "E",
         "move": "M", "crop": "S"}                                # the key of each tool; crop is the area tool
SHAPES = ("arrow", "box", "circle")
REMEMBERED_TOOLS = ("pen", "marker", "laser", "arrow", "box", "circle")   # the next draw mode starts with these
BOARDS = {"white": "#ffffff", "black": "#1b1c22"}                 # the black board in ET-Notes' own dark colour
SIZES = {"line": (4.0, 1.5, 40.0), "marker": (24.0, 8.0, 90.0), "eraser": (32.0, 10.0, 160.0)}   # start, min, max
MARKER_ALPHA = 0.5
LASER_FADE = 0.9                  # seconds a laser line stays
UNDO_LIMIT = 200
HANDLE = 6                        # half the size of the squares on a chosen picture's corners
GREY, WHITE, BLUE = "#c9cbd3", "#ffffff", "#0099ff"
GLYPH_FAMILIES = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]
GLYPHS = {"pen": "", "marker": "", "arrow": "", "box": "", "circle": "",
          "eraser": "", "move": "", "undo": "", "clear": "", "paste": "",
          "copy": "", "save": "", "close": ""}
GLYPHS["crop"] = ""         # Crop: the area tool
GLYPHS["mouse"] = ""        # Mouse: the normal mouse, for other windows
GLYPHS["home"] = ""         # Home: open ET-Notes
CROP_DIM = QColor(0, 0, 0, 115)   # how much darker the page gets around the area
STEP_ASIDE_MS = 150               # how long the drawing and the bar are away while the screen is pictured again
CROP_MIN = 8                      # the smallest area a corner or a side can make, in screen points
BAR_RADIUS = 12                   # the bar's round corners
REC_RED = "#ff3b30"               # the record button, and the frame around the area while it is recorded
COUNT_FROM = 3                    # 3, 2, 1, then recording starts
VK_ADD, VK_SUBTRACT, VK_OEM_PLUS, VK_OEM_MINUS = 0x6B, 0x6D, 0xBB, 0xBD


# ---------------------------------------------------------------- icons and cursors

@functools.lru_cache(maxsize=None)
def ui_font() -> QFont:
    return QFont("Segoe UI") if IS_WINDOWS else QFont()


def key_text(key: str) -> str:
    """A key in a tip: Ctrl+Z on Windows, ⌘Z on a Mac."""
    return key.replace("Ctrl+", "⌘") if IS_MAC else key


def on_top_everywhere(window: QWidget, top: bool = False) -> None:
    """A Mac: draw mode's windows go over the menu bar and the Dock, and stay when another app is in front (mouse
    mode). Qt sets a window's level when it shows it, so this runs just after (from showEvent)."""
    if IS_MAC:
        QTimer.singleShot(0, lambda: record.on_top_everywhere(window, top))


def glyph_family() -> str:
    families = set(QFontDatabase.families())
    return next((f for f in GLYPH_FAMILIES if f in families), "")


def icon_pixmap(name: str, px: int, colour: str, ring: bool = False) -> QPixmap:
    """One toolbar icon: a glyph of the Windows icon font, a colour, the laser dot or a board, on a 20 x 20 grid."""
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    s = px / 20.0
    if name in COLOURS:
        if ring:
            p.setPen(QPen(QColor(WHITE), 1.6 * s))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(1.2 * s, 1.2 * s, 17.6 * s, 17.6 * s))
        p.setPen(QPen(QColor("#6d707b"), max(1.0, 0.8 * s)))        # the black one shows on the dark bar too
        p.setBrush(QColor(COLOURS[name]))
        inset = 4.0 if ring else 3.0
        p.drawEllipse(QRectF(inset * s, inset * s, (20 - 2 * inset) * s, (20 - 2 * inset) * s))
    elif name == "laser":
        glow = QRadialGradient(QPointF(10 * s, 10 * s), 9 * s)
        glow.setColorAt(0.0, QColor(255, 235, 235))
        glow.setColorAt(0.3, QColor(255, 55, 55))
        glow.setColorAt(0.65, QColor(255, 40, 40, 110))
        glow.setColorAt(1.0, QColor(255, 40, 40, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QRectF(1 * s, 1 * s, 18 * s, 18 * s))
    elif name == "record":                       # a red dot in a ring
        p.setPen(QPen(QColor(colour), 1.5 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QRectF(2.2 * s, 2.2 * s, 15.6 * s, 15.6 * s))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(REC_RED))
        p.drawEllipse(QRectF(5.6 * s, 5.6 * s, 8.8 * s, 8.8 * s))
    elif name == "stop":                         # a red square
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(REC_RED))
        p.drawRoundedRect(QRectF(4.5 * s, 4.5 * s, 11 * s, 11 * s), 2 * s, 2 * s)
    elif name == "gif":                          # "GIF" in a frame
        box = QRectF(1.2 * s, 4.2 * s, 17.6 * s, 11.6 * s)
        p.setPen(QPen(QColor(colour), 1.3 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, 2.5 * s, 2.5 * s)
        font = ui_font()
        font.setPixelSize(max(6, round(7.6 * s)))
        font.setWeight(QFont.Weight.Bold)
        p.setFont(font)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, "GIF")
    elif name.startswith("board-"):
        p.setPen(QPen(QColor("#8a8d99"), max(1.0, 0.9 * s)))
        p.setBrush(QColor("#000000" if name == "board-black" else "#ffffff"))
        p.drawRoundedRect(QRectF(3 * s, 3.5 * s, 14 * s, 13 * s), 2 * s, 2 * s)
    else:
        font = QFont(glyph_family())
        font.setPixelSize(px if name != "arrow" else round(px * 0.9))
        p.setFont(font)
        p.setPen(QColor(colour))
        if name == "arrow":                       # the arrow tool draws arrows at any angle: show one going up
            p.translate(px / 2, px / 2)
            p.rotate(-45)
            p.translate(-px / 2, -px / 2)
        if glyph_family():
            p.drawText(QRectF(0, 0, px, px), Qt.AlignmentFlag.AlignCenter, GLYPHS[name])
        else:                                     # no Windows icon font (a Mac): the same icons, as drawings
            inset = px * (0.1 if name == "arrow" else 0.04)
            icons.paint(p, GLYPHS[name], QRectF(inset, inset, px - 2 * inset, px - 2 * inset), colour)
    p.end()
    return pixmap


@functools.lru_cache(maxsize=None)
def dimmed(pixmap: QPixmap) -> QPixmap:
    """A button that can't be clicked now (undo with nothing to undo, GIF while a video is recorded) is fainter."""
    faint = QPixmap(pixmap.size())
    faint.setDevicePixelRatio(pixmap.devicePixelRatio())
    faint.fill(Qt.GlobalColor.transparent)
    p = QPainter(faint)
    p.setOpacity(0.35)
    p.drawPixmap(0, 0, pixmap)
    p.end()
    return faint


def tool_icon(name: str) -> QIcon:
    """Grey, white under the mouse and when chosen, faint when it can't be clicked; a colour gets a ring when chosen.
    Sizes for 100 to 200 %."""
    icon = QIcon()
    for px in (20, 25, 30, 40):
        icon.addPixmap(icon_pixmap(name, px, GREY), QIcon.Mode.Normal, QIcon.State.Off)
        icon.addPixmap(dimmed(icon_pixmap(name, px, GREY)), QIcon.Mode.Disabled, QIcon.State.Off)
        icon.addPixmap(icon_pixmap(name, px, WHITE), QIcon.Mode.Active, QIcon.State.Off)
        for mode in (QIcon.Mode.Normal, QIcon.Mode.Active):
            icon.addPixmap(icon_pixmap(name, px, WHITE, ring=True), mode, QIcon.State.On)
    return icon


def cursor_pixmap(diameter: float, ratio: float) -> tuple[QPixmap, float]:
    size = math.ceil(max(6.0, min(120.0, diameter)) + 6)
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    return pixmap, size / 2


def dot_cursor(diameter: float, colour: QColor, ratio: float) -> QCursor:
    """The pen's tip: a dot as big as the line, with a light and a dark edge so it shows on any background."""
    pixmap, centre = cursor_pixmap(diameter, ratio)
    radius = max(6.0, min(120.0, diameter)) / 2
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(255, 255, 255, 220), 1.0))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(centre, centre), radius + 1.5, radius + 1.5)
    p.setPen(QPen(QColor(0, 0, 0, 170), 1.0))
    p.setBrush(colour)
    p.drawEllipse(QPointF(centre, centre), radius, radius)
    p.end()
    return QCursor(pixmap)                        # the hot spot is the middle


def ring_cursor(diameter: float, ratio: float) -> QCursor:
    """The eraser: a ring as big as what it rubs out."""
    pixmap, centre = cursor_pixmap(diameter, ratio)
    radius = max(6.0, min(120.0, diameter)) / 2
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(255, 255, 255, 60))
    p.setPen(QPen(QColor(0, 0, 0, 200), 2.5))
    p.drawEllipse(QPointF(centre, centre), radius, radius)
    p.setPen(QPen(QColor(255, 255, 255, 240), 1.2))
    p.drawEllipse(QPointF(centre, centre), radius, radius)
    p.end()
    return QCursor(pixmap)


def laser_cursor(ratio: float) -> QCursor:
    pixmap, centre = cursor_pixmap(20, ratio)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    glow = QRadialGradient(QPointF(centre, centre), 12)
    glow.setColorAt(0.0, QColor(255, 240, 240))
    glow.setColorAt(0.28, QColor(255, 50, 50))
    glow.setColorAt(0.6, QColor(255, 40, 40, 120))
    glow.setColorAt(1.0, QColor(255, 40, 40, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QPointF(centre, centre), 12, 12)
    p.end()
    return QCursor(pixmap)


# ---------------------------------------------------------------- what is drawn

def smooth_path(points: list[QPointF]) -> QPainterPath:
    """A soft line through the mouse positions: curves from the middle of one step to the middle of the next."""
    path = QPainterPath(points[0])
    if len(points) == 1:
        path.lineTo(points[0] + QPointF(0.01, 0))          # a click makes a dot
        return path
    for i in range(1, len(points) - 1):
        path.quadTo(points[i], (points[i] + points[i + 1]) * 0.5)
    path.lineTo(points[-1])
    return path


def stroke_shape(kind: str, points: list[QPointF], width: float) -> tuple[QPainterPath, QPolygonF | None]:
    """The line to draw, and for an arrow the head (a filled triangle)."""
    if kind in ("pen", "marker"):
        return smooth_path(points), None
    start, end = points[0], points[-1]
    path = QPainterPath()
    if kind == "box":
        path.addRect(QRectF(start, end).normalized())
        return path, None
    if kind == "circle":
        path.addEllipse(QRectF(start, end).normalized())
        return path, None
    dx, dy = end.x() - start.x(), end.y() - start.y()
    length = math.hypot(dx, dy)
    path.moveTo(start)
    if length < 1:
        path.lineTo(end + QPointF(0.01, 0))
        return path, None
    ux, uy = dx / length, dy / length
    head = min(max(12.0, width * 3.5), length * 0.6)
    half = head * 0.55
    base = QPointF(end.x() - ux * head, end.y() - uy * head)
    path.lineTo(QPointF(base.x() + ux * head * 0.3, base.y() + uy * head * 0.3))   # ends inside the head
    return path, QPolygonF([end, QPointF(base.x() - uy * half, base.y() + ux * half),
                            QPointF(base.x() + uy * half, base.y() - ux * half)])


def constrained(kind: str, start: QPointF, end: QPointF) -> QPointF:
    """With Shift: a square or a round circle, or an arrow at a multiple of 45 degrees."""
    dx, dy = end.x() - start.x(), end.y() - start.y()
    if kind == "arrow":
        length = math.hypot(dx, dy)
        angle = round(math.atan2(dy, dx) / (math.pi / 4)) * (math.pi / 4)
        return QPointF(start.x() + math.cos(angle) * length, start.y() + math.sin(angle) * length)
    side = max(abs(dx), abs(dy))
    return QPointF(start.x() + math.copysign(side, dx or 1), start.y() + math.copysign(side, dy or 1))


def paint_line(p: QPainter, kind: str, colour: QColor, width: float, path: QPainterPath,
               head: QPolygonF | None) -> None:
    colour = QColor(colour)
    if kind == "marker":
        colour.setAlphaF(MARKER_ALPHA)            # one path is filled once: where it crosses itself it stays light
    p.setPen(QPen(colour, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    if head is not None:
        p.setPen(QPen(colour, max(1.0, width * 0.6), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.setBrush(colour)
        p.drawPolygon(head)


class Stroke:
    """A finished line or shape: kind is pen, marker, arrow, box or circle."""
    __slots__ = ("kind", "colour", "width", "points", "path", "head", "bounds", "_outline", "_outline_for")

    def __init__(self, kind: str, colour: QColor, width: float, points: list[QPointF]):
        self.kind, self.colour, self.width, self.points = kind, QColor(colour), width, points
        self.path, self.head = stroke_shape(kind, points, width)
        margin = width / 2 + 2
        self.bounds = self.path.controlPointRect().adjusted(-margin, -margin, margin, margin)
        if self.head is not None:
            self.bounds = self.bounds.united(self.head.boundingRect().adjusted(-margin, -margin, margin, margin))
        self._outline: QPainterPath | None = None
        self._outline_for = -1.0

    def paint(self, p: QPainter) -> None:
        paint_line(p, self.kind, self.colour, self.width, self.path, self.head)

    def touches(self, point: QPointF, radius: float) -> bool:
        """True when the eraser, a circle around point, touches this line."""
        if not self.bounds.adjusted(-radius, -radius, radius, radius).contains(point):
            return False
        if self.head is not None and self.head.containsPoint(point, Qt.FillRule.OddEvenFill):
            return True
        if self._outline is None or self._outline_for != radius:
            stroker = QPainterPathStroker()
            stroker.setWidth(self.width + 2 * radius)
            stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
            stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            self._outline = stroker.createStroke(self.path)
            self._outline_for = radius
        return self._outline.contains(point)


class Picture:
    """A pasted picture: the image and where it is on the screen (in screen points)."""
    __slots__ = ("image", "rect")

    def __init__(self, image: QImage, rect: QRectF):
        self.image, self.rect = image, QRectF(rect)

    def paint(self, p: QPainter) -> None:
        p.drawImage(self.rect, self.image)


class Page:
    """The screen or a board: its background, what is drawn on it, and its own undo."""

    def __init__(self, name: str, background: QImage | QColor):
        self.name = name
        self.background = background
        self.items: list[Stroke | Picture] = []
        self.undo: list[list] = []
        self.redo: list[list] = []

    def snapshot(self) -> list:
        return [(item, QRectF(item.rect) if isinstance(item, Picture) else None) for item in self.items]

    def restore(self, snapshot: list) -> None:
        self.items = [item for item, _ in snapshot]
        for item, rect in snapshot:
            if rect is not None:
                item.rect = QRectF(rect)

    def remember(self) -> None:
        """Called before every change, so Ctrl+Z can bring the page back."""
        self.undo.append(self.snapshot())
        del self.undo[:-UNDO_LIMIT]
        self.redo.clear()


def corners(rect: QRectF) -> list[QPointF]:
    return [rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft()]


def pictures_from(mime) -> list[QImage]:
    """The pictures in a copy or a drop: picture files (from Explorer), or a picture itself (a screenshot)."""
    if mime is None:
        return []
    images = []
    if mime.hasUrls():
        for url in mime.urls()[:20]:
            if url.isLocalFile():
                image = QImage(url.toLocalFile())
                if not image.isNull():
                    images.append(image)
    if not images and mime.hasImage():
        data = mime.imageData()
        if isinstance(data, QPixmap):
            data = data.toImage()
        if isinstance(data, QImage) and not data.isNull():
            images.append(data)
    return images


def key_letter(event) -> str:
    """The letter or digit of a key, also with a Uyghur or Arabic keyboard layout: Windows' own key code is the
    Latin letter of that key there."""
    vk = event.nativeVirtualKey() if IS_WINDOWS else 0          # a Mac's key codes are different
    if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
        return chr(vk)
    if 0x61 <= vk <= 0x69:                        # the number pad
        return chr(vk - 0x30)
    key = event.key()
    key = key.value if hasattr(key, "value") else int(key)
    if 0x41 <= key <= 0x5A or 0x30 <= key <= 0x39:
        return chr(key)
    return ""


def short_path(path: Path) -> str:
    try:
        return str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)


# ---------------------------------------------------------------- the tool bar

class Toolbar(QFrame):
    """The bar at the top: ET-Notes, colours, the mouse and the tools, undo and clear, the boards, pictures,
    recording, close. It is a little window of its own, over the drawing: it stays (and can be clicked) when the
    mouse button lets the drawing window go. It never takes the keys from the window that has them. Its edges move
    it. While recording it is kept out of the recording."""

    def __init__(self, canvas: "DrawWindow"):
        super().__init__(canvas, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.canvas = canvas
        self.moved = False
        self._grab: QPointF | None = None
        self.setWindowTitle("ET-Notes - draw bar")
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)         # also in mouse mode, when it isn't active
        self.setObjectName("drawBar")
        self.setStyleSheet("QFrame#drawBar { background: transparent; border: none; }"     # painted in paintEvent
                           "QFrame#drawLine { background: #3a3b45; border: none; }"
                           "QToolButton[recording=\"true\"] { color: #ff6b61; font-weight: 600;"
                           " padding: 3px 8px 3px 6px; }")
        self.rec_state = ("", "", False, "")       # what the record buttons show: kind, time (or 3, 2, 1),
        #                                            saving, and draw mode's recording() then
        self.setCursor(Qt.CursorShape.SizeAllCursor)          # everything between the buttons moves the bar
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 5, 10, 5)
        row.setSpacing(1)
        self.grip = QLabel()
        self.grip.setPixmap(self._grip_pixmap())
        row.addWidget(self.grip)
        row.addSpacing(6)
        self.home = self._button("home", row=row)
        self.home.clicked.connect(lambda: canvas.go_home())
        self._line(row)

        self.colours: dict[str, QToolButton] = {}
        group = QButtonGroup(self)
        for name in COLOURS:
            button = self._button(name, checkable=True, row=row)
            button.clicked.connect(lambda checked=False, n=name: canvas.set_colour(n))
            group.addButton(button)
            self.colours[name] = button
        self._line(row)
        group = QButtonGroup(self)
        self.mouse = self._button("mouse", checkable=True, row=row)    # chosen instead of a tool in mouse mode
        self.mouse.clicked.connect(lambda: canvas.use_mouse())
        group.addButton(self.mouse)
        self.tools: dict[str, QToolButton] = {}
        for name in TOOLS:
            button = self._button(name, checkable=True, row=row)
            button.clicked.connect(lambda checked=False, n=name: canvas.set_tool(n))
            group.addButton(button)
            self.tools[name] = button
        self._line(row)
        self.undo = self._button("undo", row=row)
        self.undo.clicked.connect(canvas.undo)
        self.clear = self._button("clear", row=row)
        self.clear.clicked.connect(canvas.clear)
        self._line(row)
        self.boards: dict[str, QToolButton] = {}
        for name in BOARDS:
            button = self._button(f"board-{name}", checkable=True, row=row)
            button.clicked.connect(lambda checked=False, n=name: canvas.show_page(n))
            self.boards[name] = button
        self._line(row)
        self.paste = self._button("paste", row=row)
        self.paste.clicked.connect(canvas.paste)
        self.copy = self._button("copy", row=row)
        self.copy.clicked.connect(canvas.copy)
        self.save = self._button("save", row=row)
        self.save.clicked.connect(canvas.save)
        canvas.type_menu_on(self.save)
        self._line(row)
        self.record = self._button("record", row=row)
        self.record.clicked.connect(lambda: canvas.toggle_recording("video"))
        self.gif = self._button("gif", row=row)
        self.gif.clicked.connect(lambda: canvas.toggle_recording("gif"))
        font = ui_font()
        font.setPointSizeF(12.5 if IS_MAC else 9.5)       # a Mac's points are smaller
        font.setWeight(QFont.Weight.DemiBold)
        for button in (self.record, self.gif):
            button.setFont(font)
        self.timer_width = 34 + round(QFontMetricsF(font).horizontalAdvance("00:00")) + 16
        self._line(row)
        self.close_button = self._button("close", row=row)
        self.close_button.clicked.connect(canvas.finish)

    def showEvent(self, event):
        super().showEvent(event)
        on_top_everywhere(self, top=True)

    def _button(self, name: str, checkable: bool = False, row: QHBoxLayout | None = None) -> QToolButton:
        button = QToolButton(self)
        button.setIcon(tool_icon(name))
        button.setIconSize(QSize(20, 20))
        button.setFixedSize(34, 34)
        button.setAutoRaise(True)
        button.setCheckable(checkable)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)           # the keys stay with the drawing
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if row is not None:
            row.addWidget(button)
        return button

    def _line(self, row: QHBoxLayout) -> None:
        line = QFrame(self)
        line.setObjectName("drawLine")
        line.setFixedSize(1, 22)
        row.addSpacing(5)
        row.addWidget(line)
        row.addSpacing(5)

    @staticmethod
    def _grip_pixmap() -> QPixmap:
        pixmap = QPixmap(8, 18)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#6d707b"))
        for x in (2, 6):
            for y in (3, 9, 15):
                p.drawEllipse(QPointF(x, y), 1.3, 1.3)
        p.end()
        return pixmap

    def retranslate(self) -> None:
        t = self.canvas.host.t
        for number, (name, button) in enumerate(self.colours.items(), 1):
            button.setToolTip(f"{t('draw_' + name)}  ({number})")
        for name, button in self.tools.items():
            button.setToolTip(f"{t('draw_' + name)}  ({TOOLS[name]})")
        tips = [(self.undo, "draw_undo", "Ctrl+Z"), (self.clear, "draw_clear", "Delete"),
                (self.boards["white"], "draw_white_board", "W"), (self.boards["black"], "draw_black_board", "K"),
                (self.paste, "draw_paste", "Ctrl+V"), (self.copy, "draw_copy", "Ctrl+C"),
                (self.close_button, "draw_close", "Esc")]
        for button, name, key in tips:
            button.setToolTip(f"{t(name)}  ({key_text(key)})")
        self.save.setToolTip(self.canvas.save_tip())
        self.mouse.setToolTip(t("draw_mouse"))
        home_key = self.canvas.host.shortcut_text("shortcut")
        self.home.setToolTip(f"{t('draw_home')}  ({home_key})" if home_key else t("draw_home"))
        self.setToolTip(t("draw_grip"))
        kind = self.rec_state[0]
        state = self.canvas.recording()
        self.record.setToolTip(t("draw_record"))
        self.gif.setToolTip(t("draw_gif"))
        if state == "countdown":
            (self.record if kind == "video" else self.gif).setToolTip(t("draw_rec_cancel"))
        elif state:                                # recording: no tips (they would be in the recording)
            for widget in [self] + self.findChildren(QWidget):
                widget.setToolTip("")

    def show_recording(self, kind: str, text: str = "", busy: bool = False) -> None:
        """While recording (or counting down), the button of that kind is a stop button with the time (or 3, 2, 1)
        beside it, and the other one waits. kind "": both as usual again. The buttons under the mouse stay put."""
        state = (kind, text, busy, self.canvas.recording())
        if self.rec_state == state:
            return
        self.rec_state = state
        if state[3] == "recording":
            QToolTip.hideText()                    # a tip is a window of its own: it would be in the recording
        before = self.geometry()
        for name, button in (("video", self.record), ("gif", self.gif)):
            active = name == kind
            button.setIcon(tool_icon("stop" if active else ("record" if name == "video" else "gif")))
            button.setText(text if active else "")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if active
                                      else Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setFixedSize(self.timer_width if active else 34, 34)
            button.setEnabled(not kind or (active and not busy))
            if button.property("recording") != active:
                button.setProperty("recording", active)
                button.style().unpolish(button)
                button.style().polish(button)
        self.retranslate()
        self.adjustSize()
        if self.width() != before.width() and self.isVisible():
            rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
            self.move(before.right() + 1 - self.width() if rtl else before.x(), before.y())
            self.moved = True                      # it stays where it is now (not in the middle)
            self.place()

    def sync(self) -> None:
        """Shows what is chosen: the colour, the tool (or the mouse) and the board."""
        c = self.canvas
        self.colours[c.colour].setChecked(True)
        (self.mouse if c.mouse_mode else self.tools[c.tool]).setChecked(True)
        for name, button in self.boards.items():
            button.setChecked(c.page.name == name)
        self.undo.setEnabled(bool(c.page.undo))
        self.clear.setEnabled(bool(c.page.items))

    def paintEvent(self, event):
        """The dark bar and its edge; the mask cuts its corners round."""
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1b1c22"))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#3a3b45"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), BAR_RADIUS - 0.5, BAR_RADIUS - 0.5)
        p.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), BAR_RADIUS, BAR_RADIUS)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def place(self) -> None:
        """At the top in the middle of the drawing's screen, or where it was moved to (but never off that screen).
        The bar is a window of its own, so it is placed in desktop points."""
        self.adjustSize()
        area = self.canvas.geometry()
        if self.moved:
            x, y = self.x() - area.x(), self.y() - area.y()
        else:
            x, y = (area.width() - self.width()) // 2, 14
        x = max(0, min(x, area.width() - self.width()))
        y = max(0, min(y, area.height() - self.height()))
        self.move(area.x() + x, area.y() + y)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._grab = event.position()

    def mouseMoveEvent(self, event):
        if self._grab is not None:
            self.moved = True
            self.move(self.pos() + (event.position() - self._grab).toPoint())
            self.place()

    def mouseReleaseEvent(self, event):
        self._grab = None


class CropBar(QFrame):
    """The little bar next to the area: copy it, save it, or take the area away."""

    def __init__(self, canvas: "DrawWindow"):
        super().__init__(canvas)
        self.canvas = canvas
        self.setObjectName("cropBar")
        self.setStyleSheet("QFrame#cropBar { background: #1b1c22; border: 1px solid #3a3b45; border-radius: 10px; }"
                           "QToolButton { color: #e6e7ec; background: transparent; border: none;"
                           " border-radius: 7px; padding: 4px 9px; }"
                           "QToolButton:hover { background: #2c2d36; }")
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 3, 4, 3)
        row.setSpacing(2)
        t = canvas.host.t
        self.copy = self._button("copy", t("copy"), canvas.copy, row)
        self.save = self._button("save", t("save"), canvas.save, row)
        self.clear = self._button("close", "", lambda: canvas.set_crop(None), row)
        self.copy.setToolTip(f"{t('draw_copy')}  ({key_text('Ctrl+C')})")
        self.save.setToolTip(canvas.save_tip())
        canvas.type_menu_on(self.save)
        self.clear.setToolTip(f"{t('draw_crop_clear')}  (Esc)")
        self.hide()

    def _button(self, icon: str, text: str, action, row: QHBoxLayout) -> QToolButton:
        button = QToolButton(self)
        button.setIcon(tool_icon(icon))
        button.setIconSize(QSize(18, 18))
        if text:
            button.setText(text)
            button.setFont(self.canvas.host.text_font(text, 10))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)          # the keys stay with the drawing
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(action)
        row.addWidget(button)
        return button

    def place(self, crop: QRectF) -> None:
        """Under the area at its end (the right side; the left side in Uyghur and Arabic), else above it or inside."""
        self.adjustSize()
        parent = self.parentWidget()
        width, height = self.width(), self.height()
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        x = crop.left() if rtl else crop.right() - width
        y = crop.bottom() + 8
        if y + height > parent.height() - 4:
            y = crop.top() - height - 8
            if y < 4:
                y = crop.bottom() - height - 8
        x = max(4.0, min(x, parent.width() - width - 4.0))
        y = max(4.0, min(y, parent.height() - height - 4.0))
        self.move(round(x), round(y))

    # clicks between the buttons stay here: they don't draw on the page underneath
    def mousePressEvent(self, event):
        event.accept()

    def mouseMoveEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()


class InkWindow(QWidget):
    """Mouse mode: the drawing of the screen page alone, over the real screen. It is see-through, and every click and
    key goes through it to the windows underneath."""

    def __init__(self, canvas: "DrawWindow"):
        super().__init__(canvas, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.canvas = canvas
        self.setWindowTitle("ET-Notes - drawing")
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.layer: QImage | None = None
        self.toast = QLabel(self)
        self.toast.setObjectName("toast")
        self.toast.setWordWrap(True)
        self.toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast.hide)

    def showEvent(self, event):
        super().showEvent(event)
        on_top_everywhere(self)

    def refresh(self) -> None:
        self.layer = None
        self.update()

    def picture(self) -> QImage:
        """The drawing on a see-through page, as it shows."""
        ratio = self.devicePixelRatioF()
        wanted = QSize(round(self.width() * ratio), round(self.height() * ratio))
        if self.layer is None or self.layer.size() != wanted or self.layer.devicePixelRatio() != ratio:
            self.layer = self.canvas.render(self.canvas.pages["screen"], ratio, background=False)
        return self.layer

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawImage(QPointF(0, 0), self.picture())
        self.canvas.paint_record_frame(p)
        p.end()

    def show_toast(self, text: str, ms: int) -> None:
        if self.canvas.recording() in ("countdown", "recording"):
            return                                 # it would be in the recording
        self.toast.setText(text)
        self.toast.setFont(self.canvas.host.text_font(text, 10.5))
        self.toast.setMaximumWidth(min(720, max(240, self.width() - 80)))
        self.toast.adjustSize()
        self.toast.move((self.width() - self.toast.width()) // 2, self.height() - self.toast.height() - 48)
        self.toast.show()
        self._toast_timer.start(ms)


class Countdown(QWidget):
    """3, 2, 1 in the middle of what will be recorded. It is gone before recording starts."""
    SIZE = 132

    def __init__(self, canvas: "DrawWindow"):
        super().__init__(canvas, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setWindowTitle("ET-Notes - countdown")
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.number = 0

    def showEvent(self, event):
        super().showEvent(event)
        on_top_everywhere(self, top=True)

    def show_number(self, number: int, centre: QPoint) -> None:
        self.number = number
        self.move(centre - QPoint(self.SIZE // 2, self.SIZE // 2))
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setPen(QPen(QColor(REC_RED), 3))
        p.setBrush(QColor(27, 28, 34, 220))
        p.drawEllipse(QRectF(3, 3, self.SIZE - 6, self.SIZE - 6))
        font = ui_font()
        font.setPixelSize(64)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor(WHITE))
        p.drawText(QRectF(0, 0, self.SIZE, self.SIZE - 4), Qt.AlignmentFlag.AlignCenter, str(self.number))
        p.end()


# ---------------------------------------------------------------- the screen to draw on

class DrawWindow(QWidget):
    """The whole screen to draw on: a picture of the screen (or a board), the drawing, and the tool bar."""
    finished = Signal()

    def __init__(self, screen, shot: QPixmap | QImage, host, area: QRect | None = None):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.host = host
        self.setWindowTitle("ET-Notes - draw")
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if screen is not None:
            self.setScreen(screen)
        self.area = QRect(area if area is not None else screen.geometry())

        prefs = host.settings.get("draw")
        prefs = prefs if isinstance(prefs, dict) else {}
        self.tool = prefs.get("tool") if prefs.get("tool") in REMEMBERED_TOOLS else "pen"
        self.colour = prefs.get("colour") if prefs.get("colour") in COLOURS else "red"
        self.sizes: dict[str, float] = {}
        for kind, (start, low, high) in SIZES.items():
            value = prefs.get(kind)
            self.sizes[kind] = min(high, max(low, float(value))) if isinstance(value, (int, float)) else start

        self.pages = {"screen": Page("screen", QImage())}
        for name, colour in BOARDS.items():
            self.pages[name] = Page(name, QColor(colour))
        self.page = self.pages["screen"]
        self.shot_ratio = 1.0
        self.set_screen(shot)

        self.layer: QImage | None = None           # the background and every finished line, ready to show
        self.fast = False                          # quicker, rougher pictures while one is being dragged
        self.current: tuple | None = None          # the line being drawn: kind, colour, width, points
        self.erasing = False
        self._erase_saved = False
        self._last = QPointF()
        self.trail: list[tuple[QPointF | None, float]] = []     # the laser line: points and when they were made
        self._trail_rect = QRectF()
        self.laser_down = False
        self.selected: Picture | None = None
        self.hovered: Picture | None = None
        self.drag: tuple | None = None             # moving or resizing a picture: kind, corner, start, rect
        self._drag_saved = False
        self.saved: list[Path] = []
        self.type_menu: QMenu | None = None       # the picture type menu, while it is open
        self.crop: QRectF | None = None            # the area: the one part of the page that Copy and Save take
        self.crop_drag: tuple | None = None        # making, moving or resizing it: kind, start, rect, the area before
        self._crop_moved = False
        self._done = False
        self.mouse_mode = False                    # the normal mouse: this window is away, the ink window shows
        self._returning = False                    # on the way back from mouse mode (the screen is pictured again)
        self._then: list = []                      # what to do once drawing is back: the buttons that were clicked

        self.laser_timer = QTimer(self)
        self.laser_timer.setInterval(16)
        self.laser_timer.timeout.connect(self._laser_tick)
        self._return_timer = QTimer(self)
        self._return_timer.setSingleShot(True)
        self._return_timer.timeout.connect(self._back_to_drawing)
        self.recorder = host.recorder()            # ET-Notes' one recorder: it outlives draw mode
        self.rec_kind = ""                         # what this draw mode records: "video", "gif" or ""
        self.rec_count = 0                         # 3, 2, 1 before it starts
        self._rec_timer = QTimer(self)
        self._rec_timer.setInterval(1000)
        self._rec_timer.timeout.connect(self._count_down)
        self.bar = Toolbar(self)
        self.ink = InkWindow(self)
        self.crop_bar = CropBar(self)
        self.countdown = Countdown(self)
        self.recorder.changed.connect(self._recording_changed)
        self.toast = QLabel(self)
        self.toast.setObjectName("toast")
        self.toast.setWordWrap(True)
        self.toast.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast.hide)
        self.bar.retranslate()
        self.bar.sync()
        self.setGeometry(self.area)

    # ---- opening and closing
    def open(self, hint: bool = False) -> None:
        self.setGeometry(self.area)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self.update_cursor()
        self._show_own(self.bar)
        if hint:
            self.show_toast(self.host.t("draw_hint"), 9000)

    def _show_own(self, window: QWidget) -> None:
        """Shows the bar or the ink window, windows of their own, on this window's screen and over it."""
        if self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):     # the tests and the README pictures
            window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        if window is self.bar:
            window.place()
        else:
            window.setGeometry(self.geometry())
        window.show()
        window.raise_()

    def set_screen(self, shot: QPixmap | QImage) -> None:
        """The picture of the screen to draw on (at the start, and again after mouse mode)."""
        image = shot.toImage() if isinstance(shot, QPixmap) else QImage(shot)
        if image.isNull():                         # the screen couldn't be read (a locked screen): draw on black
            image = QImage(self.area.size(), QImage.Format.Format_RGB32)
            image.fill(QColor("#000000"))
        if image.width() != self.area.width() and self.area.width() > 0:
            image.setDevicePixelRatio(image.width() / self.area.width())    # the screen's real pixels
        self.shot_ratio = image.devicePixelRatio()
        self.pages["screen"].background = image
        self.layer = None

    def finish(self) -> None:
        """Esc, the close button and the shortcut end draw mode. The drawing goes; the choices are remembered."""
        if self._done:
            return
        self._done = True
        self.laser_timer.stop()
        self._return_timer.stop()
        if self.rec_kind:                          # a recording is saved (ET-Notes says where); 3, 2, 1 just stops
            self.recorder.cancel() if self.rec_count else self.recorder.stop()
            self._rec_timer.stop()
            self.countdown.hide()
            record.keep_out_of_recordings(self.bar, False)
        try:
            self.recorder.changed.disconnect(self._recording_changed)
        except (RuntimeError, TypeError):
            pass
        prefs = self.host.settings.get("draw")
        prefs = dict(prefs) if isinstance(prefs, dict) else {}
        if self.tool in REMEMBERED_TOOLS:
            prefs["tool"] = self.tool
        prefs.update(colour=self.colour, **{kind: round(size, 1) for kind, size in self.sizes.items()})
        self.host.settings.set("draw", prefs)
        self.ink.hide()
        self.bar.hide()
        self.hide()
        self.finished.emit()
        self.deleteLater()

    # ---- the mouse button: the normal mouse for other windows, and back to drawing
    def use_mouse(self, hint: bool = True) -> None:
        """Gives the normal mouse back, to click and type in other windows. The drawing of the screen stays over the
        real screen (it lets every click through) and the bar stays. The board's drawing waits for its board."""
        busy = self.current is not None or self.drag is not None or self.crop_drag is not None or self.erasing
        if self.mouse_mode or self._done or busy:
            self.bar.sync()                        # a click while a line is still being drawn changes nothing
            return
        if self.recording() == "recording":
            self.recorder.hold(0.25)               # this window goes, the ink window comes
        self.mouse_mode = True
        self.page = self.pages["screen"]
        self.selected = self.hovered = None
        self.trail.clear()
        self.laser_down = False
        self.laser_timer.stop()
        self.toast.hide()
        self.crop_bar.hide()                       # the area waits too: it is back when drawing is
        self.ink.refresh()
        self._show_own(self.ink)                   # the drawing shows over the real screen before this window goes
        self.hide()                                # and Windows gives the keys to the window under it again
        self.bar.raise_()
        self.bar.sync()
        prefs = self.host.settings.get("draw")
        prefs = dict(prefs) if isinstance(prefs, dict) else {}
        if hint and not prefs.get("mouse_hint"):  # the first time: how to draw again
            prefs["mouse_hint"] = True
            self.host.settings.set("draw", prefs)
            self.ink.show_toast(self.host.t("draw_mouse_hint", key=self.host.shortcut_text("draw_shortcut")), 7000)

    def go_home(self) -> None:
        """The house button: ET-Notes opens; the drawing and the bar stay, with the normal mouse."""
        self.use_mouse(hint=False)
        if self.mouse_mode:
            self.host.open_tnotes()

    def draw_again(self, then=None, wait_ms: int = STEP_ASIDE_MS) -> None:
        """From mouse mode back to drawing: the drawing and the bar step aside for a moment, the screen is pictured
        again as it is now, and the drawing goes on over it. `then` runs after that (the button that was clicked;
        buttons clicked while stepping aside all count, in turn)."""
        if self._done:
            return
        if not self.mouse_mode:
            if then is not None:
                then()
            return
        if then is not None:
            self._then.append(then)
        if self._returning:
            return
        self._returning = True
        if self.recording() == "recording":        # the recording keeps its last picture meanwhile
            self.recorder.hold(wait_ms / 1000 + 0.35)
        self.ink.toast.hide()                      # the hint was for that time only
        self.ink.hide()
        self.bar.hide()
        self._return_timer.start(wait_ms)

    def _back_to_drawing(self) -> None:
        self._returning = False
        if self._done or not self.mouse_mode:
            return
        self.set_screen(self.host.screen_picture(self))
        self.mouse_mode = False
        self.open()
        self.host.focus(self)
        if self.crop is not None:
            self.set_crop(self.crop)               # the area and its bar, on the new picture
        pending, self._then = self._then, []
        for then in pending:
            then()
        self.bar.sync()

    def closeEvent(self, event):                   # Alt+F4
        event.accept()
        self.finish()

    # ---- painting
    def rebuild(self) -> None:
        """Draws everything again (after undo, erasing, moving a picture or another page)."""
        self.layer = None
        self.update()
        if self.mouse_mode:
            self.ink.refresh()                     # undo and clear also work in mouse mode
        self.bar.sync()

    def render(self, page: Page, ratio: float, background: bool = True) -> QImage:
        """The page as a picture; without its background: only the drawing, on a see-through page (mouse mode)."""
        size = self.size()
        image = QImage(max(1, round(size.width() * ratio)), max(1, round(size.height() * ratio)),
                       QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        if not background:
            image.fill(Qt.GlobalColor.transparent)
        elif isinstance(page.background, QColor):
            image.fill(page.background)
        p = QPainter(image)
        if background and isinstance(page.background, QImage):
            p.drawImage(QRectF(0, 0, size.width(), size.height()), page.background)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, not self.fast)
        for item in page.items:
            item.paint(p)
        p.end()
        return image

    def picture(self) -> QImage:
        """The page as one picture, at the screen's real resolution: what Copy and Save give. With an area, only
        that part of it."""
        image = self.render(self.page, self.shot_ratio)
        image.setDevicePixelRatio(1.0)
        if self.crop is not None:
            r = self.shot_ratio
            part = QRect(round(self.crop.x() * r), round(self.crop.y() * r), round(self.crop.width() * r),
                         round(self.crop.height() * r)).intersected(image.rect())
            if not part.isEmpty():
                image = image.copy(part)
        return image

    def paintEvent(self, event):
        ratio = self.devicePixelRatioF()
        wanted = QSize(round(self.width() * ratio), round(self.height() * ratio))
        if self.layer is None or self.layer.size() != wanted or self.layer.devicePixelRatio() != ratio:
            self.layer = self.render(self.page, ratio)
        p = QPainter(self)
        p.drawImage(QPointF(0, 0), self.layer)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.current is not None:
            kind, colour, width, points = self.current
            paint_line(p, kind, colour, width, *stroke_shape(kind, points, width))
        if self.tool == "move":
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.hovered is not None and self.hovered is not self.selected:
                p.setPen(QPen(QColor(BLUE), 1.5, Qt.PenStyle.DashLine))
                p.drawRect(self.hovered.rect)
            if self.selected is not None:
                p.setPen(QPen(QColor(BLUE), 1.5))
                p.drawRect(self.selected.rect)
                p.setBrush(QColor(WHITE))
                for corner in corners(self.selected.rect):
                    p.drawRect(QRectF(corner.x() - HANDLE, corner.y() - HANDLE, 2 * HANDLE, 2 * HANDLE))
        if self.trail:
            self._paint_trail(p)
        if self.crop is not None:
            self._paint_crop(p)
        p.end()

    def _paint_trail(self, p: QPainter) -> None:
        """The laser line: a red glow that fades out. Parts of about the same age are drawn as one line, so the
        see-through glow doesn't make beads where the steps meet."""
        now = time.monotonic()
        runs: list[tuple[float, QPainterPath]] = []
        previous = None
        for point, moment in self.trail:
            if point is None or previous is None:
                previous = point
                continue
            life = 1.0 - (now - moment) / LASER_FADE
            if life > 0:
                level = math.ceil(life * 8) / 8
                if not runs or runs[-1][0] != level:
                    runs.append((level, QPainterPath(previous)))
                runs[-1][1].lineTo(point)
            previous = point
        self._trail_rect = QRectF()
        for level, path in runs:
            for width, alpha, colour in ((16, 0.16, (255, 40, 40)), (8, 0.4, (255, 45, 45)), (3, 1.0, (255, 225, 225))):
                c = QColor(*colour)
                c.setAlphaF(alpha * level)
                p.setPen(QPen(c, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawPath(path)
            self._trail_rect = self._trail_rect.united(path.controlPointRect())

    def _paint_crop(self, p: QPainter) -> None:
        """The area: everything around it darker, and a white frame. With the area tool also the handles on its
        corners and sides, and its size in the screen's real pixels."""
        r = self.crop
        width, height = float(self.width()), float(self.height())
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)      # the area is on whole pixels: no seams
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(CROP_DIM)
        for part in (QRectF(0, 0, width, r.top()), QRectF(0, r.bottom(), width, height - r.bottom()),
                     QRectF(0, r.top(), r.left(), r.height()),
                     QRectF(r.right(), r.top(), width - r.right(), r.height())):
            if part.width() > 0 and part.height() > 0:
                p.drawRect(part)
        if self.recording() in ("countdown", "recording"):
            p.restore()
            self.paint_record_frame(p)             # no white frame and no handles: they would be in it
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 150), 3.0))
        p.drawRect(r)
        p.setPen(QPen(QColor(WHITE), 1.4))
        p.drawRect(r)
        if self.tool == "crop" or self.crop_drag is not None:
            p.setPen(QPen(QColor(BLUE), 1.5))
            p.setBrush(QColor(WHITE))
            centre = r.center()
            for point in corners(r) + [QPointF(centre.x(), r.top()), QPointF(r.right(), centre.y()),
                                       QPointF(centre.x(), r.bottom()), QPointF(r.left(), centre.y())]:
                p.drawRect(QRectF(point.x() - HANDLE + 1, point.y() - HANDLE + 1, 2 * HANDLE - 2, 2 * HANDLE - 2))
            text = f"{round(r.width() * self.shot_ratio)} × {round(r.height() * self.shot_ratio)}"
            font = ui_font()
            font.setPixelSize(12)
            metrics = QFontMetricsF(font)
            label = QRectF(0, 0, metrics.horizontalAdvance(text) + 14, metrics.height() + 6)
            label.moveBottomLeft(r.topLeft() + QPointF(0, -8))
            if label.top() < 2:                                       # no room above: just inside the corner
                label.moveTopLeft(r.topLeft() + QPointF(10, 10))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(27, 28, 34, 230))
            p.drawRoundedRect(label, 5, 5)
            p.setFont(font)
            p.setPen(QColor(WHITE))
            p.setLayoutDirection(Qt.LayoutDirection.LeftToRight)     # "400 × 300", also in Uyghur and Arabic
            p.drawText(label, Qt.AlignmentFlag.AlignCenter, text)
        p.restore()

    def paint_record_frame(self, p: QPainter) -> None:
        """While the area is recorded (and during 3, 2, 1): a red frame just outside it, so it isn't recorded."""
        if self.crop is None or self.recording() not in ("countdown", "recording"):
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(QPen(QColor(REC_RED), 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(self.crop.adjusted(-2, -2, 2, 2))
        p.restore()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layer = None
        self.bar.place()
        self._place_toast()
        if self.crop is not None:
            self.set_crop(self.crop)               # still inside the window, with its bar next to it

    def showEvent(self, event):
        super().showEvent(event)
        self.layer = None
        self.bar.place()
        self.update_cursor()
        on_top_everywhere(self)

    # ---- messages
    def show_toast(self, text: str, ms: int = 2600) -> None:
        if self.recording() in ("countdown", "recording"):
            return                                 # it would be in the recording
        self.toast.setText(text)
        self.toast.setFont(self.host.text_font(text, 10.5))
        self.toast.setMaximumWidth(min(720, max(240, self.width() - 80)))
        self.toast.adjustSize()
        self._place_toast()
        self.toast.raise_()
        self.toast.show()
        self._toast_timer.start(ms)

    def _place_toast(self) -> None:
        self.toast.move((self.width() - self.toast.width()) // 2, self.height() - self.toast.height() - 48)

    def notify(self, text: str, ms: int = 6000) -> None:
        """A message from ET-Notes (a recording was saved), where it can be seen now."""
        if self.mouse_mode:
            self.ink.show_toast(text, ms)
        else:
            self.show_toast(text, ms)

    # ---- choices
    def size_kind(self) -> str | None:
        return {"marker": "marker", "eraser": "eraser"}.get(self.tool, None if self.tool in ("laser", "move", "crop")
                                                            else "line")

    def colour_value(self) -> QColor:
        return QColor(COLOURS[self.colour])

    def set_tool(self, name: str) -> None:
        if self.mouse_mode:                        # a tool in mouse mode means drawing again
            self.draw_again(lambda: self.set_tool(name))
            return
        if name not in TOOLS or self.current is not None or self.drag is not None or self.crop_drag is not None:
            return
        self.tool = name
        if name != "move":
            self.selected = self.hovered = None
        self.update()                              # the area's handles show with the area tool only
        self.bar.sync()
        self.update_cursor()
        if name == "crop" and self.crop is None:
            self.show_toast(self.host.t("draw_crop_hint"), 5000)

    def set_colour(self, name: str) -> None:
        if self.mouse_mode:
            self.draw_again(lambda: self.set_colour(name))
            return
        if name not in COLOURS:
            return
        self.colour = name
        if self.tool in ("eraser", "move", "laser", "crop"):
            self.set_tool("pen")                   # choosing a colour means drawing
        self.bar.sync()
        self.update_cursor()

    def change_size(self, steps: float) -> None:
        kind = self.size_kind()
        if kind is None or not steps:
            return
        _, low, high = SIZES[kind]
        self.sizes[kind] = min(high, max(low, self.sizes[kind] * 1.2 ** steps))
        self.update_cursor()

    def show_page(self, name: str) -> None:
        """W, K and the board buttons: the white or black board, and back to the screen with the same key."""
        if self.mouse_mode:
            self.draw_again(lambda: self.show_page(name))
            return
        if name == self.page.name:
            name = "screen"
        if name not in self.pages or self.current is not None:
            return
        self.page = self.pages[name]
        self.selected = self.hovered = None
        self.drag = None
        if self.crop_drag is not None:             # the area stays (on every page), as it is now
            self.set_crop(self.crop)
        self.trail.clear()
        if name == "black" and self.colour == "black":
            self.colour = "white"
        elif name == "white" and self.colour == "white":
            self.colour = "black"
        self.rebuild()
        self.update_cursor()

    def update_cursor(self) -> None:
        ratio = self.devicePixelRatioF()
        if self.tool in ("pen", "marker"):
            colour = self.colour_value()
            if self.tool == "marker":
                colour.setAlphaF(0.55)
            self.setCursor(dot_cursor(self.sizes["marker" if self.tool == "marker" else "line"], colour, ratio))
        elif self.tool in SHAPES or self.tool == "crop":
            self.setCursor(Qt.CursorShape.CrossCursor)
        elif self.tool == "eraser":
            self.setCursor(ring_cursor(self.sizes["eraser"], ratio))
        elif self.tool == "laser":
            self.setCursor(laser_cursor(ratio))
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    # ---- undo, clear, delete
    def undo(self) -> None:
        self._step(self.page.undo, self.page.redo)

    def redo(self) -> None:
        self._step(self.page.redo, self.page.undo)

    def _step(self, source: list, target: list) -> None:
        if not source or self.current is not None or self.drag is not None:
            return
        target.append(self.page.snapshot())
        self.page.restore(source.pop())
        if self.selected not in self.page.items:
            self.selected = None
        self.hovered = None
        self.rebuild()

    def clear(self) -> None:
        if not self.page.items:
            return
        self.page.remember()
        self.page.items = []
        self.selected = self.hovered = None
        self.rebuild()

    def delete(self) -> None:
        """Delete: the chosen picture, or everything on the page when no picture is chosen (Ctrl+Z brings it back)."""
        if self.selected is not None and self.selected in self.page.items:
            self.page.remember()
            self.page.items.remove(self.selected)
            self.selected = self.hovered = None
            self.rebuild()
        else:
            self.clear()

    # ---- pictures
    def paste(self) -> None:
        if self.mouse_mode:
            self.draw_again(self.paste)
            return
        images = pictures_from(QGuiApplication.clipboard().mimeData())
        if images:
            self.add_pictures(images)
        else:
            self.show_toast(self.host.t("draw_no_picture"), 4500)

    def add_pictures(self, images: list[QImage], centre: QPointF | None = None) -> None:
        """New pictures go in the middle (or where they were dropped), as big as on the screen they came from but at
        most 80 % of this one. The last one is chosen, with the move tool, so it can be placed right away."""
        ratio = self.devicePixelRatioF()
        area = QRectF(self.rect())
        limit = QSizeF(area.width() * 0.8, area.height() * 0.8)
        largest = QSize(round(area.width() * ratio * 1.5), round(area.height() * ratio * 1.5))
        centre = centre if centre is not None else area.center()
        self.set_tool("move")
        self.page.remember()
        picture = None
        for number, image in enumerate(images):
            if image.width() > largest.width() or image.height() > largest.height():
                image = image.scaled(largest, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
            image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(1.0)
            size = QSizeF(image.width() / ratio, image.height() / ratio)
            if size.width() > limit.width() or size.height() > limit.height():
                size = size.scaled(limit, Qt.AspectRatioMode.KeepAspectRatio)
            rect = QRectF(QPointF(0, 0), size)
            rect.moveCenter(centre + QPointF(24 * number, 24 * number))
            picture = Picture(image, rect)
            self.page.items.append(picture)
        self.selected = picture
        self.rebuild()

    def picture_at(self, point: QPointF) -> Picture | None:
        for item in reversed(self.page.items):
            if isinstance(item, Picture) and item.rect.contains(point):
                return item
        return None

    def corner_at(self, point: QPointF) -> int | None:
        if self.selected is None:
            return None
        for number, corner in enumerate(corners(self.selected.rect)):
            if abs(point.x() - corner.x()) <= HANDLE + 3 and abs(point.y() - corner.y()) <= HANDLE + 3:
                return number
        return None

    def _hover(self, point: QPointF) -> None:
        corner = self.corner_at(point)
        hovered = self.picture_at(point)
        if corner is not None:
            self.setCursor(Qt.CursorShape.SizeFDiagCursor if corner in (0, 2) else Qt.CursorShape.SizeBDiagCursor)
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor if hovered else Qt.CursorShape.ArrowCursor)
        if hovered is not self.hovered:
            self.hovered = hovered
            self.update()

    def _press_move(self, point: QPointF) -> None:
        corner = self.corner_at(point)
        if corner is not None:
            self.drag = ("resize", corner, point, QRectF(self.selected.rect))
        else:
            self.selected = self.picture_at(point)
            self.drag = ("move", None, point, QRectF(self.selected.rect)) if self.selected else None
            if self.selected:
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self._drag_saved = False
        self.update()

    def _drag_to(self, point: QPointF) -> None:
        kind, corner, start, rect = self.drag
        if not self._drag_saved:
            if (point - start).manhattanLength() < 2:
                return
            self.page.remember()
            self._drag_saved = True
        if kind == "move":
            self.selected.rect = rect.translated(point - start)
        else:                                      # a corner: the picture keeps its shape, the other corner stays
            fixed = corners(rect)[(corner + 2) % 4]
            scale = max(abs(point.x() - fixed.x()) / max(1.0, rect.width()),
                        abs(point.y() - fixed.y()) / max(1.0, rect.height()))
            scale = max(scale, 16 / max(1.0, min(rect.width(), rect.height())))
            width, height = rect.width() * scale, rect.height() * scale
            x = fixed.x() - width if corner in (0, 3) else fixed.x()
            y = fixed.y() - height if corner in (0, 1) else fixed.y()
            self.selected.rect = QRectF(x, y, width, height)
        self.fast = True
        self.rebuild()

    # ---- the area: one part of the page for Copy and Save
    def set_crop(self, rect: QRectF | None) -> None:
        """The part of the page that Copy and Save take; None: the whole page. Its little bar shows next to it."""
        self.crop_drag = None
        self.crop = self._snap(rect) if rect is not None else None
        if self.crop is not None and self.crop.isEmpty():
            self.crop = None
        if self.crop is None or self.recording():
            self.crop_bar.hide()                   # (while recording it would be in the recording)
        else:
            self.crop_bar.place(self.crop)
            self.crop_bar.show()
            self.crop_bar.raise_()
        self.update()

    def _snap(self, rect: QRectF) -> QRectF:
        """On whole pixels of the screen picture (so a copy has sharp edges), and inside the window."""
        r = self.shot_ratio or 1.0
        rect = rect.normalized().intersected(QRectF(self.rect()))
        if rect.isEmpty():
            return QRectF()
        left, top = math.floor(rect.left() * r + 1e-6) / r, math.floor(rect.top() * r + 1e-6) / r
        right, bottom = math.ceil(rect.right() * r - 1e-6) / r, math.ceil(rect.bottom() * r - 1e-6) / r
        return QRectF(QPointF(left, top), QPointF(right, bottom))

    def crop_part_at(self, point: QPointF) -> str | None:
        """What of the area is under the mouse: a corner ("tl", "br" ...), a side ("l", "t" ...), "inside" or None."""
        r = self.crop
        grab = HANDLE + 3
        if r is None or not r.adjusted(-grab, -grab, grab, grab).contains(point):
            return None
        x, y = point.x(), point.y()
        left, right, top, bottom = abs(x - r.left()), abs(x - r.right()), abs(y - r.top()), abs(y - r.bottom())
        side = ("l" if left <= right else "r") if min(left, right) <= grab else ""
        level = ("t" if top <= bottom else "b") if min(top, bottom) <= grab else ""
        return (level + side) or "inside"

    def _hover_crop(self, point: QPointF) -> None:
        shapes = {"tl": Qt.CursorShape.SizeFDiagCursor, "br": Qt.CursorShape.SizeFDiagCursor,
                  "tr": Qt.CursorShape.SizeBDiagCursor, "bl": Qt.CursorShape.SizeBDiagCursor,
                  "l": Qt.CursorShape.SizeHorCursor, "r": Qt.CursorShape.SizeHorCursor,
                  "t": Qt.CursorShape.SizeVerCursor, "b": Qt.CursorShape.SizeVerCursor,
                  "inside": Qt.CursorShape.SizeAllCursor}
        self.setCursor(shapes.get(self.crop_part_at(point), Qt.CursorShape.CrossCursor))

    def _press_crop(self, point: QPointF) -> None:
        """Inside the area moves it, a corner or a side resizes it, anywhere else makes a new one (not while it is
        recorded)."""
        if self.recording():
            return
        part = self.crop_part_at(point)
        before = QRectF(self.crop) if self.crop is not None else None
        self.crop_drag = (part or "new", point, before if part else None, before)
        self._crop_moved = False
        self.crop_bar.hide()

    def _crop_drag_to(self, point: QPointF) -> None:
        kind, start, rect, _ = self.crop_drag
        bounds = QRectF(self.rect())
        point = QPointF(min(max(point.x(), 0.0), bounds.width()), min(max(point.y(), 0.0), bounds.height()))
        if kind == "new":
            if not self._crop_moved and (point - start).manhattanLength() < 4:
                return
            new = QRectF(start, point).normalized()
        elif kind == "inside":
            new = rect.translated(point - start)
            new.moveTo(min(max(new.x(), 0.0), bounds.width() - new.width()),
                       min(max(new.y(), 0.0), bounds.height() - new.height()))
        else:
            left, top, right, bottom = rect.left(), rect.top(), rect.right(), rect.bottom()
            left = point.x() if "l" in kind else left
            right = point.x() if "r" in kind else right
            top = point.y() if "t" in kind else top
            bottom = point.y() if "b" in kind else bottom
            new = QRectF(QPointF(left, top), QPointF(right, bottom)).normalized()
            if new.width() < CROP_MIN or new.height() < CROP_MIN:
                return
        self._crop_moved = True
        snapped = self._snap(new)
        self.crop = None if snapped.isEmpty() else snapped
        self.update()

    def _finish_crop_drag(self, point: QPointF) -> None:
        kind = self.crop_drag[0]
        if kind == "new" and not self._crop_moved:
            self.set_crop(None)                    # a click beside the area takes it away
        elif self.crop is None or self.crop.width() < 4 or self.crop.height() < 4:
            self.set_crop(None)
        else:
            self.set_crop(self.crop)
        self._hover_crop(point)

    # ---- the eraser
    def _start_erasing(self, point: QPointF) -> None:
        self.erasing = True
        self._erase_saved = False
        self._last = point
        self._erase_along(point, point)

    def _erase_along(self, start: QPointF, end: QPointF) -> None:
        """Rubs out every line the eraser touches on its way from start to end."""
        radius = self.sizes["eraser"] / 2
        steps = max(1, math.ceil(math.hypot(end.x() - start.x(), end.y() - start.y()) / max(2.0, radius / 2)))
        lines = [item for item in self.page.items if isinstance(item, Stroke)]
        hit: set[int] = set()
        for step in range(steps + 1):
            point = start + (end - start) * (step / steps)
            for line in lines:
                if id(line) not in hit and line.touches(point, radius):
                    hit.add(id(line))
        if hit:
            if not self._erase_saved:
                self.page.remember()
                self._erase_saved = True
            self.page.items = [item for item in self.page.items if id(item) not in hit]
            self.rebuild()

    # ---- the laser
    def _laser_tick(self) -> None:
        now = time.monotonic()
        before = QRectF(self._trail_rect)
        self.trail = [(point, moment) for point, moment in self.trail if now - moment < LASER_FADE]
        while self.trail and self.trail[0][0] is None:
            self.trail.pop(0)
        if not self.trail and not self.laser_down:
            self.laser_timer.stop()
        points = [point for point, _ in self.trail if point is not None]
        rect = before
        if points:
            xs, ys = [pt.x() for pt in points], [pt.y() for pt in points]
            rect = rect.united(QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)))
        self.update(rect.adjusted(-12, -12, 12, 12).toAlignedRect())

    # ---- the mouse
    def mousePressEvent(self, event):
        point = event.position()
        button = event.button()
        if self.toast.isVisible():                     # a message never stays in the way of drawing
            self.toast.hide()
        if button == Qt.MouseButton.RightButton and self.tool != "move" and self.current is None \
                and self.crop_drag is None:
            self._start_erasing(point)                # the right button rubs out, whatever the tool
            return
        if button != Qt.MouseButton.LeftButton or self.erasing or self.crop_drag is not None:
            return
        if self.tool == "move":
            self._press_move(point)
        elif self.tool == "crop":
            self._press_crop(point)
        elif self.tool == "eraser":
            self._start_erasing(point)
        elif self.tool == "laser":
            self.laser_down = True
            self.trail.append((point, time.monotonic()))
            self.laser_timer.start()
        else:
            width = self.sizes["marker" if self.tool == "marker" else "line"]
            points = [point, point] if self.tool in SHAPES else [point]
            self.current = (self.tool, self.colour_value(), width, points)
            self.update(self._live_rect())

    def mouseDoubleClickEvent(self, event):       # a quick second click is still a click (a dot, a new line)
        self.mousePressEvent(event)

    def mouseMoveEvent(self, event):
        point = event.position()
        if self.current is not None:
            kind, _, _, points = self.current
            before = self._live_rect()
            if kind in SHAPES:
                shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                points[1] = constrained(kind, points[0], point) if shift else point
            else:
                if (point - points[-1]).manhattanLength() < 1.5:
                    return
                points.append(point)
            self.update(before.united(self._live_rect()))
        elif self.erasing:
            self._erase_along(self._last, point)
            self._last = point
        elif self.laser_down:
            self.trail.append((point, time.monotonic()))
        elif self.crop_drag is not None:
            self._crop_drag_to(point)
        elif self.drag is not None:
            self._drag_to(point)
        elif self.tool == "move":
            self._hover(point)
        elif self.tool == "crop":
            self._hover_crop(point)

    def mouseReleaseEvent(self, event):
        button = event.button()
        if self.current is not None and button == Qt.MouseButton.LeftButton:
            self._finish_line()
        elif self.erasing:
            self.erasing = False
        elif self.laser_down and button == Qt.MouseButton.LeftButton:
            self.laser_down = False
            self.trail.append((None, time.monotonic()))     # the next press starts a new line
        elif self.crop_drag is not None and button == Qt.MouseButton.LeftButton:
            self._finish_crop_drag(event.position())
        elif self.drag is not None and button == Qt.MouseButton.LeftButton:
            self.drag = None
            if self.fast:
                self.fast = False
                self.rebuild()
            self._hover(event.position())

    def _live_rect(self) -> QRect:
        """Where the line being drawn changed: the last steps of a pen line, or the whole shape."""
        kind, _, width, points = self.current
        if kind in ("pen", "marker"):
            tail = points[-4:]
            xs, ys = [pt.x() for pt in tail], [pt.y() for pt in tail]
            rect = QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
        else:
            path, head = stroke_shape(kind, points, width)
            rect = path.controlPointRect()
            if head is not None:
                rect = rect.united(head.boundingRect())
        margin = width / 2 + 4 + (width * 0.6 if kind == "arrow" else 0)
        return rect.adjusted(-margin, -margin, margin, margin).toAlignedRect()

    def _finish_line(self) -> None:
        kind, colour, width, points = self.current
        rect = self._live_rect()
        self.current = None
        if kind in SHAPES and (points[1] - points[0]).manhattanLength() < 4:
            self.update(rect)                      # a click without dragging: no shape
            return
        stroke = Stroke(kind, colour, width, list(points))
        self.page.remember()
        self.page.items.append(stroke)
        if self.layer is not None:                 # add it to what is ready, instead of drawing everything again
            p = QPainter(self.layer)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            stroke.paint(p)
            p.end()
        self.update(stroke.bounds.toAlignedRect().united(rect))
        self.bar.sync()

    def wheelEvent(self, event):
        self.change_size(event.angleDelta().y() / 120)

    # ---- the keyboard
    def keyPressEvent(self, event):
        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        alt = bool(mods & Qt.KeyboardModifier.AltModifier)
        letter = key_letter(event)
        vk = event.nativeVirtualKey() if IS_WINDOWS else 0
        if key == Qt.Key.Key_Escape:
            self.escape()
        elif ctrl and letter == "Z":
            self.redo() if shift else self.undo()
        elif ctrl and letter == "Y":
            self.redo()
        elif ctrl and letter == "C":
            self.copy()
        elif ctrl and letter == "S":
            self.save()
        elif ctrl and letter == "V":
            self.paste()
        elif key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete()
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal) or vk in (VK_ADD, VK_OEM_PLUS):
            self.change_size(1)
        elif key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore) or vk in (VK_SUBTRACT, VK_OEM_MINUS):
            self.change_size(-1)
        elif letter and not (ctrl or alt):
            tools = {key_: name for name, key_ in TOOLS.items()}
            if letter in tools:
                self.set_tool(tools[letter])
            elif letter.isdigit() and 1 <= int(letter) <= len(COLOURS):
                self.set_colour(list(COLOURS)[int(letter) - 1])
            elif letter == "W":
                self.show_page("white")
            elif letter == "K":
                self.show_page("black")
            else:
                super().keyPressEvent(event)
        else:
            super().keyPressEvent(event)

    def escape(self) -> None:
        """Esc stops what is going on first (a line, a change of the area, a recording, a chosen picture, the area);
        with nothing going on it ends draw mode."""
        if self.current is not None:
            self.update(self._live_rect())
            self.current = None
        elif self.crop_drag is not None:
            self.set_crop(self.crop_drag[3])       # the area as it was before this drag
        elif self.recording() in ("countdown", "recording"):
            self.toggle_recording(self.rec_kind)   # stops (and saves) the recording, or the 3, 2, 1
        elif self.selected is not None and self.drag is None:
            self.selected = None
            self.update()
        elif self.crop is not None and self.drag is None:
            self.set_crop(None)
        elif self.drag is None and not self.erasing:
            self.finish()

    # ---- copy and save (in mouse mode: of the screen as it is then, so drawing comes back first)
    def copy(self) -> None:
        if self.mouse_mode:
            self.draw_again(self.copy)
            return
        self.host.copy_picture(self.picture())    # on the clipboard, and into Quick view
        self.show_toast(self.host.t("draw_copied"))

    def save(self) -> None:
        """Saves the page (or the area) in the pictures folder, as the picture type setting says."""
        if self.mouse_mode:
            self.draw_again(self.save)
            return
        try:
            path = Path(self.host.save_picture(self.picture()))
        except OSError as error:
            self.host.log(f"drawing not saved: {error}")
            self.show_toast(self.host.t("draw_save_failed", error=str(error)), 6000)
            return
        self.saved.append(path)
        self.show_toast(self.host.t("draw_saved", path=short_path(path)), 4500)

    # ---- the picture type: PNG, JPG or the smaller of the two (right-click a save button)
    def save_tip(self) -> str:
        t = self.host.t
        kind = self.host.settings.get("picture_type")
        kind = kind if kind in pictures.TYPES else "png"
        return f"{t('draw_save')}: {t('picture_' + kind + '_short')}  ({key_text('Ctrl+S')})\n{t('draw_save_type')}"

    def type_menu_on(self, button: QToolButton) -> None:
        button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        button.customContextMenuRequested.connect(lambda point, b=button: self.picture_type_menu(b))

    def picture_type_menu(self, button: QToolButton) -> None:
        t = self.host.t
        menu = QMenu(button)
        menu.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)     # over the drawing and the bar
        menu.setLayoutDirection(self.layoutDirection())
        if self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):     # the tests
            menu.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        current = self.host.settings.get("picture_type")
        group = QActionGroup(menu)
        for kind in pictures.TYPES:
            action = menu.addAction(t(f"picture_{kind}"))
            action.setCheckable(True)
            action.setChecked(kind == current or (kind == "png" and current not in pictures.TYPES))
            group.addAction(action)
            action.triggered.connect(lambda checked=False, k=kind: self.set_picture_type(k))
        self.type_menu = menu                     # (for the tests)
        menu.exec(button.mapToGlobal(QPoint(0, button.height())))
        self.type_menu = None

    def set_picture_type(self, kind: str) -> None:
        if kind not in pictures.TYPES:
            return
        self.host.settings.set("picture_type", kind)
        self.bar.save.setToolTip(self.save_tip())
        self.crop_bar.save.setToolTip(self.save_tip())
        self.show_toast(self.host.t("picture_type_now", type=self.host.t(f"picture_{kind}")), 3500)

    # ---- recording: a video, or a GIF of up to 5 seconds, of the screen or of the area
    def recording(self) -> str:
        """This draw mode's recording: "", "countdown" (3, 2, 1, until the recorder really starts), "recording" or
        "saving"."""
        if not self.rec_kind:
            return ""
        phase = self.recorder.phase
        if self.rec_count or phase in ("preparing", "ready"):
            return "countdown"
        return phase if phase in ("recording", "saving") else ""

    def toggle_recording(self, kind: str) -> None:
        """The record and GIF buttons: start (after 3, 2, 1), stop the 3, 2, 1, or stop and save. On the screen page
        the mouse is given back first, so what moves on the screen is recorded, with the drawing over it."""
        state = self.recording()
        if state == "countdown":
            self._rec_timer.stop()
            self.rec_count = 0
            self.countdown.hide()
            self.recorder.cancel()                 # when it is done, everything is as before
            return
        if state == "recording":
            self.recorder.stop()
            return
        busy = self.current is not None or self.drag is not None or self.crop_drag is not None or self.erasing
        if state or busy or self._done or self._returning or self.recorder.busy() or kind not in ("video", "gif"):
            return
        if self.page.name == "screen" and not self.mouse_mode:
            self.use_mouse(hint=False)             # the real screen, with the drawing over it
        area = QRectF(self.crop) if self.crop is not None else QRectF(self.rect())
        folder = Path(self.host.videos_folder() if kind == "video" else self.host.pictures_folder())
        path = pictures.unique_path(folder, time.strftime("ET-Notes %Y-%m-%d %H.%M.%S"),
                                    ".mp4" if kind == "video" else ".gif")
        if not self.recorder.prepare(kind, record.screen_rect(self, area), str(path)):
            return
        self.rec_kind = kind
        self.rec_count = COUNT_FROM
        self.toast.hide()
        self.ink.toast.hide()
        self.crop_bar.hide()
        record.keep_out_of_recordings(self.bar, True)
        self._rec_timer.start()
        self._show_count()

    def _show_count(self) -> None:
        area = self.crop if self.crop is not None else QRectF(self.rect())
        if self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):     # the tests and the README pictures
            self.countdown.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.countdown.show_number(self.rec_count, self.mapToGlobal(area.center().toPoint()))
        self.bar.show_recording(self.rec_kind, str(self.rec_count))
        self.update()
        self.ink.update()

    def _count_down(self) -> None:
        if self._done or not self.rec_kind:
            self._rec_timer.stop()
            return
        self.rec_count -= 1
        if self.rec_count > 0:
            self._show_count()
            return
        self._rec_timer.stop()
        self.countdown.hide()
        QToolTip.hideText()
        self.bar.show_recording(self.rec_kind, "0:00")
        self.update()
        self.ink.update()
        QTimer.singleShot(150, self._rec_go)       # once the 3, 2, 1 is off the screen

    def _rec_go(self) -> None:
        if self._done or not self.rec_kind or self.recorder.phase not in ("preparing", "ready"):
            return
        if self._returning:                        # the drawing is just coming back: a moment later
            QTimer.singleShot(100, self._rec_go)
            return
        self.recorder.go()

    def _recording_changed(self) -> None:
        """The recorder: ready, recording, a second went by, saving, done."""
        if not self.rec_kind or self._done:
            return
        if not self.recorder.busy():
            self._recording_done()
            return
        state = self.recording()
        if state == "recording":
            seconds = int(self.recorder.seconds)
            self.bar.show_recording(self.rec_kind, f"{seconds // 60}:{seconds % 60:02d}")
        elif state == "saving":
            self.bar.show_recording(self.rec_kind, "…", busy=True)

    def _recording_done(self) -> None:
        """Saved, failed or stopped: the bar, the area and its little bar as before (ET-Notes says what became of
        it)."""
        self.rec_kind = ""
        self.rec_count = 0
        self._rec_timer.stop()
        self.countdown.hide()
        record.keep_out_of_recordings(self.bar, False)
        self.bar.show_recording("")
        if self.crop is not None and not self.mouse_mode and not self._returning:
            self.set_crop(self.crop)
        self.update()
        self.ink.update()

    # ---- picture files dragged in (from Explorer on another screen)
    def dragEnterEvent(self, event):
        mime = event.mimeData()
        if mime.hasImage() or any(url.isLocalFile() for url in mime.urls()):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        event.acceptProposedAction()

    def dropEvent(self, event):
        images = pictures_from(event.mimeData())
        if images:
            event.acceptProposedAction()
            self.add_pictures(images, event.position())
            self.activateWindow()
        else:
            self.show_toast(self.host.t("draw_no_picture"), 4500)

    # ---- for the README pictures and the tests
    def snapshot(self) -> QPixmap:
        """This window as it looks, with the bar (a window of its own) where it is on it."""
        picture = self.grab()
        if self.bar.isVisible():
            p = QPainter(picture)
            spot = self.bar.pos() - self.geometry().topLeft()
            p.setClipRegion(self.bar.mask().translated(spot))          # its round corners
            p.drawPixmap(spot, self.bar.grab())
            p.end()
        return picture

    def state(self) -> dict:
        def rect(r: QRectF) -> list[float]:
            return [round(r.x(), 1), round(r.y(), 1), round(r.width(), 1), round(r.height(), 1)]

        def on_bar(button: QWidget) -> list[float]:
            """Where a button of the bar is, in this window's points (the bar is a window of its own)."""
            corner = button.mapToGlobal(QPoint(0, 0)) - self.geometry().topLeft()
            return rect(QRectF(corner.x(), corner.y(), button.width(), button.height()))

        bar = self.crop_bar
        buttons = {name: rect(QRectF(QRect(button.mapTo(self, QPoint(0, 0)), button.size())))
                   for name, button in (("copy", bar.copy), ("save", bar.save), ("clear", bar.clear))}
        tools = self.bar
        bar_buttons = {name: on_bar(button) for name, button in
                       [("home", tools.home), ("mouse", tools.mouse), ("undo", tools.undo), ("clear", tools.clear),
                        ("copy", tools.copy), ("save", tools.save), ("close", tools.close_button),
                        ("white", tools.boards["white"]),
                        ("record", tools.record), ("gif", tools.gif)]
                       + list(tools.tools.items()) + [(f"colour-{n}", b) for n, b in tools.colours.items()]}
        place = tools.pos() - self.geometry().topLeft()
        return {"visible": self.isVisible(), "page": self.page.name, "tool": self.tool, "colour": self.colour,
                "sizes": {kind: round(size, 2) for kind, size in self.sizes.items()},
                "items": {name: [item.kind if isinstance(item, Stroke) else "picture" for item in page.items]
                          for name, page in self.pages.items()},
                "pictures": [rect(item.rect) for item in self.page.items if isinstance(item, Picture)],
                "selected": rect(self.selected.rect) if self.selected is not None else None,
                "undo": len(self.page.undo), "saved": [str(path) for path in self.saved],
                "save_tip": self.bar.save.toolTip(),
                "type_menu": [[a.text(), a.isChecked()] for a in self.type_menu.actions()] if self.type_menu else [],
                "toast": self.toast.text() if self.toast.isVisible() else "",
                "ink_toast": self.ink.toast.text() if self.ink.toast.isVisible() else "",
                "geometry": [self.x(), self.y(), self.width(), self.height()], "ratio": self.devicePixelRatioF(),
                "laser": len(self.trail), "bar": [place.x(), place.y(), tools.width(), tools.height()],
                "bar_shown": tools.isVisible(), "bar_buttons": bar_buttons,
                "bar_window": int(tools.winId()) if tools.isVisible() else 0,
                "mouse": self.mouse_mode, "returning": self._returning, "ink": self.ink.isVisible(),
                "crop": rect(self.crop) if self.crop is not None else None,
                "crop_bar": rect(QRectF(bar.geometry())) if bar.isVisible() else None,
                "crop_buttons": buttons if bar.isVisible() else None, "cursor": self.cursor().shape().name,
                "recording": self.recording(), "rec_kind": self.rec_kind, "rec_count": self.rec_count,
                "rec_phase": self.recorder.phase, "rec_seconds": round(self.recorder.seconds, 2),
                "rec_frames": self.recorder.frames, "rec_path": self.recorder.path,
                "countdown": self.countdown.isVisible(), "bar_kept_out": record.kept_out(tools),
                "rec_buttons": {name: [button.text(), button.isEnabled(), bool(button.property("recording"))]
                                for name, button in (("record", tools.record), ("gif", tools.gif))},
                "tips": bool(tools.record.toolTip())}
