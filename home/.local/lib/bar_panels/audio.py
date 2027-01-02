"""Sound and microphone: their state from PulseAudio itself (pulse.py), the lists and changes with pactl."""
import json

from gi.repository import GLib

from .common import out
from .pulse import RECORD, SERVER, SINK, SOURCE, STREAM, Pulse

EFFECTS = ('Volume', 'Notifications', 'Alerts', 'Timer', 'USB Sounds')     # clients of dwm-sound: over in a moment


def volume_icon(volume, muted):
    if muted or volume == 0:
        return 'audio-volume-muted-symbolic'
    return 'audio-volume-%s-symbolic' % ('low' if volume < 34 else 'medium' if volume < 67 else 'high')


class Audio:
    """The volume and the microphone. read() asks for them, on_change() runs when the answer is there; from
    listen() on also after every change, and on_streams() when a program starts or stops to play."""

    def __init__(self, on_change, on_streams=None):
        self.on_change, self.on_streams = on_change, on_streams
        self.queued = self.stopped = self.wanted = self.listening = False
        self.asked = False          # the answer to read() is still to come
        self.has_sink = self.has_mic = self.muted = self.mic_muted = False
        self.volume = self.mic_volume = 0
        self.channels = []          # the volume of each speaker, 65536 is 100 %
        self.news, self.before, self.pulse = False, None, None
        self.connect()

    def connect(self):
        self.pulse = Pulse('Quick settings', self.connected, self.lost, self.changed)
        return False

    def connected(self):
        if self.listening:
            self.pulse.listen(SINK, SOURCE, SERVER, *([STREAM, RECORD] if self.on_streams else []))
        if self.listening or self.wanted:
            self.read()

    def lost(self):
        """PulseAudio has ended, or it does not run. A window that is open tries again shortly, one that only
        waits when it is needed."""
        self.has_sink = self.has_mic = self.asked = False
        GLib.idle_add(self.drop)        # not from inside its own call
        if self.listening:
            GLib.timeout_add_seconds(2, lambda: (self.stopped or self.pulse or self.connect(), False)[1])
        if self.listening or self.wanted:
            self.on_change()

    def drop(self):
        if self.pulse and not self.pulse.ready:
            self.pulse.close()
            self.pulse = None
        return False

    def listen(self):
        """For when the window stands still: what changed since read() is asked for once more."""
        if not self.listening and not self.stopped:
            self.listening = True
            if self.pulse is None:
                self.connect()
            elif self.pulse.ready:
                self.connected()
        return False

    def read(self):
        self.asked = True
        if self.pulse is None:
            self.connect()
        self.wanted = not self.pulse.ready
        if self.pulse.ready:
            self.pulse.ask(SINK, self.sink)
            self.pulse.ask(SOURCE, self.source)

    def sink(self, volume, muted, channels):
        self.before = self.state()
        self.has_sink, self.volume, self.muted = volume is not None, volume or 0, bool(muted)
        if any(channels) or len(channels) != len(self.channels):        # at 0 % the balance is still known from before
            self.channels = channels

    def source(self, volume, muted, _channels):
        self.has_mic, self.mic_volume, self.mic_muted = volume is not None, volume or 0, bool(muted)
        self.asked = False
        if self.news or self.state() != self.before:
            self.news = False
            self.on_change()

    def state(self):
        return self.has_sink, self.volume, self.muted, self.balance(), self.has_mic, self.mic_volume, self.mic_muted

    def balance(self):
        """-100: only the left speaker, 0: both, 100: only the right one; None if there are not two."""
        if len(self.channels) != 2:
            return None
        left, right = self.channels
        return round(100 * (right - left) / max(left, right, 1))

    def levels(self, volume, balance=None):
        """The words for pactl for this volume in percent; each speaker keeps its share, or gets the one of a new balance."""
        if balance is not None:
            shares = min(1, 1 - balance / 100), min(1, 1 + balance / 100)
        else:
            top = max(self.channels, default=0)
            shares = [c / top for c in self.channels] if top and len(set(self.channels)) > 1 else [1]
        return ['%d' % round(volume * 655.36 * share) for share in shares]

    def changed(self, what):
        if what in (STREAM, RECORD):
            self.on_streams()
        elif not self.queued:           # moving the slider brings many
            self.queued = True
            GLib.timeout_add(80, self.settled)

    def settled(self):
        self.queued = False
        if not self.stopped:
            self.news = True            # also another device, with the same volume
            self.read()
        return False

    def stop(self):
        self.stopped = True
        if self.pulse:
            self.pulse.close()
            self.pulse = None

    @staticmethod
    def streams(record=False):
        """What plays now, or what records, program by program: index, name, icon, volume, muted, device."""
        try:
            data = json.loads(out(['pactl', '-f', 'json', 'list', 'source-outputs' if record else 'sink-inputs']) or '[]')
        except ValueError:
            data = []
        found = []
        for s in data:
            about = s.get('properties') or {}
            name = about.get('application.name') or about.get('application.process.binary') or about.get('media.name') or 'Program'
            if name in EFFECTS or about.get('media.name') == 'Peak detect':     # that only shows a level
                continue
            loud = [int(v['value_percent'].rstrip('%')) for v in (s.get('volume') or {}).values()]
            found.append({'index': s['index'], 'name': name, 'icon': about.get('application.icon_name'),
                          'volume': max(loud, default=0), 'muted': bool(s.get('mute')), 'on': s.get('source' if record else 'sink')})
        return found

    @staticmethod
    def sinks():
        try:
            data = json.loads(out(['pactl', '-f', 'json', 'list', 'sinks']) or '[]')
        except ValueError:
            data = []
        default = out(['pactl', 'get-default-sink']).strip()
        res = []
        for s in data:
            ports = {p.get('name'): p for p in s.get('ports') or []}
            port = ports.get(s.get('active_port')) or {}
            # An HDMI output with no screen, or headphones not plugged in, is left out.
            if port.get('availability') == 'not available' and s.get('name') != default:
                continue
            kind = (port.get('type') or '').lower() + ' ' + (port.get('name') or '').lower()
            icon = 'audio-headphones-symbolic' if ('headphone' in kind or 'headset' in kind) \
                else 'audio-speakers-symbolic'
            res.append({'name': s.get('name', ''), 'desc': s.get('description') or s.get('name', ''),
                        'icon': icon, 'index': s.get('index')})
        return res, default

    @staticmethod
    def sources():
        """Microphones and other inputs, without the monitors of the outputs."""
        try:
            data = json.loads(out(['pactl', '-f', 'json', 'list', 'sources']) or '[]')
        except ValueError:
            data = []
        default = out(['pactl', 'get-default-source']).strip()
        res = []
        for s in data:
            name = s.get('name', '')
            if name.endswith('.monitor'):
                continue
            ports = {p.get('name'): p for p in s.get('ports') or []}
            port = ports.get(s.get('active_port')) or {}
            if port.get('availability') == 'not available' and name != default:   # a headset not plugged in
                continue
            kind = (port.get('type') or '').lower() + ' ' + (port.get('name') or '').lower()
            icon = 'audio-headset-symbolic' if 'headset' in kind else 'audio-input-microphone-symbolic'
            res.append({'name': name, 'desc': s.get('description') or name, 'icon': icon})
        return res, default

    @staticmethod
    def use_source(name):
        out(['pactl', 'set-default-source', name])
        for line in out(['pactl', 'list', 'short', 'source-outputs']).splitlines():
            if line.split():
                out(['pactl', 'move-source-output', line.split()[0], name])

    @staticmethod
    def use_sink(name):
        out(['pactl', 'set-default-sink', name])
        for line in out(['pactl', 'list', 'short', 'sink-inputs']).splitlines():
            if line.split():
                out(['pactl', 'move-sink-input', line.split()[0], name])
