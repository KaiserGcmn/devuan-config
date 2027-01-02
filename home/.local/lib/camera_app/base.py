"""Small helpers that need no window, and the switch of devuan-config that cuts the camera off."""
import importlib.util
import os
import subprocess
import sys

from gi.repository import Gio, GLib

# On the desktop of devuan-config (https://github.com/KaiserGcmn/devuan-config) the program stands beside its panels: it
# takes their colours and keeps its choices with theirs. Everywhere else it needs nothing of that.
DESKTOP = importlib.util.find_spec('bar_panels') is not None
STATE = os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'),
                     'quick-settings' if DESKTOP else 'camera-app')
CAMERA_SWITCH = '/usr/local/libexec/camera-switch'      # camera-switch off|on, started with sudo
CAMERA_OFF = '/run/camera-off'                          # there while the switch has the cameras off
CAMERA_STATE = os.path.join(STATE, 'camera')            # 'off' or 'on': what was chosen in the quick settings
VIDEO = '/sys/class/video4linux'


def camera_state():
    """'off' while the switch has the cameras off, 'on' with a camera, 'none' without one."""
    if os.path.exists(CAMERA_OFF):
        return 'off'
    try:
        return 'on' if os.listdir(VIDEO) else 'none'
    except OSError:
        return 'none'


def out(argv, timeout=3):
    """What a command says, in English, or nothing if it fails."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=True, env=dict(os.environ, LC_ALL='C.UTF-8')).stdout
    except (OSError, subprocess.SubprocessError) as e:
        print('camera: %s' % e, file=sys.stderr)
        return ''


def spawn(argv):
    try:        # GLib reaps the child itself
        GLib.spawn_async(argv, flags=GLib.SpawnFlags.SEARCH_PATH | GLib.SpawnFlags.STDOUT_TO_DEV_NULL)
    except GLib.Error as e:
        print('camera: %s: %s' % (argv[0], e.message), file=sys.stderr)


def run_async(argv, done):
    """Run argv without waiting. done(error) gets None if it worked, else its message."""
    try:
        process = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_PIPE)
    except GLib.Error as e:
        done(e.message)
        return

    def finished(p, result):
        try:
            _, _, said = p.communicate_utf8_finish(result)
            good = p.get_successful()
        except GLib.Error as e:
            said, good = e.message, False
        said = (said or '').strip()
        if not good:
            print('camera: %s: %s' % (' '.join(argv), said), file=sys.stderr)
        done(None if good else said or '%s failed' % os.path.basename(argv[0]))
    process.communicate_utf8_async(None, None, finished)
