"""Settings of the desktop that no other program keeps: what the Settings window changes and superkeys
sets again when the session starts or a keyboard or mouse is plugged in, because the X server forgets
them. They are in ~/.config/desktop.json. battery-alerts reads battery_low from there. This module
needs no GTK."""
import ctypes as C
import os
import re
import subprocess
import sys

from . import barline, choices, layout, lettering, popups, prompt, screens, tagline, windows
from .touchpad import Devices, tell_login_screen

FILE = os.path.join(choices.CONFIG, 'desktop.json')
DEFAULTS = {
    'repeat_delay': 660, 'repeat_rate': 25,     # ms, times a second: those of the X server
    'key_layout': '', 'key_caps': 'lock',       # '' is the layout of the system (layout.py)
    'key_login': True,                          # the login screen has key_layout too
    'key_compose': 'off', 'key_num': False,     # two keys for one sign; Num Lock on from the start
    'key_sticky': False, 'key_pointer': False,  # Shift and so on stay until the next key; the number pad moves the pointer
    'mouse_speed': 0.0, 'mouse_natural': False, 'mouse_left': False, 'mouse_flat': False, 'mouse_middle': False, 'mouse_hold': False,
    'lock_after': 0,                            # minutes without a key or the pointer; 0 is never
    'warmth': 4000,                             # K, of night light
    'battery_low': 20,                          # %
    'popup_place': 'top-right', 'popup_time': 8, 'popup_quiet': [],
    'screens': {},                              # name and number of the screen: [size, rate, and if it is turned how]
    'screen_range': {}, 'screen_off': 0,        # the same: its black and white; minutes without a key or the pointer, 0 is never
    'night_hours': [], 'quiet_hours': [],       # [from, to] for night light and do not disturb (hours.py); [] is not by the clock
    'lid': 'lock',                              # or nothing (hours.py)
    'sound_loud': False,                        # the volume goes up to 150 %; dwm-volume reads it too
    'bt_ask': [],                               # addresses of Bluetooth devices that do not connect by themselves
    'tiles_hide': [], 'tiles_more': [], 'tiles_order': [],      # of quick settings: left out, asked for, and from the first to the last
    'quick_hide': [],                           # the other parts of quick settings that are left out
    **windows.DEFAULTS,                         # how dwm lays out the windows
    'text_scale': 100, 'terminal_size': 0, 'pointer_size': 0,      # %, points, pixels; 0 is what ~/.Xresources says
    'bar_hide': [], 'bar_date': barline.DATE, 'bar_seconds': True, 'bar_order': [], 'bar_uptime': False, 'bar_top': False,
    'bar_height': 0, 'bar_text': tagline.TEXT, 'bar_symbols': tagline.SYMBOLS,     # pixels, points, pixels; 0 is as the text needs it
    'pause_unplugged': True,                    # music and videos, when the headphones go (audio-leds reads it)
    'tag_colours': {},                          # number of the workspace: its colour in the bar (tagline.py)
    'tag_neon': 'off',                          # light around the numbers: off, shown (only the one that is shown) or all
    'sign_quick': 'power', 'sign_notif': 'bell', 'sign_quiet': 'mute', 'sign_tint': True,     # the symbols in the bar (signs.py)
    'sign_colours': {},                         # a colour of its own for 'quick' or 'notif'
    'sign_neon': [],                            # those of the two that glow
    **prompt.DEFAULTS,                          # what bash writes before a command
    'lock_hide': [], 'lock_plan': 'all',        # what the lock screen leaves out (lock_info.py); all, time or off
}
LIMITS = {'repeat_delay': (150, 1000), 'repeat_rate': (5, 60), 'mouse_speed': (-1, 1), 'lock_after': (0, 240),
          'warmth': (2500, 6000), 'battery_low': (11, 50), 'popup_time': (2, 60), 'text_scale': (80, 150), 'terminal_size': (0, 24), 'pointer_size': (0, 128),
          'screen_off': (0, 240), **windows.LIMITS, **tagline.SIZES, 'bar_height': (0, tagline.SIZES['bar_height'][1])}
