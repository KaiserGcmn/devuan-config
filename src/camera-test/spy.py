"""Write where the buttons of the program's windows are to ~/spots, for desk.py."""
import json
import os

from gi.repository import Gtk

HOME = os.environ['HOME']


def walk(w, found):
    if isinstance(w, (Gtk.Button, Gtk.Scale)) and w.get_mapped():
        a, top = w.get_allocation(), w.get_toplevel()
        x, y = w.translate_coordinates(top, a.width // 2, a.height // 2)
        _, left, above = top.get_window().get_origin()
        name = (w.get_label() or w.get_tooltip_text() or '?') if isinstance(w, Gtk.Button) else \
            'slider %d' % sum(k.startswith('slider') for k in found)
        found[name] = left + x, above + y, w.is_sensitive(), a.width
    if isinstance(w, Gtk.Label) and w.get_mapped() and w.get_text():
        found['texts'].append(w.get_text())
    if isinstance(w, Gtk.Container):
        w.forall(walk, found)


def write(more=lambda window, found: None):
    found = {'texts': [], 'dialog': False}
    for w in Gtk.Window.list_toplevels():
        walk(w, found)
        found['dialog'] |= isinstance(w, Gtk.FileChooserDialog)
        more(w, found)
    with open(HOME + '/spots.new', 'w') as f:
        json.dump(found, f)
    os.replace(HOME + '/spots.new', HOME + '/spots')
    return True
