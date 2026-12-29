#!/usr/bin/python3 -I
"""The list of sessions at the login screen: what greetd is told to start. About 20 s.

  test-session.py [LOGIN-UI [FOLDER]]     default /usr/local/libexec/greetd/login-ui; FOLDER keeps pictures

Hidden Xephyr displays 190 to 196, the last ones with cage as at a real login (Wayland), and the stand-in for
greetd of test-login.py; no PAM, no real login."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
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
WRAPPER = '/usr/local/libexec/greetd/start-x'
DWM, TERMINAL = [WRAPPER, '/usr/local/bin/dwm-session'], [WRAPPER, '/usr/bin/xterm', '-maximized']
RUN = '''import importlib.machinery, importlib.util, sys
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader('ui', %r)
ui = importlib.util.module_from_spec(importlib.util.spec_from_loader('ui', loader)); loader.exec_module(ui)
real = ui.sessions
ui.sessions = lambda wrapper: real(wrapper, %r, %r)
sys.argv = ['login-ui', '--power-command', '/bin/true']
sys.exit(ui.main())'''


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


def entry(folder, name, *lines):
    os.makedirs(folder, exist_ok=True)
    with open('%s/%s.desktop' % (folder, name), 'w') as f:
        f.write('[Desktop Entry]\n' + '\n'.join(lines) + '\n[Other]\nExec=no\n')


class Greetd:
    """Accepts "right"; the first refuse starts of a session fail."""
    def __init__(self, path, refuse=0):
        self.started, self.refuse = [], refuse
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
            m = json.loads(c.recv(struct.unpack('=I', head)[0]))
            r = {'type': 'success'}
            if m['type'] == 'create_session':
                r = {'type': 'auth_message', 'auth_message_type': 'secret', 'auth_message': 'Password: '}
            elif m['type'] == 'post_auth_message_response' and m['response'] != 'right':
                r = {'type': 'error', 'error_type': 'auth_error', 'description': 'x'}
            elif m['type'] == 'start_session':
                self.started.append((m['cmd'], m['env']))
                if len(self.started) <= self.refuse:
                    r = {'type': 'error', 'error_type': 'error', 'description': 'unable to start the program of this session'}
            b = json.dumps(r).encode()
            c.sendall(struct.pack('=I', len(b)) + b)


def case(x):
    n, (name, steps, wanted, cage, refuse) = x
    d = T.Desk(190 + n, work)
    try:
        g = Greetd(d.home + '/g.sock', refuse)
        env = {'DISPLAY': d.display, 'PATH': '/usr/bin:/bin', 'HOME': d.home, 'XDG_RUNTIME_DIR': d.home, 'NO_AT_BRIDGE': '1',
               'GREETD_SOCK': d.home + '/g.sock', 'GDK_BACKEND': 'wayland' if cage else 'x11', 'GTK_THEME': 'Adwaita:dark',
               'DBUS_SESSION_BUS_ADDRESS': 'disabled:', 'LANG': 'en_US.UTF-8', 'WLR_BACKENDS': 'x11', 'WLR_RENDERER': 'pixman'}
        folder = work + '/one' if name.startswith('only one') else work + '/x'
        run = ['/usr/bin/python3', '-I', '-c', RUN % (UI, folder, work + '/w')]
        err = open(d.home + '/err', 'w+')
        if cage:                # its own messages are not of interest
            run = ['/usr/bin/cage', '-s', '--', '/bin/sh', '-c', 'exec "$@" 2>%s/err' % d.home, 'x'] + run
        else:
            d.procs.append(subprocess.Popen(['/usr/local/bin/dwm'], env=env, stderr=subprocess.DEVNULL))
        time.sleep(0.3)
        d.procs.append(subprocess.Popen(run, env=env, stderr=subprocess.DEVNULL if cage else err))
        time.sleep(3 if cage else 2)
        for step in steps:
            if step[0] == 'look':
                if KEEP:
                    d.look('%s/%s.png' % (KEEP, step[1]))
            elif step[0] == 'click':
                d.do('xdotool', 'mousemove', str(step[1]), str((768 if cage else d.h) - step[2]), 'click', '1')
            elif step[0] == 'type':
                d.do('xdotool', 'type', '--delay', '30', step[1])
            else:
                d.do('xdotool', 'key', *step)
            time.sleep(0.35)
        T.wait(lambda: len(g.started) == len(wanted), 3)
        with open(d.home + '/err') as f:
            e = f.read().strip()
        return '%s %s%s%s' % ('ok ' if g.started == wanted and not e else 'BAD', name,
                              '' if g.started == wanted else ': ' + repr(g.started), ' | ' + e[-600:] if e else '')
    finally:
        d.close()


def look(self, path):
    raw = subprocess.run(['xwd', '-silent', '-root'], env={'DISPLAY': self.display}, capture_output=True).stdout
    from PIL import Image
    h = struct.unpack('>25I', raw[:100])
    Image.frombytes('RGB', (h[4], h[5]), raw[h[0] + h[19] * 12:][:h[12] * h[5]], 'raw', 'BGRX', h[12], 1).save(path)


def lists():
    """What is read from the .desktop files."""
    ui, x, w = load('ui', UI), work + '/lx', work + '/lw'
    entry(x, 'awesome', 'Name=Awesome', 'Exec=awesome --x "a b"')
    entry(x, 'dwm-session', 'Name=dwm', 'Exec=/usr/local/bin/dwm-session', 'TryExec=/bin/sh')
    entry(x, 'gone', 'Name=Gone', 'Exec=gone', 'TryExec=/usr/bin/not-installed-here')
    entry(x, 'hidden', 'Name=Hidden', 'Exec=x', 'Hidden=true')
    entry(x, 'broken', 'Name=Broken', 'Exec=x "y')
    entry(x, 'empty', 'Name=Empty')
    entry(x, 'plasma', 'Name=Plasma', 'Exec=startplasma-x11')
    entry(w, 'plasma', 'Name=Plasma', 'Exec=startplasma-wayland', 'DesktopNames=KDE;')
    entry(w, 'sway', 'Name=Sway', 'Exec=sway')
    found = ui.sessions('W', x, w)
    way = 'XDG_SESSION_TYPE=wayland'
    yield found == [('dwm', ['W', '/usr/local/bin/dwm-session'], []), ('Awesome', ['W', 'awesome', '--x', 'a b'], []),
                    ('Plasma', ['W', 'startplasma-x11'], []),
                    ('Plasma (Wayland)', ['startplasma-wayland'], [way, 'XDG_CURRENT_DESKTOP=KDE']),
                    ('Sway', ['sway'], [way])], 'dwm first; X and Wayland; hidden, broken and missing ones left out'
    yield ui.sessions('W', work + '/no', work + '/no') == [], 'no folder: an empty list'
    real = ui.sessions(WRAPPER)
    yield real[:1] == [('dwm', DWM, [])], 'this computer: %s' % ', '.join(s[0] for s in real)


T = load('t', os.path.expanduser('~/.local/src/desktop-patches/lock-core/test.py'))
T.Desk.look = look
LOGIN = [('type', 'right'), ('Return',)]
BUTTON, ROW = (340, 180), (340, 94)     # the button and the last line of the list, from the lower edge; cage has 1024x768
with tempfile.TemporaryDirectory() as work:
    for d in ('x', 'one'):
        entry('%s/%s' % (work, d), 'dwm-session', 'Name=dwm', 'Exec=/usr/local/bin/dwm-session')
    entry(work + '/x', 'terminal', 'Name=Terminal', 'Exec=/usr/bin/xterm -maximized')
    dwm, terminal = (DWM, []), (TERMINAL, [])
    cases = [
        ('nothing chosen: dwm', [('look', 'closed')] + LOGIN, [dwm], False, 0),
        ('F10, Down, Enter: Terminal', [('F10',), ('Down',), ('look', 'open'), ('Return',), ('look', 'chosen')] + LOGIN, [terminal], False, 0),
        ('F10, Down, Escape: still dwm', [('F10',), ('Down',), ('Escape',)] + LOGIN, [dwm], False, 0),
        ('mouse: Terminal', [('click', *BUTTON), ('click', *ROW)] + LOGIN, [terminal], False, 0),
        ('only one session: dwm', [('F10',), ('look', 'one'), ('Escape',)] + LOGIN, [dwm], False, 0),
        ('a session that does not start, then another',
         LOGIN + [('look', 'refused'), ('F10',), ('Down',), ('Return',)] + LOGIN, [dwm, terminal], False, 1),
        ('cage, mouse and keys: Terminal', [('look', 'cage'), ('click', *BUTTON), ('look', 'cage-open'), ('click', *ROW),
                                            ('F10',), ('look', 'cage-again'), ('Escape',)] + LOGIN, [terminal], True, 0)]
    bad = 0
    for good, text in lists():
        print('ok ' if good else 'BAD', text)
        bad += not good
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(case, enumerate(cases)):
            print(line, flush=True)
            bad += line.startswith('BAD')
sys.exit(bool(bad))
