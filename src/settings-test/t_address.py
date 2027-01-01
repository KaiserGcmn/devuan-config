"""Own addresses, with two made profiles that never connect: what is typed, what is refused, and back. The others are not touched."""
import subprocess
import time

import room

WIFI, CABLE = 'settings-test-address', 'settings-test-cable'
r = room.Room(272)


def field(name, profile=WIFI, *more):
    return subprocess.run(['nmcli', *more, '-g', name, 'connection', 'show', profile], capture_output=True, text=True).stdout.strip().replace('\\', '')


def news():
    """The list of saved networks changes, as when a network comes or goes."""
    subprocess.run(['nmcli', 'connection', 'add', 'type', 'ethernet', 'con-name', CABLE + '-2', 'ifname', 'none1', 'autoconnect', 'no'], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['nmcli', 'connection', 'delete', CABLE + '-2'], check=True, stdout=subprocess.DEVNULL)
    time.sleep(0.5)


def fill(hint, text):
    r.press('entry', hint)
    r.do('xdotool', 'key', 'ctrl+a')
    r.do('xdotool', 'type', text) if text else r.do('xdotool', 'key', 'Delete')


ADDRESS, ROUTER, SERVERS = 'Address, such as 192.168.1.50', 'Router, such as 192.168.1.1', 'Name servers, such as 1.1.1.1 (empty: automatic)'
try:
    for words in (['wifi', 'con-name', WIFI, 'ssid', WIFI, 'wifi-sec.key-mgmt', 'wpa-psk', 'wifi-sec.psk', 'only for this test'],
                  ['ethernet', 'con-name', CABLE, 'ifname', 'none0']):
        subprocess.run(['nmcli', 'connection', 'add', 'type', *words, 'autoconnect', 'no'], check=True, stdout=subprocess.DEVNULL)
    r.page('wifi')
    r.press('row', WIFI)
    r.press('button', 'Address and name servers')
    r.press('button', 'Own address')
    r.press('entry', ADDRESS)
    news()                      # such as a network that is not seen any more
    r.do('xdotool', 'type', '10.20.30.998')
    r.press('button', 'Save')
    r.say(r.shows('This is no address: 10.20.30.998'), 'news of the networks do not take the focus away from the empty field')
    spot = r.ask('button', 'Cancel')
    r.do('xdotool', 'mousemove', str(spot[0] + 20), str(spot[1] + 10), 'mousedown', '1')
    news()
    r.do('xdotool', 'mouseup', '1')
    r.say(r.until(lambda: r.ask('button', 'Address and name servers')), 'nor the click while the button of the mouse is down')
    spot = r.ask('button', 'Address and name servers')
    r.do('xdotool', 'mousemove', str(spot[0] + 20), str(spot[1] + 10), 'mousedown', '1')
    news()
    r.do('xdotool', 'mouseup', '1')
    r.say(r.until(lambda: r.ask('button', 'Own address')), 'and on the list itself')
    r.press('button', 'Own address')
    fill(ADDRESS, '10.20.30.999')
    r.press('button', 'Save')
    r.say(r.shows('This is no address: 10.20.30.999') and field('ipv4.method') == 'auto', 'a wrong address is refused')
    fill(ADDRESS, '10.20.30.40')
    fill(ROUTER, '10.20.99.1')
    r.press('button', 'Save')
    r.say(r.shows('cannot be reached from') and field('ipv4.method') == 'auto', 'a router in another network too')
    fill(ROUTER, '10.20.30.1')
    r.picture('address')
    r.press('button', 'Save')
    r.say(r.until(lambda: field('ipv4.method') == 'manual') and (field('ipv4.addresses'), field('ipv4.gateway'), field('ipv4.dns')) ==
          ('10.20.30.40/24', '10.20.30.1', '10.20.30.1'), 'saved: %s' % field('ipv4.addresses,ipv4.gateway,ipv4.dns').split('\n'))
    r.say(field('802-11-wireless-security.psk', WIFI, '-s') == 'only for this test', 'the password is still there')
    r.say(r.until(lambda: any('10.20.30.40' in t for t in r.texts())), 'the list says so')

    r.press('button', 'Address and name servers')
    r.press('button', 'Automatic address')
    fill(SERVERS, '9.9.9.9 x')
    r.press('button', 'Save')
    r.say(r.shows('This is no address of a name server: x'), 'a wrong name server is refused')
    fill(SERVERS, '9.9.9.9, 2620:fe::fe')
    r.press('button', 'Save')
    r.say(r.until(lambda: field('ipv4.method') == 'auto') and [field(n) for n in ('ipv4.addresses', 'ipv4.gateway', 'ipv4.dns', 'ipv6.dns', 'ipv4.ignore-auto-dns',
          'ipv6.ignore-auto-dns', 'ipv4.may-fail')] == ['', '', '9.9.9.9', '2620:fe::fe', 'yes', 'yes', 'no'], 'an automatic address with own name servers')
    r.press('button', 'Address and name servers')
    fill(SERVERS, '')
    r.press('button', 'Save')
    r.say(r.until(lambda: field('ipv4.dns') == '') and field('ipv6.dns') == '' and field('ipv4.ignore-auto-dns') == field('ipv6.ignore-auto-dns') == 'no',
          'and all automatic again')

    r.press('row', CABLE)
    r.press('button', 'Address and name servers')
    r.press('button', 'Own address')
    fill(ADDRESS, '10.1.2.3/16')
    fill(ROUTER, '10.1.0.1')
    r.do('xdotool', 'key', 'Return')
    r.say(r.until(lambda: field('ipv4.addresses', CABLE) == '10.1.2.3/16'), 'a cable, saved with Return')
finally:
    for profile in (WIFI, CABLE, CABLE + '-2'):
        if field('connection.id', profile):
            subprocess.run(['nmcli', 'connection', 'delete', profile], stdout=subprocess.DEVNULL)
    r.close()
