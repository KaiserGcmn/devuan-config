"""The Printers page, with stand-ins for the commands of CUPS: no printer is set up here."""
import os

import room

r = room.Room(309)
calls = lambda: r.read('calls')


def tool(name, text):
    with open('%s/bin/%s' % (r.home, name), 'w') as f:
        f.write('#!/bin/sh\necho "%s $*" >>~/calls\n%s\n' % (name, text))
    os.chmod('%s/bin/%s' % (r.home, name), 0o755)


tool('lpstat', '[ -e ~/one ] || { echo "lpstat: No destinations added." >&2; exit 1; }\necho "system default destination: $(cat ~/usual)"\n'
     'echo "device for Office: ipp://192.0.2.9/ipp/print"\n[ -e ~/two ] && echo "device for HP_LaserJet_M15: usb://HP/LaserJet%20M15?serial=1"\n'
     'echo "printer Office is idle.  enabled since Fri"\n[ -e ~/two ] && echo "printer HP_LaserJet_M15 disabled since Fri -"\n'
     '[ -e ~/job ] && echo "Office-12  me  1024  Fri"\ntrue')
tool('lpinfo', 'printf "network https\\ndirect usb://HP/LaserJet%%20M15?serial=1\\nnetwork ipp\\ndirect hp\\nnetwork dnssd://Kitchen%%20printer._ipp._tcp.local/?uuid=1\\n"')
tool('lpadmin', 'case "$*" in *203.0.113.9*) echo "lpadmin: Unable to connect to 203.0.113.9: Host is down" >&2; exit 1;; *"-p HP"*) touch ~/two;; *"-p "*) touch ~/one; echo Office >~/usual;;\n'
     '-d*) echo "$2" >~/usual;; "-x HP"*) rm ~/two;; esac; true')
tool('lp', 'touch ~/job')
tool('cancel', 'rm ~/job')
try:
    r.page('printers')
    if not r.windows() or not r.shows('No printer is set up.'):
        r.say(not os.path.exists('/run/cups/cups.sock'), 'without CUPS there is no such page')
    else:
        r.press('row', 'By its address')
        r.press('entry', 'Such as 192.168.1.20')
        r.do('xdotool', 'type', '203.0.113.9')
        r.press('button', 'Add')
        r.say(r.shows('It did not work: Unable to connect to 203.0.113.9: Host is down'), 'an address where nothing answers')
        r.press('row', 'By its address')
        r.press('entry', 'Such as 192.168.1.20')
        r.do('xdotool', 'type', '192.0.2.9')
        r.press('button', 'Add')
        r.say(r.until(lambda: 'lpadmin -p Printer_192_0_2_9 -v ipp://192.0.2.9/ipp/print -E -m everywhere' in calls()) and r.shows('Office'), 'one in the network is added')
        r.press('row', 'Look for printers')
        r.say(r.shows('HP LaserJet M15') and r.shows('Kitchen printer'), 'the search finds one on USB and one in the network')
        r.picture('printers-found')
        r.press('row', 'HP LaserJet M15')
        r.say(r.until(lambda: 'lpadmin -p HP_LaserJet_M15 -v usb://HP/LaserJet%20M15?serial=1 -E -m everywhere' in calls()) and r.shows('Switched off'), 'added')
        r.press('row', 'HP LaserJet M15')
        r.press('button', 'Use it always')
        r.say(r.until(lambda: 'lpadmin -d HP_LaserJet_M15' in calls()) and r.until(lambda: 'Switched off, used when nothing else is chosen' in r.texts()), 'used always')
        r.press('row', 'Office')
        r.press('button', 'Print a test page')
        r.say(r.until(lambda: 'lp -d Office /usr/share/cups/data/default-testpage.pdf' in calls()) and r.until(lambda: 'Ready, 1 waiting' in r.texts()), 'a test page')
        r.press('row', 'Office')
        r.press('button', 'Stop all that waits')
        r.say(r.until(lambda: 'cancel -a Office' in calls()) and r.until(lambda: 'Ready' in r.texts()), 'stopped')
        r.press('row', 'HP LaserJet M15')
        r.press('button', 'Remove')
        r.say(r.until(lambda: r.ask('button', 'Remove this printer')) and '-x' not in calls(), 'it asks first')
        r.press('button', 'Remove this printer')
        r.say(r.until(lambda: 'lpadmin -x HP_LaserJet_M15' in calls()) and r.until(lambda: 'HP LaserJet M15' not in r.texts()), 'removed')
finally:
    r.close()
