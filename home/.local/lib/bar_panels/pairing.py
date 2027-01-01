"""The Bluetooth pairing agent of quick-tray, with its code and PIN prompts."""
import sys
import time

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import desktop  # noqa: E402
from .bluetooth import Bluetooth, bt_wanted  # noqa: E402
from .common import esc  # noqa: E402
from .ui import margins, styled, text_label  # noqa: E402

AGENT_XML = """<node><interface name="org.bluez.Agent1">
  <method name="Release"/>
  <method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
  <method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
  <method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
  <method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/>
    <arg type="q" direction="in"/></method>
  <method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
  <method name="RequestAuthorization"><arg type="o" direction="in"/></method>
  <method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
  <method name="Cancel"/>
</interface></node>"""


class PairingAgent:
    """The session's Bluetooth pairing agent (org.bluez.Agent1), kept by quick-tray. It shows
    the code to compare or type, and asks for a PIN when a device needs one. Only
    bluetoothd may call it. It also keeps Bluetooth off at start when the user left it off."""

    PATH = '/local/quicksettings/agent'

    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.bluez = None                      # bluetoothd's unique bus name
        self.current = None                    # the open dialog: {'win', 'inv', 'dev', 'timer'}
        info = Gio.DBusNodeInfo.new_for_xml(AGENT_XML).interfaces[0]
        self.reg = self.bus.register_object(self.PATH, info, self.on_call, None, None)
        self.bus.signal_subscribe('org.bluez', 'org.freedesktop.DBus.ObjectManager', 'InterfacesAdded', '/', None,
                                  Gio.DBusSignalFlags.NONE, self.on_added)
        self.watch = Gio.bus_watch_name_on_connection(self.bus, 'org.bluez', Gio.BusNameWatcherFlags.NONE,
                                                      self.on_bluez, self.off_bluez)

    # -------- bluetoothd
    def on_bluez(self, conn, name, owner):
        self.bluez = owner

        def registered(conn, res):
            try:
                conn.call_finish(res)
            except GLib.Error as e:
                print('quick-tray: pairing agent not registered: %s' % e.message, file=sys.stderr)
                return
            conn.call('org.bluez', '/org/bluez', 'org.bluez.AgentManager1', 'RequestDefaultAgent',
                      GLib.Variant('(o)', (self.PATH,)), None, Gio.DBusCallFlags.NONE, 5000, None, Bluetooth.report)
        conn.call('org.bluez', '/org/bluez', 'org.bluez.AgentManager1', 'RegisterAgent',
                  GLib.Variant('(os)', (self.PATH, 'KeyboardDisplay')), None, Gio.DBusCallFlags.NONE, 5000, None,
                  registered)
        GLib.timeout_add(1500, self.keep_off)

    def off_bluez(self, *_):
        self.bluez = None
        self.close()

    def on_added(self, conn, sender, path, iface, signal_name, params):
        if 'org.bluez.Adapter1' in params.unpack()[1]:
            GLib.timeout_add(800, self.keep_off)

    def keep_off(self):
        # bluetoothd powers every adapter on when it starts (AutoEnable).
        if bt_wanted() == 'off':
            try:
                objects = self.bus.call_sync('org.bluez', '/', 'org.freedesktop.DBus.ObjectManager',
                                             'GetManagedObjects', None, GLib.VariantType('(a{oa{sa{sv}}})'),
                                             Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
            except GLib.Error:
                objects = {}
            for path, ifaces in objects.items():
                if ifaces.get('org.bluez.Adapter1', {}).get('Powered'):
                    self.bus.call('org.bluez', path, 'org.freedesktop.DBus.Properties', 'Set',
                                  GLib.Variant('(ssv)', ('org.bluez.Adapter1', 'Powered', GLib.Variant('b', False))),
                                  None, Gio.DBusCallFlags.NONE, 5000, None, Bluetooth.report)
        return False

    def device_prop(self, dev, name):
        try:
            return self.bus.call_sync('org.bluez', dev, 'org.freedesktop.DBus.Properties', 'Get',
                                      GLib.Variant('(ss)', ('org.bluez.Device1', name)), GLib.VariantType('(v)'),
                                      Gio.DBusCallFlags.NONE, 1000, None).unpack()[0]
        except GLib.Error:
            return None

    # -------- Agent1
    def on_call(self, conn, sender, path, iface, method, params, inv):
        if sender != self.bluez:
            inv.return_dbus_error('org.bluez.Error.Rejected', 'Only bluetoothd may use this agent')
            return
        args = params.unpack()
        if method in ('Release', 'Cancel'):
            self.close()
            inv.return_value(None)
            return
        dev = args[0]
        name = self.device_prop(dev, 'Alias') or 'A device'
        if method == 'RequestConfirmation':
            self.ask(inv, dev, 'Pair with %s?' % name, 'Check that the device shows the same code.',
                     code='%06d' % args[1], ok='Pair')
        elif method == 'RequestAuthorization':
            self.ask(inv, dev, 'Pair with %s?' % name, 'The device wants to pair with this computer.', ok='Pair')
        elif method == 'AuthorizeService':
            if self.device_prop(dev, 'Address') in desktop.load()['bt_ask']:
                self.ask(inv, dev, 'Allow %s to connect?' % name, 'You chose to be asked for this device.', ok='Allow', cancel='Deny')
            elif self.device_prop(dev, 'Paired'):
                # Paired here before, but not trusted: trust it so it stops asking.
                self.bus.call('org.bluez', dev, 'org.freedesktop.DBus.Properties', 'Set',
                              GLib.Variant('(ssv)', ('org.bluez.Device1', 'Trusted', GLib.Variant('b', True))),
                              None, Gio.DBusCallFlags.NONE, 5000, None, Bluetooth.report)
                inv.return_value(None)
            else:
                self.ask(inv, dev, 'Allow %s to connect?' % name, 'The device is not paired with this computer.',
                         ok='Allow', cancel='Deny')
        elif method == 'RequestPinCode':
            self.ask(inv, dev, 'Pair with %s' % name, 'Type the PIN of the device (often 0000 or 1234).',
                     entry='pin', ok='Pair')
        elif method == 'RequestPasskey':
            self.ask(inv, dev, 'Pair with %s' % name, 'Type the 6-digit code that the device shows.',
                     entry='passkey', ok='Pair')
        elif method == 'DisplayPinCode':
            inv.return_value(None)
            self.ask(None, dev, 'Pair with %s' % name, 'Type this code on the device, then press Enter.',
                     code=args[1])
        elif method == 'DisplayPasskey':
            inv.return_value(None)
            if self.current is None or self.current['dev'] != dev:
                self.ask(None, dev, 'Pair with %s' % name, 'Type this code on the device, then press Enter.',
                         code='%06d' % args[1])
        else:
            inv.return_dbus_error('org.bluez.Error.Rejected', 'Unknown method')

    # -------- dialog
    def close(self, reply=None):
        cur, self.current = self.current, None
        if cur is None:
            return
        if cur['timer']:
            GLib.source_remove(cur['timer'])
        if cur['inv'] is not None:
            if reply is None:
                cur['inv'].return_dbus_error('org.bluez.Error.Canceled', 'Canceled')
            else:
                cur['inv'].return_value(reply)
        cur['win'].destroy()

    def answer(self, cur, ok, entry):
        if cur is not self.current:
            return
        if not ok:
            if cur['inv'] is None:              # a code is on show: stop the pairing itself
                self.bus.call('org.bluez', cur['dev'], 'org.bluez.Device1', 'CancelPairing', None, None,
                              Gio.DBusCallFlags.NONE, 5000, None, None)
                self.close()
            else:
                cur['inv'].return_dbus_error('org.bluez.Error.Rejected', 'Rejected by the user')
                cur['inv'] = None
                self.close()
            return
        if cur['kind'] == 'pin':
            text = entry.get_text().strip()
            if not 1 <= len(text) <= 16:
                return
            self.close(GLib.Variant('(s)', (text,)))
        elif cur['kind'] == 'passkey':
            text = entry.get_text().strip()
            if not (text.isdigit() and int(text) <= 999999):
                return
            self.close(GLib.Variant('(u)', (int(text),)))
        else:
            if cur['inv'] is not None:
                cur['inv'].return_value(None)
                cur['inv'] = None
            self.close()

    def ask(self, inv, dev, title, text, code=None, entry=None, ok=None, cancel='Cancel'):
        self.close()                            # a new request replaces an open one
        win = Gtk.Window(title='Bluetooth pairing')
        win.set_type_hint(Gdk.WindowTypeHint.DIALOG)   # dwm floats dialogs
        win.set_decorated(False)
        win.set_keep_above(True)
        win.set_resizable(False)
        win.set_position(Gtk.WindowPosition.CENTER)
        win.set_default_size(340, -1)
        styled(win, 'qs')
        box = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10), 16, 18, 14, 18)
        box.pack_start(text_label("<span foreground='#dcdfe3' weight='bold'>%s</span>" % esc(title)), False, False, 0)
        lab = text_label("<span foreground='#a9bbc5'>%s</span>" % esc(text))
        lab.set_ellipsize(Pango.EllipsizeMode.NONE)
        lab.set_line_wrap(True)
        lab.set_max_width_chars(40)
        box.pack_start(lab, False, False, 0)
        if code:
            box.pack_start(text_label("<span foreground='#e2e4e8' size='xx-large' letter_spacing='3000'>%s</span>"
                                      % esc(code), xalign=0.5), False, False, 4)
        field = None
        if entry:
            field = Gtk.Entry()
            field.set_max_length(16 if entry == 'pin' else 6)
            if entry == 'passkey':
                field.set_input_purpose(Gtk.InputPurpose.DIGITS)
            box.pack_start(field, False, False, 0)
        line = Gtk.Box(spacing=8)
        cur = {'win': win, 'inv': inv, 'dev': dev, 'timer': 0, 'kind': entry}
        if ok:
            b = styled(Gtk.Button(label=ok), 'qs-btn', 'primary')
            b.connect('clicked', lambda *_: self.answer(cur, True, field))
            line.pack_end(b, False, False, 0)
            if field is not None:
                field.connect('activate', lambda *_: self.answer(cur, True, field))
        c = styled(Gtk.Button(label=cancel), 'qs-btn')
        c.connect('clicked', lambda *_: self.answer(cur, False, field))
        line.pack_end(c, False, False, 0)
        box.pack_start(line, False, False, 2)
        win.add(box)
        win.connect('key-press-event', lambda w, e: (self.answer(cur, False, field), True)[1]
                    if e.keyval == Gdk.KEY_Escape else False)
        if inv is None:
            # Only a code on show: close it once the device is paired (or after 2 minutes).
            started = time.monotonic()

            def check():
                if cur is not self.current:
                    return False
                if self.device_prop(dev, 'Paired') or time.monotonic() - started > 120:
                    cur['timer'] = 0
                    self.close()
                    return False
                return True
            cur['timer'] = GLib.timeout_add(1000, check)
        self.current = cur
        win.show_all()
        win.present()
        if field is not None:
            field.grab_focus()
