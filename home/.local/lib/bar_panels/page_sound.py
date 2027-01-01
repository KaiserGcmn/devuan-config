"""The pages for sound output and input, and the sliders on the main page."""
import time

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa: E402

from .audio import Audio, volume_icon  # noqa: E402
from . import desktop  # noqa: E402
from .common import spawn  # noqa: E402
from .ui import set_class  # noqa: E402


class SoundPages:
    """Part of Pages (pages.py)."""

    def update_audio(self):
        a = self.audio
        self.mute_btn.image.set_from_icon_name(volume_icon(a.volume, a.muted), Gtk.IconSize.BUTTON)
        self.mute_btn.set_tooltip_text('Unmute' if a.muted else 'Mute')
        top = desktop.loudest()
        if self.vol_scale.get_adjustment().get_upper() != top:
            self.updating = True
            self.vol_scale.set_range(0, top)
            self.updating = False
        if time.monotonic() - self.touched['volume'] > 0.8:
            self.set_scale(self.vol_scale, min(a.volume, top))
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
            spawn(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', *self.audio.levels(v)])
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
            self.row(box, s['icon'], s['desc'], 'In use' if here else 'Click to use it' if self.BIG else None, False,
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
            self.row(box, s['icon'], s['desc'], 'In use' if here else 'Click to use it' if self.BIG else None, False,
                     lambda n=s['name']: self.use_source(n), bold=here,
                     mark='object-select-symbolic' if here else None)
        box.show_all()
        self.fit()

    def use_source(self, name):
        Audio.use_source(name)
        self.rebuild_input()

    def use_sink(self, name):
        Audio.use_sink(name)
        self.rebuild_sound()
