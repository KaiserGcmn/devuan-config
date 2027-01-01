"""The saved networks on the Wi-Fi page of the settings window, what each of them can be told, networks that the list
does not show, and VPN."""
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('NM', '1.0')
from gi.repository import GLib, Gtk, NM  # noqa: E402

from . import qr  # noqa: E402
from .page_address import AddressPage  # noqa: E402
from .ui import margins  # noqa: E402

BANDS = [('', 'Any'), ('bg', '2.4 GHz'), ('a', '5 GHz')]
CARDS = [('', 'Its own'), ('stable', 'Made up'), ('random', 'New each time')]
KINDS = [('password', 'Password'), ('school', 'Name and password'), ('open', 'Nothing')]
WAYS = [('peap', 'PEAP'), ('ttls', 'TTLS')]
NEW = {'key': 'new', 'name': '', 'kind': 'password', 'password': '', 'user': '', 'way': 'peap', 'server': '', 'outer': ''}


class SavedPage(AddressPage):
    """Part of Settings (settings.py)."""
    shown = None                    # (key, password) of the saved network that shows it

    def wifi_more(self, box, dev):
        self.new_network(box, dev)
        if dev.get_state() == NM.DeviceState.ACTIVATED:
            box.pack_start(self.part('Connection'), False, False, 0)
            for name, value in self.net.details(dev):
                self.fact(box, name, value)
        saved = self.net.saved_networks()
        if not saved:
            return
        box.pack_start(self.part('Saved networks'), False, False, 0)
        adapters = {d.get_iface(): self.net.adapter_name(d) for d in self.net.wifi_devices()}
        for con in saved:
            about, key = con.get_setting_connection(), 'saved ' + con.get_uuid()
            iface = about.get_interface_name()
            words = [adapters.get(iface, iface)] if iface else []
            words.append('connects by itself' if about.get_autoconnect() else 'only when you choose it')
            if any(self.net.addresses(con)[name] for name in ('own', 'dns')):
                words.append(self.net.address_words(con))
            self.saved_row(box, 'network-wireless-symbolic', con, key, ', '.join(words))

    def saved_row(self, box, icon, con, key, status, more=()):
        """One profile, for Wi-Fi or a cable, and when it is open all that it can be told."""
        opened = self.opened == key
        outer = self.row(box, icon, con.get_id(), status, opened, lambda: self.open_saved(key))
        if opened and self.form and self.form['key'] == key:
            self.address_form(outer, con, key)
        elif opened:
            self.saved_choices(outer, con, key)
            buttons = list(more)
            if con.get_setting_wireless() is not None:
                buttons.append(self.asked(key, 'Forget', 'Forget it and its password', lambda: self.net.forget(con, self.saved_done(key)),
                                          self.rebuild_wifi))
            buttons.append(self.address_button(con, key))
            if self.net.has_password(con) and self.shown is None:
                buttons.append(('Show the password', False, lambda: self.show_password(con, key)))
            self.actions(outer, buttons, error=self.wifi_error.get(key))

    def saved_choices(self, outer, con, key):
        now, wifi = self.net.choices(con), con.get_setting_wireless() is not None
        change = lambda what: lambda value: self.net.choose(con, what, value, self.saved_done(key))
        self.setting_switch(outer, 'network-transmit-receive-symbolic', 'Connect by itself', 'As soon as it is there. Off: only when you choose it', now['auto'], change('auto'))
        if wifi:
            self.setting_switch(outer, 'go-top-symbolic', 'Before the others', 'If several saved networks are in reach, this one is taken', now['first'],
                                change('first'))
        self.setting_switch(outer, 'network-cellular-signal-excellent-symbolic', 'Costs money',
                            'For a phone or another connection with limited data. Automatic updates of the system wait for another network', now['limited'], change('limited'))
        self.setting_switch(outer, 'network-workgroup-symbolic', 'IPv6', 'The newer kind of internet address. Leave it on; off only helps if some pages do not open in this network', now['ipv6'],
                            change('ipv6'))
        if wifi:
            self.setting_chips(outer, 'network-wireless-signal-excellent-symbolic', 'Band', '5 GHz is faster, 2.4 GHz reaches further and through walls', BANDS, now['band'], change('band'))
        self.setting_chips(outer, 'network-wired-symbolic', 'Adapter address',
                           'The number by which a network knows this computer again. Made up hides the real one, new each time makes you a stranger', CARDS, now['card'], change('card'))
        if self.shown and self.shown[0] == key:
            self.fact(outer, 'Password', self.shown[1] or 'It is not saved on this computer')
            words = self.shown[1] and self.net.phone_code(con, self.shown[1])
            code = qr.widget(words) if words else None
            if code:
                outer.pack_start(margins(code, 2, 12, 2, 12), False, False, 0)
                self.note(outer, 'A phone joins this network when its camera sees the code.')

    def show_password(self, con, key):
        def got(password):
            if self.shows('wifi') and self.opened == key:
                self.shown = key, password
                self.rebuild_wifi()
        self.net.password(con, got)

    def open_saved(self, key):
        self.opened, self.sure, self.form, self.shown = None if self.opened == key else key, None, None, None
        self.wifi_error.pop(key, None)
        self.leave_entry()
        self.rebuild_wifi()

    def saved_done(self, key):
        def done(error):
            self.wifi_error.pop(key, None)
            if error:
                self.wifi_error[key] = 'Not changed: %s' % error
            if self.shows('wifi'):
                self.rebuild_wifi()
        return done

    # ---------------------------------------------------------------- a network that the list does not show
    def new_network(self, box, dev):
        form = self.form if self.form and self.form['key'] == 'new' else None
        outer = self.row(box, 'list-add-symbolic', 'Another network', 'One that hides its name, or that of a school or a company, which asks for a user name', bool(form),
                         lambda: self.close_form() if form else self.open_new())
        if not form:
            return
        self.form_entry(outer, 'name', 'Name of the network')
        self.form_chips(outer, 'kind', 'It asks for', KINDS)
        if form['kind'] == 'school':
            self.form_entry(outer, 'user', 'User name, often like an e-mail address')
        if form['kind'] != 'open':
            self.form_entry(outer, 'password', 'Password', hidden=True)
        if form['kind'] == 'school':
            self.form_entry(outer, 'server', 'Name of its server, such as radius.school.edu')
            self.form_entry(outer, 'outer', 'Name that others may see (empty: the user name)')
            self.form_chips(outer, 'way', 'The way it asks', WAYS)
            self.note(outer, 'School or company tell the name of the server. Without it anybody could pretend to be this network and '
                             'get your password.')
        busy = self.wifi_busy.get('new')
        if busy:
            self.note(outer, busy)
        else:
            self.actions(outer, [('Connect', True, lambda: self.add_network(dev)), ('Cancel', False, self.close_form)],
                         error=self.wifi_error.get('new'))

    def open_new(self, **known):
        self.opened = self.sure = self.wifi_open = None
        self.form = dict(NEW, **known)
        self.wifi_error.pop('new', None)
        self.leave_entry()
        self.rebuild_wifi()

    def form_entry(self, outer, name, hint, hidden=False):
        entry = Gtk.Entry()
        entry.set_visibility(not hidden)
        entry.set_placeholder_text(hint)
        entry.set_text(self.form[name])
        entry.connect('changed', lambda e: self.form and self.form.update({name: e.get_text()}))
        outer.pack_start(entry, False, False, 0)
        return entry

    def form_chips(self, outer, name, title, options):
        def choose(value):
            self.form[name] = value
            self.leave_entry()
            self.rebuild_wifi()
        self.setting_chips(outer, 'dialog-question-symbolic' if name == 'kind' else 'system-run-symbolic', title,
                           'What you have to give to join it' if name == 'kind' else 'Nearly always PEAP; else they tell you', options,
                           self.form[name], choose)

    def add_network(self, dev):
        form, wrong = self.form, self.net.wrong(self.form)
        self.leave_entry()
        if wrong:
            self.wifi_error['new'] = wrong
            self.rebuild_wifi()
            return
        self.wifi_error.pop('new', None)
        self.wifi_busy['new'] = 'Connecting…'

        def done(error):
            self.wifi_busy.pop('new', None)
            if error:
                self.wifi_error['new'] = error
            elif self.form is form:
                self.form = None
            if self.shows('wifi'):
                self.rebuild_wifi()
        self.net.add(dev, form, done)
        self.rebuild_wifi()

    # ---------------------------------------------------------------- VPN
    def vpn(self, box):
        if self.net.client is None:
            return
        box.pack_start(self.part('VPN'), False, False, 0)
        for con in self.net.vpns():
            key, used = 'vpn ' + con.get_uuid(), self.net.in_use(con)
            on = used is not None and used.get_state() == NM.ActiveConnectionState.ACTIVATED
            status = self.wifi_busy.get(key) or ('Connected' if on else 'Connecting…' if used is not None else 'Off')
            opened = self.opened == key
            outer = self.row(box, 'network-vpn-symbolic', con.get_id(), status, opened, lambda k=key: self.open_saved(k), bold=on)
            if opened:
                auto = con.get_setting_connection().get_autoconnect()
                self.setting_switch(outer, 'network-transmit-receive-symbolic', 'Connect by itself', 'It starts as soon as there is a network. Off: only when you connect it here', auto,
                                    lambda v, c=con, k=key: self.net.choose(c, 'auto', v, self.saved_done(k)))
                self.actions(outer, [('Disconnect' if used is not None else 'Connect', used is None,
                                      lambda c=con, k=key, o=used is None: self.switch_vpn(c, k, o)),
                                     self.asked(key, 'Forget', 'Forget it and its key', lambda c=con, k=key: self.net.forget(c, self.saved_done(k)),
                                                self.rebuild_wifi)], error=self.wifi_error.get(key))
        self.row(box, 'list-add-symbolic', 'Add a VPN from a file', 'It leads your traffic through another place, such as your school or a server. Choose the .conf '
                 'of WireGuard that you got from there', False, self.choose_vpn)
        if self.wifi_error.get('vpn'):
            self.note(box, self.wifi_error['vpn'])

    def switch_vpn(self, con, key, on):
        self.wifi_busy[key] = 'Connecting…' if on else 'Disconnecting…'

        def done(error):
            self.wifi_busy.pop(key, None)
            self.saved_done(key)(error)
        self.net.vpn_switch(con, on, done)
        self.rebuild_wifi()

    def choose_vpn(self):
        self.choose_file('File of the VPN', 'Add', GLib.UserDirectory.DIRECTORY_DOWNLOAD, self.add_vpn)

    def add_vpn(self, path):
        def done(con, error):
            self.wifi_error.pop('vpn', None)
            if error:
                self.wifi_error['vpn'] = error
            else:
                self.opened = 'vpn ' + con.get_uuid()
            if self.shows('wifi'):
                self.rebuild_wifi()
        self.net.vpn_add(path, done)
