#!/usr/bin/python3 -I
"""Typing right after a wrong password at the login screen: is any letter lost? 15 s.

  test-login.py [LOGIN-UI]      default /usr/local/libexec/greetd/login-ui

Hidden Xephyr displays 180 to 187 and a stand-in for greetd that accepts "right"; no PAM, no real login."""
import importlib.machinery, json, os, socket, struct, subprocess, sys, tempfile, threading, time
sys.dont_write_bytecode = True; UI = sys.argv[1] if len(sys.argv) > 1 else '/usr/local/libexec/greetd/login-ui'; sys.argv = ['x']
T = importlib.machinery.SourceFileLoader('t', os.path.expanduser('~/.local/src/desktop-patches/lock-core/test.py')).load_module()
from concurrent.futures import ThreadPoolExecutor
class Greetd:
    """Stand-in for greetd: "right" is right; mode "nologin" refuses without asking."""
    def __init__(self, path, mode):
        self.got, self.started, self.failed, self.created, self.mode = [], 0, [], 0, mode
        self.s = socket.socket(socket.AF_UNIX); self.s.bind(path); self.s.listen(4)
        threading.Thread(target=self.serve, daemon=True).start()
    def serve(self):
        while True:
            c, _ = self.s.accept(); threading.Thread(target=self.talk, args=(c,), daemon=True).start()
    def talk(self, c):
        while True:
            h = c.recv(4)
            if len(h) < 4: return
            m = json.loads(c.recv(struct.unpack('=I', h)[0])); k = m['type']; r = {'type': 'success'}
            if k == 'create_session':
                self.created += 1; time.sleep(0.03)      # the real one starts a program for it
                r = {'type': 'auth_message', 'auth_message_type': 'secret', 'auth_message': 'Password: '}
                if self.mode == 'nologin': r = {'type': 'error', 'error_type': 'auth_error', 'description': 'x'}
            if k == 'post_auth_message_response':
                self.got.append(m['response'])
                if m['response'] != 'right':
                    time.sleep(0.5); self.failed.append(time.monotonic()); r = {'type': 'error', 'error_type': 'auth_error', 'description': 'x'}
            if k == 'start_session': self.started += 1
            b = json.dumps(r).encode(); c.sendall(struct.pack('=I', len(b)) + b)
def case(x):
    n, (name, wait) = x
    d = T.Desk(180 + n, work)
    try:
        g = Greetd(d.home + '/g.sock', name)
        env = {'DISPLAY': d.display, 'PATH': '/usr/bin:/bin', 'HOME': d.home, 'XDG_RUNTIME_DIR': d.home, 'GREETD_SOCK': d.home + '/g.sock', 'GDK_BACKEND': 'x11', 'GTK_THEME': 'Adwaita:dark',
               'DBUS_SESSION_BUS_ADDRESS': 'disabled:', 'NO_AT_BRIDGE': '1', 'LANG': 'en_US.UTF-8'}
        err = open(d.home + '/err', 'w+')
        d.procs.append(subprocess.Popen(['/usr/local/bin/dwm'], env=env, stderr=subprocess.DEVNULL)); time.sleep(.3)
        d.procs.append(subprocess.Popen(['/usr/bin/python3', '-I', UI, '--power-command', '/bin/true', '--command', '/bin/true'], env=env, stderr=err)); time.sleep(1.8)
        if name == 'nologin':
            a = g.created; time.sleep(3); return '%s refused without a question: %.1f tries a second' % ('ok ' if (g.created - a) / 3 < 4 else 'BAD', (g.created - a) / 3)
        for _ in range(1 if name == 'once' else 3):
            k = len(g.failed); d.do('xdotool', 'type', '--delay', '20', 'wrong'); d.do('xdotool', 'key', 'Return'); T.wait(lambda: len(g.failed) > k, 4); time.sleep(wait)
        d.do('xdotool', 'type', '--delay', '70', 'right'); d.do('xdotool', 'key', 'Return'); time.sleep(1)
        ok = g.got == ['wrong'] * (1 if name == 'once' else 3) + ['right'] and g.started == 1; err.seek(0); e = err.read().strip()
        return '%s typing %.2f s after the refusal (%s): greetd got %s%s' % ('ok ' if ok and not e else 'BAD', wait, name, g.got, ' | ' + e[-300:] if e else '')
    finally: d.close()
with tempfile.TemporaryDirectory() as work, ThreadPoolExecutor(4) as pool:
    lines = list(pool.map(case, enumerate([('once', 0.0), ('once', 0.05), ('once', 0.15), ('once', 0.25), ('once', 0.4), ('once', 1.0), ('three times', 0.1), ('nologin', 0)])))
print('\n'.join(lines))
sys.exit(any(l.startswith('BAD') for l in lines))
