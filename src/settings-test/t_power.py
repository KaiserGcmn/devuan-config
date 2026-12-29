"""power-mode with stand-ins for TLP, the brightness and the wallpaper: what Ultra saver changes and puts
back; the names in the panel and in the battery warnings. Nothing of this computer is changed."""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
LIB = os.environ.get('LIB') or os.path.expanduser('~/.local')
SESSION = os.environ.get('SESSION') or '/usr/local/bin/dwm-session'
home = tempfile.mkdtemp(prefix='power-test-')
STATE = home + '/state'
os.environ.update(XDG_STATE_HOME=STATE, XDG_CONFIG_HOME=home)
STANDINS = {
    'sudo': 'shift 2; echo "tlp $*" >>{0}/calls; [ ! -e {0}/broken ] || {{ echo "no way" >&2; exit 1; }}\n'
            'case $1 in start) rm -f {0}/manual;; ac) echo 0 >{0}/manual;; bat) echo 1 >{0}/manual;; esac\n'
            '[ -e {0}/stuck ] && exit; case "$*" in ac*9999999) echo 0 >{0}/no_turbo; echo 5100000 >{0}/clock/scaling_max_freq;; bat) echo 1 >{0}/no_turbo;;\n'
            '*) cat {0}/ac-turbo >{0}/no_turbo; cat {0}/ac-clock >{0}/clock/scaling_max_freq;; esac',
    'brightnessctl': 'f={0}/light; m=1000; for a; do case $a in --device=*) f={0}/leds/x::kbd_backlight/brightness; m=3;; esac; done\n'
                     'for last; do :; done\n'
                     'case "$*" in *" get") cat $f;; *" max") echo $m;; *" set "*) case $last in *%) echo $((m * ${{last%%%}} / 100));; *) echo $last;; esac >$f;; esac',
    'dwm-wallpaper': 'case $1 in status) cat {0}/plays;; stop) echo "Playing: nothing" >{0}/plays;; start) echo "Playing: /a.mp4" >{0}/plays; sleep 5 & ;; esac\n'     # the player stays
                     '[ $1 = status ] || echo "wallpaper $1" >>{0}/calls',
    'dunstify': 'for a; do last=$a; done; echo "says $last" >>{0}/calls',
}


def say(good, text):
    print('ok ' if good else 'BAD', text)


def put(name, text):
    os.makedirs(os.path.dirname('%s/%s' % (home, name)), exist_ok=True)
    with open('%s/%s' % (home, name), 'w') as f:
        f.write(text)


def get(name):
    try:
        with open('%s/%s' % (home, name)) as f:
            return f.read().strip()
    except FileNotFoundError:
        return ''


def mode(*words):
    put('calls', '')
    done = subprocess.run([home + '/bin/power-mode', *words], capture_output=True, text=True,
                          env={'PATH': home + '/bin:/usr/bin:/bin', 'HOME': home, 'XDG_STATE_HOME': STATE, 'DISPLAY': ':99'})
    return done.stdout.strip(), done.stderr.strip(), done.returncode


def login():
    """What the wallpaper lines of dwm-session do."""
    with open(SESSION) as f:
        text = f.read()
    lines = text[text.index('# The wallpaper first'):text.index('# Keep the login screen')]
    put('calls', '')
    done = subprocess.run(['sh', '-uc', 'state=%s/dwm-session; start() { "$@"; }\n%s' % (STATE, lines)], capture_output=True, text=True,
                          env={'PATH': home + '/bin:/usr/bin:/bin', 'HOME': home, 'XDG_STATE_HOME': STATE, 'DISPLAY': ':99'})
    return get('calls') + done.stderr


def desk():
    return get('light'), get('leds/x::kbd_backlight/brightness'), get('plays')


