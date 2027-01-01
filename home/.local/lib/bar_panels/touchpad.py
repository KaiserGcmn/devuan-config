"""The settings of the touchpad: what the Touchpad page changes and superkeys uses.

The settings of the driver (libinput) are properties of the device in the X server. They count at
once but end with the session, so the choices are kept in a file and superkeys sets them again when
the session starts. What was never changed is not in the file and stays as the X server has it. The
swipes are read from the file by superkeys itself. This module needs no GTK."""
import ctypes as C
import os
import sys

from . import choices

FILE = os.path.join(choices.CONFIG, 'touchpad.json')
UNITS_PER_MM = 10       # of the way in the swipe events
SCROLL = 15             # pixels of finger travel per scroll step, the driver's own value

# The defaults of the first six are those of /etc/X11/xorg.conf.d/30-touchpad.conf and of the driver.
DEVICE = {              # setting: (property, type, default)
    'speed': ('libinput Accel Speed', 'FLOAT', 0.6),                    # -1 to 1
    'scroll': ('libinput Scrolling Pixel Distance', 'CARDINAL', SCROLL),    # 10 (fast) to 50 (slow)
    'natural': ('libinput Natural Scrolling Enabled', 'INTEGER', False),
    'tap': ('libinput Tapping Enabled', 'INTEGER', True),
    'drag_lock': ('libinput Tapping Drag Lock Enabled', 'INTEGER', False),
    'off_with_mouse': ('libinput Send Events Mode Enabled', 'INTEGER', False),  # the second of two switches
    'rest_typing': ('libinput Disable While Typing Enabled', 'INTEGER', True),
    'flat': ('libinput Accel Profile Enabled', 'INTEGER', False),       # one switch for each way: adaptive, flat
    'left': ('libinput Left Handed Enabled', 'INTEGER', False),
    'fingers_click': ('libinput Click Method Enabled', 'INTEGER', False),       # the lower edge has buttons, or the fingers count
    'edge': ('libinput Scroll Method Enabled', 'INTEGER', False),       # two fingers, or one at the right edge
}
FIRST_OR_SECOND = 'flat', 'fingers_click', 'edge'       # one of two or three switches is on
ACTIONS = {
    'quick-settings': 'Quick settings',
    'notifications': 'Notifications',
    'one-window': 'One window only',
    'all-windows': 'All windows again',
    'screenshot': 'Screenshot',
    'nothing': 'Nothing',
}
SWIPES = {
    'swipe_length': 8,          # mm
    'right_is_next': True,
    'three_up': 'quick-settings',
    'three_down': 'notifications',
    'four_up': 'one-window',
    'four_down': 'all-windows',
}
DEFAULTS = {**{key: d[2] for key, d in DEVICE.items()}, **SWIPES}
LIMITS = {'speed': (-1, 1), 'scroll': (10, 50), 'swipe_length': (4, 30)}


def valid(key, value):
    if key in LIMITS:
        low, high = LIMITS[key]
        return type(value) in (int, float) and low <= value <= high
    if isinstance(DEFAULTS.get(key), bool):
        return isinstance(value, bool)
    return key in DEFAULTS and isinstance(value, str) and value in ACTIONS


def chosen():
    return choices.read(FILE, valid)


def load():
    return {**DEFAULTS, **chosen()}


def tell_login_screen():
    from . import login_pointer         # it reads this module
    login_pointer.tell()


def save(**changes):
    choices.write(FILE, {**chosen(), **changes})
    if 'speed' in changes:
        tell_login_screen()


def reset():
    """Everything as it was at first."""
    if os.path.exists(FILE):
        os.remove(FILE)
    with Touchpads() as pads:
        pads.set(**{key: d[2] for key, d in DEVICE.items()})
    tell_login_screen()


def apply():
    """Set what was chosen, at the start of the session."""
    wanted = {key: value for key, value in chosen().items() if key in DEVICE}
    if wanted:
        with Touchpads() as pads:
            pads.set(**wanted)


