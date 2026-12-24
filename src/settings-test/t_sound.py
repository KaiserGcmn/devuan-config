"""Sound and notifications: programs that play, effects, where pop-ups appear and which stay away."""
import re
import subprocess
import time

import room

r = room.Room(261)


def popups():
    """The places of the notification windows."""
    found = [r.do('xdotool', 'getwindowgeometry', '--shell', w).stdout for w in r.do('xdotool', 'search', '--onlyvisible', '--class', 'Dunst').stdout.split()]
    return [(int(re.search(r'X=(\d+)', g)[1]), int(re.search(r'Y=(\d+)', g)[1]), int(re.search(r'HEIGHT=(\d+)', g)[1])) for g in found]


def notify(app, urgency='normal'):
    r.do('dunstctl', 'close-all')
    r.until(lambda: not popups(), 3)
    r.do('notify-send', '-a', app, '-u', urgency, 'Hello', 'there')
    return r.until(popups, 1.5)


try:
    r.until(lambda: r.do('dunstctl', 'is-paused').stdout.strip() == 'false')
    r.page('sound')
    r.say(r.shows('No program plays anything now.'), 'nothing plays')
    tone = r.start(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=440:duration=60', '-f', 'pulse', '-name', 'Player', 'x'],
                   stderr=subprocess.DEVNULL)
    r.say(r.shows('Player'), 'a program that plays appears by itself')
    inputs = lambda: r.do('pactl', 'list', 'sink-inputs').stdout
    r.press('scale', 'Player', 0.4)
    r.until(lambda: r.value('scale', 'Player') < 60)
    level = lambda: int(re.search(r'Volume:.*?(\d+)%', inputs())[1])
    r.say(r.until(lambda: 30 <= level() <= 50), 'its slider changes only its volume: %d %%' % level())
    r.say('100%' in r.do('pactl', 'get-sink-volume', '@DEFAULT_SINK@').stdout, 'the volume of the speakers stays')
    r.picture('player')
    tone.terminate()
    r.say(r.shows('No program plays anything now.'), 'it goes away when it ends')
    r.press('switch', 'Volume keys')
    r.say(r.value('switch', 'Volume keys') is False and r.until(lambda: r.do('ls', r.config + '/effect-sounds-off').stdout == 'Volume\n'), 'effects can be turned off')
    r.press('switch', 'Volume keys')
    r.say(r.until(lambda: r.do('ls', r.config + '/effect-sounds-off').stdout == ''), 'and on')

    r.press('row', 'Notifications')
    r.say(r.shows('Do not disturb'), 'the list on the left opens a page')
    r.say(notify('Ferdium') and popups()[0][0] > 1400 and popups()[0][1] < 60, 'a pop-up appears at the top right: %s' % popups())
    r.press('row', 'Place')
    r.press('button', 'Bottom left')
    r.say(r.until(lambda: popups() and popups()[0][0] < 60 and popups()[0][1] > 600), 'the chosen place is shown at once: %s' % popups())
    x, y, high = popups()[0]
    r.say(y + high <= 1200 - 28, 'and it does not cover the bar')
    r.press('button', '15 s')
    conf = lambda: r.read('.config/dunst/dunstrc.d/95-settings.conf')
    r.say(r.until(lambda: 'timeout = 15s' in conf()) and r.chosen() == {'popup_place': 'bottom-left', 'popup_time': 15}, 'they stay longer')
    r.picture('notifications')
    r.press('switch', 'Discord (beta)')
    r.until(lambda: 'quiet-1' in conf())
    r.say(not notify('Discord (beta)'), 'a quiet program does not pop up')
    r.say(notify('Discord (beta)', 'critical'), 'but its alerts do')
    r.say(notify('Ferdium'), 'other programs do')
    r.press('switch', 'Discord (beta)')
    r.press('button', '8 s')
    r.press('row', 'Place')
    r.press('button', 'Top right')
    r.say(r.until(lambda: conf() == '' and r.chosen() == {}), 'back at the defaults nothing is left behind: %s' % r.chosen())
    r.say(notify('Discord (beta)') and popups()[0][0] > 1400, 'and all is as before')
    r.press('switch', 'Do not disturb')
    r.say(r.until(lambda: r.do('dunstctl', 'get-pause-level').stdout.strip() == '60') and r.until(lambda: r.value('switch', 'Do not disturb') is True), 'do not disturb')
    r.press('switch', 'Do not disturb')
    r.say(r.until(lambda: r.do('dunstctl', 'get-pause-level').stdout.strip() == '0') and r.until(lambda: r.value('switch', 'Do not disturb') is False), 'and back')
finally:
    r.close()
