"""The settings inside the camera (V4L2 controls). They stay in the camera until it loses power, so
other programs get the same picture. Only the exposure becomes automatic again when the camera rests:
what is right for one lamp would leave a call in the dark."""
import fcntl
import os
import struct

SETTINGS = (('brightness', 'Brightness', 0x980900), ('contrast', 'Contrast', 0x980901),
            ('colour', 'Colour', 0x980902), ('gamma', 'Gamma', 0x980910), ('sharpness', 'Sharpness', 0x98091b),
            ('backlight', 'Against the light', 0x98091c))
# What the camera does by itself or by hand: key, name, control, its value by hand, the sliders for it.
BY_HAND = (('exposure', 'Exposure', 0x9A0901, 1, (('time', 'Time', 0x9A0902), ('gain', 'Gain', 0x980913))),
           ('white', 'White balance', 0x98090C, 0, (('warmth', 'Warmth', 0x98091A),)))
BEGIN = {'time': 333, 'gain': 100}      # near to what the camera does by itself in a room
TIMES = 10, 2500                        # 1 ms to a quarter of a second, in steps of 0.1 ms
SHARES = 'time', 'gamma'                # their sliders move by shares, else half of it would be in the first tenth
FORGET = 'time', 'gain'                 # not remembered for the next start
LIFT = 'lift'                           # the gain while the exposure is automatic, see light.py
MAINS = 0x980918                    # lamps flicker with the mains: 1 is 50 Hz, 2 is 60 Hz
SLOWER = 0x9A0903                   # 1: in the dark the camera may expose longer and send fewer pictures (20 a second, not 30)
QUERY, GET, SET = 0xC0445624, 0xC008561B, 0xC008561C    # VIDIOC_QUERYCTRL, VIDIOC_G_CTRL, VIDIOC_S_CTRL
UNUSABLE, INACTIVE = 0x0001 | 0x0004, 0x0010        # disabled or read only; not while the camera does it by itself


def crisp(low, high, own):
    """The camera is soft by itself. A third of the way to the sharpest shows twice the fine detail for hardly any
    grain; half way and more draws lines around things (measured on 2026-12-25, 4 of 6 instead of 3)."""
    return low, high, own + round((high - own) / 3)


def steady(time, mains):
    """The nearest time in which a lamp flickers a whole number of times: then there are no stripes."""
    period = 10000 / (2 * mains)
    return time if time < period else round(round(time / period) * period)


class Controls:
    def __init__(self, node):
        self.node = node
        self.ranges = {}            # key: (lowest, highest, what it is if the user chooses nothing)
        self.alone = {}             # key of BY_HAND: the value with which the camera does it by itself
        self.slower = None          # what SLOWER was before, for the next program
        self.known = {}             # {control: what was written last}
        fd = os.open(node, os.O_RDWR | os.O_NONBLOCK)
        try:
            for key, _name, number in SETTINGS:
                self.ask(fd, key, number, UNUSABLE | INACTIVE)
            for group, _name, switch, by_hand, sliders in BY_HAND:
                own = self.query(fd, switch)
                if own and not own[3] & UNUSABLE and own[2] != by_hand:
                    for key, _name, number in sliders:
                        self.ask(fd, key, number, UNUSABLE)
                    if sliders[0][0] in self.ranges:
                        self.alone[group] = own[2]
            if self.query(fd, SLOWER):
                now = bytearray(struct.pack('Ii', SLOWER, 0))
                fcntl.ioctl(fd, GET, now)
                self.slower = struct.unpack('Ii', now)[1]
        finally:
            os.close(fd)
        if 'sharpness' in self.ranges:
            self.ranges['sharpness'] = crisp(*self.ranges['sharpness'])
        if 'time' in self.ranges:
            low, high, own = self.ranges['time']
            self.ranges['time'] = max(low, TIMES[0]), min(high, TIMES[1]), own

    @staticmethod
    def query(fd, number):
        data = bytearray(68)
        struct.pack_into('I', data, 0, number)
        try:
            fcntl.ioctl(fd, QUERY, data)
        except OSError:
            return None             # this camera does not have it
        low, high, _step, own, flags = struct.unpack_from('iiiiI', data, 40)
        return low, high, own, flags

    def ask(self, fd, key, number, not_with):
        found = self.query(fd, number)
        if found and not found[3] & not_with and found[0] < found[1]:
            self.ranges[key] = found[:3]

    def values(self, picture, mains, only=None):
        """What to write, in this order. picture: {key: value}; what is missing gets the camera's own value.
        only: a group of BY_HAND, and nothing else."""
        def value(key):
            low, high, own = self.ranges[key]
            return max(low, min(high, picture.get(key, own)))
        found = [(number, value(key)) for key, _name, number in SETTINGS if key in self.ranges] if only is None else []
        for group, _name, switch, by_hand, sliders in BY_HAND:
            if group in self.alone and only in (None, group):
                hand = is_by_hand(picture, group)
                if not hand and 'gain' in self.ranges and group == 'exposure':
                    found.append((0x980913, picture.get(LIFT, self.ranges['gain'][2])))
                found.append((switch, by_hand if hand else self.alone[group]))
                if hand:
                    found += [(number, steady(value(key), mains) if key == 'time' else value(key))
                              for key, _name, number in sliders if key in self.ranges]
        return found

    def write_light(self, picture, mains):
        """Only what is new of the exposure and the gain, because each setting takes the camera up to 12 ms."""
        fd = os.open(self.node, os.O_RDWR | os.O_NONBLOCK)
        try:
            for number, value in self.values(picture, mains, 'exposure'):
                if self.known.get(number) != value:
                    fcntl.ioctl(fd, SET, struct.pack('Ii', number, value))
                    self.known[number] = value
                    if number == BY_HAND[0][2]:         # it has its own exposure in the meantime
                        self.known.pop(BY_HAND[0][4][0][2], None)
        finally:
            os.close(fd)

    def write(self, picture, mains, slower=None):
        """slower: may the camera send fewer pictures in the dark? None: as it was before this program."""
        fd = os.open(self.node, os.O_RDWR | os.O_NONBLOCK)
        try:
            self.known = dict(self.values(picture, mains))
            for number, value in self.known.items():
                fcntl.ioctl(fd, SET, struct.pack('Ii', number, value))
            try:
                fcntl.ioctl(fd, SET, struct.pack('Ii', MAINS, 2 if mains == 60 else 1))
            except OSError:
                pass                # not every camera has it
            if self.slower is not None:
                fcntl.ioctl(fd, SET, struct.pack('Ii', SLOWER, self.slower if slower is None else slower))
        finally:
            os.close(fd)


def is_by_hand(picture, group):
    return any(key in picture for name, _n, _c, _v, sliders in BY_HAND if name == group for key, _name, _number in sliders)


def remembered(picture):
    return {key: value for key, value in picture.items() if key not in FORGET}
