"""The size of the bar, its text and its symbols: used by dwm at once and when it starts. The windows, the two buttons, the icons
of other programs and the panels go with it. t_barsize.py tries the page. Needs a dwm that has it."""
import os
import re
import subprocess
import sys
import time

import room

sys.path.insert(0, room.LIB + '/lib')
r = room.Room(297)
ICON = '''
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GdkPixbuf, Gtk
def picture(icon, size):
    p = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, size, size)
    p.fill(0xff00ffff)
    icon.set_from_pixbuf(p)
    return True
i = Gtk.StatusIcon()
i.connect('size-changed', picture)
picture(i, 16)
Gtk.main()
'''
WISH = '''
import sys
sys.path.insert(0, %r)
from bar_panels import desktop, tagline
now = desktop.load()
print(tagline.height(*(now[key] for key in tagline.SIZES)))
''' % (room.LIB + '/lib')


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


bar = lambda: next(g for g in map(geometry, r.do('xdotool', 'search', '--onlyvisible', '--class', '^dwm$').stdout.split()) if g[3] < 60)
tiled = lambda: geometry(r.do('xdotool', 'search', '--name', '^tiled$').stdout.split()[0])
ends = lambda: sum(tiled()[i] for i in (1, 3))
buttons = lambda: next((g for g in map(geometry, r.windows('quick-settings')) if g[2] < 200), None)
counted = lambda: int(subprocess.run(['/usr/bin/python3', '-c', WISH], env=r.env, capture_output=True, text=True).stdout)


def pink():
    """The icon of the other program: (left, upper, right, lower) of its colour."""
    image = r.screen('bar').crop((1700, 1100, 1920, 1200)).convert('RGB')
    spots = [(x, y) for x in range(image.width) for y in range(image.height) if image.getpixel((x, y)) == (255, 0, 255)]
    return spots and (min(x for x, _ in spots) + 1700, min(y for _, y in spots) + 1100, max(x for x, _ in spots) + 1701, max(y for _, y in spots) + 1101)


def save(**what):
    subprocess.run(['/usr/bin/python3', '-c', 'import sys; sys.path.insert(0, %r)\nfrom bar_panels import desktop; desktop.save(**%r)' % (room.LIB + '/lib', what)], env=r.env)


try:
    dwm()
    r.do('xsetroot', '-name', 'DND|CPU  12%|RAM  38%|BAT [▰▰▰▰▱]  80% ↑|DATE 24.12.2026|TIME 14:19:55')
    r.start(['urxvt', '-T', 'tiled', '-e', 'sleep', '1000'], stderr=subprocess.DEVNULL)
    r.start(['/usr/bin/python3', '-c', ICON], env=r.env, stderr=subprocess.DEVNULL)
    r.start([room.LIB + '/bin/quick-tray'], env=dict(r.env, DBUS_SYSTEM_BUS_ADDRESS='unix:path=/nonexistent'), stderr=subprocess.DEVNULL)
    r.until(buttons, 15)
    r.until(pink)
    usual = bar(), buttons(), tiled()
    r.say(usual[0][3] == counted() == 28 and usual[1][2:] == (58, 28), 'as it was: %s %s' % usual[:2])

    # ---- every size: dwm and the settings count the same height, and all follow
    for height, text, symbols in ((0, 8, 12), (0, 12, 32), (0, 20, 16), (20, 12, 16), (48, 9, 30), (56, 24, 32), (33, 13, 18)):
        save(bar_height=height, bar_text=text, bar_symbols=symbols)
        high = counted()
        good = r.until(lambda: bar() == (bar()[0], 1200 - high, bar()[2], high), 3) and r.until(lambda: buttons() == (4, 1200 - high, 2 * high + 2, high), 3)
        r.say(good and high >= height and 0 <= 1200 - high - ends() < 27 and bar()[0] == 2 * high + 6,
              '%d px, %d pt, symbols of %d px: %s %s %s' % (height, text, symbols, bar(), buttons(), tiled()))
        icon = min(high, symbols + 12)
        r.say(r.until(lambda: pink() and pink()[3] - pink()[1] <= icon and abs(pink()[1] + pink()[3] - 2400 + high) <= 1, 3), 'the icon of another program, in the middle: %s' % (pink(),))
    dwm()
    r.say(r.until(lambda: bar()[3] == counted() == 33), 'it is there when dwm starts')
    r.say(r.until(lambda: buttons() == (4, 1167, 68, 33), 8), 'and the buttons: %s' % (buttons(),))
    r.click(16, 1185)
    panel = lambda: [g for g in map(geometry, r.windows('quick-settings')) if g[2] > 300]
    r.say(r.until(lambda: panel() and sum(panel()[0][i] for i in (1, 3)) == 1167), 'quick settings stand on it: %s' % panel())
    r.key('Escape')
    save(bar_height=0, bar_text=12, bar_symbols=16)
    r.say(r.until(lambda: (bar(), buttons(), tiled()) == usual) and not os.path.exists(r.config + '/dwm-tags.conf') and r.chosen() == {}, 'and all as it was')

    # ---- nonsense
    with open(r.config + '/dwm-tags.conf', 'w') as f:
        f.write('bar height 9999\nbar height -4\nbar height\nbar text 0\nbar text x\nbar text 500\nbar symbols 0\nbar symbols 900\nbar\n')
    r.do('xprop', '-root', '-f', '_APPEARANCE_CHANGED', '32c', '-set', '_APPEARANCE_CHANGED', '5')
    time.sleep(0.4)
    r.say((bar(), buttons(), tiled()) == usual, 'nonsense in the file changes nothing')
finally:
    r.close()
