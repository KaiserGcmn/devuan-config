"""The look of the panels and their window: it stands on dwm's bar, is the only one of its bus
name and closes on a click outside it or when the keyboard takes the focus away."""
import ctypes
import locale
import os
import signal
import sys
import time

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
# GTK 3 loads the graphics library (Mesa and LLVM, about 9 MB for each process) when it opens the display, and no
# panel draws with it. Only for this moment: programs that are started from here must not get it.
os.environ['GDK_GL'] = 'disable'
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402
del os.environ['GDK_GL']
locale.setlocale(locale.LC_TIME, 'C')      # GTK took the language of the user, but the panels and the bar speak English

from . import colors  # noqa: E402
from . import ready  # noqa: E402
from .common import early as start_early, esc, out  # noqa: E402
from .motion import SlideWindow, xdisplay  # noqa: E402

colors.paint_labels(Gtk)

STARTED = time.monotonic()      # when the window was asked for
WINDOWS = ['xwininfo', '-root', '-children']
PANEL_NAME = 'local.quicksettings.Panel'
CLOSED = os.path.join(GLib.get_user_runtime_dir(), 'bar-window-closed')    # see click_turn
CSS = b"""
window.qs { background-color: #0f1216; border: 1px solid #3a4045; }
.qs label { font-family: "Maple Mono"; color: #c0c6cb; }
.qs entry { font-family: "Maple Mono"; font-size: 9pt; color: #dcdfe3; background-color: #13161c;
  background-image: none; border: 1px solid #2b3238; border-radius: 6px; box-shadow: none;
  padding: 4px 8px; min-height: 0; caret-color: #6baaee; }
.qs entry:focus { border-color: #6baaee; }
.qs-card { background-color: #171b21; border-radius: 8px; }
.qs-card.on { background-color: #284672; }
.qs-card.off { background-color: #12151a; }
button.qs-tile { background-image: none; background-color: transparent; border: none; border-radius: 8px;
  box-shadow: none; text-shadow: none; padding: 9px 12px; min-height: 0; min-width: 0; color: #a9bbc5;
  -gtk-icon-shadow: none; }
button.qs-tile:hover { background-color: rgba(255, 255, 255, 0.04); }
button.qs-tile.left { border-top-right-radius: 0; border-bottom-right-radius: 0; padding-right: 4px; }
button.qs-tile.right { border-top-left-radius: 0; border-bottom-left-radius: 0; padding: 0 9px; color: #8a959d; }
button.qs-tile.right:hover { color: #e2e4e8; }
.qs-card.on button.qs-tile, .qs-card.on button.qs-tile.right { color: #e2e4e8; }
.qs-card.off button.qs-tile { color: #5e6a73; }
.qs label.qs-name { color: #dcdfe3; }
.qs label.qs-status { font-size: 9pt; color: #8a959d; }
.qs-card.on label.qs-status { color: #b9c8dc; }
.qs-card.off label.qs-name { color: #5e6a73; }
.qs-card.off label.qs-status { color: #5e6a73; }
button.qs-icon { background-image: none; background-color: transparent; border: none; border-radius: 6px;
  box-shadow: none; text-shadow: none; padding: 4px; min-width: 0; min-height: 0; color: #c0c6cb;
  -gtk-icon-shadow: none; }
button.qs-icon:hover { background-color: #1e2430; color: #e2e4e8; }
button.qs-icon.on, button.qs-icon.on:hover { color: #6baaee; }
.qs label.qs-value { font-size: 9pt; color: #8a959d; }
.qs scale { padding: 0 4px; }
.qs scale trough { background-color: #262c32; background-image: none; border: none; border-radius: 2px;
  min-height: 4px; }
.qs scale highlight { background-color: #6baaee; background-image: none; border: none; border-radius: 2px;
  min-height: 4px; }
.qs scale.muted highlight { background-color: #434b52; }
.qs scale.muted slider { background-color: #8a959d; }
.qs scale slider { background-color: #d8dbde; background-image: none; border: 3px solid #0f1216;
  border-radius: 50%; box-shadow: none; min-width: 12px; min-height: 12px; margin: -8px; }
.qs scale slider:hover { background-color: #e9ebed; }
.qs-foot { background-color: #0e1115; border-top: 1px solid #1a1e22; }
.qs-head { border-bottom: 1px solid #1a1e22; }
.qs-row { border-radius: 8px; border: 1px solid transparent; }
.qs-row.hover { background-color: #14181d; border-color: #21262b; }
.qs-row.open { background-color: #14181d; border-color: #2b3238; }
button.qs-adapter { background-image: none; background-color: #13161c; border: 1px solid #21262b;
  border-radius: 8px; padding: 0; min-height: 0; box-shadow: none; text-shadow: none; }
button.qs-adapter:hover { background-color: #1a1f26; border-color: #2f363c; }
button.qs-adapter.on { background-color: #172335; border-color: #6baaee; }
button.qs-btn { background-image: none; background-color: #13161c; color: #a9bbc5; border: 1px solid #2b3238;
  border-radius: 6px; padding: 3px 12px; min-height: 0; box-shadow: none; text-shadow: none;
  font-family: "Maple Mono"; font-size: 9pt; }
button.qs-btn:hover { background-color: #1a1f26; border-color: #394047; }
button.qs-btn.st-sign { padding: 3px 9px; }
button.qs-btn.primary { background-color: #3760a3; border-color: #3760a3; }
button.qs-btn.primary:hover { background-color: #416cb2; border-color: #416cb2; }
button.qs-btn:hover label, button.qs-btn.primary:not(:disabled) label { color: #e2e4e8; }     /* .qs label would win over the button */
button.qs-link { background-image: none; background-color: transparent; border: none; box-shadow: none;
  text-shadow: none; padding: 2px 4px; min-height: 0; color: #a9bbc5; font-family: "Maple Mono";
  font-size: 9pt; }
button.qs-link:hover label { color: #6baaee; }
.qs-card, button.qs-tile, button.qs-icon, button.qs-btn, button.qs-adapter, button.qs-link, .qs-row,
.qs-card label.qs-name, .qs-card label.qs-status, .qs scale slider {
  transition: background-color 140ms ease-out, color 140ms ease-out, border-color 140ms ease-out; }
.qs switch, .qs switch slider { transition: all 140ms ease-out; }
.qs switch { background-color: #2b3238; background-image: none; border: 1px solid #3a4045; border-radius: 11px;
  box-shadow: none; min-height: 20px; color: transparent; }
.qs switch:checked { background-color: #3760a3; border-color: #3760a3; }
.qs switch slider { background-color: #d8dbde; background-image: none; border: none; border-radius: 50%;
  box-shadow: none; min-width: 16px; min-height: 16px; margin: 2px; }
.qs scrollbar, .qs scrollbar slider { min-width: 3px; border: none; background-image: none; }
.qs scrollbar { background-color: transparent; }
.qs scrollbar slider { background-color: #2b3238; border-radius: 2px; }
"""


