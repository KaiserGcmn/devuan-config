"""The Bar page of the settings window: what the bar at the edge of the screen shows, its size, and the symbols of its two buttons."""
import time

import gi
gi.require_version('PangoCairo', '1.0')
from gi.repository import GLib, Gtk, Pango, PangoCairo     # noqa: E402

from . import barline, colors, desktop, signs, tagline   # noqa: E402
from .common import esc     # noqa: E402
from .power import battery  # noqa: E402
from .ui import icon_button, margins, set_class, styled, text_label     # noqa: E402

ABOUT = {'cpu': ('applications-system-symbolic', 'How busy it is. A click on it in the bar lists the busiest programs'),
         'ram': ('media-flash-symbolic', 'How much is in use. A click on it in the bar lists the biggest programs'),
         'battery': ('battery-good-symbolic', 'How full it is. The warnings about a low one come without it too'),
         'uptime': ('document-open-recent-symbolic', 'How long the computer has been on, such as 3h 05m'),
         'date': ('x-office-calendar-symbolic', 'A click on it in the bar opens the calendar with your plans and reminders'),
         'time': ('preferences-system-time-symbolic', 'It always stays; only its place can change')}


class BarPage:
    """Part of Settings (settings.py)."""

    def rebuild_bar(self):
        box, now = self.bar_box, desktop.load()
        self.clear(box)
        self.setting_chips(box, 'bottom-bar-symbolic', 'Place of the bar', 'The edge of the screen where it stands. The windows make room',
                           [(False, 'Bottom'), (True, 'Top')], now['bar_top'], self.set_bar_place)
        self.setting_sizes(box, now)
        box.pack_start(self.part('Panels, from left to right'), False, False, 0)
        self.part_note(box, 'The arrows move a panel to the left or to the right, the switch takes it out of the bar.')
        there = {'battery': battery() is not None, 'uptime': now['bar_uptime']}
        shown = [name for name in barline.in_order(now['bar_order']) if there.get(name, True)]
        for i, name in enumerate(shown):
            self.setting_panel(box, name, i, shown, now)
        if not now['bar_uptime']:       # without a place as long as it is off
            self.setting_panel(box, 'uptime', None, shown, now)
        box.pack_start(self.part('Date and time'), False, False, 0)
        if 'date' not in now['bar_hide']:
            forms = [(form, time.strftime(form)) for form in barline.DATES]
            self.setting_choice(box, 'bar date', 'x-office-calendar-symbolic', 'Form of the date', forms, now['bar_date'],
                                lambda form: desktop.save(bar_date=form), self.rebuild_bar,
                                about='How day, month and year are written in the bar')
        self.setting_switch(box, 'preferences-system-time-symbolic', 'Seconds', 'The clock counts them too. Off: only hours and minutes', now['bar_seconds'],
                            lambda on: desktop.save(bar_seconds=on))
        box.pack_start(self.part('Numbers of the workspaces'), False, False, 0)
        self.part_note(box, 'Click a number, then a colour for it. So you find the workspace with the browser at a glance.')
        self.setting_colours(box, 'tag_colours', {str(n): 'Workspace %d' % n for n in range(1, tagline.COUNT + 1)}, self.draw_number)
        self.setting_chips(box, 'display-brightness-symbolic', 'Neon light', 'The numbers shine in their own colours',
                           [('off', 'Off'), ('shown', 'The shown one'), ('all', 'All')], now['tag_neon'], self.set_tag_neon)
        box.pack_start(self.part('What quick settings shows'), False, False, 0)
        self.tile_choice(box)
        box.pack_start(self.part('Logos'), False, False, 0)
        self.part_note(box, 'The two buttons at the left end of the bar, and the sign that is there only while Do not disturb is on (Alt+N). Choose another one, or add a picture of your own with the plus.')
        self.setting_sign(box, 'quick', 'Quick settings', now)
        self.setting_sign(box, 'notif', 'Notifications', now)
        self.setting_sign(box, 'quiet', 'Do not disturb', now)
        if any(signs.is_shape(slot, now['sign_' + slot]) for slot in signs.USUAL):
            self.setting_switch(box, 'applications-graphics-symbolic', 'Logos in one colour',
                                'They look like the other symbols of the bar. Off: each keeps its own colours', now['sign_tint'],
                                lambda on: desktop.save(sign_tint=on))
        box.pack_start(self.part('Colours of the logos'), False, False, 0)
        self.part_note(box, 'Click one of the two buttons of the bar, then a colour for it.')
        self.setting_colours(box, 'sign_colours', {'quick': 'Quick settings', 'notif': 'Notifications'}, self.draw_logo,
                             [slot for slot in ('quick', 'notif') if not signs.can_colour(slot, now['sign_' + slot])])
        for slot, icon, name in (('quick', 'applications-system-symbolic', 'Quick settings'), ('notif', 'preferences-system-notifications-symbolic', 'Notifications')):
            self.setting_switch(box, icon, 'Neon light: %s' % name, 'The logo shines like a neon tube, in the colour that it has', slot in now['sign_neon'],
                                lambda on, s=slot: self.set_neon(s, on))
        box.show_all()

    # -------- the size
    def setting_sizes(self, box, now):
        """Three sliders; the bar follows while they move. It is never lower than its text and symbols."""
        title = Gtk.Box()
        title.pack_start(self.part('Size'), True, True, 0)
        reset = margins(styled(Gtk.Button(label='Usual size'), 'qs-link'), 10, 12, 0, 0)
        reset.connect('clicked', lambda *_: self.reset_sizes())
        title.pack_end(reset, False, False, 0)
        box.pack_start(title, False, False, 0)
        size = {key: now[key] for key in tagline.SIZES}
        low, high = tagline.SIZES['bar_height']

        def show():
            """Where the slider of the height can go, and where it is, after the others have moved."""
            reset.set_sensitive(any(size[key] != desktop.DEFAULTS[key] for key in size))
            self.updating = True
            tall.set_range(max(low, tagline.least(size['bar_text'], size['bar_symbols'])), high)
            tall.set_value(tagline.height(*size.values()))
            self.updating = False

        def change(key, value):
            if self.updating:
                return
            # As high as the text needs it is what it does by itself.
            size[key] = 0 if key == 'bar_height' and value == tagline.height(0, size['bar_text'], size['bar_symbols']) else value
            show()
            self.later('bar size', lambda: desktop.save(**size))
        tall = self.setting_slider(box, 'view-fullscreen-symbolic', 'Height', (low, high), low, '%d px', lambda v: change('bar_height', round(v)),
                                   about='How thick the bar is. It is never lower than its text and its symbols need')
        self.setting_slider(box, 'preferences-desktop-font-symbolic', 'Text', tagline.SIZES['bar_text'], size['bar_text'], '%d pt',
                            lambda v: change('bar_text', round(v)), about='The letters and numbers in it')
        self.setting_slider(box, 'applications-graphics-symbolic', 'Symbols', tagline.SIZES['bar_symbols'], size['bar_symbols'], '%d px',
                            lambda v: change('bar_symbols', v), 2, about='The two buttons at the left end, and the symbols of programs that run')
        show()

    def reset_sizes(self):
        desktop.save(**{key: desktop.DEFAULTS[key] for key in tagline.SIZES})
        self.after_click(self.rebuild_bar)

    # -------- the colours of the numbers and the logos
    marked = {'tag_colours': '1', 'sign_colours': 'quick'}         # what gets a colour

    def setting_colours(self, box, key, names, draw, fixed=()):
        """Things of the bar as they look there, with names {thing: what it is}; below them the colours for the one that is
        marked. key is the setting, {thing: colour}. Those in fixed cannot have another colour."""
        marked, wish = self.marked[key], desktop.load()[key]

        def mark(thing):
            self.marked = {**self.marked, key: thing}
            self.after_click(self.rebuild_bar)

        def use(wish):
            desktop.save(**{key: {thing: colour for thing, colour in wish.items() if colour}})
            self.after_click(self.rebuild_bar)

        def give(colour):
            use({**desktop.load()[key], marked: colour})

        def on_code(entry):
            text = entry.get_text().strip()
            text = text if text.startswith('#') or not text else '#' + text
            if not text or colors.is_colour(text):
                give(tagline.fit(text) if text else None)
            else:
                set_class(entry, 'error', True)
        line = margins(Gtk.Box(spacing=6), 8, 12, 4, 12)
        for thing, name in names.items():
            self.pick(line, name, thing == marked, lambda area, cr, t=thing: draw(area, cr, t, wish.get(t)), lambda t=thing: mark(t))
        for label, act, wanted in (('Reset', lambda: use({}), bool(wish)),
                                   ('Use for all', lambda: use(dict.fromkeys(names, wish[marked])), marked in wish)):
            b = styled(Gtk.Button(label=label), 'qs-link')
            b.set_sensitive(wanted)
            b.connect('clicked', lambda *_a, act=act: act())
            line.pack_end(b, False, False, 0)
        box.pack_start(line, False, False, 0)

        line = margins(Gtk.Box(spacing=6), 2, 12, 8, 12)
        for name, colour in (('As the bar', None), *tagline.COLOURS):
            self.pick(line, name, colour == wish.get(marked), lambda area, cr, c=colour: self.draw_colour(area, cr, c), lambda c=colour: give(c))
        code = Gtk.Entry()
        code.set_width_chars(8)
        code.set_max_length(7)
        code.set_placeholder_text('#rrggbb')
        code.set_tooltip_text('Any colour as #rrggbb, then Return')
        code.set_text(wish.get(marked, ''))
        code.connect('activate', on_code)
        line.pack_end(code, False, False, 0)
        if marked in fixed:
            line.set_sensitive(False)
            line.set_opacity(0.4)
            line.set_tooltip_text('This picture keeps its own colours')
        box.pack_start(line, False, False, 0)

    def pick(self, line, name, on, draw, act):
        """A small button with something drawn on it."""
        b = styled(Gtk.Button(), 'st-pick')
        set_class(b, 'on', on)
        b.set_tooltip_text(name)
        area = Gtk.DrawingArea()
        area.set_size_request(30, 28)
        area.connect('draw', draw)
        b.add(area)
        b.connect('clicked', lambda *_: act())
        line.pack_start(b, False, False, 0)

    def draw_number(self, area, cr, number, colour):
        layout = area.create_pango_layout(number)
        layout.set_font_description(Pango.FontDescription.from_string('Maple Mono SemiBold 12'))
        w, h = layout.get_pixel_size()
        cr.set_source_rgb(*(signs.rgb(colour) if colour else colors.LOOK.rgb('#a9bbc5')))
        cr.move_to((area.get_allocated_width() - w) // 2, (area.get_allocated_height() - h) // 2)
        cr.push_group()
        PangoCairo.show_layout(cr, layout)
        signs.put(cr, cr.pop_group(), desktop.load()['tag_neon'] == 'all', 1)

    def draw_colour(self, area, cr, colour):
        x, y = area.get_allocated_width() / 2, area.get_allocated_height() / 2
        cr.arc(x, y, 8, 0, 6.2832)
        if colour:
            cr.set_source_rgb(*signs.rgb(colour))
            cr.fill()
        else:                   # a ring with a line through it: none of its own
            cr.set_source_rgb(*colors.LOOK.rgb('#8a959d'))
            cr.set_line_width(1.5)
            cr.stroke()
            cr.move_to(x - 5.3, y + 5.3)
            cr.line_to(x + 5.3, y - 5.3)
            cr.stroke()

    # -------- the logos
    sign_error = None

    def setting_sign(self, box, slot, name, now):
        """A line with a button for each symbol, and one to choose a picture."""
        line = margins(Gtk.Box(spacing=6), 8, 12, 8, 12)
        failed = self.sign_error and self.sign_error[0] == slot
        title = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        title.set_valign(Gtk.Align.CENTER)
        title.pack_start(text_label("<span foreground='#dcdfe3'>%s</span>" % esc(name)), False, False, 0)
        title.pack_start(text_label("<span foreground='%s' size='small'>%s</span>" % (
            ('#e5646e', esc(self.sign_error[1])) if failed else ('#8a959d', signs.title(now['sign_' + slot])))), False, False, 0)
        line.pack_start(title, True, True, 0)
        for sign in signs.names(slot):
            chosen = sign == now['sign_' + slot]
            b = styled(Gtk.Button(), 'qs-btn', 'st-sign')
            set_class(b, 'primary', chosen)
            b.set_tooltip_text(signs.title(sign))
            area = Gtk.DrawingArea()
            area.set_size_request(20, 26)
            area.connect('draw', self.draw_sign, slot, sign, now['sign_tint'])
            b.add(area)
            b.connect('clicked', lambda *_a, s=sign: self.set_sign(slot, s))
            if sign.startswith('own'):
                b = self.with_cross(b, 'Remove this picture', lambda s=sign: self.remove_sign(slot, s))
            line.pack_start(b, False, False, 0)
        room = len(signs.own(slot)) < signs.MOST
        more = icon_button('list-add-symbolic', 'qs-btn', 'Add a picture…' if room else
                           'Only %d pictures: remove one first' % signs.MOST)
        more.set_sensitive(room)
        more.set_opacity(1 if room else 0.4)
        more.connect('clicked', lambda *_: self.choose_sign(slot))
        line.pack_start(more, False, False, 0)
        box.pack_start(line, False, False, 0)

    def draw_logo(self, area, cr, slot, colour):
        """The logo in use, as it is in the bar."""
        now = desktop.load()
        self.draw_sign(area, cr, slot, now['sign_' + slot], now['sign_tint'], colour, slot in now['sign_neon'])

    def draw_sign(self, area, cr, slot, sign, one_colour, colour=None, neon=False):
        w, h, scale = area.get_allocated_width(), area.get_allocated_height(), 1.25
        cr.translate(round((w - signs.SIZE * scale) / 2), round((h - signs.SIZE * scale) / 2))
        cr.scale(scale, scale)
        cr.push_group()
        signs.draw(cr, slot, sign, signs.rgb(colour) if colour else colors.LOOK.rgb('#e2e4e8'), one_colour or bool(colour), scale)
        signs.put(cr, cr.pop_group(), neon, scale)

    def set_tag_neon(self, value):
        desktop.save(tag_neon=value)
        self.after_click(self.rebuild_bar)

    def set_neon(self, slot, on):
        others = [s for s in desktop.load()['sign_neon'] if s != slot]
        desktop.save(sign_neon=others + [slot] * on)
        self.after_click(self.rebuild_bar)

    def set_sign(self, slot, sign):
        self.sign_error = None
        desktop.save(**{'sign_' + slot: sign})
        self.after_click(self.rebuild_bar)

    def remove_sign(self, slot, sign):
        signs.remove(slot, sign)
        if desktop.load()['sign_' + slot] == sign:
            desktop.save(**{'sign_' + slot: signs.USUAL[slot]})
        self.sign_error = None
        self.after_click(self.rebuild_bar)

    def tile_choice(self, box):
        """Which tiles quick settings has: a button for each, blue while it is there."""
        hidden = desktop.load()['tiles_hide']
        is_open, count = self.opened == 'tiles', len(desktop.TILES) - len(hidden)

        def click():
            self.opened = None if is_open else 'tiles'
            self.rebuild_bar()
        outer = self.row(box, 'view-grid-symbolic', 'Tiles', 'All' if not hidden else '%d of %d' % (count, len(desktop.TILES)), is_open, click,
                         mark='pan-up-symbolic' if is_open else 'pan-down-symbolic',
                         about='The switches in the small window that the Super key opens. You can leave some out')
        if not is_open:
            return
        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        for i, (name, label) in enumerate(desktop.TILES.items()):
            b = styled(Gtk.Button(label=label), 'qs-btn')
            set_class(b, 'primary', name not in hidden)
            b.connect('clicked', lambda *_a, n=name: (desktop.save(tiles_hide=[h for h in hidden if h != n] + [n] * (n not in hidden)), self.rebuild_bar()))
            grid.attach(b, i % 3, i // 3, 1, 1)
        outer.pack_start(grid, False, False, 0)
        self.note(outer, 'A tile that is not blue is left out. Here in Settings everything stays.')

    def choose_sign(self, slot):
        kinds = Gtk.FileFilter()
        kinds.set_name('Pictures')
        kinds.add_pixbuf_formats()
        self.choose_file('Picture for the bar', 'Use', GLib.UserDirectory.DIRECTORY_PICTURES, lambda path: self.use_picture(slot, path), kinds)

    def use_picture(self, slot, path):
        try:
            self.set_sign(slot, signs.keep(slot, path))
        except (GLib.Error, OSError) as e:
            self.sign_error = slot, getattr(e, 'message', None) or str(e)
            self.rebuild_bar()

    def setting_panel(self, box, name, place, shown, now):
        """A line for a panel: two arrows for its place, and a switch."""
        icon, about = ABOUT[name]
        line = self.setting_line(box, icon)
        line.pack_start(self.setting_texts(barline.NAMES[name], about), True, True, 0)
        arrows = Gtk.Box(spacing=2)
        for step, arrow, tip in ((-1, 'go-up-symbolic', 'Further to the left'), (1, 'go-down-symbolic', 'Further to the right')):
            b = icon_button(arrow, tip=tip)
            b.set_valign(Gtk.Align.CENTER)
            b.set_sensitive(place is not None and 0 <= place + step < len(shown))
            b.set_opacity(1 if b.get_sensitive() else 0.3)
            b.connect('clicked', lambda *_a, s=step: self.move_panel(name, shown[place + s]))
            arrows.pack_start(b, False, False, 0)
        line.pack_start(arrows, False, False, 0)
        switch = Gtk.Switch()
        switch.set_valign(Gtk.Align.CENTER)
        switch.set_can_focus(False)
        switch.set_active(place is not None and name not in now['bar_hide'])
        if name == 'time':
            switch.set_sensitive(False)
            switch.set_opacity(0.3)
        switch.connect('notify::active', lambda s, _p: self.set_bar(name, s.get_active()))
        line.pack_end(switch, False, False, 0)

    def move_panel(self, name, other):
        """These two change places; one that is not there now, such as a battery, keeps its own."""
        now = desktop.load()
        order = [n for n in barline.in_order(now['bar_order']) if n != 'uptime' or now['bar_uptime']]
        a, b = order.index(name), order.index(other)
        order[a], order[b] = order[b], order[a]
        desktop.save(bar_order=[] if barline.in_order(order) == list(barline.ORDER) else order)
        self.after_click(self.rebuild_bar)

    def set_bar_place(self, top):
        desktop.save(bar_top=top)
        self.after_click(self.rebuild_bar)

    def set_bar(self, name, on):
        if name == 'uptime':
            desktop.save(bar_uptime=on)
        else:
            self.set_hidden('bar_hide', name, not on)
        if name in ('date', 'uptime'):      # the form of the date is of no use without it; the other one gets a place
            self.after_click(self.rebuild_bar)
