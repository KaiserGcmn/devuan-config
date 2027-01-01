"""Bluetooth: BlueZ over D-Bus. The pairing agent is in pairing.py."""
import glob
import os
import sys

from gi.repository import Gio, GLib

from .common import STATE

BT_STATE = os.path.join(STATE, 'bluetooth')       # 'on' or 'off': the last choice in the panel
RFKILL = '/usr/sbin/rfkill'
SOUND = '0000110b', '0000110d', '0000111e', '00001108'      # its services: music, and calls with a microphone
BT_ICONS = {
    'audio-headset': 'audio-headphones-symbolic', 'audio-headphones': 'audio-headphones-symbolic',
    'audio-card': 'audio-speakers-symbolic', 'input-mouse': 'input-mouse-symbolic',
    'input-keyboard': 'input-keyboard-symbolic', 'input-gaming': 'input-gaming-symbolic',
    'phone': 'phone-symbolic', 'computer': 'computer-symbolic',
}


def bt_blocked():
    """True when Bluetooth is soft-blocked by rfkill (BlueZ cannot power it on then)."""
    for d in glob.glob('/sys/class/rfkill/rfkill*'):
        try:
            with open(d + '/type') as f:
                if f.read().strip() != 'bluetooth':
                    continue
            with open(d + '/soft') as f:
                if f.read().strip() == '1':
                    return True
        except OSError:
            pass
    return False


def bt_wanted():
    """The last on/off choice made in the panel: 'on', 'off' or None."""
    try:
        with open(BT_STATE) as f:
            return f.read().strip() or None
    except OSError:
        return None


