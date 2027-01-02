"""The page Quick settings: what the small window shows, and in which order."""
import sys
import time

import room

sys.path.insert(0, room.LIB + '/lib')
from bar_panels import desktop, page_quick  # noqa: E402

r = room.Room(292)
STAY = 'All settings, in a large window (Super+I)', 'Lock, log out, restart or shut down'
BUTTONS = {'touchpad': 'Touchpad: speed, scrolling, swipes', 'look': 'Appearance: colours, corners, wallpaper', 'shot': 'Screenshot (the Print key too)'}


def end(p):
    p.terminate()
    p.wait(5)
    r.until(lambda: not r.windows() and not r.windows('quick-settings'), 3)


def small(name=None):
    """Opens quick settings: the names of its tiles in their order, the percentages of the sliders, the buttons at the bottom."""
    p = r.program('quick-settings')
    r.until(lambda: r.windows('quick-settings'))
    time.sleep(0.8)
    texts = r.texts()
    # GTK names the tiles in no order: where they stand
    places = sorted((r.ask('text', t)[1::-1], t) for t in texts if t in KNOWN or t.startswith('Power'))
    found = ([t for _, t in places], sum(t.endswith(' %') and t[:-2].isdigit() for t in texts),
             [key for key, tip in BUTTONS.items() if r.ask('tip', tip)], all(r.ask('tip', tip) for tip in STAY))
    if name:
        r.screen(name)
    end(p)
    return found


NAMES = dict(desktop.TILES, wifi='Wi-Fi')
KNOWN = {*NAMES.values(), 'Cable'}
try:
    r.say(set(page_quick.ABOUT) == set(desktop.TILES) and {key for key, *_ in page_quick.BOTTOM} | {'slider ' + key for key, *_ in page_quick.SLIDERS} == set(desktop.PARTS),
          'the page knows every tile and every part')
    usual, sliders, buttons, stay = small('quick-usual')
    r.say(not {'Night light', 'Battery care'} & set(usual) and 'Do not disturb' in usual and stay, 'at the start the usual tiles: %s' % usual)

    p = r.page('quick')
    r.picture('quick-page')
    texts = r.texts()
    care = 'Battery care' in texts
    r.say('Reset all' not in texts and not r.ask('cut') and not r.ask('bare'), 'nothing to take back yet, and every line says what it is')
    r.press('switch', 'Airplane mode')
    r.say(r.until(lambda: r.chosen() == {'tiles_hide': ['air']}), 'a tile is left out: %s' % r.chosen())
    r.press('switch', 'Screenshot')
    r.press('switch', 'Volume')
    r.say(r.until(lambda: sorted(r.chosen().get('quick_hide', [])) == ['shot', 'slider volume']), 'so are a slider and a button: %s' % r.chosen())
    if care:
        r.press('switch', 'Battery care')
        r.say(r.until(lambda: r.chosen().get('tiles_more') == ['care']), 'and one is asked for')
    # the first arrow down of the page belongs to the first tile
    first = [name for name in desktop.TILES if desktop.TILES[name] in r.texts()][:2]
    r.press('tip', 'Further to the back')
    order = r.chosen().get('tiles_order')
    r.say(order is not None and order.index(first[1]) < order.index(first[0]) and sorted(order) == sorted(desktop.TILES), 'the first two change places: %s' % order)
    r.picture('quick-changed')
    end(p)

    now, fewer, left, stay = small('quick-changed-panel')
    wish = [n for n in usual if n != 'Airplane mode'] + ['Battery care'] * care
    wish[:2] = wish[1], wish[0]
    r.say(now == wish, 'quick settings has them in this order: %s' % now)
    r.say(fewer == sliders - 1 and left == [b for b in buttons if b != 'shot'] and stay, 'without the slider and the button: %s %s' % (fewer, left))

    p = r.page('main')
    r.say('Airplane mode' in r.texts() and 'Battery care' not in r.texts(), 'the overview of the settings stays as it is')
    end(p)
    p = r.page('quick')
    r.press('button', 'Reset all')
    r.say(r.until(lambda: r.chosen() == {}) and r.until(lambda: 'Reset all' not in r.texts()), 'one click takes it all back')
    end(p)
    r.say(small()[:3] == (usual, sliders, buttons), 'and quick settings is as it was')

    # everything out
    everything = {'tiles_hide': list(desktop.TILES), 'quick_hide': list(desktop.PARTS)}
    r.write('.config/desktop.json', everything)
    r.say(small('quick-empty') == ([], 0, [], True), 'with everything out the way to the settings and to shutting down is left')
    r.write('.config/desktop.json', {'tiles_hide': ['what', 7], 'tiles_order': ['wifi', 'wifi'], 'tiles_more': 'care', 'quick_hide': [[]]})
    r.say(small()[:3] == (usual, sliders, buttons), 'nonsense in the file changes nothing')
    has = lambda light, **wish: desktop.has_tile({**desktop.DEFAULTS, **wish}, 'night', light)
    r.say([has(True), has(False), has(True, quick_hide=['slider light']), has(True, tiles_more=['night']), has(False, tiles_hide=['night'])] == [False, True, True, True, False],
          'night light has a tile where the brightness has no row, or when it is asked for')
finally:
    r.close()
