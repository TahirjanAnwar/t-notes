"""Draw mode for ET-Notes: draw on the screen, or on a white or black board, to show and explain something.

ET-Notes opens it with Ctrl+Alt+D, the pen button or the menu. It covers the screen under the mouse with a picture of
that screen, so a line never clicks anything underneath, and the drawing shows in screen sharing (Zoom, Teams, Meet)
and in recordings like any other window.
  - pens in six colours, a highlighter, a laser pointer whose line fades away, arrows, boxes, circles, an eraser
    (also: drag with the right mouse button); the mouse wheel, also over the bar, makes them thicker or thinner, and
    the new size shows next to the mouse. Over a colour the wheel makes that lighter or darker; with the laser (or over
    its button) it goes round the colour circle
  - the box button, held down or right-clicked, offers its other shape: square or round corners
  - text boxes (T): click anywhere and type, or drag a box for lines of that width. The wheel changes the text's size,
    a colour its colour; a click on a text changes it again, dragging moves it. Esc or a click beside it finishes it.
    A small sign at the text shows the language the keys type now (draw mode covers the taskbar, which shows it
    otherwise); a click on it or Ctrl+Space changes it, as Windows' own keys do
  - W and K switch to a white or black board and back; each keeps its own drawing until draw mode ends
  - Ctrl+V pastes a picture (a screenshot made with Win+Shift+S, a copied picture, copied picture files), and picture
    files can be dragged in
  - the move tool (M) moves everything on the page: lines, boxes, circles, arrows, texts and pictures. A line is taken
    at the line itself or close beside it, an empty box or circle also inside. A corner makes them bigger or smaller
    (an arrow: its ends), and Delete removes the chosen one. A little outside a corner the mouse becomes a round
    arrow and turns it, as does the round arrow in its middle (Shift: in steps of 15 degrees)
  - Ctrl+C copies the page as one picture, Ctrl+S saves it: as a PNG, a JPG, or whichever of the two is smaller
    (right-click a save button to choose; pictures.py). Both also land in ET-Notes' Quick view. Ctrl+Z undoes; Esc
    ends draw mode
  - the area tool (S) picks one part of the page, to move and resize; then Copy and Save take only that part. Its button
    or key again turns it off, and the area goes
  - the mouse button clears everything (the boards too, and the area) and gives the normal mouse back, to click and type
    in other windows; the bar stays, and undo brings a page's drawing back. A drawing in mouse mode shows over the real
    screen, in a see-through window that lets every click through. A pen, a colour or the draw shortcut draw again, on a
    new picture of the screen as it is then. The house button opens ET-Notes and gives the mouse back too, but it keeps
    the drawing.
  - the record button makes a video of the screen (or of the area), the GIF button a GIF of up to 5 seconds, after
    3, 2, 1. On the screen page the mouse is given back first, so what moves on the screen is recorded, with the
    drawing over it; a pen draws on a new picture of the screen meanwhile, and the recording goes on. The bar is
    never in the recording (record.py does the recording).
The bar is a little window of its own, so it can still be clicked while the drawing lets the clicks through. It
isn't see-through (its round corners are a mask): Windows can keep only such windows out of recordings.
It knows nothing else about ET-Notes: the app (the host) gives it its texts, fonts, settings and the folder for
saved pictures, through host.t(), host.text_font(), host.settings, host.pictures_folder() and host.log(); the typing
language through host.typing_language() and host.next_typing_language(); copying and saving a picture go through
host.copy_picture() and host.save_picture() (which add it to Quick view); for the mouse button host.screen_picture()
(the screen as it is now), host.focus(), host.open_tnotes() and host.shortcut_text(); for recording host.recorder()
(ET-Notes' one record.Recorder, which outlives draw mode and tells ET-Notes when a file is saved) and
host.videos_folder().
"""
from __future__ import annotations

import functools
import math
import sys
import time
import unicodedata
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, QSizeF, QTimer, Qt, Signal
from PySide6.QtGui import (QActionGroup, QColor, QCursor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication,
                           QIcon, QImage, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap, QPolygonF,
                           QRadialGradient, QRegion, QSyntaxHighlighter, QTextCharFormat, QTextCursor,
                           QTextDocument, QTextOption)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMenu, QTextEdit, QToolButton,
                               QToolTip, QWidget)

import icons
import pictures
import record

IS_WINDOWS, IS_MAC = sys.platform == "win32", sys.platform == "darwin"

COLOURS = {"red": "#ff3b30", "yellow": "#ffcc00", "green": "#34c759", "blue": "#0a84ff", "white": "#ffffff",
           "black": "#16171c"}                                    # keys 1 to 6
TOOLS = {"pen": "P", "marker": "H", "laser": "L", "arrow": "A", "box": "R", "circle": "C", "text": "T",
         "eraser": "E", "move": "M", "crop": "S"}                 # the key of each tool; crop is the area tool
SHAPES = ("arrow", "box", "rbox", "circle")
BOXES = ("box", "rbox")           # the box tool's two shapes: square and round corners (hold its button to choose)
REMEMBERED_TOOLS = ("pen", "marker", "laser", "arrow", "box", "circle")   # the next draw mode starts with these
BOARDS = {"white": "#ffffff", "black": "#1b1c22"}                 # the black board in ET-Notes' own dark colour
SIZES = {"line": (4.0, 1.0, 60.0), "marker": (24.0, 8.0, 90.0), "text": (28.0, 10.0, 200.0),
         "eraser": (32.0, 10.0, 160.0)}                           # start, min, max (a text: how high its letters are)
SIZE_STEPS = {"text": 1.1}        # how much one turn of the mouse wheel changes a size (the others: 1.2), at least by 1
SIZE_TIP_MS = 1100                # how long the size shows next to the mouse after the wheel's last turn
SHADES = {"white": (-9, 0), "black": (0, 9)}      # how much darker and lighter the wheel makes these two, in tenths
SHADE_RANGE = (-8, 8)             # ... and every other colour: up to 80 % black or white in it
HOLD_MS = 350                     # how long the box button is held until its other shape shows below it
MORE_AWAY_MS = 1300               # ... which goes again when the mouse has been away from it for so long
TEXT_MARGIN = 6                   # around a text, inside its frame
TEXT_ROOM = 160                   # a text started next to the edge of the screen still gets lines this wide
MARKER_ALPHA = 0.5
LASER_FADE = 0.9                  # seconds a laser line stays
HUE_STEP = 15                     # one turn of the wheel with the laser: so many of the 360 degrees of the colour circle
UNDO_LIMIT = 200
HANDLE = 6                        # half the size of the squares on the corners of what the move tool chose
GRAB = 8                          # the move tool takes a line from so far beside it: a thin one is hard to hit
TURN_REACH = 26                   # so far outside a corner of what the move tool chose, the mouse turns it
GRIP = 11                         # the radius of the round arrow in its middle, which turns it too
GRIP_ROOM = 80                    # ... on what is at least this wide and high (an arrow: GRIP_ARROW long),
GRIP_ARROW = 110                  # so there is room left to take it and move it
TURN_STEP = 15                    # with Shift it turns in steps of so many degrees
TURN_SNAP = 2.5                   # without Shift it stops at straight (every 90 degrees) when it is this close
GREY, WHITE, BLUE = "#c9cbd3", "#ffffff", "#0099ff"
GLYPH_FAMILIES = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]
GLYPHS = {"pen": "", "marker": "", "arrow": "", "box": "", "circle": "",
          "eraser": "", "undo": "", "clear": "", "paste": "",
          "copy": "", "save": "", "close": ""}
GLYPHS["crop"] = ""         # Crop: the area tool
GLYPHS["move"] = "\ue815"    # a finger that taps: the move tool
GLYPHS["language"] = "\ue774"  # a globe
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


def hide_tip() -> None:
    """The tip that shows now goes at once: with hideText alone it stays for another 0.3 seconds, and it is a window of
    its own, so it would be in the recording that is about to start."""
    QToolTip.hideText()
    for window in QApplication.topLevelWidgets():
        if window.inherits("QTipLabel"):
            window.hide()


def on_top_everywhere(window: QWidget, top: bool = False) -> None:
    """A Mac: draw mode's windows go over the menu bar and the Dock, and stay when another app is in front (mouse
    mode). Qt sets a window's level when it shows it, so this runs just after (from showEvent)."""
    if IS_MAC:
        QTimer.singleShot(0, lambda: record.on_top_everywhere(window, top))


@functools.lru_cache(maxsize=None)
def glyph_family(glyph: str = "") -> str:
    """The Windows icon font (that has this icon, too). "": there is none, as on a Mac."""
    families = set(QFontDatabase.families())
    return next((f for f in GLYPH_FAMILIES if f in families
                 and (not glyph or QFontMetricsF(QFont(f)).inFontUcs4(ord(glyph)))), "")


def shaded(name: str, level: float) -> QColor:
    """A colour of the bar, lighter or darker: level 3 has 30 % white in it, -3 as much black, 0 is the colour itself."""
    colour, goal, part = QColor(COLOURS[name]), 255 if level > 0 else 0, min(1.0, abs(level) / 10)
    return QColor(*(round(c + (goal - c) * part) for c in (colour.red(), colour.green(), colour.blue())))


def laser_colour(hue: float, light: float = 0.58, alpha: float = 1.0) -> QColor:
    """The laser's colour: a place on the colour circle (0 red, 60 yellow, 120 green, 240 blue ... 360 red again), as
    bright as can be; its middle is nearly white (light 0.94)."""
    return QColor.fromHslF((hue % 360) / 360, 1.0, light, alpha)


def lightness(colour: QColor) -> float:
    """How light a colour looks: 0 is black, 255 is white."""
    return colour.red() * 0.299 + colour.green() * 0.587 + colour.blue() * 0.114


def laser_glow(centre: QPointF, radius: float, hue: float) -> QRadialGradient:
    """The laser's dot: a nearly white middle in a glow of its colour that fades out."""
    glow = QRadialGradient(centre, radius)
    glow.setColorAt(0.0, laser_colour(hue, 0.965))
    glow.setColorAt(0.29, laser_colour(hue, 0.6))
    glow.setColorAt(0.63, laser_colour(hue, 0.58, 0.45))
    glow.setColorAt(1.0, laser_colour(hue, 0.58, 0.0))
    return glow


