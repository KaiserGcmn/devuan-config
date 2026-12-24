"""Display, keyboard and lock: what the X server is told, and that it is told again at the next start."""
import json
import os
import re
import time

import room

r = room.Room(262)
xset = lambda: r.do('xset', 'q').stdout
screen = lambda name='eDP-1': json.loads(r.read('screens') or '{}').get(name) or {'mode': '1920x1200', 'rate': '60.00', 'on': name == 'eDP-1'}
size = lambda: screen()['mode']
rate = lambda: tuple(map(int, re.search(r'delay:\s+(\d+)\s+repeat rate:\s+(\d+)', xset()).groups()))
timeout = lambda: int(re.search(r'timeout:\s+(\d+)', xset())[1])
try:
    p = r.page('display')
    r.say(r.shows('Second screen') and r.shows('Only the first'), 'the second screen is offered')
    r.picture('display')
    r.press('row', 'Size')
    r.press('button', '1920 × 1080')
    r.say(r.until(lambda: size() == '1920x1080') and r.shows('Keep this picture?'), 'a new size is tried')
    r.say(r.shows('The old one comes back in 1'), 'it counts')
    r.picture('keep')
    r.press('button', 'Go back')
    r.say(r.until(lambda: size() == '1920x1200') and r.chosen() == {}, 'go back')
    r.press('row', 'Pictures a second')
    r.press('button', '48 Hz')
    r.until(lambda: screen()['rate'] == '48.00')
    r.press('button', 'Keep')
    r.say(size() == '1920x1200' and list(r.chosen()['screens'].values()) == [['1920x1200', '48.00']], 'keep 48 Hz: %s' % r.chosen())
    r.say('dwm-wallpaper resume' in r.read('calls'), 'the wallpaper is fitted')
    r.press('row', 'Screen on HDMI-1')
    r.press('button', 'The same picture')
    r.say(r.until(lambda: screen('HDMI-1')['on']) and size() == screen('HDMI-1')['mode'] == '1920x1080', 'the same picture on both')
    r.press('row', 'Screen on HDMI-1')
    r.press('button', 'To the right')
    r.say(r.until(lambda: screen('HDMI-1').get('pos') == [1920, 0]) and size() == '1920x1200', 'one next to the other')
    r.picture('two')
    r.say(r.until(lambda: not screen('HDMI-1')['on'], 20) and screen()['rate'] == '48.00', 'nobody keeps it: the first picture comes back by itself')
    r.press('row', 'Size')
    r.press('button', '1280 × 720')
    r.until(lambda: size() == '1280x720')
    r.key('Escape')
    r.say(r.until(lambda: p.poll() is not None) and r.until(lambda: size() == '1920x1200'), 'closed before it was kept: the old one comes back')

    p = r.page('display')
    r.press('switch', 'Night light')
    r.say(r.until(lambda: [screen()['ctm'][i] for i in (0, 4, 8)] == [1, 0.807, 0.651]) and r.until(lambda: r.value('switch', 'Night light') is True), 'night light')
    r.press('scale', 'Colour', 0.05)
    r.say(r.until(lambda: screen()['ctm'][8] < 0.5) and r.chosen()['warmth'] < 3000, 'warmer: %s, %s' % (r.chosen().get('warmth'), screen()['ctm'][8]))
    r.press('switch', 'Night light')
    r.say(r.until(lambda: screen()['ctm'][8] == 1), 'and off')
    r.key('Escape')
    r.until(lambda: p.poll() is not None)

    r.page('keyboard')
    r.press('scale', 'Repeat after', 0.2)
    r.press('scale', 'Repeat speed', 0.9)
    r.say(r.until(lambda: rate()[0] < 450 and rate()[1] > 45), 'key repeat follows at once: %s' % (rate(),))
    chosen = rate()
    r.press('switch', 'Left-handed')
    r.say(r.until(lambda: r.chosen().get('mouse_left') is True), 'the mouse settings are kept for the next mouse')
    r.picture('keyboard')
    r.press('row', 'Lock, shut down')
    r.press('row', 'When nobody is here')
    r.press('button', '10 min')
    r.say(r.until(lambda: timeout() == 600) and r.chosen()['lock_after'] == 10, 'lock after 10 minutes')
    r.picture('lock')

    # a new session: the X server has forgotten all of it
    r.do('xset', 'r', 'rate', '660', '25')
    r.do('xset', 's', '0', '0')
    r.do('xrandr', '--output', 'eDP-1', '--auto')
    os.remove(r.home + '/screens-looked')
    keys = r.program('superkeys')
    r.say(r.until(lambda: timeout() == 600 and rate() == chosen and screen()['rate'] == '48.00'), 'superkeys sets it again at the start: %s, %s Hz' % (rate(), screen()['rate']))
    r.press('row', 'When nobody is here')
    r.press('button', 'Never')
    r.say(r.until(lambda: timeout() == 0) and 'lock_after' not in r.chosen(), 'never')
    r.press('row', 'Keyboard and mouse')
    r.press('button', 'Back to the defaults')
    r.say(r.until(lambda: rate() == (660, 25)) and set(r.chosen()) == {'screens', 'warmth'}, 'back to the defaults: %s' % r.chosen())

    # xss-lock starts the locker when the time is over
    r.do('xset', 's', '1', '0')
    lock = r.start(['/usr/bin/xss-lock', '--ignore-sleep', '--', 'touch', r.home + '/locked'], stderr=r.errors)
    r.say(r.until(lambda: os.path.exists(r.home + '/locked'), 6), 'and the time does start the locker')
finally:
    r.close()
