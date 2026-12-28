"""Screen recording for ET-Notes' draw mode: a video (MP4) or a GIF of up to 5 seconds, of the screen or of the area.

The screen is read the way screenshots are taken (GDI's BitBlt), with the mouse pointer drawn in. Videos are made by
Windows' own H.264 encoder (Media Foundation: the one the Camera app and the Snipping Tool use, on the graphics card
when there is one), through ctypes, so they need no extra packages. GIFs are made with Pillow: one set of colours for
all frames, and each frame keeps only what changed, so they stay small.
The work runs in a thread of its own; the Recorder tells the app what happens with Qt signals. Videos have no sound.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
import traceback
import zlib
from ctypes import POINTER, byref, c_void_p
from pathlib import Path

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QWidget

import pictures

if sys.platform == "win32":
    from ctypes import wintypes

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
VIDEO_FPS = 30                     # the full screen manages about 25: each frame then simply lasts a little longer
GIF_FPS = 15
GIF_SECONDS = 5.0
GIF_MAX_SIDE = 1280                # a GIF of a big screen is made smaller, so it stays quick to send
GIF_EXACT = 32                     # how many of a GIF's biggest colours stay exactly as they are
VIDEO_MAX = (4096, 2304)           # the most H.264 encoders take
VIDEO_QUALITY = 75                 # 0 to 100: sharp text, small files (quality-based, not a fixed bit rate)


class RecordError(Exception):
    """A recording that could not be made. Its text is a key for ET-Notes' texts ("rec_no_media") or a message."""


def video_size(width: int, height: int) -> tuple[int, int]:
    """The video's size: at most what encoders take, and even numbers (H.264 needs them)."""
    scale = min(1.0, VIDEO_MAX[0] / max(1, width), VIDEO_MAX[1] / max(1, height))
    return max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)


def gif_size(width: int, height: int) -> tuple[int, int]:
    scale = min(1.0, GIF_MAX_SIDE / max(1, width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


# ---------------------------------------------------------------- Windows: the screen, the pointer, the encoder

if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32")
    ole32 = ctypes.WinDLL("ole32")

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    class BITMAP(ctypes.Structure):
        _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                    ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
                    ("bmBits", c_void_p)]

    class CURSORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hCursor", wintypes.HANDLE),
                    ("ptScreenPos", wintypes.POINT)]

    class ICONINFO(ctypes.Structure):
        _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                    ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8)]

    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.GetCursorInfo.argtypes = [POINTER(CURSORINFO)]
    user32.GetIconInfo.argtypes = [wintypes.HANDLE, POINTER(ICONINFO)]
    user32.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HANDLE, ctypes.c_int,
                                  ctypes.c_int, wintypes.UINT, wintypes.HBRUSH, wintypes.UINT]
    user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    user32.GetWindowRect.argtypes = [wintypes.HWND, POINTER(wintypes.RECT)]
    user32.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, POINTER(wintypes.DWORD)]
    user32.GetWindowDisplayAffinity.restype = wintypes.BOOL
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.CreateDIBSection.argtypes = [wintypes.HDC, c_void_p, wintypes.UINT, POINTER(c_void_p), wintypes.HANDLE,
                                       wintypes.DWORD]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, c_void_p]
    gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HDC,
                             ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    gdi32.StretchBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HDC,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
    gdi32.SetBrushOrgEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, c_void_p]
    ole32.CoInitializeEx.argtypes = [c_void_p, wintypes.DWORD]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.restype = None
    ole32.CLSIDFromString.argtypes = [wintypes.LPCWSTR, POINTER(GUID)]
    ole32.CLSIDFromString.restype = ctypes.c_long

SRCCOPY = 0x00CC0020                # (no CAPTUREBLT: see-through windows are in the picture anyway, and it makes the
HALFTONE = 4                        #  pointer flicker)
CURSOR_SHOWING, DI_NORMAL = 0x1, 0x3
WDA_NONE, WDA_EXCLUDEFROMCAPTURE = 0x0, 0x11
COINIT_MULTITHREADED = 0x0
MF_VERSION = 0x00020070


def keep_out_of_recordings(window: QWidget, on: bool) -> bool:
    """A window that shows on the screen but not in recordings and screenshots (Windows 10 2004 and newer; on a Mac
    NSWindowSharingNone). Only for windows that aren't see-through: Windows refuses it for those. Needed again each time
    the window shows again: Windows 10 has it as a black box in recordings then, until this was off and on."""
    if IS_MAC and window.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
        import mackeys
        return mackeys.keep_out_of_recordings(int(window.winId()), on)
    if not IS_WINDOWS or not window.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
        return False
    done = user32.SetWindowDisplayAffinity(int(window.winId()), WDA_NONE)
    return bool(user32.SetWindowDisplayAffinity(int(window.winId()), WDA_EXCLUDEFROMCAPTURE) if on else done)


def kept_out(window: QWidget) -> bool:
    """Is the window kept out of recordings now?"""
    if IS_MAC and window.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
        import mackeys
        return mackeys.kept_out(int(window.winId()))
    if not IS_WINDOWS or not window.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
        return False
    affinity = wintypes.DWORD()
    return bool(user32.GetWindowDisplayAffinity(int(window.winId()), byref(affinity))) \
        and affinity.value == WDA_EXCLUDEFROMCAPTURE


