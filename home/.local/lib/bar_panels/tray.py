"""quick-tray: the power symbol and the bell at the left end of dwm's bar."""
import json
import os
import re
import signal
import sys
import time

from .ui import CSS, PANEL_NAME, Gdk, Gio, GLib, Gtk, bar_geometry     # first: it opens the display
from . import autostart, colors, desktop, ready, signs
from .clock import TimerAlarm
from .plans import PlanAlarm
from .common import DND_LEVEL, DWM_DND, FRESH, HERE, PANEL_CMD, dnd_level, out, spawn
from .devices import restore_camera
from .hours import Hours
from .lock_info import LockInfo
from .pairing import PairingAgent

# The notification list (notif-center), whose bell this tray also draws.
NOTIF_CMD = os.path.join(HERE, 'notif-center')
NOTIF_NAME = 'local.notifcenter.Panel'
NOTIF_STATE = os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'),
                           'notification-center')
NOTIF_HISTORY = os.path.join(NOTIF_STATE, 'history.json')
NOTIF_SEEN = os.path.join(NOTIF_STATE, 'seen')
# Sent as data.l[3] of the tray dock request. The local dwm (desktop-patches/dwm-traypin)
# puts such an icon first and every other icon at the end, so the first ones never move.
PIN_FIRST = 0x51534231


def bar_background():
    """The colour of dwm's bar behind the tray buttons, as dwm tells it. One that does not tell
    has the original colour."""
    text = out(['xprop', '-root', '_DWM_BAR_COLOR'])
    found = re.search('"(#[0-9a-fA-F]{6})"', text or '')
    value = found[1] if found else '#101216'
    return signs.rgb(value)


def tray_dock(wid):
    """Ask the system tray (the XEmbed tray protocol) to take window wid. False when no tray runs."""
    import ctypes
    x = ctypes.CDLL('libX11.so.6')
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XDefaultScreen.argtypes = [ctypes.c_void_p]
    x.XInternAtom.restype = ctypes.c_ulong
    x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XGetSelectionOwner.restype = ctypes.c_ulong
    x.XGetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x.XCloseDisplay.argtypes = [ctypes.c_void_p]

    class ClientMessage(ctypes.Structure):
        _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong), ('send_event', ctypes.c_int),
                    ('display', ctypes.c_void_p), ('window', ctypes.c_ulong), ('message_type', ctypes.c_ulong),
                    ('format', ctypes.c_int), ('data', ctypes.c_long * 5)]

    class Event(ctypes.Union):
        _fields_ = [('xclient', ClientMessage), ('pad', ctypes.c_long * 24)]

    x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.POINTER(Event)]
    dpy = x.XOpenDisplay(None)
    if not dpy:
        return False
    try:
        owner = x.XGetSelectionOwner(dpy, x.XInternAtom(dpy, b'_NET_SYSTEM_TRAY_S%d' % x.XDefaultScreen(dpy), 0))
        if not owner:
            return False
        ev = Event()
        ev.xclient.type = 33                      # ClientMessage
        ev.xclient.window = owner
        ev.xclient.message_type = x.XInternAtom(dpy, b'_NET_SYSTEM_TRAY_OPCODE', 0)
        ev.xclient.format = 32
        ev.xclient.data[0] = 0                    # CurrentTime
        ev.xclient.data[1] = 0                    # SYSTEM_TRAY_REQUEST_DOCK
        ev.xclient.data[2] = wid
        ev.xclient.data[3] = PIN_FIRST
        x.XSendEvent(dpy, owner, 0, 0, ctypes.byref(ev))
        x.XSync(dpy, 0)
        return True
    finally:
        x.XCloseDisplay(dpy)


