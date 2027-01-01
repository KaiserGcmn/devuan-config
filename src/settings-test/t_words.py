"""Every page and every setting says what it is for, and the text is never cut, however wide the window is.
Each page can be moved to its end."""
import os
import sys

import room

sys.path.insert(0, room.LIB + '/lib')
from bar_panels import settings     # noqa: E402

NAMES_ENOUGH = {'Discord (beta)', 'Ferdium', 'From', 'Until'}        # programs, and the hours below a switch that has the words
r = room.Room(314)
try:
    r.page('main')
    window = r.windows()[0]
    for width in '1000', '1900', '600':
        r.do('xdotool', 'windowsize', window, width, '900')
        cut, bare, short, silent = {}, {}, {}, []
        for name, _, _ in settings.PAGES:
            r.program('settings', name).wait(8)
            r.until(lambda: settings.ABOUT.get(name, 'The colours and shapes')[:22] in ' '.join(r.texts()), 3) or silent.append(name)
            r.until(lambda: not r.ask('cut'), 1)            # the new page is laid out with the next picture
            cut[name], bare[name] = r.ask('cut'), [t for t in r.ask('bare') if t not in NAMES_ENOUGH]
            short[name] = r.ask('below')
            if os.environ.get('SHORT') and width == '1000':
                print(name, r.ask('short'))
        found = lambda some: {name: texts for name, texts in some.items() if texts}
        r.say(not silent, '%s px: each page says what it is for %s' % (width, silent or ''))
        r.say(not found(cut), '%s px: no text is cut %s' % (width, found(cut) or ''))
        r.say(not found(short), '%s px: each page goes to its end %s' % (width, found(short) or ''))
        r.say(not found(bare), '%s px: each setting has its words %s' % (width, found(bare) or ''))
finally:
    r.close()