def icon_pixmap(name: str, px: int, colour: str, ring: bool = False, fill: QColor | None = None,
                hue: float = 0.0) -> QPixmap:
    """One toolbar icon: a glyph of the Windows icon font, a colour (fill: its shade now), the laser's dot (hue: its
    colour now) or a board, on a 20 x 20 grid."""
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
        p.setBrush(fill if fill is not None else QColor(COLOURS[name]))
        inset = 4.0 if ring else 3.0
        p.drawEllipse(QRectF(inset * s, inset * s, (20 - 2 * inset) * s, (20 - 2 * inset) * s))
    elif name == "laser":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(laser_glow(QPointF(10 * s, 10 * s), 9 * s, hue))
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
    elif name == "text":                         # a T in a frame
        p.setPen(QPen(QColor(colour), 1.2 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(1.8 * s, 2.8 * s, 16.4 * s, 14.4 * s), 2 * s, 2 * s)
        p.setPen(QPen(QColor(colour), 1.7 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(6.4 * s, 6.7 * s), QPointF(13.6 * s, 6.7 * s))
        p.drawLine(QPointF(10 * s, 6.7 * s), QPointF(10 * s, 13.6 * s))
    elif name == "rbox":                         # the box with round corners: as big as the square's icon
        edge = 0.63 if glyph_family() else 4.3
        side = 20 - 2 * edge
        p.setPen(QPen(QColor(colour), 1.25 * s))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(edge * s, edge * s, side * s, side * s), 0.32 * side * s, 0.32 * side * s)
    elif name.startswith("board-"):
        p.setPen(QPen(QColor("#8a8d99"), max(1.0, 0.9 * s)))
        p.setBrush(QColor("#000000" if name == "board-black" else "#ffffff"))
        p.drawRoundedRect(QRectF(3 * s, 3.5 * s, 14 * s, 13 * s), 2 * s, 2 * s)
    else:
        family = glyph_family(GLYPHS[name])
        font = QFont(family)
        font.setPixelSize(px if name != "arrow" else round(px * 0.9))
        p.setFont(font)
        p.setPen(QColor(colour))
        if name == "arrow":                       # the arrow tool draws arrows at any angle: show one going up
            p.translate(px / 2, px / 2)
            p.rotate(-45)
            p.translate(-px / 2, -px / 2)
        if family:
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


def tool_icon(name: str, fill: QColor | None = None, hue: float = 0.0) -> QIcon:
    """Grey, white under the mouse and when chosen, faint when it can't be clicked; a colour (fill: its shade now) gets a
    ring when chosen, the laser has its own colour (hue). Sizes for 100 to 200 %."""
    icon = QIcon()
    for px in (20, 25, 30, 40):
        plain = icon_pixmap(name, px, GREY, fill=fill, hue=hue)
        icon.addPixmap(plain, QIcon.Mode.Normal, QIcon.State.Off)
        icon.addPixmap(dimmed(plain), QIcon.Mode.Disabled, QIcon.State.Off)
        icon.addPixmap(icon_pixmap(name, px, WHITE, fill=fill, hue=hue), QIcon.Mode.Active, QIcon.State.Off)
        chosen = icon_pixmap(name, px, WHITE, ring=True, fill=fill, hue=hue)
        for mode in (QIcon.Mode.Normal, QIcon.Mode.Active):
            icon.addPixmap(chosen, mode, QIcon.State.On)
    return icon


def cursor_pixmap(diameter: float, ratio: float) -> tuple[QPixmap, float]:
    size = math.ceil(max(8.0, min(120.0, diameter)) + 8)
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    return pixmap, size / 2


def dot_cursor(diameter: float, colour: QColor, ratio: float) -> QCursor:
    """The pen's tip: a dot exactly as big as the line, so every turn of the wheel shows, in a dark and a light ring so
    it is found on any background. Around a thin line's small dot the ring stays big enough to see."""
    pixmap, centre = cursor_pixmap(diameter, ratio)
    radius = max(1.0, min(120.0, diameter)) / 2
    ring = max(4.5, radius + 0.5)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 220), 1.0))
    p.drawEllipse(QPointF(centre, centre), ring + 1.0, ring + 1.0)
    p.setPen(QPen(QColor(0, 0, 0, 170), 1.0))
    p.drawEllipse(QPointF(centre, centre), ring, ring)
    p.setPen(Qt.PenStyle.NoPen)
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


def laser_cursor(ratio: float, hue: float) -> QCursor:
    pixmap, centre = cursor_pixmap(20, ratio)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(laser_glow(QPointF(centre, centre), 12, hue))
    p.drawEllipse(QPointF(centre, centre), 12, 12)
    p.end()
    return QCursor(pixmap)


