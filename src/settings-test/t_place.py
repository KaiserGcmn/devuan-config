"""The place of the bar and the order of its panels: chosen on the Bar page, with the real slstatus; what stands at the
bar goes with it: the tray, the panels, the notifications. Needs a dwm and an slstatus that have it."""
import os
import re
import subprocess
import time

import room

SLSTATUS = os.environ.get('SLSTATUS') or '/usr/local/bin/slstatus'
r = room.Room(296)


def dwm():
    """dwm again, with the settings of this test (the first one started before they were there)."""
    old = next(p for p in reversed(r.running) if p.args[0].endswith('/dwm'))
    old.kill()
    old.wait(5)
    r.start(old.args, env=r.env, stderr=subprocess.DEVNULL)
    time.sleep(0.7)


def geometry(window):
    text = r.do('xdotool', 'getwindowgeometry', '--shell', window).stdout
    return tuple(int(v) for v in re.findall(r'(?:X|Y|WIDTH|HEIGHT)=(-?\d+)', text))


def bar():
    """Where the bar is, from its window."""
    return next(g for g in map(geometry, r.do('xdotool', 'search', '--onlyvisible', '--class', '^dwm$').stdout.split()) if g[3] < 60)


tiled = lambda: geometry(r.do('xdotool', 'search', '--name', '^tiled$').stdout.split()[0])
name = lambda: (re.search(r'WM_NAME\(\w+\) = "(.*)"', r.do('xprop', '-root', 'WM_NAME').stdout) or ['', ''])[1]
words = lambda: [part.split()[0] for part in name().split('|') if part.split()]
USUAL = ['CPU', 'RAM', 'BAT', 'DATE', 'TIME']
offset = lambda: re.findall(r'origin = (.*)\n *offset = (.*)', r.read('.config/dunst/dunstrc.d/95-settings.conf'))
try:
    dwm()
    status = r.start([SLSTATUS], env=r.env)
    with open(r.home + '/bin/pkill', 'w') as f:
        f.write('#!/bin/sh\nkill -USR1 %d\n' % status.pid)
    r.until(lambda: words() == USUAL)
    r.start(['urxvt', '-T', 'tiled', '-e', 'sleep', '1000'], stderr=subprocess.DEVNULL)
    r.until(lambda: r.do('xdotool', 'search', '--name', '^tiled$').stdout)
    r.page('bar')
    high = bar()[3]
    before = bar(), tiled()

    # ---- the order
    r.beside('Processor', 890, 17)
    r.say(r.until(lambda: words() == ['RAM', 'CPU', 'BAT', 'DATE', 'TIME']), 'the processor goes one place to the right: %s' % words())
    for _ in range(4):
        r.beside('Clock', 865, 17)
    r.say(r.until(lambda: words() == ['TIME', 'RAM', 'CPU', 'BAT', 'DATE']) and not name().endswith('|') and '||' not in name(), 'the clock to the left end: %s' % name())
    r.beside('Clock', 865, 17)
    r.say(words()[0] == 'TIME' and r.chosen() == {'bar_order': ['time', 'ram', 'cpu', 'battery', 'date']}, 'there it stays')
    r.press('switch', 'Processor')
    r.say(r.until(lambda: words() == ['TIME', 'RAM', 'BAT', 'DATE']), 'one is hidden in this order: %s' % words())
    r.press('switch', 'Processor')
    r.picture('order')

    # ---- the place
    r.press('button', 'Top')
    r.say(r.until(lambda: bar()[1] == 0) and r.until(lambda: tiled()[1] == high) and tiled()[1] + tiled()[3] > 1170, 'the bar is at the top, the windows below it: %s %s' % (bar(), tiled()))
    r.say(offset() == [('top-right', '(16, 44)')], 'the notifications are below it: %s' % offset())
    tray = r.start([room.LIB + '/bin/quick-tray'], env=dict(r.env, DBUS_SYSTEM_BUS_ADDRESS='unix:path=/nonexistent'), stderr=subprocess.DEVNULL)
    r.until(lambda: any(g[0] < 10 and g[2] < 80 for g in map(geometry, r.windows('quick-settings'))), 15)      # the two buttons are there
    time.sleep(0.5)
    r.click(16, 14)
    panel = lambda: [g[:2] for g in map(geometry, r.windows('quick-settings')) if g[2] > 300]       # the two buttons have this class too
    r.say(r.until(lambda: panel() == [(16, high)]), 'quick settings hang below their button: %s' % panel())
    r.key('Escape')
    tray.terminate()
    r.key('alt+b')
    r.say(tiled()[1] == 0, 'Alt+B hides it there too')
    r.key('alt+b')
    dwm()
    r.say(bar()[1] == 0 and tiled()[1] == high, 'it is there when dwm starts')
    r.press('button', 'Bottom')
    r.say(r.until(lambda: (bar(), tiled()) == before) and not offset() and not os.path.exists(r.config + '/dwm-tags.conf'), 'and back at the bottom')
    for step in range(4):
        r.beside('Clock', 890, 17)
    r.beside('Processor', 865, 17)
    r.say(r.until(lambda: words() == USUAL) and r.chosen() == {}, 'and the usual order: %s' % words())
    r.write('.config/desktop.json', {'bar_order': ['time', 'time', 'nothing', 3], 'bar_top': 'yes'})
    r.say(subprocess.run(['/usr/bin/python3', '-c', 'import sys; sys.path.insert(0, %r)\nfrom bar_panels import desktop; n = desktop.load(); print(n["bar_order"], n["bar_top"])' % (room.LIB + '/lib')],
                         env=r.env, capture_output=True, text=True).stdout.strip() == '[] False', 'nonsense in the file is the usual')
    status.terminate()
    r.say(status.wait(5) == 0, 'slstatus ends cleanly')
finally:
    r.close()
