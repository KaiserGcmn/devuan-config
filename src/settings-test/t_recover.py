"""A dwm that starts in the place of another one (after a crash, or dwm-restart) finds everything as it was: cases that were
wrong until 2027-01-01. DWM=/file tries another one (one built with -fsanitize=address needs FIRST=/path/of/libasan.so). Needs gcc, and Xephyr with Xinerama."""
import ctypes as C
import os
import re
import subprocess
import time

import room

r = room.Room(313)
x = C.CDLL('libX11.so.6')
x.XOpenDisplay.restype = C.c_void_p
for f in (x.XDefaultRootWindow, x.XCreateSimpleWindow, x.XInternAtom, x.XGetSelectionOwner):
    f.restype = C.c_ulong
L = C.c_ulong
DWM = os.environ.get('DWM') or '/usr/local/bin/dwm'
NOSCREEN = '''
#include <unistd.h>
#include <stdlib.h>
#include <dlfcn.h>
void *XineramaQueryScreens(void *d, int *n) {
    void *(*real)(void *, int *) = dlsym(RTLD_NEXT, "XineramaQueryScreens");
    if (access(getenv("NO_SCREEN"), F_OK) == 0) { *n = 0; return NULL; }
    return real(d, n);
}'''


class Attributes(C.Structure):
    _fields_ = [('x', C.c_int), ('y', C.c_int), ('w', C.c_int), ('h', C.c_int), ('rest', C.c_char * 200)]


class Override(C.Structure):        # XSetWindowAttributes up to what is needed here
    _fields_ = [('a', L * 9), ('event_mask', C.c_long), ('dont', C.c_long), ('override', C.c_int), ('rest', C.c_char * 40)]


class Message(C.Structure):
    _fields_ = [('type', C.c_int), ('serial', L), ('sent', C.c_int), ('display', C.c_void_p), ('window', L), ('kind', L), ('format', C.c_int),
                ('data', C.c_long * 5), ('pad', C.c_long * 24)]


def dwm():
    """Another dwm in the place of the one before, which ends at once like after a crash."""
    old = next((p for p in reversed(r.running) if p.args[0] in (DWM, '/usr/local/bin/dwm') and p.poll() is None), None)
    if old:
        old.kill()
        old.wait(5)
    new = r.start([DWM], env=dict(r.env, LD_PRELOAD=':'.join(filter(None, [os.environ.get('FIRST'), r.home + '/noscreen.so'])), NO_SCREEN=r.home + '/off'), stderr=subprocess.DEVNULL)
    if not r.until(lambda: x.XGetSelectionOwner(d, L(atom('_NET_SYSTEM_TRAY_S0')))) or new.poll() is not None:
        raise SystemExit('BAD dwm did not start: %s' % new.poll())
    time.sleep(0.3)
    return new


atom = lambda name: x.XInternAtom(d, name.encode(), 0)
clients = lambda: [int(w, 16) for w in re.findall(r'0x[0-9a-f]+', r.do('xprop', '-root', '_NET_CLIENT_LIST').stdout)]
active = lambda: ([int(w, 16) for w in re.findall(r'0x[0-9a-f]+', r.do('xprop', '-root', '_NET_ACTIVE_WINDOW').stdout)] or [0])[0]


def window(name, size=(300, 200), floats=False, over=None):
    w = x.XCreateSimpleWindow(d, root, 400, 300, *size, 0, 0, 0xffffff)
    x.XStoreName(d, L(w), name.encode())
    if floats:
        x.XSetTransientForHint(d, L(w), L(floats))
    if over:
        set_ = Override(override=1)
        x.XChangeWindowAttributes(d, L(w), L(1 << 9), C.byref(set_))
    x.XMapWindow(d, L(w))
    x.XSync(d, 0)
    time.sleep(0.15)
    return w


def place(w):
    found = re.search(r'X=(-?\d+)\nY=(-?\d+)\nWIDTH=(\d+)\nHEIGHT=(\d+)', r.do('xdotool', 'getwindowgeometry', '--shell', str(w)).stdout)
    return tuple(map(int, found.groups()))


def tell(w, kind, *data):
    to = x.XGetSelectionOwner(d, L(atom('_NET_SYSTEM_TRAY_S0'))) if 'TRAY' in kind else root
    m = Message(type=33, window=to if 'TRAY' in kind else w, kind=atom(kind), format=32, data=(C.c_long * 5)(*data))
    x.XSendEvent(d, L(to), 0, C.c_long(0 if 'TRAY' in kind else 1 << 20 | 1 << 19), C.byref(m))
    x.XSync(d, 0)
    time.sleep(0.2)


def bar_width():
    """How much of the right end the tray takes."""
    found = [place(w) for w in r.do('xdotool', 'search', '--onlyvisible', '--class', '^dwm$').stdout.split()]
    return next(g[2] for g in found if g[3] < 60)


def close(*windows):
    for w in windows:
        x.XDestroyWindow(d, L(w))
    x.XSync(d, 0)
    time.sleep(0.2)


