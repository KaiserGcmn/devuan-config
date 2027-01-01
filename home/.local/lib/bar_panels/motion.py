"""Motion of the panels on dwm's bar (2026-12-22): quick-settings, bar-panel and notif-center
use SlideWindow.

The panel is there in one picture, as soon as it is asked for, and gone at once when it closes
(it slid out of the bar until 2026-12-24, which took 100 ms). While it is open it follows the height
of its content smoothly. No compositor is needed: the X window keeps one size, from the bar to the
other end of the screen, and the SHAPE extension shows only the part that holds the panel.
Clicks beside the panel reach the windows below. So dwm never has to move or resize the
window, which made it jump when a page had another height.

Without a compositor every picture goes straight to the screen, also while the screen is being
refreshed: then the upper and the lower part of a moving panel do not fit together for a moment.
So each picture of a motion is prepared first and shown when the screen begins a new refresh.

The first picture is drawn before the window is on the screen and given to the X server as the background
of the window. So the server shows all of it in the moment dwm lets the window appear, and nobody waits
for a frame of GTK.

Nothing runs while the panel stands still. With gtk-enable-animations off there is no motion.
"""
import ctypes
import fcntl
import functools
import glob
import math
import os
import struct
import time

import cairo
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
gi.require_version('GdkX11', '3.0')
from gi.repository import Gdk, GdkX11, GLib, Gtk    # GdkX11: for get_xid()

from . import colors, ready

FIT_MS = 140        # to another height, while it is open
RADIUS = 10         # of the two corners away from the bar; as border-radius in the CSS below
BORDER = 1

# The panel's border and background. The window behind it has the background colour too, so
# the smoothed edge of the corners blends into dark.
CSS = b"""
window.panel-window { background-color: #0f1216; border: none; }
.panel-frame { background-color: #0f1216; border: 1px solid #3a4045; border-radius: 10px 10px 0 0; }
.panel-frame.below { border-radius: 0 0 10px 10px; }
.still, .still * { transition: none; }
"""


def ease_out(t):
    return 1 - (1 - t) ** 2


def bigger():
    """How much bigger than usual the letters are (Display page of the settings); 1 for smaller ones."""
    return max(1, Gtk.Settings.get_default().get_property('gtk-xft-dpi') / 98304)


def corner_insets(radius):
    """Pixels to leave out at each end of the first rows of a rounded corner. Pixels that the
    curve covers by less than about a third are left out too."""
    rows = []
    for row in range(radius):
        dy = radius - row - 0.5
        rows.append(max(0, math.ceil(radius - math.sqrt(radius * radius - dy * dy) - 0.65)))
    return rows


@functools.cache
def load_style(screen):
    provider = Gtk.CssProvider()
    provider.load_from_data(colors.LOOK.css(CSS))
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)


class Refresh:
    """Waits for the next refresh of the screen (the vertical blank, from the kernel)."""
    WAIT_VBLANK = 3 << 30 | 24 << 16 | ord('d') << 8 | 0x3a      # DRM_IOCTL_WAIT_VBLANK
    RELATIVE, PIPE_SHIFT = 1, 1

    def __init__(self):
        self.source = None          # (open card, pipe)
        for path in sorted(glob.glob('/dev/dri/card*')):
            try:
                card = os.open(path, os.O_RDWR | os.O_CLOEXEC)
            except OSError:
                continue            # not ours to open: the next one, or no waiting
            for pipe in range(4):
                if self.ask(card, pipe, 0):
                    self.source = card, pipe
                    return
            os.close(card)

    def ask(self, card, pipe, count):
        try:
            fcntl.ioctl(card, self.WAIT_VBLANK, struct.pack('IIqq', self.RELATIVE | pipe << self.PIPE_SHIFT, count, 0, 0))
        except OSError:             # this pipe drives no screen
            return False
        return True

    def wait(self):
        if self.source is None:
            return
        began = time.monotonic()
        if not self.ask(*self.source, 1) or time.monotonic() - began > 0.1:
            self.source = None      # the screen went off: go on without


