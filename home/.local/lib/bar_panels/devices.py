"""Screen and keyboard light, night light and the camera."""
import math
import os
import re
import subprocess

from . import desktop
from .common import STATE, run_async

BACKLIGHT = '/sys/class/backlight'
LEDS = '/sys/class/leds'
KBD_NAMES = ('Off', 'Low', 'Medium', 'High')        # the steps of a keyboard light with 3 levels
VIDEO = '/sys/class/video4linux'
# Root helpers, allowed without a password by /etc/sudoers.d/31-quick-settings.
CAMERA_SWITCH = '/usr/local/libexec/camera-switch'  # camera-switch off|on
CAMERA_OFF = '/run/camera-off'                      # camera-switch keeps it while the cameras are off
CAMERA_STATE = os.path.join(STATE, 'camera')        # 'off' or 'on': the last choice; quick-tray restores 'off'


def backlight():
    """(current, max) of the screen backlight, from sysfs."""
    try:
        name = sorted(os.listdir(BACKLIGHT))[0]
        with open(os.path.join(BACKLIGHT, name, 'brightness')) as f:
            cur = int(f.read())
        with open(os.path.join(BACKLIGHT, name, 'max_brightness')) as f:
            top = int(f.read())
        return cur, top
    except (OSError, IndexError, ValueError):
        return 0, 0


def kbd_light():
    """(name, level, top) of the keyboard light, from sysfs, or None without one."""
    try:
        name = sorted(n for n in os.listdir(LEDS) if n.endswith('kbd_backlight'))[0]
        with open(os.path.join(LEDS, name, 'brightness')) as f:
            level = int(f.read())
        with open(os.path.join(LEDS, name, 'max_brightness')) as f:
            top = int(f.read())
    except (OSError, IndexError, ValueError):
        return None
    return (name, level, top) if top > 0 else None


def white(kelvin):
    """Red, green and blue of white light of this warmth, 1 at most (fitted by Tanner Helland)."""
    t = kelvin / 100
    return 1, round(0.39008 * math.log(t) - 0.63184, 3), round(0.54321 * math.log(t - 10) - 1.19625, 3)


def night_light(on=None):
    """True if night light is on, False if it is off, None if the driver has no colour matrix.
    With on it is switched first, on every output, so a screen plugged in later gets it too."""
    text = subprocess.run(['xrandr', '--current', '--verbose'], stdout=subprocess.PIPE, text=True,
                          timeout=5, check=True).stdout
    found = {}
    for name, block in re.findall(r'^(\S+) (?:dis)?connected(.*\n(?:\s.*\n)*)', text, re.M):
        matrix = re.search(r'\tCTM:((?:\s+-?[\d.]+){9})\s', block)
        if matrix:
            found[name] = [float(x) for x in matrix.group(1).split()]
    if not found:
        return None
    if on is None:
        # not m[8] < 1: xrandr 1.5.3 prints 0.65 as -2147483647.65 (it extends the sign)
        return any(abs(m[8] - 1) > 0.01 for m in found.values())
    red, green, blue = white(desktop.load()['warmth']) if on else (1, 1, 1)
    args = ['xrandr', '--current']
    for name in found:
        args += ['--output', name, '--set', 'CTM', '%s,0,0,0,%s,0,0,0,%s' % (red, green, blue)]
    subprocess.run(args, timeout=5, check=True)
    return night_light()


def camera_state():
    """'off' while camera-switch has the cameras off, 'on' with a camera, 'none' without one."""
    if os.path.exists(CAMERA_OFF):
        return 'off'
    try:
        return 'on' if os.listdir(VIDEO) else 'none'
    except OSError:
        return 'none'


def restore_camera():
    """At login: the cameras come back on at every boot, so turn them off again if the
    user left the Camera tile off."""
    try:
        with open(CAMERA_STATE) as f:
            want = f.read().strip()
    except OSError:
        return
    if want == 'off' and camera_state() == 'on':
        run_async(['sudo', '-n', CAMERA_SWITCH, 'off'], lambda err: None)
