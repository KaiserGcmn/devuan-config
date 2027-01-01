"""Colours of their own for the numbers of the workspaces, the place and the size of the bar, and how the windows are laid out
(windows.py). dwm reads them from a small file
(~/.local/src/desktop-patches/dwm/tagcolors.h) when it starts and when it is told. This module needs no GTK."""
import ctypes as C
import functools
import os
import subprocess
import time

from . import choices, colors

FILE = os.path.join(choices.CONFIG, 'dwm-tags.conf')
COUNT = 9               # tags in dwm's config.h
FONT, ROOM = b'Maple Mono:style=SemiBold:size=%d', 6       # of the bar, and its height beyond that of the font; as there
TEXT, SYMBOLS = 12, 16                                      # points and pixels, as there
# The word after which dwm reads its colours and this file again; a number that is new has to follow.
TELL = 'xprop', '-root', '-f', '_APPEARANCE_CHANGED', '32c', '-set', '_APPEARANCE_CHANGED'
renewing = None         # the dwm that renew() has started last, and the process for it
SIZES = {'bar_height': (20, 56), 'bar_text': (8, 24), 'bar_symbols': (12, 32)}     # what the page offers
# The accents of the Appearance page, and what they lack.
COLOURS = (*colors.ACCENTS, ('Yellow', '#f0d060'), ('White', '#edf0f4'))


def valid(value, things=tuple(map(str, range(1, COUNT + 1)))):
    """Colours for some of these things."""
    return isinstance(value, dict) and all(key in things and colors.is_colour(colour) for key, colour in value.items())


def fit(colour):
    """The colour, light enough to be read on the bar."""
    return colors.fit('load_normal', colour.lower())


@functools.lru_cache(None)
def letters(points):
    """How high a line of the bar's text is, as dwm measures it."""
    x11, xft = C.CDLL('libX11.so.6'), C.CDLL('libXft.so.2')
    x11.XOpenDisplay.restype, x11.XOpenDisplay.argtypes = C.c_void_p, [C.c_char_p]
    x11.XDefaultScreen.argtypes = x11.XCloseDisplay.argtypes = [C.c_void_p]
    xft.XftFontOpenName.restype, xft.XftFontOpenName.argtypes = C.POINTER(C.c_int), [C.c_void_p, C.c_int, C.c_char_p]
    xft.XftFontClose.argtypes = [C.c_void_p, C.c_void_p]
    d = x11.XOpenDisplay(None)
    if not d:
        return 22 * points // TEXT
    font = xft.XftFontOpenName(d, x11.XDefaultScreen(d), FONT % points)
    high = font[0] + font[1] if font else 22 * points // TEXT      # ascent and descent
    if font:
        xft.XftFontClose(d, font)
    x11.XCloseDisplay(d)
    return high


def least(text, symbols):
    """The lowest bar that this text and these symbols fit in; sizebar() in tagcolors.h counts in the same way."""
    return max(letters(text or TEXT), (symbols or SYMBOLS) + 2) + 2


def height(wish, text, symbols):
    """The height that the bar gets; wish is 0 when it follows the text."""
    return max(wish or letters(text or TEXT) + ROOM, least(text, symbols))


def use(wish, top=False, high=0, text=TEXT, symbols=SYMBOLS, more=''):
    size = ''.join('bar %s %d\n' % (name, value) for name, value, usual in (
        ('height', high, 0), ('text', text, TEXT), ('symbols', symbols, SYMBOLS)) if value != usual) + more
    if wish or top or size:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE + '.new', 'w') as f:
            f.write('# Written by the Settings window.\n' + 'bar top\n' * top
                    + size + ''.join('%s %s\n' % item for item in sorted(wish.items())))
        os.replace(FILE + '.new', FILE)
    elif os.path.exists(FILE):
        os.remove(FILE)
    subprocess.run([*TELL, str(int(time.time()) & 0x7fffffff)], timeout=5)


def renew():
    """If another dwm was installed after the running one was started, it takes its place now, because the old one may not know
    what was chosen. All windows stay (dwm-restart). Each is tried once: one that is broken does not come back with every change."""
    global renewing
    try:
        with open(os.path.join(os.environ.get('XDG_RUNTIME_DIR', ''), 'dwm-session.pid')) as f:
            session = f.read().strip()
        with open('/proc/%s/task/%s/children' % (session, session)) as f:
            programs = f.read().split()
        new = None
        for pid in programs:
            with open('/proc/%s/comm' % pid) as f:
                if f.read() != 'dwm\n':         # others do not even let themselves be looked at
                    continue
            program, old, _ = os.readlink('/proc/%s/exe' % pid).partition(' (deleted)')
            new = os.stat(program).st_mtime_ns if old else None
    except OSError:             # not in a session that can do it
        return
    if new and (not renewing or renewing[0] != new):
        # It is told once more in the end, for what was chosen while it started.
        renewing = new, subprocess.Popen(['sh', '-c', 'dwm-restart && exec "$@" "$(date +%s)"', 'sh', *TELL], stdin=subprocess.DEVNULL,
                                         start_new_session=True)
