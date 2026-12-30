"""Every workspace of dwm keeps its own layout, width of the master area and number of windows there: when others are
shown, with several at once, with the swipe for one window, and after dwm has crashed and was started again."""
import importlib.machinery
import os
import subprocess
import time

import room

r = room.Room(288)
os.environ['DISPLAY'] = r.env['DISPLAY']
superkeys = importlib.machinery.SourceFileLoader('superkeys', room.LIB + '/bin/superkeys').load_module()
LAYOUTS = 'TILE', 'FLOAT', 'MONO'


def key(*names):
    for name in names:
        r.do('xdotool', 'key', name)
        time.sleep(0.12)


def state():
    """(what is shown, layout, windows in the master area, its width in percent)"""
    text = r.do('xprop', '-root', '-notype', '_DWM_RECOVER').stdout.partition('=')[2]
    tags, layout, masters, share = [int(v) for v in text.split(',')[:4]]
    return tags, LAYOUTS[layout], masters, share // 100


def term(name):
    r.start(['urxvt', '-T', name, '-e', 'sleep', '1000'], stderr=subprocess.DEVNULL)
    r.until(lambda: r.do('xdotool', 'search', '--name', '^%s$' % name).stdout)
    time.sleep(0.2)


def width(name):
    window = r.do('xdotool', 'search', '--name', '^%s$' % name).stdout.split()[0]
    return int(r.do('xdotool', 'getwindowgeometry', '--shell', window).stdout.split('WIDTH=')[1].split()[0])


def dwm():
    return next(p for p in reversed(r.running) if p.args[0].endswith('/dwm'))


try:
    r.do('xsetroot', '-name', 'CPU  12%|RAM  38%|BAT  80%|DATE 24.12.2026|TIME 14:19:55')
    term('a'), term('b'), key('alt+2'), term('c'), term('d'), key('alt+m')
    r.say(state() == (2, 'MONO', 1, 55) and width('c') > 1900, 'MONO on workspace 2')
    key('alt+1')
    r.say(state() == (1, 'TILE', 1, 55) and width('a') < 1000, '1 is still TILE: %s' % (state(),))
    key('alt+l', 'alt+l', 'alt+i')
    r.say(state() == (1, 'TILE', 2, 65), 'a wider master area with two windows on 1')
    key('alt+3')
    r.say(state() == (4, 'TILE', 1, 55), '3 has the usual ones: %s' % (state(),))
    key('alt+f', 'alt+2')
    r.say(state() == (2, 'MONO', 1, 55), '2 is MONO as before')
    key('alt+Tab')
    r.say(state() == (4, 'FLOAT', 1, 55), 'back to 3 with Alt+Tab, which is FLOAT without any window')
    key('alt+2', 'alt+space')
    r.say(state() == (2, 'TILE', 1, 55), 'Alt+Space on 2 goes back to its own layout from before')
    key('alt+space', 'alt+1', 'alt+ctrl+2')
    r.say(state() == (3, 'TILE', 2, 65), '2 is added to 1: 1 decides')
    key('alt+ctrl+1')
    r.say(state() == (2, 'MONO', 1, 55), '1 is taken away: 2 decides')
    key('alt+0', 'alt+f', 'alt+1')
    r.say(state() == (1, 'TILE', 2, 65), 'all at once have a layout of their own')
    key('alt+0')
    r.say(state() == (511, 'FLOAT', 1, 55), 'and keep it: %s' % (state(),))
    d = superkeys.x.XOpenDisplay(None)
    swipes = superkeys.Workspaces(d, superkeys.x.XDefaultRootWindow(d))
    key('alt+4')
    term('e')
    swipes.one_window(True)
    time.sleep(0.2)
    first = state()
    swipes.go(1)
    time.sleep(0.2)
    r.say(first == (8, 'MONO', 1, 55) and state() == (16, 'TILE', 1, 55), 'the swipe for one window changes only its workspace')
    key('alt+1')

    old = dwm()
    old.kill()
    old.wait(5)
    r.start(old.args, stderr=subprocess.DEVNULL)
    time.sleep(0.8)
    r.say(state() == (1, 'TILE', 2, 65), 'after a crash 1 is as before: %s' % (state(),))
    seen = []
    for n in (2, 3, 4, 5):
        key('alt+%d' % n)
        seen.append(state())
    r.say(seen == [(2, 'MONO', 1, 55), (4, 'FLOAT', 1, 55), (8, 'MONO', 1, 55), (16, 'TILE', 1, 55)], 'and all the others: %s' % seen)
    key('alt+2', 'alt+space')
    r.say(state()[1] == 'TILE', 'with their layout from before')
    old = dwm()
    key('alt+shift+q')
    old.wait(5)
    r.say('_DWM_RECOVER' not in r.do('xprop', '-root').stdout, 'a normal end leaves nothing behind')
finally:
    r.close()
