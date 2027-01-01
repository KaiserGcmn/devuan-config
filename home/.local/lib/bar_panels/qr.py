"""A QR code on the screen, made by libqrencode. Without that library there is none."""
import ctypes as C
import functools

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa: E402

EDGE = 4                # squares of white around it, without which it cannot be read
MIDDLE = 1              # how much of it may be dirty


class Result(C.Structure):
    _fields_ = [('version', C.c_int), ('width', C.c_int), ('data', C.POINTER(C.c_ubyte))]


@functools.lru_cache(None)
def library():
    try:
        lib = C.CDLL('libqrencode.so.4')
    except OSError:
        return None
    lib.QRcode_encodeString8bit.restype = C.POINTER(Result)
    lib.QRcode_encodeString8bit.argtypes = [C.c_char_p, C.c_int, C.c_int]
    lib.QRcode_free.argtypes = [C.POINTER(Result)]
    return lib


def squares(text):
    """Rows of True for black and False for white, or None."""
    lib = library()
    found = lib.QRcode_encodeString8bit(text.encode(), 0, MIDDLE) if lib else None
    if not found:
        return None
    n, data = found[0].width, found[0].data
    rows = [[bool(data[y * n + x] & 1) for x in range(n)] for y in range(n)]
    lib.QRcode_free(found)
    return rows


def widget(text, size=5):
    """size: pixels of a square."""
    rows = squares(text)
    if rows is None:
        return None
    area = Gtk.DrawingArea()
    side = (len(rows) + 2 * EDGE) * size
    area.set_size_request(side, side)
    area.set_halign(Gtk.Align.START)

    def draw(_w, cr):
        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(0, 0, side, side)
        cr.fill()
        cr.set_source_rgb(0, 0, 0)
        for y, row in enumerate(rows):
            for x, black in enumerate(row):
                if black:
                    cr.rectangle((x + EDGE) * size, (y + EDGE) * size, size, size)
        cr.fill()
    area.connect('draw', draw)
    return area
