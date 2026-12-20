"""Pictures for ET-Notes: saving one as a PNG, as a JPG that looks the same, or as whichever of the two files is
smaller; the little pictures Quick view shows; moving files to the Recycle Bin.

What the JPG setting rests on (tested on screenshots of an app, a page of text and a white board, on photos, and on
an app showing a video):
  - quality 92 with every colour pixel kept (4:4:4; the usual 4:2:0 smears coloured text and lines) shows no
    difference from the PNG: under 0.01% of the pixels are more than 32 steps (of 255) off
  - for photos and video frames that JPG is 4 to 10 times smaller than the PNG, for an app showing a video about 2
    times; but for screenshots of apps and text the PNG is the smaller file (the JPG is 1.5 to 5 times bigger).
    "Smallest" therefore makes both and keeps the smaller one.
A picture with see-through parts always stays a PNG: a JPG can't keep them.
"""
from __future__ import annotations

import io
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QFile, QIODevice, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter

TYPES = ("png", "jpg", "smallest")       # the picture type setting
JPG_QUALITY = 92
THUMB = QSize(192, 120)                  # Quick view's little pictures (shown at half that size: sharp at 200%)


def unique_path(folder: Path, name: str, suffix: str) -> Path:
    """folder/name.suffix, or "name (2).suffix" and so on when that is taken."""
    path, number = folder / f"{name}{suffix}", 2
    while path.exists():
        path, number = folder / f"{name} ({number}){suffix}", number + 1
    return path


def png_bytes(image: QImage) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise OSError("the picture could not be made into a PNG")
    buffer.close()
    return bytes(data)


def _pillow(image: QImage, mode: str):
    """The picture for Pillow: "RGB" (made opaque) or "RGBA"."""
    from PIL import Image                       # ET-Notes starts quicker without it
    if mode == "RGBA":
        image = image.convertToFormat(QImage.Format.Format_ARGB32)        # B, G, R, A in memory
        raw = "BGRA"
    else:
        image = image.convertToFormat(QImage.Format.Format_RGB32)         # B, G, R, (255) in memory
        raw = "BGRX"
    data = bytes(image.constBits())             # (the converted picture is kept in a name while it is read)
    return Image.frombuffer(mode, (image.width(), image.height()), data, "raw", raw, image.bytesPerLine(), 1)


def see_through(image: QImage) -> bool:
    """Does the picture have see-through parts (which a JPG can't keep)?"""
    if not image.hasAlphaChannel():
        return False
    return _pillow(image, "RGBA").getextrema()[3][0] < 255


def jpg_bytes(image: QImage) -> bytes:
    out = io.BytesIO()
    _pillow(image, "RGB").save(out, "JPEG", quality=JPG_QUALITY, subsampling=0, optimize=True, progressive=True)
    return out.getvalue()


def encode(image: QImage, kind: str) -> tuple[bytes, str]:
    """The picture as a file: its bytes and ".png" or ".jpg". kind is the setting: "png", "jpg" or "smallest"."""
    if kind not in ("jpg", "smallest") or see_through(image):
        return png_bytes(image), ".png"
    jpg = jpg_bytes(image)
    if kind == "jpg":
        return jpg, ".jpg"
    png = png_bytes(image)
    return (png, ".png") if len(png) <= len(jpg) else (jpg, ".jpg")


def save(image: QImage, folder: Path, name: str, kind: str) -> Path:
    """Saves the picture as folder/name.png or name.jpg (with " (2)" and so on when that is taken); returns where.
    Raises OSError when it can't."""
    if image.isNull():
        raise OSError("there is no picture")
    data, suffix = encode(image, kind)
    folder.mkdir(parents=True, exist_ok=True)
    path = unique_path(folder, name, suffix)
    path.write_bytes(data)
    return path


def thumbnail(image: QImage) -> bytes:
    """A little picture of it for Quick view (at most THUMB; on dark grey where it is see-through), as a JPG."""
    if image.isNull():
        return b""
    small = image.scaled(THUMB, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    flat = QImage(small.size(), QImage.Format.Format_RGB32)
    flat.fill(QColor("#141519"))
    painter = QPainter(flat)
    painter.drawImage(0, 0, small)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not flat.save(buffer, "JPG", 88):
        flat.save(buffer, "PNG")
    buffer.close()
    return bytes(data)


def to_recycle_bin(path: Path) -> tuple[bool, str]:
    """Moves a file to the Recycle Bin. Returns (gone from its place, where it is in the Recycle Bin or why not).
    A file that is already gone counts as moved."""
    if not path.exists():
        return True, ""
    file = QFile(str(path))
    if file.moveToTrash():
        return True, file.fileName()           # Qt puts where it is now in the file's name
    return False, file.errorString() or "the Recycle Bin refused it"
