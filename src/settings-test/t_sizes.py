"""The size of the letters and of the pointer: the files, the programs that run, and back again."""
import ctypes as C
import os
import re
import signal

import room

r = room.Room(273)
conf, resources = r.config + '/xsettingsd/xsettingsd.conf', r.home + '/.Xresources'
SETTINGS = 'Gdk/UnscaledDPI 98304\nGdk/WindowScalingFactor 1\nNet/ThemeName "AMOLED-Black"\nGtk/CursorThemeSize 24\nGtk/CursorThemeName "maplestory"\n'
RESOURCES = 'Xcursor.size: 24\nURxvt.font: xft:Maple Mono:size=11,xft:FreeMono:size=11\nURxvt.boldFont: xft:Maple Mono:bold:size=11\nURxvt.foreground: #ffffff\n'
theme = lambda: r.do('xrdb', '-query').stdout


class Image(C.Structure):
    _fields_ = [('x', C.c_short), ('y', C.c_short), ('width', C.c_ushort), ('height', C.c_ushort)]


def pointer():
    """The width of the pointer that is seen."""
    x, fixes = C.CDLL('libX11.so.6'), C.CDLL('libXfixes.so.3')
    x.XOpenDisplay.restype, fixes.XFixesGetCursorImage.restype = C.c_void_p, C.POINTER(Image)
    d = C.c_void_p(x.XOpenDisplay(r.env['DISPLAY'].encode()))
    image = fixes.XFixesGetCursorImage(d)
    width = image.contents.width if image else 0        # 0: none is seen at this moment
    x.XCloseDisplay(d)
    return width