def paint_turn_sign(p: QPainter, centre: QPointF, radius: float, colour: QColor, width: float) -> None:
    """A round arrow: three quarters of a circle that ends in an arrow head. It says: this turns."""
    start, sweep = 150.0, -270.0                   # (degrees, counted as Qt does: anticlockwise from 3 o'clock)
    box = QRectF(centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius)
    path = QPainterPath()
    path.arcMoveTo(box, start)
    path.arcTo(box, start, sweep)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(colour, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(path)
    end = math.radians(start + sweep)
    tip = QPointF(centre.x() + radius * math.cos(end), centre.y() - radius * math.sin(end))
    along, out = QPointF(math.sin(end), math.cos(end)), QPointF(math.cos(end), -math.sin(end))
    head = max(2.5, radius * 0.62)
    p.setBrush(colour)
    p.drawPolygon(QPolygonF([tip + along * head, tip + out * head * 0.8, tip - out * head * 0.8]))


@functools.lru_cache(maxsize=8)
def turn_cursor(ratio: float) -> QCursor:
    """The mouse where the move tool turns something: a round arrow, dark in a white edge so it shows on anything."""
    pixmap, centre = cursor_pixmap(18, ratio)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_turn_sign(p, QPointF(centre, centre), 7.5, QColor(WHITE), 4.6)
    paint_turn_sign(p, QPointF(centre, centre), 7.5, QColor("#16171c"), 2.0)
    p.end()
    return QCursor(pixmap)                        # the hot spot is the middle


# ---------------------------------------------------------------- what is drawn

def turned(point: QPointF, centre: QPointF, degrees: float) -> QPointF:
    """The point turned around centre, clockwise on the screen (as QPainter.rotate turns)."""
    angle = math.radians(degrees)
    cos, sin = math.cos(angle), math.sin(angle)
    dx, dy = point.x() - centre.x(), point.y() - centre.y()
    return QPointF(centre.x() + dx * cos - dy * sin, centre.y() + dx * sin + dy * cos)


class Turnable:
    """What a line, a shape, a picture and a text share: each can be turned around the middle of its frame (rect).
    angle is how far, in degrees clockwise; 0 is straight, and then nothing here changes anything. rect, and all
    that is measured in it (its handles, what touches it), is the frame before it is turned: local() brings a point
    of the page into that frame, on_page() takes one back. state() ends with the angle, so undo keeps it."""
    __slots__ = ()

    def local(self, point: QPointF) -> QPointF:
        return turned(point, self.rect.center(), -self.angle) if self.angle else point

    def on_page(self, point: QPointF) -> QPointF:
        return turned(point, self.rect.center(), self.angle) if self.angle else point

    def contains(self, point: QPointF) -> bool:
        """Is this point of the page inside its frame?"""
        return self.rect.contains(self.local(point))

    def turn(self, p: QPainter) -> None:
        """What is painted after this is turned as it is (between p.save() and p.restore())."""
        if self.angle:
            centre = self.rect.center()
            p.translate(centre)
            p.rotate(self.angle)
            p.translate(-centre)

    def pivot(self) -> QPointF:
        """The point it turns around."""
        return self.rect.center()

    def facing(self, state) -> float:
        """Which way it faced at state, in degrees."""
        return state[-1]

    def turn_from(self, state, by: float) -> None:
        """Turned by so many degrees from how it was at state."""
        angle = (state[-1] + by) % 360
        self.angle = 0.0 if min(angle, 360 - angle) < 1e-6 else angle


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
    if kind == "rbox":
        rect = QRectF(start, end).normalized()
        side = min(rect.width(), rect.height())
        radius = min(side / 2, max(10.0, min(40.0, side * 0.2)) + width / 2)      # a thick line's corners stay round
        path.addRoundedRect(rect, radius, radius)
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


class Stroke(Turnable):
    """A finished line or shape: kind is pen, marker, arrow, box, rbox (round corners) or circle. rect is the frame that
    the move tool shows around it, a little away from the line. Turned, it keeps its points and has an angle; only an
    arrow, which has ends and no frame of its own, gets new ends instead."""
    __slots__ = ("kind", "colour", "width", "points", "path", "head", "rect", "angle", "_outlines")

    def __init__(self, kind: str, colour: QColor, width: float, points: list[QPointF]):
        self.kind, self.colour, self.width, self.angle = kind, QColor(colour), width, 0.0
        self._shape(points)

    def _shape(self, points: list[QPointF]) -> None:
        """The line through these points (a new list each time it changes: undo has the old one)."""
        self.points = points
        self.path, self.head = stroke_shape(self.kind, points, self.width)
        around = self.path.controlPointRect()
        if self.head is not None:
            around = around.united(self.head.boundingRect())
        margin = self.width / 2 + HANDLE
        self.rect = around.adjusted(-margin, -margin, margin, margin)
        self._outlines: dict[float, QPainterPath] = {}

    def paint(self, p: QPainter) -> None:
        if not self.angle:
            paint_line(p, self.kind, self.colour, self.width, self.path, self.head)
            return
        p.save()
        self.turn(p)
        paint_line(p, self.kind, self.colour, self.width, self.path, self.head)
        p.restore()

    def state(self) -> tuple[list[QPointF], float]:
        return self.points, self.angle

    def restore(self, state: tuple[list[QPointF], float]) -> None:
        points, self.angle = state
        if points is not self.points:
            self._shape(points)

    def pivot(self) -> QPointF:
        return (self.points[0] + self.points[-1]) * 0.5 if self.kind == "arrow" else self.rect.center()

    def facing(self, state) -> float:
        if self.kind != "arrow":
            return state[-1]
        way = state[0][-1] - state[0][0]
        return math.degrees(math.atan2(way.y(), way.x()))

    def turn_from(self, state, by: float) -> None:
        if self.kind != "arrow":
            Turnable.turn_from(self, state, by)
            return
        points = state[0]
        middle = (points[0] + points[-1]) * 0.5
        self._shape([turned(point, middle, by) for point in points])

    def move_to(self, corner: QPointF) -> None:
        by = corner - self.rect.topLeft()
        self._shape([point + by for point in self.points])

    def handles(self) -> list[QPointF]:
        """Where it can be made bigger or smaller: an arrow at its ends, a dot nowhere."""
        if self.kind == "arrow":
            return list(self.points)
        return corners(self.rect) if len(self.points) > 1 else []

    def resize(self, handle: int, by: QPointF, state: tuple[list[QPointF], float], shift: bool = False) -> None:
        """Its handle was dragged that far from where it was at state (for a turned one: as its own frame sees it).
        Boxes, circles and arrows follow the mouse as while they are drawn (also with Shift); a pen line keeps its
        shape. The other corner or end stays."""
        state = state[0]
        spots = state if self.kind == "arrow" else corners(QPolygonF(state).boundingRect())
        spot, fixed = spots[handle], spots[handle - len(spots) // 2]
        moved = spot + by
        if self.kind in SHAPES:
            moved = constrained(self.kind, fixed, moved) if shift else moved
            if (moved - fixed).manhattanLength() >= 4:
                self._shape([moved, fixed] if self.kind == "arrow" and handle == 0 else [fixed, moved])
            return
        way = spot - fixed                         # from corner to corner: how far along it the mouse is
        length = QPointF.dotProduct(way, way)
        scale = max(QPointF.dotProduct(moved - fixed, way) / length, min(1.0, 12 / math.sqrt(length)))
        self._shape([fixed + (point - fixed) * scale for point in state])

    def touches(self, point: QPointF, radius: float) -> bool:
        """True when a circle around point (the eraser, or the mouse with the move tool) touches this line."""
        point = self.local(point)
        if not self.rect.adjusted(-radius, -radius, radius, radius).contains(point):
            return False
        if self.head is not None and self.head.containsPoint(point, Qt.FillRule.OddEvenFill):
            return True
        if radius not in self._outlines:
            stroker = QPainterPathStroker()
            stroker.setWidth(self.width + 2 * radius)
            stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
            stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            if len(self._outlines) > 3:            # (the eraser had other sizes)
                self._outlines.clear()
            self._outlines[radius] = stroker.createStroke(self.path)
        return self._outlines[radius].contains(point)

    def is_around(self, point: QPointF) -> bool:
        """Is the point inside this box or circle?"""
        return self.kind in ("box", "rbox", "circle") and self.path.contains(self.local(point))


class Picture(Turnable):
    """A pasted picture: the image, where it is on the screen (in screen points) and how far it is turned."""
    __slots__ = ("image", "rect", "angle")
    kind = "picture"

    def __init__(self, image: QImage, rect: QRectF):
        self.image, self.rect, self.angle = image, QRectF(rect), 0.0

    def paint(self, p: QPainter) -> None:
        if not self.angle:
            p.drawImage(self.rect, self.image)
            return
        p.save()
        self.turn(p)
        p.drawImage(self.rect, self.image)
        p.restore()

    def state(self) -> tuple[QRectF, float]:
        return QRectF(self.rect), self.angle

    def restore(self, state: tuple[QRectF, float]) -> None:
        self.rect, self.angle = QRectF(state[0]), state[1]

    def move_to(self, corner: QPointF) -> None:
        self.rect.moveTo(corner)

    def handles(self) -> list[QPointF]:
        return corners(self.rect)

    def resize_from(self, state: tuple[QRectF, float], scale: float) -> None:
        """As big as scale times what it was at state (its place comes after, with move_to)."""
        self.rect.setSize(QSizeF(state[0].width() * scale, state[0].height() * scale))


def reads_rtl(text: str) -> bool | None:
    """Does the text run from the right (Uyghur, Arabic)? None while it has no letter that says so."""
    for ch in text:
        kind = unicodedata.bidirectional(ch)
        if kind in ("R", "AL"):
            return True
        if kind == "L":
            return False
    return None


def other_parts(line: str) -> list[tuple[int, int]]:
    """The parts of a line (start, length) that aren't Uyghur or Arabic. Digits, spaces and marks go with the letters
    before them, at the start of the line with the first letters. Counted as Qt counts: an emoji is two long."""
    parts, start, place, rtl = [], 0, 0, reads_rtl(line)
    for ch in line:
        kind = reads_rtl(ch)
        if kind is not None and kind != rtl:
            if rtl is False:
                parts.append((start, place - start))
            start, rtl = place, kind
        place += 2 if ord(ch) > 0xFFFF else 1
    if rtl is False:
        parts.append((start, place - start))
    return parts


class TextBox(Turnable):
    """Typed text: the words, the colour, how high the letters are, and where the text starts: at its left end, or at
    its right end when it runs from the right. It is as wide as its longest line, up to the edge of the screen; one
    whose box was dragged keeps that width (wrap). font_for(text, size) gives the font, rtl is the direction until
    there are letters. A thin edge around the letters keeps them readable on any picture (page: what it is written on).
    It is laid out the same way while it is typed and afterwards, so nothing moves at the end. A turned text (angle)
    is straight while it is typed, and turns back when it is finished."""
    __slots__ = ("text", "colour", "ink", "size", "start", "wrap", "room", "rtl", "area", "font_for", "page", "rect",
                 "doc", "edge", "angle")
    kind = "text"

    def __init__(self, font_for, page: "Page", area: QRectF, start: QPointF, colour: QColor, size: float,
                 text: str = "", wrap: float | None = None, rtl: bool = False):
        self.font_for, self.page, self.area = font_for, page, QRectF(area)
        self.start, self.rtl = QPointF(start), rtl
        self.colour, self.size, self.text, self.wrap = QColor(colour), size, text, wrap
        self.ink: tuple[str, float] | None = None  # the bar's colour and shade it was written in
        self.room: float | None = None             # how wide lines may get once it was moved (None: to the edge)
        self.angle = 0.0
        self.layout()

    def from_right(self) -> bool:
        rtl = reads_rtl(self.text)
        return self.rtl if rtl is None else rtl

    def _room(self) -> float:
        if self.room is not None:
            return self.room
        edge = self.start.x() - self.area.left() if self.from_right() else self.area.right() - self.start.x()
        return max(TEXT_ROOM, edge + TEXT_MARGIN)

    def layout(self) -> None:
        """The lines, and the rect they take with the margin around them: never off the screen."""
        font, plain = self.font_for(self.text, self.size), self.font_for("", self.size)
        doc = self.doc = text_document(font)
        self.edge = text_document(font)
        around = edge_colour(self.colour, self.page.background)
        for lines, colour in ((doc, self.colour), (self.edge, around)):
            lines.setPlainText(self.text)
            cursor, look = QTextCursor(lines), QTextCharFormat()
            cursor.select(QTextCursor.SelectionType.Document)
            look.setForeground(colour)
            if lines is self.edge:
                look.setTextOutline(QPen(colour, max(2.5, min(9.0, self.size * 0.14)), Qt.PenStyle.SolidLine,
                                         Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            cursor.mergeCharFormat(look)
            if plain.family() == font.family():
                continue
            look = QTextCharFormat()                   # English words in a Uyghur text: in the normal font
            look.setFont(plain)
            block = lines.begin()
            while block.isValid():
                for start, length in other_parts(block.text()):
                    cursor.setPosition(block.position() + start)
                    cursor.setPosition(block.position() + start + length, QTextCursor.MoveMode.KeepAnchor)
                    cursor.mergeCharFormat(look)
                block = block.next()
        width = self.wrap
        if width is None:
            doc.setTextWidth(-1)
            width = min(self._room(), max(math.ceil(doc.idealWidth()) + 4.0, self.size * 1.5 + 2 * TEXT_MARGIN))
        width = float(round(width))
        doc.setTextWidth(width)
        self.edge.setTextWidth(width)
        height = math.ceil(doc.size().height())
        x = self.start.x() - TEXT_MARGIN
        if self.wrap is None and self.from_right():
            x = self.start.x() + TEXT_MARGIN - width
        x = max(self.area.left(), min(x, self.area.right() - width))
        y = max(self.area.top(), min(self.start.y() - TEXT_MARGIN, self.area.bottom() - height))
        self.rect = QRectF(round(x), round(y), width, height)      # whole points, as the editor's place is

    def paint(self, p: QPainter) -> None:
        p.save()
        self.turn(p)
        self.paint_edge(p)
        p.translate(self.rect.topLeft())
        self.doc.drawContents(p)
        p.restore()

    def paint_edge(self, p: QPainter) -> None:
        """The edge around the letters, which goes under them (also under the editor's while they are typed: straight,
        as the editor is)."""
        p.save()
        p.translate(self.rect.topLeft())
        self.edge.drawContents(p)
        p.restore()

    def state(self) -> tuple:
        return (self.text, QColor(self.colour), self.size, QPointF(self.start), self.wrap, self.room, self.ink,
                self.angle)

    def restore(self, state: tuple) -> None:
        text, colour, size, start, self.wrap, self.room, self.ink, self.angle = state
        self.text, self.colour, self.size, self.start = text, QColor(colour), size, QPointF(start)
        self.layout()

    def move_to(self, corner: QPointF) -> None:
        """Its top left corner there. The lines stay as they are, also next to the edge of the screen."""
        self.room = self._room()
        from_right = self.wrap is None and self.from_right()
        self.start = QPointF(corner.x() + (self.rect.width() - TEXT_MARGIN if from_right else TEXT_MARGIN),
                             corner.y() + TEXT_MARGIN)
        self.layout()

    def handles(self) -> list[QPointF]:
        return corners(self.rect)

    def resize_from(self, state: tuple, scale: float) -> None:
        """Letters (and lines) scale times as big as they were at state."""
        self.restore(state)
        self.room = self._room()
        size = max(SIZES["text"][1], min(SIZES["text"][2] * 2, self.size * scale))
        scale, self.size = size / self.size, size
        self.wrap = self.wrap * scale if self.wrap is not None else None
        self.room *= scale
        self.layout()

    def touches(self, point: QPointF, radius: float) -> bool:
        """True when the eraser, a circle around point, touches this text."""
        point = self.local(point)
        r = self.rect.adjusted(TEXT_MARGIN, TEXT_MARGIN, -TEXT_MARGIN, -TEXT_MARGIN)
        dx = max(r.left() - point.x(), 0.0, point.x() - r.right())
        dy = max(r.top() - point.y(), 0.0, point.y() - r.bottom())
        return dx * dx + dy * dy <= radius * radius


def edge_colour(colour: QColor, background) -> QColor:
    """The edge of a text's letters: light around dark letters and dark around light ones. On a board it has the board's
    own colour, so it only shows where the text is over a pasted picture."""
    if isinstance(background, QColor):
        return QColor(background)
    return QColor("#16171c" if lightness(colour) > 170 else WHITE)


def text_document(font: QFont, doc: QTextDocument | None = None) -> QTextDocument:
    """How every text box is laid out, while it is typed (the editor's own document) and afterwards: each paragraph on
    its own side (Uyghur right, English left), and the same line breaks at every zoom of the screen."""
    doc = doc if doc is not None else QTextDocument()
    doc.setDocumentMargin(TEXT_MARGIN)
    doc.setUseDesignMetrics(True)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    option.setTextDirection(Qt.LayoutDirection.LayoutDirectionAuto)
    doc.setDefaultTextOption(option)
    doc.setDefaultFont(font)
    return doc


class Page:
    """The screen or a board: its background, what is drawn on it, and its own undo."""

    def __init__(self, name: str, background: QImage | QColor):
        self.name = name
        self.background = background
        self.items: list[Stroke | Picture | TextBox] = []
        self.undo: list[list] = []
        self.redo: list[list] = []

    def snapshot(self) -> list:
        return [(item, item.state()) for item in self.items]

    def restore(self, snapshot: list) -> None:
        self.items = [item for item, _ in snapshot]
        for item, state in snapshot:
            item.restore(state)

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

def round_corners(size: QSize, radius: int) -> QRegion:
    """The shape of a window with round corners, made row by row (a region made from a path cuts them off straight)."""
    region = QRegion(0, radius, size.width(), size.height() - 2 * radius)
    for y in range(radius):
        inset = round(radius - math.sqrt(radius ** 2 - (radius - y - 0.5) ** 2))
        for row in (y, size.height() - 1 - y):
            region = region.united(QRect(inset, row, size.width() - 2 * inset, 1))
    return region


class BarWindow(QFrame):
    """A little dark window of its own over the drawing, with round corners: the bar, and what opens under it. It can be
    clicked in mouse mode too, and it never takes the keys from the window that has them."""

    def __init__(self, parent: QWidget, title: str):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setWindowTitle(title)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)         # also in mouse mode, when it isn't active

    def showEvent(self, event):
        super().showEvent(event)
        on_top_everywhere(self, top=True)

    def paintEvent(self, event):
        """The dark window and its edge; the mask cuts its corners round."""
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1b1c22"))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#3a3b45"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), BAR_RADIUS - 0.5, BAR_RADIUS - 0.5)
        p.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setMask(round_corners(self.size(), BAR_RADIUS))


class HoldButton(QToolButton):
    """The box tool's button. A click picks the tool; held down (or right-clicked) it shows the tool's other shape below
    it (MoreShapes): slide onto that and let go, or let go first and click it. A small triangle in its corner says that
    there is more."""

    def __init__(self, bar: "Toolbar"):
        super().__init__(bar)
        self.bar = bar
        self.holding = False                       # held for long enough: letting go isn't a click any more
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(HOLD_MS)
        self._timer.timeout.connect(self._held)

    def _held(self) -> None:
        self.holding = True
        self.setDown(False)
        self.bar.more.open()

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        event.accept()
        if event.button() == Qt.MouseButton.LeftButton:
            self._timer.start()
        elif event.button() == Qt.MouseButton.RightButton:
            self.bar.more.open()

    def mouseMoveEvent(self, event):
        if self.holding:
            self.bar.more.point_at(event.globalPosition().toPoint())
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._timer.stop()
        held, self.holding = self.holding, False
        super().mouseReleaseEvent(event)           # (after holding, the button isn't down any more: no click)
        event.accept()
        if held:
            self.bar.more.let_go(event.globalPosition().toPoint())

    def hideEvent(self, event):
        super().hideEvent(event)
        self._timer.stop()
        self.holding = False

    def enterEvent(self, event):
        super().enterEvent(event)
        self.bar.more.away(False)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.bar.more.away(True)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(WHITE if self.isChecked() or self.underMouse() else "#8a8d99"))
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        side, x, y = -5.0 if rtl else 5.0, 3.0 if rtl else self.width() - 3.0, self.height() - 3.0
        p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x - side, y), QPointF(x, y - abs(side))]))
        p.end()


