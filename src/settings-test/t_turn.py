"""Turning the picture, the black and white of a television, and the screen that goes off by itself: what xrandr and the X server
are told, and that they are told it again at the next start. xrandr is a stand-in."""
import json
import os
import re

import room

r = room.Room(305)
screen = lambda name='eDP-1': json.loads(r.read('screens') or '{}').get(name, {})
again = lambda: r.do('/usr/bin/python3', '-c', 'import sys; sys.path.insert(0, %r); from bar_panels import desktop; desktop.apply()' % (room.LIB + '/lib'))


# The hidden display cannot switch a screen off, so this part of xset is a stand-in.
with open(r.home + '/bin/xset', 'w') as f:
    f.write('''#!/bin/sh
case "$1" in
  -dpms) rm -f ~/dpms;;
  dpms) echo "$2 $3 $4" >~/dpms;;
  q) /usr/bin/xset q; set -- $(cat ~/dpms 2>/dev/null)
     echo "  Standby: ${1:-0}    Suspend: ${2:-0}    Off: ${3:-0}"; [ $# = 0 ] && echo "  DPMS is Disabled" || echo "  DPMS is Enabled";;
  *) exec /usr/bin/xset "$@";;
esac
''')
os.chmod(r.home + '/bin/xset', 0o755)


def power():
    text = r.do('xset', 'q').stdout
    times = re.search(r'Standby: (\d+)\s+Suspend: (\d+)\s+Off: (\d+)', text)
    return 'DPMS is Enabled' in text and tuple(map(int, times.groups()))


try:
    r.do('xset', '-dpms')
    r.page('display')
    r.press('row', 'Turned')
    r.press('button', 'To the right')
    r.say(r.until(lambda: screen().get('turn') == 'right') and r.shows('Keep this picture?'), 'the picture is turned, and it is asked')
    r.press('button', 'Go back')
    r.say(r.until(lambda: screen().get('turn') == 'normal') and not r.chosen().get('screens'), 'back again')
    r.press('row', 'Turned')
    r.press('button', 'Upside down')
    r.until(lambda: screen().get('turn') == 'inverted')
    r.press('button', 'Keep')
    r.say(list(r.chosen()['screens'].values()) == [['1920x1200', '60.00', 'inverted']], 'kept: %s' % r.chosen())
    r.do('xrandr', '--output', 'eDP-1', '--rotate', 'normal')
    again()
    r.say(screen()['turn'] == 'inverted', 'turned again at the next start')
    r.say('Black and white' not in r.texts(), 'the built-in screen needs no black and white')
    r.press('row', 'Screen on HDMI-1')
    r.press('button', 'To the right')
    r.until(lambda: screen('HDMI-1')['on'])
    r.press('button', 'Keep')
    r.press('row', 'Black and white')
    r.picture('range')
    r.press('button', 'Television')
    r.say(r.until(lambda: screen('HDMI-1').get('range') == 'Limited 16:235') and len(r.chosen()['screen_range']) == 1, 'limited for the television')
    r.do('xrandr', '--output', 'HDMI-1', '--set', 'Broadcast RGB', 'Automatic')
    again()
    r.say(screen('HDMI-1')['range'] == 'Limited 16:235', 'again at the next start')

    r.press('row', 'Screen off when nobody is here')
    r.press('button', '5 min')
    r.say(r.until(lambda: power() == (300, 300, 300)) and r.chosen()['screen_off'] == 5, 'the screen goes off after 5 minutes: %s' % (power(),))
    r.do('xset', '-dpms')
    again()
    r.say(power() == (300, 300, 300), 'and after the next start')
    r.press('row', 'Screen off when nobody is here')
    r.press('button', 'Never')
    r.say(r.until(lambda: power() is False), 'never again')
finally:
    r.close()