def on_top_everywhere(window: QWidget, top: bool = False) -> None:
    """A Mac: one of draw mode's windows over the menu bar and the Dock (top: the bar and the 3, 2, 1, over the
    drawing), also while another app is in front."""
    if IS_MAC and window.testAttribute(Qt.WidgetAttribute.WA_WState_Created) and window.isVisible():
        import mackeys
        mackeys.over_everything(int(window.winId()), mackeys.DRAW_TOP_LEVEL if top else mackeys.DRAW_LEVEL)


def screen_rect(window: QWidget, rect: QRectF) -> tuple[int, int, int, int]:
    """Where a part of a window is on the screen, in real pixels (what the screen is read in)."""
    if IS_WINDOWS and window.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
        box = wintypes.RECT()
        if user32.GetWindowRect(int(window.winId()), byref(box)) and box.right > box.left:
            scale = (box.right - box.left) / max(1, window.width())
            left, top = box.left, box.top
        else:
            scale, left, top = window.devicePixelRatioF(), 0, 0
    else:
        scale = window.devicePixelRatioF()
        corner = window.mapToGlobal(window.rect().topLeft())
        left, top = round(corner.x() * scale), round(corner.y() * scale)
    x, y = left + round(rect.x() * scale), top + round(rect.y() * scale)
    return x, y, max(1, round(rect.right() * scale) - round(rect.x() * scale)), \
        max(1, round(rect.bottom() * scale) - round(rect.y() * scale))


class ScreenGrab:
    """Reads one part of the screen (in real pixels) into memory, made smaller if asked, with the pointer drawn in.
    The frame is 32-bit BGRX, top row first, at .address."""

    def __init__(self, rect: tuple[int, int, int, int], size: tuple[int, int] | None = None):
        self.x, self.y, self.width, self.height = rect
        self.out_width, self.out_height = size or (self.width, self.height)
        if 0 <= self.width - self.out_width <= 1 and 0 <= self.height - self.out_height <= 1:
            self.width, self.height = self.out_width, self.out_height     # only made even: one pixel less, so
        self.scaled = (self.out_width, self.out_height) != (self.width, self.height)    # the text stays sharp
        self.screen = user32.GetDC(None)
        self.dc = gdi32.CreateCompatibleDC(self.screen)
        info = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), self.out_width, -self.out_height, 1, 32, 0, 0, 0,
                                0, 0, 0)
        self.bits = c_void_p()
        self.bitmap = gdi32.CreateDIBSection(self.dc, byref(info), 0, byref(self.bits), None, 0)
        if not self.bitmap or not self.bits.value:
            self.close()
            raise RecordError("not enough memory for the frames")
        self.old = gdi32.SelectObject(self.dc, self.bitmap)
        if self.scaled:
            gdi32.SetStretchBltMode(self.dc, HALFTONE)        # smooth, also for text
            gdi32.SetBrushOrgEx(self.dc, 0, 0, None)
        self._pointer: tuple = (None, 0, 0, 0, 0)            # the last pointer: handle, hot spot, size

    @property
    def address(self) -> int:
        return self.bits.value

    def grab(self) -> None:
        if self.scaled:
            gdi32.StretchBlt(self.dc, 0, 0, self.out_width, self.out_height, self.screen, self.x, self.y, self.width,
                             self.height, SRCCOPY)
        else:
            gdi32.BitBlt(self.dc, 0, 0, self.width, self.height, self.screen, self.x, self.y, SRCCOPY)
        self._draw_pointer()

    def _draw_pointer(self) -> None:
        info = CURSORINFO(ctypes.sizeof(CURSORINFO))
        if not user32.GetCursorInfo(byref(info)) or not info.flags & CURSOR_SHOWING or not info.hCursor:
            return
        handle = info.hCursor
        if self._pointer[0] != handle:
            icon = ICONINFO()
            if not user32.GetIconInfo(handle, byref(icon)):
                return
            bitmap = BITMAP()
            width = height = 32
            if gdi32.GetObjectW(icon.hbmColor or icon.hbmMask, ctypes.sizeof(BITMAP), byref(bitmap)):
                width = bitmap.bmWidth
                height = bitmap.bmHeight if icon.hbmColor else bitmap.bmHeight // 2   # black-and-white: two halves
            for part in (icon.hbmMask, icon.hbmColor):
                if part:
                    gdi32.DeleteObject(part)
            self._pointer = (handle, icon.xHotspot, icon.yHotspot, width, height)
        _, hot_x, hot_y, width, height = self._pointer
        sx, sy = self.out_width / self.width, self.out_height / self.height
        x = round((info.ptScreenPos.x - self.x - hot_x) * sx)
        y = round((info.ptScreenPos.y - self.y - hot_y) * sy)
        if x >= self.out_width or y >= self.out_height or x + width * sx < 0 or y + height * sy < 0:
            return
        size = (round(width * sx), round(height * sy)) if self.scaled else (0, 0)
        user32.DrawIconEx(self.dc, x, y, handle, size[0], size[1], 0, None, DI_NORMAL)

    def close(self) -> None:
        if getattr(self, "old", None):
            gdi32.SelectObject(self.dc, self.old)
            self.old = None
        if getattr(self, "bitmap", None):
            gdi32.DeleteObject(self.bitmap)
            self.bitmap = None
        if getattr(self, "dc", None):
            gdi32.DeleteDC(self.dc)
            self.dc = None
        if getattr(self, "screen", None):
            user32.ReleaseDC(None, self.screen)
            self.screen = None


