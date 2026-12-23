"""The settings inside the camera (V4L2 controls). They stay in the camera until it loses power, so
other programs get the same picture."""
import fcntl
import os
import struct

SETTINGS = (('brightness', 'Brightness', 0x980900), ('contrast', 'Contrast', 0x980901),
            ('colour', 'Colour', 0x980902), ('sharpness', 'Sharpness', 0x98091b),
            ('backlight', 'Against the light', 0x98091c))
MAINS = 0x980918                    # lamps flicker with the mains: 1 is 50 Hz, 2 is 60 Hz
QUERY, SET = 0xC0445624, 0xC008561C     # VIDIOC_QUERYCTRL, VIDIOC_S_CTRL
UNUSABLE = 0x0001 | 0x0004 | 0x0010     # disabled, read only, inactive


class Controls:
    def __init__(self, node):
        self.node = node
        self.ranges = {}            # key: (lowest, highest, the camera's own value)
        fd = os.open(node, os.O_RDWR | os.O_NONBLOCK)
        try:
            for key, _name, number in SETTINGS:
                data = bytearray(68)
                struct.pack_into('I', data, 0, number)
                try:
                    fcntl.ioctl(fd, QUERY, data)
                except OSError:
                    continue        # this camera does not have it
                low, high, _step, own, flags = struct.unpack_from('iiiiI', data, 40)
                if not flags & UNUSABLE and low < high:
                    self.ranges[key] = low, high, own
        finally:
            os.close(fd)

    def write(self, picture, mains):
        """picture: {key: value}; what is missing gets the camera's own value."""
        values = [(number, max(self.ranges[key][0], min(self.ranges[key][1], picture.get(key, self.ranges[key][2]))))
                  for key, _name, number in SETTINGS if key in self.ranges]
        fd = os.open(self.node, os.O_RDWR | os.O_NONBLOCK)
        try:
            for number, value in values:
                fcntl.ioctl(fd, SET, struct.pack('Ii', number, value))
            try:
                fcntl.ioctl(fd, SET, struct.pack('Ii', MAINS, 2 if mains == 60 else 1))
            except OSError:
                pass                # not every camera has it
        finally:
            os.close(fd)
