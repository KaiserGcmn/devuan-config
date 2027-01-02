"""The lines that the pages are made of."""
import os

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from .common import esc  # noqa: E402
from .ui import icon_button, margins, set_class, styled, text_label  # noqa: E402


class Rows:
    """Part of Pages (pages.py)."""
    opened = None                   # the row of choices that is open

    def clear(self, box):
        for child in box.get_children():
            child.destroy()

    def note(self, box, text):
        lab = margins(text_label("<span foreground='#8a959d'>%s</span>" % esc(text)), 14, 12, 14, 12)
        lab.set_ellipsize(Pango.EllipsizeMode.NONE)
        lab.set_line_wrap(True)
        lab.set_max_width_chars(44)      # the page asks for the height of these lines
        box.pack_start(lab, False, False, 0)

    @staticmethod
    def small_text(text):
        """The grey lines below a name: what it does. They take as many lines as they need."""
        lab = text_label("<span foreground='#8a959d' size='small'>%s</span>" % esc(text))
        lab.set_ellipsize(Pango.EllipsizeMode.NONE)
        lab.set_line_wrap(True)
        return lab

    def row(self, box, icon, title, status, opened, on_click, bold=False, mark=None, about=None):
        """status: how it is now, in one line. about: what it is for; then the status stands at the right."""
        ev = styled(Gtk.EventBox(), 'qs-row')
        ev.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        if opened:
            styled(ev, 'open')
        outer = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10), 8, 12, 8, 12)
        top = Gtk.Box(spacing=14)
        img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
        img.set_pixel_size(18)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        texts.pack_start(text_label("<span foreground='#dcdfe3'%s>%s</span>"
                                    % (" weight='bold'" if bold else '', esc(title))), False, False, 0)
        if about:
            texts.pack_start(self.small_text(about), False, False, 0)
        elif status:
            lab = self.small_text(status)
            if not self.BIG:                # the small window keeps its rows at one height
                lab.set_line_wrap(False)
                lab.set_ellipsize(Pango.EllipsizeMode.END)
            texts.pack_start(lab, False, False, 0)
        texts.set_valign(Gtk.Align.CENTER)
        top.pack_start(img, False, False, 0)
        top.pack_start(texts, True, True, 0)
        if mark:
            m = Gtk.Image.new_from_icon_name(mark, Gtk.IconSize.BUTTON)
            m.set_pixel_size(18)
            top.pack_end(m, False, False, 0)
        if about and status:
            value = text_label("<span foreground='#c0c6cb'>%s</span>" % esc(status), 1.0)
            value.set_max_width_chars(34)
            top.pack_end(value, False, False, 0)
        outer.pack_start(top, False, False, 0)
        ev.add(outer)
        ev.connect('enter-notify-event', lambda w, e: styled(w, 'hover') and False)
        ev.connect('leave-notify-event', lambda w, e: (w.get_style_context().remove_class('hover')
                                                       if e.detail != Gdk.NotifyType.INFERIOR else None) and False)
        # A button in the row has a window of its own; when its click builds the page again, the row gets it too.
        ev.connect('button-release-event', lambda w, e: (on_click(), True)[1]
                   if e.button == 1 and e.window == w.get_window() else False)
        box.pack_start(ev, False, False, 0)
        return outer

    def actions(self, outer, buttons, entry=None, error=None):
        if entry is not None:
            outer.pack_start(entry, False, False, 0)
        if error:
            lab = text_label("<span foreground='#e5646e' size='small'>%s</span>" % esc(error))
            lab.set_ellipsize(Pango.EllipsizeMode.NONE)
            lab.set_line_wrap(True)
            outer.pack_start(lab, False, False, 0)
        line = Gtk.Box(spacing=8)
        for label, primary, cb in buttons:
            b = styled(Gtk.Button(label=label), 'qs-btn')
            if primary:
                styled(b, 'primary')
            b.connect('clicked', lambda *_a, cb=cb: cb())
            line.pack_end(b, False, False, 0)
        outer.pack_start(line, False, False, 0)

    def setting_line(self, box, icon):
        line = margins(Gtk.Box(spacing=14), 8, 12, 8, 12)
        img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
        img.set_pixel_size(18)
        line.pack_start(img, False, False, 0)
        box.pack_start(line, False, False, 0)
        return line

    def setting_slider(self, box, icon, name, limits, value, form, on_change, step=1, about=None):
        line = self.setting_line(box, icon)
        if about:
            lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            line.pack_start(lines, True, True, 0)
            line = Gtk.Box(spacing=14)
            lines.pack_start(line, False, False, 0)
            lines.pack_start(self.small_text(about), False, False, 0)
        title = text_label("<span foreground='#dcdfe3'>%s</span>" % esc(name))
        title.set_width_chars(13)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, *limits, step)
        scale.set_draw_value(False)
        scale.set_can_focus(False)
        scale.set_value(value)
        number = lambda v: round(v / step) * step
        shown = text_label(form % number(value), 1.0, 'qs-value')
        shown.set_width_chars(5)

        def changed(s):
            shown.set_text(form % number(s.get_value()))
            on_change(number(s.get_value()) if step > 1 else s.get_value())
        scale.connect('value-changed', changed)
        # Two fingers over a slider move the page, not the slider.
        scale.connect('scroll-event', lambda s, _e: s.stop_emission_by_name('scroll-event'))
        line.pack_start(title, False, False, 0)
        line.pack_start(scale, True, True, 0)
        line.pack_start(shown, False, False, 0)
        return scale

    def setting_switch(self, box, icon, name, about, on, on_change):
        line = self.setting_line(box, icon)
        switch = Gtk.Switch()
        switch.set_valign(Gtk.Align.CENTER)
        switch.set_can_focus(False)
        switch.set_active(on)
        switch.connect('notify::active', lambda s, _p: on_change(s.get_active()))
        line.pack_start(self.setting_texts(name, about), True, True, 0)
        line.pack_end(switch, False, False, 0)

    def setting_place(self, box, icon, name, about, tips, place, count, move, on, switch_to):
        """A line for one of several things in a row: two arrows for its place, and a switch. place: None as long as it has
        none; switch_to: None for one that always stays."""
        line = self.setting_line(box, icon)
        line.pack_start(self.setting_texts(name, about), True, True, 0)
        arrows = Gtk.Box(spacing=2)
        for step, arrow, tip in ((-1, 'go-up-symbolic', tips[0]), (1, 'go-down-symbolic', tips[1])):
            b = icon_button(arrow, tip=tip)
            b.set_valign(Gtk.Align.CENTER)
            b.set_sensitive(place is not None and 0 <= place + step < count)
            b.set_opacity(1 if b.get_sensitive() else 0.3)
            b.connect('clicked', lambda *_a, s=step: move(s))
            arrows.pack_start(b, False, False, 0)
        line.pack_start(arrows, False, False, 0)
        switch = Gtk.Switch()
        switch.set_valign(Gtk.Align.CENTER)
        switch.set_can_focus(False)
        switch.set_active(on)
        if switch_to is None:
            switch.set_sensitive(False)
            switch.set_opacity(0.3)
        else:
            switch.connect('notify::active', lambda s, _p: switch_to(s.get_active()))
        line.pack_end(switch, False, False, 0)

    def setting_texts(self, name, about):
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        texts.set_valign(Gtk.Align.CENTER)
        texts.pack_start(text_label("<span foreground='#dcdfe3'>%s</span>" % esc(name)), False, False, 0)
        if about:
            texts.pack_start(self.small_text(about), False, False, 0)
        return texts

    def setting_chips(self, box, icon, name, about, options, current, choose):
        """A line with a button for each of a few choices: [(value, label)]."""
        line = self.setting_line(box, icon)
        line.pack_start(self.setting_texts(name, about), True, True, 0)
        buttons = Gtk.Box(spacing=8)
        buttons.set_valign(Gtk.Align.CENTER)
        for value, label in options:
            b = styled(Gtk.Button(label=label), 'qs-btn')
            set_class(b, 'primary', value == current)
            b.connect('clicked', lambda *_a, v=value: choose(v))
            buttons.pack_start(b, False, False, 0)
        line.pack_start(buttons, False, False, 0)

    def setting_choice(self, box, key, icon, name, options, current, choose, rebuild, columns=3, status=None, about=None):
        """A row that shows what is chosen and opens to all choices: [(value, label)]."""
        is_open = self.opened == key

        def click():
            self.opened = None if is_open else key
            rebuild()

        def chosen(value):
            self.opened = None
            choose(value)
            rebuild()
        outer = self.row(box, icon, name, status or dict(options).get(current, 'Own choice'), is_open, click,
                         mark='pan-up-symbolic' if is_open else 'pan-down-symbolic', about=about)
        if is_open:
            grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
            for i, (value, label) in enumerate(options):
                b = styled(Gtk.Button(label=label), 'qs-btn')
                b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
                set_class(b, 'primary', value == current)
                b.connect('clicked', lambda *_a, v=value: chosen(v))
                grid.attach(b, i % columns, i // columns, 1, 1)
            outer.pack_start(grid, False, False, 0)

    def setting_hours(self, box, key, name, about, usual, rebuild):
        """A switch for something that the clock does (hours.py), and when it is on, from which hour to which."""
        from . import desktop
        now = desktop.load()[key]
        self.setting_switch(box, 'preferences-system-time-symbolic', name, about, bool(now),
                            lambda on: (desktop.save(**{key: usual if on else []}), self.after_click(rebuild)))
        hours = [(h, '%02d:00' % h) for h in range(24)]
        for i, word in enumerate(('From', 'Until')) if now else ():
            self.setting_choice(box, '%s %d' % (key, i), 'alarm-symbolic', word, hours, now[i],
                                lambda h, i=i: desktop.save(**{key: [h if n == i else old for n, old in enumerate(now)]}), rebuild, 6)

    def asked(self, key, label, question, act, rebuild):
        """A button for actions() that asks before it does something that cannot be undone."""
        def click():
            if self.sure == key:
                self.sure = None
                act()
            else:
                self.sure = key
                rebuild()
        return (question if self.sure == key else label, self.sure == key, click)
    sure = None

    def fact(self, box, name, value):
        line = margins(Gtk.Box(spacing=16), 6, 12, 6, 12)
        key = text_label(esc(name), cls='st-key')
        key.set_width_chars(16)
        line.pack_start(key, False, False, 0)
        shown = text_label(esc(value), cls='st-value')
        shown.set_selectable(True)
        shown.set_can_focus(False)
        line.pack_start(shown, True, True, 0)
        box.pack_start(line, False, False, 0)
        return shown

    def with_cross(self, button, tip, act):
        """A button with a small cross in its corner that removes it."""
        cross = icon_button('window-close-symbolic', tip=tip)
        cross.image.set_pixel_size(10)
        cross.set_halign(Gtk.Align.END)
        cross.set_valign(Gtk.Align.START)
        cross.connect('clicked', lambda *_: act())
        both = Gtk.Overlay()
        both.add(button)
        both.add_overlay(cross)
        return both

    def choose_file(self, title, answer, folder, use, kinds=None, shortcut=None, start=None, many=False):
        """Ask for a file, then use(path); with many for one or more, then use([path, ...]). The folder is one of GLib.UserDirectory,
        start another one to begin in."""
        dialog = Gtk.FileChooserDialog(title=title, transient_for=self, modal=True, action=Gtk.FileChooserAction.OPEN)
        dialog.add_buttons('Cancel', Gtk.ResponseType.CANCEL, answer, Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.ACCEPT)
        dialog.set_default_size(960, 640)
        if kinds:
            dialog.add_filter(kinds)
        dialog.set_select_multiple(many)
        folder = start or GLib.get_user_special_dir(folder)
        if folder and os.path.isdir(folder):
            dialog.set_current_folder(folder)
        if shortcut and os.path.isdir(shortcut):
            dialog.add_shortcut_folder(shortcut)

        def answered(_dialog, response):
            paths = dialog.get_filenames() if response == Gtk.ResponseType.ACCEPT else []
            dialog.hide()
            GLib.idle_add(dialog.destroy)       # the key that answered it is still on its way through the dialog
            if paths:
                use(paths if many else paths[0])
        dialog.connect('response', answered)
        dialog.show()

    def part(self, title):
        return margins(text_label(title, cls='st-part'), 10, 0, 0, 12)

    def part_note(self, box, text):
        """Right below the title of a part: what it is about."""
        box.pack_start(margins(self.small_text(text), 0, 12, 6, 12), False, False, 0)

    def link(self, box, label, act):
        b = margins(styled(Gtk.Button(label=label), 'qs-link'), 6, 8, 4, 8)
        b.set_halign(Gtk.Align.START)
        b.connect('clicked', lambda *_: act())
        box.pack_start(b, False, False, 0)
        return b