def xdisplay(display):
    """GTK's own connection to the X server, for ctypes."""
    pointer = ctypes.pythonapi.PyCapsule_GetPointer
    pointer.restype, pointer.argtypes = ctypes.c_void_p, [ctypes.py_object, ctypes.c_char_p]
    get = ctypes.CDLL('libgdk-3.so.0').gdk_x11_display_get_xdisplay
    get.restype, get.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    return get(pointer(display.__gpointer__, None))


class Cutter:
    """Sets which part of an X window shows. It uses GTK's own connection to the X server, so the
    order with GTK's drawing is kept, but not GDK's shape functions: they paint again."""
    BOUNDING, SET, UNSORTED = 0, 0, 0

    class Rectangle(ctypes.Structure):
        _fields_ = [('x', ctypes.c_short), ('y', ctypes.c_short), ('w', ctypes.c_ushort), ('h', ctypes.c_ushort)]

    def __init__(self, window):
        C = ctypes
        self.display = xdisplay(window.get_display())
        self.xid = window.get_xid()
        self.combine = C.CDLL('libXext.so.6').XShapeCombineRectangles
        self.combine.restype = None
        self.combine.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_int, C.c_int, C.POINTER(self.Rectangle),
                                 C.c_int, C.c_int, C.c_int]
        self.no_background()

    def no_background(self):
        """The X server must not paint a new part before its picture is there."""
        background = ctypes.CDLL('libX11.so.6').XSetWindowBackgroundPixmap
        background.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
        background(self.display, self.xid, 0)

    def set_class(self, name, title):
        """The window class (WM_CLASS); GDK sets it only while it makes the window."""
        hint = (ctypes.c_char_p * 2)(name.encode(), title.encode())
        set_hint = ctypes.CDLL('libX11.so.6').XSetClassHint
        set_hint.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
        set_hint(self.display, self.xid, hint)

    def of_the_bar(self):
        """Say that it is a dialog and also a panel (EWMH allows several types, the first counts most). dwm floats the dialog,
        and a wallpaper that plays only on an empty desktop (dwm-wallpaper --powersave) does not stop for a panel."""
        C = ctypes
        lib = C.CDLL('libX11.so.6')
        lib.XInternAtom.restype, lib.XInternAtom.argtypes = C.c_ulong, [C.c_void_p, C.c_char_p, C.c_int]
        lib.XChangeProperty.argtypes = [C.c_void_p, C.c_ulong, C.c_ulong, C.c_ulong, C.c_int, C.c_int, C.c_void_p, C.c_int]
        atom = lambda name: lib.XInternAtom(self.display, name, 0)
        types = (C.c_ulong * 2)(atom(b'_NET_WM_WINDOW_TYPE_DIALOG'), atom(b'_NET_WM_WINDOW_TYPE_DOCK'))
        lib.XChangeProperty(self.display, self.xid, atom(b'_NET_WM_WINDOW_TYPE'), atom(b'ATOM'), 32, 0, types, 2)

    def cut(self, rows, scale):
        rects = (self.Rectangle * max(1, len(rows)))(*[tuple(v * scale for v in row) for row in rows])
        self.combine(self.display, self.xid, self.BOUNDING, 0, 0, rects, len(rows), self.SET, self.UNSORTED)


