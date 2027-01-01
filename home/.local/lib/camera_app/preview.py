"""The moving picture of the camera.

The quick way: the graphics chip draws it by itself, see direct.py. The other one, for a system where that does
not work: GStreamer makes a picture in the memory, already cut, mirrored and in the size of the window.

GStreamer's own widget for that (gtksink) reads a picture out of the graphics chip when GTK draws, and
Intel's video driver (iHD) crashed when the thread of the pictures changed the zoom or the size at that
moment. It also takes a new size and the first picture of that size one after the other, and a drawing in
between fails. Here the thread of the pictures copies each one, and it comes together with its size."""
import math
import sys
import time

import cairo
import gi

gi.require_version('GstVideo', '1.0')
from gi.repository import GLib, Gst, GstVideo, Gtk

from bar_panels import colors
from .direct import open_direct

STAYS, FADES = 1.2, 0.4         # seconds that the sign of a spot can be seen after its light is right


class Preview(Gtk.DrawingArea):
    """failed() is called when the chip does not draw by itself after all: the camera has to start again."""

    def __init__(self, failed):
        super().__init__()
        self.failed = failed
        self.surface = None                 # the picture in the memory
        self.sample = self.drawn = None     # the picture in the chip; what direct shows now
        self.direct, self.tried = None, False
        self.shown = False                  # direct has drawn a picture
        self.part, self.mirror = (0, 0, 1, 1), False
        self.spot, self.ready = None, None      # where the light is measured (as part), and since when it is right
        self.connect('draw', self.on_draw)

    def is_direct(self):
        """Can the chip draw by itself? The first call finds out."""
        if not self.tried:
            self.tried, self.direct = True, open_direct()
        return self.direct is not None

    def give_up(self):
        """After an error of the pipeline: was it the quick way, which never showed a picture? Then try the other one."""
        if self.direct is None or self.shown:
            return False
        self.direct = None
        return True

    def attach(self, sink):
        """sink: the appsink with the pictures, DMABuf if is_direct(), else BGRx."""
        if self.direct:
            sink.connect('propose-allocation', self.on_question)
            sink.connect('new-sample', self.on_chip_picture)
        else:
            sink.connect('new-sample', self.on_picture)

    @staticmethod
    def on_question(_sink, query):
        """The decoder only shares its pictures if the lines may be longer than the picture is wide."""
        query.add_allocation_meta(GstVideo.video_meta_api_get_type(), None)
        return True

    def on_chip_picture(self, sink):
        """In the thread of the pictures."""
        sample = sink.emit('pull-sample')
        if sample is None:              # the camera goes off
            return Gst.FlowReturn.EOS
        self.sample = sample
        GLib.idle_add(self.queue_draw, priority=GLib.PRIORITY_DEFAULT)
        return Gst.FlowReturn.OK

    def on_picture(self, sink):
        """For the signal new-sample of an appsink that gets BGRx; it runs in the thread of the pictures."""
        sample = sink.emit('pull-sample')
        if sample is None:              # the camera goes off
            return Gst.FlowReturn.EOS
        size, buffer = sample.get_caps().get_structure(0), sample.get_buffer()
        width, height = size.get_int('width')[1], size.get_int('height')[1]
        data = bytearray(buffer.extract_dup(0, buffer.get_size()))
        self.surface = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, width, height, len(data) // height)
        GLib.idle_add(self.queue_draw, priority=GLib.PRIORITY_DEFAULT)
        return Gst.FlowReturn.OK

    def look(self, part, mirror):
        """Which part of the picture shows (left, top, width, height; 0 to 1). Only for the quick way."""
        if (part, mirror) != (self.part, self.mirror):
            self.part, self.mirror = part, mirror
            if self.sample:
                self.queue_draw()

    def show_spot(self, spot, ready):
        """ready: its light is right, so the sign goes away by itself. It is drawn with each picture of the camera."""
        self.spot, self.ready = spot, time.monotonic() if ready else None

    def draw_spot(self, cr, x, y, width, height):
        """A square in the picture that is shown there."""
        old = time.monotonic() - self.ready - STAYS if self.ready else 0
        if old > FADES:
            self.spot = None
            return
        left, top, wide, high = self.part
        at, down, across, tall = self.spot
        at = (at - left) / wide
        if self.mirror:
            at = 1 - at - across / wide
        x, y, across, tall = x + at * width, y + (down - top) / high * height, across / wide * width, tall / high * height
        cr.save()
        cr.new_sub_path()
        for turn, (a, b) in enumerate(((x + across, y), (x + across, y + tall), (x, y + tall), (x, y))):
            cr.arc(a + (-5 if turn < 2 else 5), b + (5 if turn in (0, 3) else -5), 5, (turn - 1) * math.pi / 2, turn * math.pi / 2)
        cr.close_path()
        clear = 1 - max(0, old) / FADES
        cr.set_source_rgba(0, 0, 0, 0.35 * clear)
        cr.set_line_width(4)
        cr.stroke_preserve()
        cr.set_source_rgba(*colors.LOOK.rgb('#e2e4e8' if self.ready else '#6baaee'), clear)
        cr.set_line_width(2)
        cr.stroke()
        cr.restore()

    def clear(self):
        self.surface = self.sample = self.drawn = None

    def on_draw(self, _w, cr):
        sample, surface = self.sample, self.surface         # the next one may come at any moment
        wide, high = self.get_allocated_width(), self.get_allocated_height()
        if sample and self.direct:
            times = self.get_scale_factor()
            width = max(1, min(wide * times, round(high * times * 16 / 9)))
            height = max(1, round(width * 9 / 16))
            wanted = sample, width, height, self.part, self.mirror
            try:
                if wanted != self.drawn:            # else only something over it has changed
                    self.direct.draw(*wanted)
                    self.drawn, self.shown = wanted, True
            except OSError as e:
                print('camera: the pictures go through the memory: %s' % e, file=sys.stderr)
                self.direct = None
                self.clear()
                GLib.idle_add(self.failed)
                return False
            cr.save()
            cr.scale(1 / times, 1 / times)
            self.direct.paint(cr, (wide * times - width) // 2, (high * times - height) // 2)
            cr.restore()
        elif surface:
            width, height = surface.get_width(), surface.get_height()
            scale = min(wide / width, high / height)
            cr.save()
            cr.translate(round((wide - width * scale) / 2), round((high - height * scale) / 2))     # sharp and quick
            cr.scale(scale, scale)
            cr.set_source_surface(surface, 0, 0)
            cr.paint()
            cr.restore()
        if self.spot and (sample and self.direct or surface):
            across = min(wide, high * 16 / 9)
            self.draw_spot(cr, (wide - across) / 2, (high - across * 9 / 16) / 2, across, across * 9 / 16)
        return False
