#!/usr/bin/python3 -I
"""Ctrl+Alt+L with and without an open menu: dwm, superkeys and dwm-lock in a hidden Xephyr display.

  test-keys.py [SUPERKEYS]      default ~/.local/bin/superkeys

The real session is not locked. A stand-in for xset starts the harmless dwm-lock of test-start.py, one at a time
as xss-lock does (that one ends at once without the system bus, so it is not part of this test).
Not together with the other lock tests: superkeys does nothing while any xsecurelock runs."""
import importlib.machinery
import os
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE, HOME = os.path.dirname(os.path.abspath(__file__)), os.path.expanduser('~')
KEYS = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else HOME + '/.local/bin/superkeys'
T = importlib.machinery.SourceFileLoader('t', HERE + '/test.py').load_module()
GTK = """import gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk
w = Gtk.Window(); w.set_default_size(600, 400); b = Gtk.MenuButton(label='menu'); m = Gtk.Menu(); m.append(Gtk.MenuItem(label='x'))
m.show_all(); b.set_popup(m); w.add(b); w.show_all(); Gtk.main()"""
bad = 0
if subprocess.run(['pgrep', '-f', 'bin/xsecurelock'], capture_output=True).stdout:
    sys.exit('A screen locker is running (another lock test?), try again later.')


def say(what, ok, more=''):
    global bad
    bad += not ok
    print('ok ' if ok else 'BAD', what, '' if ok else more, flush=True)


with tempfile.TemporaryDirectory(prefix='lock-test-') as work:
    d = T.Desk(165, work)
    try:
        env = {'DISPLAY': d.display, 'PATH': d.path, 'HOME': d.home, 'NO_AT_BRIDGE': '1', 'LANG': 'C.UTF-8', 'XDG_RUNTIME_DIR': d.home,
               'DBUS_SESSION_BUS_ADDRESS': 'disabled:', 'DBUS_SYSTEM_BUS_ADDRESS': 'unix:path=/nonexistent'}
        d.script(d.home + '/bin/xset', '''#!/bin/sh
echo x >> %(h)s/asked
/usr/bin/flock -n %(h)s/one /bin/sh -c 'echo $$ > %(h)s/pid; echo x >> %(h)s/starts; exec /usr/bin/python3 -I %(t)s/test-start.py /usr/local/libexec/dwm-lock %(a)s -' >> %(h)s/log 2>&1 &
''' % {'h': d.home, 't': HERE, 'a': d.authproto})
        d.script(d.home + '/bin/quick-settings', '#!/bin/sh\necho q >> %s/panel\n' % d.home)
        lines = lambda name: len(open(d.home + '/' + name).readlines()) if os.path.exists(d.home + '/' + name) else 0

        def start(*command, **more):
            p = subprocess.Popen(command, env=env, stderr=subprocess.DEVNULL, **more)
            d.procs.append(p)
            time.sleep(0.8)
            return p

        def lock_pid():
            return int(open(d.home + '/pid').read()) if os.path.exists(d.home + '/pid') else 0

        def locked():
            for p in subprocess.run(['pgrep', '-P', str(lock_pid()), '-f', 'xsecurelock'], capture_output=True, text=True).stdout.split():
                if subprocess.run(['pgrep', '-P', p, '-f', 'saver'], capture_output=True).stdout:
                    return d.grabbed()
            return False

        def unlock():
            if lock_pid():
                os.kill(lock_pid(), 15)
                T.wait(lambda: not os.path.exists('/proc/%d' % lock_pid()), 5)
                os.remove(d.home + '/pid')
            time.sleep(0.3)
        start('/usr/local/bin/dwm')
        start('/usr/bin/python3', KEYS)
        start('/usr/bin/python3', '-c', GTK)
        for name in ('nothing open', 'menu', 'dmenu'):
            if name == 'menu':
                d.do('xdotool', 'mousemove', '600', '400', 'click', '1')
            if name == 'dmenu':
                d.do('xdotool', 'key', 'Escape')
                start('/usr/local/bin/dmenu', stdin=subprocess.PIPE).stdin.close()
            time.sleep(0.5)
            before, began = lines('starts'), time.monotonic()
            d.do('xdotool', 'key', 'ctrl+alt+l')
            ok = bool(T.wait(locked, 4))
            took = time.monotonic() - began
            time.sleep(0.5)
            say('%s: Ctrl+Alt+L locks after %.2f s, one lock' % (name, took), ok and locked() and lines('starts') - before == 1,
                '(started %d times)' % (lines('starts') - before))
            unlock()
        d.do('xdotool', 'key', 'Escape')
        before = lines('starts'), lines('asked')
        d.do('xdotool', 'key', 'l', 'ctrl+l', 'alt+l', 'ctrl+shift+alt+l', 'super+ctrl+alt+l')
        time.sleep(0.6)
        say('L with other keys does not', (lines('starts'), lines('asked')) == before)
        before = lines('panel')
        d.do('xdotool', 'key', 'Super_L')
        time.sleep(0.5)
        say('the Super key alone still opens quick settings', lines('panel') - before == 1)
        # with a menu open dwm gets nothing, so every request here is one of superkeys
        d.do('xdotool', 'mousemove', '600', '400', 'click', '1')
        time.sleep(0.5)
        before = lines('asked')
        d.do('xdotool', 'keydown', 'ctrl', 'keydown', 'alt', 'keydown', 'l', 'sleep', '1.6', 'keyup', 'l', 'keyup', 'alt', 'keyup', 'ctrl')
        time.sleep(0.5)
        say('held down with an open menu: one request', lines('asked') - before == 1, lines('asked') - before)
        unlock()
    finally:
        unlock()
        d.close()
print('all good' if not bad else '%d bad' % bad)
sys.exit(bool(bad))
