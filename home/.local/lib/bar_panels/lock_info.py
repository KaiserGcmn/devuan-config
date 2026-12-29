"""What the lock screen shows besides the time: the next plan, new notifications and the network.

quick-tray knows them anyway and keeps them in $XDG_RUNTIME_DIR/lock-screen/info, so the lock screen has
them in its first picture and starts nothing for them. Only a change writes the file. The lines are
described in lock_column.h of the lock screen (~/.local/src/desktop-patches/lock-plain), which reads it."""
import datetime
import os
import time

from gi.repository import Gio, GLib

from . import choices, desktop, plans

FOLDER = os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/run/user/%d' % os.getuid(), 'lock-screen')
FILE = os.path.join(FOLDER, 'info')
DAYS = 7                # a plan is shown at most this many days before
NM = 'org.freedesktop.NetworkManager'


def next_plan(items, now, title=True):
    """(text, when it is over or reads differently) of the first plan that has not begun; text '' without one.
    A plan without a time counts for its whole day, after those of that day that have one. Without title it
    only says when it is."""
    today = now.date()
    for n in range(DAYS):
        day = today + datetime.timedelta(n)
        coming = [p for p in plans.plans_of(items, day) if p.time is None or n or p.time > now.time()]
        if not coming:
            continue
        plan = min(coming, key=lambda p: (p.time is None, p.time or datetime.time.min))
        name = ('Today', 'Tomorrow')[n] if n < 2 else day.strftime('%a %-d %b')
        midnight = datetime.datetime.combine(today + datetime.timedelta(1), datetime.time.min)
        text = '%s%s, %s' % (name, plan.time.strftime(' %H:%M') if plan.time else '',
                             ' '.join(plan.title.split()) if title else 'a plan')
        return text, midnight if n or not plan.time else datetime.datetime.combine(day, plan.time)
    return '', datetime.datetime.combine(today + datetime.timedelta(1), datetime.time.min)


