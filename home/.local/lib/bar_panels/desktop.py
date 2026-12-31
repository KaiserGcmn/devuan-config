"""Settings of the desktop that no other program keeps: what the Settings window changes and superkeys
sets again when the session starts or a keyboard or mouse is plugged in, because the X server forgets
them. They are in ~/.config/desktop.json. battery-alerts reads battery_low from there. This module
needs no GTK."""
import ctypes as C
import os
import re
import sys

from . import barline, choices, layout, lettering, popups, screens, tagline
from .touchpad import Devices, tell_login_screen

FILE = os.path.join(choices.CONFIG, 'desktop.json')
SOUNDS_OFF = os.path.join(choices.CONFIG, 'effect-sounds-off')     # a file here silences this client of dwm-sound
DEFAULTS = {
    'repeat_delay': 660, 'repeat_rate': 25,     # ms, times a second: those of the X server
    'key_layout': '', 'key_caps': 'lock',       # '' is the layout of the system (layout.py)
    'key_login': True,                          # the login screen has key_layout too
    'mouse_speed': 0.0, 'mouse_natural': False, 'mouse_left': False, 'mouse_flat': False,
    'lock_after': 0,                            # minutes without a key or the pointer; 0 is never
    'warmth': 4000,                             # K, of night light
    'battery_low': 20,                          # %
    'popup_place': 'top-right', 'popup_time': 8, 'popup_quiet': [],
    'screens': {},                              # name and number of the screen: [size, rate]
    'text_scale': 100, 'terminal_size': 0, 'pointer_size': 0,      # %, points, pixels; 0 is what ~/.Xresources says
    'bar_hide': [], 'bar_date': barline.DATE, 'bar_seconds': True, 'bar_order': [], 'bar_top': False,
    'tag_colours': {},                          # number of the workspace: its colour in the bar (tagline.py)
    'sign_quick': 'power', 'sign_notif': 'bell', 'sign_tint': True,     # the two buttons in the bar (signs.py)
    'lock_hide': [], 'lock_plan': 'all',        # what the lock screen leaves out (lock_info.py); all, time or off
}
LIMITS = {'repeat_delay': (150, 1000), 'repeat_rate': (5, 60), 'mouse_speed': (-1, 1), 'lock_after': (0, 240),
          'warmth': (2500, 6000), 'battery_low': (11, 50), 'popup_time': (2, 60), 'text_scale': (80, 150), 'terminal_size': (0, 24), 'pointer_size': (0, 128)}
LOCK_PARTS = {'month': 'Month', 'notifications': 'New notifications', 'battery': 'Battery', 'network': 'Network'}
KEYBOARD, MOUSE, POPUPS, BAR = ('repeat_delay', 'repeat_rate'), *(tuple(k for k in DEFAULTS if k.startswith(word))
                                                                  for word in ('mouse', 'popup', 'bar_'))
SIGNS = {'sign_quick': ('power', 'menu', 'tiles', 'dots', 'sliders', 'gear', 'system'),      # as in signs.py
         'sign_notif': ('bell', 'bubble', 'letter', 'tray', 'flag')}
LETTERS = 'text_scale', 'terminal_size', 'pointer_size'
KEYS = 'key_layout', 'key_caps'


class Mice(Devices):
    """Everything with a pointer speed that is not a touchpad."""
    SETTINGS = {
        'mouse_speed': ('libinput Accel Speed', 'FLOAT', 0.0),
        'mouse_natural': ('libinput Natural Scrolling Enabled', 'INTEGER', False),
        'mouse_left': ('libinput Left Handed Enabled', 'INTEGER', False),
        # One switch for each way: the faster the hand, the faster the pointer; always the same.
        'mouse_flat': ('libinput Accel Profile Enabled', 'INTEGER', False),
    }

    def wanted(self, device, use):
        name = self.names[device]
        if name.endswith(' Mouse') and name[:-len('Mouse')] + 'Touchpad' in self.names.values():
            return False        # the touchpad for a system without a driver for it: it never moves
        return self.has(device, 'libinput Accel Speed') and not self.has(device, 'libinput Tapping Enabled')

    def numbers(self, key, value, old):
        if key == 'mouse_flat':
            return ([0, 1] if value else [1, 0]) + [0] * (len(old) - 2)
        return super().numbers(key, value, old)

    def value(self, key, numbers):
        return bool(numbers[1]) if key == 'mouse_flat' else super().value(key, numbers)


class Keyboards(Devices):
    """All keyboards: a new one starts with the server's own repeat rate."""
    MASTER, SLAVE = 2, 4

    def wanted(self, device, use):
        return use in (self.MASTER, self.SLAVE)

    def repeat(self, delay, rate):
        lib = self.x
        lib.XkbSetAutoRepeatRate.argtypes = [C.c_void_p] + [C.c_uint] * 3
        for device in self.ids:
            lib.XkbSetAutoRepeatRate(self.d, device, delay, round(1000 / rate))
        lib.XSync(self.d, 0)


