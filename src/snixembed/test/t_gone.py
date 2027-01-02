#!/usr/bin/python3
"""Programs with a tray icon come and go, and dwm starts again meanwhile: snixembed stays, and every icon is the right one.
    t_gone.py [PROGRAM [DISPLAY]]     PROGRAM: the snixembed to test (../snixembed)
GTK keeps a pointer to a tray icon that is gone. wipe.c empties freed memory at once, so that using it shows every time;
without it this happened once in many hours. Needs gcc, Xephyr and xdotool, and ../../camera-test/desk.py."""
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
d = desk.Desk(int(sys.argv[2]) if len(sys.argv) > 2 else 311)
d.env.update(XDG_CONFIG_HOME=d.home + '/.config')
subprocess.run(['gcc', '-shared', '-fPIC', '-o', d.home + '/wipe.so', HERE + '/wipe.c', '-ldl'], check=True)
bad = 0


def say(good, text):
    global bad
    bad += not good
    print('ok ' if good else 'BAD', text, flush=True)


def until(test, seconds=6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found = test()
        if found:
            return found
        time.sleep(0.03)
    return test()


def windows():
    found = []
    for w in d.do('xdotool', 'search', '--onlyvisible', '--class', 'snixembed').stdout.split():
        g = dict(line.split('=') for line in d.do('xdotool', 'getwindowgeometry', '--shell', w).stdout.split())
        if g:
            found.append([int(g[k]) for k in ('X', 'Y', 'WIDTH', 'HEIGHT')])
    return found


icons = lambda: sorted(g for g in windows() if g[2] < 60 and g[0] > 1000)
menu = lambda: any(g[3] > 60 for g in windows())
picture = lambda: [d.screen('tray').convert('RGB').crop((x, y, x + w, y + h)).tobytes() for x, y, w, h in icons()]
memory = lambda: sum(int(line.split()[1]) for line in open('/proc/%d/smaps_rollup' % sn.pid) if line.startswith('Private'))


def program(icon):
    log = open('%s/%s' % (d.home, icon), 'w+')
    p = d.start(['/usr/bin/python3', HERE + '/quitting.py', 'answer', icon], stdout=log)
    p.said = lambda: open(log.name).read()
    return p


def end(p):
    p.terminate()
    p.wait(5)


def new_dwm():
    old = next(p for p in reversed(d.running) if p.args[0].endswith('/dwm'))
    old.kill()
    old.wait(5)
    d.start(old.args, env=dict(d.env), stderr=subprocess.DEVNULL)


err = open(d.home + '/err', 'w+')
try:
    sn = d.start([PROGRAM], env=dict(d.env, LD_PRELOAD=d.home + '/wipe.so'), stdout=subprocess.DEVNULL, stderr=err)
    until(lambda: 'true' in d.do('gdbus', 'call', '--session', '--dest', 'org.freedesktop.DBus', '--object-path', '/', '--method',
                                 'org.freedesktop.DBus.NameHasOwner', 'org.kde.StatusNotifierWatcher').stdout)
    looks, asked, early = {}, [], 0
    for i in range(16):
        name = ('edit-undo', 'process-stop', 'document-save')[i % 3]
        p = program(name)
        if not until(lambda: len(icons()) == 1, 4):
            break
        time.sleep(0.25)
        looks.setdefault(name, []).append(picture()[0])
        x, y, w, h = icons()[0]
        d.do('xdotool', 'mousemove', str(x + w // 2), str(y + h // 2), 'click', '3')
        asked.append(bool(until(menu, 3)) and p.said().count('GetLayout') == 1)
        d.do('xdotool', 'key', 'Escape')
        until(lambda: not menu(), 2)
        d.do('xdotool', 'mousemove', '600', '500')
        if i % 5 == 4:
            new_dwm()
            until(lambda: len(icons()) == 1, 4)
        end(p)
        if sn.poll() is not None or not until(lambda: not icons(), 3):
            break
        if i == 5:
            early = memory()
    say(sn.poll() is None and i == 15, '16 programs one after the other: %s' % ('all shown' if sn.poll() is None else 'snixembed ended with %s at number %d' % (sn.returncode, i + 1)))
    say(len(looks) == 3 and all(len(set(seen)) == 1 for seen in looks.values()) and len({seen[0] for seen in looks.values()}) == 3, 'each with its own icon')
    say(all(asked) and len(asked) == 16, 'and its own menu: %s' % asked.count(True))
    if sn.poll() is None:
        say(memory() - early < 400, 'memory: %d KB more after ten of them' % (memory() - early))
        both = [program('edit-undo'), program('process-stop')]
        say(until(lambda: len(icons()) == 2), 'two at the same time')
        new_dwm()
        time.sleep(0.5)
        say(until(lambda: len(icons()) == 2), 'they are there in a new dwm')
        end(both[0])
        until(lambda: len(icons()) == 1)
        time.sleep(0.3)
        say(picture() == looks['process-stop'][:1], 'the right one stays')
        end(both[1])
        new_dwm()
        time.sleep(0.7)
        say(sn.poll() is None and not icons(), 'and nothing is left of them')
    faults = [line for line in open(d.home + '/err').read().splitlines() if 'CRITICAL' in line or 'WARNING' in line]
    say(not faults, 'messages: %s' % faults[:3])
finally:
    for p in reversed(d.running):
        if p.poll() is None:
            p.terminate()
            p.wait()
    shutil.rmtree(d.home, ignore_errors=True)
sys.exit(bool(bad))
