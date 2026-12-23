"""Before a page is added: check its corners, move them with the mouse, turn it."""
import math

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from bar_panels import colors, ui
from .document import WHOLE, find_corners, flatten


def is_convex(p):
    turns = [(p[i][0] - p[i - 1][0]) * (p[(i + 1) % 4][1] - p[i][1]) - (p[i][1] - p[i - 1][1]) * (p[(i + 1) % 4][0] - p[i][0])
             for i in range(4)]
    return all(t > 0.0005 for t in turns)


class Editor:
    """view is the picture, bar what stands under it. work(act, then) runs act in a thread;
    done(jpeg) gets the page, or None to take it again."""

    def __init__(self, button, work, done):
        self.work, self.done = work, done
        self.image = self.pixbuf = self.held = None
        self.corners, self.white, self.busy, self.touched = list(WHOLE), True, False, False
        self.view = Gtk.DrawingArea()
        self.view.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                             Gdk.EventMask.BUTTON1_MOTION_MASK)
        self.view.connect('draw', self.draw)
        self.view.connect('button-press-event', self.on_press)
        self.view.connect('motion-notify-event', self.on_move)
        self.view.connect('button-release-event', self.on_release)
        self.note = ui.text_label('', 0.0, 'cam-name')
        self.add_button = button('Add page', self.add, 'qs-btn', 'primary')
        self.add_button.set_tooltip_text('Add it to the document (Space)')
        self.white_button = button('White paper', self.toggle_white, 'cam-mode')
        self.white_button.set_tooltip_text('Take out shadows and make the paper white (W)')
        turn = ui.icon_button('object-rotate-right-symbolic', tip='Turn it (R)')
        turn.image.set_pixel_size(20)
        turn.set_can_focus(False)
        turn.connect('clicked', lambda *_: self.turn())
        left, right = Gtk.Box(spacing=14), Gtk.Box(spacing=8)
        for box, widgets in ((left, (button('Take again', lambda: self.done(None), 'cam-mode'), self.note)),
                             (right, (self.white_button, turn))):
            for w in widgets:
                w.set_valign(Gtk.Align.CENTER)
                box.pack_start(w, False, False, 0)
        self.add_button.set_valign(Gtk.Align.CENTER)
        self.bar = ui.styled(Gtk.Box(), 'cam-bar')
        self.bar.set_size_request(-1, 77)       # as high as the bar of the camera
        self.bar.pack_start(left, False, False, 0)
        self.bar.set_center_widget(self.add_button)
        self.bar.pack_end(right, False, False, 0)

    def open(self, image):
        self.image, self.corners, self.busy, self.touched = image, list(WHOLE), False, False
        self.note.set_text('Looking for the page…')
        self.show()

        def found(corners, error):
            if self.image is image and not self.touched:
                self.corners = corners or self.corners
                self.note.set_text('Move the corners if they do not fit' if corners else 'No page was found: move the corners to it')
                self.view.queue_draw()
        self.work(lambda: find_corners(image), found)

    def show(self):
        image = self.image
        self.pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(image.tobytes()), GdkPixbuf.Colorspace.RGB, False, 8,
                                                      image.width, image.height, image.width * 3)
        self.add_button.set_sensitive(not self.busy)
        ui.set_class(self.white_button, 'on', self.white)
        self.view.queue_draw()

    # -------- the picture
    def place(self):
        """Where the picture is in the view: left, top, scale."""
        width, height, margin = self.view.get_allocated_width(), self.view.get_allocated_height(), 16
        scale = min((width - 2 * margin) / self.image.width, (height - 2 * margin) / self.image.height)
        return (width - self.image.width * scale) / 2, (height - self.image.height * scale) / 2, scale

    def on_screen(self):
        left, top, scale = self.place()
        return [(left + x * self.image.width * scale, top + y * self.image.height * scale) for x, y in self.corners]

    def draw(self, _area, cr):
        if self.image is None:
            return
        left, top, scale = self.place()
        cr.save()
        cr.translate(left, top)
        cr.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(cr, self.pixbuf, 0, 0)
        cr.paint()
        cr.restore()
        points = self.on_screen()

        def path():
            cr.move_to(*points[0])
            for p in points[1:]:
                cr.line_to(*p)
            cr.close_path()
        cr.rectangle(left, top, self.image.width * scale, self.image.height * scale)
        path()
        cr.set_fill_rule(1)             # even-odd: only what is outside the page gets darker
        cr.set_source_rgba(0, 0, 0, 0.5)
        cr.fill()
        path()
        cr.set_source_rgb(*colors.LOOK.rgb('#6baaee'))
        cr.set_line_width(2)
        cr.stroke()
        for x, y in points:
            cr.arc(x, y, 8, 0, 2 * math.pi)
            cr.set_source_rgb(*colors.LOOK.rgb('#0a0c0f'))
            cr.fill_preserve()
            cr.set_source_rgb(*colors.LOOK.rgb('#6baaee'))
            cr.stroke()

    def on_press(self, _w, e):
        if self.image and not self.busy and e.button == 1:
            points = self.on_screen()
            self.held = min(range(4), key=lambda i: math.dist(points[i], (e.x, e.y)))
            self.on_move(None, e)

    def on_move(self, _w, e):
        if self.held is not None:
            left, top, scale = self.place()
            point = (max(0, min(1, (e.x - left) / (self.image.width * scale))), max(0, min(1, (e.y - top) / (self.image.height * scale))))
            corners = [point if i == self.held else p for i, p in enumerate(self.corners)]
            if is_convex(corners):
                self.corners, self.touched = corners, True
                self.view.queue_draw()

    def on_release(self, *_):
        self.held = None

    # -------- what can be done with it
    def turn(self):
        if self.image and not self.busy:
            self.image = self.image.transpose(4)        # Image.ROTATE_270: to the right
            turned = [(1 - y, x) for x, y in self.corners]
            self.corners, self.touched = turned[3:] + turned[:3], True
            self.show()

    def toggle_white(self):
        self.white = not self.white
        ui.set_class(self.white_button, 'on', self.white)

    def add(self):
        if self.image is None or self.busy:
            return
        self.busy = True
        self.add_button.set_sensitive(False)
        self.note.set_text('Laying it flat…')
        image, corners, white = self.image, self.corners, self.white

        def ready(page, error):
            self.busy = False
            if error:
                self.note.set_text('That did not work: %s' % error)
                self.add_button.set_sensitive(True)
            elif self.image is image:
                self.done(page)
        self.work(lambda: flatten(image, corners, white), ready)

    def close(self):
        self.image = self.pixbuf = self.held = None

    def on_key(self, key):
        act = {Gdk.KEY_space: self.add, Gdk.KEY_Return: self.add, Gdk.KEY_KP_Enter: self.add, Gdk.KEY_r: self.turn,
               Gdk.KEY_w: self.toggle_white, Gdk.KEY_Escape: lambda: self.done(None)}.get(key)
        if act:
            act()
        return act is not None
