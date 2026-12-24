"""Saved networks, with a made one: it is changed and forgotten through the window. The others are not touched."""
import subprocess

import room

NAME = 'settings-test'
field = lambda name: subprocess.run(['nmcli', '-g', name, 'connection', 'show', NAME], capture_output=True, text=True).stdout.strip()
r = room.Room(266)
try:
    subprocess.run(['nmcli', 'connection', 'add', 'type', 'wifi', 'con-name', NAME, 'ssid', NAME, 'autoconnect', 'no'], check=True, stdout=subprocess.DEVNULL)
    r.page('wifi')
    r.say(r.press('row', NAME) and r.shows('Connect by itself'), 'a saved network opens')
    r.press('button', 'Connect by itself')
    r.say(r.until(lambda: field('connection.autoconnect') == 'yes'), 'it may connect by itself')
    r.press('button', 'Forget')
    if not r.shows('Forget it and its password'):       # a network that was just found moved the list under the click
        r.press('button', 'Forget')
    r.say(r.shows('Forget it and its password') and field('connection.id') == NAME, 'it asks first')
    r.press('button', 'Forget it and its password')
    r.say(r.until(lambda: field('connection.id') == '') and r.until(lambda: NAME not in r.texts()), 'then it is gone')
finally:
    if field('connection.id'):
        subprocess.run(['nmcli', 'connection', 'delete', NAME], stdout=subprocess.DEVNULL)
    r.close()