def margins(w, top, end, bottom, start):
    w.set_margin_top(top); w.set_margin_end(end); w.set_margin_bottom(bottom); w.set_margin_start(start)
    return w


def styled(w, *classes):
    for c in classes:
        w.get_style_context().add_class(c)
    return w


def set_class(widget, name, wanted):
    ctx = widget.get_style_context()
    (ctx.add_class if wanted else ctx.remove_class)(name)


def icon_or(name, fallback):
    return name if Gtk.IconTheme.get_default().has_icon(name) else fallback


def icon_button(icon, cls='qs-icon', tip=None):
    b = styled(Gtk.Button(), cls)
    b.set_relief(Gtk.ReliefStyle.NONE)
    img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
    img.set_pixel_size(16)
    b.add(img)
    b.image = img
    if tip:
        b.set_tooltip_text(tip)
    return b


def text_label(markup, xalign=0.0, cls=None):
    lab = Gtk.Label(xalign=xalign)
    lab.set_markup(markup)
    lab.set_ellipsize(Pango.EllipsizeMode.END)
    if cls:
        styled(lab, cls)
    return lab


def show_if(widget, wanted):
    """Show or hide it, also against show_all() of what it is in."""
    if widget.get_no_show_all() == wanted or widget.get_visible() != wanted:
        widget.set_no_show_all(not wanted)
        (widget.show_all if wanted else widget.hide)()