# Media Foundation: what the encoder is told, and the methods it is called through (their places in the COM tables)
_GUIDS = {"major": "{48eba18e-f8c9-4687-bf11-0a74c9f96a8f}", "subtype": "{f7e34c9a-42e8-4714-b74b-cb29d72c35e5}",
          "video": "{73646976-0000-0010-8000-00AA00389B71}", "h264": "{34363248-0000-0010-8000-00AA00389B71}",
          "rgb32": "{00000016-0000-0010-8000-00AA00389B71}", "bitrate": "{20332624-fb0d-4d9e-bd0d-cbf6786c102e}",
          "interlace": "{e2724bb8-e676-4806-b4b2-a8d6efb44ccd}", "frame_size": "{1652c33d-d6b2-4012-b834-72030849a37d}",
          "frame_rate": "{c459a2e8-3d2c-4e44-b132-fee5156c7bb0}", "aspect": "{c6376a1e-8d0a-4027-be45-6d9a0ad39bb6}",
          "stride": "{644b4e48-1e02-4516-b0eb-c01ca9d49ac6}", "profile": "{ad76a80b-2d5c-4e0b-b375-64e520137036}",
          "hardware": "{a634a91c-822b-41b9-a494-4de4643612b0}", "rate_mode": "{1c0608e9-370c-4710-8a58-cb6181c42423}",
          "quality": "{fcbf57a3-7ea5-4b0c-9644-69b40c39c391}"}
SET_UINT32, SET_UINT64, SET_GUID = 21, 22, 24                     # IMFAttributes
ADD_STREAM, SET_INPUT_TYPE, BEGIN_WRITING, WRITE_SAMPLE, FINALIZE = 3, 4, 5, 6, 11      # IMFSinkWriter
LOCK, UNLOCK, SET_LENGTH = 3, 4, 6                                # IMFMediaBuffer
SET_TIME, SET_DURATION, ADD_BUFFER = 36, 38, 42                   # IMFSample
_prototypes: dict = {}


def _guid(name: str):
    value = GUID()
    ole32.CLSIDFromString(_GUIDS[name], byref(value))
    return value


def _com(obj: c_void_p, index: int, argtypes: tuple = (), *args, restype=None):
    """Calls a method of a COM object by its place in the object's table (a failure raises OSError). Windows only:
    restype defaults to HRESULT, which only Windows' ctypes has."""
    restype = restype or ctypes.HRESULT
    key = (index, argtypes, restype)
    prototype = _prototypes.get(key)
    if prototype is None:
        prototype = _prototypes[key] = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
    table = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    return prototype(table[index])(obj, *args)


def _release(obj: c_void_p | None) -> None:
    if obj:
        _com(obj, 2, (), restype=ctypes.c_ulong)


def _set(obj: c_void_p, name: str, value, kind: int = 32) -> None:
    key = _guid(name)
    if kind == 32:
        _com(obj, SET_UINT32, (POINTER(GUID), ctypes.c_uint32), byref(key), value)
    elif kind == 64:
        _com(obj, SET_UINT64, (POINTER(GUID), ctypes.c_uint64), byref(key), value)
    else:
        guid = _guid(value)
        _com(obj, SET_GUID, (POINTER(GUID), POINTER(GUID)), byref(key), byref(guid))


