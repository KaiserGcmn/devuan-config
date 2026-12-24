"""Pictures of the pages, to look at: SHOTS=/some/folder tour.py NUMBER [PAGE...]"""
import sys
import time

import room

number, *pages = sys.argv[1:]
r = room.Room(int(number))
try:
    r.page(pages[0])
    for name in pages:
        r.program('settings', name).wait(8)
        time.sleep(0.9)
        r.picture('%s' % name)
        r.do('xdotool', 'mousemove', '1200', '700', 'click', '--repeat', '40', '--delay', '5', '5')
        time.sleep(0.4)
        r.picture('%s-end' % name)
finally:
    r.close()
