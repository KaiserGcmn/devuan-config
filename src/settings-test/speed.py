"""How soon the panels are seen: speed.py [ROUNDS]; LIB=/folder measures a copy with bin/ and lib/.

Looks at the picture on the screen, from outside: how long after the call something of the panel is there, how
long until all of it is, and in how many pictures it came. The panels are asked for directly, as the tray, the
Super key and dwm do it. On a hidden display, with a waiting process of its own."""
import os
import statistics
import subprocess
import sys
import time

import room
from watch import Watch

# what is asked for, and an x in it, beside the running clock (r.side() turns the first ones round when they are at the left end)
WINDOWS = ((['quick-settings', '(Super)'], 1600),      # told of it when the key went down, 90 ms before
           (['quick-settings'], 1600), (['notif-center'], 1720), (['bar-panel', 'time', '1700'], 1560),
           (['bar-panel', 'date', '1500'], 1500), (['bar-panel', 'cpu', '1000'], 1000), (['bar-panel', 'bat', '1500'], 1500),
           (['settings'], 960))
rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 5
r = room.Room(int(os.environ.get('ROOM', 268)))
SOCKET = r.env['XDG_RUNTIME_DIR'] + '/bar-panels'
r.write('.local/state/notification-center/history.json',
        [{'app': 'Program %d' % (i % 3), 'id': i + 1, 't': time.time() - 4000 * (9 - i), 'urgency': 'NORMAL',
          'summary': 'Notification %d' % i, 'body': 'The text of this notification, long enough for two lines of it.'} for i in range(9)])
sys.path.insert(0, room.LIB + '/lib')


def measure(args, middle):
    keeper = subprocess.Popen([room.LIB + '/bin/quick-settings', '--ready'], env=r.env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=r.errors)
    r.until(lambda: os.path.exists(SOCKET))
    time.sleep(0.4)
    watch = Watch(r.env['DISPLAY'], middle if args[0] in ('bar-panel', 'settings') else r.side(middle))
    subprocess.Popen([sys.executable, '-c', ASK % (room.LIB + '/lib', args)], env=r.env)
    seen = watch.run(1.2)
    with open(r.home + '/began') as f:
        began = float(f.read())
    keeper.terminate()
    keeper.wait(5)
    return watch.result(began, seen)


ASK = '''
import os, sys, time
sys.path.insert(0, %r)
from bar_panels import ready
args = %r
if args[1:] == ['(Super)']:
    ready.soon(); time.sleep(0.09); del args[1]
open(os.environ['HOME'] + '/began', 'w').write(repr(time.monotonic()))
ready.ask(args[0], args[1:])
'''
if __name__ == '__main__':
    try:
        print('%-22s %7s %7s   ms (median of %d); pictures' % ('', 'first', 'whole', rounds))
        for args, middle in WINDOWS:
            results = [measure(args, middle) for _ in range(rounds)]
            print('%-22s %7.0f %7.0f   %d' % ((' '.join(args[:2]),) + tuple(statistics.median(c) for c in zip(*results))), flush=True)
    finally:
        r.close()