class Tile(Gtk.Box):
    """A card with an icon, a name and what it is set to; blue while it is on. A click switches it; the
    arrow, if there is one, opens its page."""

    def __init__(self, icon, name, on_toggle, on_more=None):
        super().__init__()
        self.here = True
        styled(self, 'qs-card')
        self.main = styled(Gtk.Button(), 'qs-tile')
        self.main.set_relief(Gtk.ReliefStyle.NONE)
        self.main.connect('clicked', lambda *_: on_toggle())
        self.image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
        self.image.set_pixel_size(18)
        self.image.set_valign(Gtk.Align.CENTER)
        self.status = text_label('', 0.0, 'qs-status')
        self.status.set_max_width_chars(1)      # a long network name must not widen the window
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        texts.set_valign(Gtk.Align.CENTER)
        self.title = text_label(esc(name), 0.0, 'qs-name')
        texts.pack_start(self.title, False, False, 0)
        texts.pack_start(self.status, False, False, 0)
        row = Gtk.Box(spacing=12)
        row.pack_start(self.image, False, False, 0)
        row.pack_start(texts, True, True, 0)
        self.main.add(row)
        self.pack_start(self.main, True, True, 0)
        self.buttons = [self.main]
        if on_more:
            styled(self.main, 'left')
            more = icon_button('go-next-symbolic', 'qs-tile')
            styled(more, 'right')
            more.connect('clicked', lambda *_: on_more())
            self.pack_start(more, False, False, 0)
            self.buttons.append(more)

    def set_title(self, name):
        if self.title.get_text() != name:
            self.title.set_markup(esc(name))

    def set(self, on, status, icon=None, sensitive=True, tip=None):
        """Not sensitive: this computer has no such thing. Then the tile is not shown, see Pages.place_tiles()."""
        self.here = sensitive
        ctx = self.get_style_context()
        for name, wanted in (('on', on and sensitive), ('off', not sensitive)):
            (ctx.add_class if wanted else ctx.remove_class)(name)
        for b in self.buttons:
            b.set_sensitive(sensitive)
        if icon:
            self.image.set_from_icon_name(icon, Gtk.IconSize.BUTTON)
        self.status.set_text(status)
        self.main.set_tooltip_text(tip)


BARS = []       # the windows of dwm's bar, one for each monitor


def find_bars():
    BARS[:] = [int(line.split()[0], 16) for line in out(WINDOWS, timeout=2).splitlines() if '("dwm" "dwm")' in line]


class ClassHint(ctypes.Structure):
    _fields_ = [('name', ctypes.c_void_p), ('kind', ctypes.c_void_p)]


def place_of_bar(window):
    """(y, height, x) of a window if it is there and is a bar of dwm, else None."""
    C, display = ctypes, Gdk.Display.get_default()
    d, xlib = C.c_void_p(xdisplay(display)), C.CDLL('libX11.so.6')
    window, root, hint = C.c_ulong(window), C.c_ulong(), ClassHint()
    x, y, width, height, border, depth = C.c_int(), C.c_int(), C.c_uint(), C.c_uint(), C.c_uint(), C.c_uint()
    display.error_trap_push()           # it is gone when dwm was started again
    found = xlib.XGetClassHint(d, window, C.byref(hint)) and xlib.XGetGeometry(
        d, window, *map(C.byref, (root, x, y, width, height, border, depth)))
    name = C.string_at(hint.name) if hint.name else b''
    for text in (hint.name, hint.kind):
        if text:
            xlib.XFree(C.c_void_p(text))
    if display.error_trap_pop() or not found or name != b'dwm':
        return None
    return y.value, height.value, x.value


