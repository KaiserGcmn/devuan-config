"""What the Sound page has only in the settings window: balance, louder than usual, the sound cards, and the programs that play
or record."""
import os
import time

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa: E402

from . import cards, desktop  # noqa: E402
from .audio import Audio, volume_icon  # noqa: E402
from .common import esc, run_async, spawn  # noqa: E402
from .ui import icon_button, margins, set_class, text_label  # noqa: E402

SPEAKERS = ['/usr/share/sounds/alsa/Front_%s.wav' % side for side in ('Left', 'Right')]     # from alsa-utils
AUDIO_LEDS = '/usr/local/bin/audio-leds'        # it listens to PulseAudio, and pauses the players


class MixerPage:
    """Part of Settings (settings.py)."""
    streams_seen = None

    def rebuild_sound(self):
        super().rebuild_sound()
        self.rebuild_output()

    # ---------------------------------------------------------------- the speakers
    def rebuild_output(self):
        box = self.output_box
        self.clear(box)
        balance = self.audio.balance()
        if balance is not None:
            self.balance_scale = self.setting_slider(box, 'audio-speakers-symbolic', 'Balance', (-100, 100), balance, '%d', self.set_balance, step=5,
                                                     about='Moves the sound to the left or to the right. In the middle both sides are equally loud')
            self.balance_scale.add_mark(0, Gtk.PositionType.BOTTOM, None)
        if all(map(os.path.exists, SPEAKERS)):
            self.row(box, 'audio-x-generic-symbolic', 'Test the speakers', 'A voice says left on the left side, then right on the right side', False, self.test_speakers)
        self.setting_switch(box, 'audio-volume-overamplified-symbolic', 'Louder than 100 %', 'The volume can then go up to 150 %, for a film or a call that is '
                            'too quiet. The loudest parts may crackle',
                            desktop.load()['sound_loud'], self.set_loud)
        for card in cards.cards():
            if len(card['ways']) > 1:
                self.setting_choice(box, 'card ' + card['name'], 'audio-card-symbolic', card['title'], card['ways'], card['now'],
                                    lambda way, c=card: cards.use(c['name'], way), self.rebuild_sound, 2,
                                    about='What this sound card is used for. Change it if headphones, a television or a microphone are missing in the lists')
        box.show_all()

    def set_balance(self, value):
        words = self.audio.levels(self.audio.volume, 0 if abs(value) < 5 else value)
        self.later('balance', lambda: spawn(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', *words]))

    def test_speakers(self):
        play = lambda file, then: run_async(['paplay', file], then)
        play(SPEAKERS[0], lambda error: None if error else play(SPEAKERS[1], lambda _error: None))

    def set_loud(self, on):
        desktop.save(sound_loud=on)
        if not on and self.audio.volume > 100:
            spawn(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', *self.audio.levels(100)])
        self.update_audio()

    # ---------------------------------------------------------------- programs
    def streams_changed(self):
        if self.shows('sound'):
            self.later('streams', lambda: self.news('sound', self.rebuild_streams, key='programs'))

    def rebuild_streams(self):
        """The programs that play or record. A slider that is being moved must not be replaced."""
        play, record = Audio.streams(), Audio.streams(record=True)
        sinks = Audio.sinks()[0] if play else []
        seen = [[(s['index'], s['name'], s['on']) for s in some] for some in (play, record)] + [[s['name'] for s in sinks], self.opened]
        if seen == self.streams_seen:
            for kind, some in (('sink-input', play), ('source-output', record)):
                for s in some:
                    self.show_stream(kind, s)
            return
        self.streams_seen, self.stream_lines = seen, {}
        box = self.streams_box
        self.clear(box)
        if not play:
            self.note(box, 'No program plays anything now. Each one that does gets a volume of its own here.')
        for s in play:
            self.stream(box, 'sink-input', s)
            if len(sinks) > 1:
                self.setting_choice(box, 'stream %d' % s['index'], 'audio-speakers-symbolic', 'Where %s plays' % s['name'],
                                    [(k['index'], k['desc']) for k in sinks], s['on'],
                                    lambda sink, i=s['index']: cards.pactl('move-sink-input', str(i), str(sink)), self.rebuild_streams, 2,
                                    about='Sends only this program somewhere else, for example a film to the television')
        if record:
            box.pack_start(self.part('Programs that record'), False, False, 0)
        for s in record:
            self.stream(box, 'source-output', s)
        box.show_all()

    def stream(self, box, kind, s):
        box.pack_start(margins(text_label("<span foreground='#dcdfe3'>%s</span>" % esc(s['name'])), 6, 12, 0, 12), False, False, 0)
        mute = icon_button(self.stream_icon(kind, s), tip='Mute or not')
        mute.connect('clicked', lambda *_a: spawn(['pactl', 'set-%s-mute' % kind, str(s['index']), 'toggle']))
        scale, value, line = self.slider_row(mute, lambda w: self.on_stream(w, kind, s['index']), None)
        self.stream_lines[kind, s['index']] = scale, value, mute
        self.show_stream(kind, s)
        box.pack_start(margins(line, 0, 12, 4, 8), False, False, 0)

    @staticmethod
    def stream_icon(kind, s):
        if kind == 'source-output':
            return 'microphone-sensitivity-muted-symbolic' if s['muted'] else 'audio-input-microphone-symbolic'
        return volume_icon(s['volume'], s['muted'])

    def show_stream(self, kind, s):
        scale, value, mute = self.stream_lines[kind, s['index']]
        if time.monotonic() - self.touched.get((kind, s['index']), 0) > 0.8:
            self.set_scale(scale, min(s['volume'], 100))
            value.set_text('%d %%' % s['volume'])
        mute.image.set_from_icon_name(self.stream_icon(kind, s), Gtk.IconSize.BUTTON)
        set_class(scale, 'muted', s['muted'])

    def on_stream(self, scale, kind, index):
        if self.updating:
            return
        self.touched[kind, index] = time.monotonic()
        v = int(scale.get_value())
        self.stream_lines[kind, index][1].set_text('%d %%' % v)
        self.later('%s %d' % (kind, index), lambda: spawn(['pactl', 'set-%s-volume' % kind, str(index), '%d%%' % v]))

    # ---------------------------------------------------------------- headphones
    def rebuild_pause(self):
        box = self.pause_box
        self.clear(box)
        if os.path.exists(AUDIO_LEDS):
            self.setting_switch(box, 'audio-headphones-symbolic', 'Pause without headphones',
                                'The browser, VLC and other players pause when the headphones are pulled out or lose their connection, so that '
                                'they do not go on from the speakers', desktop.load()['pause_unplugged'],
                                lambda on: desktop.save(pause_unplugged=on))
        box.show_all()