class Devices:
    """Input devices of the X server and their settings, on a connection of their own."""
    SETTINGS = {}           # setting: (property, type, default)
    TYPES = {'INTEGER': (8, C.c_ubyte), 'CARDINAL': (32, C.c_uint32), 'FLOAT': (32, C.c_float)}

    class Info(C.Structure):
        _fields_ = [('id', C.c_int), ('name', C.c_char_p), ('use', C.c_int), ('attachment', C.c_int),
                    ('enabled', C.c_int), ('num_classes', C.c_int), ('classes', C.c_void_p)]

    def __init__(self):
        self.x, self.xi = x, xi = C.CDLL('libX11.so.6'), C.CDLL('libXi.so.6')
        display, atom, intp = C.c_void_p, C.c_ulong, C.POINTER(C.c_int)
        x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = display, [C.c_char_p]
        x.XCloseDisplay.argtypes = x.XFree.argtypes = [C.c_void_p]
        x.XSync.argtypes = [display, C.c_int]
        x.XInternAtom.restype, x.XInternAtom.argtypes = atom, [display, C.c_char_p, C.c_int]
        xi.XIQueryVersion.argtypes = [display, intp, intp]
        xi.XIQueryDevice.restype, xi.XIQueryDevice.argtypes = C.POINTER(self.Info), [display, C.c_int, intp]
        xi.XIFreeDeviceInfo.argtypes = [C.c_void_p]
        xi.XIGetProperty.argtypes = [display, C.c_int, atom, C.c_long, C.c_long, C.c_int, atom] + [C.c_void_p] * 5
        xi.XIChangeProperty.argtypes = [display, C.c_int, atom, atom, C.c_int, C.c_int, C.c_void_p, C.c_int]
        self.d = x.XOpenDisplay(None)
        if not self.d:
            raise OSError('no X display')
        xi.XIQueryVersion(self.d, C.byref(C.c_int(2)), C.byref(C.c_int(2)))
        n = C.c_int()
        found = xi.XIQueryDevice(self.d, 0, C.byref(n))
        self.names = {found[i].id: (found[i].name or b'').decode(errors='replace') for i in range(n.value)}
        self.ids = [found[i].id for i in range(n.value) if self.wanted(found[i].id, found[i].use)]
        xi.XIFreeDeviceInfo(found)

    def wanted(self, device, use):
        """Is this device one of those that the class is for?"""
        raise NotImplementedError

    def has(self, device, name):
        return bool(self.read_property(device, name, 'INTEGER') or self.read_property(device, name, 'FLOAT'))

    def numbers(self, key, value, old):
        """What the property holds for this value: the last number is the switch or the measure."""
        return [*old[:-1], value]

    def value(self, key, numbers):
        return bool(numbers[-1]) if isinstance(self.SETTINGS[key][2], bool) else round(numbers[0], 3)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.x.XCloseDisplay(self.d)

    def atom(self, name):
        return self.x.XInternAtom(self.d, name.encode(), 0)

    def read(self, device, key):
        return self.read_property(device, *self.SETTINGS[key][:2])

    def read_property(self, device, name, form):
        """The numbers of a property; an empty list if the device does not have it."""
        kind, size, count, rest, data = C.c_ulong(), C.c_int(), C.c_ulong(), C.c_ulong(), C.c_void_p()
        failed = self.xi.XIGetProperty(self.d, device, self.atom(name), 0, 8, 0, 0,
                                       *map(C.byref, (kind, size, count, rest, data)))
        if failed or not data.value:
            return []
        bits, number = self.TYPES[form]
        numbers = C.cast(data, C.POINTER(number))[:count.value] if size.value == bits else []
        self.x.XFree(data)
        return numbers

    def now(self):
        """The settings of the first device, without those it does not have."""
        found = {}
        for key in self.SETTINGS if self.ids else ():
            numbers = self.read(self.ids[0], key)
            if numbers:
                found[key] = self.value(key, numbers)
        return found

    def set(self, **changes):
        for key, value in changes.items():
            name, form, _ = self.SETTINGS[key]
            bits, number = self.TYPES[form]
            for device in self.ids:
                old = self.read(device, key)
                if not old:
                    continue
                new = (number * len(old))(*self.numbers(key, value, old))
                self.xi.XIChangeProperty(self.d, device, self.atom(name),
                                         self.atom(form), bits, 0, new, len(old))
                self.x.XSync(self.d, 0)
                if self.read(device, key) != list(new):
                    print('input: the driver did not take %s = %s' % (name, value), file=sys.stderr, flush=True)


class Touchpads(Devices):
    SETTINGS = DEVICE

    def numbers(self, key, value, old):
        if key in FIRST_OR_SECOND:
            return ([0, 1] if value else [1, 0]) + [0] * (len(old) - 2)
        return super().numbers(key, value, old)

    def value(self, key, numbers):
        return bool(numbers[1]) if key in FIRST_OR_SECOND else super().value(key, numbers)

    def wanted(self, device, use):
        return bool(self.read(device, 'tap'))       # only a touchpad can be tapped