try:
    for name, text in STANDINS.items():
        put('bin/' + name, '#!/bin/bash\n' + text.format(home) + '\n')
    with open(LIB + '/bin/power-mode') as f:
        text = f.read()
    for old, new in (('/run/tlp/manual_mode', home + '/manual'), ('/sys/class/power_supply', home + '/supply'),
                     ('/sys/class/leds', home + '/leds'), ('/sys/devices/system/cpu/intel_pstate/no_turbo', home + '/no_turbo'),
                     ('/sys/devices/system/cpu/cpu0/cpufreq', home + '/clock')):
        assert old in text
        text = text.replace(old, new)
    put('bin/power-mode', text)
    for name in os.listdir(home + '/bin'):
        os.chmod('%s/bin/%s' % (home, name), 0o755)
    put('light', '900'), put('leds/x::kbd_backlight/brightness', '2'), put('plays', 'Playing: /a.mp4\n'), put('no_turbo', '1')
    put('clock/cpuinfo_max_freq', '5100000'), put('clock/scaling_max_freq', '3000000'), put('ac-turbo', '0'), put('ac-clock', '3000000')
    put('supply/ADP1/type', 'Mains'), put('supply/ADP1/online', '0')
    normal, low = ('900', '2', 'Playing: /a.mp4'), ('250', '0', 'Playing: nothing')

    say(mode('ultra') == ('', '', 0) and desk() == low and mode()[0] == 'ultra', 'ultra: dim, keys dark, black wallpaper')
    mode('ultra')
    say(desk() == low and 'light=900' in get('state/power-mode-ultra'), 'ultra twice: how it was is kept')
    say(mode('auto') == ('', '', 0) and desk() == normal and mode()[0] == 'auto' and not get('state/power-mode-ultra'), 'auto: everything back')
    mode('saver'), mode('ultra')
    say(mode('charged')[0] == 'saver' and desk() == normal, 'charger: back to the mode before it')
    say(mode('charged')[0] == 'saver' and not get('calls'), 'charger without ultra: nothing happens')
    put('light', '100'), put('plays', 'Playing: nothing (plain black)\n')
    mode('ultra')
    say(get('light') == '100' and 'wallpaper' not in get('calls'), 'a darker screen and no wallpaper stay')
    mode('saver')
    say(get('light') == '100' and mode()[0] == 'saver' and 'wallpaper' not in get('calls'), 'and afterwards too')
    put('plays', 'Playing: still picture, no player needed\n')
    mode('ultra')
    black = get('calls')
    mode('saver')
    say('wallpaper stop' in black and 'wallpaper start' in get('calls'), 'a still picture goes black and comes back')

    mode('ultra')
    began = time.monotonic()
    mode('charged')
    began = time.monotonic() - began
    say(began < 2, 'whoever ends it does not wait for the player (%.1f s)' % began)

    put('light', '900'), put('plays', 'Playing: /a.mp4\n')
    mode('auto'), mode('ultra')
    os.remove(home + '/manual'), put('light', '1000'), put('plays', 'Playing: nothing\n')       # a restart
    say(login() == 'wallpaper stop', 'login on battery: black at once, no picture before it')
    mode('restore')
    say(mode()[0] == 'ultra' and get('light') == '250' and 'light=900' in get('state/power-mode-ultra'), 'restart on battery: ultra again')
    os.remove(home + '/manual'), put('supply/ADP1/online', '1')
    say(login() == 'wallpaper first' and mode('at-login')[0] == 'auto', 'login on the charger: the picture')
    mode('restore')
    say(mode()[0] == 'auto' and desk() == normal and get('state/power-mode') == 'auto', 'restart on the charger: over')
    put('supply/ADP1/online', '0')
    say(login() == 'wallpaper first', 'login without Ultra saver: the picture')
    put('supply/ADP1/online', '1')

    mode('turbo')
    say(mode('unplugged')[0] == 'auto' == get('state/power-mode'), 'unplugging ends Turbo')
    others = [mode(name) and mode('unplugged')[0] for name in ('performance', 'saver', 'auto')]
    say(others == ['performance', 'saver', 'auto'], 'and no other mode: %s' % others)
    mode('turbo'), mode('restore')
    say(mode()[0] == 'turbo', 'Turbo: only the desktop starts again, it stays')
    os.remove(home + '/manual'), put('no_turbo', '0'), put('clock/scaling_max_freq', '3000000')
    first = mode('at-login')[0]
    mode('restore')
    say(first == mode()[0] == get('state/power-mode') == 'auto', 'Turbo: over after a restart')
    mode('turbo'), put('supply/ADP1/online', '0'), mode('restore')
    say(mode()[0] == 'auto', 'Turbo: unplugged at the login screen, over')
    put('supply/ADP1/online', '1')
    mode('turbo'), mode('ultra')
    say(mode('charged')[0] == 'auto', 'Ultra saver does not bring Turbo back')

    order = []
    for _ in range(4):
        mode('next')
        order.append(mode()[0])
    say(order == ['performance', 'saver', 'auto', 'performance'], 'Super+P leaves out Turbo and Ultra saver: %s' % order)
    mode('turbo'), mode('next')
    say(mode()[0] == 'auto', 'Super+P ends Turbo')
    put('ac-turbo', '1'), put('ac-clock', '5100000')        # another computer: Performance has no turbo at all
    seen = [mode(name) and mode()[0] for name in ('performance', 'turbo', 'saver', 'performance')]
    say(seen == ['performance', 'turbo', 'saver', 'performance'], 'the same where Performance has no turbo: %s' % seen)
    put('ac-turbo', '0'), put('ac-clock', '3000000'), put('stuck', ''), put('no_turbo', '1')
    out = mode('turbo')
    say(out[2] == 2 and mode()[0] == 'performance' == get('state/power-mode'), 'turbo that does not turn on is Performance')
    seen = [mode('next') and mode()[0] for _ in range(2)]
    say(seen == ['saver', 'auto'], 'and Super+P goes on: %s' % seen)
    os.remove(home + '/stuck'), mode('auto')
    mode('ultra'), mode('next')
    say(mode()[0] == 'auto' and desk() == normal, 'Super+P ends it')
    put('broken', ''), mode('auto')
    out = mode('ultra')
    say(out[2] == 1 and 'no way' in out[1] and desk() == normal and not get('state/power-mode-ultra'), 'TLP refuses: nothing is dimmed')
    os.remove(home + '/broken')

    sys.path.insert(0, LIB + '/lib')
    from bar_panels import power
    power.TLP_MANUAL, power.NO_TURBO, power.CLOCK = home + '/manual', home + '/no_turbo', home + '/clock'
    seen = [mode(name) and power.power_mode() for name in ('performance', 'turbo', 'saver', 'auto')]
    say(seen == ['performance', 'turbo', 'saver', 'auto'], 'the panel tells them apart: %s' % seen)
    from bar_panels import page_power
    tile, went = type('Tile', (), {'power_busy': None, 'power_failed': None, 'set_power_mode': lambda self, new: went.append(new)})(), []
    for name in power.POWER_ORDER:
        mode(name), page_power.PowerPages.cycle_power(tile)
    say(went == ['performance', 'saver', 'auto', 'auto', 'auto'], 'a click on the tile does the same: %s' % went)
    mode('ultra')
    say(power.power_mode() == 'ultra' and power.POWER['ultra'][0] == 'Ultra saver', 'the panel knows it')
    loader = importlib.machinery.SourceFileLoader('alerts', os.environ.get('ALERTS') or (LIB + '/root/battery-alerts' if os.path.exists(LIB + '/root') else '/usr/local/bin/battery-alerts'))
    alerts = importlib.util.module_from_spec(importlib.util.spec_from_loader('alerts', loader))
    loader.exec_module(alerts)
    os.environ['PATH'] = home + '/bin:' + os.environ['PATH']
    for name, text in (('manual_mode', '1'), ('last_pwr', '0')):
        put('tlp/' + name, text)
    alerts.tlp_mode.__defaults__ = (0, Path(home + '/tlp'))
    alerts.TURBO, alerts.CLOCK = ((Path(home + '/no_turbo'), '0'),), Path(home + '/clock')
    put('tlp/manual_mode', '0')
    seen = [mode(name) and alerts.tlp_mode(True)[0] for name in ('performance', 'turbo')]
    say(seen == ['Performance (Auto is off)', 'Turbo (Auto is off)'], 'so do the battery notifications: %s' % seen)
    put('tlp/manual_mode', '1'), mode('auto'), mode('ultra')
    say(alerts.tlp_mode(False)[0] == 'Ultra saver (Auto is off)', 'unplugging names it')
    state = {'percent': 15, 'status': 'Discharging', 'online': False, 'limit': 100, 'now': 600, 'full': 4000, 'rate': 1200}
    show = alerts.Notifier(icons=Path(home))

    def shown(kind, **new):
        put('calls', '')
        show.show(kind, dict(state, **new))
        return [line[5:] for line in get('calls').splitlines() if line.startswith('says')][-1]
    say(shown('low') == 'Connect the charger · 30 min left', 'low battery in ultra: no advice to turn it on')
    os.remove(home + '/tlp/manual_mode')
    text = shown('charge', status='Charging', online=True)
    say('Ultra saver ended, Performance' in text and mode()[0] == 'auto' and desk() == normal, 'the charger ends it: %s' % text)
    say(shown('low') == 'Connect the charger or use Ultra saver · 30 min left', 'low battery: Ultra saver is named')
    say(shown('low', online=True) == 'Charger too weak · 30 min left', 'weak charger: as before')
    alerts.TLP_STATE = Path(home + '/tlp')
    os.symlink(home + '/manual', home + '/tlp/manual_mode'), put('tlp/last_pwr', '1')
    mode('turbo')
    text = shown('discharge')
    say(text == '30 min left · Turbo ended, Power saver' and mode()[0] == 'auto', 'unplugging ends it: %s' % text)
    text = shown('discharge')
    say(text == '30 min left · Power saver', 'Auto: as before: %s' % text)
    mode('performance')
    text = shown('discharge')
    say('Performance (Auto is off)' in text and mode()[0] == 'performance', 'Performance stays: %s' % text)
finally:
    shutil.rmtree(home)
