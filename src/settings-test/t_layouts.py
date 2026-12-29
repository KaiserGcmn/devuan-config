"""The shortcuts of the real dwm with every layout there is: Alt+3, Alt+1 and Alt+M, on the keys where a person looks for them."""
import re
import time
from importlib.machinery import SourceFileLoader

import room

r = room.Room(278)
layout = SourceFileLoader('layout', room.LIB + '/lib/bar_panels/layout.py').load_module()
US = {'1': 10, '3': 12, 'm': 58, 't': 28}


def keys():
    """{letter: keycode}: its own key, else the one that has it with Shift or AltGr, else the one of a US keyboard."""
    own, other = {}, {}
    for code, names in re.findall(r'keycode\s+(\d+) = (.*)', r.do('xmodmap', '-pke').stdout):
        for i, name in enumerate(names.split()):
            (other if i else own).setdefault(name, int(code))
    return {name: own.get(name) or other.get(name) or US[name] for name in US}


def press(code):
    r.do('xdotool', 'keydown', 'alt', 'key', str(code), 'keyup', 'alt')


def state():
    return tuple(map(int, re.search(r'= (\d+), (\d+)', r.do('xprop', '-root', '_DWM_RECOVER').stdout).groups()))


try:
    r.start(['urxvt'], stderr=room.desk.subprocess.DEVNULL)         # dwm notes another layout of the windows only when there are some
    r.until(lambda: r.windows('urxvt'))
    bad = {}
    plain = [name for name in layout.everything() if '(' not in name] + ['tr(f)', 'fr(bepo)', 'us(dvorak)', 'us,ru', 'ru,us']
    for name in plain:
        r.do(*layout.command(name, 'lock'))
        time.sleep(0.03)
        k = keys()
        got = []
        for letter, wanted in (('3', lambda s: s[0] == 4), ('1', lambda s: s[0] == 1), ('m', lambda s: s[1] == 2), ('t', lambda s: s[1] == 0)):
            press(k[letter])
            if not r.until(lambda: wanted(state()), 0.6):
                got.append(letter)
        if got:
            bad[name] = got
    r.say(len(plain) > 90 and not bad, 'the shortcuts of dwm work in all %d layouts: %s' % (len(plain), bad))
finally:
    r.close()
