"""A stand-in for fprintd on a bus of its own: fprintd.py CALLS. It notes every call. The finger is read when the
file CALLS.touch says how ("ok", "retry", "duplicate"); the file CALLS.no refuses the password."""
import os
import sys

from gi.repository import Gio, GLib

calls, fingers = sys.argv[1], ['right-index-finger']
XML = '''<node><interface name="net.reactivated.Fprint.Manager"><method name="GetDefaultDevice"><arg type="o" direction="out"/></method></interface>
<interface name="net.reactivated.Fprint.Device"><property name="num-enroll-stages" type="i" access="read"/>
<method name="ListEnrolledFingers"><arg type="s" direction="in"/><arg type="as" direction="out"/></method>
<method name="Claim"><arg type="s" direction="in"/></method><method name="Release"/>
<method name="EnrollStart"><arg type="s" direction="in"/></method><method name="EnrollStop"/>
<method name="DeleteEnrolledFinger"><arg type="s" direction="in"/></method>
<signal name="EnrollStatus"><arg type="s"/><arg type="b"/></signal></interface></node>'''
manager, device = Gio.DBusNodeInfo.new_for_xml(XML).interfaces
bus = Gio.DBusConnection.new_for_address_sync(os.environ['DBUS_SYSTEM_BUS_ADDRESS'], Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
                                              Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
state = {'claimed': False, 'finger': None, 'step': 0}
PLACE = '/net/reactivated/Fprint/Device/0'


def call(_bus, _who, _path, _interface, method, args, answer):
    with open(calls, 'a') as f:
        f.write(' '.join([method, *args.unpack()]).strip() + '\n')
    fail = lambda name: answer.return_dbus_error('net.reactivated.Fprint.Error.' + name, name)
    if method == 'GetDefaultDevice':
        answer.return_value(GLib.Variant('(o)', (PLACE,)))
        return
    if method == 'ListEnrolledFingers':
        if fingers:
            answer.return_value(GLib.Variant('(as)', (fingers,)))
        else:
            fail('NoEnrolledPrints')
        return
    if method in ('EnrollStart', 'DeleteEnrolledFinger') and os.path.exists(calls + '.no'):
        fail('PermissionDenied')
        return
    if method != 'Claim' and not state['claimed']:
        fail('ClaimDevice')
        return
    if method in ('Claim', 'Release'):
        state['claimed'] = method == 'Claim'
    elif method == 'EnrollStart':
        state.update(finger=args.unpack()[0], step=0)
    elif method == 'EnrollStop':
        state['finger'] = None
    else:
        fingers.remove(args.unpack()[0])
    answer.return_value(None)


def touch():
    if state['finger'] and os.path.exists(calls + '.touch'):
        with open(calls + '.touch') as f:
            how = f.read()
        os.remove(calls + '.touch')
        state['step'] += how == 'ok'
        ended = how == 'duplicate' or state['step'] == 3
        word = {'retry': 'enroll-retry-scan', 'duplicate': 'enroll-duplicate'}.get(how, 'enroll-completed' if ended else 'enroll-stage-passed')
        if word == 'enroll-completed':
            fingers.append(state['finger'])
        bus.emit_signal(None, PLACE, device.name, 'EnrollStatus', GLib.Variant('(sb)', (word, ended)))
    return True


bus.register_object('/net/reactivated/Fprint/Manager', manager, call, None, None)
bus.register_object(PLACE, device, call, lambda *_: GLib.Variant('i', 3), None)
Gio.bus_own_name_on_connection(bus, 'net.reactivated.Fprint', Gio.BusNameOwnerFlags.NONE, None, None)
GLib.timeout_add(20, touch)
GLib.MainLoop().run()
