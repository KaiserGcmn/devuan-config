"""The Bluetooth page of quick settings."""

from .bluetooth import BT_ICONS
from .ui import icon_or


class BluetoothPage:
    """Part of Panel (panel.py)."""

    def toggle_bt(self):
        self.bt.set_power(not self.bt.powered)

    def bt_signature(self):
        """What the Bluetooth page shows. Signal strength updates during a search change
        nothing here, so they do not rebuild the list (a rebuild under the pointer would
        swallow a click)."""
        b = self.bt
        return repr((b.available, b.powered, self.bt_adding, b.discover_error, b.devices(),
                     [(n['path'], n['name'], n['kind']) for n in b.nearby()] if self.bt_adding else None,
                     sorted(self.bt_busy.items()), sorted(self.bt_error.items()), self.bt_open,
                     [b.own(name) for name in ('Alias', 'Discoverable')]))

    def rebuild_bt(self):
        box = self.bt_box
        self.clear(box)
        on = self.bt.powered
        self.set_switch(self.bt_switch, on)
        self.bt_switch.set_sensitive(self.bt.available)
        if self.bt_adding and not (self.bt.available and on):
            self.bt_adding = False
            self.bt.discover(False)
        if not self.bt.available:
            self.note(box, 'No Bluetooth adapter.')
        elif not on:
            self.note(box, 'Bluetooth is off.')
        else:
            devs = self.bt.devices()
            if not devs and not self.bt_adding:
                self.note(box, 'No paired devices yet.')
            for d in devs:
                path = d['path']
                if path in self.bt_busy:
                    status = self.bt_busy[path]
                elif d['connected']:
                    status = 'Connected' + (', battery %d %%' % d['battery'] if d['battery'] is not None else '')
                else:
                    status = 'Paired'
                icon = icon_or(BT_ICONS.get(d['icon'], 'bluetooth-active-symbolic'), 'bluetooth-active-symbolic')
                opened = self.bt_open == path
                outer = self.row(box, icon, d['name'], status, opened, lambda p=path: self.open_bt(p),
                                 bold=d['connected'])
                if opened and path not in self.bt_busy:
                    if self.BIG:
                        self.bt_more(outer, d)
                        if self.renaming == path:
                            continue
                    self.actions(outer, [('Disconnect' if d['connected'] else 'Connect', not d['connected'],
                                          lambda d=d: self.bt_connect(d)),
                                         ('Remove', False, lambda d=d: self.bt_remove(d)),
                                         *([('Rename', False, lambda p=path: self.rename(p))] if self.BIG else [])],
                                 error=self.bt_error.get(path))
            self.row(box, 'list-add-symbolic', 'Stop searching' if self.bt_adding else 'Add a device',
                     None if self.bt_adding or self.BIG else 'Headphones, speakers, mice, keyboards…', False,
                     self.toggle_adding, about='Put the headphones, the mouse or what it is in pairing mode first, usually by holding its button. Then click '
                                               'here' if self.BIG and not self.bt_adding else None)
            if self.bt_adding:
                found = self.bt.nearby()
                if self.bt.discover_error:
                    self.note(box, 'Could not search for devices: %s' % self.bt.discover_error)
                elif not found:
                    self.note(box, 'Looking for devices… Put the device in pairing mode.')
                else:
                    self.note(box, 'Select a device to pair with it.')
                for n in found[:20]:
                    path = n['path']
                    status = self.bt_busy.get(path) or self.bt_error.get(path) or n['kind']
                    icon = icon_or(BT_ICONS.get(n['icon'], 'bluetooth-active-symbolic'), 'bluetooth-active-symbolic')
                    self.row(box, icon, n['name'], status, False, lambda n=n: self.bt_pair(n))
            if self.BIG:
                self.bt_own(box)
        self.bt_sig = self.bt_signature()
        box.show_all()
        self.fit()

    def open_bt(self, path):
        self.bt_open = None if self.bt_open == path else path
        self.bt_error.pop(path, None)
        self.rebuild_bt()

    def toggle_adding(self):
        self.bt_adding = not self.bt_adding
        self.bt.discover(self.bt_adding)
        self.rebuild_bt()

    def bt_pairing(self):
        return 'Pairing…' in self.bt_busy.values()

    def bt_pair(self, n):
        path = n['path']
        if path in self.bt_busy:
            return
        self.bt_busy[path] = 'Pairing…'
        self.bt_error.pop(path, None)

        def done(err):
            self.bt_busy.pop(path, None)
            if err in (None, 'connect'):
                self.bt_adding = False
                self.bt.discover(False)
                if err:
                    self.bt_error[path] = 'Paired, but it did not connect.'
                    self.bt_open = path
            else:
                self.bt_error[path] = 'Could not pair: %s' % err
            self.bt.queue()
            self.rebuild_bt()
        self.bt.pair(path, done)
        self.rebuild_bt()

    def bt_remove(self, d):
        path = d['path']
        self.bt_busy[path] = 'Removing…'
        self.bt_error.pop(path, None)

        def done(err):
            self.bt_busy.pop(path, None)
            if err:
                self.bt_error[path] = 'Could not remove: %s' % err
            else:
                self.bt_open = None
            self.bt.queue()
            self.rebuild_bt()
        self.bt.remove(path, done)
        self.rebuild_bt()

    def bt_connect(self, d):
        path, on = d['path'], not d['connected']
        self.bt_busy[path] = 'Connecting…' if on else 'Disconnecting…'
        self.bt_error.pop(path, None)

        def done(err):
            self.bt_busy.pop(path, None)
            if err:
                self.bt_error[path] = 'Could not connect.' if on else 'Could not disconnect.'
            else:
                self.bt_open = None
            self.bt.queue()
            self.rebuild_bt()
        self.bt.connect(path, on, done)
        self.rebuild_bt()