def bar_geometry(geo):
    """dwm's bar on this monitor as (y, height, x), read from the bar window itself. Since
    2026-12-21 dwm puts the pinned tray buttons (quick-tray) before the bar, so the bar
    starts right of the monitor's left end (x > geo.x) while they are at the left end."""
    for look in (lambda: None, find_bars):      # those that are known, then all windows
        look()
        for y, h, x in filter(None, map(place_of_bar, BARS)):
            if geo.x <= x < geo.x + geo.width and geo.y <= y < geo.y + geo.height:
                return y, h, x
    return geo.y, 28, geo.x   # bar hidden or not found: as if it were on top


def panel_pid(name=PANEL_NAME):
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return bus.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
                             'GetConnectionUnixProcessID', GLib.Variant('(s)', (name,)),
                             GLib.VariantType('(u)'), Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
    except GLib.Error:
        return None


def close_panel(name):
    """Close the panel with this bus name; False if none is open."""
    pid = panel_pid(name)
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    return bool(pid)


def click_turn(name, view):
    """Should a click on the bar open this view? The click also closes the window that was
    open (BarWindow.on_click_anywhere), so wait for that; if it showed the same view, the
    click was meant to close it."""
    for _ in range(250):
        if not panel_pid(name):
            break
        time.sleep(0.004)
    else:
        return False        # it stays open on purpose, such as while a device pairs
    try:
        with open(CLOSED) as f:
            last, when = f.read().split()
        return last != view or float(when) < STARTED - 0.4
    except (OSError, ValueError):
        return True