try:
    os.makedirs(os.path.dirname(conf))
    for path, text in ((conf, SETTINGS), (resources, RESOURCES)):
        with open(path, 'w') as f:
            f.write(text)
    daemon = r.start(['xsettingsd', '-c', conf], stderr=room.desk.subprocess.DEVNULL)
    os.remove(r.home + '/bin/xrdb')                  # the real one: this display has resources of its own
    with open(r.home + '/bin/pkill', 'w') as f:     # only the one of this display
        f.write('#!/bin/sh\necho "pkill $*" >>%s/calls\nkill -HUP %d\n' % (r.home, daemon.pid))
    r.do('xrdb', '-merge', resources)
    p = r.page('display')
    high = lambda: (r.ask('row', 'Size') or [0] * 4)[3]
    before = high()
    r.say(r.shows('Text and pointer') and r.shows('Usual'), 'the sizes are offered, those of the pointer from its theme')
    r.press('button', 'Larger')
    r.say(r.until(lambda: 'Xft/DPI 122880\n' in r.read('.config/xsettingsd/xsettingsd.conf')) and 'Gdk/UnscaledDPI 122880' in
          r.read('.config/xsettingsd/xsettingsd.conf'), 'larger letters are kept')
    r.say(r.until(lambda: high() > before + 4), 'and the open window has them at once: rows %d -> %d' % (before, high()))
    form = lambda: [int(v) for v in re.findall(r'(?:X|Y|WIDTH|HEIGHT)=(\d+)', r.do('xdotool', 'getwindowgeometry', '--shell', r.windows('settings')[0]).stdout)]
    r.say(r.until(lambda: form() in ([335, 112, 1250, 975], [335, 113, 1250, 975])), 'the window grows around its middle: %s' % form())
    room.time.sleep(0.4)
    last = r.ask('row', 'Lock, shut down')
    r.say(last and last[1] + last[3] <= 1050, 'and its whole list is seen')
    if os.environ.get('SHOTS'):
        r.screen('larger').save(os.environ['SHOTS'] + '/larger.png')
    small = pointer()
    r.press('button', 'Big')
    r.say(r.until(lambda: pointer() > small * 1.5), 'the pointer that is seen grows: %d -> %d' % (small, pointer()))
    r.say(r.read('.config/pointer-size') == 'XCURSOR_SIZE=48\n' and 'Gtk/CursorThemeSize 48' in r.read('.config/xsettingsd/xsettingsd.conf')
          and re.search(r'Xcursor.size:\s+48', theme()), 'for new programs and the next session too')
    r.press('scale', 'Terminal', 0.8)
    r.say(r.until(lambda: re.search(r'URxvt.font:\s+xft:Maple Mono:size=1[5-7],xft:FreeMono:size=1[5-7]', theme())) and
          re.search(r'boldFont:.*bold:size=1[5-7]', theme()), 'the terminal gets its size: %s' % r.chosen().get('terminal_size'))
    r.say(r.read('.Xresources') == RESOURCES, '~/.Xresources stays as it is')
    look = r.config + '/appearance/settings.json'
    for way in ('with a theme', 'without one'):         # as at the next login: the X server has forgotten them
        r.do('xrdb', '-remove')
        r.do('appearance', 'resume')
        r.say(re.search(r'URxvt.font:.*size=1[5-7]', theme()) and re.search(r'Xcursor.size:\s+48', theme()), 'the next session has them too, ' + way)
        if os.path.exists(look):
            os.rename(look, look + '.old')
    os.rename(look + '.old', look)

    # quick settings opens wide enough
    p.send_signal(signal.SIGSTOP)            # two windows: the other one would answer for this one
    q = r.program('quick-settings')
    r.until(lambda: r.windows('quick-settings'))
    room.time.sleep(0.8)
    r.say(r.shows('Do not disturb'), 'quick settings')
    wide = max(int(r.do('xdotool', 'getwindowgeometry', '--shell', w).stdout.split('WIDTH=')[1].split()[0]) for w in r.windows('quick-settings'))
    r.say(wide == 525, 'it grows with the letters: %d' % wide)
    q.send_signal(signal.SIGTERM)
    q.wait(5)
    p.send_signal(signal.SIGCONT)

    r.press('button', 'Normal')
    r.press('button', 'Usual')
    r.say(r.until(lambda: pointer() == small), 'the small pointer again')
    r.press('scale', 'Terminal', 0.3)
    r.until(lambda: r.chosen().get('terminal_size') is None)
    r.say(r.until(lambda: r.read('.config/xsettingsd/xsettingsd.conf') == SETTINGS), 'back to normal: the file is as it was')
    r.say(r.chosen() == {} and not os.path.exists(r.config + '/pointer-size') and not os.path.exists(r.config + '/sizes.Xresources'),
          'and nothing is left: %s' % r.chosen())
    r.say(re.search(r'URxvt.font:\s+xft:Maple Mono:size=11,', theme()), 'the terminal has its old letters')

    # The pictures of the pointers have an owner in the server (else nobody can read them), and only one.
    change = lambda size: r.do('/usr/bin/python3', '-c', "import sys; sys.path.insert(0, %r)\nfrom bar_panels import lettering\n"
                               "lettering.change_pointers(%d, 'maplestory')\nprint('done')" % (room.LIB + '/lib', size)).stdout
    owner = lambda: int(re.search(r'id # (0x[0-9a-f]+)', r.do('xprop', '-root', '_POINTER_SIZE_ID').stdout)[1], 16) >> 21
    owners = [(change((24, 48)[n % 2]), owner(), pointer())[1:] for n in range(12)]
    r.say(len({o for o, _ in owners}) <= 3 and [w for _, w in owners] == [small, 2 * small] * 6, 'twelve changes leave one owner: %s' % owners)
    r.do('python3', '-c', '''import ctypes as C
x = C.CDLL('libX11.so.6'); x.XOpenDisplay.restype = C.c_void_p; d = C.c_void_p(x.XOpenDisplay(None)); v = C.c_ulong(0x1fe00001)
x.XChangeProperty(d, C.c_ulong(x.XDefaultRootWindow(d)), C.c_ulong(x.XInternAtom(d, b'_POINTER_SIZE_ID', 0)), C.c_ulong(20), 32, 0, C.byref(v), 1); x.XSync(d, 0)''')
    r.say(change(48) == 'done\n' and pointer() == 2 * small, 'an owner that is gone does no harm')
finally:
    r.close()