class VideoFile:
    """An MP4 (H.264) made by Windows' own encoder from 32-bit BGRX frames. On the graphics card when it can be;
    otherwise Windows' encoder on the processor does it."""

    def __init__(self, path: str, width: int, height: int, fps: int = VIDEO_FPS):
        self.path, self.width, self.height, self.fps = path, width, height, fps
        self.frame_bytes = width * height * 4
        self.writer: c_void_p | None = None
        try:
            self.mfplat = ctypes.WinDLL("mfplat")
            self.mfreadwrite = ctypes.WinDLL("mfreadwrite")
        except OSError as error:                       # Windows "N" without the Media Feature Pack
            raise RecordError("rec_no_media") from error
        for name in ("MFStartup", "MFShutdown", "MFCreateAttributes", "MFCreateMediaType", "MFCreateMemoryBuffer",
                     "MFCreateSample"):
            getattr(self.mfplat, name).restype = ctypes.HRESULT
        self.mfplat.MFStartup.argtypes = [ctypes.c_ulong, ctypes.c_ulong]
        self.mfplat.MFCreateMemoryBuffer.argtypes = [wintypes.DWORD, POINTER(c_void_p)]
        self.mfreadwrite.MFCreateSinkWriterFromURL.restype = ctypes.HRESULT
        self.mfreadwrite.MFCreateSinkWriterFromURL.argtypes = [wintypes.LPCWSTR, c_void_p, c_void_p, POINTER(c_void_p)]
        try:
            self.mfplat.MFStartup(MF_VERSION, 0)
        except OSError as error:
            raise RecordError("rec_no_media") from error
        try:
            try:
                self.writer, self.stream = self._open(hardware=True)
            except OSError:                            # the graphics card's encoder said no: the processor's
                Path(path).unlink(missing_ok=True)
                self.writer, self.stream = self._open(hardware=False)
        except OSError:
            Path(path).unlink(missing_ok=True)
            self.mfplat.MFShutdown()
            raise

    def _media_type(self, subtype: str, extra: list) -> c_void_p:
        kind = c_void_p()
        self.mfplat.MFCreateMediaType(byref(kind))
        _set(kind, "major", "video", "guid")
        _set(kind, "subtype", subtype, "guid")
        _set(kind, "frame_size", (self.width << 32) | self.height, 64)
        _set(kind, "frame_rate", (self.fps << 32) | 1, 64)
        _set(kind, "aspect", (1 << 32) | 1, 64)
        _set(kind, "interlace", 2)                     # progressive
        for name, value in extra:
            _set(kind, name, value)
        return kind

    def _open(self, hardware: bool) -> tuple[c_void_p, int]:
        made: list[c_void_p] = []
        writer = c_void_p()
        try:
            attributes = c_void_p()
            self.mfplat.MFCreateAttributes(byref(attributes), 2)
            made.append(attributes)
            _set(attributes, "hardware", 1 if hardware else 0)
            self.mfreadwrite.MFCreateSinkWriterFromURL(self.path, None, attributes, byref(writer))
            bitrate = max(2_000_000, min(24_000_000, int(self.width * self.height * self.fps * 0.12)))
            output = self._media_type("h264", [("bitrate", bitrate), ("profile", 100)])      # High profile
            made.append(output)
            stream = wintypes.DWORD()
            _com(writer, ADD_STREAM, (c_void_p, POINTER(wintypes.DWORD)), output, byref(stream))
            source = self._media_type("rgb32", [("stride", self.width * 4)])
            made.append(source)
            settings = c_void_p()
            self.mfplat.MFCreateAttributes(byref(settings), 2)
            made.append(settings)
            _set(settings, "rate_mode", 3)            # quality-based: still screens take almost nothing
            _set(settings, "quality", VIDEO_QUALITY)
            _com(writer, SET_INPUT_TYPE, (wintypes.DWORD, c_void_p, c_void_p), stream.value, source, settings)
            _com(writer, BEGIN_WRITING)
            return writer, stream.value
        except OSError:
            _release(writer)
            raise
        finally:
            for obj in made:
                _release(obj)

    def add(self, address: int, moment: float) -> None:
        """One frame (at address, as ScreenGrab keeps it), shown from `moment` seconds on."""
        buffer, sample = c_void_p(), c_void_p()
        try:
            self.mfplat.MFCreateMemoryBuffer(self.frame_bytes, byref(buffer))
            data = POINTER(ctypes.c_ubyte)()
            _com(buffer, LOCK, (POINTER(POINTER(ctypes.c_ubyte)), c_void_p, c_void_p), byref(data), None, None)
            ctypes.memmove(data, address, self.frame_bytes)
            _com(buffer, UNLOCK)
            _com(buffer, SET_LENGTH, (wintypes.DWORD,), self.frame_bytes)
            self.mfplat.MFCreateSample(byref(sample))
            _com(sample, ADD_BUFFER, (c_void_p,), buffer)
            _com(sample, SET_TIME, (ctypes.c_longlong,), round(moment * 10_000_000))
            _com(sample, SET_DURATION, (ctypes.c_longlong,), round(10_000_000 / self.fps))
            _com(self.writer, WRITE_SAMPLE, (wintypes.DWORD, c_void_p), self.stream, sample)
        finally:
            _release(sample)
            _release(buffer)

    def close(self, end: float = 0.0, keep: bool = True) -> None:
        """Finishes the file (keep=False: throws it away)."""
        writer, self.writer = self.writer, None
        if writer is None:
            return
        try:
            if keep:
                _com(writer, FINALIZE)
        finally:
            _release(writer)
            self.mfplat.MFShutdown()
            if not keep:
                Path(self.path).unlink(missing_ok=True)


# ---------------------------------------------------------------- a Mac: the screen (CoreGraphics), the encoder (AVFoundation)

def _mac():
    """The Mac frameworks (pyobjc), loaded only when a Mac records: AVFoundation's classes and constants, Quartz
    (CoreGraphics, CoreVideo) and objc."""
    import Quartz
    import objc
    return avfoundation(), Quartz, objc


_AV: dict = {}
# AVFoundation's constants by name, with their values as Apple documents them (read from macOS itself when it can)
AV_NAMES = {"AVFileTypeMPEG4": "public.mpeg-4", "AVMediaTypeVideo": "vide", "AVVideoCodecKey": "AVVideoCodecKey",
            "AVVideoCodecTypeH264": "avc1", "AVVideoWidthKey": "AVVideoWidthKey",
            "AVVideoHeightKey": "AVVideoHeightKey",
            "AVVideoCompressionPropertiesKey": "AVVideoCompressionPropertiesKey",
            "AVVideoAverageBitRateKey": "AverageBitRate", "AVVideoProfileLevelKey": "ProfileLevel",
            "AVVideoProfileLevelH264HighAutoLevel": "H264_High_AutoLevel",
            "AVVideoMaxKeyFrameIntervalKey": "MaxKeyFrameInterval"}