class LockInfo:
    def __init__(self):
        self.lines, self.source, self.writing, self.path = {}, 0, 0, None
        self.choice = self.chosen()
        os.makedirs(choices.CONFIG, exist_ok=True)
        self.settings = Gio.File.new_for_path(desktop.FILE).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.settings.connect('changed', self.on_choice)
        os.makedirs(FOLDER, mode=0o700, exist_ok=True)
        os.makedirs(plans.FOLDER, mode=0o700, exist_ok=True)
        self.monitor = Gio.File.new_for_path(plans.FOLDER).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.monitor.connect('changed', self.on_plans)
        self.look()
        Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.DO_NOT_AUTO_START, None, NM,
                                  '/org/freedesktop/NetworkManager', NM, None, self.on_manager)

    def set(self, key, line):
        if self.lines.get(key, '') == line:
            return
        self.lines[key] = line
        if not self.writing:                    # several changes at once are written once
            self.writing = GLib.idle_add(self.write)

    @staticmethod
    def chosen():
        now = desktop.load()
        return now['lock_plan'], now['lock_hide']

    def on_choice(self, *_):
        """The settings were written, perhaps those of the lock screen."""
        now = self.chosen()
        if now != self.choice:
            self.choice = now
            self.look()
            if not self.writing:
                self.writing = GLib.idle_add(self.write)

    def shown(self):
        """The lines without what the lock screen shall not show. It finds the month and the battery by itself."""
        plan, hidden = self.choice
        kept = [line for key, line in self.lines.items() if line and key not in hidden and (key != 'plan' or plan != 'off')]
        return kept + ['hide %s' % name for name in ('month', 'battery') if name in hidden]

    def write(self):
        self.writing = 0
        try:
            with open(FILE + '.new', 'w', opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
                f.writelines(line + '\n' for line in self.shown())
            os.replace(FILE + '.new', FILE)
        except OSError as e:
            print('quick-tray: %s: %s' % (FILE, e.strerror))
        return False

    def close(self):
        """Without quick-tray nothing would keep it true."""
        if self.writing:
            GLib.source_remove(self.writing)
        if os.path.exists(FILE):
            os.remove(FILE)

    def notifications(self, count):
        self.set('notifications', 'notifications %d' % count if count else '')

    # ---- plans
    def on_plans(self, _monitor, *args):
        if any(isinstance(f, Gio.File) and f.get_path() == plans.PLANS for f in args[:2]):
            self.look()

    def look(self):
        if self.source:
            GLib.source_remove(self.source)
            self.source = 0
        try:
            text, until = next_plan(plans.read_plans(), datetime.datetime.now(), self.choice[0] == 'all')
        except plans.Unreadable:                # it has said so
            self.set('plan', '')
            return
        self.set('plan', text and 'plan ' + text)
        # At least every hour, in case the system clock is set.
        wait = min(until.timestamp() - time.time(), plans.LOOK_AHEAD)
        self.source = GLib.timeout_add(int(max(wait, 0) * 1000) + 50, self.again)

    def again(self):
        self.source = 0
        self.look()
        return False

    # ---- network
    def on_manager(self, _source, result):
        try:
            self.manager = Gio.DBusProxy.new_for_bus_finish(result)
        except GLib.Error:                      # no system bus: the network is left out
            return
        self.manager.connect('g-properties-changed', self.on_network)
        self.manager.connect('notify::g-name-owner', self.on_network)
        self.routes = Gio.NetworkMonitor.get_default()
        self.routes.connect('network-changed', self.on_network)
        self.on_network()

    def on_network(self, *_):
        path = self.manager.get_cached_property('PrimaryConnection')
        path = path.unpack() if path is not None and self.manager.get_name_owner() else None
        if path == self.path and path != '/':
            return
        self.path = path
        if path is None:
            self.set('network', '')
            return
        if path == '/':
            self.other(self.manager.get_connection())
            return
        self.manager.get_connection().call(
            NM, path, 'org.freedesktop.DBus.Properties', 'GetAll', GLib.Variant('(s)', (NM + '.Connection.Active',)),
            GLib.VariantType('(a{sv})'), Gio.DBusCallFlags.NONE, 3000, None, self.on_connection, path)

    def other(self, bus):
        """No connection of NetworkManager: offline, or a card that it leaves to /etc/network/interfaces."""
        try:
            with open('/proc/net/route') as f:
                card = next((words[0] for words in map(str.split, f) if words[1] == '00000000'), None)
        except OSError:
            card = None
        if not card:
            self.offline()
            return
        kind = 'wifi' if os.path.isdir('/sys/class/net/%s/wireless' % card) else 'wired'

        def device(bus, result):
            try:
                path = bus.call_finish(result).unpack()[0]
            except GLib.Error:                  # NetworkManager does not know the card
                self.outside(kind)
                return
            bus.call(NM, path, 'org.freedesktop.DBus.Properties', 'Get',
                     GLib.Variant('(ss)', (NM + '.Device', 'Managed')), GLib.VariantType('(v)'),
                     Gio.DBusCallFlags.NONE, 3000, None, managed)

        def managed(bus, result):
            try:
                mine = bus.call_finish(result).unpack()[0]
            except GLib.Error:
                mine = False
            if mine:                            # still connecting, or the route is just going
                self.offline()
            else:
                self.outside(kind)

        bus.call(NM, '/org/freedesktop/NetworkManager', NM, 'GetDeviceByIpIface', GLib.Variant('(s)', (card,)),
                 GLib.VariantType('(o)'), Gio.DBusCallFlags.NONE, 3000, None, device)

    def offline(self):
        if self.path == '/':
            self.set('network', 'offline')

    def outside(self, kind):
        if self.path == '/':
            self.set('network', kind + {'wifi': ' Wi-Fi', 'wired': ' Wired'}[kind])

    def on_connection(self, bus, result, path):
        try:
            about = bus.call_finish(result).unpack()[0]
        except GLib.Error:                      # it is gone again already
            return
        if path == self.path:
            kind = 'wifi' if 'wireless' in about.get('Type', '') else 'wired'
            self.set('network', '%s %s' % (kind, ' '.join(about.get('Id', '').split())))
