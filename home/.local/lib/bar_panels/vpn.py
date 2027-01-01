"""VPN connections: NetworkManager does WireGuard by itself, for others it has plugins."""
import os
import re

from gi.repository import GLib, NM

KINDS = 'wireguard', 'vpn'


class Failed(Exception):
    """The text tells the user why."""


def read(path):
    """The profile that a file describes: a WireGuard .conf, or what a plugin knows, such as an .ovpn."""
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            text = f.read(1 << 20)
    except OSError as e:
        raise Failed('The file cannot be read: %s' % e.strerror)
    if re.search(r'(?mi)^\s*\[Interface\]', text) and re.search(r'(?mi)^\s*PrivateKey\s*=', text):
        return wireguard(path, text)
    for plugin in NM.VpnPluginInfo.list_load() or []:
        try:
            editor = plugin.load_editor_plugin()
            con = editor.import_(path) if editor else None
        except GLib.Error:              # it is not for this plugin
            continue
        if con is not None:
            con.normalize()
            return con
    if re.search(r'(?m)^\s*(client|remote\s)', text):
        raise Failed('This looks like OpenVPN. It needs the package network-manager-openvpn-gnome.')
    raise Failed('This is no file of a WireGuard connection.')


def wireguard(path, text):
    """The name of the file is the name of the network card, which has at most 15 plain letters."""
    name = re.sub(r'[^A-Za-z0-9_.-]', '-', os.path.splitext(os.path.basename(path))[0])[:15].strip('.-') or 'wg'
    folder = GLib.Dir.make_tmp('vpn-XXXXXX')        # only for the user: it has the key
    copy = os.path.join(folder, name + '.conf')
    try:
        with open(copy, 'w') as f:
            f.write(text)
        return NM.conn_wireguard_import(copy)
    except GLib.Error as e:
        raise Failed('WireGuard does not understand the file: %s' % e.message)
    finally:
        if os.path.exists(copy):
            os.remove(copy)
        os.rmdir(folder)


class Vpn:
    """Part of Network (network.py)."""

    def vpns(self):
        found = [c for c in (self.client.get_connections() if self.client else []) if c.get_connection_type() in KINDS]
        return sorted(found, key=lambda c: c.get_id().lower())

    def vpn_add(self, path, done):
        """done(profile, None) or done(None, message). It does not connect before it is told to."""
        try:
            con = read(path)
        except Failed as e:
            done(None, str(e))
            return
        con.get_setting_connection().set_property(NM.SETTING_CONNECTION_AUTOCONNECT, False)

        def added(client, res):
            try:
                done(client.add_connection_finish(res), None)
            except GLib.Error as e:
                done(None, e.message)
        self.client.add_connection_async(con, True, None, added)

    def vpn_switch(self, con, on, done):
        """Unlike a cable it needs no port, NetworkManager makes one."""
        if not on:
            self.switch(con, None, done)
            return

        def finished(client, res):
            try:
                client.activate_connection_finish(res)
                done(None)
            except GLib.Error as e:
                done(e.message)
        self.client.activate_connection_async(con, None, None, None, finished)
