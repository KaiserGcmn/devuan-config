"""What a saved network can be told, hidden and school networks, and a VPN, with made profiles in the real NetworkManager. A new
network is saved but never connected, or this computer would lose the one that it uses. The VPN leads nowhere (192.0.2.0/24)."""
import base64
import os
import subprocess
import sys

import room

room.START = room.START.replace('# Tells the test', '''
from bar_panels import network
from gi.repository import NM
def only_save(self, dev, form, done):
    con = self.profile(dev, form)
    con.get_setting_connection().set_property('autoconnect', False)
    self.client.add_connection_async(con, True, None, lambda c, res: (c.add_connection_finish(res), done(None)))
network.Network.add = only_save
# Tells the test''', 1)
WIFI, HIDDEN, SCHOOL, VPN = 'settings-test-net', 'settings test; hidden', 'settings-test-school', 'settings-test'
SECRET = 'only "for"; this, test'
r = room.Room(302)
field = lambda name, profile=WIFI, *more: subprocess.run(['nmcli', *more, '-g', name, 'connection', 'show', profile], capture_output=True, text=True).stdout.strip().replace('\\', '')
active = lambda: subprocess.run(['nmcli', '-g', 'NAME', 'connection', 'show', '--active'], capture_output=True, text=True).stdout.split('\n')


def codes(picture):
    sys.path.insert(0, room.REAL + '/.local/lib')
    from camera_app import codes
    return codes.search(picture.tobytes(), *picture.size)


def typed(hint, text):
    r.press('entry', hint)
    r.do('xdotool', 'key', 'ctrl+a')
    r.do('xdotool', 'type', '--delay', '4', text)


