"""Default programs, trash, search, the helpers and the saved networks (nothing is forgotten here)."""
import os
import time

import room

r = room.Room(263)
apps = lambda kind: r.do('xdg-mime', 'query', 'default', kind).stdout.strip()
try:
    for name in ('one', 'two'):
        with open('%s/%s' % (r.home, name), 'w') as f:
            f.write('x' * 5000)
        r.do('gio', 'trash', '%s/%s' % (r.home, name))
    p = r.page('programs')
    before = apps('video/mp4'), apps('video/x-matroska'), apps('audio/mpeg')
    r.press('row', 'Videos')
    r.picture('videos')
    r.press('button', 'mpv Media Player')
    r.say(r.until(lambda: apps('video/mp4') == 'mpv.desktop') and apps('video/x-matroska') == 'mpv.desktop', 'videos open in mpv, all kinds of them')
    r.say(apps('audio/mpeg') == before[2] and apps('application/pdf') != 'mpv.desktop', 'and nothing else does')
    r.press('row', 'Videos')
    r.press('button', 'VLC media player')
    r.say(r.until(lambda: apps('video/mp4') == before[0]), 'and back')

    r.press('row', 'Storage')
    r.say(r.shows('2 things, 10 kB'), 'the trash is counted')
    r.say(r.shows('.config'), 'the folders are counted')
    r.press('button', 'Empty the trash')
    trash = r.home + '/.local/share/Trash/files'
    r.say(r.shows('Delete for good') and len(os.listdir(trash)) == 2, 'it asks first')
    r.picture('trash')
    r.say('xdg-open' not in r.read('calls'), 'a button is not a click on its row')
    r.press('button', 'Delete for good')
    r.say(r.until(lambda: not os.listdir(trash)) and r.shows('Empty'), 'then it is empty')

    r.press('entry', 'Search')
    r.do('xdotool', 'type', 'night')
    r.say(r.shows('Night light'), 'search finds a setting')
    r.picture('search')
    r.key('Return')
    r.say(r.shows('Brightness'), 'Return opens its page')
    r.press('entry', 'Search')
    r.do('xdotool', 'type', 'qqq')
    r.say(r.shows('Nothing found'), 'nothing found')
    r.key('Escape')
    r.say(r.until(lambda: 'Overview' in r.texts()) and p.poll() is None, 'Esc clears the search first')

    r.press('row', 'About')
    r.say(r.shows('1 of 2 run'), 'a helper that ended is told')
    r.press('row', '1 of 2 run')
    r.press('button', 'Start again')
    r.say(r.until(lambda: 'dwm-services restart dunst' in r.read('calls')), 'and can be started again')

    r.press('row', 'Wi-Fi, cable')
    r.say(r.shows('Saved networks'), 'the saved networks')
    r.key('Escape')
    r.say(r.until(lambda: p.poll() == 0), 'Esc closes the window')
finally:
    r.close()