LOCK_PARTS = {'month': 'Month', 'notifications': 'New notifications', 'battery': 'Battery', 'network': 'Network'}
KEYBOARD, MOUSE, POPUPS = ('repeat_delay', 'repeat_rate'), *(tuple(k for k in DEFAULTS if k.startswith(word)) for word in ('mouse', 'popup'))
BAR = 'bar_hide', 'bar_date', 'bar_seconds', 'bar_order', 'bar_uptime'       # slstatus writes these
SIZE = tuple(tagline.SIZES)
SIGNS = {'sign_quick': ('power', 'menu', 'tiles', 'dots', 'sliders', 'gear', 'iris', 'system'),      # as in signs.py
         'sign_notif': ('bell', 'bubble', 'letter', 'tray', 'flag'), 'sign_quiet': ('mute', 'enso', 'gate', 'eye', 'sleep')}
QUIET = os.path.join(choices.CONFIG, 'bar-signs', 'shown-quiet.png')     # the sign for do not disturb as dwm draws it, if it is not the usual one
LETTERS = 'text_scale', 'terminal_size', 'pointer_size'
KEYS = 'key_layout', 'key_caps', 'key_compose'
HELP = 'key_sticky', 'key_pointer'
OFF_AFTER = ((0, 'Never'), (2, '2 min'), (5, '5 min'), (10, '10 min'), (15, '15 min'), (30, '30 min'))
TILES = {'wifi': 'Wi-Fi or cable', 'bluetooth': 'Bluetooth', 'air': 'Airplane mode', 'dnd': 'Do not disturb', 'mic': 'Microphone',
         'camera': 'Camera', 'power': 'Power mode', 'kbd': 'Keyboard light', 'night': 'Night light', 'care': 'Battery care'}
EXTRA = 'night', 'care'         # these are there only when they are asked for
PARTS = 'slider light', 'slider volume', 'slider mic', 'battery', 'touchpad', 'look', 'shot'
QUICK = 'tiles_hide', 'tiles_more', 'tiles_order', 'quick_hide'


class Mice(Devices):
    """Everything with a pointer speed that is not a touchpad."""
    SETTINGS = {
        'mouse_speed': ('libinput Accel Speed', 'FLOAT', 0.0),
        'mouse_natural': ('libinput Natural Scrolling Enabled', 'INTEGER', False),
        'mouse_left': ('libinput Left Handed Enabled', 'INTEGER', False),
        # One switch for each way: the faster the hand, the faster the pointer; always the same.
        'mouse_flat': ('libinput Accel Profile Enabled', 'INTEGER', False),
        'mouse_middle': ('libinput Middle Emulation Enabled', 'INTEGER', False),
        'mouse_hold': ('libinput Scroll Method Enabled', 'INTEGER', False),     # the last of its three switches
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


TWO_KEYS = 1 << 6       # XkbAX_TwoKeysMask


class Controls(C.Structure):
    """The start of XkbControlsRec, up to what is needed here."""
    _fields_ = [('bytes', C.c_ubyte * 3), ('mods', C.c_ubyte * 8), ('enabled', C.c_uint), ('numbers', C.c_ushort * 9), ('options', C.c_ushort)]


class Keyboard(C.Structure):
    """The start of XkbDescRec."""
    _fields_ = [('display', C.c_void_p), ('flags', C.c_ushort), ('device', C.c_ushort), ('keycodes', C.c_ubyte * 2), ('controls', C.POINTER(Controls))]


class Keyboards(Devices):
    """All keyboards: a new one starts with the server's own repeat rate."""
    MASTER, SLAVE = 2, 4

    def wanted(self, device, use):
        return use in (self.MASTER, self.SLAVE)

    def help(self, sticky, pointer):
        """Keys one after the other, and a number pad that moves the pointer. By itself the server ends both after two minutes
        without a key, and the first as soon as two keys are down together, such as for a shortcut. Not here: the switch decides."""
        lib, stay = self.x, sticky or pointer
        switches = ((1 << 3, sticky), (1 << 4, pointer), (1 << 7, not stay))    # XkbStickyKeysMask, XkbMouseKeysMask, XkbAccessXTimeoutMask
        lib.XkbChangeEnabledControls.argtypes = [C.c_void_p] + [C.c_uint] * 3
        lib.XkbGetMap.restype, lib.XkbGetMap.argtypes = C.POINTER(Keyboard), [C.c_void_p, C.c_uint, C.c_uint]
        lib.XkbGetControls.argtypes = lib.XkbSetControls.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(Keyboard)]
        lib.XkbFreeKeyboard.argtypes = [C.POINTER(Keyboard), C.c_uint, C.c_int]
        for device in self.ids:
            lib.XkbChangeEnabledControls(self.d, device, sum(mask for mask, _ in switches), sum(mask for mask, on in switches if on))
            keyboard = lib.XkbGetMap(self.d, 0, device)
            if not keyboard:
                continue
            if lib.XkbGetControls(self.d, 1 << 3, keyboard) == 0 and keyboard.contents.controls:
                now = keyboard.contents.controls.contents
                options = now.options & ~TWO_KEYS if sticky else now.options | TWO_KEYS
                if options != now.options:
                    now.options = options
                    lib.XkbSetControls(self.d, 1 << 3, keyboard)
            lib.XkbFreeKeyboard(keyboard, 0, 1)
        lib.XSync(self.d, 0)

    def repeat(self, delay, rate):
        lib = self.x
        lib.XkbSetAutoRepeatRate.argtypes = [C.c_void_p] + [C.c_uint] * 3
        for device in self.ids:
            lib.XkbSetAutoRepeatRate(self.d, device, delay, round(1000 / rate))
        lib.XSync(self.d, 0)


