"""The Terminal page of the settings window: what bash writes before a command, and when a terminal opens."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Pango    # noqa: E402

from . import colors, desktop, own_prompt, prompt   # noqa: E402
from .common import esc     # noqa: E402
from .ui import margins, set_class, styled, text_label     # noqa: E402

ICONS = {'date': 'x-office-calendar-symbolic', 'time': 'preferences-system-time-symbolic', 'user': 'avatar-default-symbolic',
         'host': 'computer-symbolic', 'flag': 'preferences-desktop-locale-symbolic', 'git': 'network-server-symbolic'}
ABOUT = {'date': 'The day on which the prompt appeared', 'time': 'When the prompt appeared, so you see later when a command ended',
         'user': 'Who you are here. Useful if you also work as root', 'host': 'Useful with ssh, where the terminals of several computers look alike',
         'flag': 'A small Turkish flag', 'git': 'In a folder of git, the branch you are on. * with changes, ↑ commits to send, ↓ commits to fetch'}


class TerminalPage:
    """Part of Settings (settings.py)."""

    def rebuild_terminal(self):
        box, now = self.terminal_box, desktop.load()
        self.clear(box)
        own = now['prompt_form'] == 'own'
        box.pack_start(self.part('Before a command'), False, False, 0)
        self.prompt_example = Gtk.Label(xalign=0)
        self.prompt_example.set_ellipsize(Pango.EllipsizeMode.END)
        field = Gtk.Box()
        field.connect('draw', self.draw_screen)
        field.pack_start(margins(self.prompt_example, 12, 14, 12, 14), True, True, 0)
        box.pack_start(margins(field, 4, 12, 8, 12), False, False, 0)
        self.setting_chips(box, 'utilities-terminal-symbolic', 'Prompt', 'What stands before the place where you type. Put it together from the parts below, or write your own',
                           [('parts', 'Parts'), ('own', 'My own')], now['prompt_form'], self.set_prompt_form)
        if own:
            self.setting_own_prompt(box, now)
        else:
            self.show_prompt(now)
            for name, title in prompt.PARTS.items():
                self.setting_switch(box, ICONS[name], title, ABOUT.get(name), name not in now['prompt_hide'],
                                    lambda on, name=name: (self.set_hidden('prompt_hide', name, not on), self.show_prompt()))
        box.pack_start(self.part('Form'), False, False, 0)
        for key, icon, title, about, options in (
                ('between', 'view-more-horizontal-symbolic', 'Between the parts', 'The sign that keeps them apart', prompt.BETWEEN.items()),
                ('mark', 'go-next-symbolic', 'Mark', 'The last sign before what you type. For root it is always #, as a warning', [(mark, mark) for mark in prompt.MARKS]),
                ('folders', 'folder-symbolic', 'Folders', 'How much of the way to this folder is written. Less leaves more room for commands', prompt.FOLDERS.items()),
                ('lines', 'format-justify-left-symbolic', 'Lines', 'Two: the mark gets a line of its own, and commands begin at the left', [(1, 'One'), (2, 'Two')])):
            if not own or key in ('mark', 'folders'):       # the others are written there
                self.setting_chips(box, icon, title, about, options, now['prompt_' + key], lambda value, key=key: self.set_prompt(key, value))
        self.setting_switch(box, 'dialog-warning-symbolic', 'Red mark after an error', 'The mark turns red when the last command did not succeed, so that you do not miss it', now['prompt_red'],
                            lambda on: desktop.save(prompt_red=on))
        box.pack_start(self.part('When a terminal opens'), False, False, 0)
        self.setting_switch(box, 'dialog-information-symbolic', 'The logo and this computer', 'A new terminal begins with the logo and facts about the computer, written by fastfetch. Off: it begins empty', now['prompt_greeting'],
                            lambda on: desktop.save(prompt_greeting=on))
        box.show_all()

    @staticmethod
    def draw_screen(area, cr):
        """A piece of a terminal, in its colour."""
        w, h, r = area.get_allocated_width(), area.get_allocated_height(), colors.LOOK.radius(6)
        for x, y, turn in ((w - r - 0.5, r + 0.5, -1), (w - r - 0.5, h - r - 0.5, 0), (r + 0.5, h - r - 0.5, 1), (r + 0.5, r + 0.5, 2)):
            cr.arc(x, y, r, turn * 1.5708, (turn + 1) * 1.5708)
        cr.close_path()
        ground = colors.shown(colors.LOOK.settings, 'term_background')
        cr.set_source_rgb(*(int(ground[i:i + 2], 16) / 255 for i in (1, 3, 5)))
        cr.fill_preserve()
        cr.set_source_rgb(*colors.LOOK.rgb('#3a4045'))
        cr.set_line_width(1)
        cr.stroke()

    def set_prompt(self, key, value):
        desktop.save(**{'prompt_' + key: value})
        self.after_click(self.rebuild_terminal)

    def set_prompt_form(self, form):
        now = desktop.load()
        # The first own one is what the parts show now: something to start from.
        self.own_draft = None
        desktop.save(prompt_form=form, prompt_own=now['prompt_own'] or (own_prompt.from_parts(now) if form == 'own' else ''))
        self.after_click(self.rebuild_terminal)

    def show_prompt(self, now=None, make=prompt.example):
        words = []
        for text, colour, ground, bold in make(now or desktop.load()):
            words.append("<span foreground='%s'%s%s>%s</span>" % (colour, " background='%s'" % ground if ground else '',
                                                                 " weight='bold'" if bold else '', esc(text)))
        self.prompt_example.set_markup("<span font_family='Maple Mono, DejaVu Sans Mono' size='small'>%s</span>" % ''.join(words))

    # -------- one's own
    own_draft = None            # what is written but not used yet, when the page is built again

    def setting_own_prompt(self, box, now):
        """A field for it, and buttons that write the parts and colours into it."""
        line = margins(Gtk.Box(spacing=8), 4, 12, 4, 12)
        entry = Gtk.Entry()
        entry.set_max_length(prompt.LONGEST)
        entry.set_tooltip_text('Text and the parts below, or a PS1 of bash')
        entry.set_placeholder_text('Your prompt')
        entry.set_text(now['prompt_own'] if self.own_draft is None else self.own_draft)
        button = styled(Gtk.Button(label='Use'), 'qs-btn')
        line.pack_start(entry, True, True, 0)
        line.pack_start(button, False, False, 0)
        box.pack_start(line, False, False, 0)
        said = margins(text_label(''), 0, 12, 4, 12)
        said.set_ellipsize(Pango.EllipsizeMode.NONE)
        said.set_line_wrap(True)
        written = lambda: dict(desktop.load(), prompt_own=own_prompt.clean(entry.get_text()))

        def show():
            self.show_prompt(written(), own_prompt.example)

        def changed(*_):
            self.own_draft = text = entry.get_text()
            fresh = text != desktop.load()['prompt_own']
            button.set_sensitive(fresh)
            set_class(button, 'primary', fresh)
            set_class(entry, 'error', False)
            said.set_text('')
            self.later('own prompt', show)

        def use(*_):
            wrong = own_prompt.problem(written())
            set_class(entry, 'error', bool(wrong))
            if wrong:
                said.set_markup("<span foreground='#e5646e' size='small'>%s</span>" % esc(wrong))
                return
            new = written()['prompt_own']
            desktop.save(prompt_own=new)
            if new != entry.get_text():         # a line from elsewhere: what was taken of it
                entry.set_text(new)
                entry.set_position(-1)
            changed()

        def insert(words):
            entry.insert_text(words, entry.get_position())
            entry.set_position(entry.get_position() + len(words))
            entry.grab_focus_without_selecting()
        entry.connect('changed', changed)
        entry.connect('activate', use)
        button.connect('clicked', use)
        box.pack_start(said, False, False, 0)
        for title, words in (('Parts', [(label, '{%s}' % word) for word, (label, _) in own_prompt.PARTS.items()] + [('New line', r'\n')]),
                             ('Colours', [(label, '{%s}' % word) for word, (label, _) in own_prompt.INKS.items()] + [('Any', '{#ff8a1f}')])):
            line = margins(Gtk.Box(spacing=6), 2, 12, 2, 12)
            head = text_label("<span foreground='#8a959d'>%s</span>" % title)
            head.set_width_chars(8)
            line.pack_start(head, False, False, 0)
            for label, word in words:
                b = styled(Gtk.Button(label=label), 'qs-link')
                b.set_can_focus(False)          # the place in the field stays
                b.set_tooltip_text(word)
                b.connect('clicked', lambda *_a, word=word: insert(word))
                line.pack_start(b, False, False, 0)
            box.pack_start(line, False, False, 0)
        self.note(box, 'A colour goes before the text it is for. A PS1 from elsewhere can be pasted as it is; commands in $( ) run only in the terminal.')
        changed()
        show()
