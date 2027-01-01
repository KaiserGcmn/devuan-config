#!/usr/bin/python3 -I
"""Lock two builds of xsecurelock-power in hidden Xephyr displays, do the same things
in both and print what happened.

  test.py OLD NEW [-d NUMBER] [-c CASE]...     NUMBER: first of the four displays (120)

Nothing here can restart or shut down the computer or ask PAM: every locker gets
XSECURELOCK_POWER_TEST=1 (the action is only logged), no system bus, and a stand-in for
authproto_pam that accepts the password "right". The real session is not touched: each
display is a Xephyr window whose parent is never shown.
"""
import argparse, ctypes, importlib.machinery, os, signal, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
W, H = 1280, 800
BW, BH, GAP, LOW_GAP, LEFT, BOTTOM = 144, 32, 128, 4, 72, 45      # the buttons, see 3-column.patch and 4-button-icons.patch
UI, SHOWN = '_SKYNET_POWER_UI', '_SKYNET_POWER_UI_SHOWN'
CARDINAL, ATOM, STRING = 6, 4, 31

AUTHPROTO = """#!/usr/bin/python3 -I
# asks for a password and accepts "right"; writes down what the panel sent
import os, sys, time
def send(kind, text):
    os.write(1, b'%%c %%d\\n%%s\\n' %% (kind, len(text), text))
send(b'P', b'Password:')
head = sys.stdin.buffer.readline()
if not head:            # the panel is gone
    sys.exit(1)
text = sys.stdin.buffer.read(int(head.split()[1]))
with open(%r, 'a') as f:
    f.write((head[:1] + b':' + text).decode() + '\\n')
if head[:1] == b'p' and text == b'right':
    sys.exit(0)
time.sleep(float(os.environ.get('WRONG_WAIT', 0)))      # the real one says nothing, PAM only waits
sys.exit(1)
"""

HIDDEN_PARENT = """
import ctypes, time
ctypes.CDLL(None).prctl(1, 15)        # it ends with the test, also when that is killed
x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p
d = ctypes.c_void_p(x.XOpenDisplay(None)); r = x.XDefaultRootWindow(d)
w = x.XCreateSimpleWindow(d, r, 0, 0, %d, %d, 0, 0, 0); x.XSync(d, 0)
print(w, flush=True); time.sleep(100000)
"""

X = ctypes.CDLL('libX11.so.6')
P, UL, I = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int
for name, result, *args in (
        ('XOpenDisplay', P, ctypes.c_char_p), ('XDefaultRootWindow', UL, P), ('XSync', I, P, I),
        ('XInternAtom', UL, P, ctypes.c_char_p, I), ('XDeleteProperty', I, P, UL, UL),
        ('XChangeProperty', I, P, UL, UL, UL, I, I, P, I), ('XSendEvent', I, P, UL, I, ctypes.c_long, P),
        ('XGrabKeyboard', I, P, UL, I, I, I, UL), ('XUngrabKeyboard', I, P, UL),
        ('XGrabPointer', I, P, UL, I, ctypes.c_uint, I, I, UL, UL, UL), ('XUngrabPointer', I, P, UL),
        ('XKeysymToKeycode', ctypes.c_ubyte, P, UL)):
    getattr(X, name).restype, getattr(X, name).argtypes = result, args
X.XInitThreads()
ERRORS = ctypes.CFUNCTYPE(I, P, P)(lambda d, e: 0)
X.XSetErrorHandler(ERRORS)


class XEvent(ctypes.Structure):     # a key or button event
    _fields_ = [('type', I), ('serial', UL), ('send_event', I), ('display', P), ('window', UL), ('root', UL),
                ('subwindow', UL), ('time', UL), ('x', I), ('y', I), ('x_root', I), ('y_root', I),
                ('state', ctypes.c_uint), ('detail', ctypes.c_uint), ('same_screen', I), ('pad', ctypes.c_long * 12)]


