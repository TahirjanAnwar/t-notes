"""ET-Notes' icons where the Windows icon font (Segoe MDL2 Assets / Segoe Fluent Icons) isn't there, as on a Mac:
the same icons, drawn as small line pictures (SVG, 24 x 24) in the same thin style. Each one is known by the code of
its Segoe glyph, so the app asks for icons the same way on every system (glyph_pixmap in tnotes.py, icon_pixmap in
draw.py). Drawn for ET-Notes; nothing is taken from an icon set.
"""
from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QPainter, QPixmap

# Segoe code -> the SVG inside <svg> ("C" stands for the colour). Lines are 1.6 wide, with round ends.
SHAPES = {
    0xE787: '<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 9.5h17M8 3v4M16 3v4"/>'
            '<path d="M7.5 13h2M11 13h2M14.5 13h2M7.5 16.5h2M11 16.5h2"/>',                         # calendar
    0xE70B: '<path d="M6 3.5h8.5l4 4v13H6z"/><path d="M14.5 3.5v4h4M9 11.5h6.5M9 14.5h6.5M9 17.5h4"/>',  # note
    0xE943: '<path d="M9 4.5C7 4.5 6.5 5.5 6.5 7.5v2c0 1.5-.8 2.5-2.5 2.5 1.7 0 2.5 1 2.5 2.5v2c0 2 .5 3 2.5 3'
            'M15 4.5c2 0 2.5 1 2.5 3v2c0 1.5.8 2.5 2.5 2.5-1.7 0-2.5 1-2.5 2.5v2c0 2-.5 3-2.5 3"/>',     # code { }
    0xE77F: '<rect x="5" y="4.5" width="14" height="16.5" rx="2"/><rect x="9" y="2.8" width="6" height="3.6" rx="1"/>'
            '<path d="M8.5 11h7M8.5 14.5h7"/>',                                                      # clipboard, paste
    0xE815: '<path d="M10 14.8V7.6a1.55 1.55 0 0 1 3.1 0v4.6l4 .8c1.4.3 2.2 1.4 2 2.8l-.5 3c-.2 1.5-1.3 2.4-2.8 2.4h-2.6'
            'c-1.1 0-2-.5-2.6-1.4l-3.4-4.9c-.5-.7-.3-1.6.3-2 .7-.5 1.5-.3 2 .3z"/>'
            '<path d="M7.6 9.9a4.5 4.5 0 1 1 7.9 0"/>',                                              # a finger taps: move
    0xE774: '<circle cx="12" cy="12" r="8.5"/><ellipse cx="12" cy="12" rx="3.8" ry="8.5"/>'
            '<path d="M4.3 9h15.4M4.3 15h15.4"/>',                                                   # globe: language
    0xE721: '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5.5 5.5"/>',                         # search
    0xE718: '<path d="M9 3.5h6M10 3.5v5.5l-3 4h10l-3-4V3.5M12 13v7.5"/>',                            # pin
    0xE712: '<g fill="C" stroke="none"><circle cx="5.5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/>'
            '<circle cx="18.5" cy="12" r="1.4"/></g>',                                               # more ...
    0xE710: '<path d="M12 4.5v15M4.5 12h15"/>',                                                      # add +
    0xE74D: '<path d="M4.5 6.5h15M9.5 6.5V4.5h5v2M6.5 6.5l1 14h9l1-14M10.5 10v7M13.5 10v7"/>',       # delete (bin)
    0xE8C8: '<rect x="8.5" y="8" width="11.5" height="12.5" rx="2"/>'
            '<path d="M15.5 8V5.5a2 2 0 0 0-2-2h-7a2 2 0 0 0-2 2V14a2 2 0 0 0 2 2h2"/>',                # copy
    0xE890: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/>'
            '<circle cx="12" cy="12" r="3"/>',                                                       # view (eye)
    0xE72E: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5v-3a4 4 0 0 1 8 0v3"/>',  # lock
    0xE785: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5v-3a4 4 0 0 1 7.7-1.6"/>',  # unlock
    0xE740: '<path d="M14 4h6v6M20 4l-6.5 6.5M10 20H4v-6M4 20l6.5-6.5"/>',                            # show one big
    0xE73F: '<path d="M14 4.5V10h5.5M20 4l-6 6M10 19.5V14H4.5M4 20l6-6"/>',                           # all again
    0xE76B: '<path d="M15 5l-7 7 7 7"/>',                                                             # left
    0xE76C: '<path d="M9 5l7 7-7 7"/>',                                                               # right
    0xE711: '<path d="M6 6l12 12M18 6L6 18"/>',                                                       # close X
    0xE74E: '<path d="M5.5 3.5h11l3 3v12.5a1.5 1.5 0 0 1-1.5 1.5H5.5A1.5 1.5 0 0 1 4 19V5a1.5 1.5 0 0 1 1.5-1.5z"/>'
            '<path d="M8 3.5v5h7.5v-5M7.5 20.5v-6.5h9v6.5"/>',                                         # save
    0xE73E: '<path d="M5 12.5l4.5 4.5L19 7"/>',                                                       # check
    0xE895: '<path d="M19.2 9A7.6 7.6 0 0 0 5.5 7.2M4.8 15a7.6 7.6 0 0 0 13.7 1.8"/>'
            '<path d="M5 3.5v4h4M19 20.5v-4h-4"/>',                                                   # update (sync)
    0xEDC6: '<path d="M14.5 4l4.5 4.5-9.5 9.5H5v-4.5z"/><path d="M12.5 6l4.5 4.5M3.5 21h17"/>',       # draw
    0xEB9F: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 16.5l5-5 4 4 3-3 5 5"/>'
            '<circle cx="15.5" cy="9.5" r="1.5"/>',                                                  # Quick view
    0xED25: '<path d="M3.5 18.5V6A1.5 1.5 0 0 1 5 4.5h4l2 2h7A1.5 1.5 0 0 1 19.5 8v2.5"/>'
            '<path d="M3.5 18.5l2.6-7.5h15.4l-2.6 7.5z"/>',                                          # open folder
    0xE8A7: '<path d="M13.5 4h6.5v6.5M20 4l-8.5 8.5"/>'
            '<path d="M17 13.5v5a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 4 18.5v-10A1.5 1.5 0 0 1 5.5 7h5"/>',  # pop out
    0xE944: '<path d="M10.5 7H5.5A1.5 1.5 0 0 0 4 8.5v10A1.5 1.5 0 0 0 5.5 20h10a1.5 1.5 0 0 0 1.5-1.5v-5"/>'
            '<path d="M20 4l-8.5 8.5M11.5 7v5.5H17"/>',                                               # put back
    0xF0E2: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/>'
            '<rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',  # panels
    # draw mode's tools
    0xE76D: '<path d="M15.5 4l4.5 4.5L8.5 20H4v-4.5z"/><path d="M13 6.5l4.5 4.5"/>',                  # pen
    0xE7E6: '<path d="M8.5 15.5l-2 2V20H9l2-2M8.5 15.5l7.2-9.8a1.6 1.6 0 0 1 2.3-.2l1.5 1.5a1.6 1.6 0 0 1-.2 2.3'
            'L9.5 16.5z"/><path d="M13.5 21h7"/>',                                                    # highlighter
    0xE72A: '<path d="M4 12h15.5M13 5.5l6.5 6.5-6.5 6.5"/>',                                         # arrow (right)
    0xE739: '<rect x="4.5" y="4.5" width="15" height="15" rx="1.5"/>',                                # box
    0xED66: '<circle cx="12" cy="12" r="7.5"/>',                                                      # circle
    0xE75C: '<path d="M9 20.5h11M4.8 14.7l8.9-8.9a1.5 1.5 0 0 1 2.1 0l3.4 3.4a1.5 1.5 0 0 1 0 2.1l-8.4 8.4'
            'a1.5 1.5 0 0 1-1.1.4H8.6a1.5 1.5 0 0 1-1-.4l-2.8-2.8a1.5 1.5 0 0 1 0-2.2zM9.8 9.7l5.5 5.5"/>',  # eraser
    0xE759: '<path d="M12 3v18M3 12h18M9.5 5.5L12 3l2.5 2.5M9.5 18.5L12 21l2.5-2.5M5.5 9.5L3 12l2.5 2.5'
            'M18.5 9.5L21 12l-2.5 2.5"/>',                                                            # move
    0xE7A7: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',                    # undo
    0xE7A8: '<path d="M6.5 2.5v14a1 1 0 0 0 1 1h14M2.5 6.5h14a1 1 0 0 1 1 1v14"/>',                   # area (crop)
    0xE962: '<rect x="6.5" y="3" width="11" height="18" rx="5.5"/><path d="M12 6.5v4"/>',             # mouse
    0xE80F: '<path d="M3.5 11.5L12 4l8.5 7.5"/><path d="M6 9.5V20h4.5v-6h3v6H18V9.5"/>',               # home
}
_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="C" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round">{}</svg>')
_renderers: dict[tuple[int, str], object] = {}


def has(glyph: str) -> bool:
    return len(glyph) == 1 and ord(glyph) in SHAPES


def paint(painter: QPainter, glyph: str, rect: QRectF, colour: str) -> bool:
    """Draws the icon of a Segoe glyph into rect. False when there is no drawing of it."""
    if not has(glyph):
        return False
    key = (ord(glyph), colour)
    renderer = _renderers.get(key)
    if renderer is None:
        from PySide6.QtSvg import QSvgRenderer
        svg = _SVG.format(SHAPES[ord(glyph)]).replace('"C"', f'"{colour}"')
        renderer = _renderers[key] = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    renderer.render(painter, rect)
    return True


def pixmap(glyph: str, px: int, colour: str) -> QPixmap:
    image = QPixmap(px, px)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint(painter, glyph, QRectF(0, 0, px, px), colour)
    painter.end()
    return image
