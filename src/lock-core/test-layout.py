#!/usr/bin/python3 -I
"""The list of keyboard layouts at the login screen: the password that greetd gets. About 40 s.

  test-layout.py [LOGIN-UI [FOLDER]]     default /usr/local/libexec/greetd/login-ui; FOLDER keeps pictures

Every key, alone and with Shift, AltGr and Caps Lock, in a cage that has the layout itself and in one that
started with another and was told to change: both have to send the same. Hidden Xephyr displays 200 to 229 and
the stand-in for greetd of test-login.py; no PAM, no real login."""
import importlib.machinery
import importlib.util
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
UI = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else '/usr/local/libexec/greetd/login-ui'
KEEP = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else None
sys.argv = ['x']
RUN = '''import importlib.machinery, importlib.util, os, sys
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader('ui', %r)
ui = importlib.util.module_from_spec(importlib.util.spec_from_loader('ui', loader)); loader.exec_module(ui)
real, name = ui.LoginScreen.__init__, %r
def init(self, args):
    real(self, args)
    if name:
        ui.GLib.timeout_add(600, lambda: self.on_layout(None, name))
ui.LoginScreen.__init__ = init
sys.argv = ['login-ui', '--power-command', '/bin/true', '--command', '/bin/true']
sys.exit(ui.main())'''
SHIFT, ALTGR, CAPS = '50', '108', '66'
KEYS = [str(k) for k in (*range(10, 22), *range(24, 36), *range(38, 49), 51, 94, *range(52, 62), 65)]
ROUNDS = {'plain': [('key', *KEYS)],
          'Shift': [('keydown', SHIFT, 'key', *KEYS, 'keyup', SHIFT)],
          'AltGr': [('keydown', ALTGR, 'key', *KEYS, 'keyup', ALTGR)],
          'Caps Lock': [('key', CAPS), ('key', *KEYS), ('key', CAPS)],
          'held and mixed': [('keydown', SHIFT, 'key', '38', 'keyup', SHIFT, 'key', '38', 'keydown', ALTGR, 'key', '26', 'keyup', ALTGR, 'key', '26')]}


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


class Greetd:
    """Refuses every password and keeps it."""
    def __init__(self, path):
        self.got, self.names = [], []
        self.s = socket.socket(socket.AF_UNIX)
        self.s.bind(path)
        self.s.listen(4)
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            c, _ = self.s.accept()
            threading.Thread(target=self.talk, args=(c,), daemon=True).start()

    def talk(self, c):
        while True:
            head = c.recv(4)
            if len(head) < 4:
                return
            size, data = struct.unpack('=I', head)[0], b''
            while len(data) < size:
                data += c.recv(size - len(data))
            m, r = json.loads(data), {'type': 'success'}
            if m['type'] == 'create_session':
                self.names.append(m['username'])
                r = {'type': 'auth_message', 'auth_message_type': 'secret', 'auth_message': 'Password: '}
            elif m['type'] == 'post_auth_message_response':
                self.got.append(m['response'])
                r = {'type': 'error', 'error_type': 'auth_error', 'description': 'x'}
            b = json.dumps(r).encode()
            c.sendall(struct.pack('=I', len(b)) + b)


class Screen:
    def __init__(self, number, first, then=None):
        self.d = d = T.Desk(number, work)
        self.g = Greetd(d.home + '/g.sock')
        layout, _, variant = first.rstrip(')').partition('(')
        env = {'DISPLAY': d.display, 'PATH': '/usr/bin:/bin', 'HOME': d.home, 'XDG_RUNTIME_DIR': d.home, 'NO_AT_BRIDGE': '1',
               'GREETD_SOCK': d.home + '/g.sock', 'GDK_BACKEND': 'wayland', 'GTK_THEME': 'Adwaita:dark', 'LANG': 'en_US.UTF-8',
               'DBUS_SESSION_BUS_ADDRESS': 'disabled:', 'WLR_BACKENDS': 'x11', 'WLR_RENDERER': 'pixman',
               'XKB_DEFAULT_LAYOUT': layout, 'XKB_DEFAULT_VARIANT': variant, 'XKB_DEFAULT_MODEL': 'pc105', 'XKB_DEFAULT_OPTIONS': ''}
        # cage in a window takes over the modifiers of the X server: AltGr has to be one there too
        d.do('setxkbmap', '-model', 'pc105', '-layout', layout, '-variant', variant)
        time.sleep(0.3)
        d.procs.append(subprocess.Popen(['/usr/bin/cage', '-s', '--', '/bin/sh', '-c', 'exec "$@" 2>%s/err' % d.home, 'x',
                                         '/usr/bin/python3', '-I', '-c', RUN % (UI, then)], env=env, stderr=subprocess.DEVNULL))
        time.sleep(3)

    def password(self, steps):
        n = len(self.g.got)
        for step in steps:
            self.d.do('xdotool', *step)
        time.sleep(0.2)
        self.d.do('xdotool', 'key', 'Return')
        T.wait(lambda: len(self.g.got) > n, 3)
        time.sleep(0.25)
        return self.g.got[n:]

    def key(self, *names):
        for name in names:
            self.d.do('xdotool', 'key', name)
            time.sleep(0.12)

    def click(self, x, up):
        self.d.do('xdotool', 'mousemove', str(x), str(768 - up), 'click', '1')
        time.sleep(0.4)

    def look(self, name):
        if KEEP:
            time.sleep(0.2)
            self.d.look('%s/%s.png' % (KEEP, name))

    def errors(self):
        with open(self.d.home + '/err') as f:
            return f.read().strip()[-600:]


