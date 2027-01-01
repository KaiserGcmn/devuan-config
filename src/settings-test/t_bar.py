"""A click on a panel of dwm's bar: dwm asks the waiting process itself (askpanel() in dwm/panels.h) and starts
the command only if none is ready."""
import os
import signal
import subprocess
import time

import room
from watch import Watch

r = room.Room(270, {'background': '#0f1216'})       # watch.py cannot tell a black window from the black desktop
SOCKET = r.env['XDG_RUNTIME_DIR'] + '/bar-panels'
with open(r.home + '/bin/bar-panel', 'w') as f:
    f.write('#!/bin/sh\necho "bar-panel $*" >>%s/calls\nexec %s/bin/bar-panel "$@"\n' % (r.home, room.LIB))
os.chmod(r.home + '/bin/bar-panel', 0o755)
calls = lambda: r.read('calls').splitlines()
owner = lambda: [int(r.do('xdotool', 'getwindowpid', w).stdout) for w in r.windows('bar-panel')]


def keep():
    p = subprocess.Popen([room.LIB + '/bin/quick-settings', '--ready'], env=r.env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=r.errors)
    r.until(lambda: os.path.exists(SOCKET))
    return p


try:
    r.do('xsetroot', '-name', 'CPU  12%|RAM  38%|BAT  80%|DATE 24.12.2026|TIME 14:19:55')
    time.sleep(0.3)
    seen = []
    for x in (1880, 1760, 1620, 1500, 1380):
        p = keep()
        r.click(x, 1186)
        r.until(owner, 3)
        seen.append(owner() == [p.pid])
        r.key('Escape')
        r.until(lambda: not r.windows('bar-panel'), 3)
        p.terminate()
        p.wait(5)
    r.say(all(seen) and not calls(), 'five clicks open the window of the waiting process, no command is started: %s %s' % (seen, calls()))
    r.click(1880, 1186)
    r.say(r.until(owner, 6) and calls() == ['bar-panel time ' + calls()[0].split()[-1]], 'without one the command is started: %s' % calls())
    r.key('Escape')
    r.until(lambda: not r.windows('bar-panel'), 3)

    # all of a panel is there in one picture, with the states that other programs tell
    for name, args, x in (('quick settings', ['quick-settings'], r.side(1600)), ('the calendar', ['bar-panel', 'date', '1500'], 1500),
                          ('the settings window', ['settings'], 960)):
        p = keep()
        time.sleep(0.3)
        r.do('pactl', 'set-source-mute', '@DEFAULT_SOURCE@', 'toggle')     # not as it was when the window was made
        watch = Watch(r.env['DISPLAY'], x)
        began = time.monotonic()
        subprocess.Popen([room.LIB + '/bin/' + args[0], *args[1:]], env=r.env, stderr=r.errors)
        first, whole, pictures = watch.result(began, watch.run(1))
        r.say(pictures == 1, '%s: %d picture after %d ms' % (name, pictures, whole))
        p.terminate()
        p.wait(5)

    # one that does not answer: dwm goes on, the window comes a little later
    p = keep()
    os.kill(p.pid, signal.SIGSTOP)
    began = time.monotonic()
    r.click(1880, 1186)
    tags = lambda: r.screen('bar').crop((0, 1172, 400, 1200)).tobytes()
    before = tags()
    r.do('xdotool', 'key', 'alt+2')
    r.say(r.until(lambda: tags() != before, 1) and not owner(), 'dwm answers keys while the process hangs: %.2f s after the click' % (time.monotonic() - began))
    r.do('xdotool', 'key', 'alt+1')
    r.say(r.until(owner, 6) and p.pid not in owner(), 'and the command opens the window')
    os.kill(p.pid, signal.SIGCONT)
    p.terminate()
    p.wait(5)
    r.key('Escape')
    r.until(lambda: not r.windows('bar-panel'), 3)
finally:
    r.close()
