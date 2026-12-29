"""Notification centre for dunst (Windows-style), 2026-12-11.

  notif-center              open the panel, or close it if it is open (Super+N)
  notif-recorder            recorder: watches the session bus and stores every
                            notification the moment it is sent, also during
                            do-not-disturb (symlink to this file, autostart).
                            It also keeps dunst's pause level right.

The bell in the dwm systray is drawn by quick-tray (see quick-settings), next to the
quick settings button: left click toggles the panel, right click toggles
do-not-disturb, a cobalt dot marks notifications not seen yet. The panel stays open
while the pointer moves elsewhere; a click outside, Esc or the bell closes it.

Notifications are kept in ~/.local/state/notification-center/history.json
(mode 600, newest last, at most MAX_ENTRIES) until cleared in the panel.
The open panel holds the bus name PANEL_NAME: that makes it single-instance,
gives the toggle its pid, and lets the recorder notice a panel that died.
"""
import fcntl
import functools
import html
import json
import os
import re
import signal
import subprocess
import sys
import time

STATE = os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'),
                     'notification-center')
HISTORY = os.path.join(STATE, 'history.json')
LOCK = os.path.join(STATE, '.lock')
PANEL_NAME = 'local.notifcenter.Panel'
DUNST = 'org.dunstproject.cmd0'
DND_MARK = os.path.join(os.environ.get('XDG_RUNTIME_DIR') or os.path.expanduser('~/.cache'), 'dwm-dnd')
# While the panel is open, ordinary pop-ups are held at PANEL_LEVEL (they land in the
# list anyway, as in Windows); alerts with override_pause_level 80 still pop up.
# dwm-dnd uses DND_LEVEL.
PANEL_LEVEL, DND_LEVEL = 50, 60
MAX_BODY = 2000
SEEN = os.path.join(STATE, 'seen')          # when the panel was last open
MAX_ENTRIES = 200
# OSD feedback and charger alerts are not notifications worth keeping.
SKIP_APPS = {'dwm-volume', 'dwm-brightness', 'dwm-dnd'}
SKIP_TAGS = {'dwm-volume', 'dwm-microphone', 'dwm-brightness', 'battery-power-ac'}
TAG_RE = re.compile(r'<[^>]*>')


# ---------------------------------------------------------------- storage
class Store:
    def __enter__(self):
        os.makedirs(STATE, mode=0o700, exist_ok=True)
        self.lock = os.fdopen(os.open(LOCK, os.O_RDWR | os.O_CREAT, 0o600), 'r+')
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        try:
            with open(HISTORY, encoding='utf-8') as f:
                self.items = json.load(f)
            if not isinstance(self.items, list):
                raise ValueError('not a list')
        except FileNotFoundError:
            self.items = []
        except (OSError, ValueError) as e:   # keep a broken file aside instead of overwriting it
            print('notif-center: unreadable history (%s), moved to history.json.bad' % e, file=sys.stderr)
            try:
                os.replace(HISTORY, HISTORY + '.bad')
            except OSError:
                pass
            self.items = []
        return self

    def save(self):
        self.items = self.items[-MAX_ENTRIES:]
        tmp = HISTORY + '.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(self.items, f, ensure_ascii=False)
        os.replace(tmp, HISTORY)

    def __exit__(self, *exc):
        fcntl.flock(self.lock, fcntl.LOCK_UN)
        self.lock.close()


def mark_seen():
    try:
        os.makedirs(STATE, mode=0o700, exist_ok=True)
        tmp = SEEN + '.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write('%.3f' % time.time())
        os.replace(tmp, SEEN)
    except OSError:
        pass


def seen_time():
    try:
        with open(SEEN) as f:
            return float(f.read())
    except (OSError, ValueError):
        return None


def plain(text):
    return html.unescape(TAG_RE.sub('', text or '')).strip()


def record(app, replaces, summary, body, urgency, tag, nid):
    if app in SKIP_APPS or tag in SKIP_TAGS:
        return
    # The summary is plain text by the spec (dunst shows it escaped); only the body has markup.
    summary, body = ' '.join((summary or '').split())[:300], plain(body)[:MAX_BODY]
    if not summary and not body:
        return
    urgency = {0: 'LOW', 2: 'CRITICAL'}.get(urgency if isinstance(urgency, int) else 1, 'NORMAL')
    entry = {'id': nid, 't': time.time(), 'app': app or 'Notification', 'summary': summary, 'body': body,
             'urgency': urgency}
    if tag:
        entry['tag'] = tag
    with Store() as s:
        # An updated notification (same replaces_id, or same stack tag) takes the place of its entry.
        s.items = [it for it in s.items
                   if not (it.get('app') == entry['app']
                           and ((replaces and it.get('id') == replaces) or (tag and it.get('tag') == tag)))]
        s.items.append(entry)
        s.save()