def run_tray():
    """The two buttons at the left end of the dwm systray, in one window: quick settings
    (power symbol) and the notification list (bell). The local dwm puts a window docked
    with PIN_FIRST before all other tray icons and adds the others on the right, so the
    two never move. A dwm without that patch puts new icons on the left; the window then
    docks again to get back to the first place."""
    if not Gtk.init_check(sys.argv)[0]:
        return
    import cairo
    chosen = colors.Look(part='bar')
    CORNER = chosen.radius(4)           # of the fill under the pointer
    WHITE, COBALT, STEEL, LIT = map(chosen.rgb, ('#dcdfe2', '#6baaee', '#a9bbc5', '#1a2330'))
    BAR_BG = bar_background()
    disp = Gdk.Display.get_default()
    mon = disp.get_primary_monitor() or disp.get_monitor(0)
    _, bar_h, _ = bar_geometry(mon.get_geometry())
    H = bar_h or 28                            # each button is a square in the bar; dwm tells when it has another height
    GAP = 2                                    # dwm's spacing between tray icons
    W = 2 * H + GAP
    SLOTS = ('quick', 'notif')
    st = {'hover': None, 'soon': 0.0, 'tries': 0, 'plug': None, 'home': None, 'redocked': 0.0,
          'open': dict.fromkeys(SLOTS, False), 'closed': dict.fromkeys(SLOTS, 0.0),
          'last': dict.fromkeys(SLOTS, 0.0), 'unseen': 0, 'dnd': False, 'queued': False,
          'fade': 0, 'then': 0.0, 'signs': None}
    # How far each button is lit, blue and dotted, from 0 to 1; fade() moves them.
    look = {slot: {'lit': 0.0, 'blue': 0.0, 'dot': 0.0} for slot in SLOTS}
    FADE = 0.13                                # seconds from one state to the other
    EDGE = 20                                  # pixels around a logo for its light
    made = {}                                  # slot: what it was drawn for, and the picture

    def slot_at(x):
        return SLOTS[0] if x < H + GAP / 2 else SLOTS[1]

    def read_signs(*_):
        """Which symbols the buttons have; the settings window changes them."""
        wish = desktop.load()
        wish = ({slot: wish['sign_' + slot] for slot in SLOTS}, wish['sign_tint'], wish['bar_symbols'], wish['sign_colours'], wish['sign_neon'],
                [signs.stamp(slot, wish['sign_' + slot]) for slot in SLOTS])
        if wish != st['signs']:
            st['signs'] = wish
            if st['plug'] is not None:
                st['plug'].queue_draw()

    def wanted(slot):
        is_open = st['open'][slot]
        return {'lit': float(is_open or st['hover'] == slot), 'blue': float(is_open),
                'dot': float(slot == 'notif' and st['unseen'] > 0 and not is_open)}

    def fade():
        now = time.monotonic()
        step, st['then'] = (now - st['then']) / FADE, now
        moving = False
        for slot in SLOTS:
            for part, goal in wanted(slot).items():
                at = look[slot][part]
                look[slot][part] = at = min(goal, at + step) if at < goal else max(goal, at - step)
                moving = moving or at != goal
        if st['plug'] is not None:
            st['plug'].queue_draw()
        if not moving:
            st['fade'] = 0
        return moving

    def mix(a, b, t):
        return [x + (y - x) * t for x, y in zip(a, b)]

    def symbol(cr, slot):
        """The logo with its light, EDGE pixels around it. It is kept: while the ground below it fades it stays the same."""
        names, one_colour, size, colours, neon, _ = st['signs']
        quiet = slot == 'notif' and st['dnd']
        colour = STEEL if quiet else WHITE
        if slot in colours:                    # one of its own, a little darker when it is quiet
            colour = mix(signs.rgb(colours[slot]), BAR_BG, 0.25 * quiet)
        colour = mix(colour, COBALT, look[slot]['blue'])
        wish = st['signs'], quiet, colour
        if made.get(slot, (None,))[0] != wish:
            picture = cr.get_target().create_similar(cairo.CONTENT_COLOR_ALPHA, size + 2 * EDGE, size + 2 * EDGE)
            scale = size / signs.SIZE
            pen = cairo.Context(picture)
            pen.translate(EDGE, EDGE)
            pen.scale(scale, scale)
            pen.push_group()
            pen.save()
            pen.set_line_cap(cairo.LINE_CAP_ROUND)
            signs.draw(pen, slot, names[slot], colour, one_colour or slot in colours, scale)
            if quiet:                          # the cut-out beside the line is cleared inside the group
                pen.set_source_rgb(*colour)
                signs.slash(pen)
            pen.restore()
            signs.put(pen, pen.pop_group(), slot in neon, scale)
            made[slot] = wish, picture
        return made[slot][1]

    def draw(widget, cr):
        cr.set_source_rgb(*BAR_BG)
        cr.paint()
        for i, slot in enumerate(SLOTS):
            cr.save()
            cr.translate(i * (H + GAP), 0)
            now = look[slot]
            if now['lit']:
                x0, y0, x1, y1, r = 1.5, 2.5, H - 1.5, H - 2.5, CORNER
                cr.new_sub_path()
                cr.arc(x1 - r, y0 + r, r, -1.5708, 0)
                cr.arc(x1 - r, y1 - r, r, 0, 1.5708)
                cr.arc(x0 + r, y1 - r, r, 1.5708, 3.1416)
                cr.arc(x0 + r, y0 + r, r, 3.1416, 4.7124)
                cr.close_path()
                cr.set_source_rgba(*LIT, now['lit'])
                cr.fill()
            # The ring around the dot is cleared inside a group, so it shows the background drawn above instead of a hole.
            size = st['signs'][2]              # as the symbols of the panels; in the middle of the square
            cr.translate((H - size) // 2, (H - size) // 2)
            cr.push_group()
            cr.set_source_surface(symbol(cr, slot), -EDGE, -EDGE)
            cr.paint()
            cr.scale(size / signs.SIZE, size / signs.SIZE)
            if now['dot']:                     # it grows and shrinks
                cr.set_operator(cairo.OPERATOR_CLEAR)
                cr.arc(14.5, 2, 5 * now['dot'], 0, 6.2832)
                cr.fill()
                cr.set_operator(cairo.OPERATOR_OVER)
                cr.set_source_rgb(*COBALT)
                cr.arc(14.5, 2, 3.5 * now['dot'], 0, 6.2832)
                cr.fill()
            cr.pop_group_to_source()
            cr.paint()
            cr.restore()
        return True

    def redraw():
        if not Gtk.Settings.get_default().get_property('gtk-enable-animations'):
            for slot in SLOTS:
                look[slot].update(wanted(slot))
        if st['plug'] is not None:
            st['plug'].queue_draw()
        if not st['fade'] and any(look[slot] != wanted(slot) for slot in SLOTS):
            st['then'] = time.monotonic()
            st['fade'] = GLib.timeout_add(16, fade)     # stops when every button has its look

    def on_tooltip(_w, x, _y, _keyboard, tip):
        if any(st['open'].values()):           # it would cover the panel
            return False
        if slot_at(x) == 'quick':
            tip.set_text('Quick settings (Super)')
        else:
            n = st['unseen']
            text = '%d new notification%s' % (n, '' if n == 1 else 's') if n else 'Notifications (Super+N)'
            tip.set_text(text + (' — do not disturb is on' if st['dnd'] else ''))
        return True

    def on_press(_w, ev):
        if ev.type != Gdk.EventType.BUTTON_PRESS:    # ignore the extra double-click event
            return True
        slot, now = slot_at(ev.x), time.monotonic()
        if ev.button == 1:
            # An open panel closes itself on any click outside it, this one too.
            if st['open'][slot] or now - st['closed'][slot] < 0.4 or now - st['last'][slot] < 0.5:
                return True
            st['last'][slot] = now
            if not ready.ask('quick-settings' if slot == 'quick' else 'notif-center'):
                spawn([PANEL_CMD] if slot == 'quick' else [NOTIF_CMD])
        elif ev.button == 3 and slot == 'notif':
            spawn([DWM_DND, 'toggle'])
        return True

    def hover(slot):
        if st['hover'] != slot:
            st['hover'] = slot
            redraw()
        now = time.monotonic()
        if slot == 'quick' and not st['open'][slot] and now - st['soon'] > 0.9 * FRESH:
            st['soon'] = now
            ready.soon()
        return False

    def panel(slot, open_now):
        st['open'][slot] = open_now
        if not open_now:
            st['closed'][slot] = time.monotonic()
        redraw()

    def refresh_bell():
        st['queued'] = False
        try:
            with open(NOTIF_SEEN) as f:
                seen = float(f.read())
        except (OSError, ValueError):
            seen = None                        # notif-recorder writes it at its first start
        try:
            with open(NOTIF_HISTORY) as f:
                items = json.load(f)
        except (OSError, ValueError):
            items = []
        new = [e for e in items if seen is not None and isinstance(e, dict) and isinstance(e.get('t'), (int, float)) and e['t'] > seen]
        st['unseen'] = len(new)
        lock.notifications([str(e.get('app') or '') for e in sorted(new, key=lambda e: -e['t'])])
        redraw()
        return False

    def queue_bell(*_):
        if not st['queued']:
            st['queued'] = True
            GLib.timeout_add(120, refresh_bell)

    def set_dnd(level):
        st['dnd'] = level >= DND_LEVEL         # the panel's own hold level (50) is not do-not-disturb
        redraw()

    def on_dunst_props(conn, sender, path, iface, signal_name, params):
        changed = params.unpack()[1]
        if 'pauseLevel' in changed:
            set_dnd(changed['pauseLevel'])

    def slot():
        plug = st['plug']
        if plug is None or not plug.get_embedded() or plug.get_window() is None:
            return None
        return plug.get_window().get_geometry()[0]     # asks the X server

    def note_home(plug):
        if plug is st['plug']:
            st['home'] = slot()
        return False

    def check_slot(plug, event):
        # Called when the window is moved or has another size.
        nonlocal H, W
        if plug is st['plug'] and event.height != H and event.height > 1:       # the bar is higher or lower now
            H, W = event.height, 2 * event.height + GAP
            plug.set_size_request(W, H)
            plug.get_child().get_child().set_size_request(W, H)
            plug.get_window().resize(W, H)
            plug.queue_draw()
        # Only matters on a dwm without the PIN_FIRST
        # patch: right after docking the window holds the first place; a larger x later
        # means a newer icon took it.
        x = slot()
        if x is not None and st['home'] is not None and x > st['home'] and time.monotonic() - st['redocked'] > 2:
            redock()
        return False

    def make_plug():
        plug = Gtk.Plug.new(0)
        plug.set_title('Quick settings and notifications')
        plug.set_size_request(W, H)
        box = Gtk.EventBox()
        box.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                       | Gdk.EventMask.POINTER_MOTION_MASK)
        box.set_has_tooltip(True)
        area = Gtk.DrawingArea()
        area.set_size_request(W, H)
        area.connect('draw', draw)
        box.add(area)
        plug.add(box)
        box.connect('button-press-event', on_press)
        box.connect('query-tooltip', on_tooltip)
        box.connect('enter-notify-event', lambda w, e: hover(slot_at(e.x)))
        box.connect('motion-notify-event', lambda w, e: hover(slot_at(e.x)))
        box.connect('leave-notify-event', lambda *a: hover(None))
        plug.connect('embedded', lambda p: p.show_all())
        plug.connect('configure-event', check_slot)
        plug.connect('destroy', on_plug_gone)
        return plug

    def on_plug_gone(plug):
        # The tray went away with dwm, which dwm-session starts again: dock in the new one.
        if plug is st['plug'] and Gtk.main_level():
            st['plug'] = None
            GLib.timeout_add(500, redock)

    def dock():
        plug = st['plug']
        # The tray takes the size the window has when it docks: realize it at W x H first.
        plug.realize()
        plug.get_window().resize(W, H)
        disp.sync()
        if tray_dock(plug.get_id()):
            GLib.timeout_add(1500, note_home, plug)
            GLib.timeout_add(3000, lambda: (plug.show_all() if plug is st['plug'] else None, False)[1])
            return False
        st['tries'] += 1
        if st['tries'] < 60:                        # no tray yet (dwm still starting): retry for a minute
            return True
        print('quick-tray: no system tray for a minute', file=sys.stderr)
        st['failed'] = True
        Gtk.main_quit()                             # dwm-services starts it again
        return False

    def redock():
        st['redocked'] = time.monotonic()
        old = st['plug']
        st['plug'], st['home'], st['tries'], st['hover'] = make_plug(), None, 0, None
        if old is not None:
            old.destroy()                           # the tray drops a destroyed icon
        if dock():
            GLib.timeout_add_seconds(1, dock)
        return False

    provider = Gtk.CssProvider()
    provider.load_from_data(colors.LOOK.css(CSS))   # for the pairing dialogs
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    try:
        agent = PairingAgent()
    except GLib.Error as e:
        print('quick-tray: no Bluetooth pairing agent: %s' % e.message, file=sys.stderr)
        agent = None
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    watches = [Gio.bus_watch_name_on_connection(bus, name, Gio.BusNameWatcherFlags.NONE,
                                                lambda *a, s=slot: panel(s, True),
                                                lambda *a, s=slot: panel(s, False))
               for slot, name in (('quick', PANEL_NAME), ('notif', NOTIF_NAME))]
    watches.append(Gio.bus_watch_name_on_connection(bus, 'org.freedesktop.Notifications',
                                                    Gio.BusNameWatcherFlags.NONE,
                                                    lambda *a: dnd_level(bus, set_dnd), None))
    bus.signal_subscribe('org.freedesktop.Notifications', 'org.freedesktop.DBus.Properties', 'PropertiesChanged',
                         '/org/freedesktop/Notifications', None, Gio.DBusSignalFlags.NONE, on_dunst_props)
    os.makedirs(NOTIF_STATE, mode=0o700, exist_ok=True)
    state_mon = Gio.File.new_for_path(NOTIF_STATE).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
    state_mon.connect('changed', queue_bell)
    choice_mon = Gio.File.new_for_path(desktop.FILE).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
    choice_mon.connect('changed', read_signs)
    hours = Hours()
    choice_mon.connect('changed', hours.look)
    lock = LockInfo()
    read_signs()
    refresh_bell()
    redock()
    restore_camera()
    alarms = TimerAlarm(), PlanAlarm()
    GLib.idle_add(lambda: (autostart.run(), False)[1], priority=GLib.PRIORITY_LOW)
    keeper = []
    GLib.idle_add(lambda: keeper.append(ready.Keeper([PANEL_CMD])), priority=GLib.PRIORITY_LOW)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (Gtk.main_quit(), False)[1])
    Gtk.main()
    lock.close()
    del watches, state_mon, choice_mon, agent, alarms, hours
    if st.get('failed'):
        sys.exit(1)
