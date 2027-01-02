"""The Wi-Fi of this computer: what is in range, what is saved, and joining one. NetworkManager through libnm."""
import sys

import gi

gi.require_version('NM', '1.0')
from gi.repository import GLib, NM

AP_FLAGS = getattr(NM, '80211ApFlags')
AP_SEC = getattr(NM, '80211ApSecurityFlags')


class Network:
    """on_change runs after every change, but not for each of many at once."""

    def __init__(self, on_change):
        self.on_change, self.queued, self.watched = on_change, False, set()
        try:
            self.client = NM.Client.new(None)
        except GLib.Error as e:
            print('camera: NetworkManager: %s' % e.message, file=sys.stderr)
            self.client = None
            return
        for signal in ('notify::primary-connection', 'notify::wireless-enabled', 'notify::state', 'device-added', 'device-removed',
                       'active-connection-added', 'active-connection-removed', 'connection-added', 'connection-removed'):
            self.client.connect(signal, self.queue)
        self.watch()

    def watch(self):
        there = set(self.devices())
        for device in there - self.watched:
            for signal in ('access-point-added', 'access-point-removed', 'notify::active-access-point', 'state-changed'):
                device.connect(signal, self.queue)
        self.watched = there

    def queue(self, *_):
        if not self.queued:
            self.queued = True
            GLib.timeout_add(150, self.changed)

    def changed(self):
        self.queued = False
        self.watch()
        self.on_change()
        return False

    def devices(self):
        return [d for d in self.client.get_devices() if d.get_device_type() == NM.DeviceType.WIFI] if self.client else []

    def wifi_enabled(self):
        return self.client is not None and self.client.wireless_get_enabled()

    def default_device(self):
        """The adapter of the main connection, else a connected one, else one that can be used."""
        devices = self.devices()
        main = self.client.get_primary_connection() if self.client else None
        in_use = {NM.Object.get_path(d) for d in main.get_devices() or []} if main else set()
        for test in (lambda d: NM.Object.get_path(d) in in_use,
                     lambda d: d.get_state() == NM.DeviceState.ACTIVATED,
                     lambda d: d.get_state() > NM.DeviceState.UNAVAILABLE):
            for device in devices:
                if test(device):
                    return device
        return devices[0] if devices else None

    def profiles(self, name):
        """What is saved for a network of this name, for any adapter."""
        found = []
        for saved in self.client.get_connections() if self.client else []:
            wifi = saved.get_setting_wireless()
            if wifi is not None and wifi.get_ssid() is not None and NM.utils_ssid_to_utf8(wifi.get_ssid().get_data()) == name:
                found.append(saved)
        return found

    def saved(self, name, device):
        """The saved one that this adapter can use; one can be bound to another adapter."""
        for profile in self.profiles(name):
            try:
                if device.connection_compatible(profile):
                    return profile
            except GLib.Error:
                pass
        return None

    def networks(self, only=None):
        """Those that the adapter only, or every adapter, sees: the one in use first, then the strongest."""
        found = {}
        for device in [only] if only is not None else self.devices():
            here, active = device.get_active_access_point(), device.get_active_connection()
            for point in device.get_access_points():
                raw = point.get_ssid()
                name = NM.utils_ssid_to_utf8(raw.get_data()) if raw is not None else ''
                if not name:
                    continue
                wpa, rsn, private = point.get_wpa_flags(), point.get_rsn_flags(), point.get_flags() & AP_FLAGS.PRIVACY
                n = found.setdefault(name, {'ssid': name, 'strength': -1, 'state': None, 'dev': device, 'ap': point,
                                            'secure': False, 'sae': False})
                n['sae'] = n['sae'] or bool(rsn & AP_SEC.KEY_MGMT_SAE and not rsn & AP_SEC.KEY_MGMT_PSK)
                n['secure'] = n['secure'] or bool(wpa or rsn or private)
                used = here is not None and here.get_path() == point.get_path()
                if used and active is not None:
                    n['state'] = 'connected' if active.get_state() == NM.ActiveConnectionState.ACTIVATED else 'connecting'
                if used or (n['state'] is None and point.get_strength() > n['strength']):
                    n['strength'], n['dev'], n['ap'] = point.get_strength(), device, point
        for n in found.values():
            n['saved'] = self.saved(n['ssid'], n['dev']) is not None
        return sorted(found.values(), key=lambda n: (n['state'] is None, -n['strength'], n['ssid'].lower()))

    def scan(self):
        def scanned(device, result):
            try:
                device.request_scan_finish(result)
            except GLib.Error:
                pass        # asked too often, or Wi-Fi is off: the list stays as it is
        for device in self.devices():
            device.request_scan_async(None, scanned)

    def connect(self, n, password, done):
        """Connects to n, one of networks(). done(None), done(what is wrong), or done('password') if one is needed."""
        def answer(finish):
            def finished(client, result):
                try:
                    getattr(client, finish)(result)
                except GLib.Error as e:
                    done(e.message)
                    return
                done(None)
            return finished
        saved = self.saved(n['ssid'], n['dev'])
        if saved is not None and not password:
            self.client.activate_connection_async(saved, n['dev'], None, None, answer('activate_connection_finish'))
        elif password or not n['secure']:
            self.client.add_and_activate_connection_async(self.profile(n, password), n['dev'], n['ap'].get_path(), None,
                                                          answer('add_and_activate_connection_finish'))
        else:
            done('password')

    def profile(self, n, password):
        """A new one. NetworkManager fills in the rest."""
        new = NM.SimpleConnection.new()
        if len(self.devices()) > 1:         # else both adapters would take it by turns
            bound = NM.SettingConnection.new()
            bound.set_property(NM.SETTING_CONNECTION_INTERFACE_NAME, n['dev'].get_iface())
            new.add_setting(bound)
        # Without this NetworkManager 1.52 stays "connected" without an address when the router gives out another one.
        address = NM.SettingIP4Config.new()
        address.set_property(NM.SETTING_IP_CONFIG_METHOD, 'auto')
        address.set_property(NM.SETTING_IP_CONFIG_MAY_FAIL, False)
        new.add_setting(address)
        if password:
            security = NM.SettingWirelessSecurity.new()
            security.set_property(NM.SETTING_WIRELESS_SECURITY_KEY_MGMT, 'sae' if n['sae'] else 'wpa-psk')
            security.set_property(NM.SETTING_WIRELESS_SECURITY_PSK, password)
            new.add_setting(security)
        return new
