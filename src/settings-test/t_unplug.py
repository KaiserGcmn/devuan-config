"""Music and videos pause when the headphones go (audio-leds): with a PulseAudio that only plays its part, so that plugs can
be pulled and Bluetooth can break off, and with players on a bus of their own.   AUDIO_LEDS=/file tries another version."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
PROGRAM = os.environ.get('AUDIO_LEDS') or '/usr/local/bin/audio-leds'
home = tempfile.mkdtemp(prefix='unplug-test-')
running, stops = [], []
PACTL = '''#!/bin/sh
echo x >>%(home)s/asked
# "subscribe" says what the test writes, "-f json list cards" and so on is a file, and nothing is muted
case "$*" in
    subscribe) exec tail -n +1 -s 0.01 -f %(home)s/events ;;
    "-f json list "*) [ -e %(home)s/down ] && exit 1; exec cat "%(home)s/$4" ;;
    "-f json info") [ -e %(home)s/down ] && exit 1; exec cat %(home)s/info ;;
    get-*) echo "Mute: no" ;;
esac
'''
PLAYER = '''
import json, os, sys, time
from gi.repository import Gio, GLib
name, tabs, hangs = sys.argv[1], int(sys.argv[2]), sys.argv[3] == 'hangs'
XML = '<node><interface name="org.mpris.MediaPlayer2.Player"><method name="Pause"/><method name="Stop"/><property name="PlaybackStatus" type="s" access="read"/></interface></node>'
left, paused = [tabs], [False]      # tabs that play; is the one that is shown paused
def call(conn, sender, path, iface, method, args, reply):
    if hangs: time.sleep(60)
    if method == 'Pause':
        if not paused[0]: left[0] = max(0, left[0] - 1)
        paused[0] = True; print('pause', time.monotonic(), flush=True)
        if tabs > 1:            # PulseAudio hears the others
            with open(os.environ['HOME'] + '/sink-inputs', 'w') as f: json.dump([{'index': 90 + i, 'sink': 3, 'corked': i >= left[0], 'properties': {'application.process.id': str(os.getpid())}} for i in range(tabs)], f)
    else:
        print('stop', time.monotonic(), flush=True); paused[0] = not left[0]
    reply.return_value(None)
def get(*_): return GLib.Variant('s', 'Paused' if paused[0] else 'Playing')
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
bus.register_object('/org/mpris/MediaPlayer2', Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], call, get, None)
Gio.bus_own_name_on_connection(bus, 'org.mpris.MediaPlayer2.' + name, 0, lambda *_: print('up', flush=True), None)
GLib.MainLoop().run()
'''
env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home, XDG_RUNTIME_DIR=home)


def say(good, text):
    print('ok ' if good else 'BAD', text, flush=True)


def until(test, seconds=3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.01)
    return False


# ---- what PulseAudio would say; taken from this computer, and from its documentation for Bluetooth
LAPTOP, EARS = 'alsa_card.pci-0000_00_1f.3', 'bluez_card.11_22_33_44_55_66'


class Sound:
    def __init__(self):
        self.plug, self.bluetooth, self.usb, self.default, self.playing = False, None, False, 'speaker', []
        self.tell()

    def outputs(self):
        """name: (number, module, port)"""
        found = {'headphones' if self.plug else 'speaker': (3, 6, '[Out] Headphones' if self.plug else '[Out] Speaker')}
        if self.bluetooth and self.bluetooth != 'leaving':
            found['bluetooth'] = 20 + (self.bluetooth == 'call'), 24, 'headphone-output' if self.bluetooth == 'music' else 'headset-output'
        if self.usb:
            found['usb'] = 30, 28, 'analog-output'
        return found

    def tell(self, *events):
        port = lambda kind, there: {'type': kind, 'availability': there}
        cards = [{'name': LAPTOP, 'owner_module': '6', 'ports': {
            '[Out] HDMI1': port('HDMI', 'not available'), '[Out] Speaker': port('Speaker', 'availability unknown'),
            '[In] Mic1': port('Mic', 'availability unknown'), '[Out] Headphones': port('Headphones', 'available' if self.plug else 'not available')}}]
        if self.bluetooth:
            cards.append({'name': EARS, 'owner_module': '24', 'ports': {
                'headphone-output': port('Headphones', 'available'), 'headset-input': port('Headset', 'available')}})
        if self.usb:
            cards.append({'name': 'alsa_card.usb-Maker_DAC-00', 'owner_module': '28', 'ports': {'analog-output': port('Analog', 'availability unknown')}})
        outputs = self.outputs()
        default = self.default if self.default in outputs else next(iter(outputs))
        for name, data in (('cards', cards), ('info', {'default_sink_name': default}),
                           ('sinks', [{'index': n, 'name': name, 'owner_module': module, 'active_port': active} for name, (n, module, active) in outputs.items()]),
                           ('sink-inputs', [{'index': 50 + i, 'sink': outputs[where][0], 'corked': corked, 'properties': {}}
                                            for i, (where, corked) in enumerate(self.playing) if where in outputs])):
            with open('%s/%s.new' % (home, name), 'w') as f:
                json.dump(data, f)
            os.replace('%s/%s.new' % (home, name), '%s/%s' % (home, name))
        with open(home + '/events', 'a') as f:
            f.write(''.join("Event '%s' on %s #1\n" % event for event in events))

    def change(self, *events, **what):
        self.__dict__.update(what)
        self.tell(*(events or (('change', 'card'), ('remove', 'sink'), ('new', 'sink'), ('change', 'server'))))
        time.sleep(0.12)            # nobody plugs in and out faster than that


def player(name='test.instance1', tabs=1, hangs=False):
    p = subprocess.Popen([sys.executable, '-c', PLAYER, name, str(tabs), 'hangs' if hangs else 'answers'], env=env, stdout=subprocess.PIPE, text=True)
    running.append(p)
    p.stdout.readline()
    os.set_blocking(p.stdout.fileno(), False)
    return p


def pauses(p):
    """The times of its pauses since the last call."""
    lines = list(iter(p.stdout.readline, ''))
    stops.extend(p for line in lines if line.startswith('stop'))
    return [float(line.split()[1]) for line in lines if line.startswith('pause')]


def quiet(p, text):
    time.sleep(0.35)
    got = pauses(p)
    say(not got, text)


def program():
    p = subprocess.Popen([home + '/audio-leds'], env=env, stderr=open(home + '/said', 'a'))
    running.append(p)
    time.sleep(0.5)
    return p


try:
    bus = subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--address=unix:path=%s/bus' % home, '--print-address=1'], stdout=subprocess.PIPE, text=True, env=env)
    running.append(bus)
    env['DBUS_SESSION_BUS_ADDRESS'] = bus.stdout.readline().strip()
    with open(home + '/pactl', 'w') as f:
        f.write(PACTL % {'home': home})
    for led in ('mute', 'micmute'):
        with open('%s/%s' % (home, led), 'w') as f:
            f.write('1\n')
    with open(PROGRAM) as f:
        text = f.read().replace('/usr/bin/pactl', home + '/pactl').replace('/sys/class/leds/platform::micmute/brightness', home + '/micmute').replace(
            '/sys/class/leds/platform::mute/brightness', home + '/mute')
    with open(home + '/audio-leds', 'w') as f:
        f.write(text)
    for name in ('pactl', 'audio-leds'):
        os.chmod('%s/%s' % (home, name), 0o755)
    sound = Sound()
    sound.plug, sound.default = True, 'headphones'
    sound.tell()
    p = player()
    leds = program()
    say(open(home + '/mute').read() == '0\n', 'the mute lights are kept as before')
    leds.terminate(), leds.wait(5)
    os.remove(home + '/mute'), os.remove(home + '/micmute')
    leds = program()
    say(not open(home + '/said').read() and leds.poll() is None, 'a computer without such lights: nothing is missed')
    quiet(p, 'nothing is paused at the start')

    sound.playing = [('headphones', False)]
    sound.change(('new', 'sink-input'))
    quiet(p, 'nor when something starts to play')
    began = time.monotonic()
    sound.change(plug=False, default='speaker')
    until(lambda: False, 0.3)
    got = pauses(p)
    say(len(got) == 1, 'the plug is pulled: paused%s' % (' after %d ms' % (1000 * (got[0] - began)) if got else ''))
    sound.change(plug=True, default='headphones')
    quiet(p, 'plugged in again: it does not go on by itself, and is not paused')
    sound.change(('change', 'server'), ('change', 'sink-input'), default='bluetooth', bluetooth='music', playing=[('bluetooth', False)])
    sound.change(plug=False)
    quiet(p, 'pulled while another output is used')

    sound.change(bluetooth='call')
    quiet(p, 'a headset goes to its mode for calls')
    sound.change(bluetooth='music')
    quiet(p, 'and back')
    sound.change(bluetooth=None)
    until(lambda: False, 0.3)
    say(len(pauses(p)) == 1, 'Bluetooth breaks off: paused')
    sound.change(bluetooth='music', default='bluetooth')
    sound.change(bluetooth='leaving')            # the music is moved to the speakers, and the card goes only then
    until(lambda: False, 0.3)
    first = len(pauses(p))
    sound.change(bluetooth=None)
    until(lambda: False, 0.3)
    say((first, len(pauses(p))) == (1, 0), 'Bluetooth is switched off, its output goes before the card: paused at once, and once')
    sound.change(bluetooth='music', default='bluetooth')
    sound.change(('change', 'server'), ('change', 'sink-input'), default='speaker', playing=[('speaker', False)])
    quiet(p, 'the speaker is chosen while the headset is still there')
    sound.change(bluetooth=None)
    quiet(p, 'the unused headset goes')
    sound.change(bluetooth='music', default='speaker', playing=[('bluetooth', False)])
    sound.change(('change', 'sink-input'))
    sound.change(bluetooth=None)
    until(lambda: False, 0.3)
    say(len(pauses(p)) == 1, 'only one program played in the headset (pavucontrol): paused')
    sound.change(bluetooth='music', playing=[('bluetooth', True)])
    sound.change(('change', 'sink-input'))
    sound.change(bluetooth=None, playing=[])
    quiet(p, 'nothing was heard in it')
    sound.change(usb=True, default='usb')
    sound.change(usb=False, default='speaker')
    until(lambda: False, 0.3)
    say(len(pauses(p)) == 1, 'a USB headset is unplugged: paused')

    asked = lambda: len(open(home + '/asked').readlines())
    before = asked()
    for _ in range(20):
        sound.tell(('new', 'sink-input'), ('change', 'sink-input'), ('remove', 'sink-input'))
        time.sleep(0.02)
    time.sleep(0.2)
    say(asked() == before, 'without headphones it does not care what the programs play')
    sound.change(plug=True, default='headphones', playing=[('headphones', False)])
    for _ in range(40):
        sound.tell(('change', 'sink'))
    quiet(p, 'the volume is changed')
    open(home + '/down', 'w').close()
    sound.change(('remove', 'sink'), ('remove', 'card'))
    quiet(p, 'PulseAudio goes away')
    subprocess.run(['pkill', '-f', 'tail -n .* -f %s/events' % home])
    os.remove(home + '/down')
    time.sleep(2.6)
    quiet(p, 'and is there again')
    sound.change(plug=False, default='speaker')
    until(lambda: False, 0.3)
    say(len(pauses(p)) == 1, 'after that it still works')

    tabs, stuck, other = player('firefox.instance_1_2', 3), player('stuck', hangs=True), player('vlc')
    sound.change(plug=True, default='headphones')
    began = time.monotonic()
    sound.change(plug=False, default='speaker')
    until(lambda: False, 2.5)
    got, second = pauses(tabs), pauses(other)
    say(len(got) >= 3 and got[2] - began < 1.2 and len(second) >= 1 and second[0] - began < 0.3, 'a browser with three tabs: all paused, a player that hangs keeps nobody waiting: %d, %s ms' % (
        len(got), [round(1000 * (t - began)) for t in got]))
    say(set(stops) == {tabs}, 'only the browser is told to stop, no film goes back to its beginning')
    stuck.kill()
    time.sleep(1.5)
    pauses(p), pauses(other)
    with open(home + '/desktop.json', 'w') as f:
        f.write('{"pause_unplugged": false}')
    sound.change(plug=True, default='headphones')
    sound.change(plug=False, default='speaker')
    quiet(p, 'switched off in the settings')
    with open(home + '/desktop.json', 'w') as f:
        f.write('nonsense')
    sound.change(plug=True, default='headphones')
    sound.change(plug=False, default='speaker')
    until(lambda: False, 0.5)
    say(len(pauses(p)) >= 1, 'a damaged file of settings is the usual')
    leds.terminate()
    say(leds.wait(5) == 0, 'it ends cleanly')
    said = open(home + '/said').read().strip()
    say(not said.replace('works again', '').replace('audio-leds: headphones:', '').strip() or 'Traceback' not in said, 'what it said: %s' % (said or 'nothing'))
finally:
    for one in reversed(running):
        one.kill()
        one.wait()
    subprocess.run(['pkill', '-f', 'tail -n .* -f %s/events' % home])
    shutil.rmtree(home, ignore_errors=True)
