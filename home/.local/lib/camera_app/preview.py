"""The moving picture of the camera.

GStreamer's own widget for that (gtksink) reads a picture out of the graphics chip when GTK draws, and
Intel's video driver (iHD) crashed when the thread of the pictures changed the zoom or the size at that
moment. It also takes a new size and the first picture of that size one after the other, and a drawing in
between fails. Here the thread of the pictures copies each one, and it comes together with its size."""
import cairo
from gi.repository import GLib, Gst, Gtk


class Preview(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.surface = None
        self.connect('draw', self.on_draw)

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

    def clear(self):
        self.surface = None

    def on_draw(self, _w, cr):
        surface = self.surface          # the next one may come at any moment
        if surface:
            wide, high = self.get_allocated_width(), self.get_allocated_height()
            width, height = surface.get_width(), surface.get_height()
            scale = min(wide / width, high / height)
            cr.translate(round((wide - width * scale) / 2), round((high - height * scale) / 2))     # sharp and quick
            cr.scale(scale, scale)
            cr.set_source_surface(surface, 0, 0)
            cr.paint()
        return False
