"""The small panel, which shares its pages with the window, and the look."""
import json
import time

import room

r = room.Room(265)
panel = lambda: r.windows('quick-settings') + r.windows('bar-panel')
try:
    for name, text in (('main', 'Airplane mode'), ('wifi', 'More Wi-Fi settings'), ('bluetooth', 'Bluetooth'), ('sound', 'Null Output'),
                       ('input', 'Sound input'), ('power', 'Battery care'), ('touchpad', 'Tap to click'), ('session', 'Log out')):
        p = r.program('quick-settings', *[name] * (name != 'main'))
        good = r.until(panel) and r.shows(text)
        extra = [t for t in r.texts() if t in ('Saved networks', 'Lock by itself', 'Low battery', 'Effects')]
        r.key('Escape')
        if p.poll() is None:
            r.key('Escape')
        r.say(good and not extra and r.until(lambda: p.poll() is not None, 3), 'panel: %s opens and closes %s' % (name, extra or ''))
    p = r.program('bar-panel', 'bat', '1500')
    r.say(r.until(panel) and r.shows('Battery care'), 'the battery of the bar')
    r.key('Escape')
    r.until(lambda: p.poll() is not None)

    # opened by itself, without the waiting process
    p = r.program('notif-center')
    left = min(r.side(1200), r.side(1920))
    seen = lambda: (r.screen('notifications').convert('L').crop((left, 0, left + 720, 1168)).point(lambda v: 255 * (v > 25)).getbbox() or (0, 1168))[1]
    r.say(r.until(lambda: r.windows('notif-center')) and r.until(lambda: 700 < seen() < 1000), 'the notifications have room for their list: from %d' % seen())
    p.terminate()
    r.until(lambda: p.poll() is not None)

    p = r.program('quick-settings')
    r.until(panel)
    r.say(r.shows('Airplane mode'), 'the panel again')
    r.do('dwm-dnd', 'off')
    p.terminate()
    r.until(lambda: p.poll() is not None)

    before = json.loads(r.read('.config/appearance/settings.json'))
    p = r.page('appearance')
    r.say(r.shows('Known palettes'), 'the themes are there')
    r.tap(520, 575)             # Nord; the cards are drawn, they have no labels
    r.say(r.shows('Only shown here so far'), 'a theme is shown')
    r.press('button', 'Apply')
    look = lambda: json.loads(r.read('.config/appearance/settings.json'))
    r.say(r.until(lambda: look()['background'] == '#2e3440'), 'Apply')
    r.picture('nord')
    r.until(lambda: 'Applying…' not in r.texts(), 15)
    r.press('button', 'Undo')
    r.say(r.until(lambda: look() == before, 15), 'Undo')
    r.key('alt+2')
    r.program('settings', 'about').wait(8)
    # It starts itself again there, without the ear of this test.
    r.say(r.until(lambda: r.windows()) and p.poll() is None, 'on another workspace the same program shows up there')
    time.sleep(1)
    r.picture('other-workspace')
finally:
    r.close()
