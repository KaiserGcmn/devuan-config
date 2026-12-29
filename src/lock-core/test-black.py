#!/usr/bin/env python3
"""Ultra saver on a locked screen: the picture goes black and comes back at once, with and without the
password panel, and what was typed stays. One hidden display (176), no PAM; about 20 s.

  test-black.py [PANEL SAVER [DWM-LOCK]]      default: the installed files
"""
import importlib.machinery
import os
import struct
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
L = '/usr/local/libexec/'
PANEL, SAVER, START = (sys.argv[1:] + [L + 'auth_x11_plain', L + 'saver-lock-plain', L + 'dwm-lock'][len(sys.argv) - 1:])[:3]
os.environ.update(LOCK_PANEL=os.path.abspath(PANEL), LOCK_SAVER=os.path.abspath(SAVER))
sys.argv = sys.argv[:1]
from PIL import Image, ImageChops     # noqa: E402

T = importlib.machinery.SourceFileLoader('lock_test', HERE + '/test.py').load_module()
LOCKER, bad = '/usr/local/bin/xsecurelock-power', 0


def say(good, text):
    global bad
    bad += not good
    print('ok ' if good else 'BAD', text, flush=True)


def look(d):
    raw = subprocess.run(['xwd', '-silent', '-root'], env={'DISPLAY': d.display}, capture_output=True).stdout
    h = struct.unpack('>25I', raw[:100])
    return Image.frombytes('RGB', (h[4], h[5]), raw[h[0] + h[19] * 12:][:h[12] * h[5]], 'raw', 'BGRX', h[12], 1)


def light(p, box=(600, 0, 1920, 1200)):
    """The brightest pixel beside the column: 0 if it is black."""
    return max(high for _, high in p.crop(box).getextrema())


def until(d, black, seconds=3):
    """How long it takes until the screen is black, or not black any more."""
    began = time.monotonic()
    while time.monotonic() - began < seconds:
        if (light(look(d)) == 0) == black:
            return time.monotonic() - began
    return None


def glass(p):
    """Behind the text in the column (no text there): black only in Ultra saver."""
    return light(p, (0, 0, 60, 1200)), light(p, (160, 918, 400, 934))


def wakeups(pid):
    with open('/proc/%d/status' % pid) as f:
        return sum(int(line.split()[1]) for line in f if 'ctxt_switches' in line)


def same(a, b):
    box = ImageChops.difference(a, b).getbbox()
    return box is None, '' if box is None else ' (differs in %s)' % (box,)


def resting(p):
    """Without the clock, the plans and the battery, which may change during the test."""
    p = p.copy()
    p.paste((0, 0, 0), (0, 0, 560, 620))
    p.paste((0, 0, 0), (0, 1070, 560, 1110))
    return p


def memory(d):
    with open('/proc/%d/status' % d.procs[1].pid) as f:
        return next(int(line.split()[1]) for line in f if line.startswith('VmRSS')) / 1024


class Mode:
    """The file that power-mode keeps while Ultra saver is on."""
    def __init__(self, folder, on=False):
        os.mkdir(folder)
        self.file = folder + '/power-mode-ultra'
        if on:
            self(True)

    def __call__(self, on):
        if on:
            open(self.file + '.new', 'w').close()
            os.rename(self.file + '.new', self.file)
        else:
            os.remove(self.file)


def seconds(t):
    return 'never' if t is None else '%.2f s' % t


def change(d, mode, on):
    mode(on)
    t = until(d, on)
    time.sleep(.3)
    return t, look(d)


def locked_with_picture(d, work):
    mode = Mode(work + '/a')
    k = T.Lock(d, LOCKER, LOCK_BLACK_FILE=mode.file)
    first = look(d)
    say(light(first) > 60, 'normally the picture')
    t, p = change(d, mode, True)
    say(t is not None and glass(p) == (0, 0) and light(p, (60, 0, 500, 1200)) > 150, 'Ultra saver on: black after %s, the text stays' % seconds(t))
    saver = k.below('saver', 'saver-lock-plai')
    n = wakeups(saver)
    time.sleep(1.5)
    n = wakeups(saver) - n
    say(n <= 3, 'nothing plays while it is black (%d wake-ups in 1.5 s)' % n)
    t, p = change(d, mode, False)
    say(t is not None and min(glass(p)) > 0, 'off: the picture and the glass are back after %s' % seconds(t))
    if STILL:
        good, where = same(resting(first), resting(p))
        say(good, 'exactly as before' + where)
    k.open_panel()
    for c in 'rig':
        d.do('xdotool', 'key', c)
    time.sleep(.6)
    field = look(d)
    t, typed = change(d, mode, True)
    say(t is not None and glass(typed) == (0, 0), 'with the password panel: black after %s' % seconds(t))
    t, p = change(d, mode, False)
    say(t is not None and min(glass(p)) > 0, 'with the password panel: the picture after %s' % seconds(t))
    if STILL:
        good, where = same(resting(field), resting(p))
        say(good, 'exactly as before, the typed letters too' + where)
    before = memory(d)
    for on in (True, False) * 6:
        mode(on)
        time.sleep(.15)
    time.sleep(.4)
    say(memory(d) - before < 12, 'changing it 12 times leaves nothing behind (%+.0f MB)' % (memory(d) - before))
    k.enter('ht')
    say(k.received()[-1:] == ['p:right'] and k.exit_code() == 0, 'the password typed before and after the change opens it')
    k.close()
    return typed


def locked_in_black(d, work, typed):
    mode = Mode(work + '/b', True)
    k = T.Lock(d, LOCKER, LOCK_BLACK_FILE=mode.file, XSECURELOCK_BLANK_TIMEOUT='2', XSECURELOCK_FPRINT_TIMEOUT='0')
    say(glass(look(d)) == (0, 0) and light(look(d)) == 0, 'locked in Ultra saver: black')
    k.open_panel()
    for c in 'rig':
        d.do('xdotool', 'key', c)
    time.sleep(.6)
    good, where = same(resting(typed), resting(look(d)))
    say(good, 'the same as after a change' + where)
    say(T.wait(lambda: not k.below('saver', 'saver-lock-plai'), 8), 'the screen goes dark')
    mode(False)
    time.sleep(.3)
    d.do('xdotool', 'mousemove_relative', '5', '5')
    t = until(d, False)
    time.sleep(.4)
    say(t is not None and min(glass(look(d))) > 0, 'ended while it was dark: the picture %s after waking' % seconds(t))
    k.close()


def names_the_file():
    lock = importlib.machinery.SourceFileLoader('l', START).load_module()
    os.environ.pop('XSS_SLEEP_LOCK_FD', None)
    state = os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state')
    say(lock.lock_command('', None)[1].get('LOCK_BLACK_FILE') == state + '/power-mode-ultra', 'dwm-lock names the file of power-mode')


STILL = os.environ.get('STILL') == '1'      # these builds show a still picture: compare every pixel
with tempfile.TemporaryDirectory() as work:
    d = T.Desk(177 if STILL else 176, work, (1920, 1200))
    try:
        locked_in_black(d, work, locked_with_picture(d, work))
    finally:
        d.close()
names_the_file()
sys.exit(bool(bad))
