"""The parts without a window: screens, pop-up rules, what is accepted from the files."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
LIB = os.environ.get('LIB') or os.path.expanduser('~/.local')
home = tempfile.mkdtemp(prefix='settings-test-')
os.environ['XDG_CONFIG_HOME'] = os.environ['LOGIN_SCREEN_FOLDER'] = home
sys.path.insert(0, LIB + '/lib')
from bar_panels import choices, desktop, devices, popups, screens  # noqa: E402


def say(good, text):
    print('ok ' if good else 'BAD', text)


TWO = '''Screen 0: minimum 320 x 200, current 3840 x 1200, maximum 16384 x 16384
HDMI-1 connected 1920x1080+1920+0 (normal left inverted right x axis y axis) 527mm x 296mm
\tEDID:
\t\t00ffffffffffff0010ac
\t\t0011223344556677889a
\tBroadcast RGB: Automatic
\t\tsupported: Automatic, Full
   1920x1080     60.00*+  50.00    59.94
   1920x1080i    60.00    50.00
   1280x720      60.00    50.00
eDP-1 connected primary 1920x1200+0+0 (normal left inverted right x axis y axis) 302mm x 189mm
\tEDID:
\t\t00ffffffffffff0009e5
   1920x1200     60.00*+  59.95    48.00
   1920x1080     59.93
   1280x720      60.00    59.99
DP-1 disconnected (normal left inverted right x axis y axis)
'''
first, other = found = screens.read(TWO)
say([s['name'] for s in found] == ['eDP-1', 'HDMI-1'], 'the built-in screen is the first')
say(first['size'] == '1920x1200' and first['rate'] == '60.00' and first['modes']['1920x1200'] == ['60.00', '59.95', '48.00'], 'its modes')
say(other['place'] == (1920, 0) and list(other['modes']) == ['1920x1080', '1280x720'], 'the other one, without interlaced modes')
say(first['id'].startswith('eDP-1 ') and len(first['id'].split()[1]) == 8 and first['id'].split()[1] != other['id'].split()[1], 'each has a number')
say(screens.way_now(first, other) == 'right', 'the way of now')
say(screens.way_words(first, other, 'same') == ['--output', 'eDP-1', '--mode', '1920x1080', '--primary', '--output', 'HDMI-1', '--mode',
                                               '1920x1080', '--same-as', 'eDP-1'], 'the same picture: the biggest size of both')
say(screens.way_words(first, other, 'left')[-2:] == ['--left-of', 'eDP-1'], 'to the left')
say(screens.way_words(first, other, 'only-other')[-1] == '--off', 'only the other')
say(screens.mode_words(first, '1920x1080') == ['--output', 'eDP-1', '--mode', '1920x1080', '--rate', '59.93'], 'the nearest rate')
say(' '.join(screens.as_now(found)) == '--output eDP-1 --mode 1920x1200 --rate 60.00 --pos 0x0 --primary '
    '--output HDMI-1 --mode 1920x1080 --rate 60.00 --pos 1920x0', 'the way back')
off = screens.read(TWO.replace(' 1920x1080+1920+0', '').replace('60.00*+  50.00    59.94', '60.00 +  50.00    59.94'))[1]
say(off['size'] is None and screens.way_now(first, off) == 'only-first' and screens.as_now([off])[-1] == '--off', 'a screen that is off')

say(popups.text(None, None, []) == '', 'no choice, no file')
rule = popups.text('bottom-left', 15, ['Dis"cord (x)\nskip'])
say('offset = (16, 44)' in rule and 'timeout = 15s' in rule and 'appname = "^Dis.cord .x..skip$"' in rule, 'a name cannot break the rules')

good = {'lock_after': 5, 'warmth': 3000, 'popup_quiet': ['a'], 'screens': {'x': ['1x1', '60.00']}, 'mouse_left': True}
choices.write(desktop.FILE, {**good, 'repeat_rate': 0, 'battery_low': 'x', 'popup_place': 'moon', 'mouse_flat': 1, 'rubbish': 3})
say({k: v for k, v in desktop.load().items() if v != desktop.DEFAULTS[k]} == good, 'what cannot be used is left out')
with open(desktop.FILE, 'w') as f:
    f.write('{broken')
stderr, sys.stderr = sys.stderr, open(os.devnull, 'w')
say(desktop.load() == desktop.DEFAULTS, 'a broken file counts as none')
sys.stderr = stderr
say(devices.white(4000) == (1, 0.807, 0.651) and devices.white(6000)[1] > 0.95, 'white of night light')

# the pointer speed for the login screen
from bar_panels import login_pointer, touchpad  # noqa: E402


def told():
    login_pointer.tell()
    with open(home + '/pointer') as f:
        return f.read()


if os.path.exists(desktop.FILE):
    os.remove(desktop.FILE)
say(told() == 'touchpad 0.6\nmouse 0\n', 'login screen: the speeds of the desktop, unchanged ones too')
touchpad.save(speed=0.69)
with open(home + '/pointer') as f:
    say(f.read() == 'touchpad 0.69\nmouse 0\n', 'login screen: a new touchpad speed is told at once')
choices.write(desktop.FILE, {'mouse_speed': -0.25, 'mouse_flat': True})
say(told() == 'touchpad 0.69\nmouse -0.25 flat\n' and os.stat(home + '/pointer').st_mode & 0o777 == 0o644,
    'login screen: the mouse, and a file that everyone can read')
os.remove(touchpad.FILE)
os.remove(desktop.FILE)
path = os.path.join(LIB, 'root/battery-alerts') if os.path.exists(LIB + '/root') else '/usr/local/bin/battery-alerts'
loader = importlib.machinery.SourceFileLoader('alerts', path)
alerts = importlib.util.module_from_spec(importlib.util.spec_from_loader('alerts', loader))
loader.exec_module(alerts)
got = []
for text in ('{broken', '{"battery_low": 35}', '{"battery_low": 5}', '{"battery_low": true}', '[]', '{}'):
    with open(desktop.FILE, 'w') as f:
        f.write(text)
    got.append(alerts.chosen_low())
say(got == [20, 35, 20, 20, 20, 20], 'battery-alerts takes the level: %s' % got)
a = alerts.Alerts()
a.low = 35
say(a.update({'online': False, 'status': 'Discharging', 'percent': 34}) == ['low'], 'and warns at it')

path = os.path.join(LIB, 'root/dwm-sound') if os.path.exists(LIB + '/root') else '/usr/local/bin/dwm-sound'
play = os.path.join(home, 'paplay')
with open(play, 'w') as f:
    f.write('#!/bin/sh\necho played\n')
os.chmod(play, 0o755)
env = dict(os.environ, PATH=home + ':/usr/bin:/bin', XDG_CACHE_HOME=home + '/cache')
sound = '/usr/share/sounds/alsa/Front_Left.wav'
run = lambda *a: subprocess.run([path, *a], env=dict(env, PATH=home + ':/usr/bin:/bin'), capture_output=True, text=True, timeout=20)
subprocess.run([path, '--preload', '--', sound], env=env, timeout=20)


def heard(client):
    subprocess.run(['sed', '-i', 's#echo played#echo played >>%s/heard#' % home, play])
    open(home + '/heard', 'w').close()
    run('--client', client, '--', sound)
    return bool(open(home + '/heard').read())


say(heard('Volume'), 'an effect is played')
desktop.set_sound('Volume', False)
say(not heard('Volume') and heard('Alerts') and not desktop.sound_on('Volume'), 'one that is off is not, others are')
desktop.set_sound('Volume', True)
say(heard('Volume'), 'and it can come back')
subprocess.run(['rm', '-r', home])
