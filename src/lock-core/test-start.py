#!/usr/bin/python3 -I
"""Does the screen really lock? Runs dwm-lock in hidden Xephyr displays while something holds the
keyboard, and ends the locker in several ways.

  test-start.py [DWM-LOCK [only CASE...]]      default /usr/local/libexec/dwm-lock

Safe like test.py: no PAM, no power action, no system bus, and the real session is not touched."""
import importlib.machinery
import os
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
load = lambda name, path: importlib.machinery.SourceFileLoader(name, path).load_module()
FILE = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else '/usr/local/libexec/dwm-lock'

if len(sys.argv) > 2 and sys.argv[2] != 'only':      # inside a display: dwm-lock itself, harmless
    lock, real = load('dwm_lock', FILE), {}
    before, proto, broken = lock.lock_command, sys.argv[2], sys.argv[3]

    def harmless(*a, **more):
        locker, env = before(*a, **more)
        env = {k: v for k, v in env.items() if not k.startswith('XSECURELOCK_KEY_')}
        env.update({k: os.environ[k] for k in ('HOME', 'XDG_RUNTIME_DIR', 'PATH')}, XAUTHORITY='/nonexistent',
                   DBUS_SESSION_BUS_ADDRESS='disabled:', DBUS_SYSTEM_BUS_ADDRESS='unix:path=/nonexistent',
                   XSECURELOCK_POWER_TEST='1', XSECURELOCK_AUTHPROTO=proto, XSECURELOCK_PAM_SERVICE='no-such-service')
        return ('/bin/false' if broken == 'broken' and not more.get('packaged') else locker), env
    lock.lock_command = harmless
    lock.warn = lambda: print('WARNED', flush=True)
    sys.exit(lock.main())

T = load('t', HERE + '/test.py')
GTK = """import gi; gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib
w = Gtk.Window(); w.set_default_size(600, 400); b = Gtk.MenuButton(label='menu'); m = Gtk.Menu(); inner = Gtk.Menu()
inner.append(Gtk.MenuItem(label='inner')); first = Gtk.MenuItem(label='more'); first.set_submenu(inner)
m.append(first); m.append(Gtk.MenuItem(label='x')); m.show_all(); b.set_popup(m); w.add(b); w.show_all(); Gtk.main()"""
HOLD = """import ctypes, sys, time
x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p; d = ctypes.c_void_p(x.XOpenDisplay(None))
x.XDefaultRootWindow.restype = ctypes.c_ulong; w = x.XDefaultRootWindow(d)
if sys.argv[1] == 'window':
    x.XCreateSimpleWindow.restype = ctypes.c_ulong
    w = x.XCreateSimpleWindow(d, ctypes.c_ulong(w), 0, 0, 300, 200, 0, 0, 0); x.XMapWindow(d, ctypes.c_ulong(w)); x.XSync(d, 0); time.sleep(.5)
print(x.XGrabKeyboard(d, ctypes.c_ulong(w), 0, 1, 1, 0), flush=True); x.XSync(d, 0); time.sleep(float(sys.argv[2]))"""


LIMIT = {'nothing': 0.4, 'menu': 0.5, 'dmenu': 0.5, 'menu inside a menu': 0.6, 'key of dwm still down': 0.3}