class Slider(Gtk.Bin):
    """Holds the content of a SlideWindow and gives it its own height at the bar's end of
    the window; draws the border around the part that shows."""
    __gtype_name__ = 'PanelSlider'

    def __init__(self, win):
        super().__init__()
        self.set_has_window(False)
        self.win = win
        self.get_style_context().add_class('panel-frame')

    # The window's size is fixed, so the content must not ask for another one.
    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.CONSTANT_SIZE

    def do_get_preferred_width(self):
        return 0, 0

    def do_get_preferred_height(self):
        return 0, 0

    def natural(self, width, room):
        """The height that the content wants in a window of this width, with its border."""
        child = self.get_child()
        child.get_preferred_width()         # GTK wants to be asked in this order
        return min(child.get_preferred_height_for_width(width - 2 * BORDER)[1] + 2 * BORDER, room)

    def do_size_allocate(self, alloc):
        self.set_allocation(alloc)
        child = self.get_child()
        if child is None or not child.get_visible():
            return
        width, natural = alloc.width - 2 * BORDER, self.natural(alloc.width, alloc.height)
        self.win.content_height(natural)
        shown = round(self.win.slide_shown)
        height = natural if self.win.leaving else max(natural, shown)
        rect = Gdk.Rectangle()
        rect.x, rect.width, rect.height = alloc.x + BORDER, width, height - 2 * BORDER
        # The end away from the bar moves, and the content with it.
        rect.y = alloc.y + BORDER + (min(0, shown - natural) if self.win.below else alloc.height - shown)
        child.size_allocate(rect)

    def do_draw(self, cr):
        shown = round(self.win.slide_shown)
        if shown > 0:
            w, h = self.get_allocated_width(), self.get_allocated_height()
            y = 0 if self.win.below else h - shown
            context = self.get_style_context()
            Gtk.render_background(context, cr, 0, y, w, shown)
            Gtk.render_frame(context, cr, 0, y, w, shown)
            cr.save()
            cr.rectangle(BORDER, y + BORDER, w - 2 * BORDER, max(0, shown - 2 * BORDER))
            cr.clip()
            Gtk.Bin.do_draw(self, cr)
            cr.restore()
        # GTK draws beside the screen and copies the picture to the window after this.
        if self.win.slide_due:
            self.win.slide_due = False
            self.win.refresh.wait()
            self.win.slide_cut()
        return False


