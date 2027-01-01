"""The Display page of the settings window: night light, the size of the picture, of the letters and of the pointer, and a
second screen."""
import sys
import time

from gi.repository import GLib

from . import desktop, lettering, screens
from .common import spawn

SMALLEST = 1024, 700    # sizes below are of no use for a desktop
LETTERS = (90, 'Small'), (100, 'Normal'), (110, 'Large'), (125, 'Larger')
TERMINAL = 8, 18        # points
TRY_FOR = 15            # seconds: a picture that cannot be seen goes back by itself


class DisplayPage:
    """Part of Settings (settings.py)."""
    trial = None                    # (words of xrandr that go back, end, what to keep)

    def rebuild_display(self):
        box = self.display_box
        self.clear(box)
        if self.trial:
            self.trial_line = self.row(box, 'video-display-symbolic', 'Keep this picture?', ' ', True, lambda: None)
            self.actions(self.trial_line, [('Keep', True, self.keep_picture), ('Go back', False, self.old_picture)])
            self.count_trial()
        if self.night is not None:
            self.setting_switch(box, 'weather-clear-night-symbolic', 'Night light',
                                'Less blue and more orange light, which is easier on the eyes in the evening. It ends when you log out', self.night,
                                lambda on: self.update_night(on))
            low, high = desktop.LIMITS['warmth']
            self.setting_slider(box, 'weather-clear-symbolic', 'Colour', (low, high), desktop.load()['warmth'], '%d K',
                                self.set_warmth, about='How strong the night light is: to the left it is more orange, to the right closer to daylight')
            self.setting_hours(box, 'night_hours', 'Night light by itself', 'It comes on and goes off at the hours you choose. You can still switch it in between', [20, 7], self.rebuild_display)
        self.setting_choice(box, 'off', 'video-single-display-symbolic', 'Screen off when nobody is here', desktop.OFF_AFTER, desktop.load()['screen_off'],
                            lambda minutes: desktop.save(screen_off=minutes), self.rebuild_display,
                            about='It goes dark after this time without a key or the pointer, and the next touch brings it back. This does not lock the '
                                  'computer; for that see Lock, shut down')
        try:
            found = screens.read()
        except (OSError, screens.Failed) as e:
            print('settings: %s' % e, file=sys.stderr)
            self.note(box, 'The screens cannot be read: %s' % e)
            found = []
        if len(found) > 1:
            first, other = found[:2]
            box.pack_start(self.part('Second screen'), False, False, 0)
            self.setting_choice(box, 'way', 'video-joined-displays-symbolic', self.screen_name(other), screens.WAYS,
                                screens.way_now(first, other),
                                lambda way: self.try_picture(found, screens.way_words(first, other, way)),
                                self.rebuild_display,
                                about='Choose the side where it stands on your desk: there the pointer crosses over. The same picture is for a '
                                      'projector')
        for s in found:
            if s['size'] is None:
                continue
            box.pack_start(self.part(self.screen_name(s)), False, False, 0)
            sizes = [(size, size.replace('x', ' × ')) for size in s['modes']
                     if size == s['size'] or all(int(n) >= least for n, least in zip(size.split('x'), SMALLEST))]
            self.setting_choice(box, 'size ' + s['id'], 'view-fullscreen-symbolic', 'Size', sizes, s['size'],
                                lambda size, s=s: self.try_mode(found, s, size, None), self.rebuild_display, 4,
                                about='Points of the picture, across and down. The most are the sharpest, fewer make everything bigger. It goes '
                                      'back by itself if you do not keep it')
            rates = [(rate, '%g Hz' % round(float(rate), 1)) for rate in s['modes'][s['size']]]
            if len(rates) > 1:
                self.setting_choice(box, 'rate ' + s['id'], 'view-refresh-symbolic', 'Pictures a second', rates, s['rate'],
                                    lambda rate, s=s: self.try_mode(found, s, s['size'], rate), self.rebuild_display, 4,
                                    about='How often the screen shows a new picture. More looks smoother when something moves')
            self.setting_choice(box, 'turn ' + s['id'], 'object-rotate-right-symbolic', 'Turned', screens.TURNS, s['turn'],
                                lambda turn, s=s: self.try_turn(found, s, turn), self.rebuild_display, 4,
                                about='For a screen that stands on its side or hangs upside down')
            if s['range'] and not self.built_in(s):
                self.setting_choice(box, 'range ' + s['id'], 'preferences-color-symbolic', 'Black and white', screens.RANGES, s['range'],
                                    lambda value, s=s: self.set_range(s, value), self.rebuild_display,
                                    about='For a television. Choose Full if black looks grey, Television if dark parts are lost in black')
        self.letters(box)
        box.show_all()

    def letters(self, box):
        now, change = desktop.load(), lambda **what: (desktop.save(**what), self.rebuild_display())
        box.pack_start(self.part('Text and pointer'), False, False, 0)
        self.setting_chips(box, 'preferences-desktop-font-symbolic', 'Text', 'Letters in windows and menus. Some open programs follow only when they start again', LETTERS, now['text_scale'],
                           lambda v: change(text_scale=v))
        self.setting_slider(box, 'utilities-terminal-symbolic', 'Terminal text', TERMINAL, now['terminal_size'] or lettering.terminal_size(),
                            '%d pt', self.set_terminal,
                            about='Letters in terminals that you open from now on. In an open one Ctrl + and Ctrl − change them')
        sizes, usual = lettering.pointer_sizes(), lettering.default_pointer()
        if len(sizes) > 1:
            # A size is only a name: the pictures of a theme can be bigger than it says.
            names = {usual: 'Usual', **({max(sizes): 'Big'} if len(sizes) == 2 and max(sizes) > usual else {})}
            self.setting_chips(box, 'input-mouse-symbolic', 'Pointer', 'Bigger is easier to find. Some open programs follow only when '
                               'they start again', [(0 if s == usual else s, names.get(s, str(s))) for s in sizes[:6]],
                               now['pointer_size'], lambda v: change(pointer_size=v))

    def set_terminal(self, points):
        size = round(points)
        self.later('terminal', lambda: desktop.save(terminal_size=0 if size == lettering.terminal_size() else size))

    @staticmethod
    def built_in(s):
        return s['name'].startswith(('eDP', 'LVDS', 'DSI'))

    def screen_name(self, s):
        return 'Built-in screen' if self.built_in(s) else 'Screen on %s' % s['name']

    def set_warmth(self, kelvin):
        def use():
            desktop.save(warmth=round(kelvin / 50) * 50)
            if self.night:
                super(DisplayPage, self).update_night(True)
        self.later('warmth', use)

    # ---------------------------------------------------------------- try a picture before it is kept
    def try_mode(self, found, s, size, rate):
        words = screens.mode_words(s, size, rate)
        if [size, words[-1]] != [s['size'], s['rate']]:
            self.try_picture(found, words, {s['id']: self.wish(size, words[-1], s['turn'])})

    def try_turn(self, found, s, turn):
        if turn != s['turn']:
            self.try_picture(found, screens.turn_words(s, turn), {s['id']: self.wish(s['size'], s['rate'], turn)})

    @staticmethod
    def wish(size, rate, turn):
        return [size, rate] + ([turn] if turn != 'normal' else [])

    @staticmethod
    def set_range(s, value):
        """The picture stays there, so nothing has to go back by itself."""
        try:
            screens.xrandr(*screens.range_words(s, value))
        except (OSError, screens.Failed) as e:
            print('settings: %s' % e, file=sys.stderr)
            return
        ranges = {key: v for key, v in desktop.load()['screen_range'].items() if key != s['id']}
        desktop.save(screen_range={**ranges, **({s['id']: value} if value != 'Automatic' else {})})

    def try_picture(self, found, words, keep=None):
        back = self.trial[0] if self.trial else screens.as_now(found)
        kept = {**(self.trial[2] if self.trial else {}), **(keep or {})}
        try:
            screens.xrandr(*words)
        except (OSError, screens.Failed) as e:
            print('settings: %s' % e, file=sys.stderr)
            return
        if not self.trial:
            GLib.timeout_add(500, self.count_trial)
        self.trial = back, time.monotonic() + TRY_FOR, kept
        spawn(['dwm-wallpaper', 'resume'])

    def count_trial(self):
        if not self.trial:
            return False
        left = self.trial[1] - time.monotonic()
        if left <= 0:
            self.old_picture()
            return False
        try:
            about = self.trial_line.get_children()[0].get_children()[1].get_children()[1]
            about.set_markup("<span foreground='#8a959d' size='small'>The old one comes back in %d s</span>" % (left + 0.99))
        except (AttributeError, IndexError):    # another page is shown
            pass
        return True

    def keep_picture(self):
        kept, self.trial = self.trial[2], None
        if kept:
            desktop.save(screens={**desktop.load()['screens'], **kept})
        self.rebuild_display()

    def old_picture(self):
        back, self.trial = self.trial[0], None
        try:
            screens.xrandr(*back)
        except (OSError, screens.Failed) as e:
            print('settings: %s' % e, file=sys.stderr)
        spawn(['dwm-wallpaper', 'resume'])
        if self.shows('display'):
            self.rebuild_display()