class MoreShapes(BarWindow):
    """The box tool's other shape, under its button. It goes when it was chosen, with a click or a tool's key anywhere
    else in draw mode, and when the mouse has been away from it for a moment (draw mode doesn't see a click in another
    program's window). While something is recorded it is kept out of the recording, as the bar is."""

    def __init__(self, bar: "Toolbar"):
        super().__init__(bar, "ET-Notes - shapes")
        self.bar = bar
        self.shape = BOXES[1]
        self.setObjectName("moreShapes")
        self.setStyleSheet("QFrame#moreShapes { background: transparent; border: none; }")
        row = QHBoxLayout(self)
        row.setContentsMargins(5, 5, 5, 5)
        self.button = bar._button(self.shape, row=row)
        self.button.clicked.connect(lambda: self.choose())
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(MORE_AWAY_MS)
        self._timer.timeout.connect(self.hide)

    def open(self) -> None:
        canvas, button = self.bar.canvas, self.bar.tools["box"]
        if not button.isVisible() or canvas.current is not None:
            return
        QToolTip.hideText()
        self.shape = next(shape for shape in BOXES if shape != canvas.box)
        self.button.setIcon(tool_icon(self.shape))
        self.button.setDown(False)
        recording = canvas.recording()             # no tip then: it would be in the recording
        self.button.setToolTip("" if recording else canvas.host.t(f"draw_{self.shape}"))
        self.adjustSize()
        area, bar = canvas.geometry(), self.bar.geometry()
        x = button.mapToGlobal(QPoint(0, 0)).x() + (button.width() - self.width()) // 2
        y = bar.bottom() + 5
        if y + self.height() > area.bottom() + 1:  # the bar was moved to the bottom of the screen
            y = bar.top() - 4 - self.height()
        self.move(max(area.left(), min(x, area.right() + 1 - self.width())), y)
        if self.bar.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):     # the tests and the README pictures
            self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.winId()                               # (Windows must know the window before it can keep it out)
        record.keep_out_of_recordings(self, bool(recording))
        self._timer.stop()
        self.show()
        self.raise_()

    def point_at(self, mouse: QPoint) -> None:
        """The mouse moves while the box button is still held down."""
        self.button.setDown(self.isVisible() and self.geometry().contains(mouse))

    def let_go(self, mouse: QPoint) -> None:
        """The held button was let go: on the shape chooses it, on the box button it waits for a click, else it goes."""
        button = self.bar.tools["box"]
        if self.isVisible() and self.geometry().contains(mouse):
            self.choose()
        elif not button.rect().contains(button.mapFromGlobal(mouse)):
            self.hide()

    def choose(self) -> None:
        self.hide()
        self.bar.canvas.set_box(self.shape)

    def away(self, away: bool) -> None:
        self._timer.start() if away and self.isVisible() else self._timer.stop()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.away(False)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.away(True)


class Toolbar(BarWindow):
    """The bar at the top: ET-Notes, colours, the mouse and the tools, undo and clear, the boards, pictures,
    recording, close. It is a little window of its own, over the drawing: it stays (and can be clicked) when the
    mouse button lets the drawing window go. Its edges move it. While recording it is kept out of the recording."""

    def __init__(self, canvas: "DrawWindow"):
        super().__init__(canvas, "ET-Notes - draw bar")
        self.canvas = canvas
        self.moved = False
        self._grab: QPointF | None = None
        self.setObjectName("drawBar")
        self.setStyleSheet("QFrame#drawBar { background: transparent; border: none; }"     # painted in paintEvent
                           "QFrame#drawLine { background: #3a3b45; border: none; }"
                           "QToolButton[recording=\"true\"] { color: #ff6b61; font-weight: 600;"
                           " padding: 3px 8px 3px 6px; }")
        self.side = 34 if canvas.area.width() >= 1160 else 28      # its buttons are smaller on a small screen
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
            if canvas.shades[name]:
                self.show_colour(name)
        self._line(row)
        # The mouse and the tools; sync() says which are lit (the area tool is, as long as there is an area)
        self.mouse = self._button("mouse", checkable=True, row=row)    # chosen instead of a tool in mouse mode
        self.mouse.clicked.connect(lambda: (canvas.use_mouse(), self.sync()))
        self.tools: dict[str, QToolButton] = {}
        for name in TOOLS:
            button = self._button(name, checkable=True, row=row, kind=HoldButton if name == "box" else QToolButton)
            button.clicked.connect(lambda checked=False, n=name: (canvas.press_tool(n), self.sync()))
            self.tools[name] = button
        self.tools["box"].setIcon(tool_icon(canvas.box))
        self.show_laser()
        self.more = MoreShapes(self)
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
        self.timer_width = self.side + round(QFontMetricsF(font).horizontalAdvance("00:00")) + 16
        self._line(row)
        self.close_button = self._button("close", row=row)
        self.close_button.clicked.connect(canvas.finish)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.more.hide()

    def _button(self, name: str, checkable: bool = False, row: QHBoxLayout | None = None,
                kind=QToolButton) -> QToolButton:
        button = kind(self)
        button.setIcon(tool_icon(name))
        button.setIconSize(QSize(20, 20) if self.side == 34 else QSize(17, 17))
        button.setFixedSize(self.side, self.side)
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
        gap = 5 if self.side == 34 else 1
        row.addSpacing(gap)
        row.addWidget(line)
        row.addSpacing(gap)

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
            button.setToolTip(f"{t('draw_' + name)}  ({number})\n{t('draw_shade')}")
        for name, button in self.tools.items():
            more = [] if name in ("move", "crop") else [t("draw_hue" if name == "laser" else "draw_wheel")]
            if name in ("box", "crop"):            # hold it for the other shape; press it again to turn it off
                more.append(t("draw_box_more" if name == "box" else "draw_crop_off"))
            title = t("draw_" + (self.canvas.box if name == "box" else name))
            button.setToolTip("\n".join([f"{title}  ({TOOLS[name]})", *more]))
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
        if state == "countdown" and self.canvas.rec_count:
            (self.record if kind == "video" else self.gif).setToolTip(t("draw_rec_cancel"))
        elif state:                                # recording, or about to: no tips (they would be in the recording)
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
            hide_tip()
        before = self.geometry()
        for name, button in (("video", self.record), ("gif", self.gif)):
            active = name == kind
            button.setIcon(tool_icon("stop" if active else ("record" if name == "video" else "gif")))
            button.setText(text if active else "")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if active
                                      else Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setFixedSize(self.timer_width if active else self.side, self.side)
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
        """Shows what is chosen: the colour, the tool (or the mouse) and the board. The area tool is lit as long as there
        is an area, also while something is drawn in it."""
        c = self.canvas
        self.more.hide()
        self.colours[c.colour].setChecked(True)
        self.mouse.setChecked(c.mouse_mode)
        for name, button in self.tools.items():
            button.setChecked((name == c.tool and not c.mouse_mode) or (name == "crop" and c.crop is not None))
        for name, button in self.boards.items():
            button.setChecked(c.page.name == name)
        self.undo.setEnabled(bool(c.page.undo))
        self.clear.setEnabled(bool(c.page.items))

    def show_colour(self, name: str) -> None:
        """A colour's dot, as light or dark as it is now."""
        self.colours[name].setIcon(tool_icon(name, self.canvas.shade(name)))

    def show_laser(self) -> None:
        """The laser's button has the laser's colour."""
        self.tools["laser"].setIcon(tool_icon("laser", hue=self.canvas.laser_hue))

    def show_box(self) -> None:
        """The box tool's button shows the shape that it draws."""
        self.tools["box"].setIcon(tool_icon(self.canvas.box))
        self.retranslate()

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
        self.more.hide()
        if event.button() == Qt.MouseButton.LeftButton:
            self._grab = event.position()

    def mouseMoveEvent(self, event):
        if self._grab is not None:
            self.moved = True
            self.move(self.pos() + (event.position() - self._grab).toPoint())
            self.place()

    def mouseReleaseEvent(self, event):
        self._grab = None

    def colour_at(self, x: float) -> str | None:
        """The colour whose dot is there; between two dots the chosen one. None: not over the colours."""
        spans = {name: (button.x(), button.x() + button.width()) for name, button in self.colours.items()}
        if not min(left for left, _ in spans.values()) <= x < max(right for _, right in spans.values()):
            return None
        return next((name for name, (left, right) in spans.items() if left <= x < right), self.canvas.colour)

    def wheelEvent(self, event):
        """The wheel works over the bar too: click a pen and turn it right there. Over a colour it makes that colour
        lighter or darker, and over the laser it changes the laser's colour."""
        if event.phase() != Qt.ScrollPhase.ScrollMomentum:      # (a Mac's trackpad rolls on after the fingers left)
            x, steps, mouse = event.position().x(), event.angleDelta().y() / 120, event.globalPosition().toPoint()
            name, laser = self.colour_at(x), self.tools["laser"].geometry()
            if name is not None:
                self.canvas.change_shade(name, steps, mouse)
            elif laser.left() <= x <= laser.right():
                self.canvas.change_hue(steps, mouse)
            else:
                self.canvas.turn_wheel(steps, mouse)
        event.accept()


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


