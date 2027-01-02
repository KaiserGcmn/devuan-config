"""The groups in the list of the settings window: their titles, every page with the keyboard, and the search."""
import sys

import room

sys.path.insert(0, room.LIB + '/lib')
r = room.Room(294)
from bar_panels import settings  # noqa: E402

TITLES = [group for group, _ in settings.GROUPS if group]
try:
    known = {name for name, _, _ in settings.PAGES}
    r.say({page for page, _, _ in settings.FIND} <= known and len(known) == len(settings.PAGES), 'the search leads to pages that are there')
    r.page('main')
    seen = r.texts()
    r.say(all(title in seen for title in TITLES), 'the titles: %s' % ', '.join(TITLES))
    r.press('row', 'Overview')
    r.do('xdotool', 'mousemove', '900', '300')
    r.tap(110, 122)
    passed = []
    for name, title, _ in settings.PAGES[1:]:
        r.key('Down')
        passed.append(r.until(lambda: r.texts().count(title) >= 2, 2))      # in the list and above the page
    r.say(all(passed), 'the arrow goes through all %d pages, past the titles' % len(settings.PAGES))
    # the rows of a page: what is needed most first, and what belongs together in one part
    for page, rows in (('bluetooth', ('Add a device', 'This computer', 'Others can find it')),
                       ('sound', ('Output', 'Test the speakers', 'Input', 'Programs', 'Effects', 'Volume keys')),
                       ('bar', ('Place of the bar', 'Date and time', 'Numbers of the workspaces', 'Logos', 'Colours of the logos')),
                       ('quick', ('Tiles', 'Wi-Fi or cable', 'Bluetooth', 'Sliders', 'Volume', 'Line at the bottom', 'Appearance', 'Screenshot')),
                       ('power', ('Auto', 'Ultra saver', 'Battery', 'Battery care', 'Low battery')),
                       ('touchpad', ('Pointer', 'Same speed always', 'Clicks', 'Tap to click', 'Left-handed', 'Scrolling', 'Natural scrolling', 'Scroll at the edge',
                                     'Off by itself', 'Rests while you type', 'Swipes', 'Swipe length'))):
        r.program('settings', page).wait(8)
        r.until(lambda: rows[-1] in r.texts())
        texts = r.texts()
        places = [max(i for i, text in enumerate(texts) if text == row) if row in texts else -1 for row in rows if row in texts or row != 'Test the speakers']
        r.say(-1 not in places and places == sorted(places), 'the order of %s %s' % (page, '' if -1 not in places and places == sorted(places) else places))
    r.key('ctrl+f')
    r.do('xdotool', 'type', 'night')
    # GTK takes the hidden list for shown, so look: below the few results there is nothing in its place.
    empty = lambda: max(max(v) for v in r.picture('search').crop((14, 420, 210, 890)).getdata()) < 60
    r.say(r.until(lambda: 'Night light' in r.texts()) and r.until(empty), 'the search shows only what it finds')
    r.key('Return')
    r.say(r.until(lambda: not empty()) and r.until(lambda: r.texts().count('Display') >= 2), 'and the groups are back after it')
    r.do('xdotool', 'windowsize', r.windows()[0], '600', '900')
    r.say(r.until(lambda: not any(title in r.texts() for title in TITLES)), 'no titles where the list shows only icons')
    r.do('xdotool', 'windowsize', r.windows()[0], '1000', '900')
    r.say(r.until(lambda: all(title in r.texts() for title in TITLES)), 'wide again: they are back')
finally:
    r.close()
