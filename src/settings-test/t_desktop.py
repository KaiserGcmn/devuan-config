"""The programs on a computer that is no laptop: no battery, no light of the screen or the keys, no camera, Wi-Fi, Bluetooth or
touchpad. What it does not have is not shown, and what is plugged in later comes by itself. For this the test hides
the folders of /sys behind its own, in a namespace that only it sees."""
import os
import subprocess
import sys
import tempfile

HIDDEN = ('power_supply', 'backlight', 'leds', 'video4linux', 'rfkill', 'bluetooth', 'hwmon', 'net', 'input')
IN = '''for d in %s; do [ ! -d /sys/class/$d ] || mount --bind "$PC/$d" /sys/class/$d; done
[ ! -e /sys/devices/system/cpu/intel_pstate ] || mount --bind "$PC/none" /sys/devices/system/cpu/intel_pstate
exec unshare --user --map-user=%d --map-group=%d -- "$@"''' % (' '.join(HIDDEN), os.getuid(), os.getgid())
if 'PC' not in os.environ:
    with tempfile.TemporaryDirectory(prefix='desktop-test-') as folder:
        for name in HIDDEN + ('none',):
            os.mkdir('%s/%s' % (folder, name))
        sys.exit(subprocess.run(['unshare', '--user', '--map-root-user', '--mount', '--propagation', 'private', 'sh', '-ec', IN, 'sh',
                                 sys.executable, os.path.abspath(__file__)], env=dict(os.environ, PC=folder)).returncode)

import room  # noqa: E402

room.START = room.START.replace('self.ids = self.ids or [99]', 'pass').replace('# Tells the test', '''
from bar_panels import network, bluetooth, devices, screens
HAS = lambda name: os.path.exists(os.path.join(os.environ['PC'], 'none', name))
network.Network.wifi_devices = lambda self: [1] if HAS('wifi') else []
network.Network.wired_devices = lambda self, managed=True: [PORT] if not managed and HAS('port') else []
network.Network.watch = lambda self: None
network.Network.wifi_enabled = lambda self: HAS('wifi')
network.Network.summary = lambda self: ('wired', 'eth0', 100) if PORT.get_carrier() else ('none', '', 0)
PORT = type('Port', (), {'get_iface': lambda self: 'eth0', 'get_carrier': lambda self: HAS('cable')})()
devices.CAMERA_OFF = '/nonexistent'
from bar_panels import page_wifi
page_wifi.spawn = lambda words: open(os.environ['HOME'] + '/calls', 'a').write('opens %s\\n' % ' '.join(words[0].rsplit('/', 1)[1:] + words[1:]))
# Tells the test''', 1).replace('import json, os\n', 'import json\n').replace('import sys\n', 'import os, sys\n', 1)
r = room.Room(404)
r.env['PC'] = os.environ['PC']
r.env['DBUS_SYSTEM_BUS_ADDRESS'] = r.env['DBUS_SESSION_BUS_ADDRESS']     # no Bluetooth there; the network is the one above
LAPTOP = 'Wi-Fi', 'Bluetooth', 'Airplane mode', 'Camera', 'Keyboard light', 'No battery'


def put(name, **values):
    folder = '%s/%s' % (os.environ['PC'], name)
    os.makedirs(folder)
    for key, value in values.items():
        with open('%s/%s' % (folder, key), 'w') as f:
            f.write(value + '\n')


def opened(name, *words):
    p = r.program(name, *words)
    r.until(lambda: r.windows(name))
    room.time.sleep(0.9)
    return p


def end(p):
    p.terminate()
    p.wait(5)
    r.until(lambda: not r.windows('settings') and not r.windows('quick-settings'), 3)


def battery_words(texts):
    return [t for t in texts if any(word in t.lower() for word in ('battery', 'charger', 'plugged', 'ac:'))]


try:
    p = opened('quick-settings')
    seen = r.texts()
    r.say(seen and not [t for t in seen if t in LAPTOP], 'quick settings: no tile for what is not there: %s' % [t for t in seen if t in LAPTOP])
    r.say({'Do not disturb', 'Power · auto', 'Night light'} <= set(seen), 'what every computer has is there, and night light without the slider')
    if os.environ.get('SHOTS'):
        r.screen('desktop').save(os.environ['SHOTS'] + '/desktop.png')
    sliders = len([t for t in seen if t.endswith(' %')])
    put('backlight/screen', brightness='50', max_brightness='100')
    r.say(r.until(lambda: len([t for t in r.texts() if t.endswith(' %')]) == sliders + 1, 5), 'a light of the screen that comes later gets its slider')
    put('leds/x::kbd_backlight', brightness='1', max_brightness='3')
    r.say(r.until(lambda: 'Keyboard light' in r.texts(), 5), 'so does a keyboard with a light')
    for folder in ('backlight/screen', 'leds/x::kbd_backlight'):
        room.shutil.rmtree('%s/%s' % (os.environ['PC'], folder))
    room.time.sleep(2.5)
    r.say('Keyboard light' in r.texts(), 'the tiles do not move away from the pointer when it is unplugged')
    end(p)

    p = opened('quick-settings', 'power')
    seen = r.texts()
    r.say('Power saver' in seen and 'Ultra saver' not in seen and not battery_words(seen), 'the power modes without a word about a battery: %s' % battery_words(seen))
    end(p)

    for name in ('port', 'cable'):
        open('%s/none/%s' % (os.environ['PC'], name), 'w').close()
    p = opened('quick-settings')
    seen = r.texts()
    r.say('Cable' in seen and 'Connected' in seen and 'Wi-Fi' not in seen and 'Airplane mode' not in seen, 'a cable has its tile')
    r.press('button', 'Cable')
    r.say(r.until(lambda: 'opens settings wifi\n' in r.read('calls'), 4) and r.until(lambda: not r.windows('quick-settings'), 4), 'and opens the page about it')
    end(p)

    p = opened('settings', 'wifi')
    r.say(r.shows('eth0') and r.shows('/etc/network/interfaces'), 'which shows a port that NetworkManager does not manage')
    os.remove(os.environ['PC'] + '/none/cable')
    end(p)

    p = opened('settings', 'main')
    seen = r.texts()
    r.say('Not connected' in seen, 'without the cable it says so')
    r.say('Power' in seen and not battery_words(seen) and 'Touchpad' not in seen, 'the settings have no page about a battery or a touchpad: %s' % battery_words(seen))
    r.press('row', 'Power')
    seen = r.texts()
    r.say('Performance' in seen and not battery_words(seen), 'nor do they name one on the page Power: %s' % battery_words(seen))
    r.press('row', 'Display')
    r.say(r.shows('Night light') and 'Brightness' not in r.texts(), 'the page Display has no brightness')
    r.press('row', 'About')
    r.say(r.shows('Processor') and 'Temperature' not in r.texts(), 'the page About has no empty title')
    r.press('entry', 'Search')
    r.do('xdotool', 'type', 'battery')
    r.say(r.shows('What the bar shows') and not battery_words(r.texts()), 'the search does not find what is not there: %s' % battery_words(r.texts()))
    end(p)

    with open(r.home + '/bin/dunstify', 'w') as f:
        f.write('#!/bin/sh\nfor a; do last=$a; done; echo "says $last" >>%s/calls\n' % r.home)
    os.chmod(r.home + '/bin/dunstify', 0o755)
    r.do(room.LIB + '/bin/power-mode', 'next')
    said = [line for line in r.read('calls').splitlines() if line.startswith('says')]
    r.say(said and not battery_words(said), 'Super+P: %s' % said)
finally:
    r.close()
