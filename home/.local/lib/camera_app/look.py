"""Colours, buttons and labels. On the desktop of devuan-config they come from its panels, with the theme chosen there."""
from .base import DESKTOP

if DESKTOP:
    from bar_panels.colors import LOOK
    from bar_panels.ui import CSS, icon_button, margins, set_class, styled, text_label
    CSS = CSS.replace(b'.qs ', b'.camera ')
else:
    import locale

    from gi.repository import Gtk, Pango

    locale.setlocale(locale.LC_TIME, 'C')       # GTK took the language of the user, but the program speaks English
    CSS = b"""
.camera label { color: #c0c6cb; }
button.qs-icon { background-image: none; background-color: transparent; border: none; border-radius: 6px;
  box-shadow: none; text-shadow: none; padding: 4px; min-width: 0; min-height: 0; color: #c0c6cb; -gtk-icon-shadow: none; }
button.qs-icon:hover { background-color: #1e2430; color: #e2e4e8; }
button.qs-icon.on, button.qs-icon.on:hover { color: #6baaee; }
button.qs-icon:disabled { color: #434b52; }
button.qs-btn { background-image: none; background-color: #13161c; color: #a9bbc5; border: 1px solid #2b3238;
  border-radius: 6px; padding: 3px 12px; min-height: 0; box-shadow: none; text-shadow: none; font-size: 9pt; }
button.qs-btn:hover { background-color: #1a1f26; border-color: #394047; }
button.qs-btn.primary { background-color: #3760a3; border-color: #3760a3; }
button.qs-btn.primary:hover { background-color: #416cb2; border-color: #416cb2; }
button.qs-btn:hover label, button.qs-btn.primary:not(:disabled) label { color: #e2e4e8; }
.camera scale { padding: 0 4px; }
.camera scale trough { background-color: #262c32; background-image: none; border: none; border-radius: 2px; min-height: 4px; }
.camera scale highlight { background-color: #6baaee; background-image: none; border: none; border-radius: 2px; min-height: 4px; }
.camera scale slider { background-color: #d8dbde; background-image: none; border: 3px solid #0f1216;
  border-radius: 50%; box-shadow: none; min-width: 12px; min-height: 12px; margin: -8px; }
.camera scale slider:hover { background-color: #e9ebed; }
.camera scrollbar, .camera scrollbar slider { min-width: 3px; border: none; background-image: none; }
.camera scrollbar { background-color: transparent; }
.camera scrollbar slider { background-color: #2b3238; border-radius: 2px; }
"""

    class LOOK:
        """The colours as they are written."""

        @staticmethod
        def rgb(colour):
            """For cairo: three numbers from 0 to 1."""
            return tuple(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))

        @staticmethod
        def css(sheet):
            return sheet

    def margins(w, top, end, bottom, start):
        w.set_margin_top(top)
        w.set_margin_end(end)
        w.set_margin_bottom(bottom)
        w.set_margin_start(start)
        return w

    def styled(w, *classes):
        for name in classes:
            w.get_style_context().add_class(name)
        return w

    def set_class(w, name, wanted):
        context = w.get_style_context()
        (context.add_class if wanted else context.remove_class)(name)

    def icon_button(icon, cls='qs-icon', tip=None):
        b = styled(Gtk.Button(), cls)
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
        b.image.set_pixel_size(16)
        b.add(b.image)
        if tip:
            b.set_tooltip_text(tip)
        return b

    def text_label(markup, xalign=0.0, cls=None):
        label = Gtk.Label(xalign=xalign)
        label.set_markup(markup)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        return styled(label, cls) if cls else label
