"""The size of the bar, its text and its symbols on the Bar page: three sliders, and the bar and the notifications follow
them. t_height.py tries what stands in and at the bar. Needs a dwm that has it."""
import re
import subprocess
import time

import room

r = room.Room(298)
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
counted = lambda: int(subprocess.run(['/usr/bin/python3', '-c', WISH], env=r.env, capture_output=True, text=True).stdout)
offset = lambda: re.findall(r'origin = (.*)\n *offset = (.*)', r.read('.config/dunst/dunstrc.d/95-settings.conf'))
try:
    dwm()
    r.do('xsetroot', '-name', 'CPU  12%|RAM  38%|DATE 24.12.2026|TIME 14:19:55')
    r.start(['urxvt', '-T', 'tiled', '-e', 'sleep', '1000'], stderr=subprocess.DEVNULL)
    r.until(lambda: r.do('xdotool', 'search', '--name', '^tiled$').stdout)
    time.sleep(0.3)
    usual = bar(), tiled()
    r.page('bar')
    r.say(r.value('scale', 'Height') == 28 and r.value('scale', 'Text') == 12 and r.value('scale', 'Symbols') == 16, 'the page shows them')
    r.press('scale', 'Text', 0.6)
    points = round(r.value('scale', 'Text'))
    r.say(r.until(lambda: r.chosen().get('bar_text') == points) and r.until(lambda: bar()[3] == counted() > 30), 'the text: %s pt, the bar follows: %s' % (points, bar()))
    r.say(round(r.value('scale', 'Height')) == bar()[3] and 'bar_height' not in r.chosen() and '%d px' % bar()[3] in r.texts(), 'the height shows what the bar has')
    r.press('scale', 'Height', 0.01)
    least = counted()
    r.say(r.until(lambda: bar()[3] == least) and least < 40 and r.value('scale', 'Height') == least, 'never lower than the text: %s' % least)
    r.press('scale', 'Height', 0.9)
    r.say(r.until(lambda: bar()[3] == r.chosen().get('bar_height') == round(r.value('scale', 'Height'))) and bar()[3] > 48, 'high: %s' % (bar(),))
    r.press('scale', 'Symbols', 0.5)
    r.say(r.until(lambda: r.chosen().get('bar_symbols') in (20, 22, 24)) and '%d px' % r.chosen()['bar_symbols'] in r.texts(), 'the symbols, in steps of two: %s' % r.chosen())
    r.picture('size')
    r.press('button', 'Top')
    high = counted()
    r.say(r.until(lambda: bar()[1] == 0 and tiled()[1] == high) and offset() == [('top-right', '(16, %d)' % (16 + high))], 'at the upper edge: %s %s %s' % (bar(), tiled(), offset()))
    r.press('scale', 'Height', 0.5)
    r.say(r.until(lambda: bar()[3] == counted() < high) and r.until(lambda: offset() == [('top-right', '(16, %d)' % (16 + counted()))]), 'the notifications follow: %s' % offset())
    r.press('button', 'Bottom')
    r.press('button', 'Usual size')
    r.say(r.until(lambda: r.chosen() == {}) and r.until(lambda: (bar(), tiled()) == usual) and not offset(), 'the usual size: %s %s' % (r.chosen(), bar()))
    r.say(r.value('scale', 'Height') == 28 and r.value('scale', 'Text') == 12, 'on the page too')

finally:
    r.close()
