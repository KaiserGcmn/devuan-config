"""The effect sounds: what dwm-sound plays, another sound, no sound, loudness, a sound of the user, and what happens when it is
gone or none. The player is a stand-in that writes down what it was asked for."""
import glob
import os
import re
import subprocess
import sys

import room

sys.path.insert(0, room.LIB + '/lib')
r = room.Room(311)
OWN = os.path.exists(room.LIB + '/root')
ROOT = room.LIB + '/root/' if OWN else '/usr/local/bin/'
os.environ.update({key: r.env[key] for key in ('HOME', 'XDG_CONFIG_HOME')})
from bar_panels import effects  # noqa: E402

CONF, HEARD, CACHE = r.config + '/effect-sounds.conf', r.home + '/heard', r.env.get('XDG_CACHE_HOME', r.home + '/.cache') + '/dwm-sound'
conf = lambda: r.read('.config/effect-sounds.conf')


def tone(path, seconds=0.3, source='sine=440'):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', '%s:duration=%s' % (source, seconds), path], check=True)
    return path


def heard():
    """[(client, percent, sound)] since the last time."""
    with open(HEARD) as f:
        found = [(c, round(int(v) / 655.36), re.fullmatch(r'snd-v\d+-(.*)-\d+-\d+\.wav', os.path.basename(w))[1])
                 for c, v, w in (line.rstrip('\n').split('|') for line in f)]
    open(HEARD, 'w').close()
    return found


def plays(effect):
    r.do('dwm-sound', effect)
    return heard()