def valid(key, value):
    if key in prompt.DEFAULTS:
        return prompt.valid(key, value)
    if key in LIMITS:
        low, high = LIMITS[key]
        return type(value) in (int, float) and low <= value <= high
    if key == 'tag_colours':
        return tagline.valid(value)
    if key == 'sign_colours':
        return tagline.valid(value, ('quick', 'notif'))
    if key in SIGNS:
        return value in SIGNS[key] or isinstance(value, str) and re.fullmatch('own(-[0-9a-f]{8})?', value) is not None
    if key == 'popup_place':
        return value in popups.PLACES
    if key in windows.CHOICES:
        return value in windows.CHOICES[key]
    if key in ('night_hours', 'quiet_hours'):
        return value == [] or isinstance(value, list) and len(value) == 2 and all(type(h) is int and 0 <= h < 24 for h in value)
    if key == 'lid':
        return value in ('lock', 'nothing')
    if key == 'tag_neon':
        return value in ('off', 'shown', 'all')
    if key == 'sign_neon':
        return isinstance(value, list) and set(map(str, value)) <= {'quick', 'notif'}
    if key in QUICK:
        names = {'tiles_more': EXTRA, 'quick_hide': PARTS}.get(key, TILES)
        return isinstance(value, list) and set(map(str, value)) <= set(names) and len(set(map(str, value))) == len(value)
    if key == 'key_compose':
        return value in layout.COMPOSE
    if key in ('popup_quiet', 'bt_ask'):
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


def tile_order(wish):
    return barline.in_order(wish['tiles_order'], tuple(TILES))


def has_tile(wish, name, light):
    """light: the brightness can be changed. Its row has a button for night light, which needs no tile then."""
    if name in wish['tiles_hide']:
        return False
    return name not in EXTRA or name in wish['tiles_more'] or name == 'night' and not (light and 'slider light' not in wish['quick_hide'])


def loudest():
    """How far the sliders for the volume go, in percent."""
    return 150 if load()['sound_loud'] else 100


