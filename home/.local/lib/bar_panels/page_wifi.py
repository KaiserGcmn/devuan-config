"""The Wi-Fi page of quick settings."""

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('NM', '1.0')
from gi.repository import Gtk, NM  # noqa: E402

from .common import esc, spawn  # noqa: E402
from .network import signal_icon  # noqa: E402
from .page_address import AddressPage  # noqa: E402
from .ui import margins, styled, text_label  # noqa: E402


class WifiPage(AddressPage):
    """Part of Panel (panel.py)."""

    def toggle_wifi(self):
        self.net.set_wifi(not self.net.wifi_enabled())

    def rebuild_wifi(self):
        if self.typing():
            return
        box = self.wifi_box
        self.clear(box)
        on = self.net.wifi_enabled()
        devs = self.net.wifi_devices()
        self.set_switch(self.wifi_switch, on)
        self.wifi_switch.set_sensitive(bool(devs))
        dev = self.net.device(self.wifi_dev)
        if dev is None:                    # first time, or the chosen adapter was unplugged
            dev = self.net.default_device()
            self.wifi_dev = dev.get_iface() if dev is not None else None
        focus = None
        if not devs:
            self.note(box, 'No Wi-Fi adapter.')
        elif not on:
            self.note(box, 'Wi-Fi is off.')
        else:
            if len(devs) > 1:
                self.adapter_picker(box, devs, dev)
            nets = self.net.networks(dev)
            if not nets:
                self.note(box, 'This adapter is not available.' if dev.get_state() <= NM.DeviceState.UNAVAILABLE
                          else 'Looking for networks…')
            for n in nets[:30]:
                ssid = n['ssid']
                key = (self.wifi_dev, ssid)
                busy = self.wifi_busy.get(key)
                if busy or n['state'] == 'connecting':
                    status = busy or 'Connecting…'
                elif n['state'] == 'connected':
                    status = 'Connected, secured' if n['secure'] else 'Connected'
                else:
                    status = ('Secured' if n['secure'] else 'Open') + (', saved' if n['known'] else '')
                opened = self.wifi_open == ssid
                outer = self.row(box, signal_icon(n['strength']), ssid, status, opened,
                                 lambda s=ssid: self.open_wifi(s), bold=n['state'] == 'connected')
                if not opened:
                    continue
                if n['state'] == 'connected':
                    self.actions(outer, [('Disconnect', False, lambda n=n: self.wifi_disconnect(n))],
                                 error=self.wifi_error.get(key))
                elif (n['eap'] or n['wep']) and not n['saved']:
                    self.actions(outer, [('Wi-Fi settings', False,
                                          lambda: (spawn(['nm-connection-editor']), self.step_aside()))],
                                 error='This network needs setting up in Wi-Fi settings.')
                else:
                    entry = None
                    if n['secure'] and (not n['known'] or key in self.wifi_need_pw):
                        entry = Gtk.Entry()
                        entry.set_visibility(False)
                        entry.set_placeholder_text('Password')
                        entry.connect('activate', lambda e, n=n: self.wifi_connect(n, e))
                        focus = entry
                    self.actions(outer, [('Connect', True, lambda n=n, e=entry: self.wifi_connect(n, e))],
                                 entry, self.wifi_error.get(key))
            if self.BIG:
                self.wifi_more(box, dev)
        if self.BIG:
            self.cable(box)
        box.show_all()
        if focus is not None:
            focus.grab_focus()
        self.fit()

    # ---------------------------------------------------------------- only in the settings window
    def wifi_more(self, box, dev):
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
            iface, opened = about.get_interface_name(), self.opened == key
            words = [adapters.get(iface, iface)] if iface else []
            words.append('connects by itself' if about.get_autoconnect() else 'only when you choose it')
            if any(self.net.addresses(con)[name] for name in ('own', 'dns')):
                words.append(self.net.address_words(con))
            outer = self.row(box, 'network-wireless-symbolic', con.get_id(), ', '.join(words), opened, lambda k=key: self.open_saved(k))
            if opened and self.form and self.form['key'] == key:
                self.address_form(outer, con, key)
            elif opened:
                auto = not about.get_autoconnect()
                self.actions(outer, [
                    self.asked(key, 'Forget', 'Forget it and its password', lambda c=con, k=key: self.net.forget(c, self.saved_done(k)),
                               self.rebuild_wifi),
                    ('Connect by itself' if auto else 'Only when I choose it', False,
                     lambda c=con, k=key, a=auto: self.net.set_auto(c, a, self.saved_done(k))),
                    self.address_button(con, key)], error=self.wifi_error.get(key))

    def open_saved(self, key):
        self.opened, self.sure, self.form = None if self.opened == key else key, None, None
        self.wifi_error.pop(key, None)
        self.rebuild_wifi()

    def saved_done(self, key):
        def done(error):
            self.wifi_error.pop(key, None)
            if error:
                self.wifi_error[key] = 'Not changed: %s' % error
            if self.shows('wifi'):
                self.rebuild_wifi()
        return done

    def adapter_picker(self, box, devs, current):
        """One button per Wi-Fi adapter. The list below shows what the chosen adapter
        sees, and Connect and Disconnect use it."""
        line = Gtk.Box(spacing=6, homogeneous=True)
        for dev in devs:
            ac, state = dev.get_active_connection(), dev.get_state()
            ap = dev.get_active_access_point()
            if ac is not None and state == NM.DeviceState.ACTIVATED:
                raw = ap.get_ssid() if ap is not None else None
                sub = NM.utils_ssid_to_utf8(raw.get_data()) if raw is not None else ac.get_id()
            elif ac is not None:
                sub = 'Connecting…'
            elif state <= NM.DeviceState.UNAVAILABLE:
                sub = 'Not available'
            else:
                sub = 'Not connected'
            b = styled(Gtk.Button(), 'qs-adapter')
            if dev.get_iface() == current.get_iface():
                styled(b, 'on')
            b.set_tooltip_text(dev.get_iface())
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            col.pack_start(text_label("<span foreground='#dcdfe3'>%s</span>" % esc(self.net.adapter_name(dev))),
                           False, False, 0)
            col.pack_start(text_label("<span foreground='#8a959d' size='small'>%s</span>" % esc(sub)),
                           False, False, 0)
            b.add(margins(col, 5, 9, 5, 9))
            b.connect('clicked', lambda *_a, i=dev.get_iface(): self.pick_adapter(i))
            line.pack_start(b, True, True, 0)
        box.pack_start(margins(line, 0, 0, 6, 0), False, False, 0)

    def pick_adapter(self, iface):
        if iface == self.wifi_dev:
            return
        self.wifi_dev, self.wifi_open = iface, None
        dev = self.net.device(iface)
        if dev is not None:
            dev.request_scan_async(None, self.net._scanned)
        self.rebuild_wifi()

    def open_wifi(self, ssid):
        self.wifi_open = None if self.wifi_open == ssid else ssid
        self.wifi_error.pop((self.wifi_dev, ssid), None)
        self.rebuild_wifi()

    def wifi_connect(self, n, entry):
        key = (n['dev'].get_iface(), n['ssid'])
        password = entry.get_text() if entry is not None else None
        if entry is not None and len(password) < 8:
            self.wifi_error[key] = 'The password needs at least 8 characters.'
            entry.set_text('')
            self.rebuild_wifi()
            return
        if entry is not None:
            entry.set_text('')     # not typing any more: rebuilds may run
        self.wifi_error.pop(key, None)
        self.wifi_busy[key] = 'Connecting…'

        def done(err):
            self.wifi_busy.pop(key, None)
            if err == 'password':
                self.wifi_need_pw.add(key)
                self.wifi_error[key] = 'Type the password to save this network for this adapter.'
            elif err:
                self.wifi_error[key] = 'Could not connect.'
            else:
                self.wifi_need_pw.discard(key)
                self.wifi_open = None
            self.rebuild_wifi()
        self.net.connect(n, password, done)
        self.rebuild_wifi()

    def wifi_disconnect(self, n):
        key = (n['dev'].get_iface(), n['ssid'])
        self.wifi_busy[key] = 'Disconnecting…'

        def done(err):
            self.wifi_busy.pop(key, None)
            if err:
                self.wifi_error[key] = 'Could not disconnect.'
            else:
                self.wifi_open = None
            self.rebuild_wifi()
        self.net.disconnect(n, done)
        self.rebuild_wifi()