class Bluetooth:
    """BlueZ over the system bus, from start() on. The last on/off choice is kept in BT_STATE: bluetoothd
    switches the adapter on at every start, and quick-tray switches it off again."""

    KINDS = {'audio-headset': 'Headset', 'audio-headphones': 'Headphones', 'audio-card': 'Speaker',
             'input-mouse': 'Mouse', 'input-keyboard': 'Keyboard', 'input-gaming': 'Game controller',
             'input-tablet': 'Tablet', 'phone': 'Phone', 'computer': 'Computer'}

    def __init__(self, on_change):
        self.on_change = on_change
        self.queued = False
        self.objects = {}
        self.adapter = None
        self.discovering = False
        self.discover_error = None
        try:
            self.sys = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            self.sys = None

    def start(self):
        if self.sys is None:
            return
        self.sub = self.sys.signal_subscribe('org.bluez', None, None, None, None, Gio.DBusSignalFlags.NONE,
                                             self.queue)
        self.read()

    def queue(self, *_):
        if not self.queued:
            self.queued = True
            GLib.timeout_add(200, self.changed)

    def changed(self):
        self.queued = False
        self.read()
        self.on_change()
        return False

    def read(self):
        if self.sys is None:
            return
        try:
            self.objects = self.sys.call_sync('org.bluez', '/', 'org.freedesktop.DBus.ObjectManager',
                                              'GetManagedObjects', None, GLib.VariantType('(a{oa{sa{sv}}})'),
                                              Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        except GLib.Error:
            self.objects = {}
        self.adapter = next((p for p in sorted(self.objects) if 'org.bluez.Adapter1' in self.objects[p]), None)
        if self.adapter is None:
            self.discovering = False

    @property
    def available(self):
        return self.adapter is not None

    @property
    def powered(self):
        return bool(self.adapter and self.objects[self.adapter]['org.bluez.Adapter1'].get('Powered'))

    def own(self, name):
        """A property of the adapter."""
        return self.objects[self.adapter]['org.bluez.Adapter1'].get(name) if self.adapter else None

    def set_visible(self, on):
        self.set_prop(self.adapter, 'org.bluez.Adapter1', 'Discoverable', GLib.Variant('b', on))

    def rename(self, path, name, done):
        """The name that is shown here for a device, or the one that others see of this computer; '' is the usual one."""
        self.change(path, 'Adapter1' if path == self.adapter else 'Device1', 'Alias', GLib.Variant('s', name), done)

    def trust(self, path, on, done):
        self.change(path, 'Device1', 'Trusted', GLib.Variant('b', on), done)

    def change(self, path, kind, name, value, done):
        """Set a property; done(None) or done(message)."""
        def finished(conn, res):
            try:
                conn.call_finish(res)
                done(None)
            except GLib.Error as e:
                Gio.DBusError.strip_remote_error(e)
                done(e.message)
        self.set_prop(path, 'org.bluez.' + kind, name, value, finished)

    def set_prop(self, path, iface, name, value, done=None):
        self.sys.call('org.bluez', path, 'org.freedesktop.DBus.Properties', 'Set',
                      GLib.Variant('(ssv)', (iface, name, value)), None, Gio.DBusCallFlags.NONE, 5000, None,
                      done or self.report)

    @staticmethod
    def report(conn, res):
        try:
            conn.call_finish(res)
        except GLib.Error as e:
            print('quick-settings: bluetooth: %s' % e.message, file=sys.stderr)

    def set_power(self, on):
        try:
            os.makedirs(STATE, mode=0o700, exist_ok=True)
            with open(BT_STATE, 'w') as f:
                f.write('on' if on else 'off')
        except OSError as e:
            print('quick-settings: %s' % e, file=sys.stderr)
        if self.adapter is None:
            return
        if on and bt_blocked():
            # /dev/rfkill is writable for the seat user (uaccess); BlueZ refuses while blocked.
            # Run without blocking the panel; a failure is reported, not ignored.
            adapter = self.adapter
            try:
                proc = Gio.Subprocess.new([RFKILL, 'unblock', 'bluetooth'], Gio.SubprocessFlags.NONE)
            except GLib.Error as e:
                print('quick-settings: rfkill unblock: %s' % e.message, file=sys.stderr)
                return

            def unblocked(p, res):
                try:
                    p.wait_check_finish(res)
                except GLib.Error as e:
                    print('quick-settings: rfkill unblock bluetooth failed: %s' % e.message,
                          file=sys.stderr)
                    return
                GLib.timeout_add(500, lambda: (self.set_prop(adapter, 'org.bluez.Adapter1', 'Powered',
                                                             GLib.Variant('b', True)), False)[1])
            proc.wait_check_async(None, unblocked)
            return
        self.set_prop(self.adapter, 'org.bluez.Adapter1', 'Powered', GLib.Variant('b', on))

    def devices(self):
        """Paired (or connected) devices of the adapter."""
        res = []
        for path, ifaces in self.objects.items():
            d = ifaces.get('org.bluez.Device1')
            if not d or not (d.get('Paired') or d.get('Connected')):
                continue
            if self.adapter and d.get('Adapter') != self.adapter:
                continue
            res.append({'path': path, 'name': d.get('Alias') or d.get('Name') or d.get('Address', '?'),
                        'connected': bool(d.get('Connected')), 'icon': d.get('Icon', ''), 'address': d.get('Address', ''),
                        'trusted': bool(d.get('Trusted')), 'sound': any(u.startswith(SOUND) for u in d.get('UUIDs') or ()),
                        'battery': ifaces.get('org.bluez.Battery1', {}).get('Percentage')})
        return sorted(res, key=lambda d: (not d['connected'], d['name'].lower()))

    def nearby(self):
        """Devices found by the running search that are not paired yet and have a name."""
        res = []
        for path, ifaces in self.objects.items():
            d = ifaces.get('org.bluez.Device1')
            if not d or d.get('Paired') or not d.get('Name') or d.get('RSSI') is None \
                    or d.get('Adapter') != self.adapter:
                continue
            res.append({'path': path, 'name': d.get('Alias') or d['Name'], 'icon': d.get('Icon', ''),
                        'rssi': d['RSSI'], 'kind': self.KINDS.get(d.get('Icon', ''), 'Device')})
        return sorted(res, key=lambda d: (-d['rssi'], d['name'].lower()))

    def discover(self, on):
        """Start or stop looking for new devices. bluetoothd also stops it when this
        process exits."""
        if self.adapter is None or on == self.discovering:
            return
        self.discovering, self.discover_error = on, None

        def done(conn, res):
            try:
                conn.call_finish(res)
            except GLib.Error as e:
                if on:
                    Gio.DBusError.strip_remote_error(e)
                    self.discovering, self.discover_error = False, e.message
                    self.on_change()
        self.sys.call('org.bluez', self.adapter, 'org.bluez.Adapter1', 'StartDiscovery' if on else 'StopDiscovery',
                      None, None, Gio.DBusCallFlags.NONE, 5000, None, done)

    def pair(self, path, done):
        """Pair, trust (so it may reconnect without asking) and connect. done(None),
        done('connect') when it paired but did not connect, or done(message)."""
        def connected(conn, res):
            try:
                conn.call_finish(res)
                done(None)
            except GLib.Error:
                # Bluetooth LE devices (game controllers, mice) connect by themselves right
                # after pairing, and Connect then fails with InProgress or the like. Judge
                # by the device's own state a moment later.
                GLib.timeout_add(3000, check)

        def check():
            def got(conn, res):
                try:
                    on = conn.call_finish(res).unpack()[0]
                except GLib.Error:
                    on = False
                done(None if on else 'connect')
            self.sys.call('org.bluez', path, 'org.freedesktop.DBus.Properties', 'Get',
                          GLib.Variant('(ss)', ('org.bluez.Device1', 'Connected')), GLib.VariantType('(v)'),
                          Gio.DBusCallFlags.NONE, 5000, None, got)
            return False

        def trusted(conn, res):
            self.report(conn, res)
            self.sys.call('org.bluez', path, 'org.bluez.Device1', 'Connect', None, None,
                          Gio.DBusCallFlags.NONE, 30000, None, connected)

        def paired(conn, res):
            try:
                conn.call_finish(res)
            except GLib.Error as e:
                if Gio.DBusError.get_remote_error(e) != 'org.bluez.Error.AlreadyExists':
                    Gio.DBusError.strip_remote_error(e)
                    done(e.message)
                    return
            self.set_prop(path, 'org.bluez.Device1', 'Trusted', GLib.Variant('b', True), trusted)
        # The pairing agent (quick-tray) shows a code or asks for a PIN when the device needs one.
        self.sys.call('org.bluez', path, 'org.bluez.Device1', 'Pair', None, None,
                      Gio.DBusCallFlags.NONE, 90000, None, paired)

    def remove(self, path, done):
        def finished(conn, res):
            try:
                conn.call_finish(res)
                done(None)
            except GLib.Error as e:
                Gio.DBusError.strip_remote_error(e)
                done(e.message)
        self.sys.call('org.bluez', self.adapter, 'org.bluez.Adapter1', 'RemoveDevice', GLib.Variant('(o)', (path,)),
                      None, Gio.DBusCallFlags.NONE, 10000, None, finished)

    def connect(self, path, on, done):
        def finished(conn, res):
            try:
                conn.call_finish(res)
                done(None)
            except GLib.Error as e:
                Gio.DBusError.strip_remote_error(e)
                done(e.message)
        self.sys.call('org.bluez', path, 'org.bluez.Device1', 'Connect' if on else 'Disconnect', None, None,
                      Gio.DBusCallFlags.NONE, 30000, None, finished)
