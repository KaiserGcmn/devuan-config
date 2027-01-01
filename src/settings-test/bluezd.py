"""A stand-in for bluetoothd on a bus of its own: bluezd.py CALLS. Headphones that are connected and a phone that is not. It notes
every call. While the file CALLS.ask is there the phone wants to connect, and the answer of the pairing agent is noted."""
import os
import sys

from gi.repository import Gio, GLib

calls = sys.argv[1]
ROOT, HERE = '/org/bluez', '/org/bluez/hci0'
PHONE, MUSIC = HERE + '/dev_11_11_11_11_11_11', HERE + '/dev_22_22_22_22_22_22'
V = GLib.Variant
made_up = lambda pair: ':'.join([pair] * 6)
device = lambda name, kind, address, on, uuids: {'org.bluez.Device1': {
    'Name': V('s', name), 'Alias': V('s', name), 'Icon': V('s', kind), 'Address': V('s', address), 'Paired': V('b', True), 'Trusted': V('b', True),
    'Connected': V('b', on), 'Adapter': V('o', HERE), 'UUIDs': V('as', uuids)}}
things = {
    HERE: {'org.bluez.Adapter1': {'Name': V('s', 'computer'), 'Alias': V('s', 'computer'), 'Powered': V('b', True), 'Discoverable': V('b', False),
                                  'DiscoverableTimeout': V('u', 180), 'Address': V('s', made_up('00'))}},
    PHONE: device('My phone', 'phone', made_up('11'), False, []),
    MUSIC: device('Headphones', 'audio-headset', made_up('22'), True, ['0000110b-0000-1000-8000-00805f9b34fb'])}
XML = '''<node><interface name="org.freedesktop.DBus.ObjectManager"><method name="GetManagedObjects"><arg type="a{oa{sa{sv}}}" direction="out"/></method></interface>
<interface name="org.freedesktop.DBus.Properties"><method name="Set"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/></method>
<method name="Get"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method></interface>
<interface name="org.bluez.AgentManager1"><method name="RegisterAgent"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="RequestDefaultAgent"><arg type="o" direction="in"/></method></interface></node>'''
MANAGER, PROPERTIES, AGENTS = Gio.DBusNodeInfo.new_for_xml(XML).interfaces
bus = Gio.DBusConnection.new_for_address_sync(os.environ['DBUS_SYSTEM_BUS_ADDRESS'], Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
                                              Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
agent = []


def note(*words):
    with open(calls, 'a') as f:
        f.write(' '.join(map(str, words)) + '\n')


def call(_bus, who, path, _interface, method, args, answer):
    if method == 'GetManagedObjects':
        answer.return_value(V('(a{oa{sa{sv}}})', (things,)))
    elif method == 'Get':
        kind, name = args.unpack()
        answer.return_value(V('(v)', (things[path][kind][name],)))
    elif method == 'Set':
        kind, name, value = args.unpack()
        note('Set', path.rpartition('/')[2], name, value)
        if name == 'Alias' and not value:       # as BlueZ does it
            value = things[path][kind]['Name'].unpack()
        things[path][kind][name] = V(things[path][kind][name].get_type_string(), value)
        answer.return_value(None)
        bus.emit_signal(None, path, 'org.freedesktop.DBus.Properties', 'PropertiesChanged', V('(sa{sv}as)', (kind, {name: things[path][kind][name]}, [])))
    else:
        if method == 'RegisterAgent':
            agent[:] = [(who, args.unpack()[0])]
        answer.return_value(None)


def look():
    if agent and os.path.exists(calls + '.ask'):
        os.remove(calls + '.ask')

        def answered(_bus, res):
            try:
                bus.call_finish(res)
                note('allowed')
            except GLib.Error as e:
                note('denied', e.message)
        bus.call(*agent[0], 'org.bluez.Agent1', 'AuthorizeService', V('(os)', (PHONE, '0000111f-0000-1000-8000-00805f9b34fb')), None,
                 Gio.DBusCallFlags.NONE, 60000, None, answered)
    return True


bus.register_object('/', MANAGER, call, None, None)
bus.register_object(ROOT, AGENTS, call, None, None)
for path in things:
    bus.register_object(path, PROPERTIES, call, None, None)
Gio.bus_own_name_on_connection(bus, 'org.bluez', Gio.BusNameOwnerFlags.NONE, None, None)
GLib.timeout_add(20, look)
GLib.MainLoop().run()