# ---------------------------------------------------------------- pause-level upkeep
def start_watch():
    """Puts dunst's pause level right when the panel or dunst went away without cleaning
    up. The bell for the panel is drawn by quick-tray, next to the quick settings button."""
    import gi
    gi.require_version('Gio', '2.0')
    from gi.repository import Gio, GLib
    st = {'open': False}
    if seen_time() is None:              # first run: what is already stored counts as seen
        mark_seen()

    def dunst_call(iface, method, args, reply=None, done=None):
        bus.call('org.freedesktop.Notifications', '/org/freedesktop/Notifications', iface, method, args,
                 reply, Gio.DBusCallFlags.NO_AUTO_START, 2000, None, done)

    def set_dunst_level(lv):
        dunst_call('org.freedesktop.DBus.Properties', 'Set',
                   GLib.Variant('(ssv)', ('org.dunstproject.cmd0', 'pauseLevel', GLib.Variant('u', lv))))

    def with_level(fn):
        def done(conn, res):
            try:
                lv = conn.call_finish(res).unpack()[0]
            except GLib.Error:
                return                   # dunst is not there; its name watch will call again
            fn(lv)
        dunst_call('org.freedesktop.DBus.Properties', 'Get', GLib.Variant('(ss)', ('org.dunstproject.cmd0', 'pauseLevel')),
                   GLib.VariantType('(v)'), done)

    def release_hold(lv):
        # A panel that died without its cleanup (crash, kill -9) leaves pop-ups held.
        if lv == PANEL_LEVEL:
            dunst_call('org.dunstproject.cmd0', 'NotificationCloseAll', None)
            set_dunst_level(0)

    def panel_appeared(*_):
        st['open'] = True

    def panel_vanished(*_):
        st['open'] = False
        GLib.timeout_add(300, lambda: (with_level(release_hold), False)[1])

    def dunst_appeared(*_):
        # Also after a dunst restart: the new dunst starts unpaused and sends no signal.
        def reconcile(lv):
            want = lv
            if os.path.exists(DND_MARK) and lv < DND_LEVEL:
                want = DND_LEVEL
            elif st['open'] and lv == 0:
                want = PANEL_LEVEL
            if want != lv:
                set_dunst_level(want)
        with_level(reconcile)

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    watches = [
        Gio.bus_watch_name_on_connection(bus, PANEL_NAME, Gio.BusNameWatcherFlags.NONE,
                                         panel_appeared, panel_vanished),
        Gio.bus_watch_name_on_connection(bus, 'org.freedesktop.Notifications', Gio.BusNameWatcherFlags.NONE,
                                         dunst_appeared, None),
    ]
    return bus, watches


