"""The Time and language page of the settings window, and the name of the computer on the page About."""
import os
import re
import time

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Pango  # noqa: E402

from . import clockwork  # noqa: E402
from .common import run_async  # noqa: E402
from .ui import set_class, styled, text_label  # noqa: E402


class ClockPage:
    """Part of Settings (settings.py)."""
    admin_busy = None               # what root's helper does now: timezone or hostname
    admin_error = None              # (timezone or hostname, why it failed)

    def rebuild_clock(self):
        box = self.clock_box
        self.clear(box)
        box.pack_start(self.part('Time'), False, False, 0)
        right = clockwork.right()
        if right:
            self.fact(box, 'Clock', right)
        self.zone_choice(box)
        self.row(box, 'x-office-calendar-symbolic', 'How the bar writes them', 'Opens the page Bar: form of the date, seconds, and where both stand', False, lambda: self.go('bar'))
        known = clockwork.languages()
        if len(known) > 1:
            self.language_choices(box, known)
        box.show_all()

    def zone_choice(self, box):
        """A search for a town or a country."""
        now, is_open = clockwork.zone(), self.opened == 'zone'

        def click():
            self.opened, self.admin_error = None if is_open else 'zone', None
            self.rebuild_clock()
        outer = self.row(box, 'preferences-system-time-symbolic', 'Time zone', 'Asking for your password…' if self.admin_busy == 'timezone' else
                         '%s, %s' % (clockwork.town(now), time.strftime('UTC%z')), is_open, click,
                         mark='pan-up-symbolic' if is_open else 'pan-down-symbolic',
                         about='The region that the clock follows, with its summer time. It counts for the whole computer and needs your password')
        if not is_open:
            return
        search, grid = Gtk.Entry(), Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        search.set_placeholder_text('Search a town or a country')

        def fill(*_):
            self.clear(grid)
            words = search.get_text().strip()
            found = clockwork.find_zones(words)
            for i, (name, label) in enumerate(found):
                b = styled(Gtk.Button(label=label), 'qs-btn')
                b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
                b.set_tooltip_text(name)
                set_class(b, 'primary', name == now)
                b.connect('clicked', lambda *_a, n=name: self.admin('timezone', n, self.rebuild_clock))
                grid.attach(b, i % 3, i // 3, 1, 1)
            if words and not found:
                grid.attach(text_label("<span foreground='#8a959d'>No town has this name</span>"), 0, 0, 3, 1)
            grid.show_all()
        search.connect('changed', fill)
        outer.pack_start(search, False, False, 0)
        outer.pack_start(grid, False, False, 0)
        if self.admin_error and self.admin_error[0] == 'timezone':
            self.note(outer, self.admin_error[1])
        self.note(outer, 'Programs that are open may keep the old one until they start again.')

    def admin(self, what, value, rebuild):
        """Root's part; polkit asks for the password in a window of its own."""
        if self.admin_busy:
            return
        self.admin_busy, self.admin_error = what, None
        self.set_focus(None)

        def done(error):
            self.admin_busy = None
            if error:
                # pkexec: 126 and 127 are "not allowed" and "closed"
                gone = re.search(r'dismissed|Not authorized', error)
                self.admin_error = what, 'Not changed: it needs your password.' if gone else 'Not changed: %s' % error
            else:
                self.opened = None
                time.tzset()
            if self.running and self.shows('clock' if what == 'timezone' else 'about'):
                rebuild()
        run_async(['pkexec', clockwork.ADMIN, what, value], done)
        rebuild()

    # ---------------------------------------------------------------- languages
    def language_choices(self, box, known):
        box.pack_start(self.part('Language'), False, False, 0)
        language, formats = clockwork.chosen_language()
        system = clockwork.system_language()
        options = [('', 'As the system: %s' % dict(known).get(system, system))] + [one for one in known if one[0] != system]
        self.setting_choice(box, 'language', 'preferences-desktop-locale-symbolic', 'Programs speak', options, language,
                            lambda name: clockwork.choose_language(name, formats), self.rebuild_clock, 2, None if language else 'As the system',
                            about='Menus and messages of programs that know the language. The desktop itself speaks English')
        options = [('', 'As the language'), *known]
        self.setting_choice(box, 'formats', 'x-office-calendar-symbolic', 'Dates, money and paper as in', options, formats,
                            lambda name: clockwork.choose_language(language, name), self.rebuild_clock, 2,
                            about='How programs write dates, numbers and money, and the size of the paper when they print')
        self.note(box, 'Both count from the next login on.')

    # ---------------------------------------------------------------- the name of the computer
    def rebuild_name(self):
        box, name = self.name_box, clockwork.computer_name()
        self.clear(box)
        is_open = self.opened == 'name'

        def click():
            self.opened, self.admin_error = None if is_open else 'name', None
            self.set_focus(None)
            self.rebuild_name()
        later = '' if name == os.uname().nodename else ' from the next start on'
        outer = self.row(box, 'computer-symbolic', 'Name of this computer', 'Asking for your password…' if self.admin_busy == 'hostname' else
                         name + later, is_open, click,
                         about='How other devices in the network see it, and what the terminal shows. It needs your password and counts from the next '
                               'start on')
        if is_open:
            entry = Gtk.Entry()
            entry.set_text(name)
            entry.set_placeholder_text('Name')
            entry.set_max_length(63)

            def save(*_):
                wish = entry.get_text().strip()
                if not re.fullmatch(r'[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?', wish):
                    self.admin_error = 'hostname', 'Letters, digits and - inside, without spaces.'
                    self.set_focus(None)
                    self.rebuild_name()
                elif wish != name:
                    self.admin('hostname', wish, self.rebuild_name)
                else:
                    click()
            entry.connect('activate', save)
            error = self.admin_error[1] if self.admin_error and self.admin_error[0] == 'hostname' else None
            self.actions(outer, [('Save', True, save), ('Cancel', False, click)], entry, error)
        box.show_all()