def wait(what, seconds=6.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = what()
        if value:
            return value
        time.sleep(0.03)
    return what()


class Desk:
    """One hidden display."""

    def __init__(self, number, work, size=(W, H)):
        self.display, self.procs, self.w, self.h = f':{number}', [], *size
        assert number >= 100
        self.home = tempfile.mkdtemp(dir=work)
        bindir = os.path.join(self.home, 'bin')
        os.mkdir(bindir)
        self.path, self.answers = f'{bindir}:/usr/bin:/bin', os.path.join(self.home, 'answers')
        for prog in ('loginctl', 'shutdown', 'reboot', 'poweroff', 'halt', 'sudo', 'pkexec', 'systemctl'):
            self.script(os.path.join(bindir, prog), f'#!/bin/sh\necho "{prog} $*" >> {self.home}/started\n')
        self.authproto = os.path.join(self.home, 'authproto_stand_in')
        self.script(self.authproto, AUTHPROTO % self.answers)
        self.still = os.path.join(self.home, 'saver_still')     # draws nothing, sets no property
        self.script(self.still, '#!/bin/sh\nexec sleep 100000\n')
        parent = subprocess.Popen([sys.executable, '-I', '-c', HIDDEN_PARENT % size], stdout=subprocess.PIPE, text=True)
        self.procs.append(parent)
        self.procs.append(subprocess.Popen(
            ['Xephyr', self.display, '-parent', parent.stdout.readline().strip(), '-screen', f'{self.w}x{self.h}',
             '-dpi', '96', '-ac', '-noreset', '-nolisten', 'tcp', '-br'], stderr=subprocess.DEVNULL))
        self.x = wait(lambda: X.XOpenDisplay(self.display.encode()))
        assert self.x, 'Xephyr did not start'
        self.root = X.XDefaultRootWindow(self.x)

    @staticmethod
    def script(path, text):
        with open(path, 'w') as f:
            f.write(text)
        os.chmod(path, 0o755)

    def close(self):
        for p in reversed(self.procs):
            p.terminate()
            p.wait()
        self.sweep()

    def sweep(self):
        """Ends what a killed lock leaves behind (pgrp_placeholder), known by the home folder of this display."""
        mine = f'HOME={self.home}'.encode()
        for pid in filter(str.isdigit, os.listdir('/proc')):
            try:
                with open(f'/proc/{pid}/environ', 'rb') as f:
                    if mine in f.read().split(b'\0'):
                        os.kill(int(pid), signal.SIGKILL)
            except OSError:         # of somebody else, or gone already
                pass

    def do(self, *args):
        env = {'DISPLAY': self.display, 'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}
        return subprocess.run(args, env=env, capture_output=True, text=True).stdout

    def prop(self, name):
        text = self.do('xprop', '-root', '-notype', name)
        return [int(v) for v in text.split('=')[1].split(',')] if '=' in text else None

    def set_prop(self, name, values, kind=CARDINAL, bits=32):
        atom = X.XInternAtom(self.x, name.encode(), 0)
        if values is None:
            X.XDeleteProperty(self.x, self.root, atom)
        else:
            unit = {8: ctypes.c_ubyte, 16: ctypes.c_ushort, 32: ctypes.c_ulong}[bits]
            X.XChangeProperty(self.x, self.root, atom, kind, bits, 0, (unit * len(values))(*values), len(values))
        X.XSync(self.x, 0)

    def grabbed(self):
        """Whether another program holds the keyboard and the pointer."""
        k = X.XGrabKeyboard(self.x, self.root, 0, 1, 1, 0)
        p = X.XGrabPointer(self.x, self.root, 0, 4, 1, 1, 0, 0, 0)
        if k == 0:
            X.XUngrabKeyboard(self.x, 0)
        if p == 0:
            X.XUngrabPointer(self.x, 0)
        X.XSync(self.x, 0)
        return k == 1 and p == 1

    def send(self, kind, detail, window, x=0, y=0, mask=0):
        """XSendEvent: 2, 3 key; 4, 5 button. Mask 0 goes to the program that made the window."""
        ev = XEvent(type=kind, window=window, root=self.root, x=x, y=y, x_root=x, y_root=y, detail=detail, same_screen=1)
        X.XSendEvent(self.x, window, 0, mask, ctypes.byref(ev))
        X.XSync(self.x, 0)


class Lock:
    def __init__(self, desk, binary, **extra):
        self.desk = desk
        # the real environment, with everything replaced that could act on the computer
        env = importlib.machinery.SourceFileLoader('dwm_lock', '/usr/local/libexec/dwm-lock').load_module()
        os.environ.pop('XSS_SLEEP_LOCK_FD', None)
        env = {k: v for k, v in env.lock_command('', None)[1].items() if not k.startswith('XSECURELOCK_KEY_')}
        if os.environ.get('LOCK_PANEL'):        # another build of the password panel
            env['XSECURELOCK_AUTH'] = os.environ['LOCK_PANEL']
        if os.environ.get('LOCK_SAVER'):        # and of the screen
            env['XSECURELOCK_SAVER'] = os.environ['LOCK_SAVER']
        env.update(extra)
        env.update(DISPLAY=desk.display, HOME=desk.home, XDG_RUNTIME_DIR=desk.home, PATH=desk.path, XAUTHORITY='/nonexistent',
                   DBUS_SESSION_BUS_ADDRESS='disabled:', DBUS_SYSTEM_BUS_ADDRESS='unix:path=/nonexistent',
                   XSECURELOCK_POWER_TEST='1', XSECURELOCK_AUTHPROTO=desk.authproto,
                   XSECURELOCK_PAM_SERVICE='no-such-service')
        assert os.access(desk.authproto, os.X_OK) and b'XSECURELOCK_POWER_TEST' in open(binary, 'rb').read()
        open(desk.answers, 'w').close()
        self.log = os.path.join(desk.home, 'log')
        with open(self.log, 'w') as f:
            self.proc = subprocess.Popen([binary], env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=f)
        wait(lambda: self.child('saver') and desk.grabbed() and desk.prop(UI))
        if 'XSECURELOCK_SAVER' not in extra:
            wait(lambda: desk.prop(SHOWN) == [1])
        time.sleep(0.4)

    def tree(self, top=None):
        """The processes under the locker: {pid: (parent, name)}"""
        found = {}
        for pid in filter(str.isdigit, os.listdir('/proc')):
            try:
                with open(f'/proc/{pid}/stat') as f:
                    text = f.read()
            except OSError:
                continue
            rest = text[text.rindex(')') + 2:].split()
            if rest[0] != 'Z':
                found[int(pid)] = (int(rest[1]), text[text.index('(') + 1:text.rindex(')')])
        keep, new = {}, {top or self.proc.pid}
        while new:
            new = {p for p, (parent, _) in found.items() if parent in new}
            keep.update((p, found[p]) for p in new)
        return keep

    def child(self, start):
        return next((p for p, (parent, name) in self.tree().items()
                     if parent == self.proc.pid and name.startswith(start)), None)

    def below(self, start, name):
        top = self.child(start)
        return next((p for p, (_, n) in self.tree(top).items() if n.startswith(name)), None) if top else None

    def window(self, start):
        """The locker's window that this child got."""
        with open(f'/proc/{self.child(start)}/environ', 'rb') as f:
            env = dict(v.split(b'=', 1) for v in f.read().split(b'\0') if b'=' in v)
        return int(env[b'XSCREENSAVER_WINDOW'])

    def windows(self):
        """{name: id} of the locker's own windows."""
        text = self.desk.do('xwininfo', '-tree', '-id', str(self.window('saver')))
        background = next(l.split()[3] for l in text.splitlines() if 'Parent window id' in l)
        text = self.desk.do('xwininfo', '-children', '-id', background)
        found = {'background': int(background, 16)}
        for line in text.splitlines():
            for name in ('saver', 'auth', 'xsecurelock-power-button'):
                if f'"{name}"' in line and line.split()[0].startswith('0x'):
                    found.setdefault(name, int(line.split()[0], 16))
        return found

    def panel(self):
        """Whether the password panel is on the screen and asks."""
        pid = self.child('auth')
        return bool(pid and self.below('auth', 'authproto') and
                    'IsViewable' in self.desk.do('xwininfo', '-id', str(self.window('auth'))))

    def open_panel(self):
        self.desk.do('xdotool', 'key', 'a')
        up = wait(self.panel)
        time.sleep(0.4)
        return up

    def locked(self):
        time.sleep(0.4)
        return self.proc.poll() is None and self.desk.grabbed()

    def actions(self):
        """What was asked for since the last call."""
        time.sleep(0.35)
        with open(self.log) as f:
            f.seek(getattr(self, 'read', 0))
            text = f.read()
            self.read = f.tell()
        return [w for l in text.splitlines() if 'POWER_BUTTON_TEST' in l for w in ('reboot', 'poweroff') if w in l]

    def received(self):
        with open(self.desk.answers) as f:
            return f.read().split()

    def enter(self, text):
        for c in text:
            self.desk.do('xdotool', 'key', c)
        n = len(self.received())
        self.desk.do('xdotool', 'key', 'Return')
        wait(lambda: len(self.received()) > n)

    def exit_code(self):
        try:
            return self.proc.wait(5)
        except subprocess.TimeoutExpired:
            return None

    def close(self):
        if self.proc.poll() is None:
            for pid in self.tree():
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
            self.proc.terminate()
            self.proc.wait()
        for name in (UI, SHOWN):
            self.desk.set_prop(name, None)


CASES = {}


def case(expected, **extra):
    def add(f):
        CASES[f.__name__.replace('_', ' ')] = (f, expected, extra)
        return f
    return add


def boxes(d):
    ui = d.prop(UI) or [0, LEFT, d.h - BH - BOTTOM, BW, BH, GAP]       # an OLD build may have them elsewhere
    return (ui[1], ui[2]), (ui[1] + BW + ui[5], ui[2])


def click(d, x, y, button='1'):
    d.do('xdotool', 'mousemove', str(x), str(y), 'click', button)


@case({'locked': True, 'panel': False, 'buttons': [2, LEFT, H - BH - BOTTOM, BW, BH, GAP, 1, 0, 0, 0, 0],
       'shown': [1], 'windows': ['auth', 'background', 'saver', 'xsecurelock-power-button']})
def start(d, k):
    return {'locked': k.locked(), 'panel': bool(k.child('auth')), 'buttons': d.prop(UI), 'shown': d.prop(SHOWN),
            'windows': sorted(k.windows())}


@case({'panel': True, 'after wrong': True, 'locked after wrong': True, 'exit': 0, 'received': ['p:wrong', 'p:right'],
       'grabs': False, 'buttons withdrawn': True})
def wrong_then_right_password(d, k):
    up = k.open_panel()                         # this key must not become part of the password
    k.enter('wrong')
    locked = k.locked()
    locked_again = k.locked()
    k.enter('right')                            # the panel is still there and asks again
    return {'panel': up, 'after wrong': locked, 'locked after wrong': locked_again, 'exit': k.exit_code(),
            'received': k.received(), 'grabs': d.grabbed(), 'buttons withdrawn': not d.prop(UI) and d.prop(SHOWN) != [1]}


@case({'same panel': True, 'locked': True, 'received': ['p:wrong', 'p:wrong', 'p:wrong', 'p:right'], 'exit': 0}, WRONG_WAIT='0.6')
def typing_after_a_wrong_password(d, k):
    k.open_panel()
    pid = k.child('auth')
    for i in range(3):
        k.enter('wrong')
        d.do('xdotool', 'type', 'xx')           # while it is checked: not part of the next password
        time.sleep(0.75)                        # it says "Wrong password" since 0.1 s
        if i < 2:
            continue
        same, locked = k.child('auth') == pid, k.locked()
        k.enter('right')
    return {'same panel': same, 'locked': locked, 'received': k.received(), 'exit': k.exit_code()}


@case({'panel': True, 'hover': [1, 2, 0], 'locked': True})
def pointer_opens_the_panel_and_hovers(d, k):
    a, b = boxes(d)
    hover = []
    for i, (x, y) in enumerate((a, b, (300, 300))):
        d.do('xdotool', 'mousemove', str(x + 5), str(y + 5))
        if i == 0:
            up = wait(k.panel)
            time.sleep(0.4)
            d.do('xdotool', 'mousemove', str(x + 6), str(y + 6))
        time.sleep(0.25)
        hover.append(d.prop(UI)[10])
    return {'panel': up, 'hover': hover, 'locked': k.locked()}


@case({'restart, corners': ['reboot'] * 4, 'shut down, corners': ['poweroff'] * 4, 'just outside': [],
       'middle and right button': [], 'pressed on one, released on the other': [], 'pressed, released outside': [],
       'idle again': [0, 0, 0], 'locked': True})
def clicks(d, k):
    k.open_panel()
    out, (a, b) = {}, boxes(d)
    inside = [(0, 0), (BW - 1, 0), (0, BH - 1), (BW - 1, BH - 1)]
    for name, (x, y) in (('restart, corners', a), ('shut down, corners', b)):
        k.actions()
        for i, j in inside:
            click(d, x + i, y + j)
        out[name] = k.actions()
    for x, y in ((a[0] - 1, a[1]), (a[0], a[1] - 1), (a[0], a[1] + BH), (a[0] + BW, a[1]), (b[0] - 1, b[1]),
                 (b[0] + BW, b[1]), (b[0], b[1] + BH)):
        click(d, x, y)
    out['just outside'] = k.actions()
    for button in '23':
        click(d, a[0] + 9, a[1] + 9, button)
    out['middle and right button'] = k.actions()
    for name, (x, y) in (('pressed on one, released on the other', b), ('pressed, released outside', (200, 200))):
        d.do('xdotool', 'mousemove', str(a[0] + 9), str(a[1] + 9), 'mousedown', '1',
             'mousemove', str(x + 9), str(y + 9), 'mouseup', '1')
        out[name] = k.actions()
    out['idle again'] = d.prop(UI)[7:10]
    out['locked'] = k.locked()
    return out


@case({'first click': [], 'panel': True, 'second click': ['reboot'], 'locked': True})
def click_before_the_panel_is_up(d, k):
    d.do('xdotool', 'click', '1')               # the pointer is on the button already, see run()
    first, up = k.actions(), wait(k.panel)
    time.sleep(0.4)
    d.do('xdotool', 'click', '1')
    return {'first click': first, 'panel': up, 'second click': k.actions(), 'locked': k.locked()}


@case({'missing': [], '0': [], '2': [], '8 bits': [], '16 bits': [], 'type ATOM': [], 'type STRING': [], 'empty': [],
       '1': ['reboot'], '1, 0': ['reboot'], 'locked': True}, XSECURELOCK_SAVER='still')
def click_while_SHOWN_is_not_1(d, k):
    k.open_panel()
    out, (a, _) = {}, boxes(d)
    for name, value in (('missing', (None,)), ('0', ([0],)), ('2', ([2],)), ('8 bits', ([1], CARDINAL, 8)),
                        ('16 bits', ([1], CARDINAL, 16)), ('type ATOM', ([1], ATOM)), ('type STRING', ([1], STRING, 8)),
                        ('empty', ([],)), ('1', ([1],)), ('1, 0', ([1, 0],))):      # only the first value is read
        d.set_prop(SHOWN, None)
        d.set_prop(SHOWN, *value)
        click(d, a[0] + 9, a[1] + 9)
        out[name] = k.actions()
    out['locked'] = k.locked()
    return out


@case({'button events': [], 'key events': [], 'a real click': ['reboot'], 'locked': True})
def events_from_XSendEvent(d, k):
    k.open_panel()
    out, (a, _), windows = {}, boxes(d), list(k.windows().values())
    for w in windows + [d.root]:
        for mask in (0, 1 << 17):               # to the maker of the window; to who listens on the root window
            for kind in (4, 5):
                d.send(kind, 1, w, a[0] + 9, a[1] + 9, mask)
    out['button events'] = k.actions()
    for w in windows + [d.root]:
        for mask in (0, 1 << 17):
            for sym in (0xffc8, 0xffc9):        # F11, F12
                for kind in (2, 3):
                    d.send(kind, X.XKeysymToKeycode(d.x, sym), w, mask=mask)
    out['key events'] = k.actions()
    click(d, a[0] + 9, a[1] + 9)
    out['a real click'] = k.actions()
    out['locked'] = k.locked()
    return out


@case({'saver, F11': ['reboot'], 'saver, F12': ['poweroff'], 'panel stays closed': True, 'panel, F11': ['reboot'],
       'panel, F12': ['poweroff'], 'locked': True, 'received': ['p:right'], 'exit': 0})
def F11_and_F12(d, k):
    out = {}
    for key in ('F11', 'F12'):
        d.do('xdotool', 'key', key)
        out['saver, ' + key] = k.actions()
    out['panel stays closed'] = not k.child('auth')
    k.open_panel()
    d.do('xdotool', 'key', 'r', 'i')
    for key in ('F11', 'F12'):
        d.do('xdotool', 'key', key)
        out['panel, ' + key] = k.actions()
    out['locked'] = k.locked()
    k.enter('ght')                              # the password typed so far is still there
    out.update(received=k.received(), exit=k.exit_code())
    return out


@case({'panel, KILL': True, 'panel, TERM': True, 'panel, SEGV': True, 'authproto, KILL': True, 'authproto, TERM': True,
       'received': ['p:right'], 'exit': 0})
def killing_the_auth_child(d, k):
    out = {}
    for who, sig in (('panel', 'KILL'), ('panel', 'TERM'), ('panel', 'SEGV'), ('authproto', 'KILL'), ('authproto', 'TERM')):
        k.open_panel()
        pid = k.child('auth')
        os.kill(pid if who == 'panel' else k.below('auth', 'authproto'), getattr(signal, 'SIG' + sig))
        locked = k.locked()
        if who == 'authproto':                  # the panel notices when it sends the password
            d.do('xdotool', 'key', 'Return')
        out[f'{who}, {sig}'] = locked and wait(lambda: k.child('auth') != pid) and k.locked()
    k.open_panel()
    k.enter('right')
    out.update(received=k.received(), exit=k.exit_code())
    return out


@case({'saver_multiplex, KILL': True, 'saver_multiplex, TERM': True, 'saver-lock-plain, KILL': True, 'started again': True,
       'buttons shown again': [1], 'exit': 0})
def killing_the_saver_child(d, k):
    out, again = {}, True
    for who, sig in (('saver_multiplex', 'KILL'), ('saver_multiplex', 'TERM'), ('saver-lock-plain', 'KILL')):
        top = who == 'saver_multiplex'
        pid = k.child('saver') if top else k.below('saver', who[:15])
        os.kill(pid, getattr(signal, 'SIG' + sig))
        again &= bool(wait(lambda: (k.child('saver') if top else k.below('saver', who[:15])) not in (pid, None)))
        out[f'{who}, {sig}'] = k.locked()
    time.sleep(0.6)
    out.update({'started again': again, 'buttons shown again': d.prop(SHOWN)})
    k.open_panel()
    k.enter('right')
    out['exit'] = k.exit_code()
    return out


@case({'dark while the panel is up': True, 'F11': [], 'click': [], 'after waking, click': ['reboot'], 'locked': True,
       'received': ['p:right'], 'exit': 0}, XSECURELOCK_BLANK_TIMEOUT='2', XSECURELOCK_FPRINT_TIMEOUT='0')
def dark_screen(d, k):
    def dark():                                 # the locker ends the saver while the screen is dark
        return wait(lambda: not k.child('saver'), 8)
    a, _ = boxes(d)
    k.open_panel()
    d.do('xdotool', 'mousemove', str(a[0] + 9), str(a[1] + 9), 'key', 'r', 'i')
    k.actions()
    out = {'dark while the panel is up': bool(dark() and k.panel())}
    d.do('xdotool', 'key', 'F11')
    out['F11'] = k.actions()
    wait(lambda: d.prop(SHOWN) == [1]), dark()
    d.do('xdotool', 'click', '1')
    out['click'] = k.actions()
    wait(lambda: k.child('saver') and d.prop(SHOWN) == [1])
    d.do('xdotool', 'click', '1')
    out['after waking, click'] = k.actions()
    out['locked'] = k.locked()
    dark()
    d.do('xdotool', 'key', 'x')                 # only wakes the screen; must not land in the password
    time.sleep(0.3)
    k.enter('ght')
    out.update(received=k.received(), exit=k.exit_code())
    return out


@case({'panel': True, 'locked': True})
def SIGUSR2_opens_the_panel(d, k):
    k.proc.send_signal(signal.SIGUSR2)
    return {'panel': wait(k.panel), 'locked': k.locked()}


@case({'buttons': [2, LEFT, 400 - 2 * BH - LOW_GAP - BOTTOM, BW, BH, LOW_GAP, 0, 0, 0, 0, 0],
       'upper': ['reboot'], 'lower': ['poweroff'], 'locked': True})
def narrow_screen(d, k):
    out = {'buttons': d.prop(UI)}
    k.open_panel()
    _, x, y, *_ = out['buttons']
    for name, dy in (('upper', 0), ('lower', BH + LOW_GAP)):
        click(d, x + 9, y + dy + 9)
        out[name] = k.actions()
    out['locked'] = k.locked()
    return out


def run(binary, desks, name):
    f, expected, extra = CASES[name]
    d = desks[name == 'narrow screen']
    x, y = boxes(d)[0] if name == 'click before the panel is up' else (300, 300)
    d.do('xdotool', 'mousemove', str(x + 9), str(y + 9))
    k = Lock(d, binary, **{key: d.still if v == 'still' else v for key, v in extra.items()})
    try:
        got = f(d, k)
    except Exception as e:
        got = {'error': repr(e)}
    k.close()
    if os.path.exists(os.path.join(d.home, 'started')):
        got['started'] = open(os.path.join(d.home, 'started')).read()
    return got


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('old'); ap.add_argument('new')
    ap.add_argument('-d', '--display', type=int, default=120)
    ap.add_argument('-c', '--case', action='append', choices=CASES)
    a = ap.parse_args()
    bad, every = 0, []
    with tempfile.TemporaryDirectory() as work:
        try:
            pairs = []
            for i in (0, 2):
                pairs.append([])
                for n, size in enumerate(((W, H), (500, 400))):
                    every.append(Desk(a.display + i + n, work, size))
                    pairs[-1].append(every[-1])
            for name in a.case or CASES:
                with ThreadPoolExecutor(2) as pool:
                    old, new = pool.map(lambda v: run(v[0], v[1], name), zip((a.old, a.new), pairs))
                expected = CASES[name][1]
                ok = old == new == expected
                bad += not ok
                print(f'{"ok   " if ok else "BAD  "} {name}', flush=True)
                for key in {**expected, **old, **new} if not ok else ():
                    values = [v.get(key) for v in (expected, old, new)]
                    if values[0] != values[1] or values[0] != values[2]:
                        print('      %s: expected %s, old %s, new %s' % (key, *values), flush=True)
        finally:
            for d in every:
                d.close()
    print(f'{bad} of {len(a.case or CASES)} cases differ' if bad else 'all as expected, and the same in both')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