try:
    with open(r.home + '/n.c', 'w') as f:
        f.write(NOSCREEN)
    subprocess.run(['gcc', '-D_GNU_SOURCE', '-shared', '-fPIC', '-o', r.home + '/noscreen.so', r.home + '/n.c', '-ldl'], check=True)
    d = C.c_void_p(x.XOpenDisplay(r.env['DISPLAY'].encode()))
    root = x.XDefaultRootWindow(d)
    dwm()

    # ---- a click gives the focus
    one, two = window('one'), window('two')
    three = window('three', floats=one)
    r.do('xdotool', 'mousemove', *map(str, (place(three)[0] + 100, place(three)[1] + 60)))
    r.do('xdotool', 'key', 'alt+j')
    time.sleep(0.2)
    while active() == three:
        r.do('xdotool', 'key', 'alt+j')
        time.sleep(0.2)
    before = active()
    dwm()
    same = active() == before
    r.do('xdotool', 'click', '1')
    time.sleep(0.2)
    r.say(same and active() == three, 'after a restart a click still gives the focus to the window under the pointer')

    # ---- an open menu stays a menu
    menu = window('menu', floats=one, over=True)
    dwm()
    r.say(menu not in clients() and len(clients()) == 3, 'an open menu is not taken for a window')
    close(menu, two, three)

    # ---- full screen, and back
    floating = window('floating', (320, 210), floats=one)
    was = place(floating)
    tell(floating, '_NET_WM_STATE', 1, atom('_NET_WM_STATE_FULLSCREEN'), 0)
    full = place(floating)
    dwm()
    stays = place(floating) == full
    tell(floating, '_NET_WM_STATE', 0, atom('_NET_WM_STATE_FULLSCREEN'), 0)
    r.say(full[2] > 1000 and stays and place(floating) == was, 'a floating window in full screen goes back to its old size: %s, %s' % (was, place(floating)))
    r.say('BACK' not in r.do('xprop', '-id', str(floating)).stdout, 'and nothing of it is left on the window')
    close(floating)

    # ---- a window of another workspace
    r.do('xdotool', 'key', 'alt+2')
    time.sleep(0.2)
    tell(one, '_NET_WM_STATE', 1, atom('_NET_WM_STATE_FULLSCREEN'), 0)
    hidden = place(one)[0] < 0
    r.do('xdotool', 'key', 'alt+1')
    time.sleep(0.2)
    r.say(hidden and place(one)[:3] == (0, 0, 1920), 'a window that goes to full screen on another workspace does not cover this one')
    tell(one, '_NET_WM_STATE', 0, atom('_NET_WM_STATE_FULLSCREEN'), 0)
    r.do('xdotool', 'key', 'alt+5')
    r.do('xdotool', 'key', 'alt+f')
    time.sleep(0.2)
    free = window('free')
    was = place(free)
    r.do('xdotool', 'key', 'alt+1')
    time.sleep(0.2)
    dwm()
    r.do('xdotool', 'key', 'alt+5')
    time.sleep(0.2)
    r.say(was[0] > 0 and place(free) == was, 'a window in FLOAT on another workspace keeps its place: %s, %s' % (was, place(free)))
    close(free)

    # ---- the layout of an empty workspace
    r.do('xdotool', 'key', 'alt+7')
    time.sleep(0.2)
    r.do('xdotool', 'key', 'alt+m')
    time.sleep(0.2)
    dwm()
    a, b = window('a'), window('b')
    r.say(place(a) == place(b), 'a layout chosen on an empty workspace stays')
    close(a, b)
    r.do('xdotool', 'key', 'alt+1')

    # ---- an icon of the tray
    empty = bar_width()
    icon = x.XCreateSimpleWindow(d, root, 0, 0, 20, 20, 0, 0, 0xff)
    x.XMapWindow(d, L(icon))
    time.sleep(0.2)
    tell(icon, '_NET_SYSTEM_TRAY_OPCODE', 0, 0, icon, 0, 0)
    there = bar_width()
    dwm()
    tell(icon, '_NET_SYSTEM_TRAY_OPCODE', 0, 0, icon, 0, 0)
    again, managed = bar_width(), icon in clients()
    x.XResizeWindow(d, L(icon), 20, 20)
    x.XSync(d, 0)
    close(icon)
    r.say(there < empty and again == there and not managed and bar_width() == empty,
          'an icon goes back to the tray, and its place goes with it: %s' % [empty, there, again, bar_width()])
    r.do('xdotool', 'mousemove', '600', '400', 'click', '1')
    r.say(r.do('timeout', '2', 'xdotool', 'getmouselocation').returncode == 0 and len(clients()) == 1, 'the mouse is not held')

    # ---- every output off for a moment
    now = dwm()
    work = lambda: sum(map(int, open('/proc/%d/stat' % now.pid).read().rpartition(')')[2].split()[11:13]))
    open(r.home + '/off', 'w').close()
    m = Message(type=22, window=root)           # ConfigureNotify
    attributes = Attributes()
    x.XGetWindowAttributes(d, L(root), C.byref(attributes))

    class Configure(C.Structure):
        _fields_ = [('type', C.c_int), ('serial', L), ('sent', C.c_int), ('display', C.c_void_p), ('event', L), ('window', L), ('x', C.c_int), ('y', C.c_int),
                    ('w', C.c_int), ('h', C.c_int), ('pad', C.c_long * 24)]
    began = work()
    for w in (attributes.w - 1, attributes.w):
        x.XSendEvent(d, L(root), 0, C.c_long(1 << 17), C.byref(Configure(type=22, event=root, window=root, w=w, h=attributes.h)))
    x.XSync(d, 0)
    time.sleep(1)
    used = work() - began
    os.remove(r.home + '/off')
    x.XSendEvent(d, L(root), 0, C.c_long(1 << 17), C.byref(Configure(type=22, event=root, window=root, w=attributes.w - 1, h=attributes.h)))
    x.XSync(d, 0)
    c = window('later')
    r.say(used < 30 and c in clients(), 'every output off for a moment: dwm goes on (%d ms of work)' % (used * 10))
    close(c)
finally:
    r.close()
