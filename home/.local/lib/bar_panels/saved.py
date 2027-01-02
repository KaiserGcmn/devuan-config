"""What a saved network can be told besides its address, and networks that no list shows: hidden ones, and those of a
school or a company, which ask for a user name too."""
import sys
import uuid

from gi.repository import GLib, NM

FIRST = 10              # the priority of a network that comes before the others, which have 0
AGAIN = 'band', 'card', 'ipv6'      # these count only for a new connection
REASON = NM.ActiveConnectionStateReason
REFUSED = REASON.NO_SECRETS, REASON.LOGIN_FAILED, REASON.CONNECT_TIMEOUT


def gone(con, res):
    try:
        con.delete_finish(res)
    except GLib.Error as e:             # it was taken away elsewhere
        print('quick-settings: %s' % e.message, file=sys.stderr)


class Saved:
    """Part of Network (network.py)."""

    @staticmethod
    def choices(con):
        about, ip6 = con.get_setting_connection(), con.get_setting_ip6_config()
        card = con.get_setting_wireless() or con.get_setting_wired()
        wifi = con.get_setting_wireless()
        mac = card.get_cloned_mac_address() if card else None
        return {'auto': about.get_autoconnect(), 'first': about.get_autoconnect_priority() > 0,
                'limited': about.get_metered() == NM.Metered.YES,
                'ipv6': ip6 is None or ip6.get_method() not in ('disabled', 'ignore'),
                'band': (wifi.get_band() or '') if wifi else '',
                'card': mac if mac in ('stable', 'random') else ''}

    def choose(self, con, key, value, done):
        """Keep it, and connect again if it is about the connection itself and this one is in use."""
        new = NM.SimpleConnection.new_clone(con)        # con stays as it is saved, also if NetworkManager refuses this
        about = new.get_setting_connection()
        if key == 'auto':
            about.set_property(NM.SETTING_CONNECTION_AUTOCONNECT, value)
        elif key == 'first':
            about.set_property(NM.SETTING_CONNECTION_AUTOCONNECT_PRIORITY, FIRST if value else 0)
        elif key == 'limited':
            about.set_property(NM.SETTING_CONNECTION_METERED, NM.Metered.YES if value else NM.Metered.UNKNOWN)
        elif key == 'ipv6':
            ip6 = new.get_setting_ip6_config()
            if ip6 is None:
                ip6 = NM.SettingIP6Config.new()
                new.add_setting(ip6)
            if not value:               # addresses and name servers for it would not be allowed any more
                ip6.set_property(NM.SETTING_IP_CONFIG_GATEWAY, None)
                ip6.clear_addresses()
                ip6.clear_routes()
                ip6.clear_dns()
                ip6.set_property(NM.SETTING_IP_CONFIG_IGNORE_AUTO_DNS, False)
            ip6.set_property(NM.SETTING_IP_CONFIG_METHOD, 'auto' if value else 'disabled')
        elif key == 'band':
            new.get_setting_wireless().set_property(NM.SETTING_WIRELESS_BAND, value or None)
        elif key == 'card':
            card = new.get_setting_wireless() or new.get_setting_wired()
            card.set_property(NM.SETTING_WIRELESS_CLONED_MAC_ADDRESS, value or None)
        self.commit(con, new, done, key in AGAIN)

    def in_use(self, con):
        return next((a for a in self.client.get_active_connections() if a.get_uuid() == con.get_uuid()), None)

    def commit(self, con, new, done, again=False):
        """Save the profile as it is in new; again: connect anew if it is in use."""
        def saved(c, res):
            try:
                c.update2_finish(res)
            except GLib.Error as e:
                done(e.message)
                return
            c.replace_settings_from_connection(new)     # libnm asks for them only now, and the page is made before the answer
            used = self.in_use(c) if again else None
            if used is None or not used.get_devices():
                done(None)
            else:
                self.client.activate_connection_async(c, used.get_devices()[0], None, None, connected)

        def connected(client, res):
            try:
                client.activate_connection_finish(res)
                done(None)
            except GLib.Error as e:
                done(e.message)
        con.update2(new.to_dbus(NM.ConnectionSerializationFlags.ALL), NM.SettingsUpdate2Flags.TO_DISK, None, None, saved)

    def switch(self, con, dev, done):
        """Connect it through dev, or end it if that is None."""
        def finished(client, res):
            try:
                client.activate_connection_finish(res) if dev else client.deactivate_connection_finish(res)
                done(None)
            except GLib.Error as e:
                done(e.message)
        used = self.in_use(con)
        if dev is not None:
            self.client.activate_connection_async(con, dev, None, None, finished)
        elif used is not None:
            self.client.deactivate_connection_async(used, None, finished)
        else:
            done(None)

    # ---------------------------------------------------------------- the password
    @staticmethod
    def has_password(con):
        s = con.get_setting_wireless_security()
        return s is not None and s.get_key_mgmt() in ('wpa-psk', 'sae', 'wpa-eap')

    @staticmethod
    def password(con, done):
        """done(text), or done(None) if it is not saved here."""
        school = con.get_setting_wireless_security().get_key_mgmt() == 'wpa-eap'
        name, key = ('802-1x', 'password') if school else ('802-11-wireless-security', 'psk')

        def got(c, res):
            try:
                done(c.get_secrets_finish(res).unpack().get(name, {}).get(key))
            except GLib.Error:
                done(None)
        con.get_secrets_async(name, None, got)

    @staticmethod
    def phone_code(con, password):
        """What the camera of a phone understands; None for a network that also asks for a name."""
        s, wifi = con.get_setting_wireless_security(), con.get_setting_wireless()
        if s.get_key_mgmt() == 'wpa-eap':
            return None
        plain = lambda text: ''.join('\\' + c if c in '\\;,:"' else c for c in text)
        return 'WIFI:T:WPA;S:%s;P:%s;%s;' % (plain(NM.utils_ssid_to_utf8(wifi.get_ssid().get_data())), plain(password),
                                             'H:true;' if wifi.get_hidden() else '')

    # ---------------------------------------------------------------- one that is not in the list
    @staticmethod
    def wrong(form):
        """What is missing in the form of a new network, in words."""
        if not form['name'].strip() or len(form['name'].encode()) > 32:
            return 'The name of the network has 1 to 32 letters.'
        if form['kind'] == 'password' and not 8 <= len(form['password']) <= 64:
            return 'The password needs at least 8 characters.'
        if form['kind'] == 'school' and not (form['user'].strip() and form['password']):
            return 'It needs the user name and the password that you have there.'
        return None

    def profile(self, dev, form):
        """The form as a profile for this adapter."""
        name, con = form['name'].strip(), NM.SimpleConnection.new()
        about, wifi, ip4 = NM.SettingConnection.new(), NM.SettingWireless.new(), NM.SettingIP4Config.new()
        for key, value in ((NM.SETTING_CONNECTION_ID, name), (NM.SETTING_CONNECTION_UUID, str(uuid.uuid4())),
                           (NM.SETTING_CONNECTION_TYPE, '802-11-wireless'), (NM.SETTING_CONNECTION_INTERFACE_NAME, dev.get_iface())):
            about.set_property(key, value)
        wifi.set_property(NM.SETTING_WIRELESS_SSID, GLib.Bytes.new(name.encode()))
        wifi.set_property(NM.SETTING_WIRELESS_HIDDEN, name not in [n['ssid'] for n in self.networks(dev)])
        ip4.set_property(NM.SETTING_IP_CONFIG_METHOD, 'auto')
        ip4.set_property(NM.SETTING_IP_CONFIG_MAY_FAIL, False)      # see add() in connect()
        for setting in (about, wifi, ip4):
            con.add_setting(setting)
        if form['kind'] == 'open':
            return con
        safe = NM.SettingWirelessSecurity.new()
        safe.set_property(NM.SETTING_WIRELESS_SECURITY_KEY_MGMT, 'wpa-eap' if form['kind'] == 'school' else 'wpa-psk')
        con.add_setting(safe)
        if form['kind'] == 'password':
            safe.set_property(NM.SETTING_WIRELESS_SECURITY_PSK, form['password'])
            return con
        who, server = NM.Setting8021x.new(), form['server'].strip()
        who.add_eap_method(form['way'])
        who.set_property(NM.SETTING_802_1X_PHASE2_AUTH, {'peap': 'mschapv2', 'ttls': 'pap'}[form['way']])
        who.set_property(NM.SETTING_802_1X_IDENTITY, form['user'].strip())
        who.set_property(NM.SETTING_802_1X_PASSWORD, form['password'])
        if form['outer'].strip():
            who.set_property(NM.SETTING_802_1X_ANONYMOUS_IDENTITY, form['outer'].strip())
        if server:                      # only a computer with a certificate for this name gets the password
            who.set_property(NM.SETTING_802_1X_DOMAIN_SUFFIX_MATCH, server)
            who.set_property(NM.SETTING_802_1X_SYSTEM_CA_CERTS, True)
        con.add_setting(who)
        return con

    def add(self, dev, form, done):
        """done(None) when it is connected, or done(message). One that did not connect stays saved, for a network that is
        not in reach now; the next try with the same form takes its place."""
        failed = form.pop('failed', None)
        if failed is not None:
            failed.delete_async(None, gone)

        def added(client, res):
            try:
                used = client.add_and_activate_connection_finish(res)
            except GLib.Error as e:
                done(e.message)
                return
            used.connect('state-changed', changed)
            changed(used, used.get_state(), used.get_state_reason())

        def changed(used, state, reason):
            if state == NM.ActiveConnectionState.ACTIVATED:
                end(None)
            elif state == NM.ActiveConnectionState.DEACTIVATED:
                form['failed'] = used.get_connection()
                end('It is saved, but %s' % ('the password was not accepted.' if reason in REFUSED else
                                             'it did not connect. Is the name right, and is it in reach?'))

        def end(words):
            nonlocal told
            if not told:
                told = True
                done(words)
        told = False
        self.client.add_and_activate_connection_async(self.profile(dev, form), dev, None, None, added)
