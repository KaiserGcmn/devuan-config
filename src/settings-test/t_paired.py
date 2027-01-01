"""The Bluetooth page with a stand-in for bluetoothd: names, who finds this computer, who may connect without asking, and what
headphones are used for. The real Bluetooth is not touched."""
import os
import subprocess
import time

import room

r = room.Room(303)
bus = r.start(['dbus-daemon', '--session', '--nofork', '--address=unix:path=%s/system-bus' % r.home, '--print-address=1'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
r.env['DBUS_SYSTEM_BUS_ADDRESS'] = bus.stdout.readline().strip()
calls = lambda: r.read('bluez').splitlines()
CARD = 'bluez_card.22_22_22_22_22_22'
r.write('cards', [{'name': CARD, 'properties': {'device.description': 'Headphones'}, 'active_profile': 'a2dp-sink', 'profiles': {
    'a2dp-sink': {'description': 'High Fidelity Playback (A2DP Sink)', 'priority': 130, 'available': True},
    'headset-head-unit': {'description': 'Headset Head Unit (HSP/HFP)', 'priority': 11, 'available': True},
    'off': {'description': 'Off', 'priority': 0, 'available': True}}}])
with open(r.home + '/bin/pactl', 'w') as f:
    f.write('''#!/bin/sh
case "$*" in
  *"list cards") cat %s/cards;;
  *list-codecs) echo '[{"name":"sbc","description":"SBC"},{"name":"aac","description":"AAC"}]';;
  *get-codec) cat %s/codec 2>/dev/null || echo '"sbc"';;
  set-card-profile*|send-message*) echo "pactl $*" >>%s/calls; case "$*" in *switch-codec*) echo "$4" >%s/codec;; esac;;
  *) exec /usr/bin/pactl "$@";;
esac
''' % ((r.home,) * 4))
os.chmod(r.home + '/bin/pactl', 0o755)


def typed(hint, text):
    r.press('entry', hint)
    r.do('xdotool', 'key', 'ctrl+a')
    r.do('xdotool', 'type', text) if text else r.do('xdotool', 'key', 'Delete')
    r.do('xdotool', 'key', 'Return')


def phone_asks():
    open(r.home + '/bluez.ask', 'w').close()
    return r.until(lambda: not os.path.exists(r.home + '/bluez.ask'))


try:
    r.start(['/usr/bin/python3', room.HERE + '/bluezd.py', r.home + '/bluez'], stderr=r.errors)
    r.until(lambda: 'org.bluez' in r.do('gdbus', 'call', '--address', r.env['DBUS_SYSTEM_BUS_ADDRESS'], '--dest', 'org.freedesktop.DBus',
                                        '--object-path', '/', '--method', 'org.freedesktop.DBus.ListNames').stdout)
    r.page('bluetooth')
    r.press('row', 'Name')
    typed('Empty: the name of the computer', 'My desk')
    r.say(r.until(lambda: 'Set hci0 Alias My desk' in calls()) and r.shows('My desk'), 'this computer has a name of its own')
    r.press('row', 'Name')
    typed('Empty: the name of the computer', '')
    r.say(r.until(lambda: 'computer' in r.texts()), 'an empty one is the usual one again')
    r.press('switch', 'Others can find it')
    r.say(r.until(lambda: 'Set hci0 Discoverable True' in calls()) and r.until(lambda: r.value('switch', 'Others can find it') is True), 'others can find it')
    r.press('switch', 'Others can find it')
    r.say(r.until(lambda: calls()[-1] == 'Set hci0 Discoverable False'), 'and no longer')

    r.press('row', 'Headphones')
    r.say(r.shows(':'.join(['22'] * 6)) and r.shows('Music, good sound'), 'headphones tell what they are used for')
    r.press('row', 'Used for')
    r.press('button', 'Calls, with its microphone')
    r.say(r.until(lambda: 'pactl set-card-profile %s headset-head-unit' % CARD in r.read('calls')), 'for calls')
    r.press('row', 'Codec')
    r.press('button', 'AAC')
    r.say(r.until(lambda: 'switch-codec "aac"' in r.read('calls')) and r.until(lambda: 'AAC' in r.texts()), 'another codec')
    r.picture('paired')
    r.press('button', 'Rename')
    typed('Empty: its own name', 'On my ears')
    r.say(r.until(lambda: 'Set dev_22_22_22_22_22_22 Alias On my ears' in calls()) and r.shows('On my ears'), 'a device gets another name')

    tray = r.start([room.LIB + '/bin/quick-tray'], stderr=r.errors)
    time.sleep(2)
    phone_asks()
    r.say(r.until(lambda: calls()[-1] == 'allowed') and not r.do('xdotool', 'search', '--name', 'Bluetooth pairing').stdout, 'a paired phone connects without a question')
    r.press('row', 'My phone')
    r.say('Used for' not in r.texts(), 'a phone is no headphone')
    r.press('switch', 'May connect by itself')
    r.say(r.until(lambda: r.chosen() == {'bt_ask': [':'.join(['11'] * 6)]}) and r.until(lambda: calls()[-1] == 'Set dev_11_11_11_11_11_11 Trusted False'), 'it has to ask')
    for word, end in (('Deny', 'denied'), ('Allow', 'allowed')):
        phone_asks()
        r.say(r.until(lambda: r.do('xdotool', 'search', '--name', 'Bluetooth pairing').stdout), 'then you are asked')
        time.sleep(0.3)
        r.do('xdotool', 'key', *(['Return'] if word == 'Deny' else ['Tab', 'Return']))      # Deny is the one that Enter means first
        r.say(r.until(lambda: calls()[-1].startswith(end)), '%s: %s' % (word, calls()[-1]))
    r.press('switch', 'May connect by itself')
    r.say(r.until(lambda: r.chosen() == {}) and r.until(lambda: calls()[-1] == 'Set dev_11_11_11_11_11_11 Trusted True'), 'and it may again')
    tray.terminate()
finally:
    r.close()
