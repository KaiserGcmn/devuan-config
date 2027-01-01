"""The screens and their pictures, through xrandr. This module needs no GTK."""
import re
import subprocess
import zlib


class Failed(Exception):
    pass


WAYS = (('right', 'To the right'), ('left', 'To the left'), ('above', 'Above'), ('same', 'The same picture'),
        ('only-first', 'Only the first'), ('only-other', 'Only the other'))
TURNS = (('normal', 'Upright'), ('left', 'To the left'), ('right', 'To the right'), ('inverted', 'Upside down'))
RANGE = 'Broadcast RGB'         # the property for televisions, which take other numbers for black and white
RANGES = (('Automatic', 'Automatic'), ('Full', 'Full'), ('Limited 16:235', 'Television'))


def xrandr(*args):
    try:
        done = subprocess.run(['xrandr', *args], capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired:
        raise Failed('xrandr does not answer')
    if done.returncode:
        raise Failed(done.stderr.strip() or 'xrandr failed')
    return done.stdout


def read(text=None):
    """The connected screens, the built-in or first one in front. 'size' and 'rate' are None while it is off."""
    if text is None:
        text = xrandr('--current', '--prop')
        if len(re.findall(r'^\S+ connected', text, re.M)) > text.count('\tEDID:'):
            # Early in a session the server knows the EDID only after it was told to look at the screens.
            text = xrandr('--prop')
    found = []
    for block in re.split(r'^(?=\S)', text, flags=re.M):
        head = re.match(r'(\S+) connected( primary)?(?: (\d+)x(\d+)\+(-?\d+)\+(-?\d+)(?: (left|right|inverted))?)?', block)
        if not head:
            continue
        modes, size, rate = {}, None, None
        for line in re.findall(r'^   (\d+x\d+)((?: +\d+\.\d+[* ]?[+ ]?)+)\s*$', block, re.M):
            rates = modes.setdefault(line[0], [])
            for number, now in re.findall(r'(\d+\.\d+)(\*?)', line[1]):
                if number not in rates:
                    rates.append(number)
                if now:
                    size, rate = line[0], number
        range_now = re.search(r'\t%s: (.*?)\s*$' % RANGE, block, re.M)
        edid = re.search(r'\tEDID:\s*\n((?:\t\t[0-9a-f]+\n)+)', block)
        number = '%08x' % zlib.crc32(''.join(edid[1].split()).encode()) if edid else ''
        found.append({'name': head[1], 'primary': bool(head[2]), 'place': (int(head[5]), int(head[6])) if head[3] else None,
                      'modes': modes, 'size': size, 'rate': rate, 'turn': head[7] or 'normal',
                      'range': range_now[1] if range_now else None, 'id': ('%s %s' % (head[1], number)).strip()})
    return sorted(found, key=lambda s: (not s['name'].startswith(('eDP', 'LVDS', 'DSI')), not s['primary']))


def as_now(all_screens):
    """The words for xrandr that bring back what is there now."""
    words = []
    for s in all_screens:
        words += ['--output', s['name']]
        if s['size'] is None:
            words.append('--off')
            continue
        words += ['--mode', s['size'], '--rate', s['rate'], '--pos', '%dx%d' % s['place'], '--rotate', s['turn']] + ['--primary'] * s['primary']
    return words


def mode_words(screen, size, rate=None):
    """rate None: the one nearest to the one of now."""
    rates = screen['modes'][size]
    if rate not in rates:
        rate = min(rates, key=lambda r: abs(float(r) - float(screen['rate'] or 60)))
    return ['--output', screen['name'], '--mode', size, '--rate', rate]


def way_words(first, other, way):
    a, b = ['--output', first['name']], ['--output', other['name']]
    if way == 'only-first':
        return a + ['--auto', '--primary'] + b + ['--off']
    if way == 'only-other':
        return b + ['--auto', '--primary'] + a + ['--off']
    if way == 'same':
        both = [size for size in first['modes'] if size in other['modes']]
        if both:                    # else the other one shows the upper left part
            size = max(both, key=lambda s: int(s.split('x')[0]) * int(s.split('x')[1]))
            return a + ['--mode', size, '--primary'] + b + ['--mode', size, '--same-as', first['name']]
        return a + ['--auto', '--primary'] + b + ['--auto', '--same-as', first['name']]
    return a + ['--auto', '--primary'] + b + ['--auto', {'right': '--right-of', 'left': '--left-of', 'above': '--above'}[way],
                                              first['name']]


def way_now(first, other):
    if first['size'] is None or other['size'] is None:
        return 'only-other' if first['size'] is None else 'only-first'
    (x, y), (u, v) = first['place'], other['place']
    return 'right' if u > x else 'left' if u < x else 'above' if v < y else 'same' if v == y else None


def turn_words(screen, turn):
    return ['--output', screen['name'], '--rotate', turn]


def range_words(screen, value):
    return ['--output', screen['name'], '--set', RANGE, value]


def restore(wishes, ranges):
    """At the start of the session: what was chosen for the screens that are there. wishes: [size, rate, perhaps a turn]."""
    words = []
    for s in read():
        size, rate, turn = ([*(wishes.get(s['id']) or ()), None, None, None])[:3]
        if not s['size']:
            continue
        if rate in s['modes'].get(size, ()) and [size, rate] != [s['size'], s['rate']]:
            words += mode_words(s, size, rate)
        if turn in dict(TURNS) and turn != s['turn']:
            words += turn_words(s, turn)
        if s['range'] and ranges.get(s['id']) in dict(RANGES):
            words += range_words(s, ranges[s['id']])
    if words:
        xrandr(*words)
