#!/usr/bin/python3
"""Run two dwm builds side by side in hidden Xephyr displays, do the same things in
both and compare the screens pixel by pixel.

  compare.py OLD NEW [-p PART] [-o DIR]     differing screens are saved in DIR as PNG

PART is windows (status panels, tags, layouts, keys, mouse), tray (icons that come, go
and move) or monitors (two monitors, then one, then other sizes). The parts use different
displays, so they can run at the same time.

Nothing touches the real session: each dwm has its own display, home and runtime
directory, no D-Bus and no sound server, and the programs it starts (urxvt, dmenu_run,
flameshot, xset) are stand-ins that only write a line to a log. The volume, brightness
and do-not-disturb keys are not pressed, because they run fixed paths.
"""
import argparse, os, signal, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageChops

W, H = 1920, 1200
CLOCK = 'DATE 23.11.2026|TIME 14:19:55'
BAT = 'BAT [▰▰▰▰▱]   80% •'
STATUS = (
    [f'CPU {c:3}%|RAM {r:3}%|{BAT}|{CLOCK}' for c, r in
     [(0, 1), (2, 15), (16, 20), (33, 49), (50, 51), (60, 72), (84, 85), (86, 99), (100, 100)]]
    + [f'CPU   7%|RAM  38%|BAT [▰▱▱▱▱]  {b}|{CLOCK}' for b in
       ('100% ↑', '  5% ↑', '100% •', '  3% •', ' 80% ↓', ' 47% ↓', ' 11% ↓', ' 10% ↓', '  0% ↓',
        ' 62% ?', '  8% ?', ' --% ?', 'n/a')]
    + [f'CPU   7%|RAM  38%|{BAT}|DATE 01.01.2027|TIME {t}' for t in
       ('00:00:00', '03:15:30', '06:30:45', '09:45:07', '12:00:59', '21:07:33', '23:59:59')]
    + [f'CPU   7%|{BAT}|UP {t}|{CLOCK}' for t in ('0h 00m', '3h 05m', '2d 03h', '--')]
    + [f'DND|CPU   7%|RAM  38%|{BAT}|{CLOCK}', f'CPU --%|RAM n/a%|BAT n/a|DATE n/a|TIME --:--:--',
       f'RAM  38%|{BAT}|{CLOCK}', f'CPU   7%|{CLOCK}', 'CPU 101%|RAM 12.5%|BAT [x]  200% ↓|' + CLOCK])

HIDDEN_PARENT = """
import ctypes, sys, time
x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p
d = ctypes.c_void_p(x.XOpenDisplay(None)); r = x.XDefaultRootWindow(d)
w = x.XCreateSimpleWindow(d, r, 0, 0, %d, %d, 0, 0, 0); x.XSync(d, 0)
print(w, flush=True); time.sleep(100000)
""" % (W, H)


