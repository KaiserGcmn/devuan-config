"""Time zone, languages and the name of the computer. The password window (pkexec) is a stand-in; root's part runs in a namespace
of its own with a copy of the files in /etc, so nothing of this computer changes."""
import os
import re
import subprocess

import room

r = room.Room(307)
ROOT = room.LIB + '/root/' if os.path.exists(room.LIB + '/root') else None
ADMIN = ROOT + 'desktop-admin' if ROOT else '/usr/local/libexec/desktop-admin'
SESSION = ROOT + 'dwm-session' if ROOT else '/usr/local/bin/dwm-session'


def pkexec(end):
    with open(r.home + '/bin/pkexec', 'w') as f:
        f.write('#!/bin/sh\necho "pkexec $*" >>~/calls\n%s\n' % end)
    os.chmod(r.home + '/bin/pkexec', 0o755)


def typed(hint, text):
    r.press('entry', hint)
    r.do('xdotool', 'key', 'ctrl+a')
    r.do('xdotool', 'type', text)


def login():
    """The language that the part of dwm-session makes of the file."""
    with open(SESSION) as f:
        part = re.search(r'(?ms)^if \[ -r "\$\{XDG_CONFIG_HOME:-\$HOME/\.config\}/locale\.conf" \]; then.*?^fi$', f.read())[0]
    env = {'XDG_CONFIG_HOME': r.config, 'PATH': '/usr/bin:/bin', 'HOME': r.home, 'LANG': 'en_US.UTF-8'}
    return dict(line.split('=', 1) for line in subprocess.run(['sh', '-c', part + '\nenv'], env=env, capture_output=True, text=True).stdout.splitlines())


def admin(*words, hosts='127.0.0.1 localhost old\n::1 localhost\n'):
    """(exit status, time zone, where localtime points to, name, hosts) after root's part."""
    for name, text in (('hosts', hosts), ('hostname', 'old\n'), ('timezone', 'Europe/Istanbul\n')):
        with open('%s/etc/%s' % (r.home, name), 'w') as f:
            f.write(text)
    if os.path.lexists(r.home + '/etc/localtime'):
        os.remove(r.home + '/etc/localtime')
    os.symlink('/usr/share/zoneinfo/Europe/Istanbul', r.home + '/etc/localtime')
    done = subprocess.run(['unshare', '--user', '--map-root-user', '--mount', '--uts', 'sh', '-c', 'hostname old; mount --bind "$1" /etc && shift && exec "$@"', 'sh',
                           r.home + '/etc', ADMIN, *words], capture_output=True, text=True)
    read = lambda name: r.read('etc/' + name).strip()
    return done.returncode, read('timezone'), os.readlink(r.home + '/etc/localtime')[20:], read('hostname'), read('hosts').split('\n')


try:
    os.mkdir(r.home + '/etc')
    pkexec('exit 0')
    r.page('clock')
    r.press('row', 'Time zone')
    typed('Search a town or a country', 'turkey')
    found = r.until(lambda: r.ask('button', 'Istanbul'))
    typed('Search a town or a country', 'new york')
    r.say(found and r.until(lambda: r.ask('button', 'New York')), 'a country or a town finds it')
    r.picture('zone')
    r.press('button', 'New York')
    r.say(r.until(lambda: 'desktop-admin timezone America/New_York' in r.read('calls')) and r.until(lambda: not r.ask('button', 'New York')), "root's part is asked")
    pkexec('echo "Error executing command as another user: Request dismissed" >&2; exit 126')
    r.press('row', 'Time zone')
    typed('Search a town or a country', 'berlin')
    r.press('button', 'Berlin')
    r.say(r.shows('Not changed: it needs your password.'), 'no password, no change')
    r.press('row', 'Time zone')
    r.say(r.read('errors').count('\n') == 1 and 'Request dismissed' in r.read('errors'), 'the log has why')
    r.errors.truncate(0), r.errors.seek(0)

    r.press('row', 'Dates, money and paper as in')
    turkish = next((t for t in r.texts() if t.startswith('Turkish')), None)
    r.press('button', turkish)
    got = login()
    r.say(got.get('LC_TIME') == got.get('LC_PAPER') == 'tr_TR.UTF-8' and got['LANG'] == 'en_US.UTF-8' and 'LC_NUMERIC' not in got, 'Turkish dates from the next login on')
    r.press('row', 'Programs speak')
    r.press('button', turkish)
    r.say(login()['LANG'] == 'tr_TR.UTF-8' and login()['LC_NUMERIC'] == 'C.UTF-8', 'and the language, but numbers keep their point')
    for row, button in (('Programs speak', 'As the system'), ('Dates, money and paper as in', 'As the language')):
        r.press('row', row)
        r.press('button', next(t for t in r.texts() if t.startswith(button) and ('English' in t) == (row == 'Programs speak')))
    r.say(r.until(lambda: not os.path.exists(r.config + '/locale.conf')), 'as before, and no file is left')
    with open(r.config + '/locale.conf', 'w') as f:
        f.write('LANG=tr_TR.UTF-8\nPATH=/evil\nLC_TIME=$(touch x)\nLC_ALL=C;id\nLD_PRELOAD=/x\n')
    got = login()
    r.say(got['LANG'] == 'tr_TR.UTF-8' and got['PATH'] == '/usr/bin:/bin' and not {'LC_TIME', 'LC_ALL', 'LD_PRELOAD'} & set(got), 'only languages are taken from the file')

    pkexec('exit 0')
    r.program('settings', 'about').wait(8)
    r.press('row', 'Name of this computer')
    typed('Name', 'my desk')
    r.press('button', 'Save')
    r.say(r.shows('Letters, digits and - inside') and 'hostname' not in r.read('calls'), 'a name with a space is refused')
    typed('Name', 'my-desk')
    r.press('button', 'Save')
    r.say(r.until(lambda: 'desktop-admin hostname my-desk' in r.read('calls')), "root's part gets the name")

    zone = 'Europe/Istanbul'
    r.say(admin('timezone', 'America/New_York')[:3] == (0, 'America/New_York', 'America/New_York'), "root's part: a time zone")
    for bad in ('../../../etc/passwd', 'Europe/Nowhere', 'zone.tab', '', 'Europe', '/etc/passwd'):
        got = admin('timezone', bad)
        r.say(got[0] and got[1:3] == (zone, zone), 'no time zone: %r' % bad)
    r.say(admin('hostname', 'new')[3:] == ('new', ['127.0.0.1 localhost old', '127.0.1.1\tnew', '::1 localhost']), 'a name: %s' % (admin('hostname', 'new')[3:],))
    got = admin('hostname', 'new', hosts='# mine\n127.0.0.1 localhost\n127.0.1.1 old\n192.168.1.2 printer\n')
    r.say(got[4] == ['# mine', '127.0.0.1 localhost', '127.0.1.1\tnew old', '192.168.1.2 printer'], 'the usual line, and the others stay: %s' % got[4])
    for bad in ('a b', '-a', 'a-', 'x' * 64, 'a\nb', 'ä', 'a.b', ''):
        r.say(admin('hostname', bad)[0] and r.read('etc/hostname') == 'old\n', 'no name: %r' % bad[:10])
    r.say(admin()[0] and admin('shell', 'x')[0] and admin('timezone')[0], 'nothing else')
    r.say(sorted(os.listdir(r.home + '/etc')) == ['hostname', 'hosts', 'localtime', 'timezone'], 'nothing is left behind')
finally:
    r.close()
