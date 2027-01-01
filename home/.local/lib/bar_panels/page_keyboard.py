"""The Keyboard and mouse page of the settings window."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Pango  # noqa: E402

from . import desktop, layout  # noqa: E402
from .devices import KBD_NAMES, kbd_light  # noqa: E402
from .ui import margins, set_class, styled, text_label  # noqa: E402

MOUSE_SWITCHES = (
    ('mouse_flat', 'Same speed always', 'media-playback-pause-symbolic',
     'The pointer goes equally far however fast your hand is, which helps to aim in games. Off: a quick move goes further'),
    ('mouse_natural', 'Natural scrolling', 'object-flip-vertical-symbolic',
     'The page moves the way you turn the wheel, as under a finger on a phone. Off: the other way round, as usual'),
    ('mouse_left', 'Left-handed', 'object-flip-horizontal-symbolic',
     'The buttons change places: the right one clicks, the left one opens menus'),
    ('mouse_middle', 'Left and right is the middle', 'input-mouse-symbolic',
     'Press both buttons at once for a middle click, if the mouse has no button for it. It opens links in a new tab and pastes marked text'),
    ('mouse_hold', 'Scroll with the middle button', 'object-flip-vertical-symbolic',
     'Hold it and move the mouse to scroll, as on a trackball without a wheel'),
)
CAPS_NAMES = [('lock', 'Caps Lock'), ('escape', 'Esc'), ('ctrl', 'Ctrl'), ('off', 'Nothing')]
COMPOSE_NAMES = [('off', 'None'), ('menu', 'Menu'), ('rctrl', 'Right Ctrl'), ('rwin', 'Right Super')]
HELP_SWITCHES = (
    ('key_num', 'Num Lock from the start', 'input-dialpad-symbolic', 'The number pad writes numbers right after the login. Off: it moves the cursor until you press Num Lock'),
    ('key_sticky', 'Keys one after the other', 'preferences-desktop-accessibility-symbolic', 'Press Shift, Ctrl, Alt or Super and let go: it still counts for the next key. So one hand is enough for a shortcut'),
    ('key_pointer', 'Number pad moves the pointer', 'input-dialpad-symbolic', 'While Num Lock is off, the numbers around the 5 move the pointer and the 5 clicks. For a day without a mouse'),
)
ALL = desktop.KEYS + desktop.HELP + ('key_login', 'key_num') + desktop.KEYBOARD + desktop.MOUSE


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
            self.setting_chips(box, 'keyboard-brightness-symbolic', 'Light', 'Behind the keys, so that you can read them in the dark', list(enumerate(names))[:6], level, self.set_kbd)
        self.layout_choice(box, now['key_layout'] or layout.usual())
        if now['key_layout']:
            self.setting_switch(box, 'system-users-symbolic', 'Login screen too', 'It gets this layout as well, from the next login on. '
                                'Off: it stays with %s' % layout.label(layout.usual()), now['key_login'], self.set_login)
            self.note(box, 'Type your password with this layout on the %s.' % (
                'lock screen and the login screen' if now['key_login'] else 'lock screen'))
        self.setting_chips(box, 'caps-lock-key-symbolic', 'Caps Lock key', 'What it does. Esc is handy in vim, Ctrl for shortcuts, Nothing if you only hit it by mistake', CAPS_NAMES, now['key_caps'],
                           lambda what: (self.set_desktop(key_caps=what), self.rebuild_keyboard()))
        self.setting_chips(box, 'accessories-character-map-symbolic', 'Key for signs', "For letters that your keyboard lacks: press this key, then two others one after the other. ' and e make é, o and c make ©", COMPOSE_NAMES, now['key_compose'],
                           lambda what: (self.set_desktop(key_compose=what), self.rebuild_keyboard()))
        self.setting_slider(box, 'alarm-symbolic', 'Repeat after', desktop.LIMITS['repeat_delay'], now['repeat_delay'], '%d ms',
                            lambda v: self.later('repeat', lambda: self.set_desktop(repeat_delay=round(v / 10) * 10)),
                            about='How long you hold a key until it writes again and again. Make it longer if letters often come twice by mistake')
        self.setting_slider(box, 'media-seek-forward-symbolic', 'Repeat speed', desktop.LIMITS['repeat_rate'], now['repeat_rate'],
                            '%d /s', lambda v: self.later('repeat', lambda: self.set_desktop(repeat_rate=round(v))),
                            about='How many letters a second a held key writes. The arrow keys move the cursor as fast')
        for key, name, icon, about in HELP_SWITCHES:
            self.setting_switch(box, icon, name, about, now[key], lambda on, k=key: self.set_desktop(**{k: on}))
        entry = margins(Gtk.Entry(), 4, 12, 4, 44)
        entry.set_placeholder_text('Try the keys here')
        box.pack_start(entry, False, False, 0)

        box.pack_start(self.part('Mouse'), False, False, 0)
        with desktop.Mice() as mice:
            there = bool(mice.ids)
        self.setting_slider(box, 'input-mouse-symbolic', 'Pointer', (0, 100), (now['mouse_speed'] + 1) * 50, '%d %%',
                            lambda v: self.later('mouse', lambda: self.set_desktop(mouse_speed=round(v / 50 - 1, 2))),
                            about='How far it goes when you move the mouse. The login screen uses the same speed')
        for key, name, icon, about in MOUSE_SWITCHES:
            self.setting_switch(box, icon, name, about, now[key], lambda on, k=key: self.set_desktop(**{k: on}))
        if not there:
            self.note(box, 'No mouse is connected. The next one gets these settings.')
        self.keyboard_reset = self.link(box, 'Back to the defaults', self.reset_keyboard)
        box.show_all()
        self.show_keyboard_reset()

    def layout_choice(self, box, current):
        """As setting_choice(), with a search for all layouts there are."""
        is_open = self.opened == 'key_layout'

        def click():
            self.opened, self.layout_error = None if is_open else 'key_layout', ''
            self.rebuild_keyboard()
        outer = self.row(box, 'preferences-desktop-locale-symbolic', 'Layout', layout.label(current), is_open, click,
                         mark='pan-up-symbolic' if is_open else 'pan-down-symbolic',
                         about='Which letter each key writes. A click shows the usual ones and a search for all others')
        if not is_open:
            return
        search, grid = Gtk.Entry(), Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        search.set_placeholder_text('Search all layouts')

        about = Gtk.Box()

        def fill(*_):
            self.clear(grid)
            words = search.get_text().strip()
            if words:
                self.clear(about)
            found = layout.search(words) if words else layout.offered(current)
            for i, (name, text) in enumerate(found):
                b = styled(Gtk.Button(label=text), 'qs-btn')
                b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
                b.set_tooltip_text(text)
                set_class(b, 'primary', name == current)
                b.connect('clicked', lambda *_a, n=name: self.set_layout(n))
                grid.attach(b, i % 3, i // 3, 1, 1)
            if not found:
                grid.attach(text_label("<span foreground='#8a959d'>No layout has this name</span>"), 0, 0, 3, 1)
            grid.show_all()
        search.connect('changed', fill)
        outer.pack_start(search, False, False, 0)
        outer.pack_start(grid, False, False, 0)
        outer.pack_start(about, False, False, 0)
        fill()
        if self.layout_error:
            self.note(about, self.layout_error)
    layout_error = ''

    def set_layout(self, name):
        lacks = '' if name == layout.usual() else layout.cannot_type(name)
        if lacks:                           # nobody could open the lock screen with it
            self.layout_error = '%s has no %s, so perhaps you could not type your password.' % (
                layout.label(name), 'Latin letters' if len(lacks) > 20 else ' '.join(lacks))
            self.rebuild_keyboard()
            return
        self.opened, self.layout_error = None, ''
        if name == layout.usual():          # nothing is left that the login screen could follow
            self.set_desktop(key_layout='', key_login=desktop.DEFAULTS['key_login'])
        else:
            self.set_desktop(key_layout=name)
        self.rebuild_keyboard()

    def set_login(self, on):
        self.set_desktop(key_login=on)
        self.after_click(self.rebuild_keyboard)

    def set_desktop(self, **changes):
        desktop.save(**changes)
        self.show_keyboard_reset()

    def show_keyboard_reset(self):
        now = desktop.load()
        self.keyboard_reset.set_visible(any(now[key] != desktop.DEFAULTS[key] for key in ALL))

    def reset_keyboard(self):
        desktop.save(**{key: desktop.DEFAULTS[key] for key in ALL})
        self.rebuild_keyboard()
