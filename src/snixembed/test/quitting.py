#!/usr/bin/python3
"""A tray program with a menu that goes away in the middle of a call. quitting.py HOW
    event    ends when an entry is clicked, without an answer to the call
    show     ends when its menu is about to be shown, without an answer
    answer   answers the click first, then ends
    silent   never answers the click and goes on (ends after 3 s)
A second word is the name of its icon."""
import os
import sys

from gi.repository import Gio, GLib

HOW = sys.argv[1]
XML = '''<node>
<interface name="org.kde.StatusNotifierItem">
 <property name="Id" type="s" access="read"/><property name="Title" type="s" access="read"/>
 <property name="IconName" type="s" access="read"/><property name="Menu" type="o" access="read"/>
 <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
</interface>
<interface name="com.canonical.dbusmenu">
 <property name="Version" type="u" access="read"/><property name="Status" type="s" access="read"/>
 <property name="TextDirection" type="s" access="read"/><property name="IconThemePath" type="as" access="read"/>
 <method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/>
  <arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
 <method name="GetGroupProperties"><arg type="ai" direction="in"/><arg type="as" direction="in"/><arg type="a(ia{sv})" direction="out"/></method>
 <method name="GetProperty"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method>
 <method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/><arg type="u" direction="in"/></method>
 <method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
</interface></node>'''
s, b = lambda t: GLib.Variant('s', t), lambda t: GLib.Variant('b', t)
ENTRIES = {i: {'label': s(t), 'enabled': b(True), 'visible': b(True)} for i, t in enumerate(('First entry', 'Second entry', 'More', 'Quit'), 1)}
ENTRIES[3]['children-display'] = s('submenu')
ENTRIES[5] = {'label': s('Inside'), 'enabled': b(True), 'visible': b(True)}
ITEM = {'Id': s('quitting'), 'Title': s('Quitting'), 'IconName': s(sys.argv[2] if len(sys.argv) > 2 else 'edit-undo'), 'Menu': GLib.Variant('o', '/menu'),
        'ToolTip': GLib.Variant('(sa(iiay)ss)', ('', [], 'Quitting', '')), 'Version': GLib.Variant('u', 2), 'Status': s('normal'),
        'TextDirection': s('ltr'), 'IconThemePath': GLib.Variant('as', [])}


def entry(i):
    inside = [GLib.Variant('v', entry(5))] if i == 3 else []
    return GLib.Variant('(ia{sv}av)', (i, ENTRIES[i], [v.get_variant() for v in inside]))


def call(_conn, _sender, _path, _interface, name, args, answer):
    print(name, args.print_(False), flush=True)
    if name == 'GetLayout':
        root = (0, {'children-display': s('submenu')}, [entry(i) for i in (1, 2, 3, 4)])
        answer.return_value(GLib.Variant('(u(ia{sv}av))', (1, root)))
    elif name == 'GetGroupProperties':
        ids = args[0] or list(ENTRIES)
        answer.return_value(GLib.Variant('(a(ia{sv}))', ([(i, ENTRIES[i]) for i in ids if i in ENTRIES],)))
    elif name == 'AboutToShow':
        if HOW == 'show':
            os._exit(0)
        answer.return_value(GLib.Variant('(b)', (False,)))
    elif name == 'Event':
        if args[1] == 'clicked' and HOW == 'event':
            os._exit(0)
        if args[1] == 'clicked' and HOW == 'silent':
            GLib.timeout_add(3000, os._exit, 0)
            return
        answer.return_value(None)
        if args[1] == 'clicked':
            GLib.timeout_add(1, os._exit, 0)
    else:
        answer.return_value(GLib.Variant('(v)', (s(''),)))


bus = Gio.bus_get_sync(Gio.BusType.SESSION)
node = Gio.DBusNodeInfo.new_for_xml(XML)
for path, interface in (('/item', node.interfaces[0]), ('/menu', node.interfaces[1])):
    bus.register_object(path, interface, call, lambda _c, _s, _p, _i, name: ITEM.get(name), None)
bus.call_sync('org.kde.StatusNotifierWatcher', '/StatusNotifierWatcher', 'org.kde.StatusNotifierWatcher',
              'RegisterStatusNotifierItem', GLib.Variant('(s)', ('/item',)), None, 0, -1)
GLib.MainLoop().run()