try:
    before = active()
    subprocess.run(['nmcli', 'connection', 'add', 'type', 'wifi', 'con-name', WIFI, 'ssid', WIFI, 'wifi-sec.key-mgmt', 'wpa-psk', 'wifi-sec.psk', SECRET,
                    'autoconnect', 'no', 'ipv6.method', 'manual', 'ipv6.addresses', 'fd00:5::5/64', 'ipv6.gateway', 'fd00:5::1'], check=True, stdout=subprocess.DEVNULL)
    os.mkdir(r.home + '/vpn')
    with open(r.config + '/user-dirs.dirs', 'w') as f:
        f.write('XDG_DOWNLOAD_DIR="$HOME/vpn"\n')
    r.page('wifi')
    r.press('row', WIFI)
    for label, name, on, off in (('Before the others', 'connection.autoconnect-priority', '10', '0'), ('Costs money', 'connection.metered', 'yes', 'unknown'),
                                 ('IPv6', 'ipv6.method', 'auto', 'disabled')):
        was = r.value('switch', label)
        r.press('switch', label)
        first = r.until(lambda: field(name) == (off if was else on)) and r.until(lambda: r.value('switch', label) is not was)
        r.press('switch', label)
        r.say(first and r.until(lambda: field(name) == (on if was else off)) and r.until(lambda: r.value('switch', label) is was), '%s, and back' % label)
    r.press('button', '5 GHz')
    r.say(r.until(lambda: field('802-11-wireless.band') == 'a'), 'only 5 GHz')
    r.press('button', 'Any')
    r.press('button', 'New each time')
    r.say(r.until(lambda: field('802-11-wireless.cloned-mac-address') == 'random' and field('802-11-wireless.band') == ''), 'an address that is new each time, any band')
    r.picture('saved')
    r.press('button', 'Its own')
    r.say(r.until(lambda: field('802-11-wireless.cloned-mac-address') == ''), 'and its own')
    r.say(SECRET not in r.texts(), 'the password is not shown before it is asked for')
    r.press('button', 'Show the password')
    r.say(r.until(lambda: SECRET in r.texts()), 'then it is')
    r.ask('text', 'A phone joins this network when its camera sees the code.')
    room.time.sleep(0.3)
    found = codes(r.picture('code'))
    r.say(found == ['WIFI:T:WPA;S:settings-test-net;P:only \\"for\\"\\; this\\, test;;'], 'a phone reads the code: %s' % found)
    r.press('row', WIFI)
    r.press('row', WIFI)
    r.say(SECRET not in r.texts() and r.ask('button', 'Show the password'), 'a closed network forgets that it was shown')
    r.say(field('802-11-wireless-security.psk', WIFI, '-s') == SECRET, 'and the password is still saved')

    r.press('row', 'Another network')
    typed('Name of the network', HIDDEN)
    typed('Password', 'short')
    r.press('button', 'Connect')
    r.say(r.shows('The password needs at least 8 characters.') and not field('connection.id', HIDDEN), 'a short password is refused')
    typed('Password', SECRET)
    r.press('button', 'Connect')
    r.say(r.until(lambda: field('802-11-wireless.hidden', HIDDEN) == 'yes') and field('802-11-wireless.ssid', HIDDEN) == HIDDEN
          and field('802-11-wireless-security.psk', HIDDEN, '-s') == SECRET, 'a hidden network is saved')
    r.say(r.until(lambda: not r.ask('entry', 'Name of the network')), 'its form closes')
    r.press('row', 'Another network')
    typed('Name of the network', SCHOOL)
    r.press('button', 'Name and password')
    r.say(r.shows('Without it anybody could pretend'), 'a school network asks for more, and the name that was typed stays')
    typed('User name, often like an e-mail address', 'me@school.example')
    r.press('button', 'Connect')
    r.say(r.shows('It needs the user name and the password'), 'without the password it is refused')
    typed('Password', 'secret of the school')
    typed('Name of its server, such as radius.school.edu', 'radius.school.example')
    typed('Name that others may see (empty: the user name)', 'anonymous@school.example')
    r.picture('school')
    r.press('button', 'Connect')
    wanted = {'802-11-wireless-security.key-mgmt': 'wpa-eap', '802-1x.eap': 'peap', '802-1x.phase2-auth': 'mschapv2', '802-1x.identity': 'me@school.example',
              '802-1x.anonymous-identity': 'anonymous@school.example', '802-1x.domain-suffix-match': 'radius.school.example', '802-1x.system-ca-certs': 'yes',
              '802-1x.password': 'secret of the school'}
    r.until(lambda: field('connection.id', SCHOOL))
    got = {name: field(name, SCHOOL, '-s') for name in wanted}
    r.say(got == wanted, 'the school network has all of it: %s' % {k: v for k, v in got.items() if v != wanted[k]})

    def choose(text):
        with open('%s/vpn/%s.conf' % (r.home, VPN), 'w') as f:
            f.write(text)
        r.press('row', 'Add a VPN from a file')
        r.until(lambda: r.do('xdotool', 'search', '--name', '^File of the VPN$').stdout)
        room.time.sleep(0.6)
        r.picture('chooser')
        r.click(900, 278), r.click(1450, 988)           # the only file in the folder of the downloads, and Add
    choose('hello\n')
    r.say(r.shows('This is no file of a WireGuard connection.'), 'a file that is no VPN is refused')
    choose('[Interface]\nPrivateKey = %s\nAddress = 192.0.2.2/32\n\n[Peer]\nPublicKey = %s\nAllowedIPs = 192.0.2.0/24\nEndpoint = 127.0.0.1:9\n' % tuple(
        base64.b64encode(os.urandom(32)).decode() for _ in range(2)))
    r.say(r.until(lambda: field('connection.type', VPN) == 'wireguard') and field('connection.autoconnect', VPN) == 'no' and VPN not in active(), 'a VPN is added, and is off')
    r.press('button', 'Connect')
    r.say(r.until(lambda: VPN in active()) and r.until(lambda: '192.0.2.0/24' in r.do('ip', 'route').stdout), 'it connects')
    r.say(r.until(lambda: r.ask('button', 'Disconnect')) and r.until(lambda: 'Connected' in r.texts()), 'the list says so')
    r.picture('vpn')
    r.press('button', 'Disconnect')
    r.say(r.until(lambda: VPN not in active()) and '192.0.2.0/24' not in r.do('ip', 'route').stdout, 'and ends')
    r.until(lambda: r.ask('button', 'Forget'))
    r.press('button', 'Forget')
    r.press('button', 'Forget it and its key')
    r.say(r.until(lambda: not field('connection.id', VPN)), 'forgotten')
    r.say([n for n in before if n not in active()] == [], 'the connections of this computer are as before')
finally:
    for profile in (WIFI, HIDDEN, SCHOOL, VPN):
        if field('connection.id', profile):
            subprocess.run(['nmcli', 'connection', 'delete', profile], stdout=subprocess.DEVNULL)
    r.close()