def valid(key, value):
    if key in LIMITS:
        low, high = LIMITS[key]
        return type(value) in (int, float) and low <= value <= high
    if key == 'tag_colours':
        return tagline.valid(value)
    if key in SIGNS:
        return value in SIGNS[key] or isinstance(value, str) and re.fullmatch('own(-[0-9a-f]{8})?', value) is not None
    if key == 'popup_place':
        return value in popups.PLACES
    if key == 'popup_quiet':
        return isinstance(value, list) and all(isinstance(name, str) for name in value)
    if key in ('bar_hide', 'lock_hide'):
        return isinstance(value, list) and set(value) <= set(barline.PANELS if key == 'bar_hide' else LOCK_PARTS)
    if key == 'bar_order':
        return isinstance(value, list) and set(map(str, value)) <= set(barline.ORDER) and len(set(map(str, value))) == len(value)
    if key == 'bar_date':
        return value in barline.DATES
    if key == 'lock_plan':
        return value in ('all', 'time', 'off')
    if key == 'key_layout':
        return layout.valid(value)
    if key == 'key_caps':
        return value in layout.CAPS
    return key in DEFAULTS and type(value) is type(DEFAULTS[key])


def load():
    return {**DEFAULTS, **choices.read(FILE, valid)}


def save(**changes):
    """Keep these and use them at once; what is at its default leaves the file."""
    before = choices.read(FILE, valid)
    now = {**before, **changes}
    choices.write(FILE, {key: value for key, value in now.items() if value != DEFAULTS[key]})
    if any(now.get(key, DEFAULTS[key]) != before.get(key, DEFAULTS[key]) for key in KEYS):
        set_keys()
    if set(changes) & set(KEYBOARD):
        set_keyboards()
    if set(changes) & set(MOUSE):
        with Mice() as mice:
            mice.set(**{key: value for key, value in changes.items() if key in MOUSE})
    if set(changes) & {*MOUSE, 'key_layout', 'key_login'}:
        tell_login_screen()
    if 'lock_after' in changes:
        set_lock(changes['lock_after'])
    if set(changes) & {*POPUPS, 'bar_top'}:
        wish = load()
        popups.use(*(None if wish[key] == DEFAULTS[key] else wish[key] for key in ('popup_place', 'popup_time')),
                   wish['popup_quiet'], wish['bar_top'])
    if set(changes) & set(BAR):
        wish = load()
        barline.use(wish['bar_hide'], wish['bar_date'], wish['bar_seconds'], wish['bar_order'])
    if set(changes) & {'tag_colours', 'bar_top'}:
        wish = load()
        tagline.use(wish['tag_colours'], wish['bar_top'])
    if set(changes) & set(LETTERS):
        wish = load()
        lettering.use(*(None if wish[key] == DEFAULTS[key] else wish[key] for key in LETTERS),
                      wish['pointer_size'] != before.get('pointer_size', 0))


def set_keys():
    now = load()
    layout.use(now['key_layout'], now['key_caps'])


def set_keyboards():
    now = load()
    with Keyboards() as keyboards:
        keyboards.repeat(now['repeat_delay'], now['repeat_rate'])


def set_lock(minutes):
    """The X server tells xss-lock when nothing was touched for so long, and xss-lock runs dwm-lock."""
    lib = C.CDLL('libX11.so.6')
    lib.XOpenDisplay.restype, lib.XOpenDisplay.argtypes = C.c_void_p, [C.c_char_p]
    lib.XSetScreenSaver.argtypes, lib.XCloseDisplay.argtypes = [C.c_void_p] + [C.c_int] * 4, [C.c_void_p]
    d = lib.XOpenDisplay(None)
    if d:
        lib.XSetScreenSaver(d, round(minutes * 60), 0, 2, 2)    # 2: blanking as it is
        lib.XCloseDisplay(d)


def new_device():
    """A keyboard or a mouse was plugged in."""
    chosen = choices.read(FILE, valid)
    if set(chosen) & set(KEYS):
        set_keys()
    if set(chosen) & set(KEYBOARD):
        set_keyboards()
    mouse = {key: value for key, value in chosen.items() if key in MOUSE}
    if mouse:
        with Mice() as mice:
            mice.set(**mouse)


def apply():
    """At the start of the session. Only what was changed is touched."""
    chosen = choices.read(FILE, valid)
    new_device()
    tell_login_screen()
    if chosen.get('lock_after'):
        set_lock(chosen['lock_after'])
    if chosen.get('screens'):
        try:
            screens.restore(chosen['screens'])
        except (OSError, screens.Failed) as e:
            print('screens: %s' % e, file=sys.stderr, flush=True)


def sound_on(client):
    return not os.path.exists(os.path.join(SOUNDS_OFF, client))


def set_sound(client, on):
    mark = os.path.join(SOUNDS_OFF, client)
    if on:
        if os.path.exists(mark):
            os.remove(mark)
    else:
        os.makedirs(SOUNDS_OFF, exist_ok=True)
        open(mark, 'w').close()
