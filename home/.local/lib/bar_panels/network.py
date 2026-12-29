"""Wi-Fi and wired connections: NetworkManager through libnm."""
import ipaddress
import os
import socket
import sys

import gi
gi.require_version('NM', '1.0')
from gi.repository import GLib, NM  # noqa: E402

from .common import STATE  # noqa: E402

AP_FLAGS = getattr(NM, '80211ApFlags')
AP_SEC = getattr(NM, '80211ApSecurityFlags')
AIRPLANE = os.path.join(STATE, 'airplane')    # radio states to restore, while airplane mode is on


def signal_icon(strength):
    level = ('excellent' if strength >= 80 else 'good' if strength >= 55 else 'ok' if strength >= 30
             else 'weak' if strength >= 5 else 'none')
    return 'network-wireless-signal-%s-symbolic' % level


class AddressError(ValueError):
    """What was typed is no address; the text says so to the user."""


class Network:
    """NetworkManager through libnm. on_change runs after each change, debounced."""

    def __init__(self, on_change):
        self.on_change = on_change
        self.queued = False
        self.watched = set()
        try:
            self.client = NM.Client.new(None)
        except GLib.Error as e:
            print('quick-settings: NetworkManager: %s' % e.message, file=sys.stderr)
            self.client = None
            return
        for sig in ('notify::primary-connection', 'notify::wireless-enabled', 'notify::activating-connection',
                    'notify::state', 'device-added', 'device-removed', 'active-connection-added',
                    'active-connection-removed', 'connection-added', 'connection-removed'):
            self.client.connect(sig, self.queue)
        self.watch()

    def watch(self):
        for dev in self.wired_devices():
            if NM.Object.get_path(dev) not in self.watched:
                self.watched.add(NM.Object.get_path(dev))
                dev.connect('state-changed', self.queue)
        for dev in self.wifi_devices():
            # NM.Device.get_path() is the udev ID_PATH (often None); the D-Bus path is unique.
            if NM.Object.get_path(dev) not in self.watched:
                self.watched.add(NM.Object.get_path(dev))
                for sig in ('access-point-added', 'access-point-removed', 'notify::active-access-point',
                            'state-changed'):
                    dev.connect(sig, self.queue)

    def queue(self, *_):
        if not self.queued:
            self.queued = True
            GLib.timeout_add(150, self.changed)

    def changed(self):
        self.queued = False
        self.watch()
        self.on_change()
        return False

    def wifi_devices(self):
        if self.client is None:
            return []
        return [d for d in self.client.get_devices() if d.get_device_type() == NM.DeviceType.WIFI]

    def wired_devices(self):
        if self.client is None:
            return []
        return [d for d in self.client.get_devices() if d.get_device_type() == NM.DeviceType.ETHERNET and d.get_managed()]

    def wifi_enabled(self):
        return self.client is not None and self.client.wireless_get_enabled()

    def set_wifi(self, on):
        if self.client is not None:
            self.client.dbus_set_property(NM.DBUS_PATH, NM.DBUS_INTERFACE, 'WirelessEnabled',
                                          GLib.Variant('b', on), -1, None, None)

    def summary(self):
        """(kind, name, strength) of the connection in use: kind is wifi, wired, other,
        connecting or none."""
        if self.client is None:
            return 'none', '', 0
        ac = self.client.get_primary_connection()
        if ac is None or ac.get_connection_type() not in ('802-11-wireless', '802-3-ethernet'):
            ac = next((a for a in self.client.get_active_connections()
                       if a.get_connection_type() in ('802-11-wireless', '802-3-ethernet')
                       and a.get_state() == NM.ActiveConnectionState.ACTIVATED), ac)
        if ac is None:
            act = self.client.get_activating_connection()
            return ('connecting', act.get_id(), 0) if act is not None else ('none', '', 0)
        if ac.get_connection_type() == '802-11-wireless':
            for dev in ac.get_devices() or []:
                ap = dev.get_active_access_point() if isinstance(dev, NM.DeviceWifi) else None
                if ap is not None:      # the name of the network; a profile can be called 'name 1'
                    ssid = ap.get_ssid()
                    name = NM.utils_ssid_to_utf8(ssid.get_data()) if ssid else ac.get_id()
                    return 'wifi', name, ap.get_strength()
            return 'wifi', ac.get_id(), 0
        if ac.get_connection_type() == '802-3-ethernet':
            return 'wired', ac.get_id(), 100
        return 'other', ac.get_id(), 100

    def device(self, iface):
        return next((d for d in self.wifi_devices() if d.get_iface() == iface), None) if iface else None

    def default_device(self):
        """The adapter the Wi-Fi page shows first: the one carrying the main connection,
        else a connected one, else one that can be used."""
        devs = self.wifi_devices()
        ac = self.client.get_primary_connection() if self.client is not None else None
        main = {NM.Object.get_path(d) for d in (ac.get_devices() or [])} if ac is not None else set()
        for test in (lambda d: NM.Object.get_path(d) in main,
                     lambda d: d.get_state() == NM.DeviceState.ACTIVATED,
                     lambda d: d.get_state() > NM.DeviceState.UNAVAILABLE):
            for d in devs:
                if test(d):
                    return d
        return devs[0] if devs else None

    @staticmethod
    def adapter_name(dev):
        """Maker and how the adapter is attached, e.g. 'TP-Link, USB' or 'Intel, built-in'."""
        maker = (dev.get_vendor() or '').replace(' Corporation', '').replace(' Inc.', '').strip()
        maker = maker or dev.get_description() or dev.get_iface()
        return '%s, %s' % (maker, 'USB' if '/usb' in (dev.get_udi() or '') else 'built-in')

    def profiles(self, ssid):
        out = []
        for con in self.client.get_connections() if self.client else []:
            s = con.get_setting_wireless()
            if s is not None and s.get_ssid() is not None \
                    and NM.utils_ssid_to_utf8(s.get_ssid().get_data()) == ssid:
                out.append(con)
        return out

    @staticmethod
    def usable(dev, con):
        try:
            return dev.connection_compatible(con)
        except GLib.Error:          # bound to the other adapter, for one
            return False

    def saved(self, ssid, dev):
        """The saved profile of ssid that dev can use. Each saved profile here is bound to
        one adapter (connection.interface-name)."""
        return next((c for c in self.profiles(ssid) if self.usable(dev, c)), None)

    def networks(self, only=None):
        """Networks that the adapter only (or every adapter) sees, best first."""
        nets = {}
        for dev in [only] if only is not None else self.wifi_devices():
            active = dev.get_active_access_point()
            ac = dev.get_active_connection()
            for ap in dev.get_access_points():
                raw = ap.get_ssid()
                ssid = NM.utils_ssid_to_utf8(raw.get_data()) if raw is not None else ''
                if not ssid:
                    continue
                wpa, rsn = ap.get_wpa_flags(), ap.get_rsn_flags()
                n = nets.setdefault(ssid, {'ssid': ssid, 'strength': -1, 'state': None, 'dev': dev, 'ap': ap,
                                           'secure': False, 'eap': False, 'sae': False, 'wep': False})
                if (wpa | rsn) & AP_SEC.KEY_MGMT_802_1X:
                    n['eap'] = True
                if rsn & AP_SEC.KEY_MGMT_SAE and not rsn & AP_SEC.KEY_MGMT_PSK:
                    n['sae'] = True
                if ap.get_flags() & AP_FLAGS.PRIVACY and not wpa and not rsn:
                    n['wep'] = True
                n['secure'] = n['secure'] or bool(wpa or rsn or ap.get_flags() & AP_FLAGS.PRIVACY)
                here = active is not None and active.get_path() == ap.get_path()
                if here and ac is not None:
                    n['state'] = ('connected' if ac.get_state() == NM.ActiveConnectionState.ACTIVATED
                                  else 'connecting')
                if here or (n['state'] is None and ap.get_strength() > n['strength']):
                    n['strength'], n['dev'], n['ap'] = ap.get_strength(), dev, ap
            if ac is not None and ac.get_state() == NM.ActiveConnectionState.ACTIVATING \
                    and ac.get_id() in nets and nets[ac.get_id()]['state'] is None:
                nets[ac.get_id()]['state'] = 'connecting'
        for n in nets.values():
            n['saved'] = self.saved(n['ssid'], n['dev']) is not None
            n['known'] = n['saved'] or bool(self.profiles(n['ssid']))    # also saved for the other adapter
        return sorted(nets.values(), key=lambda n: (n['state'] is None, -n['strength'], n['ssid'].lower()))

    def scan(self):
        for dev in self.wifi_devices():
            dev.request_scan_async(None, self._scanned)

    @staticmethod
    def _scanned(dev, res):
        try:
            dev.request_scan_finish(res)
        except GLib.Error:
            pass   # scanning too often, or the radio is off: the list stays as it is

    def connect(self, n, password, done):
        """Connects n['dev'] to n. done(None), done(message), or done('password') when a
        password is needed."""
        c, dev = self.client, n['dev']

        def activated(client, res):
            try:
                client.activate_connection_finish(res)
                done(None)
            except GLib.Error as e:
                done(e.message)

        def added(client, res):
            try:
                client.add_and_activate_connection_finish(res)
                done(None)
            except GLib.Error as e:
                done(e.message)

        def add(psk):
            # A new profile, bound to this adapter like the other saved profiles here.
            partial = NM.SimpleConnection.new()
            s_con = NM.SettingConnection.new()
            s_con.set_property(NM.SETTING_CONNECTION_INTERFACE_NAME, dev.get_iface())
            partial.add_setting(s_con)
            # Without this NetworkManager 1.52 stays "connected" without an address when the router names
            # another one at a renewal ("error -99 dispatching events"); so it connects again by itself.
            s_ip4 = NM.SettingIP4Config.new()
            s_ip4.set_property(NM.SETTING_IP_CONFIG_METHOD, 'auto')
            s_ip4.set_property(NM.SETTING_IP_CONFIG_MAY_FAIL, False)
            partial.add_setting(s_ip4)
            if psk:
                sec = NM.SettingWirelessSecurity.new()
                sec.set_property(NM.SETTING_WIRELESS_SECURITY_KEY_MGMT, 'sae' if n['sae'] else 'wpa-psk')
                sec.set_property(NM.SETTING_WIRELESS_SECURITY_PSK, psk)
                partial.add_setting(sec)
            c.add_and_activate_connection_async(partial, dev, n['ap'].get_path(), None, added)

        def got_secrets(con, res):
            try:
                psk = con.get_secrets_finish(res).unpack().get('802-11-wireless-security', {}).get('psk')
            except GLib.Error:
                psk = None
            if psk:
                add(psk)
            else:
                done('password')

        saved = self.saved(n['ssid'], dev)
        if saved is not None and not password:
            c.activate_connection_async(saved, dev, None, None, activated)
        elif password or not n['secure']:
            add(password)
        elif self.profiles(n['ssid']):
            # Saved for the other adapter only: its password makes a profile for this one.
            self.profiles(n['ssid'])[0].get_secrets_async('802-11-wireless-security', None, got_secrets)
        else:
            done('password')

    @staticmethod
    def details(dev):
        """[(name, value)] of the connection of this adapter."""
        wifi = isinstance(dev, NM.DeviceWifi)
        found, ap, ip = [], dev.get_active_access_point() if wifi else None, dev.get_ip4_config()
        if ap is not None:
            mhz = ap.get_frequency()
            found.append(('Signal', '%d %%, %.1f GHz, channel %d' % (ap.get_strength(), mhz / 1000, NM.utils_wifi_freq_to_channel(mhz))))
        speed = dev.get_bitrate() // 1000 if wifi else dev.get_speed()
        if speed:
            found.append(('Speed', '%d Mbit/s' % speed))
        if ip is not None:
            found.append(('Address', ', '.join(a.get_address() for a in ip.get_addresses())))
            found.append(('Router', ip.get_gateway()))
            found.append(('Name servers', ', '.join(ip.get_nameservers())))
        found.append(('Adapter address', dev.get_hw_address()))
        return [(name, value) for name, value in found if value]

    def saved_networks(self, wired=False):
        """The saved profiles for Wi-Fi or for the cable, the one used last first."""
        kind = '802-3-ethernet' if wired else '802-11-wireless'
        found = [c for c in (self.client.get_connections() if self.client else []) if c.get_connection_type() == kind]
        return sorted(found, key=lambda c: -c.get_setting_connection().get_timestamp())

    @staticmethod
    def forget(con, done):
        def finished(c, res):
            try:
                c.delete_finish(res)
                done(None)
            except GLib.Error as e:
                done(e.message)
        con.delete_async(None, finished)

    # ---------------------------------------------------------------- own addresses
    @staticmethod
    def addresses(con):
        """What is set for a profile, as text: {'own', 'address', 'router', 'dns'}."""
        ip4, ip6 = con.get_setting_ip4_config(), con.get_setting_ip6_config()
        own = ip4 is not None and ip4.get_method() == NM.SETTING_IP4_CONFIG_METHOD_MANUAL and ip4.get_num_addresses() > 0
        first = ip4.get_address(0) if own else None
        servers = [s.get_dns(i) for s in (ip4, ip6) if s is not None for i in range(s.get_num_dns())]
        return {'own': own, 'address': '%s/%d' % (first.get_address(), first.get_prefix()) if own else '',
                'router': (ip4.get_gateway() or '') if own else '', 'dns': ', '.join(servers)}

    def address_words(self, con):
        now = self.addresses(con)
        words = [now['address'].partition('/')[0] if now['own'] else 'automatic address']
        if now['dns']:
            words.append('own name servers')
        return ', '.join(words)

    @staticmethod
    def read_addresses(form):
        """The typed text as (address, prefix, router, name servers); address is None for an automatic one."""
        address = prefix = router = None
        if form['own']:
            try:
                typed = form['address'].strip()
                card = ipaddress.IPv4Interface(typed if '/' in typed else typed + '/24')
            except ValueError:
                raise AddressError('This is no address: %s' % (form['address'].strip() or 'nothing was typed'))
            net = card.network
            if card.ip.is_multicast or card.ip.is_loopback or card.ip.is_unspecified or \
                    net.prefixlen < 31 and card.ip in (net.network_address, net.broadcast_address):
                raise AddressError('A computer cannot have the address %s.' % card.ip)
            try:
                router = ipaddress.IPv4Address(form['router'].strip())
            except ValueError:
                raise AddressError('This is no address of a router: %s' % (form['router'].strip() or 'nothing was typed'))
            if router not in net or router == card.ip:
                raise AddressError('The router %s cannot be reached from %s.' % (router, card))
            address, prefix, router = str(card.ip), net.prefixlen, str(router)
        servers = []
        for word in form['dns'].replace(',', ' ').split():
            try:
                servers.append(str(ipaddress.ip_address(word)))
            except ValueError:
                raise AddressError('This is no address of a name server: %s' % word)
        if address and not servers:         # nobody else would name them
            servers = [router]
        return address, prefix, router, servers

    def set_addresses(self, con, wish, done):
        """Save them, and connect again if the profile is in use."""
        address, prefix, router, servers = wish
        ip4, ip6 = con.get_setting_ip4_config(), con.get_setting_ip6_config()
        if ip4 is None:
            ip4 = NM.SettingIP4Config.new()
            con.add_setting(ip4)
        # The gateway must go before the addresses do.
        ip4.set_property(NM.SETTING_IP_CONFIG_GATEWAY, None)
        ip4.clear_addresses()
        if address:
            ip4.add_address(NM.IPAddress.new(socket.AF_INET, address, prefix))
            ip4.set_property(NM.SETTING_IP_CONFIG_GATEWAY, router)
        ip4.set_property(NM.SETTING_IP_CONFIG_METHOD, NM.SETTING_IP4_CONFIG_METHOD_MANUAL if address else NM.SETTING_IP4_CONFIG_METHOD_AUTO)
        ip4.set_property(NM.SETTING_IP_CONFIG_MAY_FAIL, False)      # see add() in connect()
        for setting, version in ((ip4, 4), (ip6, 6)):
            if setting is None or version == 6 and setting.get_method() != NM.SETTING_IP6_CONFIG_METHOD_AUTO:
                continue
            setting.clear_dns()
            for server in servers:
                if ipaddress.ip_address(server).version == version:
                    setting.add_dns(server)
            setting.set_property(NM.SETTING_IP_CONFIG_IGNORE_AUTO_DNS, bool(servers))

        def saved(c, res):
            try:
                c.commit_changes_finish(res)
            except GLib.Error as e:
                done(e.message)
                return
            used = next((a for a in self.client.get_active_connections() if a.get_uuid() == c.get_uuid()), None)
            if used is None or not used.get_devices():
                done(None)
            else:
                self.client.activate_connection_async(c, used.get_devices()[0], None, None, again)

        def again(client, res):
            try:
                client.activate_connection_finish(res)
                done(None)
            except GLib.Error as e:
                done(e.message)
        con.commit_changes_async(True, None, saved)

    @staticmethod
    def set_auto(con, on, done):
        """Whether NetworkManager may connect to it by itself."""
        def finished(c, res):
            try:
                c.commit_changes_finish(res)
                done(None)
            except GLib.Error as e:
                done(e.message)
        con.get_setting_connection().set_property(NM.SETTING_CONNECTION_AUTOCONNECT, on)
        con.commit_changes_async(True, None, finished)

    def disconnect(self, n, done):
        ac = n['dev'].get_active_connection()
        if ac is None:
            done(None)
            return

        def finished(client, res):
            try:
                client.deactivate_connection_finish(res)
                done(None)
            except GLib.Error as e:
                done(e.message)
        self.client.deactivate_connection_async(ac, None, finished)
