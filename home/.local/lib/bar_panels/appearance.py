"""The page "Appearance" of quick-settings (2026-12-22): themes, the colours of every part of the
desktop, the terminal's and the status colours, corners, animations and wallpapers.

A choice colours only the panel and the small picture at the top at first, so it can be judged;
"Apply" gives it to the whole desktop through the appearance command. Leaving the page without it
drops the choice. panel.py loads this file when the page is opened.
"""
import os
import threading

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
gi.require_version('PangoCairo', '1.0')
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

from . import colors, motion, picture  # noqa: E402
from .common import HERE, run_async, spawn  # noqa: E402
from .ui import CSS as PANEL_CSS, icon_button, margins, set_class, styled, text_label  # noqa: E402

CSS = """
.qs label.ap-title { font-size: 11pt; font-weight: bold; color: #dcdfe3; }
.qs label.ap-name { color: #dcdfe3; }
.qs label.ap-note { font-size: 9pt; color: #8a959d; }
.qs label.ap-note.error { color: #e5646e; }
button.ap-swatch, button.ap-theme { background-image: none; background-color: transparent; border: none;
  box-shadow: none; padding: 0; min-width: 0; min-height: 0; }
button.qs-btn.ap-choice { padding: 5px 0; }
button.qs-btn.ap-choice.on { background-color: #284672; border-color: #284672; }
button.qs-btn.ap-choice.on label { color: #e2e4e8; }
.qs scale.ap-scale highlight { background-color: transparent; }
button.qs-btn:disabled, button.qs-btn:disabled label, button.qs-link:disabled, button.qs-link:disabled label {
  color: #5e6a73; }
button.qs-btn.primary:disabled { background-color: #1b2026; border-color: #2b3238; }
"""
WIDTH = 384             # of the content
FONT = 'Maple Mono'


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))


def round_box(cr, x, y, w, h, r):
    r = min(r, h / 2)
    cr.new_sub_path()
    for cx, cy, a in ((x + w - r, y + r, -1.5708), (x + w - r, y + h - r, 0), (x + r, y + h - r, 1.5708),
                      (x + r, y + r, 3.1416)):
        cr.arc(cx, cy, r, a, a + 1.5708)
    cr.close_path()


def box(cr, x, y, w, h, colour):
    cr.rectangle(x, y, w, h)
    cr.set_source_rgb(*rgb(colour))
    cr.fill()


ABOUT = {               # for the settings window, which has room: the page, and each of its tabs
    '': 'The colours and shapes of the whole desktop. The picture below shows what you choose; nothing else changes until you press Apply, '
        'and Undo goes back to the look before.',
    'Themes': 'Ready looks for everything at once. To keep a mix of your own, write a name and press Save.',
    'Colours': 'One colour for everywhere, or another one for a single part of the desktop. Click a dot, then choose its colour below.',
    'Terminal': 'The window of the terminal, and the colours that programs use in it. Click a dot, then choose its colour below.',
    'Status': 'The numbers for processor, memory and battery in the bar, and the colours of warnings. Click a dot, then choose its colour below.',
    'Shape': 'How round the corners are, whether things move, and the pictures behind it all.',
}


