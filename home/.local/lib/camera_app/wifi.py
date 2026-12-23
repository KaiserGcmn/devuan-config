"""Join the Wi-Fi network of a QR code, the way the Wi-Fi page of quick settings does it."""
from gi.repository import GLib

from bar_panels.network import Network

SEARCH, JOIN = 10, 30       # seconds


class Joiner:
    """tell(text, busy) gets what happens."""

    def __init__(self, tell):
        self.tell, self.wanted, self.timer, self.joining = tell, None, 0, False
        self.net = Network(self.look)

    def join(self, wifi):
        self.stop()
        if self.net.client is None or not self.net.wifi_enabled():
            self.tell('Wi-Fi is off.', False)
            return
        self.wanted = wifi
        self.tell('Looking for %s…' % wifi['name'], True)
        self.net.scan()
        self.timer = GLib.timeout_add_seconds(SEARCH, self.give_up, '%s is not in range.' % wifi['name'])
        self.look()

    def seen(self):
        """The network, at best at the adapter that is in use."""
        for only in (self.net.default_device(), None):
            for n in self.net.networks(only):
                if n['ssid'] == self.wanted['name']:
                    return n
        return None

    def look(self):
        """After every change of NetworkManager."""
        n = self.seen() if self.wanted else None
        if n is None:
            return
        if n['state'] == 'connected':
            self.stop()
            self.tell('Connected to %s.' % n['ssid'], False)
        elif not self.joining:
            self.joining = True
            GLib.source_remove(self.timer)
            self.timer = GLib.timeout_add_seconds(JOIN, self.give_up, 'Not connected. Is the password right?')
            self.tell('Connecting to %s…' % n['ssid'], True)
            # A saved network is used as it is, otherwise there would be two of it.
            self.net.connect(n, None if n['saved'] else self.wanted['password'], self.started)

    def started(self, error):
        if error and self.wanted:
            self.stop()
            self.tell('The password is missing.' if error == 'password' else 'Not connected: %s' % error, False)

    def give_up(self, text):
        self.timer = 0
        self.stop()
        self.tell(text, False)
        return False

    def stop(self):
        if self.timer:
            GLib.source_remove(self.timer)
        self.wanted, self.timer, self.joining = None, 0, False