def typed(x):
    n, (first, then) = x
    s = Screen(200 + n, first, then)
    try:
        # neo has arrow keys, Return and so on on its letters there, which GTK looks up in the layout of cage
        return {name: s.password(steps) for name, steps in ROUNDS.items() if '(neo)' not in first + str(then) or name in ('plain', 'Shift')}, s.errors()
    finally:
        s.d.close()


def by_hand(_):
    """The list itself: F9, the arrow keys, the mouse."""
    s, out = Screen(228, 'us'), []

    def say(good, text):
        out.append('%s %s' % ('ok ' if good else 'BAD', text))
    try:
        s.look('layout-closed')
        say(s.password([('key', '31', '47')]) == ['i;'], 'nothing chosen: English US')
        s.key('F9')
        s.look('layout-open')
        s.key('Down', 'Return')                     # the system's first, if it is not the same
        s.look('layout-chosen')
        got = s.password([('key', '31', '47')])
        say(len(got) == 1 and got != ['i;'], 'F9, Down, Enter: %s' % got)
        s.key('F9', 'Down', 'Down', 'Escape')
        say(s.password([('key', '31', '47')]) == got, 'Escape leaves it')
        s.key('F9', 'Up', 'Return')                 # it opens at the chosen one
        say(s.password([('key', '31', '47')]) == ['i;'], 'back to the first one')
        s.click(*BUTTON)
        s.look('layout-mouse')
        s.key(*['Down'] * 14)
        s.look('layout-scrolled')
        s.key('Escape')
        s.d.do('xdotool', 'key', '38')
        s.click(*BUTTON)
        s.key('Down', 'Return')
        say(s.password([('key', '31')])[0][:1] == 'a', 'what is typed already stays')
        say(not s.errors(), 'no messages %s' % s.errors())
        return out
    finally:
        s.d.close()


def by_name(_):
    """The field for the name of another user, where the letters can be seen."""
    s, out = Screen(227, 'tr'), []
    try:
        s.click(*OTHER)
        s.d.do('xdotool', 'key', '47', '31')
        s.key('F9', 'Down', 'Down', 'Return')
        s.d.do('xdotool', 'key', '47', '31')
        s.look('layout-name')
        s.key('F9', 'Escape')
        s.d.do('xdotool', 'key', '34')
        time.sleep(0.2)
        s.key('Return')
        T.wait(lambda: len(s.g.names) > 1, 3)
        time.sleep(0.4)
        out.append('%s the name of another user, in two layouts: %s' % ('ok ' if s.g.names[1:] == ['şı;i['] else 'BAD', s.g.names[1:]))
        s.key('F9', 'Down', 'Down', 'Down', 'Return')
        got = s.password([('key', '10', '11')])
        out.append('%s then its password, in a third one: %s' % ('ok ' if got == ['&é'] and not s.errors() else 'BAD', got or s.errors()))
        return out
    finally:
        s.d.close()


def look(self, path):
    raw = subprocess.run(['xwd', '-silent', '-root'], env={'DISPLAY': self.display}, capture_output=True).stdout
    from PIL import Image
    h = struct.unpack('>25I', raw[:100])
    Image.frombytes('RGB', (h[4], h[5]), raw[h[0] + h[19] * 12:][:h[12] * h[5]], 'raw', 'BGRX', h[12], 1).save(path)


def lists():
    ui = load('ui', UI)
    known, others = ui.layouts('tr', 'us,ru(,phonetic)')
    names = [name for name, _ in known + others]
    yield known[:3] == [('tr', 'Turkish Q'), ('us,ru(,phonetic)', 'English US, Russian (phonetic)'), ('tr(f)', 'Turkish F')], 'the names: %s' % known[:3]
    yield len(names) == len(set(names)) > 90 and [w for _, w in others] == sorted(w for _, w in others), '%d layouts, none twice, by their names' % len(names)
    ui.LAYOUT_NAMES = '/nowhere'
    err, sys.stderr = sys.stderr, open(os.devnull, 'w')
    yield ui.layouts('hu') == ([('hu', 'hu')] + list(ui.LAYOUTS.items()), []), 'without the list of xkb: the well-known ones'
    sys.stderr = err
    yield ui.system_layout() == 'tr' or '"tr"' not in open('/etc/default/keyboard').read(), 'the one of this computer: %s' % ui.system_layout()


T = load('t', os.path.expanduser('~/.local/src/desktop-patches/lock-core/test.py'))
T.Desk.look = look
BUTTON, OTHER = (450, 98), (440, 180)
LAYOUTS = ['tr', 'tr(f)', 'us', 'de', 'fr', 'es', 'gb', 'fr(bepo)', 'ru', 'de(neo)', 'cz', 'us(intl)']
with tempfile.TemporaryDirectory() as work:
    bad = 0
    for good, text in lists():
        print('ok ' if good else 'BAD', text)
        bad += not good
    cases = [(name, None) for name in LAYOUTS] + [('us' if name != 'us' else 'tr', name) for name in LAYOUTS]
    with ThreadPoolExecutor(7) as pool:
        hand, name = pool.submit(by_hand, None), pool.submit(by_name, None)
        done = list(pool.map(typed, enumerate(cases)))
        for line in hand.result() + name.result():
            print(line)
            bad += line.startswith('BAD')
    for i, name in enumerate(LAYOUTS):
        (own, e1), (chosen, e2) = done[i], done[i + len(LAYOUTS)]
        good = own == chosen and not e1 + e2 and all(len(p) == 1 for p in own.values()) and len(own['plain'][0]) > 40
        print('ok ' if good else 'BAD', '%s, chosen in %s: every key as in a screen that started with it' % (name, cases[i + len(LAYOUTS)][0]))
        if not good:
            print({k: (own[k], chosen[k]) for k in own if own[k] != chosen[k]} or own, e1, e2)
        bad += not good
sys.exit(bool(bad))
