#!/usr/bin/python3 -I
"""Swap every named cursor already in use on the display for the one of a theme.

Usage: live-apply.py [THEME]   (red-and-black if none is given)
"""
import ctypes, os, sys
x11 = ctypes.CDLL('libX11.so.6'); xc = ctypes.CDLL('libXcursor.so.1'); xf = ctypes.CDLL('libXfixes.so.3')
x11.XOpenDisplay.restype = ctypes.c_void_p
x11.XFlush.argtypes = x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
xc.XcursorSetTheme.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
xc.XcursorSetDefaultSize.argtypes = [ctypes.c_void_p, ctypes.c_int]
xc.XcursorLibraryLoadCursor.argtypes = [ctypes.c_void_p, ctypes.c_char_p]; xc.XcursorLibraryLoadCursor.restype = ctypes.c_ulong
xf.XFixesChangeCursorByName.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_char_p]
d = x11.XOpenDisplay(None)
theme = sys.argv[1] if len(sys.argv) > 1 else 'red-and-black'
xc.XcursorSetTheme(d, theme.encode()); xc.XcursorSetDefaultSize(d, 24)
done = 0
for name in sorted(os.listdir(f'/usr/share/icons/{theme}/cursors')):
    c = xc.XcursorLibraryLoadCursor(d, name.encode())
    if c:
        xf.XFixesChangeCursorByName(d, c, name.encode()); done += 1
x11.XFlush(d); x11.XCloseDisplay(d)
print('replaced names:', done)
