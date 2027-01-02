"""The effect sounds on the Sound page: a sound and a loudness for each, and sounds of the user."""
import os
import subprocess

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from . import effects  # noqa: E402
from .common import run_async  # noqa: E402
from .power import battery  # noqa: E402
from .ui import set_class, styled  # noqa: E402

SPEAKERS = ['/usr/share/sounds/alsa/Front_%s.wav' % side for side in ('Left', 'Right')]     # from alsa-utils
ROWS = (                # effect, name, icon, when it is heard
    ('volume', 'Volume keys', 'audio-volume-medium-symbolic', 'After each press, so that you hear how loud it is now'),
    ('notification', 'New notification', 'preferences-system-notifications-symbolic', 'When a message appears. Do not disturb keeps it away too'),
    ('alert', 'Alert', 'dialog-warning-symbolic',
     'For what should not be missed, such as a low battery: it is always heard. You can change it, but not switch it off'),
    ('timer', 'End of the timer', 'alarm-symbolic', 'Three times, when the timer in the clock of the bar has run out'),
    ('usb-in', 'Device plugged in', 'media-removable-symbolic', 'When a USB stick, a mouse or something else is connected'),
    ('usb-out', 'Device pulled out', 'media-eject-symbolic', 'When a USB device is disconnected'),
    ('charger-in', 'Charger plugged in', 'battery-good-charging-symbolic', 'When the computer starts to get power'),
    ('charger-out', 'Charger pulled out', 'battery-good-symbolic', 'When it runs on battery again. It also tells you about a loose cable'))


class EffectsPage:
    """Part of Settings (settings.py)."""
    sample = effect_error = None

    def rebuild_effects(self):
        box = self.effects_box
        self.clear(box)
        self.part_note(box, 'Short sounds that the desktop plays. Click one to choose another sound, to add a file of your own, or to make it louder '
                       'or quieter.')
        for effect, name, icon, about in ROWS:
            if battery() or not effect.startswith('charger'):
                self.effect_row(box, effect, name, icon, about)
        if all(map(os.path.exists, SPEAKERS)):
            self.row(box, 'audio-x-generic-symbolic', 'Test the speakers', 'A voice says left on the left side, then right on the right side', False, self.test_speakers)
        box.show_all()

    def effect_row(self, box, effect, name, icon, about):
        key = 'effect ' + effect
        is_open = self.opened == key
        loud, now = effects.playing(effect)

        def click():
            self.opened, self.effect_error, self.sure = None if is_open else key, None, None
            self.rebuild_effects()
        outer = self.row(box, icon, name, effects.title(now) if now else 'No sound', is_open, click,
                         mark='pan-up-symbolic' if is_open else 'pan-down-symbolic', about=about)
        if not is_open:
            return
        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        silent = [] if effect == 'alert' else [None]
        for i, file in enumerate([*silent, *effects.sounds()]):
            b = self.sound_button(effects.title(file) if file else 'No sound', lambda f=file: self.choose_effect(effect, f))
            set_class(b, 'primary', file == now)
            if file and effects.removable(file):
                b = self.with_cross(b, 'Delete this sound', lambda f=file: self.ask_sound(f))
            grid.attach(b, i % 3, i // 3, 1, 1)
        count = len(grid.get_children())
        grid.attach(self.sound_button('Add a sound…', lambda: self.add_effect(effect)), count % 3, count // 3, 1, 1)
        outer.pack_start(grid, False, False, 0)
        if self.sure in effects.sounds():
            self.sure_line(outer, self.sure)
        if now:
            self.setting_slider(outer, 'audio-volume-high-symbolic', 'Loudness', (30 if effect == 'alert' else 5, 100), loud, '%d %%',
                                lambda v: self.later(key, lambda: (effects.choose(effect, loud=v), self.play_effect(effect))), step=5)
        if self.effect_error:
            self.note(outer, self.effect_error)

    def ask_sound(self, file):
        self.sure = file
        self.after_click(self.rebuild_effects)

    def sure_line(self, outer, file):
        """Deleting is for good, so it is asked first, with what else would change."""
        names = [name for effect, name, _icon, _about in ROWS if effect in effects.users(file)]
        self.note(outer, 'Delete the sound “%s” for good?%s' % (effects.title(file), ' The usual sound comes back for: %s.' % ', '.join(names) if names else ''))

        def answer(delete):
            self.sure = None
            if delete:
                effects.remove(file)
            self.after_click(self.rebuild_effects)
        self.actions(outer, [('Delete', True, lambda: answer(True)), ('Keep', False, lambda: answer(False))])

    @staticmethod
    def sound_button(label, act):
        b = styled(Gtk.Button(label=label), 'qs-btn')
        b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
        b.connect('clicked', lambda *_: act())
        return b

    def choose_effect(self, effect, file):
        self.effect_error = self.sure = None
        effects.choose(effect, file or effects.NONE)
        self.play_effect(effect)
        self.after_click(self.rebuild_effects)

    def play_effect(self, effect):
        """Let it be heard as it will be, instead of the one before."""
        if self.sample and self.sample.poll() is None:
            self.sample.terminate()
            self.sample.wait()
        self.sample = subprocess.Popen(['dwm-sound', effect])

    def add_effect(self, effect):
        def kept(file):
            if file:
                self.choose_effect(effect, file)
            else:
                self.effect_error = 'There is no sound in this file.'
                self.rebuild_effects()
        kinds = Gtk.FileFilter()
        kinds.set_name('Sounds')
        kinds.add_mime_type('audio/*')
        self.choose_file('Sound for the effect (the first 10 seconds)', 'Use', GLib.UserDirectory.DIRECTORY_MUSIC, lambda file: effects.keep(file, kept),
                         kinds, '/usr/share/sounds')

    def test_speakers(self):
        play = lambda file, then: run_async(['paplay', file], then)
        play(SPEAKERS[0], lambda error: None if error else play(SPEAKERS[1], lambda _error: None))
