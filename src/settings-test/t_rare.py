"""What seldom happens and went wrong once (2027-01-02): a program that is gone, a full disk, a helper that starts again.
No window and no screen; what the modules ask is pretended."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types

sys.dont_write_bytecode = True
LIB = os.environ.get('LIB') or os.path.expanduser('~/.local')
REAL, home = os.path.expanduser('~'), tempfile.mkdtemp(prefix='settings-rare-')
for name, folder in (('HOME', ''), ('XDG_CONFIG_HOME', '/config'), ('XDG_CACHE_HOME', '/cache'), ('XDG_STATE_HOME', '/state'), ('XDG_DATA_HOME', '/data'),
                     ('XDG_RUNTIME_DIR', '/run'), ('LOGIN_SCREEN_FOLDER', '')):
    os.makedirs(home + folder, exist_ok=True)
    os.environ[name] = home + folder
os.environ.pop('DISPLAY', None)
sys.path.insert(0, LIB + '/lib')
import gi  # noqa: E402
gi.require_version('NM', '1.0')
from gi.repository import GLib, NM  # noqa: E402
from bar_panels import audio, autostart, clock, computer, hours, network, own_prompt, papers, prompt, saved  # noqa: E402


def say(good, text):
    print('ok ' if good else 'BAD', text)


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)
    os.chmod(path, mode)


def spin(ms):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


try:
    # -------- programs that start with the session
    entry = '[Desktop Entry]\nType=Application\nName=%s\nExec=%s\n%s'
    write(home + '/bin/mine', '#!/bin/sh\necho "$1" >>%s/started\n' % home, 0o755)
    for number, name, words, more in ((1, 'gone', 'no-such-program-at-all', ''), (2, 'gnome', home + '/bin/mine gnome', 'OnlyShowIn=GNOME;\n'),
                                      (3, 'good', home + '/bin/mine good', '')):
        write('%s/%d.desktop' % (autostart.FOLDER, number), entry % (name, words, more))
    autostart.add_command('~/bin/mine tilde')
    write(home + '/run/dwm-session.pid', '77\n')
    say([(name, on) for _, name, _, on in autostart.entries()] == [('gone', None), ('good', True), ('mine', True)], 'the list tells which program is not installed')
    autostart.run()
    spin(500)
    with open(home + '/started') as f:
        say(sorted(f.read().split()) == ['good', 'tilde'], 'one that is gone does not hold up the others, and ~ is understood')

    # -------- a prompt from elsewhere
    bad = [r'$(/usr/bin/touch %s/A)', r'$(echo x >%s/B)', r'\044(/usr/bin/touch %s/C)', r'\140/usr/bin/touch %s/D\140']
    for form in bad:
        wish = dict(prompt.DEFAULTS, prompt_form='own', prompt_own=form % home)
        own_prompt.problem(wish), own_prompt.example(wish)
    say(not set('ABCD') & set(os.listdir(home)), 'commands in a prompt do nothing in the settings')
    say(own_prompt.clean('\ue0b0 \\w') == '\ue0b0 \\w' and prompt.valid('prompt_own', '\ue0b0 \\w'), 'the signs of the terminal letters stay in it')
    say(''.join(p[0] for p in own_prompt.example(dict(prompt.DEFAULTS, prompt_form='own', prompt_own='{time} {folder} {mark} '))).strip() != '', 'the usual words are still drawn')

    # -------- wallpapers
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=red:s=64x40', '-frames:v', '1', home + '/plain.png'], check=True)
    for name in ('car%20drift.png', 'without', '100%.png'):
        shutil.copy(home + '/plain.png', home + '/' + name)
    write(home + '/words', 'nothing to see')
    write(papers.KEPT + '/.new-old.mp4', 'x'), write(papers.KEPT + '/.new-now.mp4', 'x')
    real, papers.time = papers.time, types.SimpleNamespace(time=lambda: time.time() + 3000)
    names = [os.path.basename(papers.keep(home + '/' + name) or '-') for name in ('car%20drift.png', 'without', '100%.png', 'words')]
    say(names == ['car_20drift.png', 'without.png', '100%.png', '-'], 'pictures with a %% in the name or without an ending: %s' % names)
    young = sorted(n for n in os.listdir(papers.KEPT) if n.startswith('.'))
    papers.time = types.SimpleNamespace(time=lambda: time.time() + 4000)
    papers.keep(home + '/plain.png')
    say(len(young) == 2 and not [n for n in os.listdir(papers.KEPT) if n.startswith('.')], 'what a shutdown cut off goes after an hour')
    papers.time = real

    # -------- by the clock
    hours.desktop.load = lambda: {'lid': 'lock', 'night_hours': [0, 0], 'quiet_hours': [0, 0]}
    hours.Lid.hold = lambda self, on: None
    did = []
    hours.Hours.switch = staticmethod(lambda name, on: did.append(name))
    hours.Hours(), hours.Hours()
    once = did[:]
    write(home + '/run/dwm-session.pid', '78\n')
    hours.Hours()
    say(once == ['night', 'quiet'] and did[2:] == ['night'], 'a new session gets its night light again: %s' % did)

    # -------- the timer on a full disk
    rung, full = [], lambda data: (_ for _ in ()).throw(OSError(28, 'No space left on device'))
    write(clock.CLOCK, json.dumps({'timer': {'length': 60, 'end': time.time() - 1, 'left': 60}, 'stopwatch': {'since': None, 'before': 0}}))
    clock.spawn, kept, clock.write_clock = rung.append, clock.write_clock, full
    clock.TimerAlarm.check(types.SimpleNamespace(source=0, arm=lambda: None))
    clock.write_clock = kept
    say(len(rung) == 2, 'the timer rings also when its file cannot be written')

    # -------- PulseAudio starts again
    made = []

    class Pulse:
        ready = False

        def __init__(self, _name, connected, lost, changed):
            made.append(self)
        close = listen = ask = lambda self, *a: None
    audio.Pulse = Pulse
    a = audio.Audio(lambda: None)
    a.listening = True
    timers = []
    audio.GLib = types.SimpleNamespace(idle_add=lambda f: None, timeout_add_seconds=lambda s, f: timers.append(f))
    a.lost()
    say(timers[0]() is False, 'no timer goes on for ever after PulseAudio started again')
    audio.GLib = GLib

    # -------- NetworkManager
    class Thing:
        """A device or a connection in use: it remembers what it was asked to tell."""
        def __init__(self, vpn=False):
            self.told, self.vpn = [], vpn

        def connect(self, signal, _call):
            self.told.append(signal)

        def get_vpn(self):
            return self.vpn
    net = network.Network.__new__(network.Network)
    net.watched, first, vpn = set(), Thing(), Thing(True)
    net.wired_devices, net.wifi_devices = lambda managed=True: [], lambda: [first]
    net.client = types.SimpleNamespace(get_active_connections=lambda: [vpn, Thing()])
    net.watch(), net.watch()
    second = Thing()
    net.wifi_devices = lambda: [second]
    net.watch()
    say(len(first.told) == 4 and first.told == second.told and vpn.told == ['state-changed'], 'the devices of a new NetworkManager are followed too, and a VPN')

    con, gone = NM.SimpleConnection.new(), []
    used = types.SimpleNamespace(get_connection=lambda: types.SimpleNamespace(delete_async=lambda _c, _f: gone.append(1)), connect=lambda *a: None,
                                 get_state=lambda: NM.ActiveConnectionState.DEACTIVATED, get_state_reason=lambda: NM.ActiveConnectionStateReason.NO_SECRETS)
    net.client = types.SimpleNamespace(add_and_activate_connection_async=lambda con, dev, _p, _c, f: f(net.client, None), add_and_activate_connection_finish=lambda _r: used)
    net.profile, form, said = lambda dev, form: con, {}, []
    net.add(None, form, said.append)
    one = len(gone)
    net.add(None, form, said.append)
    say((one, len(gone)) == (0, 1) and len(said) == 2 and 'password' in said[0], 'a second try takes the place of the network that did not connect')

    # a change that NetworkManager refuses is not shown as done
    ip6, about = NM.SettingIP6Config.new(), NM.SettingConnection.new()
    ip6.set_property('method', 'manual')
    ip6.add_address(NM.IPAddress.new(10, 'fd00::5', 64))
    con.add_setting(ip6), con.add_setting(about)
    sent = []
    net.commit = lambda con, new, done, again: sent.append(new)
    net.choose(con, 'ipv6', False, None)
    say(saved.Saved.choices(con)['ipv6'] and not saved.Saved.choices(sent[0])['ipv6'] and not sent[0].get_setting_ip6_config().get_num_addresses(),
        'a saved network changes only when NetworkManager has taken the change')

    # -------- the SSD is not asked each time
    lines, asked = {'name': 'nvme', 'temp1_input': '40000'}, []
    computer.os = types.SimpleNamespace(listdir=lambda _p: ['hwmon0'], path=os.path)
    computer.first_line = lambda path: asked.append(os.path.basename(path)) or lines[os.path.basename(path)]
    say(computer.heat() == [('SSD', 40.0)] and computer.heat(slow=False) == [] and asked.count('temp1_input') == 1, 'the temperature of the SSD only when it is wanted')
finally:
    shutil.rmtree(home)