class SizeTip(QWidget):
    """How big the pen is now, next to the mouse while the wheel turns: a dot as big as the line (a ring for the eraser,
    a letter for text) and the number. Over a colour of the bar: the colour as it is now, and how much lighter or darker
    that is; with the laser its colour, and where that is on the colour circle. Clicks go through it, and it goes away
    by itself."""
    LARGEST = 64                                   # a bigger dot isn't drawn bigger: the mouse shows it, and the number

    def __init__(self, canvas: "DrawWindow"):
        super().__init__(canvas, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setWindowTitle("ET-Notes - size")
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.kind, self.value, self.dot, self.colour = "line", 0.0, 18.0, QColor(WHITE)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SIZE_TIP_MS)
        self._timer.timeout.connect(self.hide)

    def showEvent(self, event):
        super().showEvent(event)
        on_top_everywhere(self, top=True)

    def text(self) -> str:
        if self.kind == "shade":
            sign = "+" if round(self.value) > 0 else "−" if round(self.value) < 0 else ""
            return f"{sign}{abs(round(self.value))} %"
        return f"{round(self.value)}°" if self.kind == "laser" else str(round(self.value))

    def show_size(self, kind: str, value: float, colour: QColor, mouse: QPoint, screen: QRect) -> None:
        """Beside the mouse (desktop points), above it, or below it where there is no room; never off the screen."""
        self.kind, self.value, self.colour = kind, value, QColor(colour)
        of_colour = kind in ("shade", "laser")     # not a size: the dot is always as big
        self.dot = 40.0 if of_colour else min(float(self.LARGEST), value)
        side = max(18, math.ceil(self.dot))
        self.setFixedSize(side + (76 if of_colour else 58), side + 16)
        away = 16 + min(60, math.ceil(0 if of_colour else value / 2))
        x, y = mouse.x() + away, mouse.y() - away - self.height()
        if x + self.width() > screen.right():
            x = mouse.x() - away - self.width()
        if y < screen.top():
            y = mouse.y() + away
        self.move(max(screen.left(), min(x, screen.right() - self.width())),
                  max(screen.top(), min(y, screen.bottom() - self.height())))
        self.show()
        self.raise_()
        self.update()
        self._timer.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#3a3b45"), 1))
        p.setBrush(QColor(27, 28, 34, 240))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)
        side = self.height() - 16
        middle, size = QPointF(8 + side / 2, self.height() / 2), self.dot
        font = ui_font()
        font.setWeight(QFont.Weight.DemiBold)
        if self.kind == "text":
            font.setPixelSize(max(8, round(size * 0.9)))
            p.setFont(font)
            p.setPen(self.colour)
            p.drawText(QRectF(8, 0, side, self.height()), Qt.AlignmentFlag.AlignCenter, "A")
        elif self.kind == "laser":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(laser_glow(middle, size / 2, self.value))
            p.drawEllipse(middle, size / 2, size / 2)
        else:
            p.setPen(QPen(QColor(255, 255, 255, 150), 1) if self.kind != "marker" else Qt.PenStyle.NoPen)
            p.setBrush(Qt.BrushStyle.NoBrush if self.kind == "eraser" else self.colour)
            p.drawEllipse(middle, size / 2, size / 2)
        font.setPixelSize(15)
        p.setFont(font)
        p.setPen(QColor(WHITE))
        p.setLayoutDirection(Qt.LayoutDirection.LeftToRight)         # "+30 %", also in Uyghur and Arabic
        p.drawText(QRectF(8 + side, 0, self.width() - side - 10, self.height()), Qt.AlignmentFlag.AlignCenter,
                   self.text())
        p.end()


class OtherLetters(QSyntaxHighlighter):
    """While a Uyghur text is typed: English words in it have the normal font, as in the finished text."""

    def __init__(self, document: QTextDocument):
        super().__init__(document)
        self.name, self.look = "", QTextCharFormat()

    def use(self, font: QFont | None) -> None:
        name = font.toString() if font is not None else ""
        if name != self.name:
            self.name, self.look = name, QTextCharFormat()
            if font is not None:
                self.look.setFont(font)
            self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        if self.name:
            for start, length in other_parts(text):
                self.setFormat(start, length, self.look)


