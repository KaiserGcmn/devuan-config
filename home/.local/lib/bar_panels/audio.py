"""Sound and microphone: PulseAudio through pactl."""
import json
import re
import sys

from gi.repository import Gio, GLib

from .common import out


EFFECTS = ('Volume', 'Notifications', 'Alerts', 'USB Sounds')      # clients of dwm-sound: over in a moment


def volume_icon(volume, muted):
    if muted or volume == 0:
        return 'audio-volume-muted-symbolic'
    return 'audio-volume-%s-symbolic' % ('low' if volume < 34 else 'medium' if volume < 67 else 'high')


class Audio:
    """PulseAudio through pactl. on_change runs after server events, debounced."""

    def __init__(self, on_change, on_streams=None):
        self.on_change, self.on_streams = on_change, on_streams
        self.queued = False
        self.proc = None
        self.read()
        self.subscribe()

    def read(self):
        m = re.search(r'(\d+)%', out(['pactl', 'get-sink-volume', '@DEFAULT_SINK@']))
        self.has_sink = m is not None
        self.volume = int(m.group(1)) if m else 0
        self.muted = 'yes' in out(['pactl', 'get-sink-mute', '@DEFAULT_SINK@'])
        mic = out(['pactl', 'get-source-mute', '@DEFAULT_SOURCE@'])
        self.has_mic = bool(mic)
        self.mic_muted = 'yes' in mic
        m = re.search(r'(\d+)%', out(['pactl', 'get-source-volume', '@DEFAULT_SOURCE@'])) if mic else None
        self.mic_volume = int(m.group(1)) if m else 0

    def subscribe(self):
        try:
            self.proc = Gio.Subprocess.new(['pactl', 'subscribe'], Gio.SubprocessFlags.STDOUT_PIPE)
        except GLib.Error as e:
            print('quick-settings: pactl subscribe: %s' % e.message, file=sys.stderr)
            return
        stream = Gio.DataInputStream.new(self.proc.get_stdout_pipe())
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_line)

    def on_line(self, stream, res):
        try:
            line = stream.read_line_finish_utf8(res)[0]
        except GLib.Error:
            line = None
        if line is None:     # pactl ended (PulseAudio restarted): listen again shortly
            GLib.timeout_add_seconds(2, lambda: (self.subscribe(), False)[1])
            return
        if self.on_streams and ' on sink-input ' in line:
            self.on_streams()
        if (' on sink ' in line or ' on source ' in line or ' on server' in line) and not self.queued:
            self.queued = True
            GLib.timeout_add(80, self.changed)
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self.on_line)

    def changed(self):
        self.queued = False
        self.read()
        self.on_change()
        return False

    def stop(self):
        if self.proc is not None:
            self.proc.force_exit()

    @staticmethod
    def streams():
        """What plays now, program by program: index, name, icon, volume, muted."""
        try:
            data = json.loads(out(['pactl', '-f', 'json', 'list', 'sink-inputs']) or '[]')
        except ValueError:
            data = []
        found = []
        for s in data:
            about = s.get('properties') or {}
            name = about.get('application.name') or about.get('application.process.binary') or about.get('media.name') or 'Program'
            if name in EFFECTS:
                continue
            loud = [int(v['value_percent'].rstrip('%')) for v in (s.get('volume') or {}).values()]
            found.append({'index': s['index'], 'name': name, 'icon': about.get('application.icon_name'),
                          'volume': max(loud, default=0), 'muted': bool(s.get('mute'))})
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
                        'icon': icon})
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
