"""The Windows page: gap, share of the main window, where a new window goes, how a workspace begins, and whether the pointer
chooses the active window. dwm follows at once, and keeps it after it was started again."""
import os
import signal
import subprocess
import time

import room

r = room.Room(306)


def term(name):
    r.start(['urxvt', '-T', name, '-e', 'sleep', '1000'], stderr=subprocess.DEVNULL)
    r.until(lambda: find(name))
    time.sleep(0.2)


find = lambda name: (r.do('xdotool', 'search', '--name', '^%s$' % name).stdout.split() or [None])[0]


def place(name):
    about = dict(line.split('=') for line in r.do('xdotool', 'getwindowgeometry', '--shell', find(name)).stdout.split() if '=' in line)
    return [int(about[k]) for k in ('X', 'Y', 'WIDTH', 'HEIGHT')]


active = lambda: r.do('xdotool', 'getactivewindow', 'getwindowname').stdout.strip()
state = lambda: [int(v) for v in r.do('xprop', '-root', '-notype', '_DWM_RECOVER').stdout.partition('=')[2].split(',')[:4]]
dwm = lambda: next(p for p in reversed(r.running) if p.args[0].endswith('/dwm'))


def key(*names):
    for name in names:
        r.do('xdotool', 'key', name)
        time.sleep(0.15)


try:
    term('a'), term('b')
    r.say(place('b')[0] == 0 and abs(place('b')[2] - 1920 * 0.55) < 12, 'as always: no gap, 55 percent: %s' % place('b'))
    usual = place('b'), place('a')
    key('alt+9')
    page = r.page('windows')
    spots = [[int(v) for v in r.ask('button', name)[:4]] for name in ('Beside each other', 'One at a time')]
    ink = [max(r.screen('ink').convert('L').crop((x + 4, y + 4, x + w - 4, y + h - 4)).getdata()) for x, y, w, h in spots]
    r.say(ink[0] > ink[1] + 15, 'the text of the chosen button is the lighter one: %s' % ink)
    r.press('scale', 'Gap between', 0.5)
    key('alt+1')
    gap = r.chosen()['window_gap']
    b, a = place('b'), place('a')
    r.say(gap in (18, 20, 22) and b[0] == gap == b[1] and abs(a[0] - (b[0] + b[2]) - gap) < 12 and 1920 - (a[0] + a[2]) < gap + 12, 'a gap of %d: %s %s' % (gap, b, a))
    r.screen('gap')
    term('c')
    key('alt+shift+2', 'alt+2')
    r.say(place('c')[:2] == [0, 0] and place('c')[2] > 1900, 'a window that is alone has none: %s' % place('c'))
    key('alt+9')
    r.press('scale', 'Main window', 0.75)
    share = r.chosen()['window_main']
    key('alt+1')
    r.say(share in (60, 65, 70) and abs(place('b')[2] - (1920 - 3 * gap) * share / 100) < 30, 'the main window has %d percent: %s' % (share, place('b')))

    key('alt+9')
    r.press('button', 'Goes last')
    r.until(lambda: r.chosen().get('window_new') == 'last')
    key('alt+1')
    first = place('b')
    term('d')
    r.say(place('b') == first and place('d')[0] > 900, 'a new window goes last')
    key('alt+j', 'alt+shift+Return')
    r.say(place('b') != first, 'Alt+Shift+Return still brings one to the main place')

    key('alt+9')
    r.press('button', 'Free')
    r.until(lambda: r.chosen().get('window_layout') == 'float')
    key('alt+5')
    r.say(state()[:2] == [16, 1], 'an empty workspace begins free')
    key('alt+1')
    r.say(state()[1] == 0, 'one with windows stays as it is')

    spot = lambda name: (place(name)[0] + place(name)[2] / 2, place(name)[1] + place(name)[3] / 2)
    point = lambda name: (r.do('xdotool', 'mousemove', *map(str, map(round, spot(name)))), time.sleep(0.2))
    point('a'), point('b')
    followed = active()
    key('alt+9')
    r.press('switch', 'Active under the pointer')
    r.until(lambda: r.chosen().get('window_follow') is False)
    key('alt+1')
    r.click(*spot('a'))
    time.sleep(0.2)
    clicked = active()
    point('b')
    r.say((followed, clicked, active()) == ('b', 'a', 'a'), 'the pointer alone chooses none, a click does: %s' % ((followed, clicked, active()),))
    before = place('a'), place('b'), place('d')
    dwm().send_signal(signal.SIGKILL)
    dwm().wait()
    r.start([os.environ.get('DWM') or '/usr/local/bin/dwm'], dict(r.env, XDG_CONFIG_HOME=r.home + '/.config'), stderr=subprocess.DEVNULL)
    time.sleep(0.8)
    r.say((place('a'), place('b'), place('d')) == before, 'the same after dwm was started again')

    key('alt+9')
    time.sleep(0.3)
    r.picture('windows-page')
    r.press('button', 'Back to the defaults')
    r.say(r.until(lambda: r.chosen() == {}) and not r.ask('button', 'Back to the defaults'), 'back to the defaults, and nothing is left: %s' % r.chosen())
    key('alt+1')
    r.do('xdotool', 'windowclose', find('d'))
    time.sleep(0.3)
    r.say(sorted((place('b'), place('a'))) == sorted(usual) or abs(max(place('a')[2], place('b')[2]) - usual[0][2]) < 12, 'no gap again: %s %s' % (place('b'), place('a')))
finally:
    r.close()