class BarWindow(SlideWindow):
    """A window on dwm's bar that closes on a click outside it, when the keyboard moves the
    focus away, or (in the subclass) on Esc. It stands by the tray, or above middle, the x
    of the panel that was clicked. SlideWindow (motion.py) opens, resizes and closes
    it smoothly."""
    WIDTH = 368             # with letters of the usual size, see wide()

    def __init__(self, title):
        super().__init__(title)
        styled(self, 'qs')
        self.had_focus, self.clicks = False, None
        self.connect('focus-in-event', self.on_focus_in)
        self.connect('focus-out-event', self.on_focus_out)

    def start(self, middle=None):
        """It was asked for: fill it with what is true now (a subclass) and put it in its place."""
        disp = Gdk.Display.get_default()
        _, px, py = disp.get_default_seat().get_pointer().get_position()
        geo = disp.get_monitor_at_point(px, py).get_geometry()
        # Hang right on the bar, by the tray icons: with a gap the pointer would cross a
        # tiled window on its way back, dwm would move focus there and the panel would close.
        bar_y, bar_h, bar_x = bar_geometry(geo)
        lo, hi = geo.x + 16, geo.x + geo.width - self.wide() - 16
        if middle is not None:
            left = max(lo, min(hi, middle - self.wide() // 2))
        else:   # the tray buttons are at the left end when the bar starts after them
            left = lo if bar_x > geo.x else hi
        self.hang(geo, bar_y, bar_h, left, self.wide())
        try:
            self.clicks = OutsideClicks(self.on_click_anywhere)
        except OSError as e:
            print('%s: clicks outside the window are not seen: %s' % (GLib.get_prgname(), e), file=sys.stderr)

    def view(self):
        """What the window shows, for click_turn."""
        return 'main'

    def busy(self):
        """True while a click outside must not close the window."""
        return False

    def leave(self):
        # Give the bus name back first: the tray button and a click on another panel need
        # not wait until this one is gone from the screen.
        if not self.leaving:
            release_name()
        super().leave()

    def on_focus_in(self, *_):
        self.had_focus = True
        return False

    def on_focus_out(self, *_):
        if self.had_focus:
            GLib.timeout_add(120, self.close_if_unfocused)
        return False

    def pointer_here(self):
        """True while the pointer is over a window of this panel (the panel, a menu of it)."""
        return self.get_display().get_default_seat().get_pointer().get_window_at_position()[0] is not None

    def close_if_unfocused(self):
        # dwm gives the focus to whatever window the pointer enters, so focus that leaves
        # with the pointer does not close the panel. Focus that leaves while the pointer
        # is still here was moved by the keyboard (a dwm binding, a new window): close.
        if not self.is_active() and self.pointer_here() and not self.busy():
            self.leave()
        return False

    def on_click_anywhere(self, button):
        if button in (1, 2, 3) and not self.leaving and not self.pointer_here() and not self.busy():
            try:
                with open(CLOSED, 'w') as f:
                    f.write('%s %f' % (self.view(), time.monotonic()))
            except OSError as e:
                print('%s: %s' % (GLib.get_prgname(), e), file=sys.stderr)
            self.leave()


class OutsideClicks:
    """Calls callback(button) for every mouse button press on the screen, wherever it lands.
    It reads XInput2 raw events: they reach every client that asks for them and take
    nothing away from anybody. A pointer grab would show clicks outside the panel too, but
    while it is held xsecurelock cannot grab the pointer and gives up locking the screen."""

    RAW_BUTTON_PRESS, GENERIC_EVENT, ALL_MASTER_DEVICES = 15, 35, 1

    connection = None

    def __init__(self, callback):
        self.callback = callback
        self.connect()
        self.x, self.dpy, self.opcode, self.Cookie, self.Raw, listen = self.connection
        self.event = (ctypes.c_long * 24)()   # XEvent
        listen()
        self.source = GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, self.x.XConnectionNumber(self.dpy),
                                            GLib.IOCondition.IN, self.on_ready)

    @classmethod
    def connect(cls):
        """Opens the connection to the X server; the waiting process has done it before (ready.py)."""
        if cls.connection:
            return
        C = ctypes
        x, xi = C.CDLL('libX11.so.6'), C.CDLL('libXi.so.6')
        intp = C.POINTER(C.c_int)

        class Cookie(C.Structure):
            _fields_ = [('type', C.c_int), ('serial', C.c_ulong), ('send_event', C.c_int),
                        ('display', C.c_void_p), ('extension', C.c_int), ('evtype', C.c_int),
                        ('cookie', C.c_uint), ('data', C.c_void_p)]

        class Raw(C.Structure):          # XIRawEvent, up to the button number
            _fields_ = [('type', C.c_int), ('serial', C.c_ulong), ('send_event', C.c_int),
                        ('display', C.c_void_p), ('extension', C.c_int), ('evtype', C.c_int),
                        ('time', C.c_ulong), ('deviceid', C.c_int), ('sourceid', C.c_int),
                        ('detail', C.c_int), ('flags', C.c_int)]

        class Mask(C.Structure):
            _fields_ = [('deviceid', C.c_int), ('mask_len', C.c_int), ('mask', C.POINTER(C.c_ubyte))]

        x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = C.c_void_p, [C.c_char_p]
        x.XQueryExtension.argtypes = [C.c_void_p, C.c_char_p, intp, intp, intp]
        x.XDefaultRootWindow.restype, x.XDefaultRootWindow.argtypes = C.c_ulong, [C.c_void_p]
        x.XConnectionNumber.argtypes = [C.c_void_p]
        x.XFlush.argtypes = [C.c_void_p]
        x.XPending.argtypes = [C.c_void_p]
        x.XNextEvent.argtypes = [C.c_void_p, C.c_void_p]
        x.XGetEventData.argtypes = [C.c_void_p, C.c_void_p]
        x.XFreeEventData.argtypes = [C.c_void_p, C.c_void_p]
        xi.XIQueryVersion.argtypes = [C.c_void_p, intp, intp]
        xi.XISelectEvents.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(Mask), C.c_int]
        dpy = x.XOpenDisplay(None)
        if not dpy:
            raise OSError('no X display')
        opcode, first_event, first_error = C.c_int(), C.c_int(), C.c_int()
        major, minor = C.c_int(2), C.c_int(2)    # 2.1 and later deliver raw events during grabs
        if (not x.XQueryExtension(dpy, b'XInputExtension', C.byref(opcode), C.byref(first_event),
                                  C.byref(first_error))
                or xi.XIQueryVersion(dpy, C.byref(major), C.byref(minor)) != 0):
            raise OSError('no XInput 2.2')
        bits = (C.c_ubyte * 4)()
        bits[cls.RAW_BUTTON_PRESS >> 3] |= 1 << (cls.RAW_BUTTON_PRESS & 7)
        mask = Mask(cls.ALL_MASTER_DEVICES, len(bits), bits)

        def listen():
            xi.XISelectEvents(dpy, x.XDefaultRootWindow(dpy), C.byref(mask), 1)
            x.XFlush(dpy)
        cls.connection = x, dpy, opcode.value, Cookie, Raw, listen

    def on_ready(self, *_):
        C, x = ctypes, self.x
        cookie = C.cast(self.event, C.POINTER(self.Cookie))
        while x.XPending(self.dpy):
            x.XNextEvent(self.dpy, self.event)
            c = cookie.contents
            if c.type != self.GENERIC_EVENT or c.extension != self.opcode:
                continue
            if not x.XGetEventData(self.dpy, cookie):
                continue
            try:
                button = C.cast(c.data, C.POINTER(self.Raw)).contents.detail \
                    if c.evtype == self.RAW_BUTTON_PRESS else 0
            finally:
                x.XFreeEventData(self.dpy, cookie)
            if button:
                self.callback(button)
        return True


