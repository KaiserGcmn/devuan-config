"""The size of the letters in programs and in the terminal, and of the pointer. Files that belong to somebody
else stay as they are: only the lines about these sizes change in xsettingsd.conf, and ~/.Xresources gets a
file beside it that is merged after it (also by the command appearance). This module needs no GTK."""
import ctypes as C
import os
import re
import struct
import subprocess
import sys

from . import choices

XSETTINGS = os.path.join(choices.CONFIG, 'xsettingsd', 'xsettingsd.conf')
XRESOURCES = os.path.expanduser('~/.Xresources')
SIZES = os.path.join(choices.CONFIG, 'sizes.Xresources')
POINTER = os.path.join(choices.CONFIG, 'pointer-size')         # ~/.xprofile gives it to the session
THEMES = [os.path.expanduser('~/.icons'), os.path.expanduser('~/.local/share/icons'), '/usr/local/share/icons', '/usr/share/icons']
DPI = 96 * 1024
IMAGE = 0xfffd0002      # the kind of a picture in a pointer file


def load(path):
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return ''


def store(path, text):
    """'' takes the file away."""
    if text == load(path):
        return
    if not text:
        os.remove(path)
        return
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.new', 'w') as f:
        f.write(text)
    os.replace(path + '.new', path)


def run(*argv):
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5)
        if done.returncode and argv[0] != 'pkill':      # 1: nothing of that name runs
            print('%s: %s' % (argv[0], done.stderr.strip()), file=sys.stderr, flush=True)
    except (OSError, subprocess.TimeoutExpired) as e:
        print('%s: %s' % (argv[0], e), file=sys.stderr, flush=True)


# ---------------------------------------------------------------- what is there
def terminal_size():
    """The size of the letters that ~/.Xresources gives the terminal."""
    m = re.search(r'(?mi)^urxvt[.*]font:.*?size=(\d+)', load(XRESOURCES))
    return int(m[1]) if m else 11


def pointer_theme():
    m = re.search(r'(?m)^Gtk/CursorThemeName\s+"([^"]*)"', load(XSETTINGS))
    return m[1] if m else os.environ.get('XCURSOR_THEME') or 'default'


def pointer_folder(theme):
    return next((d for d in (os.path.join(base, theme, 'cursors') for base in THEMES) if os.path.isdir(d)), None)


def pointer_sizes(theme=None):
    """The sizes that the theme was drawn in."""
    folder = pointer_folder(theme or pointer_theme())
    try:
        with open(os.path.join(folder or '', 'left_ptr'), 'rb') as f:
            magic, header, _, count = struct.unpack('<4sIII', f.read(16))
            f.seek(header)
            parts = [struct.unpack('<III', f.read(12)) for _ in range(min(count, 1000))]
    except (OSError, struct.error):
        return []
    return sorted({size for kind, size, _ in parts if kind == IMAGE}) if magic == b'Xcur' else []


# ---------------------------------------------------------------- change it
def xsettings(text, scale, pointer):
    """xsettingsd.conf with these sizes; None is what it was before anything was chosen."""
    dpi = DPI * (scale or 100) // 100
    text = re.sub(r'(?m)^Xft/DPI\s.*\n?', '', text)
    if text and not text.endswith('\n'):
        text += '\n'
    if re.search(r'(?m)^Gdk/UnscaledDPI\s', text):
        text = re.sub(r'(?m)^(Gdk/UnscaledDPI\s+).*$', lambda m: m[1] + str(dpi), text)
    if scale:
        text = re.sub(r'\A', 'Xft/DPI %d\n' % dpi, text)
    if pointer:
        text = re.sub(r'(?m)^(Gtk/CursorThemeSize\s+).*$', lambda m: m[1] + str(pointer), text)
    return text


def xresources(terminal, pointer):
    """The lines that go over those of ~/.Xresources."""
    lines = []
    if terminal:
        for name, value in re.findall(r'(?mi)^(urxvt[.*]\w*font)\s*:\s*(.+)$', load(XRESOURCES)):
            lines.append('%s: %s' % (name, re.sub(r'size=\d+', 'size=%d' % terminal, value)))
    if pointer:
        lines.append('Xcursor.size: %d' % pointer)
    return '! Written by the Settings window; goes over ~/.Xresources.\n%s\n' % '\n'.join(lines) if lines else ''