def run_recorder():
    """Eavesdrop Notify calls and the server's replies (for the id) on the session bus."""
    import gi
    gi.require_version('Gio', '2.0')
    from gi.repository import Gio, GLib

    addr = Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None)
    conn = Gio.DBusConnection.new_for_address_sync(
        addr, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,
        None, None)
    # (caller unique name, serial) -> small Notify tuple. Only the filter thread touches it:
    # GDBus runs the filter for one message at a time.
    pending = {}

    def handle(args, nid):
        try:
            record(*args, nid)
        except Exception as e:   # never let one odd notification stop the recorder
            print('notif-recorder: %s' % e, file=sys.stderr)
        return False

    def hint(hints, key):
        v = hints.lookup_value(key, None)
        if v is None:
            return None
        t = v.get_type_string()
        if t == 's':
            return v.get_string()
        return v.unpack() if t in ('y', 'n', 'q', 'i', 'u', 'x', 't') else None

    def notify_args(body):
        # Pick the fields one by one: unpacking the whole body would turn image-data
        # hints into huge Python lists (slow, and the memory is not given back).
        if body is None or body.get_type_string() != '(susssasa{sv}i)':
            return None
        hints = body.get_child_value(6)
        return (body.get_child_value(0).get_string(), body.get_child_value(1).get_uint32(),
                body.get_child_value(3).get_string(), body.get_child_value(4).get_string(),
                hint(hints, 'urgency'),
                hint(hints, 'x-dunst-stack-tag') or hint(hints, 'x-canonical-private-synchronous'))

    def on_message(connection, message, incoming):
        # GDBus filters run in its worker thread: records are handed to the main loop.
        # Outgoing messages and replies pass through (BecomeMonitor needs its reply);
        # eavesdropped method calls are dropped, or GDBus would answer them with an
        # error and the bus disconnects monitors that send anything.
        if not incoming:
            return message
        mtype = message.get_message_type()
        if mtype == Gio.DBusMessageType.METHOD_CALL:
            if message.get_member() == 'Notify':
                args = notify_args(message.get_body())
                if args is None:
                    pass
                elif message.get_flags() & Gio.DBusMessageFlags.NO_REPLY_EXPECTED:
                    GLib.idle_add(handle, args, 0)      # no reply will bring the id
                else:
                    pending[(message.get_sender(), message.get_serial())] = args
                    if len(pending) > 64:              # replies that never came
                        pending.pop(next(iter(pending)))
            return None
        if mtype == Gio.DBusMessageType.METHOD_RETURN:
            args = pending.pop((message.get_destination(), message.get_reply_serial()), None)
            if args is not None:
                body = message.get_body()
                nid = body.get_child_value(0).get_uint32() if body is not None and body.get_type_string() == '(u)' else 0
                GLib.idle_add(handle, args, nid)
        return message

    conn.add_filter(on_message)
    conn.call_sync('org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus.Monitoring',
                   'BecomeMonitor', GLib.Variant('(asu)', ([
                       "type='method_call',interface='org.freedesktop.Notifications',member='Notify'",
                       "type='method_return',sender='org.freedesktop.Notifications'",
                   ], 0)), None, Gio.DBusCallFlags.NONE, -1, None)
    conn.connect('closed', lambda *a: loop.quit())
    watch = start_watch()        # noqa: F841  (kept alive for the main loop)
    loop = GLib.MainLoop()
    loop.run()
    sys.exit(1)   # the bus went away (session over)


# ---------------------------------------------------------------- panel
FOLD_MS = 160        # a card that comes or goes
CSS = b"""
window.bm { background-color: #0f1216; border: 1px solid #3a4045; }
.bm-header { border-bottom: 1px solid #1a1e22; }
button.bm-btn { background-image: none; background-color: #13161c; color: #a9bbc5;
  border: 1px solid #2b3238; border-radius: 6px; padding: 4px 12px; min-height: 0;
  box-shadow: none; text-shadow: none; font-family: "Maple Mono"; font-size: 9pt; }
button.bm-btn:hover { background-color: #1a1f26; border-color: #394047; color: #e2e4e8; }
button.bm-btn.on { background-color: #3760a3; border-color: #3760a3; color: #e2e4e8; }
button.bm-x { background-image: none; background-color: transparent; border: none; box-shadow: none;
  padding: 0 6px; min-height: 0; min-width: 0; color: #8a959d; font-family: "Maple Mono"; font-size: 11pt; }
button.bm-x:hover { color: #e2e4e8; background-color: #1e2430; border-radius: 6px; }
/* Per-card close: a filled button, so it is easy to see and hit. */
button.bm-close { background-image: none; background-color: #222830; color: #c4cbd1;
  border: none; border-radius: 6px; box-shadow: none; text-shadow: none;
  padding: 0; min-height: 22px; min-width: 22px; font-family: "Maple Mono"; font-size: 11pt; }
button.bm-close:hover { background-color: #2f363c; color: #e2e4e8; }
.bm-card { background-color: #171b21; border: 1px solid #171b21; border-radius: 8px; }
.bm-card.hover { background-color: #1a1f26; }
.bm-card.critical { border-color: #e5646e; }
button.bm-btn, button.bm-x, button.bm-close, .bm-card {
  transition: background-color 140ms ease-out, color 140ms ease-out, border-color 140ms ease-out; }
.bm revealer.gone { opacity: 0; transition: opacity 120ms ease-out; }
@keyframes bm-appear { from { opacity: 0; } to { opacity: 1; } }
.bm revealer.new { animation: bm-appear 200ms ease-out; }
.bm scrollbar, .bm scrollbar slider { min-width: 3px; border: none; background-image: none; }
.bm scrollbar { background-color: transparent; }
.bm scrollbar slider { background-color: #2b3238; border-radius: 2px; }
.bm scrollbar slider:hover { background-color: #6baaee; }
"""

MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def when(t):
    now = time.time()
    d = now - t
    if d < 60:
        return 'now'
    if d < 3600:
        return '%d min' % (d // 60)
    lt, ln = time.localtime(t), time.localtime(now)
    hm = time.strftime('%H:%M', lt)
    if lt.tm_yday == ln.tm_yday and lt.tm_year == ln.tm_year:
        return hm
    y = time.localtime(now - 86400)
    if lt.tm_yday == y.tm_yday and lt.tm_year == y.tm_year:
        return 'yesterday ' + hm
    return '%d %s %s' % (lt.tm_mday, MONTHS[lt.tm_mon - 1], hm)


def margins(w, top, end, bottom, start):
    w.set_margin_top(top); w.set_margin_end(end); w.set_margin_bottom(bottom); w.set_margin_start(start)
    return w


def esc(s):
    return html.escape(s, quote=False)


@functools.cache
def make_panel():
    """The class of the panel; notif-recorder needs no GTK."""
    from . import motion, ui
    from .ui import Gdk, Gio, GLib, Gtk, OutsideClicks, Pango, bar_geometry
    dunst = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    # Pop-ups held while the panel was open are closed when it closes (they are in the
    # list already); critical ones are left alone. Do-not-disturb holds are never touched.
    def call(interface, method, values=None):
        try:
            return dunst.call_sync('org.freedesktop.Notifications', '/org/freedesktop/Notifications', interface, method,
                                   values, None, Gio.DBusCallFlags.NO_AUTO_START, 2000, None)
        except GLib.Error as e:
            print('notif-center: dunst: %s' % e.message, file=sys.stderr)
            return None

    def level():
        found = call('org.freedesktop.DBus.Properties', 'Get', GLib.Variant('(ss)', (DUNST, 'pauseLevel')))
        return found.unpack()[0] if found else 0

    def set_level(number):
        call('org.freedesktop.DBus.Properties', 'Set',
             GLib.Variant('(ssv)', (DUNST, 'pauseLevel', GLib.Variant('u', number))))

    def dnd_on():
        return level() >= DND_LEVEL

    class Panel(motion.SlideWindow):
        WIDTH = 420

        def __init__(self):
            super().__init__('Notifications')
            self.get_style_context().add_class('bm')
            self.drawn = None                 # the notifications on show, to tell new ones
            self.closing = 0                  # the timer of cards that are on their way out
            self.folding = []                 # rows that open or close now
            self.rows = {}                    # what a row stands for -> the row
            self.had_focus, self.clicks = False, None
            self.make_layout()

        def start(self):
            """It was asked for."""
            self.opened = time.time()
            lv = level()
            if lv in (0, PANEL_LEVEL):        # PANEL_LEVEL here = left over by a killed panel
                set_level(PANEL_LEVEL)
                call(DUNST, 'NotificationCloseAll')         # toasts on screen are in the list too

            disp = Gdk.Display.get_default()
            _, px, py = disp.get_default_seat().get_pointer().get_position()
            geo = disp.get_monitor_at_point(px, py).get_geometry()
            # Hang right on the bar: with a gap, moving the pointer to the tray bell
            # crosses a tiled window, dwm moves focus there and the panel closes first.
            bar_y, bar_h, bar_x = bar_geometry(geo)
            self.max_h = max(240, geo.height - bar_h - 16)
            left = geo.x + 16 if bar_x > geo.x else geo.x + geo.width - self.wide() - 16
            self.hang(geo, bar_y, bar_h, left, self.wide())
            mark_seen()
            self.max_list = self.max_h - self.head.get_preferred_height()[1] - 2     # 2: the window's border
            self.scroll.set_max_content_height(self.max_list)   # fit() sets the height

            self.connect('key-press-event', self.on_key)
            self.connect('focus-in-event', self.on_focus_in)
            self.connect('focus-out-event', self.on_focus_out)
            self.connect('destroy', self.on_destroy)       # gives the pause level back
            try:
                self.clicks = OutsideClicks(self.on_click_anywhere)
            except OSError as e:
                print('notif-center: clicks outside the panel are not seen: %s' % e, file=sys.stderr)

            os.makedirs(STATE, mode=0o700, exist_ok=True)
            self.monitor = Gio.File.new_for_path(HISTORY).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
            self.monitor.connect('changed', lambda *a: GLib.idle_add(self.rebuild))
            GLib.timeout_add_seconds(30, lambda: (self.rebuild(), True)[1])
            # dunst announces pause-level changes (Alt+N included), so the button stays true.
            try:
                self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
                self.bus.signal_subscribe('org.freedesktop.Notifications', 'org.freedesktop.DBus.Properties',
                                          'PropertiesChanged', '/org/freedesktop/Notifications', None,
                                          Gio.DBusSignalFlags.NONE, self.on_dunst_props)
            except GLib.Error as e:
                print('notif-center: do-not-disturb changes are not seen: %s' % e.message, file=sys.stderr)
            self.rebuild()

        def make_layout(self):
            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self.add(outer)

            head = Gtk.Box(spacing=8)
            head.get_style_context().add_class('bm-header')
            self.head = head
            self.title = Gtk.Label(xalign=0)
            self.title.set_ellipsize(Pango.EllipsizeMode.END)
            margins(self.title, 12, 0, 12, 18)
            head.pack_start(self.title, True, True, 0)
            self.dnd = Gtk.Button(label='Silent')
            self.dnd.get_style_context().add_class('bm-btn')
            self.dnd.connect('clicked', self.toggle_dnd)
            head.pack_start(self.dnd, False, False, 0)
            clear = Gtk.Button(label='Clear all')
            clear.get_style_context().add_class('bm-btn')
            clear.connect('clicked', self.clear_all)
            margins(clear, 0, 16, 0, 0)
            for b in (self.dnd, clear):
                b.set_valign(Gtk.Align.CENTER)
            head.pack_start(clear, False, False, 0)
            outer.pack_start(head, False, False, 0)
            head.show_all()

            self.scroll = Gtk.ScrolledWindow()
            self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            self.listbox = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), 2, 0, 8, 0)
            self.scroll.add(self.listbox)
            outer.pack_start(self.scroll, True, True, 0)
            self.empty = margins(Gtk.Label(), 44, 18, 44, 18)
            self.empty.set_markup("<span foreground='#a9bbc5' font_desc='Maple Mono Bold 10'>No new notifications</span>\n"
                                  "<span foreground='#8a959d' font_desc='Maple Mono 9'>Notifications you receive collect here.</span>")
            self.empty.set_justify(Gtk.Justification.CENTER)
            self.empty.set_no_show_all(True)
            self.listbox.pack_start(self.empty, False, False, 0)
            self.show_items(self.load())
            self.listbox.show()               # fit() measures it before the window is shown

        # -------- data
        def load(self):
            with Store() as s:
                return list(s.items)

        def remove(self, pred):
            with Store() as s:
                s.items = [it for it in s.items if not pred(it)]
                s.save()
                left = {self.key(it) for it in s.items}
            # The cards fade while the list closes the gap; the last ones only fade, because
            # the line for an empty list takes their place. Then the list is built again.
            gone = [row for row in self.listbox.get_children() if getattr(row, 'keys', None) and not row.keys & left]
            for row in gone:
                row.get_style_context().add_class('gone')
            if left and gone:
                self.fold(gone, False)
            if self.closing:
                GLib.source_remove(self.closing)
            self.closing = GLib.timeout_add(FOLD_MS + 20 if left else 130, self.closed)

        def closed(self):
            self.closing = 0
            self.rebuild()
            return False

        def fold(self, rows, is_open):
            """Open or close rows of the list; the panel keeps to the height of the list."""
            for row in rows:
                row.set_reveal_child(is_open)
            if not self.folding:              # after: when the rows have their size for this frame
                self.fold_tick = self.get_frame_clock().connect_after('update', self.on_fold)
            self.folding += rows
            self.follow = True

        def on_fold(self, clock):
            self.fit()
            self.folding = [row for row in self.folding if row.get_parent() is not None
                            and row.get_child_revealed() != row.get_reveal_child()]
            if not self.folding:
                clock.disconnect(self.fold_tick)
                self.follow = False

        def clear_all(self, *_):
            self.remove(lambda it: True)
            call(DUNST, 'NotificationClearHistory')

        def toggle_dnd(self, *_):
            # The panel shows the state itself, so dwm-dnd's own pop-up is skipped.
            # Turning it off lands on PANEL_LEVEL, so held pop-ups do not flash up while open.
            env = dict(os.environ, DWM_DND_DUNSTIFY='true', DWM_DND_OFF_LEVEL=str(PANEL_LEVEL))
            subprocess.run(['/usr/local/bin/dwm-dnd', 'off' if dnd_on() else 'on'], env=env,
                           stdout=subprocess.DEVNULL, timeout=5)
            self.update_dnd()

        def on_dunst_props(self, conn, sender, path, iface, signal, params):
            changed = params.unpack()[1]
            if 'pauseLevel' not in changed:
                return
            if changed['pauseLevel'] == 0:         # DND turned off with Alt+N: keep holding
                set_level(PANEL_LEVEL)
            self.update_dnd()

        def update_dnd(self):
            ctx = self.dnd.get_style_context()
            # Fixed label, so the header never reflows; the filled style shows the state.
            if dnd_on():
                ctx.add_class('on')
                self.dnd.set_tooltip_text('Do not disturb is on (Alt+N)')
            else:
                ctx.remove_class('on')
                self.dnd.set_tooltip_text('Do not disturb (Alt+N)')

        # -------- view
        def rebuild(self):
            if self.closing:                  # closed() does it
                return False
            self.update_dnd()
            self.show_items(self.load())
            self.fit()
            new = [row for row in self.rows.values() if not row.get_reveal_child()]
            if new:
                self.fold(new, True)
            return False

        def show_items(self, items):
            """A row stays as long as its notification does; only what is new is made."""
            before, self.drawn = self.drawn, {self.key(it) for it in items}
            n = len(items)
            self.title.set_markup(
                "<span foreground='#dcdfe3' font_desc='Maple Mono Bold 11'>Notifications</span>"
                "<span foreground='#8a959d' font_desc='Maple Mono 10'>  %s</span>" % (n if n else ''))
            self.empty.set_visible(not items)
            # groups by app, the most recently active app first; newest card first
            groups = {}
            for it in reversed(items):
                groups.setdefault(it.get('app', ''), []).append(it)
            rows, self.rows = self.rows, {}
            for app, entries in groups.items():
                self.place(rows, (app,), lambda: self.group_header(app), "<span foreground='#a9bbc5' font_desc='Maple Mono Bold 9'>"
                           "%s</span><span foreground='#8a959d' font_desc='Maple Mono 9'>  %d</span>"
                           % (esc(app), len(entries)), entries, before)
                for it in entries:
                    self.place(rows, self.key(it) + (it.get('summary'), it.get('body'), it.get('urgency')),
                               lambda: self.card(it), "<span foreground='#8a959d' font_desc='Maple Mono 9'>%s</span>"
                               % esc(when(it.get('t', 0))), [it], before)
            for row in rows.values():
                row.destroy()

        def place(self, rows, what, make, words, entries, before):
            """The next row of the list, taken from rows or made; words are the part of it that can change."""
            while what in self.rows:          # the same notification twice
                what += ('again',)
            row = rows.pop(what, None)
            if row is None:
                row = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN, transition_duration=FOLD_MS)
                row.face, row.words = make(), None
                row.add(row.face)
                row.keys = {self.key(it) for it in entries}
                if before is None or row.keys & before or not self.get_mapped():
                    row.set_reveal_child(True)
                else:                         # it came while the panel is open
                    row.get_style_context().add_class('new')
                self.listbox.pack_start(row, False, False, 0)
                row.show_all()
            row.keys = {self.key(it) for it in entries}
            if row.words != words:
                row.words = words
                row.face.words.set_markup(words)
            self.rows[what] = row
            self.listbox.reorder_child(row, len(self.rows))      # the first is the line for an empty list

        def fit(self):
            # Height for the real width: the natural height GTK propagates by itself is
            # measured at the narrowest width, where every wrapped label is taller.
            _, nat = self.listbox.get_preferred_height_for_width(self.wide() - 2)
            self.scroll.set_min_content_height(min(nat, self.max_list))
            super().fit()

        def group_header(self, app):
            box = margins(Gtk.Box(spacing=6), 12, 26, 6, 18)
            lab = box.words = Gtk.Label(xalign=0)
            lab.set_ellipsize(Pango.EllipsizeMode.END)
            box.pack_start(lab, True, True, 0)
            x = Gtk.Button(label='×')
            x.get_style_context().add_class('bm-x')
            x.set_tooltip_text("Clear this app's notifications")
            x.connect('clicked', lambda *_: self.remove(lambda it: it.get('app', '') == app))
            box.pack_start(x, False, False, 0)
            return box

        @staticmethod
        def key(it):
            return it.get('t'), it.get('id'), it.get('app')

        def card(self, it):
            ev = margins(Gtk.EventBox(), 0, 16, 6, 16)
            ctx = ev.get_style_context()
            ctx.add_class('bm-card')
            urg = it.get('urgency', 'NORMAL')
            if urg == 'CRITICAL':
                ctx.add_class('critical')
            elif urg == 'LOW':
                ctx.add_class('low')
            ev.connect('enter-notify-event', lambda w, e: ctx.add_class('hover'))
            ev.connect('leave-notify-event',
                       lambda w, e: e.detail != Gdk.NotifyType.INFERIOR and ctx.remove_class('hover'))

            grid = margins(Gtk.Grid(column_spacing=10, row_spacing=4), 9, 9, 11, 13)
            ev.add(grid)
            summary = Gtk.Label(xalign=0)
            summary.set_markup("<span foreground='#e1e5e8' font_desc='Maple Mono Bold 10'>%s</span>"
                               % esc(it.get('summary') or it.get('app', '')))
            summary.set_line_wrap(True)
            summary.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            summary.set_lines(2)
            summary.set_ellipsize(Pango.EllipsizeMode.END)
            summary.set_hexpand(True)
            summary.set_max_width_chars(32)
            grid.attach(summary, 0, 0, 1, 1)

            side = Gtk.Box(spacing=8)
            t = ev.words = Gtk.Label()
            t.set_valign(Gtk.Align.CENTER)
            side.pack_start(t, False, False, 0)
            x = Gtk.Button(label='×')
            x.get_style_context().add_class('bm-close')
            x.set_tooltip_text('Delete this notification')
            key = self.key(it)
            x.connect('clicked', lambda *_: self.remove(lambda o: self.key(o) == key))
            side.pack_start(x, False, False, 0)
            side.set_valign(Gtk.Align.START)
            grid.attach(side, 1, 0, 1, 1)

            if it.get('body'):
                body = Gtk.Label(xalign=0)
                body.set_markup("<span foreground='#a9bbc5' font_desc='Maple Mono 9'>%s</span>" % esc(it['body']))
                body.set_line_wrap(True)
                body.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                body.set_lines(4)
                body.set_ellipsize(Pango.EllipsizeMode.END)
                body.set_max_width_chars(42)
                grid.attach(body, 0, 1, 2, 1)
            return ev

        # -------- closing
        def on_destroy(self, *_):
            mark_seen()
            if level() == PANEL_LEVEL:
                self.close_held()
                set_level(0)
            Gtk.main_quit()

        def close_held(self):
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            for it in self.load():
                nid = it.get('id')
                if (isinstance(nid, int) and nid > 0 and it.get('t', 0) >= self.opened - 1
                        and it.get('urgency') != 'CRITICAL'):
                    try:
                        bus.call_sync('org.freedesktop.Notifications', '/org/freedesktop/Notifications',
                                      'org.freedesktop.Notifications', 'CloseNotification',
                                      GLib.Variant('(u)', (nid,)), None, Gio.DBusCallFlags.NO_AUTO_START, 1000, None)
                    except GLib.Error:
                        pass

        def on_key(self, w, e):
            if e.keyval == Gdk.KEY_Escape:
                self.leave()
                return True
            return False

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
            if not self.is_active() and self.pointer_here():
                self.leave()
            return False

        def on_click_anywhere(self, button):
            if button in (1, 2, 3) and not self.pointer_here():
                self.leave()

    return Panel


def main(args=()):
    """Opens the panel or closes the open one; False if it closed one."""
    if os.path.basename(sys.argv[0]) == 'notif-recorder' or '--record' in args:
        run_recorder()
        return True
    from . import ui
    if ui.close_panel(PANEL_NAME):
        return False
    # A SIGTERM from a quick second toggle still runs on_destroy.
    return ui.run_window(PANEL_NAME, make_panel(), sheets=(CSS,))