try:
    os.symlink(ROOT + 'dwm-sound', r.home + '/bin/dwm-sound')
    with open(r.home + '/bin/paplay', 'w') as f:
        f.write('''#!/bin/sh
for word; do case $word in --client-name=*) c=${word#*=};; --volume=*) v=${word#*=};; --latency-msec=50) late=;; esac; done
[ "${late+set}" ] && echo "$c|$v|$word" >>%s
''' % HEARD)
    os.chmod(r.home + '/bin/paplay', 0o755)
    open(HEARD, 'w').close()
    with open(r.config + '/user-dirs.dirs', 'w') as f:
        f.write('XDG_MUSIC_DIR="$HOME/Music"\n')
    os.makedirs(effects.KEPT)
    os.mkdir(r.home + '/Music')
    usual = lambda: sorted({file for file, _ in effects.EFFECTS.values()} | {'Extra one.wav', 'notes.txt'})
    r.say(plays('volume') == [] and r.do('dwm-sound', '--preload').returncode == 0, 'without any sound nothing happens')
    for i, name in enumerate(sorted({file for file, _ in effects.EFFECTS.values()})):
        tone('%s/%s' % (effects.KEPT, name), 0.2 + i / 10)
    tone(effects.KEPT + '/Extra one.wav')
    open(effects.KEPT + '/notes.txt', 'w').close()

    r.do('dwm-sound', '--preload')
    r.say(len(os.listdir(CACHE)) == 6, 'all are converted before they are needed: %d' % len(os.listdir(CACHE)))
    got = {effect: plays(effect) for effect in effects.EFFECTS}
    r.say(all([(loud, file)] == [x[1:] for x in got[effect]] for effect, (file, loud) in effects.EFFECTS.items()), 'both programs know the same usual sounds')
    for urgency, effect in (('NORMAL', 'Notifications'), ('CRITICAL', 'Alerts')):
        subprocess.run(['sh', ROOT + 'notification-sound' if OWN else os.path.expanduser('~' + os.environ.get('USER', '')) + '/.config/dunst/notification-sound'],
                       env=dict(r.env, DUNST_URGENCY=urgency), timeout=10)
        r.say([x[0] for x in heard()] == [effect], '%s: %s' % (urgency.lower(), effect))

    os.symlink('/bin/true', r.home + '/bin/dunstify')
    r.do('sh', ROOT + 'dwm-volume', 'down')
    r.say(r.until(heard), 'the volume keys')

    # a charger that goes and comes, from a stand-in for udevadm
    mains = next((d for d in sorted(glob.glob('/sys/class/power_supply/*')) if open(d + '/type').read() == 'Mains\n'), None)
    if mains:
        now = int(open(mains + '/online').read())
        block = 'SUBSYSTEM=power_supply\nACTION=change\nDEVPATH=%s\nPOWER_SUPPLY_TYPE=Mains\nPOWER_SUPPLY_ONLINE=%%d\n' % os.path.realpath(mains)[4:]
        with open(r.home + '/udevadm', 'w') as f:
            f.write("#!/bin/sh\necho '%s'\nsleep 2\necho '%s'\nexec sleep 20\n" % (block % (not now), block % now))
        os.chmod(r.home + '/udevadm', 0o755)
        with open(ROOT + 'usb-sounds') as f, open(r.home + '/usb-sounds', 'w') as new:
            new.write(f.read().replace('/usr/bin/udevadm', r.home + '/udevadm').replace('/usr/local/bin/dwm-sound', 'dwm-sound'))
        watcher = r.start(['python3', r.home + '/usb-sounds'], stderr=r.errors)
        got = []
        r.until(lambda: got.extend(heard()) or len(got) == 2, 6)
        r.say(sorted(got) == [('USB Sounds', 80, 'Charging.mp3'), ('USB Sounds', 80, 'NoCharging.mp3')], 'the charger goes and comes: %s' % got)
        watcher.terminate()
        r.say(watcher.wait(5) == 0, 'the watcher ends well')

    r.page('sound')
    r.press('row', 'Volume keys')
    r.say(r.shows('Extra one') and 'notes' not in r.texts(), 'a click shows the sounds')
    r.press('button', 'Extra one')
    r.say(r.until(lambda: conf() == 'volume 100 %s/Extra one.wav\n' % effects.KEPT), 'another one: %s' % conf())
    r.until(lambda: os.path.getsize(HEARD) or any('Extra' in name for name in os.listdir(CACHE)))
    r.say(r.until(lambda: plays('volume') == [('Volume', 100, 'Extra one.wav')]), 'it is played from now on')
    r.press('scale', 'Loudness', 0.5)
    r.say(r.until(lambda: re.match(r'volume (45|50|55) /', conf())) and r.until(lambda: os.path.getsize(HEARD)), 'its loudness, heard at once: %s' % conf())
    heard()
    r.picture('effects')
    r.press('button', 'No sound')
    r.say(r.until(lambda: conf().endswith(' none\n')) and plays('volume') == [] and r.until(lambda: not isinstance(r.ask('scale', 'Loudness'), list)),
          'none at all')
    r.press('button', 'Soundleveltest')
    r.say(r.until(lambda: re.fullmatch(r'volume \d+ -\n', conf())) and r.until(lambda: heard()), 'the usual one again')
    r.press('scale', 'Loudness', 0.99)
    r.say(r.until(lambda: not os.path.exists(CONF)), 'nothing is left of it: %r' % conf())
    r.press('row', 'Volume keys')

    # a sound of the user
    tone(r.home + '/Music/My song.mp3', 14)
    with open(r.home + '/Music/Broken.mp3', 'w') as f:
        f.write('no sound')
    dialog = lambda: r.do('xdotool', 'search', '--onlyvisible', '--name', '^Sound for the effect').stdout.split()

    def add(name):
        r.press('button', 'Add a sound…')
        if r.until(dialog):
            room.time.sleep(0.5)
            r.do('xdotool', 'type', '--delay', '20', '/')       # the line for a path
            room.time.sleep(0.3)
            r.do('xdotool', 'key', 'ctrl+a')
            r.do('xdotool', 'type', '--delay', '20', r.home + '/Music/' + name)
            room.time.sleep(0.3)
            r.screen('dialog')
            r.do('xdotool', 'key', 'Return')
            if not r.until(lambda: not dialog(), 2):
                r.do('xdotool', 'key', 'Return')
        return r.until(lambda: not dialog())
    r.press('row', 'End of the timer')
    add('Broken.mp3')
    r.say(r.shows('There is no sound in this file.') and conf() == '' and sorted(os.listdir(effects.KEPT)) == usual(), 'a file without a sound is refused')
    add('My song.mp3')
    kept = effects.KEPT + '/My song.flac'
    r.say(r.until(lambda: conf() == 'timer 100 %s\n' % kept) and effects.seconds(kept) == 10, 'a sound of the user, 10 seconds of it: %s %s' % (conf(), os.listdir(effects.KEPT)))
    r.say(r.shows('My song') and 'There is no sound in this file.' not in r.texts(), 'the page shows it')
    r.until(lambda: any('My song' in name and name.endswith('.wav') for name in os.listdir(CACHE)))
    r.say(r.until(lambda: plays('timer')[-1:] == [('Timer', 100, 'My song.flac')]), 'it is played')
    r.picture('own sound')
    add('My song.mp3')
    r.say(r.until(lambda: not os.path.exists(effects.KEPT + '/.new')) and sorted(os.listdir(effects.KEPT)) == sorted(usual() + ['My song.flac']), 'the same one twice is one')
    r.press('row', 'End of the timer')
    r.press('row', 'Alert')
    r.say(r.shows('it is always heard') and not isinstance(r.ask('button', 'No sound'), list), 'an alert cannot be silent')
    r.press('button', 'My song')
    r.until(lambda: 'alert' in conf())
    r.do('dwm-sound', '--preload')
    r.say(len(os.listdir(CACHE)) == 7, 'sounds that no effect has are forgotten: %d' % len(os.listdir(CACHE)))
    def cross(name):
        x, y, w, h = r.ask('button', name)[:4]
        r.click(x + w - 8, y + 8)
    cross('Charging')
    r.say(r.until(lambda: conf().count('/') and 'alert 100 -' not in conf()) and not r.ask('button', 'Keep'), 'a usual one has no cross')
    r.press('button', 'My song')
    r.until(lambda: conf().count('My song') == 2)
    cross('My song')
    r.say(r.shows('Delete the sound “My song” for good? The usual sound comes back for: Alert, End of the timer.') and os.path.exists(kept), 'the cross asks first')
    r.picture('sound-sure')
    r.press('button', 'Keep')
    r.say(r.until(lambda: not r.ask('button', 'Keep')) and os.path.exists(kept) and conf().count('My song') == 2, 'no: all stays')
    cross('My song')
    r.until(lambda: r.ask('button', 'Delete'))
    r.press('button', 'Delete')
    r.say(r.until(lambda: conf() == '') and sorted(os.listdir(effects.KEPT)) == usual() and os.path.exists(r.home + '/Music/My song.mp3'), 'yes: it is gone from both effects, the file of the user stays: %r' % conf())
    r.say(r.until(lambda: 'My song' not in r.texts()), 'and from the page')
    heard()
    with open(CONF, 'w') as f:
        f.write('alert 30 /gone/away.mp3\ntimer 080 none extra\nusb-in 400 -\nvolume\n\nnonsense 5 /x\n')
    r.say(plays('alert') == [('Alerts', 30, 'Notificationrecieved.mp3')] and plays('timer') == [('Timer', 100, 'Notificationrecieved.mp3')]
          and plays('usb-in') == [('USB Sounds', 80, 'Usbdeviceconnected.mp3')] and effects.playing('usb-in')[0] == 80 and effects.playing('timer')[0] == 100,
          'a file that is gone and lines that make no sense do no harm')
finally:
    r.close()