class TextEditor(QTextEdit):
    """Where a text box is typed: over the drawing, see-through, as big as its text, in a dashed frame. While it is
    there every key is for the text, so P types a p. Esc, Ctrl+Enter or a click beside it finishes the text."""

    def __init__(self, canvas: "DrawWindow"):
        super().__init__(canvas)
        self.canvas = canvas
        self._showing = False                      # the text is being put in: that isn't typing
        self._look = ""
        self.setObjectName("textBox")
        self.setAcceptRichText(False)
        self.setAcceptDrops(False)                 # picture files can still be dropped on the drawing
        self.setTabChangesFocus(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setCursorWidth(2)
        self.others = OtherLetters(self.document())
        self.textChanged.connect(self._typed)
        self.hide()

    def begin(self, box: TextBox, click: QPoint | None = None) -> None:
        """Types in box: a new one, or one that was finished before (the caret goes where it was clicked)."""
        self._showing = True
        self.setPlainText(box.text)
        self.document().clearUndoRedoStacks()
        self._showing = False
        self.fit(box)
        self.show()
        self.raise_()
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.moveCursor(QTextCursor.MoveOperation.End)
        if click is not None:
            self.setTextCursor(self.cursorForPosition(self.mapFromParent(click)))

    def fit(self, box: TextBox) -> None:
        """The same font, colour, place and line breaks as the finished text will have."""
        colour = box.colour.name()
        if colour != self._look:
            self._look = colour
            self.setStyleSheet(f"QTextEdit#textBox {{ background: transparent; color: {colour}; padding: 0px;"
                               f" border: 1px dashed {BLUE}; border-radius: 0px; }}")
        self._showing = True
        font, plain = box.font_for(box.text, box.size), box.font_for("", box.size)
        text_document(font, self.document())
        self.others.use(plain if plain.family() != font.family() else None)
        self._showing = False
        self.setGeometry(box.rect.toAlignedRect().adjusted(-1, -1, 1, 1))      # the frame goes around the text
        self.verticalScrollBar().setValue(0)
        self.horizontalScrollBar().setValue(0)

    def _typed(self) -> None:
        if not self._showing:
            self.canvas.text_typed(self.toPlainText())

    def keyPressEvent(self, event):
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier) and not mods & Qt.KeyboardModifier.AltModifier  # (AltGr)
        letter = key_letter(event) if ctrl else ""             # also with a Uyghur or Arabic keyboard
        canvas, clipboard = self.canvas, QGuiApplication.clipboard().mimeData()
        if event.key() == Qt.Key.Key_Escape or (ctrl and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            canvas.finish_text()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.textCursor().insertBlock()        # with Shift too: a finished text has only this kind of new line
        elif ctrl and event.key() == Qt.Key.Key_Space:
            canvas.next_language()
        elif letter == "S":
            canvas.save()
        elif letter == "C" and not self.textCursor().hasSelection():
            canvas.copy()                          # nothing chosen in the text: the whole page, as always
        elif letter == "V" and not (clipboard is not None and clipboard.hasText()):
            canvas.paste()                         # a picture goes on the page, not in the text
        elif letter in ("A", "C", "X", "V", "Z", "Y"):
            {"A": self.selectAll, "C": self.copy, "X": self.cut, "V": self.paste, "Y": self.redo,
             "Z": self.redo if mods & Qt.KeyboardModifier.ShiftModifier else self.undo}[letter]()
        else:
            super().keyPressEvent(event)
        event.accept()                             # no key goes on to the drawing: there it would pick a tool

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            event.accept()                         # (on the drawing the right button rubs out)
            return
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        self.canvas.wheelEvent(event)


class LanguageSign(QToolButton):
    """At the text being typed: the language the keys type now. Windows shows that on its taskbar, but in draw mode the
    taskbar is only a picture. Windows' own keys (Alt+Shift, Win+Space) change it, and so do a click on the sign and
    Ctrl+Space. With one language only there is no sign, and none while recording (it would be in the recording)."""

    def __init__(self, canvas: "DrawWindow"):
        super().__init__(canvas)
        self.canvas = canvas
        self.setObjectName("languageSign")
        self.setStyleSheet("QToolButton#languageSign { color: #e6e7ec; background: #1b1c22; border: 1px solid #3a3b45;"
                           " border-radius: 8px; padding: 2px 4px; }"
                           "QToolButton#languageSign:hover { background: #2c2d36; }")
        self.setIcon(tool_icon("language"))
        self.setIconSize(QSize(15, 15))
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)         # a click leaves the keys with the text (with NoFocus
        self.setFocusProxy(canvas.editor)                      # Qt would give them to the drawing behind the sign)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(canvas.host.t("draw_language", key="Ctrl+Space"))
        self.clicked.connect(canvas.next_language)
        QGuiApplication.inputMethod().localeChanged.connect(self.refresh)      # Windows' keys changed it
        self.hide()

    def refresh(self) -> None:
        """The language as it is now, above the text's frame at its start (or below it, or beside it: where there is
        room, and never under the bar)."""
        canvas = self.canvas
        box = canvas.writing
        name = canvas.host.typing_language() if box is not None and not canvas.recording() else ""
        if not name:
            self.hide()
            return
        if name != self.text():
            self.setText(name)
            self.setFont(canvas.host.text_font(name, 9.5))
            self.setFixedWidth(self.fontMetrics().horizontalAdvance(name) + 34)     # (Qt's own leaves a gap at the end)
        self.adjustSize()
        width, height, area = self.width(), self.height(), canvas.rect()
        frame = box.rect.toAlignedRect()
        bar = QRect(canvas.bar.pos() - canvas.geometry().topLeft(), canvas.bar.size())
        x = frame.right() + 1 - width if box.from_right() else frame.left()
        x = max(4, min(x, area.width() - width - 4))
        places = [QRect(left, top, width, height) for left, top in (
            (x, frame.top() - height - 6), (x, frame.bottom() + 7), (x, bar.bottom() + 7),
            (frame.left() - width - 6, frame.top()), (frame.right() + 7, frame.top()))]
        inside = QRect(x, frame.bottom() - height - 6, width, height)      # (a text as big as the whole screen)
        self.move(next((r for r in places if area.contains(r) and not r.intersects(bar) and not r.intersects(frame)),
                       inside).topLeft())
        self.show()
        self.raise_()

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        event.accept()                             # (the right button, too: on the drawing it rubs out)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        event.accept()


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
        self.shades: dict[str, float] = {}         # how much lighter or darker each colour is, in tenths
        shades = prefs.get("shades") if isinstance(prefs.get("shades"), dict) else {}
        for name in COLOURS:
            low, high = SHADES.get(name, SHADE_RANGE)
            value = shades.get(name)
            self.shades[name] = min(high, max(low, float(value))) if isinstance(value, (int, float)) else 0.0
        self.box = prefs.get("box") if prefs.get("box") in BOXES else BOXES[0]     # the box tool's shape
        value = prefs.get("laser_hue")
        self.laser_hue = float(value) % 360 if isinstance(value, (int, float)) else 0.0     # the laser's colour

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
        self.selected: Stroke | Picture | TextBox | None = None      # with the move tool: what it chose, and what is
        self.hovered: Stroke | Picture | TextBox | None = None       # under the mouse
        self.drag: tuple | None = None             # moving, resizing or turning it: kind, handle, start, its rect
        #                                            and its state then
        self._turn_start: float | None = None      # turning it: which way the mouse was from its middle at first,
        self._pivot = QPointF()                    # and that middle
        self.writing: TextBox | None = None        # the text being typed (its words are in the editor)
        self._written: tuple | None = None         # ... where it was on the page and how, when it is an old one
        self.text_press: tuple | None = None       # a press with the text tool: the text there (or None), the point
        self.text_frame: QRectF | None = None      # the box being dragged for a new text
        self._drag_saved = False
        self.saved: list[Path] = []
        self.type_menu: QMenu | None = None       # the picture type menu, while it is open
        self.crop: QRectF | None = None            # the area: the one part of the page that Copy and Save take
        self.crop_drag: tuple | None = None        # making, moving or resizing it: kind, start, rect, the area before
        self.before_crop = self.tool               # the tool that is back when the area tool is turned off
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
        self.size_tip = SizeTip(self)
        self.editor = TextEditor(self)
        self.language = LanguageSign(self)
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
        self.take_keys()
        self.update_cursor()
        self._show_own(self.bar)
        if hint:
            self.show_toast(self.host.t("draw_hint"), 9000)

    def take_keys(self) -> None:
        """The keyboard is for draw mode now. A window that is never on the screen (the tests and the README pictures)
        doesn't ask Windows for it: it would take the keys from the program somebody types in."""
        if not self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):
            self.activateWindow()
        self.setFocus()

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
        prefs.update(colour=self.colour, box=self.box, laser_hue=round(self.laser_hue, 1),
                     shades={name: round(level, 1) for name, level in self.shades.items() if level},
                     **{kind: round(size, 1) for kind, size in self.sizes.items()})
        self.host.settings.set("draw", prefs)
        self.size_tip.hide()
        self.ink.hide()
        self.bar.hide()
        self.hide()
        self.finished.emit()
        self.deleteLater()

    # ---- the mouse button: the normal mouse for other windows, and back to drawing
    def use_mouse(self, hint: bool = True, clear: bool = True, keep_area: bool = False) -> None:
        """Gives the normal mouse back, to click and type in other windows, on a clean screen: everything drawn and
        written goes, on the boards too (undo on a page brings its own back), and so does the area. Only the bar stays.
        Without clear (the house button, recording) the drawing of the screen stays over the real screen, and lets every
        click through. An area that is recorded stays (keep_area: it is about to be)."""
        self.finish_text()
        busy = self.current is not None or self.drag is not None or self.crop_drag is not None or self.erasing
        if self._done or busy:
            self.bar.sync()                        # a click while a line is still being drawn changes nothing
            return
        if clear:
            self.clear_all()
        if (clear or not self.mouse_mode) and not keep_area and not self.recording():
            self.crop_off()
        if self.mouse_mode:
            self.bar.sync()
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
        self.crop_bar.hide()
        self.ink.refresh()
        self._show_own(self.ink)                   # the drawing shows over the real screen before this window goes
        self.hide()                                # and Windows gives the keys to the window under it again
        self.bar.raise_()
        self.bar.sync()
        prefs = self.host.settings.get("draw")
        prefs = dict(prefs) if isinstance(prefs, dict) else {}
        if hint and prefs.get("mouse_hint") != 2:  # the first time: how to draw again (1.4.0's hint was another one)
            prefs["mouse_hint"] = 2
            self.host.settings.set("draw", prefs)
            self.ink.show_toast(self.host.t("draw_mouse_hint", key=self.host.shortcut_text("draw_shortcut")), 7000)

    def go_home(self) -> None:
        """The house button: ET-Notes opens; the drawing and the bar stay, with the normal mouse."""
        self.use_mouse(hint=False, clear=False)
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
        self.size_tip.hide()
        self.ink.hide()
        if IS_MAC or not record.kept_out(self.bar):     # kept out of a recording it isn't in the picture anyway, and
            self.bar.hide()                             # Windows 10 records a black box when it shows again
        self._return_timer.start(wait_ms)

    def _back_to_drawing(self) -> None:
        self._returning = False
        if self._done or not self.mouse_mode:
            return
        self.set_screen(self.host.screen_picture(self))
        self.mouse_mode = False
        if self.crop is not None and not self.recording():
            self.set_crop(None)                    # it was a part of the old picture (the one being recorded stays)
        self.open()
        self.host.focus(self)
        pending, self._then = self._then, []
        for then in pending:
            then()
        self.bar.sync()

    def closeEvent(self, event):                   # Alt+F4
        event.accept()
        self.finish()

    # ---- painting
    def rebuild(self) -> None:
        """Draws everything again (after undo, erasing, moving something or another page)."""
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
        if self.writing is not None:
            self.writing.paint_edge(p)             # (the letters are the editor's, over this)
        elif self.tool == "text":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(BLUE), 1.2, Qt.PenStyle.DashLine))
            if self.text_frame is not None:        # the box being dragged,
                p.drawRect(self.text_frame)
            elif self.hovered is not None:         # or the text a click would change
                self._paint_frame(p, self.hovered)
        if self.tool == "move":
            p.setBrush(Qt.BrushStyle.NoBrush)
            if self.hovered is not None and self.hovered is not self.selected:
                p.setPen(QPen(QColor(BLUE), 1.5, Qt.PenStyle.DashLine))
                self._paint_frame(p, self.hovered)
            if self.selected is not None:
                p.setPen(QPen(QColor(BLUE), 1.5))
                self._paint_frame(p, self.selected, handles=True)
        if self.trail:
            self._paint_trail(p)
        if self.crop is not None:
            self._paint_crop(p)
        p.end()

    def _paint_frame(self, p: QPainter, item: Stroke | Picture | TextBox, handles: bool = False) -> None:
        """The frame around something, turned as it is, in the pen that is set. handles: also the squares that make
        it bigger or smaller, and the round arrow in its middle that turns it."""
        p.save()
        item.turn(p)
        p.drawRect(item.rect)
        if handles:
            p.setBrush(QColor(WHITE))
            for spot in item.handles():
                p.drawRect(QRectF(spot.x() - HANDLE, spot.y() - HANDLE, 2 * HANDLE, 2 * HANDLE))
            if self.has_grip(item):
                p.drawEllipse(item.pivot(), GRIP, GRIP)
                paint_turn_sign(p, item.pivot(), GRIP * 0.52, QColor(BLUE), 1.7)
        p.restore()

    def _paint_trail(self, p: QPainter) -> None:
        """The laser line: a glow that fades out. Parts of about the same age are drawn as one line, so the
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
            for width, alpha, light in ((16, 0.16, 0.58), (8, 0.4, 0.59), (3, 1.0, 0.94)):
                c = laser_colour(self.laser_hue, light, alpha * level)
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
        return {"marker": "marker", "eraser": "eraser", "text": "text", "laser": None, "move": None,
                "crop": None}.get(self.tool, "line")

    def shade(self, name: str) -> QColor:
        """A colour of the bar, as light or dark as it is now."""
        return shaded(name, self.shades[name])

    def colour_value(self) -> QColor:
        return self.shade(self.colour)

    def press_tool(self, name: str) -> None:
        """A tool's button or key. The area tool's is a switch: pressed again it turns the tool off and takes the area
        away."""
        if name == "crop" and (self.crop is not None or (self.tool == "crop" and not self.mouse_mode)):
            self.crop_off()
        else:
            self.set_tool(name)

    def set_tool(self, name: str) -> None:
        if self.mouse_mode:                        # a tool in mouse mode means drawing again
            self.draw_again(lambda: self.set_tool(name))
            return
        if name not in TOOLS or self.current is not None or self.drag is not None or self.crop_drag is not None:
            return
        self.finish_text()
        if name == "crop" and self.tool != "crop":
            self.before_crop = self.tool
        self.tool = name
        if name != "move":
            self.selected = self.hovered = None
        self.update()                              # the area's handles show with the area tool only
        self.bar.sync()
        self.update_cursor()
        if name == "crop" and self.crop is None:
            self.show_toast(self.host.t("draw_crop_hint"), 5000)
        elif name == "text" and not any(isinstance(item, TextBox) for item in self.page.items):
            self.show_toast(self.host.t("draw_text_hint"), 7000)

    def crop_off(self) -> None:
        """Turns the area tool off: the area goes, and the tool used before is back. Not while the area is recorded."""
        if self.recording() or self.crop_drag is not None:
            self.bar.sync()
            return
        if self.tool == "crop":
            self.tool = self.before_crop
            self.toast.hide()                      # (how to make an area)
        self.set_crop(None)
        self.update_cursor()

    def set_box(self, shape: str) -> None:
        """The box tool's shape, square or round corners. Choosing one picks the tool, too."""
        if shape in BOXES:
            self.box = shape
            self.bar.show_box()
            self.set_tool("box")

    def set_colour(self, name: str) -> None:
        if self.mouse_mode:
            self.draw_again(lambda: self.set_colour(name))
            return
        if name not in COLOURS:
            return
        self.colour = name
        self._colour_writing()
        if self.tool in ("eraser", "move", "laser", "crop"):
            self.set_tool("pen")                   # choosing a colour means drawing
        self.bar.sync()
        self.update_cursor()

    def _colour_writing(self) -> None:
        """The text being typed takes the bar's colour."""
        if self.writing is not None:
            self.writing.colour, self.writing.ink = self.colour_value(), (self.colour, self.shades[self.colour])
            self._show_writing()

    def change_shade(self, name: str, steps: float, mouse: QPoint | None = None) -> None:
        """The mouse wheel over a colour of the bar: that colour is picked, and gets lighter or darker by a tenth per
        turn. Its dot on the bar, the pen and the text being typed show it at once, and how much it is next to the
        mouse. In mouse mode it stays mouse mode."""
        if name not in COLOURS or not steps or self._done:
            return
        if not self.mouse_mode and (name != self.colour or self.tool in ("eraser", "move", "laser", "crop")):
            self.set_colour(name)
        self.colour = name
        low, high = SHADES.get(name, SHADE_RANGE)
        level = self.shades[name] + steps
        if abs(steps) >= 1:
            level = round(level)                   # whole steps with a wheel; a touchpad's small ones add up
        self.shades[name] = float(min(high, max(low, level)))
        self.bar.show_colour(name)
        self._colour_writing()
        self.bar.sync()
        self.update_cursor()
        self._show_tip("shade", self.shades[name] * 10, self.colour_value(), mouse)

    def turn_wheel(self, steps: float, mouse: QPoint | None = None) -> None:
        """The mouse wheel (here or over the bar) and + / -: another colour for the laser, another size for the rest."""
        if self.tool == "laser":
            self.change_hue(steps, mouse)
        else:
            self.change_size(steps, mouse)

    def change_hue(self, steps: float, mouse: QPoint | None = None) -> None:
        """The laser's colour goes round the colour circle: red, orange, yellow, green, blue, violet, and red again. The
        line that is still glowing changes with it."""
        if not steps or self._done:
            return
        hue = self.laser_hue + steps * HUE_STEP
        if abs(steps) >= 1:
            hue = round(hue / HUE_STEP) * HUE_STEP      # whole steps with a wheel; a touchpad's small ones add up
        self.laser_hue = float(hue % 360)
        self.bar.show_laser()
        self.update_cursor()
        self.update()
        self._show_tip("laser", self.laser_hue, laser_colour(self.laser_hue), mouse)

    def _show_tip(self, kind: str, value: float, colour: QColor, mouse: QPoint | None) -> None:
        """The new size or shade, next to the mouse."""
        if self.recording() in ("countdown", "recording"):
            return                                 # it would be in the recording
        if self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen):     # the tests and the README pictures
            self.size_tip.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.size_tip.show_size(kind, value, colour, mouse if mouse is not None else QCursor.pos(), self.geometry())

    def change_size(self, steps: float, mouse: QPoint | None = None) -> None:
        """The pen, the highlighter, the shapes, the text or the eraser get bigger or smaller, by at least one point per
        turn of the wheel. The line being drawn or the text being typed changes at once, and the new size shows next to
        the mouse."""
        kind = self.size_kind()
        if kind is None or not steps or self._done:
            return
        _, low, high = SIZES[kind]
        size = self.sizes[kind]
        grown = size * SIZE_STEPS.get(kind, 1.2) ** steps
        size = max(grown, size + steps) if steps > 0 else min(grown, size + steps)
        if abs(steps) >= 1:
            size = round(size)                     # whole numbers with a wheel; a touchpad's small steps add up
        size = self.sizes[kind] = float(min(high, max(low, size)))
        if self.current is not None:
            line, colour, _, points = self.current
            self.current = (line, colour, size, points)
            self.update()
        if self.writing is not None:
            self.writing.size = size
            self._show_writing()
        self.update_cursor()
        colour = self.colour_value()
        if kind == "marker":
            colour.setAlphaF(0.75)
        self._show_tip(kind, size, colour, mouse)

    def show_page(self, name: str) -> None:
        """W, K and the board buttons: the white or black board, and back to the screen with the same key."""
        if self.mouse_mode:
            self.draw_again(lambda: self.show_page(name))
            return
        if name == self.page.name:
            name = "screen"
        if name not in self.pages or self.current is not None:
            return
        self.finish_text()
        self.page = self.pages[name]
        self.selected = self.hovered = None
        self.drag = None
        if self.crop_drag is not None:             # the area stays (on every page), as it is now
            self.set_crop(self.crop)
        self.trail.clear()
        board = self.page.background
        if isinstance(board, QColor) and self.colour in ("black", "white") \
                and abs(lightness(self.colour_value()) - lightness(board)) < 45:
            self.colour = "white" if name == "black" else "black"      # a black pen wouldn't show on the black board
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
        elif self.tool == "text":
            self.setCursor(Qt.CursorShape.IBeamCursor)
        elif self.tool == "eraser":
            self.setCursor(ring_cursor(self.sizes["eraser"], ratio))
        elif self.tool == "laser":
            self.setCursor(laser_cursor(ratio, self.laser_hue))
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    # ---- undo, clear, delete
    def undo(self) -> None:
        self._step(self.page.undo, self.page.redo)

    def redo(self) -> None:
        self._step(self.page.redo, self.page.undo)

    def _step(self, source: list, target: list) -> None:
        self.finish_text()                         # (a text just typed is what undo takes away)
        if not source or self.current is not None or self.drag is not None:
            return
        target.append(self.page.snapshot())
        self.page.restore(source.pop())
        if self.selected not in self.page.items:
            self.selected = None
        self.hovered = None
        self.rebuild()

    def clear(self) -> None:
        self.finish_text()
        if not self.page.items:
            return
        self.page.remember()
        self.page.items = []
        self.selected = self.hovered = None
        self.rebuild()

    def clear_all(self) -> None:
        """The mouse button: nothing is left on the screen and on the boards. Undo on a page brings its own back."""
        for page in self.pages.values():
            if page.items:
                page.remember()
                page.items = []
        self.selected = self.hovered = None
        self.rebuild()

    def delete(self) -> None:
        """Delete: what the move tool chose, or everything on the page when nothing is chosen (Ctrl+Z brings it
        back)."""
        if self.selected is not None and self.selected in self.page.items:
            self.page.remember()
            self.page.items.remove(self.selected)
            self.selected = self.hovered = None
            self.rebuild()
        else:
            self.clear()

    # ---- texts
    def text_font(self, text: str, size: float) -> QFont:
        """The font of a text box whose letters are size points high: ET-Notes' own choice (a Uyghur font for Uyghur,
        which it makes bigger where the font draws small), a little bolder so it reads well on a picture."""
        plain, font = self.host.text_font("", 10), QFont(self.host.text_font(text, 10))
        font.setPixelSize(max(1, round(size * font.pointSizeF() / max(1.0, plain.pointSizeF()))))
        if font.family() == plain.family():
            font.setWeight(QFont.Weight.DemiBold)
        font.setStyleStrategy(QFont.StyleStrategy.NoSubpixelAntialias)     # the same while typing and afterwards
        return font

    def new_text(self, start: QPointF, text: str = "", wrap: float | None = None) -> TextBox:
        """A text box in the chosen colour and size that starts at start (its first line's left end; the right end for
        text from the right)."""
        box = TextBox(self.text_font, self.page, QRectF(self.rect()), start, self.colour_value(), self.sizes["text"],
                      text, wrap, self.layoutDirection() == Qt.LayoutDirection.RightToLeft)
        box.ink = (self.colour, self.shades[self.colour])
        return box

    def text_at(self, point: QPointF) -> TextBox | None:
        """The text under the mouse; none where a picture pasted later covers it, so a new one can go on that."""
        item = next((item for item in reversed(self.page.items)
                     if isinstance(item, (Picture, TextBox)) and item.contains(point)), None)
        return item if isinstance(item, TextBox) else None

    def write_at(self, point: QPointF, frame: QRectF | None = None) -> None:
        """A new text to type: its first line is where the click was, or in the box that was dragged."""
        if frame is not None:
            corner = frame.topLeft() + QPointF(TEXT_MARGIN, TEXT_MARGIN)
            self._begin_text(self.new_text(corner, wrap=max(frame.width(), self.sizes["text"] * 2)))
            return
        box = self.new_text(point)
        line = box.rect.height() - 2 * TEXT_MARGIN
        box.start = QPointF(point.x(), point.y() - line / 2)
        box.layout()
        self._begin_text(box)

    def change_text(self, box: TextBox, click: QPointF | None = None) -> None:
        """Types in a finished text again. The colour and the size of the bar become its own."""
        self.finish_text()
        self._written = (self.page.items.index(box), box.state())
        self.page.items.remove(box)
        self.sizes["text"] = min(SIZES["text"][2], box.size)
        if box.ink is not None:
            self.colour, self.shades[box.ink[0]] = box.ink
            self.bar.show_colour(self.colour)
        self._begin_text(box, box.local(click) if click is not None else None)     # (it is typed straight)

    def _begin_text(self, box: TextBox, click: QPointF | None = None) -> None:
        self.writing = box
        self.selected = self.hovered = None
        self.editor.begin(box, click.toPoint() if click is not None else None)
        self.language.refresh()
        self.rebuild()

    def text_typed(self, text: str) -> None:
        """The editor's text changed: the box grows with it (and goes to the right when Uyghur or Arabic begins)."""
        if self.writing is not None:
            self.writing.text = text
            self._show_writing()

    def _show_writing(self) -> None:
        self.writing.layout()
        self.editor.fit(self.writing)
        self.language.refresh()                    # it stays at the frame, which grows
        self.update()

    def next_language(self) -> None:
        """The sign at the text and Ctrl+Space: the keys type the next language."""
        self.host.next_typing_language()
        self.language.refresh()

    def finish_text(self) -> bool:
        """The text being typed becomes part of the drawing; an empty one is forgotten (an old one that was emptied is
        taken away, and Ctrl+Z brings it back). True when a text was finished."""
        box, self.writing = self.writing, None
        self.text_press = self.text_frame = None   # a press with the text tool that is still going on is over too
        if box is None:
            return False
        written, self._written = self._written, None
        self.editor.hide()
        self.language.hide()
        self.setFocus()
        empty, now = not box.text.strip(), box.state()
        if written is None:
            if not empty:
                self.page.remember()
                self.page.items.append(box)
        else:
            index, before = written
            box.restore(before)                    # as it was, so undo goes back to that
            self.page.items.insert(index, box)
            if empty:
                self.page.remember()
                self.page.items.remove(box)
            elif now != before:
                self.page.remember()
                box.restore(now)
        self.rebuild()
        return not empty

    def _press_text(self, point: QPointF) -> None:
        """The text tool: a click on a text changes it, dragging moves it; anywhere else a click starts a new one and
        dragging makes a box for it."""
        self.text_press = (self.text_at(point), point)

    def _drag_text(self, point: QPointF) -> None:
        box, start = self.text_press
        if self.text_frame is None and (point - start).manhattanLength() < 6:
            return
        if box is None:
            self.text_frame = QRectF(start, point).normalized()
            self.update()
            return
        self.text_press = None                     # a text: it moves, as with the move tool
        self.drag = ("move", None, start, QRectF(box.rect), box.state())
        self._drag_saved = False
        self.selected = box
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self._drag_to(point)

    def _release_text(self, point: QPointF) -> None:
        (box, start), frame = self.text_press, self.text_frame
        self.text_press = self.text_frame = None
        if box is not None:
            self.change_text(box, point)
        elif frame is not None and frame.width() >= 30:
            self.write_at(start, frame)
        else:
            self.write_at(start)

    def _hover_text(self, point: QPointF) -> None:
        hovered = self.text_at(point)
        if hovered is not self.hovered:
            self.hovered = hovered
            self.update()

    # ---- pictures, and the move tool
    def paste(self) -> None:
        if self.mouse_mode:
            self.draw_again(self.paste)
            return
        self.finish_text()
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

    def movable_at(self, point: QPointF) -> Stroke | Picture | TextBox | None:
        """What the move tool takes there. From the top down: a line right under the mouse, else one close beside it,
        else a picture or a text. With none of them there it is the smallest box or circle around the mouse; what was
        chosen before counts too, anywhere in its frame."""
        near = None
        for item in reversed(self.page.items):
            if isinstance(item, Stroke):
                if item.touches(point, 1.0):
                    return item
                if near is None and item.touches(point, GRAB):
                    near = item
            elif item.contains(point):
                return near or item
        around = [item for item in self.page.items if isinstance(item, Stroke)
                  and (item.is_around(point) or item is self.selected and item.contains(point))]
        return near or min(around, key=lambda item: item.rect.width() * item.rect.height(), default=None)

    def handle_at(self, point: QPointF) -> int | None:
        """Which handle of the chosen one is under the mouse. On something tiny they would cover all of it, so nearer to
        its middle than to a handle it moves."""
        if self.selected is None:
            return None
        point = self.selected.local(point)         # (a turned one: as its own frame sees the mouse)
        middle = (point - self.selected.rect.center()).manhattanLength()
        for number, spot in enumerate(self.selected.handles()):
            away = point - spot
            if max(abs(away.x()), abs(away.y())) <= HANDLE + 3 and away.manhattanLength() < middle:
                return number
        return None

    @staticmethod
    def has_grip(item: Stroke | Picture | TextBox) -> bool:
        """Does the chosen one show the round arrow in its middle? Only with room left around it to take and move it;
        a dot has none."""
        if item.kind == "arrow":
            way = item.points[-1] - item.points[0]
            return math.hypot(way.x(), way.y()) >= GRIP_ARROW
        return bool(item.handles()) and min(item.rect.width(), item.rect.height()) >= GRIP_ROOM

    def turn_at(self, point: QPointF) -> bool:
        """Is the mouse where the chosen one is turned: a little outside one of its corners (an arrow: past one of its
        ends), or on the round arrow in its middle? (Its handles come first: handle_at.)"""
        item = self.selected
        if item is None or not item.handles():
            return False
        point, pivot = item.local(point), item.pivot()
        reach = math.hypot(point.x() - pivot.x(), point.y() - pivot.y())
        if self.has_grip(item) and reach <= GRIP:
            return True
        if item.kind != "arrow" and item.rect.contains(point):
            return False
        for spot in item.handles():
            if math.hypot(point.x() - spot.x(), point.y() - spot.y()) <= TURN_REACH and (
                    item.kind != "arrow" or reach > math.hypot(spot.x() - pivot.x(), spot.y() - pivot.y())):
                return True
        return False

    def _corner_cursor(self, handle: int) -> Qt.CursorShape:
        """The mouse over a corner: an arrow along the way that corner is pulled, also when it is turned."""
        item = self.selected
        if not item.angle:
            return Qt.CursorShape.SizeFDiagCursor if handle in (0, 2) else Qt.CursorShape.SizeBDiagCursor
        way = item.on_page(item.handles()[handle]) - item.rect.center()
        return (Qt.CursorShape.SizeHorCursor, Qt.CursorShape.SizeFDiagCursor, Qt.CursorShape.SizeVerCursor,
                Qt.CursorShape.SizeBDiagCursor)[round(math.degrees(math.atan2(way.y(), way.x())) / 45) % 4]

    def _hover(self, point: QPointF) -> None:
        handle = self.handle_at(point)
        turn = handle is None and self.turn_at(point)
        hovered = self.movable_at(point) if handle is None and not turn else None
        if turn:
            self.setCursor(turn_cursor(self.devicePixelRatioF()))
        elif handle is not None and self.selected.kind == "arrow":
            self.setCursor(Qt.CursorShape.CrossCursor)
        elif handle is not None:
            self.setCursor(self._corner_cursor(handle))
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor if hovered else Qt.CursorShape.ArrowCursor)
        if hovered is not self.hovered:
            self.hovered = hovered
            self.update()

    def _press_move(self, point: QPointF) -> None:
        handle = self.handle_at(point)
        if handle is not None:
            self.drag = ("resize", handle, point, QRectF(self.selected.rect), self.selected.state())
        elif self.turn_at(point):
            self.drag = ("turn", None, point, QRectF(self.selected.rect), self.selected.state())
            self._pivot, self._turn_start = self.selected.pivot(), None
            self._turn_to(point)                   # (which way the mouse is from the middle now)
        else:
            self.selected = self.movable_at(point)
            self.drag = ("move", None, point, QRectF(self.selected.rect), self.selected.state()) if self.selected \
                else None
            if self.selected:
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self._drag_saved = False
        self.update()

    def _drag_to(self, point: QPointF, shift: bool = False) -> None:
        kind, handle, start, rect, state = self.drag
        if kind == "turn":
            self._turn_to(point, shift)
            return
        if not self._drag_saved:
            if (point - start).manhattanLength() < 2:
                return
            self.page.remember()
            self._drag_saved = True
        item = self.selected
        angle = item.angle if kind == "resize" else 0.0
        if kind == "move":
            item.move_to(rect.topLeft() + point - start)
        else:
            if angle:                              # a turned one: the mouse as its own frame sees it
                point, start = turned(point, rect.center(), -angle), turned(start, rect.center(), -angle)
            if isinstance(item, Stroke):
                item.resize(handle, point - start, state, shift)
            else:                                  # a corner: it keeps its shape, and the other corner stays
                fixed = corners(rect)[(handle + 2) % 4]
                scale = max(abs(point.x() - fixed.x()) / max(1.0, rect.width()),
                            abs(point.y() - fixed.y()) / max(1.0, rect.height()))
                scale = max(scale, 16 / max(1.0, min(rect.width(), rect.height())))
                item.resize_from(state, scale)
                width, height = item.rect.width(), item.rect.height()
                item.move_to(QPointF(fixed.x() - width if handle in (0, 3) else fixed.x(),
                                     fixed.y() - height if handle in (0, 1) else fixed.y()))
            if angle:                              # it turns around its middle, which is elsewhere now: back, so
                across = (handle + 2) % 4          # the other corner stays where it is on the page
                stays = turned(corners(rect)[across], rect.center(), angle)
                item.move_to(item.rect.topLeft() + stays - item.on_page(corners(item.rect)[across]))
        self.fast = True
        self.rebuild()

    def _turn_to(self, point: QPointF, shift: bool = False) -> None:
        """Turns the chosen one as the mouse goes around its middle. Right at the middle (a drag that starts on the
        round arrow) no way is told yet: it starts turning when the mouse is a little away. Shift: in steps; else it
        stops at straight when it is close to that."""
        state, way = self.drag[4], point - self._pivot
        if math.hypot(way.x(), way.y()) < GRIP + 4:
            return
        now = math.degrees(math.atan2(way.y(), way.x()))
        if self._turn_start is None:
            self._turn_start = now
            return
        facing = self.selected.facing(state)
        to = facing + now - self._turn_start
        step = TURN_STEP if shift else 90
        near = round(to / step) * step
        if shift or abs(to - near) <= TURN_SNAP:
            to = near
        if not self._drag_saved:
            if abs(to - facing) < 0.01:
                return
            self.page.remember()
            self._drag_saved = True
        self.selected.turn_from(state, to - facing)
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
        self.bar.sync()                            # its button is lit as long as there is an area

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
        """Rubs out every line and text the eraser touches on its way from start to end."""
        radius = self.sizes["eraser"] / 2
        steps = max(1, math.ceil(math.hypot(end.x() - start.x(), end.y() - start.y()) / max(2.0, radius / 2)))
        lines = [item for item in self.page.items if isinstance(item, (Stroke, TextBox))]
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
        self.size_tip.hide()
        self.bar.more.hide()
        if self.writing is not None:                   # a click beside the text finishes it, and does nothing else;
            typed = self.finish_text()                 # with nothing typed yet it is where the text should go instead
            if button != Qt.MouseButton.LeftButton or (typed and self.text_at(point) is None):
                return
        if button == Qt.MouseButton.RightButton and self.tool != "move" and self.current is None \
                and self.crop_drag is None and self.text_press is None and self.drag is None:
            self._start_erasing(point)                # the right button rubs out, whatever the tool
            return
        if button != Qt.MouseButton.LeftButton or self.erasing or self.crop_drag is not None:
            return
        if self.tool == "text":
            self._press_text(point)
        elif self.tool == "move":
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
            self.current = (self.box if self.tool == "box" else self.tool, self.colour_value(), width, points)
            self.update(self._live_rect())

    def mouseDoubleClickEvent(self, event):
        """A quick second click is still a click (a dot, a new line); on a text the move tool chose it changes it."""
        box = self.movable_at(event.position()) if self.tool == "move" else None
        if isinstance(box, TextBox) and event.button() == Qt.MouseButton.LeftButton:
            self.drag = None
            self.set_tool("text")
            self.change_text(box, event.position())
            return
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
            self._drag_to(point, bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        elif self.text_press is not None:
            self._drag_text(point)
        elif self.tool == "text":
            self._hover_text(point)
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
        elif self.text_press is not None and button == Qt.MouseButton.LeftButton:
            self._release_text(event.position())
        elif self.drag is not None and button == Qt.MouseButton.LeftButton:
            self.drag = None
            if self.fast:
                self.fast = False
                self.rebuild()
            if self.tool == "text":                # it was moved with the text tool
                self.selected = None
                self.update_cursor()
                self._hover_text(event.position())
            else:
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
        self.update(stroke.rect.toAlignedRect().united(rect))
        self.bar.sync()

    def wheelEvent(self, event):
        if event.phase() != Qt.ScrollPhase.ScrollMomentum:      # (a Mac's trackpad rolls on after the fingers left)
            self.turn_wheel(event.angleDelta().y() / 120, event.globalPosition().toPoint())
        event.accept()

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
            self.turn_wheel(1)
        elif key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore) or vk in (VK_SUBTRACT, VK_OEM_MINUS):
            self.turn_wheel(-1)
        elif letter and not (ctrl or alt):
            tools = {key_: name for name, key_ in TOOLS.items()}
            if letter in tools:
                self.press_tool(tools[letter])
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
        """Esc stops what is going on first (a text, a line, a change of the area, a recording, what the move tool
        chose, the area); with nothing going on it ends draw mode."""
        if self.bar.more.isVisible():
            self.bar.more.hide()
        elif self.writing is not None:
            self.finish_text()
        elif self.text_press is not None:
            self.text_press = self.text_frame = None
            self.update()
        elif self.current is not None:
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
        self.finish_text()
        self.host.copy_picture(self.picture())    # on the clipboard, and into Quick view
        self.show_toast(self.host.t("draw_copied"))

    def save(self) -> None:
        """Saves the page (or the area) in the pictures folder, as the picture type setting says."""
        if self.mouse_mode:
            self.draw_again(self.save)
            return
        self.finish_text()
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
        self.finish_text()
        busy = self.current is not None or self.drag is not None or self.crop_drag is not None or self.erasing
        if state or busy or self._done or self._returning or self.recorder.busy() or kind not in ("video", "gif"):
            return
        if self.page.name == "screen" and not self.mouse_mode:
            self.use_mouse(hint=False, clear=False, keep_area=True)    # the real screen, with the drawing over it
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
        self.size_tip.hide()
        self.crop_bar.hide()
        self.language.hide()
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
        self.bar.show_recording(self.rec_kind, "0:00")
        hide_tip()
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
        self.language.refresh()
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
        self.finish_text()
        images = pictures_from(event.mimeData())
        if images:
            event.acceptProposedAction()
            self.add_pictures(images, event.position())
            self.take_keys()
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
        place, more = tools.pos() - self.geometry().topLeft(), tools.more
        return {"visible": self.isVisible(), "page": self.page.name, "tool": self.tool, "colour": self.colour,
                "box": self.box, "laser_hue": round(self.laser_hue, 1),
                "shades": {name: level for name, level in self.shades.items() if level},
                "ink_colour": self.colour_value().name(),
                "lit": [name for name, button in [("mouse", tools.mouse), *tools.tools.items()] if button.isChecked()],
                "more": {"shape": more.shape, "button": on_bar(more.button), "window": int(more.winId())}
                if more.isVisible() else None,
                "sizes": {kind: round(size, 2) for kind, size in self.sizes.items()},
                "items": {name: [item.kind for item in page.items] for name, page in self.pages.items()},
                "texts": [[item.text, rect(item.rect), item.colour.name(), round(item.size, 1)]
                          for item in self.page.items if isinstance(item, TextBox)],
                "writing": {"text": self.writing.text, "rect": rect(self.writing.rect), "size": self.writing.size,
                            "colour": self.writing.colour.name(), "keys": self.editor.hasFocus()}
                if self.writing is not None else None,
                "language": [self.language.text(), rect(QRectF(self.language.geometry()))]
                if self.language.isVisible() else None,
                "size_tip": self.size_tip.text() if self.size_tip.isVisible() else "",
                "widths": [item.width for item in self.page.items if isinstance(item, Stroke)],
                "lines": [[item.kind, rect(item.rect)] for item in self.page.items if isinstance(item, Stroke)],
                "pictures": [rect(item.rect) for item in self.page.items if isinstance(item, Picture)],
                "angles": [round(item.angle, 1) for item in self.page.items],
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