OWNED = []      # the bus name of the open window


def release_name():
    ready.closed()
    while OWNED:
        try:
            Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
                'org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'ReleaseName',
                GLib.Variant('(s)', (OWNED.pop(),)), None, Gio.DBusCallFlags.NONE, 500, None)
        except GLib.Error as e:
            print('%s: %s' % (GLib.get_prgname(), e.message), file=sys.stderr)


LOOKS = {}      # the look in use: sheet -> provider


def prepare(*sheets):
    """The icons and the look, before the first window of a program."""
    screen = Gdk.Screen.get_default()
    if LOOKS and set(sheets) <= set(LOOKS):
        return
    while LOOKS:                # made for other windows
        Gtk.StyleContext.remove_provider_for_screen(screen, LOOKS.popitem()[1])
    # The desktop's icon theme lacks some of the symbols below and GTK fills the gaps from
    # Adwaita, so thin and thick lines stood side by side. Adwaita has all of them.
    Gtk.Settings.get_default().set_property('gtk-icon-theme-name', 'Adwaita')
    Gtk.IconTheme.get_default().append_search_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icons'))
    for sheet in sheets:
        provider = LOOKS[sheet] = Gtk.CssProvider()
        provider.load_from_data(colors.LOOK.css(sheet))
        Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


SPARE = {}      # class -> a window of it that was made before it is needed (ready.py)


def spare(make):
    """Make a window for later."""
    SPARE[make] = make()
    SPARE[make].make_ready()


def run_window(name, make, *start, sheets=(CSS,), early=()):
    """Open a window of the class make and wait until it is closed; False if one with this bus name is open.
    start is for its start(), early are commands whose results that needs."""
    if not Gtk.init_check(sys.argv)[0]:
        sys.exit('%s: cannot open display' % GLib.get_prgname())
    start_early(*early)
    prepare(*sheets)
    # Single instance: two toggles at the same moment must not open two panels.
    try:
        got = Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
            'org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus', 'RequestName',
            GLib.Variant('(su)', (name, 4)), GLib.VariantType('(u)'),   # 4: do not queue
            Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
    except GLib.Error:
        got = 1
    if got != 1:
        return False
    OWNED.append(name)
    ready.taken()
    holder = {}         # the window as soon as it can be closed; end: it was told to close before that

    def end():
        if 'win' in holder:
            holder['win'].leave()
        else:
            holder['end'] = True
        return True
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, end)
    ready.opened()              # from now on it can be told to close
    win = SPARE.pop(make, None) or make()
    if win.cutter:              # made before, under the name of the waiting process
        win.cutter.set_class(GLib.get_prgname(), Gdk.get_program_class())
    win.start(*start)
    holder['win'] = win
    win.show_all()
    win.present()
    if 'end' in holder:
        GLib.idle_add(win.leave)
    Gtk.main()
    ready.closed()
    return True