def make_page(panel):
    vertical = Gtk.Orientation.VERTICAL
    big = panel.BIG                     # the settings window: more room, and no way back is needed

    def write(cr, x, y, parts, size=9, bold=False, end=False):
        """Write parts, a list of (text, colour), with the middle of the line at y."""
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(Pango.FontDescription.from_string(
            '%s %s%g' % (FONT, 'Bold ' if bold else '', size)))
        widths = []
        for text, _ in parts:
            layout.set_text(text, -1)
            widths.append(layout.get_pixel_size()[0])
        if end:
            x -= sum(widths)
        for (text, colour), width in zip(parts, widths):
            layout.set_text(text, -1)
            cr.set_source_rgb(*rgb(colour))
            cr.move_to(x, y - layout.get_pixel_size()[1] / 2)
            PangoCairo.show_layout(cr, layout)
            x += width

    def draw_desktop(area, cr, page):
        """A terminal, a notification and the bar in the chosen colours."""
        s, w = page.chosen, area.get_allocated_width()
        bar, notify, term = (colors.Look(s, part) for part in ('bar', 'notify', 'term'))
        half, r = w // 2 - 5, bar.radius(8)
        cr.set_line_width(1)
        # terminal
        round_box(cr, 0.5, 0.5, half, 81, r)
        cr.set_source_rgb(*rgb(colors.shown(s, 'term_background')))
        cr.fill_preserve()
        cr.set_source_rgb(*colors.LOOK.rgb('#3a4045'))
        cr.stroke()
        text, accent = term.colour('#d1d7dd'), term.colour('#6baaee')
        write(cr, 10, 15, [('user', accent), ('/', term.colour('#57636b')), ('~ ', term.colour('#e2e4e8')),
                           ('❯ ', accent), ('ls', text)])
        write(cr, 10, 33, [('Files ', colors.shown(s, 'term_blue')), ('run.sh ', colors.shown(s, 'term_green')),
                           ('notes', text)])
        for i, key in enumerate(colors.TERMINAL):
            box(cr, 10 + i * 26, 47, 22, 8, colors.shown(s, key))
        box(cr, 10, 62, 7, 13, accent)
        # notification
        x = w - half
        round_box(cr, x - 0.5, 0.5, half, 81, r)
        cr.set_source_rgb(*rgb(notify.colour('#121519')))
        cr.fill_preserve()
        cr.set_source_rgb(*rgb(notify.colour('#3c4247')))
        cr.stroke()
        write(cr, x + 11, 16, [('Files', notify.colour('#8796a0'))], 8)
        write(cr, x + 11, 34, [('Copy finished', notify.colour('#dcdfe3'))], 9, True)
        write(cr, x + 11, 51, [('12 files, 3.4 GB', notify.colour('#c0c6cb'))])
        box(cr, x + 11, 67, half - 22, 3, notify.colour('#262c32'))
        box(cr, x + 11, 67, (half - 22) * 0.6, 3, notify.colour('#508fec'))
        # bar
        y = 91
        box(cr, 0, y, w, 24, bar.colour('#101216'))
        box(cr, 0, y, 24, 24, bar.colour('#1d355a'))
        box(cr, 3, y, 18, 2, bar.colour('#6baaee'))
        write(cr, 8, y + 13, [('1', bar.colour('#e2e4e8'))])
        write(cr, 34, y + 13, [('2  3', bar.colour('#a9bbc5'))])
        line, clock = (' | ', bar.colour('#3a4045')), bar.colour('#d1d7dd')
        write(cr, w - 8, y + 13, [
            ('12% ', bar.colour('#e1e5e8')), ('58% ', bar.colour('#ff8a1f')), ('96%', bar.colour('#ff1a3c')), line,
            ('80% ', bar.colour('#39ff14')), ('41% ', bar.colour('#1e9e3a')), ('9%', bar.colour('#ff4050')), line,
            ('14', clock), (':', bar.colour('#6baaee')), ('19', clock)], end=True)
        return False

    class Swatch(Gtk.Button):
        """A round button that shows a colour. look() returns (colour, own, marked, ticked); a setting
        without a colour of its own is drawn as a ring with a dot."""
        def __init__(self, look, tip, clicked, size=30):
            super().__init__()
            styled(self, 'ap-swatch').set_relief(Gtk.ReliefStyle.NONE)
            self.set_halign(Gtk.Align.CENTER)
            self.set_tooltip_text(tip)
            area = Gtk.DrawingArea()
            area.set_size_request(size, size)
            area.connect('draw', self.on_draw, look)
            self.add(area)
            self.connect('clicked', lambda *_: clicked())

        @staticmethod
        def on_draw(area, cr, look):
            colour, own, marked, ticked = look()
            x, y = area.get_allocated_width() / 2, area.get_allocated_height() / 2
            cr.arc(x, y, 10 if own else 4, 0, 6.2832)
            cr.set_source_rgb(*rgb(colour))
            cr.fill()
            cr.set_line_width(1)                # a dark colour must stand out from the panel
            cr.arc(x, y, 9.5, 0, 6.2832)
            cr.set_source_rgba(*colors.LOOK.rgb('#5e6a73'), 0.7 if own else 1)
            cr.stroke()
            cr.set_line_width(2)
            if marked:
                cr.arc(x, y, 13.5, 0, 6.2832)
                cr.set_source_rgb(*colors.LOOK.rgb('#e2e4e8'))
                cr.stroke()
            if ticked:
                cr.set_source_rgb(*((0.04, 0.05, 0.06) if colors.to_lch(colour)[0] > 0.55 else (0.9, 0.91, 0.92)))
                cr.move_to(x - 4.5, y + 0.5)
                cr.line_to(x - 1.5, y + 3.5)
                cr.line_to(x + 4.5, y - 3)
                cr.stroke()
            return False

    class Editor(Gtk.Box):
        """Changes the selected colour of a tab: suggestions, three sliders and the code."""
        count = 0

        def __init__(self, page, key):
            super().__init__(orientation=vertical, spacing=8)
            Editor.count += 1
            self.page, self.key, self.updating, self.mark = page, key, False, 'ap-e%d' % Editor.count
            head = Gtk.Box(spacing=8)
            self.title = text_label('', cls='ap-name')
            head.pack_start(self.title, True, True, 0)
            self.code = Gtk.Entry()
            self.code.set_width_chars(8)
            self.code.set_max_length(7)
            self.code.set_tooltip_text('Any colour as #rrggbb')
            self.code.connect('changed', self.on_code)
            head.pack_end(self.code, False, False, 0)
            self.reset = styled(Gtk.Button(label='Reset'), 'qs-link')
            self.reset.connect('clicked', lambda *_: page.choose(**{self.key: colors.DEFAULT[self.key]}))
            head.pack_end(self.reset, False, False, 0)
            self.pack_start(head, False, False, 0)
            self.row = Gtk.Box(homogeneous=True)
            self.pack_start(self.row, False, False, 0)
            self.scales = [self.scale(name, most) for name, most in (('Hue', 359), ('Strength', 100), ('Lightness', 100))]
            self.kind = self.offered = None

        def scale(self, name, most):
            row = Gtk.Box(spacing=8)
            label = text_label(name, cls='ap-note')
            label.set_width_chars(9)
            row.pack_start(label, False, False, 0)
            scale = styled(Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, most, 1), 'ap-scale',
                              '%s-%s' % (self.mark, name.lower()))
            scale.set_draw_value(False)
            scale.set_can_focus(False)
            scale.connect('value-changed', self.on_scale)
            row.pack_start(scale, True, True, 0)
            self.pack_start(row, False, False, 0)
            return scale

        def suggestions(self):
            known = list(colors.SUGGESTED[self.kind])
            if self.kind in ('background', 'text'):     # one that goes with the accent
                _, chroma, hue = colors.to_lch(self.page.chosen['accent'])
                tint = (0.20, min(0.022, chroma / 4), hue) if self.kind == 'background' else \
                    (0.90, min(0.020, chroma / 5), hue)
                known.append(('Tint of the accent', colors.to_hex(*tint)))
            return known

        def show_key(self, moved=False, typed=False):
            page, key = self.page, self.key
            value, self.kind = colors.shown(page.chosen, key), colors.kind_of(key)
            low, high, strongest = colors.LIMITS[self.kind]
            self.updating = True
            offered = self.suggestions()
            if offered != self.offered:
                self.offered = offered
                for old in self.row.get_children():
                    old.destroy()
                for name, colour in offered:
                    self.row.pack_start(Swatch(
                        lambda c=colour: (c, True, False, c == colors.shown(page.chosen, self.key)), name,
                        lambda c=colour: page.choose(**{self.key: c})), True, True, 0)
                self.row.show_all()
            light, chroma, hue = colors.to_lch(value)
            if not moved:
                if chroma > 0.004:              # a grey has no hue: leave the slider where it is
                    self.scales[0].set_value(hue)
                self.scales[1].set_value(100 * chroma / strongest)
                self.scales[2].set_value(100 * (light - low) / (high - low))
            if not typed:
                self.code.set_text(value)
            self.title.set_text(page.titles[key])
            self.reset.set_tooltip_text('The same as everywhere' if colors.follows(key) else 'The original colour')
            self.reset.set_sensitive(page.chosen[key] != colors.DEFAULT[key])
            self.updating = False
            self.row.queue_draw()

        def ramps(self):
            """The colours along the three sliders, as CSS."""
            low, high, strongest = colors.LIMITS[self.kind]
            hue, chroma = self.scales[0].get_value(), self.scales[1].get_value() / 100 * strongest
            light = low + self.scales[2].get_value() / 100 * (high - low)
            seen = max(light, 0.45)             # a ramp of nearly black colours would show nothing
            rows = ([colors.to_hex(max(seen, 0.7), 0.12, h) for h in range(0, 361, 30)],
                    [colors.to_hex(seen, strongest * f, hue) for f in (0, 0.5, 1)],
                    [colors.to_hex(low + (high - low) * f, chroma, hue) for f in (0, 0.25, 0.5, 0.75, 1)])
            return ''.join('.qs scale.%s-%s trough { background-image: linear-gradient(to right, %s); }'
                           % (self.mark, name, ', '.join(row))
                           for name, row in zip(('hue', 'strength', 'lightness'), rows))

        def on_scale(self, *_):
            if self.updating:
                return
            low, high, strongest = colors.LIMITS[self.kind]
            hue, strength, light = (scale.get_value() for scale in self.scales)
            self.page.choose(moved=True, **{self.key: colors.to_hex(
                low + light / 100 * (high - low), strength / 100 * strongest, hue)})

        def on_code(self, entry):
            text = entry.get_text().strip().lower()
            text = text if text.startswith('#') else '#' + text
            if not self.updating and colors.is_colour(text):
                fitting = colors.fit(self.key, text)
                self.page.choose(typed=fitting == text, **{self.key: fitting})

    class Page(Gtk.Box):
        def __init__(self):
            super().__init__(orientation=vertical)
            self.saved = colors.read()          # what the desktop has now
            self.chosen = dict(self.saved)      # what the panel shows
            self.updating = self.busy = False
            self.error = self.looking = None
            self.pictured, self.gone = picture.known(picture.wallpaper()) or {}, False
            self.connect('destroy', lambda *_: setattr(self, 'gone', True))
            self.editors, self.corners, self.titles = {}, {}, {k: 'Everywhere, ' + k for k in colors.GENERAL}
            for part, (label, kinds) in colors.PARTS.items():
                self.titles.update(('%s_%s' % (part, kind), '%s, %s' % (label, kind)) for kind in kinds)
            self.titles.update((key, 'Terminal, ' + value[0].lower()) for key, value in colors.TERMINAL.items())
            self.titles.update(term_accent='Terminal, cursor and prompt', load_normal='Load, normal',
                               load_medium='Load, medium', load_high='Load, high', charging='Battery, charging',
                               discharging='Battery, in use', alert='Battery low, alerts', error='Errors in panels')
            screen = Gdk.Screen.get_default()
            # Over the style sheets of the panel, which have the colours it was opened with.
            self.provider, self.ramps = Gtk.CssProvider(), Gtk.CssProvider()
            for number, provider in enumerate((self.provider, self.ramps)):
                Gtk.StyleContext.add_provider_for_screen(screen, provider,
                                                         Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2 + number)

            head = margins(Gtk.Box(spacing=10), 11, 18, 11, 12)
            wrap = styled(Gtk.EventBox(), 'qs-head')
            wrap.add(head)
            if big:
                margins(head, 18, 56, 6, 28)
                wrap.get_style_context().remove_class('qs-head')
            else:
                back = icon_button('go-previous-symbolic', tip='Back')
                back.connect('clicked', lambda *_: panel.go('main'))
                head.pack_start(back, False, False, 0)
            head.pack_start(text_label('Appearance', cls='st-title' if big else 'ap-title'), True, True, 0)
            self.default = styled(Gtk.Button(label='Default'), 'qs-link')
            self.default.set_tooltip_text('Choose the original look')
            self.default.connect('clicked', lambda *_: self.choose(**colors.DEFAULT))
            head.pack_end(self.default, False, False, 0)
            self.pack_start(panel.clamp(wrap) if big else wrap, False, False, 0)
            if big:
                self.pack_start(panel.clamp(margins(panel.page_text(ABOUT['']), 0, 56, 12, 28)), False, False, 0)

            body = margins(Gtk.Box(orientation=vertical, spacing=12), 12, 17, 14, 17)
            if big:
                margins(body, 4, 18, 14, 28)        # the scroll bar stands in the 10 px beside what it moves
            self.pack_start(panel.clamp(body) if big else body, big, big, 0)
            self.picture = Gtk.DrawingArea()
            self.picture.set_size_request(WIDTH, 115)
            self.picture.connect('draw', draw_desktop, self)
            body.pack_start(self.picture, False, False, 0)
            tabs = Gtk.Box(spacing=6, homogeneous=True)
            body.pack_start(tabs, False, False, 0)
            if big:
                self.about = text_label('', cls='ap-note')
                self.about.set_ellipsize(Pango.EllipsizeMode.NONE)
                self.about.set_line_wrap(True)
                body.pack_start(self.about, False, False, 0)
            self.stack = Gtk.Stack()
            self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
            self.stack.set_transition_duration(120)
            if big:
                for part in (self.picture, tabs, self.about, self.stack):
                    part.set_margin_end(10)
                scroll = Gtk.ScrolledWindow()
                scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
                self.stack.set_valign(Gtk.Align.START)
                self.stack.set_vhomogeneous(False)
                scroll.add(self.stack)
                body.pack_start(scroll, True, True, 0)
            else:
                body.pack_start(self.stack, False, False, 0)
            self.tabs = {}
            for name, make in (('Themes', self.themes_tab), ('Colours', self.colours_tab),
                               ('Terminal', self.terminal_tab), ('Status', self.status_tab),
                               ('Shape', self.shape_tab)):
                self.stack.add_named(make(), name)
                b = styled(Gtk.Button(label=name), 'qs-btn', 'ap-choice')
                b.connect('clicked', lambda _b, n=name: self.go(n))
                tabs.pack_start(b, True, True, 0)
                self.tabs[name] = b

            foot = margins(Gtk.Box(spacing=8), 10, 27 if big else 18, 10, 27 if big else 18)
            wrap = margins(styled(Gtk.EventBox(), 'qs-foot'), 0, 1, 1, 1)
            wrap.add(foot)
            self.note = text_label('', cls='ap-note')
            foot.pack_start(self.note, True, True, 0)
            self.undo = styled(Gtk.Button(label='Undo'), 'qs-btn')
            self.undo.set_tooltip_text('Back to the look before the last Apply')
            self.undo.connect('clicked', lambda *_: self.run(['undo']))
            self.apply = styled(Gtk.Button(label='Apply'), 'qs-btn', 'primary')
            self.apply.connect('clicked', lambda *_: self.run(self.words()))
            foot.pack_start(self.undo, False, False, 0)
            foot.pack_start(self.apply, False, False, 0)
            self.pack_start(panel.clamp(wrap) if big else wrap, False, False, 0)
            for editor in self.editors.values():    # filled now, so that all tabs keep one height
                editor.show_key()
            self.show_all()
            self.go('Themes')

        # -------- tabs
        def go(self, name):
            self.tab = name
            if big:
                self.about.set_text(ABOUT[name])    # the tab
            self.stack.set_visible_child_name(name)
            for title, button in self.tabs.items():
                set_class(button, 'on', title == name)
            if name == 'Themes':
                self.see_wallpaper()
            self.show_choice()

        def setting(self, tab, key):
            """The round button that selects a setting for the editor of its tab."""
            return Swatch(lambda: (colors.shown(self.chosen, key), self.chosen[key] is not None or not colors.follows(key),
                                   self.editors[tab].key == key, False),
                          self.titles[key], lambda: self.select(tab, key), 32)

        def select(self, tab, key):
            self.editors[tab].key = key
            self.show_choice()

        def with_editor(self, tab, top, key):
            page = Gtk.Box(orientation=vertical, spacing=14)
            page.pack_start(top, False, False, 0)
            self.editors[tab] = Editor(self, key)
            page.pack_start(self.editors[tab], False, False, 0)
            return page

        def colours_tab(self):
            grid = Gtk.Grid(row_spacing=2, column_spacing=4)
            for column, name in enumerate(('Accent', 'Background', 'Text'), 1):
                label = text_label(name, 0.5, 'ap-note')
                label.set_size_request(80, -1)
                grid.attach(label, column, 0, 1, 1)
            rows = [('', 'Everywhere', tuple(colors.GENERAL))]
            rows += [(part + '_', label, kinds) for part, (label, kinds) in colors.PARTS.items() if part != 'term']
            for row, (prefix, title, kinds) in enumerate(rows, 1):
                label = text_label(title, cls='ap-name')
                label.set_hexpand(True)
                grid.attach(label, 0, row, 1, 1)
                for column, kind in enumerate(colors.GENERAL, 1):
                    if kind in kinds:
                        grid.attach(self.setting('Colours', prefix + kind), column, row, 1, 1)
            return self.with_editor('Colours', grid, 'accent')

        def group(self, title, content):
            part = Gtk.Box(orientation=vertical, spacing=6)
            part.pack_start(text_label(title, cls='ap-name'), False, False, 0)
            part.pack_start(content, False, False, 0)
            return part

        def settings(self, tab, title, names):
            """A row of round buttons with names under them; names is {setting: name}."""
            row = Gtk.Box(homogeneous=True)
            for key, name in names.items():
                part = Gtk.Box(orientation=vertical, spacing=1)
                part.pack_start(self.setting(tab, key), False, False, 0)
                part.pack_start(text_label(name, 0.5, 'ap-note'), False, False, 0)
                row.pack_start(part, True, True, 0)
            return self.group(title, row)

        def terminal_tab(self):
            top = Gtk.Box(orientation=vertical, spacing=12)
            top.pack_start(self.settings('Terminal', 'Window', {
                'term_background': 'Background', 'term_text': 'Text', 'term_accent': 'Cursor'}), False, False, 0)
            top.pack_start(self.settings('Terminal', 'Colours of programs', {
                key: value[0] for key, value in colors.TERMINAL.items()}), False, False, 0)
            return self.with_editor('Terminal', top, 'term_background')

        def status_tab(self):
            top = Gtk.Box(orientation=vertical, spacing=12)
            for title, keys in (('CPU and RAM', ('load_normal', 'load_medium', 'load_high')),
                                ('Battery and messages', ('charging', 'discharging', 'alert', 'error'))):
                top.pack_start(self.settings('Status', title, {key: colors.SIGNALS[key][0] for key in keys}),
                               False, False, 0)
            return self.with_editor('Status', top, 'load_normal')

        def shape_tab(self):
            page = Gtk.Box(orientation=vertical, spacing=14)
            row = Gtk.Box(spacing=6, homogeneous=True)
            for value, (label, _) in colors.CORNERS.items():
                b = styled(Gtk.Button(label=label), 'qs-btn', 'ap-choice')
                b.connect('clicked', lambda _b, v=value: self.choose(corners=v))
                self.corners[value] = b
                row.pack_start(b, True, True, 0)
            page.pack_start(self.group('Corners', row), False, False, 0)
            row = Gtk.Box(spacing=6)
            row.pack_start(panel.setting_texts('Animations', 'Menus and panels slide and fade. Off: they are there at once') if big else
                           text_label('Animations', cls='ap-name'), True, True, 0)
            self.motion = Gtk.Switch()
            self.motion.set_valign(Gtk.Align.CENTER)
            self.motion.set_can_focus(False)
            self.motion.connect('notify::active', lambda s, _p: None if self.updating
                                else self.choose(motion=s.get_active()))
            row.pack_end(self.motion, False, False, 0)
            page.pack_start(row, False, False, 0)
            row = Gtk.Box(spacing=6)
            row.pack_start(text_label('Wallpaper', cls='ap-name'), True, True, 0)
            for where, label in (('desktop', 'Desktop…'), ('login', 'Login…'), ('lock', 'Lock…')) if not big else ():       # Settings has a page for it
                b = styled(Gtk.Button(label=label), 'qs-btn')
                b.set_valign(Gtk.Align.CENTER)
                b.connect('clicked', lambda _b, w=where: self.wallpaper(w))
                row.pack_start(b, False, False, 0)
            if not big:
                page.pack_start(row, False, False, 0)
            return page

        # -------- themes
        def themes_tab(self):
            page = Gtk.Box(orientation=vertical, spacing=10)
            self.cards = Gtk.Grid(row_spacing=6, column_spacing=6, column_homogeneous=True)
            if big:
                page.pack_end(self.cards, False, False, 0)
            else:
                scroll = Gtk.ScrolledWindow()
                scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
                scroll.set_propagate_natural_height(True)
                scroll.set_max_content_height(300)
                self.cards.set_margin_end(8)        # for the scroll bar
                scroll.add(self.cards)
                page.pack_start(scroll, True, True, 0)
            row = Gtk.Box(spacing=6)
            self.name = Gtk.Entry()
            self.name.set_max_length(20)
            self.name.set_placeholder_text('Name of an own theme')
            self.name.connect('changed', lambda *_: self.show_saving())
            self.name.connect('activate', lambda *_: self.save.clicked() if self.save.get_sensitive() else None)
            row.pack_start(self.name, True, True, 0)
            self.save = styled(Gtk.Button(label='Save'), 'qs-btn')
            self.save.connect('clicked', lambda *_: self.keep_theme())
            row.pack_start(self.save, False, False, 0)
            page.pack_end(row, False, False, 0)
            self.fill_themes()
            return page

        def see_wallpaper(self):
            """Offer the colours of the wallpaper. One that is new is looked at beside the page, in about 0.2 s."""
            path = picture.wallpaper()
            found = picture.known(path) if path else {}
            if found is None:
                if self.looking != path:
                    self.looking = path
                    threading.Thread(target=lambda: GLib.idle_add(self.offer, path, picture.look(path)), daemon=True).start()
            elif found != self.pictured:
                self.offer(path, found)

        def offer(self, path, found):
            if not self.gone and path == picture.wallpaper():
                self.pictured = found
                self.fill_themes()

        def fill_themes(self):
            for old in self.cards.get_children():
                old.destroy()
            own, columns, top = colors.own_themes(), 4 if big else 2, 0
            for title, themes in (('From the wallpaper', self.pictured), ('Yours', own), ('One colour', colors.SIMPLE), ('Known palettes', colors.PALETTES)):
                if themes:
                    label = margins(text_label(title, cls='ap-note'), 6 if top else 0, 0, 0, 2)
                    self.cards.attach(label, 0, top, columns, 1)
                    self.add_cards(themes, top + 1, columns, title == 'Yours')
                    top += 1 + (len(themes) + columns - 1) // columns
            self.cards.show_all()

        def add_cards(self, themes, top, columns, own):
            for i, (name, theme) in enumerate(themes.items()):
                b = styled(Gtk.Button(), 'ap-theme')
                b.set_relief(Gtk.ReliefStyle.NONE)
                area = Gtk.DrawingArea()
                area.set_size_request(-1, 48)
                area.connect('draw', self.draw_card, name, theme)
                b.add(area)
                b.connect('clicked', lambda _b, t=theme: self.choose(**colors.with_theme(self.chosen, t)))
                if own:
                    delete = icon_button('window-close-symbolic', tip='Delete this theme')
                    delete.image.set_pixel_size(12)
                    delete.set_halign(Gtk.Align.END)
                    delete.set_valign(Gtk.Align.START)
                    delete.connect('clicked', lambda _b, n=name: self.run(['delete', n]))
                    card, b = b, Gtk.Overlay()
                    b.add(card)
                    b.add_overlay(delete)
                self.cards.attach(b, i % columns, top + i // columns, 1, 1)

        def draw_card(self, area, cr, name, theme):
            s = colors.with_theme(self.chosen, theme)
            look, bar = colors.Look(s), colors.Look(s, 'bar')
            w, h = area.get_allocated_width(), area.get_allocated_height()
            round_box(cr, 1, 1, w - 2, h - 2, colors.LOOK.radius(8))
            cr.save()
            cr.clip()
            box(cr, 0, 0, w, h, s['background'])
            box(cr, 0, h - 13, w, 13, bar.colour('#101216'))
            box(cr, 0, h - 14, w, 1, look.colour('#3a4045'))
            box(cr, 12, h - 13, 20, 13, bar.colour('#1d355a'))
            box(cr, 12, h - 13, 20, 2, bar.colour('#6baaee'))
            for i, key in enumerate(colors.TERMINAL):
                box(cr, w - 60 + i * 8, h - 9, 6, 4, colors.shown(s, key))
            cr.arc(17, 18, 5, 0, 6.2832)
            cr.set_source_rgb(*rgb(look.colour('#6baaee')))
            cr.fill()
            write(cr, 30, 18, [(name, s['text'])])
            cr.restore()
            used = s == self.chosen
            round_box(cr, 1, 1, w - 2, h - 2, colors.LOOK.radius(8))
            cr.set_line_width(2 if used else 1)
            cr.set_source_rgb(*colors.LOOK.rgb('#6baaee' if used else '#3a4045'))
            cr.stroke()
            return False

        def show_saving(self):
            text = self.name.get_text()
            name = colors.theme_name(text)
            self.save.set_sensitive(bool(name) and not self.busy)
            self.save.set_tooltip_text('A theme that comes with it has this name' if text.strip() and not name
                                       else 'Apply these colours and save them under the name')

        def keep_theme(self):
            """The command saves what is applied, so the choice is applied first."""
            name = colors.theme_name(self.name.get_text())
            self.run(self.words(), lambda: self.run(['save', name], lambda: self.name.set_text('')))

        # -------- choosing
        def words(self):
            return ['set'] + ['%s=%s' % (k, {True: 'on', False: 'off', None: 'same'}.get(v, v))
                              for k, v in self.chosen.items()]

        def choose(self, moved=False, typed=False, **changes):
            if self.busy:
                return
            self.error = None
            self.chosen = colors.clean({**self.chosen, **changes})
            self.show_choice(moved, typed)

        def show_choice(self, moved=False, typed=False):
            """Show self.chosen in the controls, the picture and the colours of the panel."""
            look = colors.LOOK = colors.Look(self.chosen)
            self.updating = True
            self.motion.set_active(self.chosen['motion'])
            self.updating = False
            for value, button in self.corners.items():
                set_class(button, 'on', self.chosen['corners'] == value)
            editor = self.editors.get(self.tab)
            if editor:
                editor.show_key(moved, typed)
                self.ramps.load_from_data(editor.ramps().encode())
            self.provider.load_from_data(look.css(PANEL_CSS + (panel.STYLE if big else motion.CSS) + CSS.encode()))
            colors.repaint(panel)
            if not big:
                panel.insets = motion.corner_insets(look.radius(motion.RADIUS))
                panel.slide_cut()
            self.picture.queue_draw()
            self.stack.queue_draw()

            waiting = self.chosen != self.saved
            self.apply.set_sensitive(waiting and not self.busy)
            self.undo.set_sensitive(os.path.exists(os.path.join(colors.FOLDER, 'previous.json')) and not self.busy)
            self.default.set_sensitive(self.chosen != colors.DEFAULT and not self.busy)
            self.show_saving()
            set_class(self.note, 'error', bool(self.error))
            self.note.set_text(self.error or ('Applying…' if self.busy else 'Only shown here so far' if waiting else ''))
            self.note.set_tooltip_text(self.error)

        def drop(self):
            """The page is left: only what was applied stays."""
            if not self.busy and self.chosen != self.saved:
                self.chosen = dict(self.saved)
                self.error = None
                self.show_choice()

        # -------- doing it
        def run(self, words, then=None):
            if self.busy:
                return
            self.busy, self.error = True, None

            def done(error):
                self.busy, self.error = False, error
                self.saved = colors.read()
                if words[0] in ('save', 'delete'):
                    self.fill_themes()          # these do not change what is chosen
                elif not error:
                    self.chosen = dict(self.saved)
                self.show_choice()
                if then and not error:
                    then()
            self.show_choice()
            run_async([os.path.join(HERE, 'appearance')] + words, done)

        def wallpaper(self, where):
            spawn([os.path.join(HERE, 'appearance'), 'wallpaper', where])
            if not big:
                panel.leave()

    return Page()