def case(number, name, work):
    d, out, good = T.Desk(number, work), [], []
    env = {'DISPLAY': d.display, 'PATH': d.path, 'HOME': d.home, 'NO_AT_BRIDGE': '1', 'DBUS_SESSION_BUS_ADDRESS': 'disabled:',
           'LANG': 'C.UTF-8', 'XDG_RUNTIME_DIR': d.home}
    say = lambda what, ok: (good.append(ok), out.append('%s %s - %s' % ('ok ' if ok else 'BAD', name, what)))

    def start(*command, **more):
        p = subprocess.Popen(command, env=env, stderr=more.get('stdout') if 'log' in more else subprocess.DEVNULL,
                             **{k: v for k, v in more.items() if k != 'log'})
        d.procs.append(p)
        return p
    try:
        start('/usr/local/bin/dwm')
        time.sleep(0.5)
        if name in ('dmenu', 'dmenu that waits'):
            menu = start('/usr/local/bin/dmenu', *(['-f'] if 'waits' in name else []), stdin=subprocess.PIPE)
            if name == 'dmenu':
                menu.stdin.write(b'a\nb\n')
                menu.stdin.close()
            time.sleep(0.6)
        elif 'menu' in name:
            start('/usr/bin/python3', '-c', GTK)
            time.sleep(1.2)
            d.do('xdotool', 'mousemove', '600', '400', 'click', '1')
            time.sleep(0.4)
            if 'inside' in name:
                d.do('xdotool', 'key', 'Down', 'Right')
                time.sleep(0.4)
        elif name.startswith('grab'):
            start('/usr/bin/python3', '-c', HOLD, 'window' if 'window' in name else 'root', '9' if 'later' in name else '1000')
            time.sleep(1)
        elif name == 'key of dwm still down':
            d.do('xdotool', 'keydown', 'alt', 'keydown', 'j')
        if name != 'nothing' and ('menu' in name or 'grab' in name or 'key' in name):
            k = T.X.XGrabKeyboard(d.x, d.root, 0, 1, 1, 0)
            T.X.XUngrabKeyboard(d.x, 0)
            T.X.XSync(d.x, 0)
            say('the keyboard is held', k == 1)
        log = open(d.home + '/log', 'w')
        began = time.monotonic()
        lock = start('/usr/bin/python3', '-I', os.path.abspath(__file__), FILE, d.authproto, 'broken' if name == 'broken build' else '-', stdout=log, log=True)
        def mine():
            found = subprocess.run(['pgrep', '-P', str(lock.pid), '-f', 'xsecurelock'], capture_output=True, text=True).stdout.split()
            return int(found[0]) if found else None
        # the screen of the lock runs only once the locker has the keyboard and the mouse
        under = lambda what: mine() and subprocess.run(['pgrep', '-P', str(mine()), '-f', what], capture_output=True).stdout
        locked = lambda: bool(under('saver') and d.grabbed())
        panel = lambda: under('auth_x11')
        if name == 'key of dwm still down':
            time.sleep(0.6)
            say('waits for the key', not under('saver'))
            d.do('xdotool', 'keyup', 'j', 'keyup', 'alt')
            began = time.monotonic()
        if name == 'grab that nothing ends, later free':
            time.sleep(5)
            say('not locked while it is held, and it says so', not locked() and 'WARNED' in open(d.home + '/log').read())
        up = T.wait(locked, 14)
        took = time.monotonic() - began
        say('LOCKED after %.2f s' % took, bool(up))
        if name in LIMIT:
            say('within %.1f s' % LIMIT[name], took < LIMIT[name])
        if name != 'nothing':
            time.sleep(0.4)
            d.do('xdotool', 'key', 'a')
            say('the keys go to the lock', bool(T.wait(panel, 3)))
        if name == 'nothing':
            for number, what in ((signal.SIGKILL, 'killed'), (signal.SIGSEGV, 'crashed')):
                old = mine()
                os.kill(old, number)
                say('locker %s: locked again' % what, bool(T.wait(lambda: locked() and mine() != old, 6)))
                time.sleep(0.5)
            sent = lambda: open(d.answers).read().split() if os.path.exists(d.answers) else []
            for word in ('wrong', 'right'):
                if not panel():                 # it stays after a wrong password
                    d.do('xdotool', 'key', 'a')
                    T.wait(panel)
                time.sleep(0.6)
                d.do('xdotool', 'key', 'BackSpace')
                d.do('xdotool', 'type', '--delay', '30', word)
                d.do('xdotool', 'key', 'Return')
                T.wait(lambda: 'p:' + word in sent())
                if word == 'wrong':
                    time.sleep(1)
                    say('wrong password: still locked', locked() and sent() == ['p:wrong'])
            say('right password: open, and dwm-lock ends', T.wait(lambda: lock.poll() == 0, 6) is not False and lock.poll() == 0 and not d.grabbed())
        elif name == 'the session ends':
            d.procs[1].terminate()          # the X server
            say('nothing stays behind', T.wait(lambda: lock.poll() is not None, 5) is not False and lock.poll() is not None and not mine())
        elif name == 'broken build':
            say('the packaged locker took over', 'xsecurelock-power' not in open('/proc/%d/cmdline' % mine()).read())
        else:
            lock.terminate()
            say('told to end: it ends and frees the keyboard', T.wait(lambda: lock.poll() is not None, 5) is not False and lock.poll() == 0 and not (mine() if lock.poll() is None else 0))
    except Exception as e:
        say('%s: %s' % (type(e).__name__, e), False)
    finally:
        for p in d.procs[3:]:
            if p.poll() is None and 'test-start' in ' '.join(map(str, p.args)):
                p.terminate()
                p.wait(5)
        d.close()
    if not all(good):
        out.append('    panel sent: ' + (open(d.answers).read().replace('\n', ' | ') if os.path.exists(d.answers) else 'nothing') + '\n    ' + open(d.home + '/log').read().replace('\n', '\n    '))
    return '\n'.join(out), all(good)


if __name__ == '__main__':
    cases = tuple(sys.argv[3:]) or ('nothing', 'dmenu', 'dmenu that waits', 'menu', 'menu inside a menu', 'grab of a window', 'grab that nothing ends, later free',
             'key of dwm still down', 'broken build', 'the session ends')
    with tempfile.TemporaryDirectory(prefix='lock-test-') as work, ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda n: case(140 + n[0], n[1], work), enumerate(cases)))
    print('\n'.join(text for text, _ in results))
    print('%d of %d cases good' % (sum(ok for _, ok in results), len(results)))
    sys.exit(not all(ok for _, ok in results))