def avfoundation() -> dict:
    """AVFoundation's classes and constants, loaded straight from macOS. (pyobjc's own AVFoundation package also loads
    its CoreMedia package, whose Intel build can't find a Swift library: "no LC_RPATH's found".) A CMTime is passed
    as (value, timescale, flags, epoch)."""
    if not _AV:
        import Foundation
        import objc
        path = "/System/Library/Frameworks/AVFoundation.framework"
        objc.loadBundle("AVFoundation", _AV, bundle_path=path)
        _AV.update(AV_NAMES)
        try:
            objc.loadBundleVariables(Foundation.NSBundle.bundleWithPath_(path), _AV,
                                     [(name, b"@") for name in AV_NAMES])
        except Exception:  # noqa: BLE001 - the documented values stay
            pass
        # finishWritingWithCompletionHandler: takes a block with nothing in and out
        objc.registerMetaDataForSelector(b"AVAssetWriter", b"finishWritingWithCompletionHandler:", {
            "arguments": {2: {"callable": {"retval": {"type": b"v"}, "arguments": {0: {"type": b"^v"}}}}}})
    return _AV


def cm_time(seconds: float, scale: int = 600) -> tuple:
    """A CMTime (valid, epoch 0)."""
    return round(seconds * scale), scale, 1, 0


def mac_display_scale(display) -> float:
    """Real pixels per point of a Mac screen (2 on a Retina screen)."""
    import Quartz
    mode = Quartz.CGDisplayCopyDisplayMode(display)
    width = Quartz.CGDisplayModeGetWidth(mode) if mode is not None else 0
    return Quartz.CGDisplayModeGetPixelWidth(mode) / width if width else 1.0


# The Mac pointer (an arrow, its tip at 0, 0, in points): drawn into each frame, as the screen picture has none.
MAC_POINTER = [(0, 0), (0, 16.5), (4, 12.6), (6.6, 18.7), (9.2, 17.6), (6.7, 11.6), (11.8, 11.6)]


class MacScreenGrab:
    """A Mac: the same as ScreenGrab. rect is in real pixels (screen_rect); macOS takes the picture in points (its
    screen coordinates) at full sharpness, and it is drawn at the recorded size, with the pointer drawn in.
    CGWindowListCreateImage leaves out windows that ask not to be captured (the draw bar)."""

    def __init__(self, rect: tuple[int, int, int, int], size: tuple[int, int] | None = None):
        _, Quartz, self.objc = _mac()
        self.Q = Quartz
        x, y, width, height = rect
        self.out_width, self.out_height = size or (width, height)
        scale = mac_display_scale(Quartz.CGMainDisplayID())
        self.bounds = Quartz.CGRectMake(x / scale, y / scale, width / scale, height / scale)
        space = Quartz.CGColorSpaceCreateDeviceRGB()
        info = Quartz.kCGImageAlphaNoneSkipFirst | Quartz.kCGBitmapByteOrder32Little       # B, G, R, X in memory
        self.context = Quartz.CGBitmapContextCreate(None, self.out_width, self.out_height, 8, self.out_width * 4,
                                                    space, info)
        if self.context is None:
            raise RecordError("not enough memory for the frames")
        Quartz.CGContextSetInterpolationQuality(self.context, Quartz.kCGInterpolationHigh)
        self.view = Quartz.CGBitmapContextGetData(self.context).as_buffer(self.out_width * self.out_height * 4)
        try:
            self._address = ctypes.addressof(ctypes.c_char.from_buffer(self.view))
            self._copy = None
        except TypeError:                              # not writable here: a copy of each frame instead
            self._copy = ctypes.create_string_buffer(self.out_width * self.out_height * 4)
            self._address = ctypes.addressof(self._copy)
        self.listed = hasattr(Quartz, "CGWindowListCreateImage")

    @property
    def address(self) -> int:
        return self._address

    def grab(self) -> None:
        Q = self.Q
        with self.objc.autorelease_pool():
            image = None
            if self.listed:
                image = Q.CGWindowListCreateImage(self.bounds, Q.kCGWindowListOptionOnScreenOnly, Q.kCGNullWindowID,
                                                  Q.kCGWindowImageDefault)
            if image is None:                          # (a macOS without it)
                image = Q.CGDisplayCreateImageForRect(Q.CGMainDisplayID(), self.bounds)
            if image is not None:
                Q.CGContextDrawImage(self.context, Q.CGRectMake(0, 0, self.out_width, self.out_height), image)
            self._draw_pointer()
        if self._copy is not None:
            ctypes.memmove(self._copy, bytes(self.view), len(self._copy))

    def _draw_pointer(self) -> None:
        Q = self.Q
        where = Q.CGEventGetLocation(Q.CGEventCreate(None))          # points, top left of the main screen
        sx = self.out_width / max(1.0, self.bounds.size.width)
        sy = self.out_height / max(1.0, self.bounds.size.height)
        x = (where.x - self.bounds.origin.x) * sx
        top = self.out_height - (where.y - self.bounds.origin.y) * sy             # CoreGraphics counts from below
        if not (-30 * sx < x < self.out_width and -30 * sy < self.out_height - top < self.out_height):
            return
        c = self.context
        Q.CGContextSaveGState(c)
        Q.CGContextBeginPath(c)
        for index, (dx, dy) in enumerate(MAC_POINTER):
            px, py = x + dx * sx, top - dy * sy
            (Q.CGContextMoveToPoint if index == 0 else Q.CGContextAddLineToPoint)(c, px, py)
        Q.CGContextClosePath(c)
        Q.CGContextSetRGBFillColor(c, 0, 0, 0, 1)
        Q.CGContextSetRGBStrokeColor(c, 1, 1, 1, 1)
        Q.CGContextSetLineWidth(c, max(1.0, 1.1 * sx))
        Q.CGContextDrawPath(c, Q.kCGPathFillStroke)
        Q.CGContextRestoreGState(c)

    def close(self) -> None:
        self.context = None


