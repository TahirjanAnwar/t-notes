"""Draws assets/t-notes.png and assets/t-notes.ico with Qt, so no extra packages are needed.

The sky blue of East Turkistan's flag, the Kok Bayraq (#0099FF, the same as T-Player and Terjiman), with a white
note page: a folded corner and three written lines.

    .venv\\Scripts\\python.exe tools\\make_icon.py
"""
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

ROOT = Path(__file__).resolve().parents[1]
SIZE = 1024                                     # drawn large, then shrunk, for smooth edges
BLUE = QColor(0, 153, 255)
FOLD_BLUE = QColor("#b3e0ff")
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def draw() -> QImage:
    s = SIZE
    image = QImage(s, s, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(BLUE)
    painter.drawRoundedRect(QRectF(0, 0, s, s), s * 0.225, s * 0.225)

    left, top, right, bottom, fold = s * 0.23, s * 0.15, s * 0.77, s * 0.85, s * 0.17
    page = QPainterPath()
    page.moveTo(left, top)
    page.lineTo(right - fold, top)
    page.lineTo(right, top + fold)
    page.lineTo(right, bottom)
    page.lineTo(left, bottom)
    page.closeSubpath()
    round_pen = QPen(QColor("white"), s * 0.07, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                     Qt.PenJoinStyle.RoundJoin)
    painter.setPen(round_pen)
    painter.setBrush(QColor("white"))
    painter.drawPath(page)

    corner = QPainterPath()
    corner.moveTo(right - fold, top)
    corner.lineTo(right - fold, top + fold)
    corner.lineTo(right, top + fold)
    corner.closeSubpath()
    round_pen.setColor(FOLD_BLUE)
    round_pen.setWidthF(s * 0.05)
    painter.setPen(round_pen)
    painter.setBrush(FOLD_BLUE)
    painter.drawPath(corner)

    line = QPen(BLUE, s * 0.075, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(line)
    start = left + s * 0.11
    for y, end in ((0.45, right - s * 0.11), (0.61, right - s * 0.11), (0.77, left + s * 0.32)):
        painter.drawLine(QPointF(start, s * y), QPointF(end, s * y))
    painter.end()
    return image


def shrink(image: QImage, size: int) -> QImage:
    while image.width() > size * 2:              # halve step by step: smoother than one big jump
        image = image.scaled(image.width() // 2, image.height() // 2, Qt.AspectRatioMode.IgnoreAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    return image.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def png(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def ico(images: list[QImage]) -> bytes:
    """A .ico file whose pictures are stored as PNG (Windows Vista and later read these)."""
    blobs = [png(image) for image in images]
    offset = 6 + 16 * len(blobs)
    header, entries, body = struct.pack("<HHH", 0, 1, len(blobs)), b"", b""
    for image, blob in zip(images, blobs):
        side = image.width() if image.width() < 256 else 0
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(blob), offset + len(body))
        body += blob
    return header + entries + body


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    big = draw()
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    shrink(big, 256).save(str(assets / "t-notes.png"))
    (assets / "t-notes.ico").write_bytes(ico([shrink(big, s) for s in SIZES]))
    print("wrote", assets / "t-notes.png", "and", assets / "t-notes.ico")