def use(scale, terminal, pointer, moved):
    """None is what the files say by themselves. moved: the pointer has another size than before."""
    store(XSETTINGS, xsettings(load(XSETTINGS), scale, pointer or (moved and default_pointer())))
    run('pkill', '-HUP', '-x', '-u', str(os.getuid()), 'xsettingsd')
    store(SIZES, xresources(terminal, pointer))
    colours = os.path.join(choices.CONFIG, 'appearance', 'Xresources')
    for path in (XRESOURCES, colours, SIZES):
        if os.path.exists(path):
            run('xrdb', '-merge', path)
    store(POINTER, 'XCURSOR_SIZE=%d\n' % pointer if pointer else '')
    if moved:
        change_pointers(pointer or default_pointer())


def default_pointer():
    m = re.search(r'(?mi)^xcursor\.size\s*:\s*(\d+)', load(XRESOURCES))
    return int(m[1]) if m else 24


def change_pointers(size, theme=None):
    """Give every program that runs the pointers in this size: the server changes them by their names.
    The pictures must have an owner, or the server does not let anybody read them (a screen recorder does that).
    So the connection that made them stays in the server, as with xsetroot, and the next change removes it."""
    theme = theme or pointer_theme()
    folder = pointer_folder(theme)
    if not folder:
        return
    x, cursor, fixes = C.CDLL('libX11.so.6'), C.CDLL('libXcursor.so.1'), C.CDLL('libXfixes.so.3')
    pointer, number = C.c_void_p, C.c_ulong
    for function, result, *kinds in (
            (x.XOpenDisplay, pointer, C.c_char_p), (x.XCloseDisplay, C.c_int, pointer), (x.XDefaultRootWindow, number, pointer),
            (x.XInternAtom, number, pointer, C.c_char_p, C.c_int), (x.XFreeCursor, C.c_int, pointer, number),
            (x.XGetWindowProperty, C.c_int, pointer, number, number, C.c_long, C.c_long, C.c_int, number, *[pointer] * 5),
            (x.XChangeProperty, C.c_int, pointer, number, number, number, C.c_int, C.c_int, pointer, C.c_int),
            (x.XSync, C.c_int, pointer, C.c_int), (x.XSetErrorHandler, pointer, pointer), (x.XKillClient, C.c_int, pointer, number), (x.XSetCloseDownMode, C.c_int, pointer, C.c_int), (x.XFree, C.c_int, pointer),
            (cursor.XcursorLibraryLoadImages, pointer, C.c_char_p, C.c_char_p, C.c_int),
            (cursor.XcursorImagesLoadCursor, number, pointer, pointer), (cursor.XcursorImagesDestroy, None, pointer),
            (fixes.XFixesChangeCursorByName, None, pointer, number, C.c_char_p)):
        function.restype, function.argtypes = result, kinds
    d = x.XOpenDisplay(None)
    if not d:
        return
    made = 0
    for name in map(os.fsencode, os.listdir(folder)):
        images = cursor.XcursorLibraryLoadImages(name, os.fsencode(theme), size)
        if not images:
            continue
        new = cursor.XcursorImagesLoadCursor(d, images)
        cursor.XcursorImagesDestroy(images)
        if new:
            fixes.XFixesChangeCursorByName(d, new, name)
            if made:
                x.XFreeCursor(d, made)
            made = new                  # one stays, as the name of this connection for XKillClient
    if made:
        root, note, kind = x.XDefaultRootWindow(d), x.XInternAtom(d, b'_POINTER_SIZE_ID', 0), 20      # PIXMAP, as in xsetroot
        found, form, count, more, data = C.c_ulong(), C.c_int(), C.c_ulong(), C.c_ulong(), C.POINTER(C.c_ulong)()
        x.XGetWindowProperty(d, root, note, 0, 1, 0, kind, *map(C.byref, (found, form, count, more, data)))
        if data:
            if found.value == kind and count.value == 1:
                # Somebody else can have removed it already; Xlib would end this program for that.
                nothing = C.CFUNCTYPE(C.c_int, pointer, pointer)(lambda *_: 0)
                before = x.XSetErrorHandler(C.cast(nothing, pointer))
                x.XKillClient(d, data[0])
                x.XSync(d, 0)
                x.XSetErrorHandler(before)
            x.XFree(data)
        x.XChangeProperty(d, root, note, kind, 32, 0, C.byref(C.c_ulong(made)), 1)
        x.XSetCloseDownMode(d, 1)       # RetainPermanent
    x.XCloseDisplay(d)