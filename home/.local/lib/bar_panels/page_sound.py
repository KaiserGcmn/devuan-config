"""The pages for sound output and input, and the sliders on the main page."""
import os
import time

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa: E402

from .audio import Audio, volume_icon  # noqa: E402
from . import desktop  # noqa: E402
from .common import esc, run_async, spawn  # noqa: E402
from .ui import icon_button, margins, set_class, text_label  # noqa: E402

SPEAKERS = ['/usr/share/sounds/alsa/Front_%s.wav' % side for side in ('Left', 'Right')]     # from alsa-utils
SOUNDS = (      # client of dwm-sound, name, about
    ('Volume', 'Volume keys', None),
    ('Notifications', 'Notifications', 'Alerts, such as a low battery, are always heard'),
    ('USB Sounds', 'Charger and USB devices', 'When something is plugged in or pulled out'),
)


class SoundPages:
    """Part of Pages (pages.py)."""
    streams_seen = None

    def update_audio(self):
        a = self.audio
        self.mute_btn.image.set_from_icon_name(volume_icon(a.volume, a.muted), Gtk.IconSize.BUTTON)
        self.mute_btn.set_tooltip_text('Unmute' if a.muted else 'Mute')
        if time.monotonic() - self.touched['volume'] > 0.8:
            self.set_scale(self.vol_scale, min(a.volume, 100))
        self.vol_value.set_text('%d %%' % a.volume)
        self.vol_scale.set_sensitive(a.has_sink)
        set_class(self.vol_scale, 'muted', a.muted)
        if a.mic_muted:
            icon = 'microphone-sensitivity-muted-symbolic'
        else:
            icon = 'microphone-sensitivity-%s-symbolic' % (
                'low' if a.mic_volume < 34 else 'medium' if a.mic_volume < 67 else 'high')
        self.mic_btn.image.set_from_icon_name(icon, Gtk.IconSize.BUTTON)
        self.mic_btn.set_tooltip_text('Unmute the microphone' if a.mic_muted else 'Mute the microphone')
        if time.monotonic() - self.touched['mic'] > 0.8:
            self.set_scale(self.mic_scale, min(a.mic_volume, 100))
        self.mic_value.set_text('%d %%' % a.mic_volume)
        self.mic_scale.set_sensitive(a.has_mic)
        set_class(self.mic_scale, 'muted', a.mic_muted)
        self.mic_btn.set_sensitive(a.has_mic)

    def audio_changed(self):
        self.update_audio()
        self.update_tiles()
        if self.shows('sound'):
            self.rebuild_sound()
        if self.shows('input'):
            self.rebuild_input()

    def toggle_mic(self):
        spawn(['pactl', 'set-source-mute', '@DEFAULT_SOURCE@', 'toggle'])

    def on_mic_volume(self, scale):
        if self.updating:
            return
        self.touched['mic'] = time.monotonic()
        v = int(scale.get_value())
        self.mic_value.set_text('%d %%' % v)

        def apply():
            spawn(['pactl', 'set-source-volume', '@DEFAULT_SOURCE@', '%d%%' % v])
            if self.audio.mic_muted and v > 0:
                spawn(['pactl', 'set-source-mute', '@DEFAULT_SOURCE@', '0'])
        self.later('mic', apply)

    def on_volume(self, scale):
        if self.updating:
            return
        self.touched['volume'] = time.monotonic()
        v = int(scale.get_value())
        self.vol_value.set_text('%d %%' % v)

        def apply():
            spawn(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', '%d%%' % v])
            if self.audio.muted and v > 0:
                spawn(['pactl', 'set-sink-mute', '@DEFAULT_SINK@', '0'])
        self.later('volume', apply)

    def rebuild_sound(self):
        box = self.sound_box
        self.clear(box)
        sinks, default = Audio.sinks()
        if not sinks:
            self.note(box, 'No sound outputs.')
        for s in sinks:
            here = s['name'] == default
            self.row(box, s['icon'], s['desc'], 'In use' if here else None, False,
                     lambda n=s['name']: self.use_sink(n), bold=here, mark='object-select-symbolic' if here else None)
        box.show_all()
        self.fit()

    def rebuild_input(self):
        box = self.input_box
        self.clear(box)
        sources, default = Audio.sources()
        if not sources:
            self.note(box, 'No microphones.')
        for s in sources:
            here = s['name'] == default
            self.row(box, s['icon'], s['desc'], 'In use' if here else None, False,
                     lambda n=s['name']: self.use_source(n), bold=here,
                     mark='object-select-symbolic' if here else None)
        box.show_all()
        self.fit()

    # ---------------------------------------------------------------- only in the settings window
    def streams_changed(self):
        if self.shows('sound'):
            self.later('streams', self.rebuild_streams)

    def rebuild_streams(self):
        """The programs that play. A slider that is being moved must not be replaced."""
        found = Audio.streams()
        seen = [(s['index'], s['name']) for s in found]
        if seen == self.streams_seen:
            for s in found:
                scale, value, mute = self.stream_lines[s['index']]
                if time.monotonic() - self.touched.get(s['index'], 0) > 0.8:
                    self.set_scale(scale, min(s['volume'], 100))
                    value.set_text('%d %%' % s['volume'])
                mute.image.set_from_icon_name(volume_icon(s['volume'], s['muted']), Gtk.IconSize.BUTTON)
                set_class(scale, 'muted', s['muted'])
            return
        self.streams_seen, self.stream_lines = seen, {}
        box = self.streams_box
        self.clear(box)
        if not found:
            self.note(box, 'No program plays anything now.')
        for s in found:
            index = str(s['index'])
            box.pack_start(margins(text_label("<span foreground='#dcdfe3'>%s</span>" % esc(s['name'])), 6, 12, 0, 12), False, False, 0)
            mute = icon_button(volume_icon(s['volume'], s['muted']), tip='Mute or not')
            mute.connect('clicked', lambda *_a, i=index: spawn(['pactl', 'set-sink-input-mute', i, 'toggle']))
            scale, value, line = self.slider_row(mute, lambda w, i=s['index']: self.on_stream(w, i), None)
            self.stream_lines[s['index']] = scale, value, mute
            self.set_scale(scale, min(s['volume'], 100))
            value.set_text('%d %%' % s['volume'])
            set_class(scale, 'muted', s['muted'])
            box.pack_start(margins(line, 0, 12, 4, 8), False, False, 0)
        box.show_all()

    def on_stream(self, scale, index):
        if self.updating:
            return
        self.touched[index] = time.monotonic()
        v = int(scale.get_value())
        self.stream_lines[index][1].set_text('%d %%' % v)
        self.later('stream %d' % index, lambda: spawn(['pactl', 'set-sink-input-volume', str(index), '%d%%' % v]))

    def rebuild_effects(self):
        box = self.effects_box
        self.clear(box)
        for client, name, about in SOUNDS:
            self.setting_switch(box, 'audio-speakers-symbolic', name, about, desktop.sound_on(client),
                                lambda on, c=client: desktop.set_sound(c, on))
        if all(map(os.path.exists, SPEAKERS)):
            self.row(box, 'audio-x-generic-symbolic', 'Test the speakers', 'A voice says left, then right', False, self.test_speakers)
        box.show_all()

    def test_speakers(self):
        play = lambda file, then: run_async(['paplay', file], then)
        play(SPEAKERS[0], lambda error: None if error else play(SPEAKERS[1], lambda _error: None))

    def use_source(self, name):
        Audio.use_source(name)
        self.rebuild_input()

    def use_sink(self, name):
        Audio.use_sink(name)
        self.rebuild_sound()