class Desk:
    def __init__(self, name, binary, number, work, prepare=()):
        self.name, self.display, self.procs = name, f':{number}', []
        self.home = os.path.join(work, name)
        bindir = os.path.join(self.home, 'bin')
        for d in (bindir, os.path.join(self.home, 'run')):
            os.makedirs(d, mode=0o700)
        self.log = os.path.join(self.home, 'started')
        open(self.log, 'w').close()
        for prog in ('urxvt', 'dmenu_run', 'flameshot', 'xset'):
            path = os.path.join(bindir, prog)
            with open(path, 'w') as f:
                f.write(f'#!/bin/sh\necho "{prog} $*" >> {self.log}\n')
            os.chmod(path, 0o755)
        parent = self.run([sys.executable, '-I', '-c', HIDDEN_PARENT], env=os.environ, stdout=subprocess.PIPE, text=True)
        window = parent.stdout.readline().strip()
        self.env = {'DISPLAY': self.display, 'HOME': self.home, 'PATH': f'{bindir}:/usr/bin:/bin', 'LANG': 'C.UTF-8',
                    'XDG_RUNTIME_DIR': os.path.join(self.home, 'run'), 'PULSE_SERVER': 'none',
                    'DBUS_SESSION_BUS_ADDRESS': 'disabled:', 'DBUS_SYSTEM_BUS_ADDRESS': 'unix:path=/nonexistent'}
        self.run(['Xephyr', self.display, '-parent', window, '-screen', f'{W}x{H}', '-dpi', '96', '-ac', '-noreset',
                  '-nolisten', 'tcp', '-br'], env=os.environ, stderr=subprocess.DEVNULL)
        while subprocess.run(['xdpyinfo'], env=self.env, capture_output=True).returncode:
            time.sleep(0.1)
        for cmd in prepare:
            self.do(*cmd)
        self.errors = open(os.path.join(self.home, 'dwm.log'), 'w+')
        self.dwm = self.run([binary], stderr=self.errors)
        while b'window id' not in subprocess.run(['xprop', '-root', '_NET_SUPPORTING_WM_CHECK'], env=self.env, capture_output=True).stdout:
            time.sleep(0.1)
        time.sleep(0.3)

    def run(self, cmd, env=None, **kw):
        p = subprocess.Popen(cmd, env=env or self.env, **kw)
        self.procs.append(p)
        return p

    def do(self, *cmd):
        subprocess.run(cmd, env=self.env, check=True, stdout=subprocess.DEVNULL)

    def grab(self):
        out = subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'x11grab', '-draw_mouse', '0', '-video_size', f'{W}x{H}',
                              '-i', self.display, '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                             env=self.env, stdout=subprocess.PIPE, check=True).stdout
        return Image.frombytes('RGB', (W, H), out)

    def close(self):
        for p in reversed(self.procs):
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
                p.wait()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('old'); ap.add_argument('new'); ap.add_argument('-o', '--out')
    ap.add_argument('-p', '--part', choices=('windows', 'tray', 'monitors'), default='windows')
    ap.add_argument('-d', '--display', type=int, help='first of the two display numbers')
    a = ap.parse_args()
    a.display = a.display or {'windows': 61, 'tray': 63, 'monitors': 65}[a.part]
    work = tempfile.TemporaryDirectory()
    desks, steps, differ, pool = [], 0, [], ThreadPoolExecutor(2)

    def both(what, settle=0.25):
        for d in desks:
            what(d)
        time.sleep(settle)

    def check(name):
        nonlocal steps
        steps += 1
        for attempt in range(3):        # programs may need a moment longer in one of them
            one, two = pool.map(Desk.grab, desks)
            box = ImageChops.difference(one, two).getbbox()
            if box is None:
                return
            time.sleep(0.3)
        differ.append(name)
        print(f'DIFFERENT {name}: {box}', flush=True)
        if a.out:
            os.makedirs(a.out, exist_ok=True)
            sheet = Image.new('RGB', (W, 2 * (box[3] - box[1]) + 4), (90, 90, 90))
            for k, im in enumerate((one, two)):
                sheet.paste(im.crop((0, box[1], W, box[3])), (0, k * (box[3] - box[1] + 4)))
            sheet.save(os.path.join(a.out, f'{steps:03}-{name.replace(" ", "-").replace("/", "-")}.png'))

    def key(combo, name=None):
        both(lambda d: d.do('xdotool', 'key', combo))
        check(name or combo)

    def window(title, *args):
        both(lambda d: d.run(['xterm', '-T', title, '-e', 'sleep', '1000', *args], stderr=subprocess.DEVNULL), 0.9)

    def icon(line):
        def send(d):
            d.icons.stdin.write(line + '\n'); d.icons.stdin.flush()
        both(send, 0.35)
        status(STATUS[steps % 2])       # the old build lays the tray out with the next text
        check('icon ' + line)

    def status(text):
        both(lambda d: d.do('xsetroot', '-name', text), 0.12)

    def finish():
        for d in desks:
            d.errors.seek(0)
            print(f'{d.name}: exit status {d.dwm.poll()}, messages: {d.errors.read().strip() or "none"}')
        print(f'{a.part}: {steps} screens compared, {len(differ)} different')
        return bool(differ)

    try:
        for k, (n, b) in enumerate((('old', a.old), ('new', a.new))):
            number = a.display + k
            desks.append(Desk(n, os.path.abspath(b), number, work.name, MONITORS if a.part == 'monitors' else ()))
        both(lambda d: d.do('xdotool', 'mousemove', str(W // 2 + 99), str(H // 2)), 0.6)
        status(STATUS[0]); check('empty desktop')
        key('alt+t', 'layout label')
        if a.part != 'windows':
            for d in desks:
                d.icons = d.run([sys.executable, '-I', '-c', ICONS], stdin=subprocess.PIPE, text=True, stderr=d.errors)
            window('First window'); check('window')
        if a.part == 'tray':
            for line in ('dock a 28 28 #39ff14', 'dock b 24 24 #ff8a1f', 'dock c 40 20 #6baaee', 'dock first 58 28 #e2e4e8 pin',
                         'dock d 16 16 #ff4050', 'size c 60 30', 'size a 22 22', 'move d 5 9', 'unmap a', 'destroy c',
                         'dock e 20 20 #bce2f8', 'destroy a'):
                icon(line)
            for k in ('alt+b', 'alt+b', 'alt+m', 'alt+2', 'alt+1', 'alt+t'):
                key(k)
            for on in (1, 0):
                both(lambda d: d.do(sys.executable, '-I', '-c', FULLSCREEN, str(on)), 0.5)
                check('full screen ' + ('on' if on else 'off'))
            both(lambda d: d.do('xdotool', 'mousemove', str(W - 140 - 60), str(H - 10), 'click', '2'), 0.3)
            for line in ('destroy first', 'dock first 58 28 #e2e4e8 pin', 'destroy b', 'destroy d', 'dock f 28 28 #39ff14',
                         # before 2026-12-17 dwm never hid an icon and counted one twice that docked again
                         'hide e', 'show e', 'dock f', 'dock first 58 28 #e2e4e8 pin', 'destroy f'):
                icon(line)
        if a.part == 'monitors':
            for k in ('alt+period', 'alt+t', 'alt+comma'):
                key(k)
            icon('dock a 28 28 #39ff14'); icon('dock first 58 28 #e2e4e8 pin')
            for k in ('alt+period', 'alt+comma', 'alt+shift+period', 'alt+period', 'alt+m', 'alt+b', 'alt+comma', 'alt+period', 'alt+b',
                      'alt+shift+comma', 'alt+2'):
                key(k)
            for x in (100, 1500, 100):
                both(lambda d: d.do('xdotool', 'mousemove', str(x), '300'), 0.3); status(STATUS[steps % 2])
                check(f'pointer at {x}')
            for name, change in (('second monitor gone', [['--delmonitor', 'right'], ['--delmonitor', 'left']]),
                                 ('one smaller monitor', [['--setmonitor', 'small', '1280/338x1024/270+0+0', 'default']]),
                                 ('full size again', [['--delmonitor', 'small']])):
                for c in change:
                    both(lambda d: d.do('xrandr', *c), 0)
                both(lambda d: d.do(sys.executable, '-I', '-c', SCREENCHANGE), 0.8)
                status(STATUS[steps % 2]); check(name)
        if a.part != 'windows':
            both(lambda d: d.do('xdotool', 'key', 'alt+shift+q'), 0.8)
            for d in desks:
                d.icons.stdin.write('report\n'); d.icons.stdin.close(); d.icons.wait(5)
            return finish()
        for s in STATUS:
            status(s); check('status ' + s)
        status(STATUS[1])
        for t in ('First window', 'Second window with a much longer title ğüşıöç', 'Third'):
            window(t); check('window ' + t)
        for k in ('alt+j', 'alt+k', 'alt+i', 'alt+d', 'alt+h', 'alt+l', 'alt+shift+Return', 'alt+m', 'alt+j', 'alt+f', 'alt+t',
                  'alt+space', 'alt+space', 'alt+shift+space', 'alt+b', 'alt+b', 'alt+shift+space'):
            key(k)
        for n in '23456':
            key('alt+' + n)
            if n in '24':
                window('On tag ' + n); check('window on tag ' + n)
        for k in ('alt+1', 'alt+ctrl+2', 'alt+ctrl+2', 'alt+shift+3', 'alt+3', 'alt+ctrl+shift+5', 'alt+5', 'alt+Tab', 'alt+0',
                  'alt+1', 'alt+shift+0', 'alt+4', 'alt+1', 'alt+comma', 'alt+period'):
            key(k)
        # urgent window on another tag
        both(lambda d: d.do('sh', '-c', 'w=$(xdotool search --name "On tag 4"); xdotool set_window --urgency 1 $w'), 0.4)
        check('urgent')
        key('alt+4'); key('alt+1')
        # mouse: tags, layout label, title, moving and resizing a window
        for x, b, name in ((45, 1, 'click tag 2'), (12, 1, 'click tag 1'), (70, 3, 'right click tag 3'), (70, 3, 'right click tag 3 again'),
                           (190, 1, 'click layout'), (190, 1, 'click layout again'), (190, 3, 'right click layout'),
                           (190, 1, 'click layout back'), (700, 2, 'middle click title'), (1700, 2, 'middle click status')):
            both(lambda d: d.do('xdotool', 'mousemove', str(x), str(H - 10), 'click', str(b)), 0.35)
            check(name)
        for b, name in ((1, 'move window'), (3, 'resize window')):
            both(lambda d: d.do('xdotool', 'mousemove', '400', '400', 'keydown', 'alt', 'mousedown', str(b), 'mousemove', '600', '500',
                                'sleep', '0.1', 'mousemove', '640', '540', 'sleep', '0.1', 'mouseup', str(b), 'keyup', 'alt'), 0.5)
            check(name)
        both(lambda d: d.do('xdotool', 'mousemove', '640', '540', 'keydown', 'alt', 'click', '2', 'keyup', 'alt'), 0.4)
        check('middle click window')
        # full screen through the EWMH message, as programs do it
        for on in (1, 0):
            both(lambda d: d.do(sys.executable, '-I', '-c', FULLSCREEN, str(on)), 0.5)
            check('full screen ' + ('on' if on else 'off'))
        both(lambda d: d.do('xdotool', 'key', 'alt+Return', 'key', 'alt+p', 'key', 'Print', 'key', 'alt+ctrl+l'), 0.8)
        logs = [sorted(open(d.log)) for d in desks]
        print('started programs:', 'same' if logs[0] == logs[1] else 'DIFFERENT', [l.strip() for l in logs[1]])
        for _ in range(3):
            key('alt+q', 'close window')
        both(lambda d: d.do('xdotool', 'key', 'alt+shift+q'), 1.0)
        return finish()
    finally:
        for d in desks:
            d.close()
        work.cleanup()


MONITORS = (('xrandr', '--setmonitor', 'left', '960/254x1200/318+0+0', 'default'),
            ('xrandr', '--setmonitor', 'right', '960/254x1200/318+960+0', 'none'))

# Tray icons that do what they are told on stdin: plain coloured windows, as the system
# tray protocol wants them. "report" says what became of them after dwm has ended.
ICONS = r"""
import ctypes, sys
x = ctypes.CDLL('libX11.so.6'); V, U, I = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
x.XOpenDisplay.restype = V; x.XInternAtom.restype = U; x.XGetSelectionOwner.restype = U; x.XCreateSimpleWindow.restype = U
class E(ctypes.Structure):
    _fields_ = [('type', I), ('serial', U), ('send', I), ('dpy', V), ('win', U), ('msg', U), ('fmt', I), ('l', ctypes.c_long * 5), ('pad', ctypes.c_long * 12)]
d = V(x.XOpenDisplay(None)); root = U(x.XDefaultRootWindow(d)); atom = lambda n: x.XInternAtom(d, n, 0)
win, embedded, gone = {}, [], []
def error(dpy, ev):
    gone.append(1); return 0
handler = ctypes.CFUNCTYPE(I, V, V)(error); x.XSetErrorHandler(handler)
def info(w, shown):
    x.XChangeProperty(d, U(w), U(atom(b'_XEMBED_INFO')), U(atom(b'_XEMBED_INFO')), 32, 0, (ctypes.c_long * 2)(0, shown), 2)
def events():
    x.XSync(d, 0); ev = E()
    while x.XPending(d):
        x.XNextEvent(d, ctypes.byref(ev))
        if ev.type == 33 and ev.msg == atom(b'_XEMBED'):
            embedded.append((ev.l[1], ev.l[3]))
for line in sys.stdin:
    cmd, name, *a = (line + ' -').split()
    if cmd == 'dock':
        if name not in win:
            win[name] = x.XCreateSimpleWindow(d, root, 0, 0, int(a[0]), int(a[1]), 0, U(0), U(int(a[2][1:], 16)))
            x.XSelectInput(d, U(win[name]), ctypes.c_long(0x20000)); info(win[name], 1)
            x.XMapWindow(d, U(x.XCreateSimpleWindow(d, U(win[name]), 3, 3, 400, 400, 0, U(0), U(int(a[2][1:], 16)))))
        owner = x.XGetSelectionOwner(d, U(atom(b'_NET_SYSTEM_TRAY_S0')))
        e = E(type=33, win=owner, msg=atom(b'_NET_SYSTEM_TRAY_OPCODE'), fmt=32)
        e.l[1] = 0; e.l[2] = win[name]; e.l[3] = 0x51534231 if 'pin' in a else 0
        x.XSendEvent(d, U(owner), 0, ctypes.c_long(0), ctypes.byref(e))
    elif cmd in ('hide', 'show'): info(win[name], int(cmd == 'show'))
    elif cmd == 'size': x.XResizeWindow(d, U(win[name]), int(a[0]), int(a[1]))
    elif cmd == 'move': x.XMoveWindow(d, U(win[name]), int(a[0]), int(a[1]))
    elif cmd == 'unmap': x.XUnmapWindow(d, U(win[name]))
    elif cmd == 'destroy': x.XDestroyWindow(d, U(win.pop(name)))
    elif cmd == 'report':
        events(); gone.clear(); n = len(win)
        for w in win.values():
            x.XMoveWindow(d, U(w), 0, 0); x.XSync(d, 0)
        print(f'icons: {n - len(gone)} of {n} windows alive after dwm ended; embedded messages {sorted(set(m for m, _ in embedded))}', file=sys.stderr)
    events()
"""

# Xephyr cannot change its size, but dwm asks for the monitors whenever it hears this.
SCREENCHANGE = r"""
import ctypes
class E(ctypes.Structure):
    _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong), ('send', ctypes.c_int), ('dpy', ctypes.c_void_p), ('event', ctypes.c_ulong),
                ('win', ctypes.c_ulong), ('x', ctypes.c_int), ('y', ctypes.c_int), ('w', ctypes.c_int), ('h', ctypes.c_int), ('pad', ctypes.c_long * 16)]
x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p; d = ctypes.c_void_p(x.XOpenDisplay(None))
r = x.XDefaultRootWindow(d); e = E(type=22, event=r, win=r, w=x.XDisplayWidth(d, 0), h=x.XDisplayHeight(d, 0))
x.XSendEvent(d, ctypes.c_ulong(r), 0, ctypes.c_long(0x20000), ctypes.byref(e)); x.XSync(d, 0)
"""

FULLSCREEN = r"""
import ctypes, subprocess, sys
w = int(subprocess.run(['xdotool', 'getactivewindow'], capture_output=True, text=True, check=True).stdout)
x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p; x.XInternAtom.restype = ctypes.c_ulong
d = ctypes.c_void_p(x.XOpenDisplay(None))
class E(ctypes.Structure):
    _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong), ('send', ctypes.c_int), ('dpy', ctypes.c_void_p),
                ('win', ctypes.c_ulong), ('msg', ctypes.c_ulong), ('fmt', ctypes.c_int), ('l', ctypes.c_long * 5), ('pad', ctypes.c_long * 12)]
e = E(type=33, win=w, msg=x.XInternAtom(d, b'_NET_WM_STATE', 0), fmt=32)
e.l[0] = int(sys.argv[1]); e.l[1] = x.XInternAtom(d, b'_NET_WM_STATE_FULLSCREEN', 0)
x.XSendEvent(d, ctypes.c_ulong(x.XDefaultRootWindow(d)), 0, ctypes.c_long(0x180000), ctypes.byref(e)); x.XSync(d, 0)
"""

if __name__ == '__main__':
    sys.exit(main())
