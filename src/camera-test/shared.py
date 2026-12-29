"""The hidden Xwayland of desk.py (CHIP=1) shares only the pixmaps of redirected windows, so direct.py gets one of those."""
import ctypes
from ctypes import c_int, c_long, c_uint, c_ulong, c_void_p

from camera_app import direct

composite = ctypes.CDLL('libXcomposite.so.1')
composite.XCompositeNameWindowPixmap.restype = c_ulong
composite.XCompositeNameWindowPixmap.argtypes = [c_void_p, c_ulong]
composite.XCompositeRedirectWindow.argtypes = [c_void_p, c_ulong, c_int]


class Attributes(ctypes.Structure):
    _fields_ = [('before', c_long * 11), ('override', c_int), ('after', c_long * 2)]


def new_pixmap(self, width, height):
    x, wanted = self.x, Attributes(override=1)
    x.XCreateWindow.restype = c_ulong
    x.XCreateWindow.argtypes = [c_void_p, c_ulong, c_int, c_int, c_uint, c_uint, c_uint, c_int, c_uint, c_void_p, c_ulong, c_void_p]
    x.XMapWindow.argtypes = [c_void_p, c_ulong]
    window = x.XCreateWindow(self.server, x.XDefaultRootWindow(self.server), 5000, 0, width, height, 0, 24, 1, self.visual, 1 << 9, ctypes.byref(wanted))
    composite.XCompositeRedirectWindow(self.server, window, 1)
    x.XMapWindow(self.server, window)
    return composite.XCompositeNameWindowPixmap(self.server, window)


direct.Direct.new_pixmap = new_pixmap