def save(**changes):
    """Keep these and use them at once; what is at its default leaves the file."""
    before = choices.read(FILE, valid)
    now = {**before, **changes}
    choices.write(FILE, {key: value for key, value in now.items() if value != DEFAULTS[key]})
    if any(now.get(key, DEFAULTS[key]) != before.get(key, DEFAULTS[key]) for key in KEYS):
        set_keys()
    if set(changes) & {*KEYBOARD, *HELP}:
        set_keyboards()
    if 'key_num' in changes:
        layout.lock_keys(layout.NUM_LOCK, changes['key_num'])
    if 'screen_off' in changes:
        set_off(changes['screen_off'])
    if set(changes) & set(MOUSE):
        with Mice() as mice:
            mice.set(**{key: value for key, value in changes.items() if key in MOUSE})
    if set(changes) & {*MOUSE, 'key_layout', 'key_login'}:
        tell_login_screen()
    if 'lock_after' in changes:
        set_lock(changes['lock_after'])
    wish = load()
    if set(changes) & {*POPUPS, 'bar_top'} or set(changes) & set(SIZE) and wish['popup_place'].startswith('top') == wish['bar_top']:
        popups.use(*(None if wish[key] == DEFAULTS[key] else wish[key] for key in ('popup_place', 'popup_time')),
                   wish['popup_quiet'], wish['bar_top'], tagline.height(*(wish[key] for key in SIZE)))
    if set(changes) & set(BAR):
        barline.use(*(wish[key] for key in BAR))
    for_dwm = set(changes) & {'tag_colours', 'tag_neon', 'bar_top', *SIZE, *windows.DEFAULTS, 'sign_quiet', 'sign_tint'}
    if for_dwm:
        tagline.use(wish['tag_colours'], wish['bar_top'], *(wish[key] for key in SIZE),
                    more='bar neon %s\n' % wish['tag_neon'] * (wish['tag_neon'] != 'off') + windows.lines(wish) + quiet_sign(wish))
    if for_dwm or set(changes) & set(BAR):      # dwm draws the panels too
        tagline.renew()
    if set(changes) & set(prompt.DEFAULTS):
        prompt.use({key: wish[key] for key in prompt.DEFAULTS})
    if set(changes) & set(LETTERS):
        lettering.use(*(None if wish[key] == DEFAULTS[key] else wish[key] for key in LETTERS),
                      wish['pointer_size'] != before.get('pointer_size', 0))


def quiet_sign(wish):
    """The line for dwm about its sign for do not disturb; nothing for the usual one, which it draws by itself."""
    if wish['sign_quiet'] != DEFAULTS['sign_quiet']:
        from . import signs         # needs GTK
        return signs.for_dwm(QUIET, wish['sign_quiet'], wish['sign_tint'], wish['bar_symbols'])
    if os.path.exists(QUIET):
        os.remove(QUIET)
    return ''


def set_keys():
    now = load()
    layout.use(now['key_layout'], now['key_caps'], now['key_compose'])
    if any(now[key] for key in HELP):       # a new layout brings these back to what they usually are
        set_keyboards()


def set_keyboards():
    now = load()
    with Keyboards() as keyboards:
        keyboards.repeat(now['repeat_delay'], now['repeat_rate'])
        keyboards.help(*(now[key] for key in HELP))


def set_lock(minutes):
    """The X server tells xss-lock when nothing was touched for so long, and xss-lock runs dwm-lock."""
    lib = C.CDLL('libX11.so.6')
    lib.XOpenDisplay.restype, lib.XOpenDisplay.argtypes = C.c_void_p, [C.c_char_p]
    lib.XSetScreenSaver.argtypes, lib.XCloseDisplay.argtypes = [C.c_void_p] + [C.c_int] * 4, [C.c_void_p]
    d = lib.XOpenDisplay(None)
    if d:
        lib.XSetScreenSaver(d, round(minutes * 60), 0, 2, 2)    # 2: blanking as it is
        lib.XCloseDisplay(d)


def set_off(minutes):
    """The X server turns the screens off when nothing was touched for so long; the next key brings them back."""
    time = str(round(minutes * 60))
    subprocess.run(['xset', 'dpms', time, time, time] if minutes else ['xset', '-dpms'], timeout=5)


def new_device():
    """A keyboard or a mouse was plugged in."""
    chosen = choices.read(FILE, valid)
    if set(chosen) & set(KEYS):
        set_keys()
    if set(chosen) & {*KEYBOARD, *HELP}:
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
    if chosen.get('screen_off'):
        set_off(chosen['screen_off'])
    if chosen.get('key_num'):
        layout.lock_keys(layout.NUM_LOCK, True)
    if chosen.get('screens') or chosen.get('screen_range'):
        try:
            screens.restore(chosen.get('screens', {}), chosen.get('screen_range', {}))
        except (OSError, screens.Failed) as e:
            print('screens: %s' % e, file=sys.stderr, flush=True)
