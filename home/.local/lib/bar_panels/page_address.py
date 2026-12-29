"""Addresses on the Wi-Fi page of the settings window: an own address and own name servers for a saved
network, and the connection through a cable."""
from gi.repository import Gtk, NM

from .network import AddressError
from .ui import set_class, styled


class AddressPage:
    """Part of WifiPage (page_wifi.py)."""
    form = None                     # what is typed: {'key', 'own', 'address', 'router', 'dns'}

    def address_button(self, con, key):
        return ('Address and name servers', False, lambda: self.open_form(con, key))

    def open_form(self, con, key):
        self.form = dict(self.net.addresses(con), key=key)
        self.wifi_error.pop(key, None)
        self.leave_entry()
        self.rebuild_wifi()

    def close_form(self):
        self.form = None
        self.leave_entry()
        self.rebuild_wifi()

    def leave_entry(self):
        """typing() holds the page as it is; what was typed is in the form."""
        self.set_focus(None)

    def address_form(self, outer, con, key):
        form, line = self.form, Gtk.Box(spacing=8)
        for own, label in ((False, 'Automatic address'), (True, 'Own address')):
            b = styled(Gtk.Button(label=label), 'qs-btn')
            set_class(b, 'primary', form['own'] == own)
            b.connect('clicked', lambda *_a, o=own: (form.update(own=o), self.leave_entry(), self.rebuild_wifi()))
            line.pack_start(b, False, False, 0)
        outer.pack_start(line, False, False, 0)
        entries = [('dns', 'Name servers, such as 1.1.1.1 (empty: automatic)')]
        if form['own']:
            entries[:0] = [('address', 'Address, such as 192.168.1.50'), ('router', 'Router, such as 192.168.1.1')]
        for name, hint in entries:
            entry = Gtk.Entry()
            entry.set_placeholder_text(hint)
            entry.set_text(form[name])
            entry.connect('changed', lambda e, n=name: form.update({n: e.get_text()}))
            entry.connect('activate', lambda *_: self.save_form(con, key))
            outer.pack_start(entry, False, False, 0)
        self.actions(outer, [('Save', True, lambda: self.save_form(con, key)), ('Cancel', False, self.close_form)],
                     error=self.wifi_error.get(key))

    def save_form(self, con, key):
        try:
            wish = self.net.read_addresses(self.form)
        except AddressError as e:
            self.wifi_error[key] = str(e)
            self.leave_entry()
            self.rebuild_wifi()
            return
        self.net.set_addresses(con, wish, self.saved_done(key))
        self.close_form()

    # ---------------------------------------------------------------- the cable
    def cable(self, box):
        ports = self.net.wired_devices()
        if not ports:
            return
        box.pack_start(self.part('Cable'), False, False, 0)
        for dev in ports:
            if dev.get_state() == NM.DeviceState.ACTIVATED:
                for name, value in self.net.details(dev):
                    self.fact(box, name, value)
            else:
                self.note(box, 'No cable is connected.' if dev.get_state() <= NM.DeviceState.UNAVAILABLE else
                          'Connecting…' if dev.get_active_connection() is not None else 'Not connected.')
        for con in self.net.saved_networks(wired=True):
            key = 'saved ' + con.get_uuid()
            opened = self.opened == key
            outer = self.row(box, 'network-wired-symbolic', con.get_id(), self.net.address_words(con), opened,
                             lambda k=key: self.open_saved(k))
            if opened and self.form and self.form['key'] == key:
                self.address_form(outer, con, key)
            elif opened:
                self.actions(outer, [self.address_button(con, key)], error=self.wifi_error.get(key))
