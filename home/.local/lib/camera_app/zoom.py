"""Zoom: which part of the camera's picture is shown, taken, recorded and searched for QR codes."""
import sys

from gi.repository import Gst

Gst.init(None)
WIDTH, HEIGHT = 1920, 1080
UNITS = WIDTH // 32         # the part is a multiple of 32 x 18 pixels, so it is always 16:9 and even
MOST = 4


class Zoom:
    def __init__(self):
        self.near = 1.0     # 1 is the whole picture
        self.left = self.top = 0.0
        self.changing = set()       # the elements that wait for their next picture

    def size(self):
        units = round(UNITS / self.near)
        return units * 32, units * 18

    def box(self):
        """Left, top, width and height of the part, in pixels of the camera."""
        return (int(self.left) & ~1, int(self.top) & ~1, *self.size())

    def part(self):
        """The same as shares of the camera's picture."""
        left, top, width, height = self.box()
        return left / WIDTH, top / HEIGHT, width / WIDTH, height / HEIGHT

    def place(self, left, top):
        width, height = self.size()
        self.left, self.top = max(0, min(WIDTH - width, left)), max(0, min(HEIGHT - height, top))

    def to(self, near, x=0.5, y=0.5):
        """x and y: the spot in the part, 0 to 1, that stays where it is."""
        width, height = self.size()
        at_x, at_y = self.left + x * width, self.top + y * height
        self.near = max(1.0, min(float(MOST), near))
        width, height = self.size()
        self.place(at_x - x * width, at_y - y * height)

    def move(self, x, y):
        """By a share of the part."""
        width, height = self.size()
        self.place(self.left + x * width, self.top + y * height)

    def write(self, crop):
        left, top, width, height = self.box()
        for name, value in (('left', left), ('top', top), ('right', WIDTH - left - width), ('bottom', HEIGHT - top - height)):
            crop.set_property(name, value)

    def apply(self, crop):
        """crop: a videocrop element. If it runs, it changes just before its next picture and in the
        thread of the pictures: videocrop crashes when that happens in the middle of one."""
        if crop.get_state(0)[1] == Gst.State.NULL:
            self.write(crop)
        elif crop not in self.changing:
            self.changing.add(crop)
            crop.get_static_pad('sink').add_probe(Gst.PadProbeType.BUFFER, self.on_picture, crop)

    def on_picture(self, _pad, _info, crop):
        self.changing.discard(crop)         # first, so that a change from now on asks again
        self.write(crop)
        return Gst.PadProbeReturn.REMOVE

    def cut(self, jpeg):
        """The part of a photo, neither made larger nor changed in its colours. Without zoom it stays
        exactly as the camera made it."""
        if self.size() == (WIDTH, HEIGHT):
            return jpeg
        pipe = Gst.parse_launch('appsrc name=in format=time caps=image/jpeg,framerate=1/1 ! jpegdec ! videocrop name=crop '
                                '! jpegenc quality=95 ! appsink name=out sync=false')
        self.write(pipe.get_by_name('crop'))
        try:
            pipe.set_state(Gst.State.PLAYING)
            pipe.get_by_name('in').emit('push-buffer', Gst.Buffer.new_wrapped(jpeg))
            pipe.get_by_name('in').emit('end-of-stream')
            sample = pipe.get_by_name('out').emit('try-pull-sample', 3 * Gst.SECOND)
            if sample is None:      # better the whole photo than none
                print('camera: the photo could not be cut to the zoom', file=sys.stderr)
                return jpeg
            buffer = sample.get_buffer()
            return buffer.extract_dup(0, buffer.get_size())
        finally:
            pipe.set_state(Gst.State.NULL)
