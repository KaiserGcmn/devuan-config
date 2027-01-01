"""The layout of the keys and what Caps Lock does, chosen on the Keyboard page of the settings window.

/etc/default/keyboard has the layout of the system. Only the text consoles keep that one: the desktop, its lock
screen and, if that is not switched off, the login screen (login_pointer.py) use the chosen one. desktop.py keeps the
choice and superkeys sets it again at the start and for a keyboard that is plugged in. This module needs no GTK."""
import ctypes as C
import functools
import re
import shlex
import subprocess
import sys

SYSTEM = '/etc/default/keyboard'
NAMES = '/usr/share/X11/xkb/rules/evdev.lst'
# Offered at once; a search finds all others.
LAYOUTS = [('tr', 'Turkish Q'), ('tr(f)', 'Turkish F'), ('us', 'English US'), ('gb', 'English UK'), ('de', 'German'),
           ('fr', 'French'), ('es', 'Spanish'), ('it', 'Italian')]
CAPS = {'lock': None, 'escape': 'caps:escape', 'ctrl': 'ctrl:nocaps', 'off': 'caps:none'}
COMPOSE = {'off': None, 'menu': 'compose:menu', 'rctrl': 'compose:rctrl', 'rwin': 'compose:rwin'}     # this key, then ' and e: é
CAPS_LOCK, NUM_LOCK = 1 << 1, 1 << 4        # LockMask, Mod2Mask


def system():
    """XKBLAYOUT and so on, as the shell reads them."""
    found = {}
    try:
        with open(SYSTEM) as f:
            for word in shlex.split(f.read(), comments=True):
                name, is_one, value = word.partition('=')
                if is_one:
                    found[name] = value
    except (OSError, ValueError):       # no such file, or one that the shell could not read either
        pass
    return found


def usual():
    """The layout of the system, written as in LAYOUTS."""
    now = system()
    layout, variant = now.get('XKBLAYOUT') or 'us', now.get('XKBVARIANT') or ''
    return '%s(%s)' % (layout, variant) if variant.strip(',') else layout


def offered(*others):
    """The usual one, others that are in use now, and the well-known ones."""
    first = [name for name in dict.fromkeys((usual(), *others)) if name and name not in dict(LAYOUTS)]
    return [(name, label(name)) for name in first] + LAYOUTS


@functools.cache
def everything():
    """{'fr(bepo)': 'French (BEPO)'} for all that xkb has."""
    found, part = {}, ''
    try:
        with open(NAMES, encoding='utf-8') as f:
            for line in f:
                words = line.split(None, 1)
                if line.startswith('!'):
                    part = words[1].strip()
                elif len(words) == 2 and part == 'layout' and words[0] != 'custom':
                    found[words[0]] = words[1].strip()
                elif len(words) == 2 and part == 'variant':
                    of, _, name = words[1].partition(': ')
                    found['%s(%s)' % (of, words[0])] = name.strip()
    except OSError:
        pass
    return found


def label(name):
    """Its name in words. The system can have several with a key to change: "us,ru"."""
    layouts, _, variants = name.rstrip(')').partition('(')
    variants = variants.split(',')
    each = ['%s(%s)' % (one, variants[i]) if i < len(variants) and variants[i] else one for i, one in enumerate(layouts.split(','))]
    return ', '.join(dict(LAYOUTS).get(one) or everything().get(one, one) for one in each)


def search(words, most=12):
    """[(name, label)] of the layouts that have all these words, the well-known and the plain ones first."""
    words = words.lower().split()
    short = dict(LAYOUTS)
    found = [(name, short.get(name, text)) for name, text in everything().items()
             if all(w in (text + ' ' + short.get(name, '')).lower() or w == name.partition('(')[0] for w in words)]
    return sorted(found, key=lambda one: (one[0] not in short, '(' in one[0], one[1]))[:most] if words else []


def cannot_type(name):
    """Which letters and numbers of a usual password this layout does not have at all."""
    try:
        words = subprocess.run([*command(name, 'lock'), '-print'], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10).stdout
        table = subprocess.run(['xkbcomp', '-w', '0', '-xkb', '-', '-'], input=words, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ''
    there = {sym.strip() for keys in re.findall(r'\[([^\[\]]*)\]', table) for sym in keys.split(',')}
    return ''.join(c for c in '0123456789abcdefghijklmnopqrstuvwxyz' if c not in there) if table else ''


def valid(name):
    return isinstance(name, str) and (not name or re.fullmatch(r'[a-z]{2,12}(\([\w-]+\))?', name) is not None)


def command(name, caps, compose='off'):
    now = system()
    if name:
        layout, _, variant = name.rstrip(')').partition('(')
    else:
        layout, variant = now.get('XKBLAYOUT') or 'us', now.get('XKBVARIANT') or ''
    options = [o for o in (now.get('XKBOPTIONS') or '').split(',') if o]
    if CAPS[caps]:
        options = [o for o in options if not o.startswith('caps:') and o != 'ctrl:nocaps'] + [CAPS[caps]]
    if COMPOSE[compose]:
        options = [o for o in options if not o.startswith('compose:')] + [COMPOSE[compose]]
    return ['setxkbmap', '-model', now.get('XKBMODEL') or 'pc105', '-layout', layout, '-variant', variant, '-option', '',
            *(word for o in options for word in ('-option', o))]


def use(name, caps, compose='off'):
    if caps != 'lock':                  # if it is on now, no key could switch it off afterwards
        lock_keys(CAPS_LOCK, False)
    try:
        done = subprocess.run(command(name, caps, compose), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        if done.returncode:
            print('setxkbmap: %s' % (done.stderr or done.stdout).strip(), file=sys.stderr, flush=True)
    except (OSError, subprocess.TimeoutExpired) as e:
        print('setxkbmap: %s' % e, file=sys.stderr, flush=True)


def lock_keys(which, on):
    """Switches Caps Lock or Num Lock."""
    x, core = C.CDLL('libX11.so.6'), 0x100      # XkbUseCoreKbd
    x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = C.c_void_p, [C.c_char_p]
    x.XkbLockModifiers.argtypes, x.XCloseDisplay.argtypes = [C.c_void_p] + [C.c_uint] * 3, [C.c_void_p]
    d = x.XOpenDisplay(None)
    if d:
        x.XkbLockModifiers(d, core, which, which if on else 0)
        x.XCloseDisplay(d)