class MacVideoFile:
    """A Mac: an MP4 (H.264) made by Apple's own encoder (AVFoundation's AVAssetWriter, on the graphics chip) from
    32-bit BGRX frames, as VideoFile does on Windows."""

    def __init__(self, path: str, width: int, height: int, fps: int = VIDEO_FPS):
        av, self.Q, self.objc = _mac()
        import Foundation
        self.path, self.width, self.height, self.fps = path, width, height, fps
        self.last = -1
        Path(path).unlink(missing_ok=True)             # the writer won't overwrite a file
        made = av["AVAssetWriter"].assetWriterWithURL_fileType_error_(Foundation.NSURL.fileURLWithPath_(path),
                                                                       av["AVFileTypeMPEG4"], None)
        writer = made[0] if isinstance(made, tuple) else made
        if writer is None:
            raise RecordError(f"the video can't be written: {made[1] if isinstance(made, tuple) else ''}")
        settings = {av["AVVideoCodecKey"]: av["AVVideoCodecTypeH264"], av["AVVideoWidthKey"]: width,
                    av["AVVideoHeightKey"]: height,
                    av["AVVideoCompressionPropertiesKey"]: {
                        av["AVVideoAverageBitRateKey"]: max(2_000_000, int(width * height * fps * 0.1)),
                        av["AVVideoProfileLevelKey"]: av["AVVideoProfileLevelH264HighAutoLevel"],
                        av["AVVideoMaxKeyFrameIntervalKey"]: fps * 2}}
        self.input = av["AVAssetWriterInput"].assetWriterInputWithMediaType_outputSettings_(av["AVMediaTypeVideo"],
                                                                                            settings)
        self.input.setExpectsMediaDataInRealTime_(True)
        attributes = {self.Q.kCVPixelBufferPixelFormatTypeKey: self.Q.kCVPixelFormatType_32BGRA,
                      self.Q.kCVPixelBufferWidthKey: width, self.Q.kCVPixelBufferHeightKey: height}
        self.adaptor = av["AVAssetWriterInputPixelBufferAdaptor"].\
            assetWriterInputPixelBufferAdaptorWithAssetWriterInput_sourcePixelBufferAttributes_(self.input, attributes)
        if not writer.canAddInput_(self.input):
            raise RecordError("the Mac's video encoder refused the size")
        writer.addInput_(self.input)
        if not writer.startWriting():
            raise RecordError(f"the video can't be written: {writer.error()}")
        writer.startSessionAtSourceTime_(cm_time(0))
        self.writer = writer

    def add(self, address: int, moment: float) -> None:
        """One frame (at address, as the grab keeps it), shown from `moment` seconds on."""
        tick = round(moment * 600)
        if self.writer is None or tick <= self.last:
            return
        Q = self.Q
        with self.objc.autorelease_pool():
            wait_until = time.perf_counter() + 1.0
            while not self.input.isReadyForMoreMediaData():
                if time.perf_counter() > wait_until:
                    return                             # the encoder is behind: this frame is left out
                time.sleep(0.002)
            status, buffer = Q.CVPixelBufferPoolCreatePixelBuffer(None, self.adaptor.pixelBufferPool(), None)
            if status != 0 or buffer is None:
                return
            Q.CVPixelBufferLockBaseAddress(buffer, 0)
            try:
                row, line = Q.CVPixelBufferGetBytesPerRow(buffer), self.width * 4
                target = Q.CVPixelBufferGetBaseAddress(buffer).as_buffer(row * self.height)
                if row == line:
                    target[:] = ctypes.string_at(address, line * self.height)
                else:
                    for y in range(self.height):
                        target[y * row:y * row + line] = ctypes.string_at(address + y * line, line)
            finally:
                Q.CVPixelBufferUnlockBaseAddress(buffer, 0)
            if self.adaptor.appendPixelBuffer_withPresentationTime_(buffer, (tick, 600, 1, 0)):
                self.last = tick

    def close(self, end: float = 0.0, keep: bool = True) -> None:
        """Finishes the file (keep=False: throws it away)."""
        writer, self.writer = self.writer, None
        if writer is None:
            return
        self.input.markAsFinished()
        if not keep or self.last < 0:
            writer.cancelWriting()
            Path(self.path).unlink(missing_ok=True)
            return
        if end > 0:
            writer.endSessionAtSourceTime_((max(self.last + 1, round(end * 600)), 600, 1, 0))
        done = threading.Event()
        writer.finishWritingWithCompletionHandler_(done.set)
        done.wait(60)
        if writer.status() != 2:                       # AVAssetWriterStatusCompleted
            Path(self.path).unlink(missing_ok=True)
            raise RecordError(f"the video couldn't be finished: {writer.error()}")


