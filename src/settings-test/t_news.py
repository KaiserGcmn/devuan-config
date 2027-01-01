"""Clicks on the Wi-Fi page while its list is made again 40 times a second, as it is for a moment after every scan: none gets lost.
The made profile never connects; the others are not touched."""
import random
import subprocess
import time

import room

STORM = '''
def storm():
    from gi.repository import Gtk
    for w in Gtk.Window.list_toplevels():
        if hasattr(w, 'net_changed') and w.get_mapped():
            w.net_changed()
    return True
GLib.timeout_add(23, storm)
'''
ASK = 'GLib.timeout_add(20, ask)\n'
assert ASK in room.START
room.START = room.START.replace(ASK, ASK + STORM)
WIFI, OPEN, CANCEL, CLICKS = 'settings-test-news', 'Address and name servers', 'Cancel', 14
random.seed(5)
r = room.Room(380)
try:
    subprocess.run(['nmcli', 'connection', 'add', 'type', 'wifi', 'con-name', WIFI, 'ssid', WIFI, 'autoconnect', 'no'], check=True, stdout=subprocess.DEVNULL)
    r.page('wifi')
    r.until(lambda: isinstance(r.ask('row', WIFI), list))
    r.press('row', WIFI)
    lost = done = 0
    for _ in range(3 * CLICKS):
        first = r.ask('button', OPEN)
        time.sleep(0.05)
        spot = r.ask('button', OPEN)
        if first != spot or not isinstance(spot, list):     # a real network came or went and moved the list
            continue
        r.do('xdotool', 'mousemove', str(spot[0] + 20), str(spot[1] + 10), 'mousedown', '1', 'sleep', '%.3f' % random.uniform(0, 0.16), 'mouseup', '1')
        done += 1
        if r.until(lambda: isinstance(r.ask('button', CANCEL), list), 1):
            r.press('button', CANCEL)
        else:
            lost += 1
        if done == CLICKS:
            break
    r.say(done == CLICKS and lost == 0, 'clicks while the list is made again and again: %d of %d lost' % (lost, done))
finally:
    subprocess.run(['nmcli', 'connection', 'delete', WIFI], stdout=subprocess.DEVNULL)
    r.close()
