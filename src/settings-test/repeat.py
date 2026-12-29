"""The same shortcut again and again: repeat.py [SECONDS BETWEEN THE PRESSES...]; LIB=/folder measures a copy.

Presses the real keys on a hidden display with superkeys and quick-tray, and tells for every press how long it
took until the panel was there, or gone. 'lost' is a press that had no effect before the next one."""
import ctypes as C
import os
import sys
import threading
import time

import room
from watch import Watch

# the name, the keys, and a place in the window: an x, and a y with 300 more below it
KEYS = (('Super', ['Super_L'], 220, 860), ('Super+N', ['Super_L', 'n'], 220, 860), ('Super+I', ['Super_L', 'i'], 960, 400))
PRESSES, FINGER = 10, 0.05          # seconds that a key is down
HIGH = 1160                         # above the tray buttons
gaps = [float(a) for a in sys.argv[1:]] or [0.15, 0.25, 0.4]


class Fingers(threading.Thread):
    def __init__(self, display, keys, gap):
        super().__init__()
        self.x, self.test = C.CDLL('libX11.so.6'), C.CDLL('libXtst.so.6')
        self.x.XOpenDisplay.restype, self.x.XStringToKeysym.restype = C.c_void_p, C.c_ulong
        self.d = C.c_void_p(self.x.XOpenDisplay(display.encode()))
        self.codes = [self.x.XKeysymToKeycode(self.d, C.c_ulong(self.x.XStringToKeysym(k.encode()))) for k in keys]
        self.gap, self.presses = gap, []

    def keys(self, codes, down):
        for code in codes:
            self.test.XTestFakeKeyEvent(self.d, code, down, C.c_ulong(0))
            self.x.XFlush(self.d)
            time.sleep(FINGER / 2 if down and code != codes[-1] else 0)     # Super first, then the letter

    def run(self):
        following = time.monotonic() + 0.1
        for _ in range(PRESSES):
            time.sleep(max(0, following - time.monotonic()))
            following += self.gap
            self.keys(self.codes, 1)
            down = time.monotonic()
            time.sleep(FINGER)
            # Super alone acts when it is let go, the others when they go down
            self.presses.append(time.monotonic() if len(self.codes) == 1 else down)
            self.keys(self.codes[::-1], 0)


def measure(r, name, keys, middle, top, gap):
    watch, fingers = Watch(r.env['DISPLAY'], middle, HIGH), Fingers(r.env['DISPLAY'], keys, gap)
    line = len(watch.before) // HIGH
    rows = [slice(y * line, (y + 1) * line) for y in range(top, top + 300, 10)]
    there, changes, end = False, [], time.monotonic() + gap * PRESSES + 1.2
    fingers.start()
    while time.monotonic() < end:
        now = watch.look()
        if (sum(now[row] != watch.before[row] for row in rows) > len(rows) / 2) != there:
            there = not there
            changes.append((time.monotonic(), there))
        time.sleep(0.0005)
    fingers.join()
    took = []
    for at, following in zip(fingers.presses, fingers.presses[1:] + [end]):
        hit = [t for t, state in changes if at <= t < following and state == (len(took) % 2 == 0)]
        took.append('%4.0f' % (1000 * (hit[0] - at)) if hit else 'lost')
    print('%-8s every %.2f s, ms: open %s | close %s%s' % (name, gap, ' '.join(took[::2]), ' '.join(took[1::2]),
                                                           '   STAYS OPEN' if there else ''), flush=True)
    if there:
        r.key('Escape')
    return took.count('lost') == 0 and not there


if __name__ == '__main__':
    r = room.Room(int(os.environ.get('ROOM', 269)))
    r.env['DBUS_SYSTEM_BUS_ADDRESS'] = 'unix:path=/nonexistent'     # quick-tray must not become the pairing agent here
    notes = open(r.home + '/notes', 'w+')
    try:
        for name in 'quick-tray', 'superkeys':
            r.start([room.LIB + '/bin/' + name], stderr=notes)
        r.until(lambda: os.path.exists(r.env['XDG_RUNTIME_DIR'] + '/bar-panels'))
        time.sleep(1.5)
        for keys in KEYS:
            for gap in gaps:
                measure(r, *keys, gap)
                time.sleep(1)
        notes.seek(0)               # there is no NetworkManager and so on here
        print(''.join(line for line in notes if 'Could not connect: No such file' not in line), end='')
    finally:
        r.close()
