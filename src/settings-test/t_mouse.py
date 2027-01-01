"""Mouse settings, on the real X server: a virtual mouse that never moves is plugged in for about two seconds.
Not part of run.sh. Only the virtual mouse is changed."""
import ctypes as C
import fcntl
import os
import struct
import sys
import tempfile
import time

sys.dont_write_bytecode = True
LIB = os.environ.get('LIB') or os.path.expanduser('~/.local')
sys.path.insert(0, LIB + '/lib')
os.environ['XDG_CONFIG_HOME'] = os.environ['LOGIN_SCREEN_FOLDER'] = home = tempfile.mkdtemp(prefix='settings-test-')
from bar_panels.desktop import Mice  # noqa: E402

EV_KEY, EV_REL = 1, 2
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
UI_DEV_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405c5503, 0x5501, 0x5502


def say(good, text):
    print('ok ' if good else 'BAD', text)


def ids():
    with Mice() as mice:
        return mice.ids


before = ids()
fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
try:
    for call, bits in ((UI_SET_EVBIT, (EV_KEY, EV_REL)), (UI_SET_KEYBIT, (0x110, 0x111, 0x112)), (UI_SET_RELBIT, (0, 1, 8))):
        for bit in bits:
            fcntl.ioctl(fd, call, bit)
    fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack('HHHH80sI', 3, 0x1234, 0x5678, 1, b'settings-test mouse', 0))
    fcntl.ioctl(fd, UI_DEV_CREATE)
    end = time.monotonic() + 3
    while set(ids()) == set(before) and time.monotonic() < end:
        time.sleep(0.05)
    new = [i for i in ids() if i not in before]
    say(len(new) == 1, 'the virtual mouse is found as a mouse: %s, others: %s' % (new, before))
    if new:
        with Mice() as mice:
            mice.ids = new
            first = {key: mice.value(key, mice.read(new[0], key)) for key in mice.SETTINGS}
            say(first == {key: s[2] for key, s in mice.SETTINGS.items()}, 'the defaults are those of the driver: %s' % first)
            wish = {'mouse_speed': -0.4, 'mouse_natural': True, 'mouse_left': True, 'mouse_flat': True, 'mouse_middle': True, 'mouse_hold': True}
            mice.set(**wish)
            time.sleep(0.2)
            now = {key: mice.value(key, mice.read(new[0], key)) for key in mice.SETTINGS}
            say(now == wish, 'the driver takes all six: %s' % now)
    fcntl.ioctl(fd, UI_DEV_DESTROY)
finally:
    os.close(fd)
    os.rmdir(home)
