"""Touchpad settings, on the real X server: a virtual touchpad that is never touched is plugged in for about two seconds.
Not part of run.sh. Only the virtual touchpad is changed."""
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
from bar_panels.touchpad import DEVICE, Touchpads  # noqa: E402

SET_EVBIT, SET_KEYBIT, SET_ABSBIT, SET_PROPBIT = 0x40045564, 0x40045565, 0x40045567, 0x4004556e
ABS_SETUP, DEV_SETUP, DEV_CREATE, DEV_DESTROY = 0x401c5504, 0x405c5503, 0x5501, 0x5502


def say(good, text):
    print('ok ' if good else 'BAD', text)


def ids():
    with Touchpads() as pads:
        return pads.ids


before = ids()
fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
try:
    for call, bits in ((SET_EVBIT, (1, 3)), (SET_KEYBIT, (0x110, 0x14a, 0x145, 0x14d, 0x14e)), (SET_PROPBIT, (0, 2))):
        for bit in bits:
            fcntl.ioctl(fd, call, bit)
    for axis, most, resolution in ((0, 3000, 30), (1, 2000, 30), (0x2f, 4, 0), (0x35, 3000, 30), (0x36, 2000, 30), (0x39, 65535, 0)):
        fcntl.ioctl(fd, SET_ABSBIT, axis)
        fcntl.ioctl(fd, ABS_SETUP, struct.pack('Hxx6i', axis, 0, 0, most, 0, 0, resolution))
    fcntl.ioctl(fd, DEV_SETUP, struct.pack('HHHH80sI', 3, 0x1234, 0x5679, 1, b'settings-test Touchpad', 0))
    fcntl.ioctl(fd, DEV_CREATE)
    end = time.monotonic() + 3
    while set(ids()) == set(before) and time.monotonic() < end:
        time.sleep(0.05)
    new = [i for i in ids() if i not in before]
    say(len(new) == 1, 'the virtual touchpad is found: %s, others: %s' % (new, before))
    if new:
        time.sleep(0.5)         # superkeys gives a new touchpad what was chosen
        with Touchpads() as pads:
            others = {i: {key: pads.read(i, key) for key in DEVICE} for i in before}
            pads.ids = new
            offered = [key for key in DEVICE if pads.read(new[0], key)]
            say(offered == list(DEVICE), 'it has all settings but: %s' % (set(DEVICE) - set(offered)))
            for turned in (True, False):
                wish = {key: (not usual if turned else usual) if isinstance(usual, bool) else {True: round(usual - 0.5, 3), False: usual}[turned] if key == 'speed' else usual
                        for key, (_name, _type, usual) in ((k, DEVICE[k]) for k in offered)}
                pads.set(**wish)
                time.sleep(0.2)
                now = {key: pads.value(key, pads.read(new[0], key)) for key in offered}
                say(now == wish, 'the driver takes %s: %s' % ('the other value of each' if turned else 'the usual ones', {k: (now[k], wish[k]) for k in wish if now[k] != wish[k]}))
            say(others == {i: {key: pads.read(i, key) for key in DEVICE} for i in before}, 'the touchpad of this computer is as it was')
    fcntl.ioctl(fd, DEV_DESTROY)
finally:
    os.close(fd)
    os.rmdir(home)
