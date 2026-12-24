"""Zoom, mirror and size of the window changed very often. Intel's video driver crashed here on 2026-12-23,
about once in five starts, until the sinks no longer kept their last picture, and once in twelve until 2026-12-24, when
preview.py replaced gtksink. Takes 40 seconds."""
import random

from desk import *

desk = Desk(239)
random.seed(1)
try:
    starts = gone = turns = 0
    end = time.monotonic() + 36
    while time.monotonic() < end:
        starts += 1
        other, p = None, desk.camera(0.9)
        for step in range(10):
            turns += 1
            x, y = random.randint(50, 800), random.randint(350, 800)
            desk.do('xdotool', 'mousemove', str(x), str(y), 'click', '--repeat', '6', '--delay', '9', random.choice('445'), 'key', 'm',
                    'click', '--repeat', '3', '--delay', '15', random.choice('45'), 'key', *random.choice((('m', '0'), ('m', 'm'), ('plus', 'm'))))
            if step in (2, 6):          # half of the screen
                other = desk.start(['/usr/bin/xterm'], stderr=subprocess.DEVNULL)
            if step in (4, 8):
                desk.running.remove(other)
                other.terminate()
                other.wait()
            if p.poll() is not None:
                gone += 1
                break
        else:
            desk.check('start %d: it still runs, with a picture' % starts, desk.wait(lambda q: q.get('on') and q['page'] == 'view', 3))
            desk.end(p)
    desk.check('%d starts, %d rounds: no crash' % (starts, turns), not gone, gone)
finally:
    desk.close()
