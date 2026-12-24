"""The Keyboard and mouse page of the settings window."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa: E402

from . import desktop  # noqa: E402
from .devices import KBD_NAMES, kbd_light  # noqa: E402
from .ui import margins  # noqa: E402

MOUSE_SWITCHES = (
    ('mouse_flat', 'Same speed always', 'media-playback-pause-symbolic', 'A fast hand does not make the pointer faster'),
    ('mouse_natural', 'Natural scrolling', 'object-flip-vertical-symbolic', 'The page follows the wheel'),
    ('mouse_left', 'Left-handed', 'object-flip-horizontal-symbolic', 'The left and the right button change places'),
)


class KeyboardPage:
    """Part of Settings (settings.py)."""

    def rebuild_keyboard(self):
        box, now = self.keyboard_box, desktop.load()
        self.clear(box)
        box.pack_start(self.part('Keyboard'), False, False, 0)
        light = kbd_light()
        if light:
            _, level, top = light
            level = level if self.kbd_wish is None else self.kbd_wish
            names = KBD_NAMES if top == len(KBD_NAMES) - 1 else ['%d %%' % round(100 * i / top) for i in range(top + 1)]
            self.setting_chips(box, 'keyboard-brightness-symbolic', 'Light', None, list(enumerate(names))[:6], level, self.set_kbd)
        self.setting_slider(box, 'alarm-symbolic', 'Repeat after', desktop.LIMITS['repeat_delay'], now['repeat_delay'], '%d ms',
                            lambda v: self.later('repeat', lambda: self.set_desktop(repeat_delay=round(v / 10) * 10)))
        self.setting_slider(box, 'media-seek-forward-symbolic', 'Repeat speed', desktop.LIMITS['repeat_rate'], now['repeat_rate'],
                            '%d /s', lambda v: self.later('repeat', lambda: self.set_desktop(repeat_rate=round(v))))
        entry = margins(Gtk.Entry(), 4, 12, 4, 44)
        entry.set_placeholder_text('Hold a key down here to try it')
        box.pack_start(entry, False, False, 0)

        box.pack_start(self.part('Mouse'), False, False, 0)
        with desktop.Mice() as mice:
            there = bool(mice.ids)
        self.setting_slider(box, 'input-mouse-symbolic', 'Pointer', (0, 100), (now['mouse_speed'] + 1) * 50, '%d %%',
                            lambda v: self.later('mouse', lambda: self.set_desktop(mouse_speed=round(v / 50 - 1, 2))))
        for key, name, icon, about in MOUSE_SWITCHES:
            self.setting_switch(box, icon, name, about, now[key], lambda on, k=key: self.set_desktop(**{k: on}))
        if not there:
            self.note(box, 'No mouse is connected. The next one gets these settings.')
        self.keyboard_reset = self.link(box, 'Back to the defaults', self.reset_keyboard)
        box.show_all()
        self.show_keyboard_reset()

    def set_desktop(self, **changes):
        desktop.save(**changes)
        self.show_keyboard_reset()

    def show_keyboard_reset(self):
        now = desktop.load()
        self.keyboard_reset.set_visible(any(now[key] != desktop.DEFAULTS[key] for key in desktop.KEYBOARD + desktop.MOUSE))

    def reset_keyboard(self):
        desktop.save(**{key: desktop.DEFAULTS[key] for key in desktop.KEYBOARD + desktop.MOUSE})
        self.rebuild_keyboard()