class SlideWindow(Gtk.Window):
    """A panel that hangs on the bar. A subclass calls hang() once, add() for its content and
    leave() to close; destroy() still closes at once."""

    def __init__(self, title):
        super().__init__(title=title)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)    # dwm floats dialogs
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_resizable(False)
        self.slide_room = 0, 0            # width and height of the window
        self.slide_shown = 0.0            # height of the part that shows
        self.slide_goal = 0               # height of the content
        self.below = False          # the bar is at the top and the panel below it
        self.leaving = self.opened_up = False
        self.follow = False         # the content moves by itself: keep to its height at every frame
        self.slide_motion = None          # (from, to, start in µs, length in µs)
        self.slide_ticker = 0
        self.slide_due = False      # the next picture has another height
        self.refresh, self.cutter = Refresh(), None
        self.insets = corner_insets(colors.LOOK.radius(RADIUS))
        self.get_style_context().add_class('panel-window')
        # Until it is seen, what changes has its new colour at once and does not fade into it.
        self.get_style_context().add_class('still')
        self.slider = Slider(self)
        super().add(self.slider)
        load_style(self.get_screen())
        self.connect('realize', self.slide_realized)
        self.connect('map-event', self.slide_mapped)
        self.connect('configure-event', self.slide_moved)

    def add(self, widget):
        self.slider.add(widget)

    def wide(self):
        """Its width: more than WIDTH when bigger letters were chosen."""
        return round(self.WIDTH * bigger())

    def hang(self, geo, bar_y, bar_h, left, width):
        """Put the window between the bar and the other end of the monitor geo."""
        self.below = bar_y <= geo.y + geo.height // 2
        top = bar_y + bar_h if self.below else geo.y
        height = (geo.y + geo.height if self.below else bar_y) - top
        context = self.slider.get_style_context()
        (context.add_class if self.below else context.remove_class)('below')
        self.slide_room = width, height
        self.set_size_request(width, height)
        self.set_default_size(width, height)
        self.move(left, top)

    def make_ready(self):
        """Do what takes long, for a window that is asked for later: styles, sizes, letters, icons."""
        self.slider.show_all()
        self.picture(self.wide(), self.get_screen().get_height())
        self.slide_shown = 0.0
        self.slider.unmap()         # what is mapped would move when it is changed

    def fit(self):
        """The content has changed: follow its height."""
        self.slider.queue_resize()

    def pages(self, stack, how, ms=160):
        """A stack of pages of different heights: while one replaces the other the height goes
        smoothly from the one to the other, so what stands below the stack does not jump."""
        stack.set_vhomogeneous(False)
        stack.set_interpolate_size(True)
        stack.set_transition_type(how)
        stack.set_transition_duration(ms)

        def running(*_):
            self.follow = stack.get_transition_running()
            self.fit()
        stack.connect('notify::transition-running', running)

    # -------- motion
    def slide_moves(self):
        return self.get_mapped() and self.get_settings().get_property('gtk-enable-animations')

    def slide_realized(self, *_):
        self.cutter = Cutter(self.get_window())
        self.cutter.of_the_bar()
        self.slide_cut()

    def do_show(self):
        if not self.opened_up:
            self.first_picture()
        Gtk.Window.do_show(self)

    def picture(self, width, height):
        """The panel in its final height, drawn beside the screen in a picture as large as the window."""
        self.realize()
        self.slider.map()           # GTK draws only what is mapped; the X window itself is not yet
        room = Gdk.Rectangle()
        room.width, room.height = width, height
        self.slide_goal = self.slider.natural(width, height)
        self.slide_shown = float(self.slide_goal)
        self.slider.size_allocate(room)
        picture = self.get_window().create_similar_surface(cairo.Content.COLOR, width, height)
        self.slider.draw(cairo.Context(picture))
        return picture

    def first_picture(self):
        """Give the X server what it shows as soon as the window appears."""
        picture = self.picture(*self.slide_room)
        self.get_window().set_background_pattern(cairo.SurfacePattern(picture))
        self.slide_cut()

    def slide_mapped(self, *_):
        if not self.opened_up:
            self.opened_up = True
            GLib.idle_add(self.slide_there, priority=GLib.PRIORITY_LOW)
        return False

    def slide_there(self):
        """The first picture is on the screen."""
        if self.get_window():
            self.cutter.no_background()
            self.get_style_context().remove_class('still')
            if self.slide_goal != self.slide_shown:
                self.slide_to(self.slide_goal)
            self.stands()
        return False

    def busy(self):
        """True while the panel must stay open."""
        return False

    def slide_moved(self, _w, e):
        # dwm keeps the windows of other workspaces to the left of the screen. The panel would stay
        # open there unseen, and the next click or swipe would only close it.
        if e.x + e.width <= 0 and not self.busy():
            self.leave()
        return False

    def content_height(self, height):
        """From the layout: how high the content wants to be."""
        if height == self.slide_goal:
            return
        self.slide_goal = height
        if not self.opened_up or self.leaving:
            return
        if self.follow:
            self.slide_motion, self.slide_shown = None, float(height)
            self.slide_due = True
            self.slider.queue_draw()
        else:
            self.slide_to(height)

    def leave(self):
        if not self.leaving:
            self.leaving = True
            self.destroy()

    def slide_to(self, height):
        if not self.slide_moves():
            self.slide_motion, self.slide_shown = None, float(height)
            self.slide_due = True
            self.slider.queue_allocate()
            self.slider.queue_draw()
            return
        self.slide_motion = self.slide_shown, height, self.get_frame_clock().get_frame_time(), FIT_MS * 1000
        if not self.slide_ticker:
            self.slide_ticker = self.add_tick_callback(self.slide_frame)

    def slide_frame(self, _w, clock):
        if self.slide_motion is None:       # follow took over
            self.slide_ticker = 0
            return GLib.SOURCE_REMOVE
        start, end, began, length = self.slide_motion
        t = min(1.0, max(0.0, (clock.get_frame_time() - began) / length))
        self.slide_shown = start + (end - start) * ease_out(t)
        self.slide_due = True
        self.slider.queue_allocate()
        self.slider.queue_draw()
        if t < 1:
            return GLib.SOURCE_CONTINUE
        self.slide_motion, self.slide_ticker = None, 0
        return GLib.SOURCE_REMOVE

    def stands(self):
        ready.fast_cores(False)     # also for the programs that are started from the window
        GLib.idle_add(ready.settled, priority=GLib.PRIORITY_LOW)

    def slide_cut(self):
        """Let only the panel itself show, with round corners."""
        if self.cutter is None:
            return
        w, h = self.slide_room      # the X window may not have this size yet
        shown = min(round(self.slide_shown), h)
        rows = []
        for i, inset in enumerate(self.insets[:shown]):
            rows.append((inset, shown - 1 - i if self.below else h - shown + i, w - 2 * inset, 1))
        if shown > len(rows):
            rows.append((0, 0 if self.below else h - shown + len(rows), w, shown - len(rows)))
        self.cutter.cut(rows, self.get_scale_factor())
