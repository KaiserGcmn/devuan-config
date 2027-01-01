"""The camera starts before there is a window (2026-12-25).

After it was told to start, this camera needs 0.6 s for its first picture. GTK and the window take 0.4 s, and
the camera had to wait for them. Now begin() starts it first, and the window joins the pictures while they
already come. GTK must not be needed here, else the time would be lost again."""
import fcntl
import os
import subprocess
import sys

import gi

gi.require_version('Gst', '1.0')
from gi.repository import GLib, Gst

from bar_panels.devices import CAMERA_SWITCH, camera_state

from . import modes

SOURCE = 'v4l2src name=source device=%s ! image/jpeg,width=1920,height=1080,framerate=30/1'
# The driver says 16 to 235 for black to white, but the pictures use 0 to 255: they would get too dark.
RANGE = ' ! capssetter caps=image/jpeg,colorimetry=1:4:7:1'
# Nobody takes the pictures until the window is there.
TEE = ' ! tee name=t allow-not-linked=true'
NODES = '/sys/class/video4linux'
running = None          # the pipeline that waits for the window: (node, pipeline)
lock = None             # open as long as this program runs


def camera_node():
    """/dev/videoN of the first camera; its other nodes carry only data about the picture."""
    try:
        for name in sorted(os.listdir(NODES)):
            with open(os.path.join(NODES, name, 'index')) as f:
                if f.read().strip() == '0' and os.access('/dev/' + name, os.R_OK | os.W_OK):
                    return '/dev/' + name
    except OSError:
        pass
    return None


def new_pipeline(node):
    """The camera's pictures, ready for whoever wants them: a branch of the tee t."""
    return Gst.parse_launch((modes.source(node, SOURCE) if '%s' in SOURCE else SOURCE) + RANGE + TEE)


def is_first():
    """Is no other camera window open? A second start only brings that one to the front."""
    global lock
    try:
        lock = open(os.path.join(os.environ['XDG_RUNTIME_DIR'], 'camera-window.lock'), 'w')
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (KeyError, OSError):
        return False
    return True


def begin(mark):
    """Whatever goes wrong here, the window tries it again by itself and says what it is.
    mark: a file that says that the camera was turned on for this program."""
    global running
    if not is_first():
        return
    switch = None
    try:
        if camera_state() == 'off':
            with open(mark, 'w'):
                pass
            switch = subprocess.Popen(['sudo', '-n', CAMERA_SWITCH, 'on'], stderr=subprocess.DEVNULL)
        Gst.init(None)                  # takes longer than the switch
        if switch:
            switch.wait(4)
        node = camera_node()
        if node:
            pipe = new_pipeline(node)
            pipe.set_state(Gst.State.PLAYING)
            running = node, pipe
    except (OSError, subprocess.SubprocessError, GLib.Error) as e:
        print('camera: %s' % e, file=sys.stderr)


def take(node):
    """The pipeline that begin() started, once, or None."""
    global running
    (was, pipe), running = running or (None, None), None
    if pipe and was != node:
        pipe.set_state(Gst.State.NULL)
        pipe = None
    return pipe