def gif_palette(sample):
    """The 256 colours of a GIF, from a picture of frames all through it. The colours that cover much of it (a white
    board, a window's background) are kept exactly as they are; median cut finds the rest. Pillow gives each pixel
    the colour nearest to the low corner of its little 4 x 4 x 4 cell, so a colour near that corner would win over
    a kept one (a white board would come out a little pink): such colours are left out."""
    from PIL import Image
    small = sample.resize((max(1, sample.width // 2), max(1, sample.height // 2)), Image.Resampling.NEAREST)
    counts = small.getcolors(small.width * small.height) or []
    counts.sort(reverse=True)
    least = max(1, small.width * small.height // 500)            # at least 0.2% of the picture
    exact = [colour for count, colour in counts[:GIF_EXACT] if count >= least]
    flat = sample.quantize(256 - len(exact), method=Image.Quantize.MEDIANCUT).getpalette() or []
    others = [tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)][:256 - len(exact)]

    def corner(colour, entry) -> int:          # how far entry is from where colour's cell is measured from
        return sum(((c & ~3) - e) ** 2 for c, e in zip(colour, entry))

    others = [entry for entry in others if entry not in exact
              and all(corner(colour, entry) >= corner(colour, colour) for colour in exact)]
    palette = Image.new("P", (1, 1))
    palette.putpalette([value for colour in exact + others for value in colour])
    return palette


class GifFile:
    """A GIF. While recording, the frames are kept compressed in memory; at the end they get one set of 256 colours
    (taken from frames all through the recording) and are written, each keeping only what changed."""

    def __init__(self, path: str, width: int, height: int):
        try:
            from PIL import Image                      # noqa: F401  (ET-Notes starts quicker without it)
        except ImportError as error:
            raise RecordError("Pillow is missing: run setup.cmd again") from error
        self.path, self.width, self.height = path, width, height
        self.frames: list[tuple[float, bytes]] = []

    def add(self, address: int, moment: float) -> None:
        self.frames.append((moment, zlib.compress(ctypes.string_at(address, self.width * self.height * 4), 1)))

    def close(self, end: float = 0.0, keep: bool = True) -> None:
        frames, self.frames = self.frames, []
        if not keep or not frames:
            return
        from PIL import Image
        timed: list[tuple[int, bytes]] = []            # GIFs count in 10 ms steps: (time in ms, picture)
        for moment, data in frames:
            stamp = round(moment * 100) * 10
            if timed and stamp - timed[-1][0] < 20:    # two pictures at about the same moment: the newer one
                timed[-1] = (timed[-1][0], data)
            else:
                timed.append((stamp, data))
        last = round(min(GIF_SECONDS, max(end, frames[-1][0] + 1 / GIF_FPS)) * 100) * 10    # at most 5 seconds
        last = max(last, timed[-1][0] + 20)
        stamps = [stamp for stamp, _ in timed] + [last]
        durations = [stamps[i + 1] - stamps[i] for i in range(len(timed))]     # so the total stays exact
        size = (self.width, self.height)
        images = [Image.frombuffer("RGB", size, zlib.decompress(data), "raw", "BGRX", 0, 1) for _, data in timed]
        picks = sorted({round(i * (len(images) - 1) / 5) for i in range(6)})
        sample = Image.new("RGB", (self.width, self.height * len(picks)))
        for row, index in enumerate(picks):
            sample.paste(images[index], (0, self.height * row))
        palette = gif_palette(sample)
        mapped = [image.quantize(palette=palette, dither=Image.Dither.NONE) for image in images]
        try:
            mapped[0].save(self.path, format="GIF", save_all=True, append_images=mapped[1:], duration=durations,
                           loop=0)
        except OSError:
            Path(self.path).unlink(missing_ok=True)   # no half-written GIF
            raise


# ---------------------------------------------------------------- the recorder

class Recorder(QObject):
    """Records in a thread of its own, in two steps: prepare() gets everything ready (Windows' encoder takes a moment
    to start: draw mode does it during its 3-2-1), go() starts recording, stop() ends it and saves the file. changed
    comes when it is ready, recording, each second, saving and done; saved(path, kind) or failed(message) at the end
    (not after cancel()). `source` is for the tests: a function that gives each frame (32-bit BGRX of the recorded
    size) instead of the screen."""
    changed = Signal()
    saved = Signal(str, str)
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None, source=None, log=None):
        super().__init__(parent)
        self.kind = ""                             # "video" or "gif"
        self.phase = ""                            # "", "preparing", "ready", "recording" or "saving"
        self.path = ""
        self.seconds = 0.0                         # how long it has recorded
        self.size = (0, 0)                         # the frames' size, in pixels
        self.frames = 0
        self.thumb = b""                           # a little picture of the last frame, for Quick view
        self._source = source
        self._log = log or (lambda text: None)
        self._go = threading.Event()
        self._stop = threading.Event()
        self._cancel = False
        self._hold_until = 0.0
        self._thread: threading.Thread | None = None

    def busy(self) -> bool:
        return bool(self.phase)

    def prepare(self, kind: str, rect: tuple[int, int, int, int], path: str) -> bool:
        """Gets ready to record rect (real screen pixels: x, y, width, height) into path. kind: "video" or "gif"."""
        if self.phase or kind not in ("video", "gif") or rect[2] < 2 or rect[3] < 2:
            return False
        self.kind, self.path, self.phase = kind, path, "preparing"
        self.seconds, self.frames, self.thumb = 0.0, 0, b""
        self.size = video_size(rect[2], rect[3]) if kind == "video" else gif_size(rect[2], rect[3])
        self._go.clear()
        self._stop.clear()
        self._cancel = False
        self._hold_until = 0.0
        self._thread = threading.Thread(target=self._run, args=(kind, tuple(rect), path), name="ET-Notes recorder",
                                        daemon=True)
        self._thread.start()
        self.changed.emit()
        return True

    def go(self) -> None:
        """Records from now on (as soon as it is ready)."""
        self._go.set()

    def start(self, kind: str, rect: tuple[int, int, int, int], path: str) -> bool:
        """prepare() and go() in one."""
        if not self.prepare(kind, rect, path):
            return False
        self.go()
        return True

    def stop(self) -> None:
        """Ends the recording and saves it (before go(): the same as cancel())."""
        if not self._go.is_set():
            self._cancel = True
        self._stop.set()

    def cancel(self) -> None:
        """Ends it without a file."""
        self._cancel = True
        self._stop.set()

    def finish_now(self, seconds: float = 10.0) -> None:
        """At the end of ET-Notes: stops, and waits until the file is finished."""
        self.stop()
        if self._thread is not None:
            self._thread.join(seconds)

    def hold(self, seconds: float) -> None:
        """While draw mode's windows change places: the picture stays as it was for that long."""
        self._hold_until = max(self._hold_until, time.perf_counter() + seconds)

    def _run(self, kind: str, rect: tuple[int, int, int, int], path: str) -> None:
        error = ""
        initialised = IS_WINDOWS and ole32.CoInitializeEx(None, COINIT_MULTITHREADED) >= 0
        try:
            self._record(kind, rect, path)
        except RecordError as problem:
            error = str(problem)
        except Exception as problem:  # noqa: BLE001  (a recording that fails must never take ET-Notes down)
            error = f"{type(problem).__name__}: {problem}"
            self._log("recording failed: " + "".join(traceback.format_exception(problem)))
        finally:
            if initialised:
                ole32.CoUninitialize()
        self.phase = ""
        if error:
            self.failed.emit(error)
        elif not self._cancel:
            self.saved.emit(path, kind)
        self.changed.emit()

    def _record(self, kind: str, rect: tuple[int, int, int, int], path: str) -> None:
        width, height = self.size
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        if self._source is not None:
            frame = ctypes.create_string_buffer(width * height * 4)
            address = ctypes.addressof(frame)

            def grab() -> None:
                ctypes.memmove(frame, self._source(width, height), width * height * 4)
        else:
            if not (IS_WINDOWS or IS_MAC):
                raise RecordError("recording works on Windows and macOS only")
            screen = (ScreenGrab if IS_WINDOWS else MacScreenGrab)(rect, (width, height))
            address, grab = screen.address, screen.grab
        try:
            if kind == "video" and not (IS_WINDOWS or IS_MAC):
                raise RecordError("recording works on Windows and macOS only")
            video = VideoFile if IS_WINDOWS else MacVideoFile
            file = video(path, width, height) if kind == "video" else GifFile(path, width, height)
            keep = False
            try:
                self.phase = "ready"
                self.changed.emit()
                while not self._go.wait(0.05):
                    if self._stop.is_set():
                        return                     # cancelled before it began: no file
                if self._cancel:
                    return
                self.phase = "recording"
                self.changed.emit()
                keep = self._frames(kind, file, address, grab)
                if keep:
                    pixels = ctypes.string_at(address, width * height * 4)      # (kept in a name while read)
                    frame = QImage(pixels, width, height, width * 4, QImage.Format.Format_RGB32)
                    self.thumb = pictures.thumbnail(frame)
            finally:
                file.close(self.seconds, keep=keep)
        finally:
            if self._source is None:
                screen.close()

    def _frames(self, kind: str, file, address: int, grab) -> bool:
        """Records until stop() (a GIF: at most GIF_SECONDS). False when it was cancelled."""
        interval = 1.0 / (VIDEO_FPS if kind == "video" else GIF_FPS)
        start = due = time.perf_counter()
        fresh = False                              # is there a frame yet (a hold at the start still takes one)
        shown = 0
        while True:
            now = time.perf_counter()
            moment = now - start
            if self.frames and (self._stop.is_set() or (kind == "gif" and moment >= GIF_SECONDS)):
                break
            if now < due:
                self._stop.wait(min(due - now, 0.05))
                continue
            due = due + interval if due + interval > now else now + interval   # late: the next a full step on
            held = now < self._hold_until
            if not held or not fresh:
                grab()
                fresh = True
            elif kind == "gif":
                continue                           # a GIF frame simply lasts longer
            file.add(address, moment)              # a video gets the same frame again: its time line stays even
            self.frames += 1
            self.seconds = moment
            if int(moment) != shown:
                shown = int(moment)
                self.changed.emit()
        end = time.perf_counter() - start
        self.seconds = min(end, GIF_SECONDS) if kind == "gif" else end
        if self._cancel:
            return False
        self.phase = "saving"
        self.changed.emit()
        return True
