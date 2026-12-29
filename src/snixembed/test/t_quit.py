#!/usr/bin/python3
"""A program that goes away while its tray menu waits for an answer must not take snixembed with it.
    t_quit.py [PROGRAM [DISPLAY]]     PROGRAM: the snixembed to test (../snixembed)
In a hidden display with dwm (../../camera-test/desk.py); needs Xephyr and xdotool."""
import os
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get('DESK') or os.path.join(HERE, '../../camera-test'))
import desk  # noqa: E402

PROGRAM = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else HERE + '/../snixembed')
d = desk.Desk(int(sys.argv[2]) if len(sys.argv) > 2 else 310)
# freed memory gets another content at once, so that using it shows
d.env.update(MALLOC_PERTURB_='165', ASAN_OPTIONS='detect_leaks=0:halt_on_error=1', XDG_CONFIG_HOME=d.home + '/.config')
open(d.home + '/messages', 'w').close()
bad = 0


def until(test, seconds=6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = test()
        if found:
            return found
        time.sleep(0.03)
    return None


def icon():
    for w in d.do('xdotool', 'search', '--onlyvisible', '--class', 'snixembed').stdout.split():
        g = dict(line.split('=') for line in d.do('xdotool', 'getwindowgeometry', '--shell', w).stdout.split())
        if int(g.get('WIDTH', 0)) < 60 and int(g.get('X', 0)) > 1000:
            return int(g['X']) + int(g['WIDTH']) // 2, int(g['Y']) + int(g['HEIGHT']) // 2


def menu():
    return [w for w in d.do('xdotool', 'search', '--onlyvisible', '--class', 'snixembed').stdout.split()
            if 'HEIGHT=' in (o := d.do('xdotool', 'getwindowgeometry', '--shell', w).stdout) and int(o.split('HEIGHT=')[1].split()[0]) > 60]


try:
    for how in ('event', 'show', 'silent', 'answer', 'event'):
        with open(d.home + '/err', 'w') as err:
            sn = d.start([PROGRAM], stdout=subprocess.DEVNULL, stderr=err)
            until(lambda: 'true' in d.do('gdbus', 'call', '--session', '--dest', 'org.freedesktop.DBus', '--object-path', '/', '--method',
                                         'org.freedesktop.DBus.NameHasOwner', 'org.kde.StatusNotifierWatcher').stdout)
            app = d.start(['/usr/bin/python3', HERE + '/quitting.py', how], stdout=subprocess.DEVNULL)
            place = until(icon)
            opened = False
            if place:
                d.do('xdotool', 'mousemove', *map(str, place), 'click', '3')
                opened = bool(until(menu, 3)) or how == 'show'
                if how != 'show':
                    time.sleep(0.2)
                    d.do('xdotool', 'key', 'Up')
                    d.do('xdotool', 'key', 'Return')
            ended = until(lambda: app.poll() is not None, 6)
            gone = until(lambda: not icon(), 3)
            time.sleep(1.2)                                 # the calls of the library wait one second at most
            # a second program afterwards: the menu still works
            app2 = d.start(['/usr/bin/python3', HERE + '/quitting.py', 'answer'], stdout=subprocess.DEVNULL)
            place = until(icon, 3) if sn.poll() is None else None
            again = False
            if place:
                d.do('xdotool', 'mousemove', *map(str, place), 'click', '3')
                again = bool(until(menu, 3))
                d.do('xdotool', 'key', 'Escape')
            alive = sn.poll() is None
            for p in (app2, sn):
                p.terminate()
                p.wait(5)
        with open(d.home + '/err') as f:
            said = [line for line in f.read().splitlines() if line.strip()]
        # that a program gave no answer is true and may be said
        faults = [line for line in said if ('CRITICAL' in line or 'WARNING' in line or 'ERROR' in line) and 'Unable to call event' not in line]
        good = opened and ended and gone and alive and again and not faults
        bad += not good
        print('ok ' if good else 'BAD', how, 'menu opened: %s, program ended: %s, icon gone: %s, snixembed alive: %s, next menu: %s, messages: %d'
              % (opened, bool(ended), bool(gone), alive, again, len(faults)), flush=True)
        for line in (faults[:12] + [s for s in said if s.lstrip().startswith('#')][:14]) if not good else []:
            print('      ', line[:170])
finally:
    for p in reversed(d.running):
        if p.poll() is None:
            p.terminate()
            p.wait()
    shutil.rmtree(d.home, ignore_errors=True)
sys.exit(bool(bad))
