"""The symbols of the two buttons at the left end of the bar (2026-12-31), quick settings and the notifications, and the sign
that stands in the bar while do not disturb is on (2027-01-02). They are chosen on the Bar page of the settings window.
quick-tray draws those of the buttons; dwm draws the sign (quietpanel() in its panels.h), from a picture if it is not the usual one.

All are drawn like those of dwm's panels (panels.h), 16 pixels high with lines of 1.5. Besides them there are an eye with a
colour of its own (icons/sign-eye.svg), the logo of the system, if it comes with one, and pictures of the user: "own-" and a number, kept as ~/.config/bar-signs/BUTTON-NUMBER.png.
"""
import functools
import hashlib
import math
import os
import re

import cairo
import gi
gi.require_version('Gdk', '3.0')
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk     # noqa: E402

from . import choices   # noqa: E402

FOLDER = os.path.join(choices.CONFIG, 'bar-signs')
OURS = {'iris': os.path.join(os.path.dirname(os.path.abspath(__file__)), 'icons', 'sign-eye.svg')}
KEPT = 128              # pixels of a picture that is kept
MOST = 3                # pictures of the user for one button
SIZE = 16
NEON = (1.0, (0.6,)), (2.6, (1, 0.35))      # light close to the line and further away: how far in units, and how strong


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))


# ---------------------------------------------------------------- drawn ones; the pen has its colour already
def lines(cr, *lines):
    for (x, y), *others in lines:
        cr.move_to(x, y)
        for other in others:
            cr.line_to(*other)
    cr.stroke()


def box(cr, x, y, w, h, r):
    cr.new_sub_path()
    for cx, cy, a in ((x + w - r, y + r, -1.5708), (x + w - r, y + h - r, 0), (x + r, y + h - r, 1.5708), (x + r, y + r, 3.1416)):
        cr.arc(cx, cy, r, a, a + 1.5708)
    cr.close_path()


def power(cr):
    cr.arc(8, 8.75, 6.5, -0.95, 4.09)           # open at the top
    cr.stroke()
    cr.set_line_width(2)                        # on whole pixels
    lines(cr, ((8, 2), (8, 7)))


def menu(cr):
    cr.set_line_width(2)
    lines(cr, *(((2, y), (14, y)) for y in (3, 8, 13)))


def tiles(cr):
    for x in (1, 9):
        for y in (1, 9):
            box(cr, x, y, 6, 6, 1.25)
    cr.fill()


def dots(cr):
    for x in (3, 8, 13):
        for y in (3, 8, 13):
            cr.new_sub_path()
            cr.arc(x, y, 1.6, 0, 6.2832)
    cr.fill()


def sliders(cr):
    for y, x in ((3, 11), (8, 5), (13, 9.5)):
        cr.set_line_width(2)
        lines(cr, ((2, y), (x - 2.5, y)), ((x + 2.5, y), (14, y)))
        cr.set_line_width(1.5)
        cr.arc(x, y, 1.9, 0, 6.2832)
        cr.stroke()


def gear(cr):
    teeth, r, R = 8, 5.2, 7.25
    for i in range(teeth):
        a, half = i * 6.2832 / teeth, 6.2832 / teeth / 2
        for turn, radius in ((-half * 0.95, r), (-half * 0.42, R), (half * 0.42, R), (half * 0.95, r)):
            cr.line_to(8 + radius * math.cos(a + turn), 8 + radius * math.sin(a + turn))
    cr.close_path()
    cr.stroke()
    cr.arc(8, 8, 2.1, 0, 6.2832)
    cr.stroke()


def bell(cr):
    cr.move_to(3.25, 11.75)
    cr.line_to(3.25, 7.25)
    cr.curve_to(3.25, 4.4, 5.3, 2.25, 8.0, 2.25)
    cr.curve_to(10.7, 2.25, 12.75, 4.4, 12.75, 7.25)
    cr.line_to(12.75, 11.75)
    cr.stroke()
    lines(cr, ((1.75, 11.75), (14.25, 11.75)))
    cr.arc(8.0, 13.2, 1.9, 0, 3.1416)           # the clapper
    cr.fill()


def bubble(cr):
    x, y, w, h, r = 1.25, 2.25, 13.5, 9.5, 2.25
    cr.new_path()
    cr.arc(x + w - r, y + r, r, -1.5708, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
    cr.line_to(7.5, y + h)
    cr.line_to(4.25, 14.75)                     # to who speaks
    cr.line_to(4.25, y + h)
    cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
    cr.arc(x + r, y + r, r, 3.1416, 4.7124)
    cr.close_path()
    cr.stroke()


def letter(cr):
    box(cr, 1.25, 2.75, 13.5, 10.5, 1.5)
    cr.stroke()
    lines(cr, ((1.9, 4), (8, 8.75), (14.1, 4)))


def tray(cr):
    lines(cr, ((1.25, 9), (3.5, 2.75), (12.5, 2.75), (14.75, 9), (14.75, 13.25), (1.25, 13.25), (1.25, 9), (4.9, 9)),
          ((11.1, 9), (14.75, 9)))
    cr.arc_negative(8, 9, 3.1, 3.1416, 0)
    cr.stroke()


def flag(cr):
    lines(cr, ((3, 14.75), (3, 1.75), (13.25, 1.75), (10.75, 5.5), (13.25, 9.25), (3, 9.25)))


def slash(cr):
    """A line across what is drawn already, with a cut-out edge; for use in a group."""
    for operator, width in ((cairo.OPERATOR_CLEAR, 3.2), (cairo.OPERATOR_OVER, 1.4)):
        cr.set_operator(operator)
        cr.set_line_width(width)
        lines(cr, ((2, 1.2), (14, 14.8)))


def mute(cr):
    """A bell crossed out. dwm's panels.h has the same lines."""
    cr.push_group()
    bell(cr)
    slash(cr)
    cr.pop_group_to_source()
    cr.paint()


def enso(cr):
    """The circle of Zen, one stroke of a brush that runs dry."""
    steps, begin, turn = 60, -0.95, 5.7
    for side, order in ((1, range(steps + 1)), (-1, range(steps, -1, -1))):
        for i in order:
            part, a = i / steps, begin + turn * i / steps
            wide = 2.9 * (part / 0.06) ** 0.5 if part < 0.06 else 2.9 * (1 - part) ** 0.8 + 0.35
            r = 6.1 + side * wide / 2
            cr.line_to(8 + r * math.cos(a), 8 + r * math.sin(a))
    cr.close_path()
    cr.fill()


def gate(cr):
    """A torii: behind it, it is quiet."""
    cr.set_line_width(2)
    cr.move_to(1, 1.75)
    cr.curve_to(4, 3.1, 12, 3.1, 15, 1.75)
    cr.stroke()
    cr.set_line_width(1.5)
    lines(cr, ((2.5, 6.75), (13.5, 6.75)), ((4.25, 3.2), (3.75, 14.75)), ((11.75, 3.2), (12.25, 14.75)), ((8, 3.3), (8, 6.2)))


def eye(cr):
    cr.set_line_width(1.75)
    cr.move_to(1, 5.5)
    cr.curve_to(4, 11.3, 12, 11.3, 15, 5.5)
    cr.stroke()
    cr.set_line_width(1.5)
    lines(cr, ((2.9, 8.2), (1.5, 10.4)), ((5.3, 9.4), (4.4, 12)), ((8, 10), (8, 12.9)), ((10.7, 9.4), (11.6, 12)), ((13.1, 8.2), (14.5, 10.4)))


def sleep(cr):
    lines(cr, ((1.75, 6.25), (8.25, 6.25), (1.75, 14.25), (8.25, 14.25)), ((10.25, 1.75), (14.25, 1.75), (10.25, 6.75), (14.25, 6.75)))


DRAWN = {'quick': {'power': power, 'menu': menu, 'tiles': tiles, 'dots': dots, 'sliders': sliders, 'gear': gear},
         'notif': {'bell': bell, 'bubble': bubble, 'letter': letter, 'tray': tray, 'flag': flag},
         'quiet': {'mute': mute, 'enso': enso, 'gate': gate, 'eye': eye, 'sleep': sleep}}
NAMES = {'power': 'Power', 'menu': 'Menu', 'tiles': 'Tiles', 'dots': 'Dots', 'sliders': 'Sliders', 'gear': 'Gear',
         'bell': 'Bell', 'bubble': 'Message', 'letter': 'Letter', 'tray': 'Inbox', 'flag': 'Flag',
         'mute': 'Crossed-out bell', 'enso': 'Zen circle', 'gate': 'Torii', 'eye': 'Closed eye', 'sleep': 'Zz',
         'iris': 'Eye', 'system': 'Logo of the system', 'own': 'Own picture'}
PICTURES = {'quick': ('iris', 'system'), 'notif': (), 'quiet': ()}
USUAL = {'quick': 'power', 'notif': 'bell', 'quiet': 'mute'}


# ---------------------------------------------------------------- pictures
@functools.cache
def system_logo():
    """The file with the logo of the system, such as emblem-devuan; None if there is none."""
    icon = Gtk.IconTheme.get_default().lookup_icon('emblem-%s' % (GLib.get_os_info('ID') or ''), KEPT, Gtk.IconLookupFlags.FORCE_SVG)
    return icon.get_filename() if icon else None


def file_of(slot, name):
    """The file of a symbol that is a picture, if it is there."""
    path = system_logo() if name == 'system' else OURS.get(name) or os.path.join(FOLDER, slot + name.removeprefix('own') + '.png')
    return path if path and os.path.isfile(path) else None


def own(slot):
    """The pictures of the user for this button, the oldest first."""
    try:
        found = [e for e in os.scandir(FOLDER) if re.fullmatch(slot + r'(-[0-9a-f]{8})?\.png', e.name)]
    except FileNotFoundError:
        return []
    return ['own' + e.name[len(slot):-len('.png')] for e in sorted(found, key=lambda e: e.stat().st_mtime_ns)]


def title(name):
    return NAMES['own' if name.startswith('own') else name]


def names(slot):
    """What can be chosen for this button now."""
    return [*DRAWN[slot], *(name for name in PICTURES[slot] if file_of(slot, name)), *own(slot)]


def trimmed(path):
    """The picture without an empty edge, at most KEPT pixels wide and high. GLib.Error if it is none."""
    picture = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 2 * KEPT, 2 * KEPT, True).apply_embedded_orientation()
    w, h = picture.get_width(), picture.get_height()
    if picture.get_has_alpha():
        line, data = picture.get_rowstride(), picture.get_pixels()
        rows = [y for y in range(h) if max(data[y * line + 3:y * line + 4 * w:4]) > 24]
        columns = [x for x in range(w) if max(data[x * 4 + 3::line]) > 24]
        if not rows:
            raise GLib.Error('There is nothing to see in this picture')
        picture = picture.new_subpixbuf(columns[0], rows[0], columns[-1] + 1 - columns[0], rows[-1] + 1 - rows[0])
        w, h = picture.get_width(), picture.get_height()
    share = min(1, KEPT / max(w, h))
    return picture.scale_simple(max(1, round(w * share)), max(1, round(h * share)), GdkPixbuf.InterpType.BILINEAR)


def keep(slot, path):
    """Keep a copy of a picture of the user for this button and return its name. GLib.Error if it is none."""
    picture = trimmed(path)
    os.makedirs(FOLDER, exist_ok=True)
    number = hashlib.sha256(b'%d ' % picture.get_width() + picture.get_pixels()).hexdigest()[:8]    # the same one twice is one
    target = os.path.join(FOLDER, '%s-%s.png' % (slot, number))
    if not os.path.exists(target):
        picture.savev(target + '.new', 'png', [], [])
        os.replace(target + '.new', target)
    return 'own-' + number


def remove(slot, name):
    """Forget a picture of the user. Only the copy: the file it was made from stays."""
    path = file_of(slot, name)
    if path and name.startswith('own'):
        os.remove(path)


@functools.lru_cache(maxsize=16)
def loaded(path, _when, size):
    """(surface, width, height, is it a shape on nothing) of a picture in so many pixels; None if it is damaged."""
    try:
        picture = trimmed(path)
    except GLib.Error as e:
        print('%s: %s' % (path, e.message), flush=True)
        return None
    w, h = picture.get_width(), picture.get_height()
    share = size / max(w, h)
    small = picture.scale_simple(max(1, round(w * share)), max(1, round(h * share)), GdkPixbuf.InterpType.BILINEAR)
    shape = False
    if small.get_has_alpha():
        line, data, w4 = picture.get_rowstride(), picture.get_pixels(), 4 * w
        alphas = b''.join(data[y * line + 3:y * line + w4:4] for y in range(h))
        shape = sum(a < 64 for a in alphas) > 0.08 * len(alphas)
    return Gdk.cairo_surface_create_from_pixbuf(small, 1, None), small.get_width(), small.get_height(), shape


def draw(cr, slot, name, colour, one_colour=True, scale=1.0):
    """The symbol in a square of 16 units at the origin. scale is how many pixels a unit has, for sharp pictures. A picture
    that is a shape on nothing gets the colour of the bar if it is wanted."""
    if name not in DRAWN[slot]:
        path = file_of(slot, name)
        found = path and loaded(path, os.stat(path).st_mtime_ns, max(1, round(SIZE * scale)))
        if found:
            surface, w, h, shape = found
            cr.save()
            cr.scale(1 / scale, 1 / scale)
            x, y = round((SIZE * scale - w) / 2), round((SIZE * scale - h) / 2)
            if shape and one_colour:
                cr.set_source_rgb(*colour)
                cr.mask_surface(surface, x, y)
            else:
                cr.set_source_surface(surface, x, y)
                cr.paint()
            cr.restore()
            return
        name = USUAL[slot]                      # it is gone
    cr.save()
    cr.set_source_rgb(*colour)
    cr.set_line_width(1.5)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    DRAWN[slot][name](cr)
    cr.restore()


def neon(cr, symbol, scale):
    """Paint a symbol (a group of cairo) like a neon tube: a brighter line with light around it, in its own colours.
    scale is as in draw()."""
    def spread(pattern, far, across):
        """Gauss' curve with that many pixels, in one direction."""
        reach = math.ceil(2.5 * far)
        parts = [(i, math.exp(-i * i / (2 * far * far))) for i in range(-reach, reach + 1)]
        whole = sum(part for _, part in parts)
        cr.push_group()
        cr.set_operator(cairo.OPERATOR_ADD)
        for i, part in parts:
            cr.save()
            cr.translate(*((i / scale, 0) if across else (0, i / scale)))
            cr.set_source(pattern)
            cr.paint_with_alpha(part / whole)
            cr.restore()
        return cr.pop_group()
    cr.save()
    cr.set_operator(cairo.OPERATOR_ADD)
    for far, strength in NEON:
        light = spread(spread(symbol, far * scale, True), far * scale, False)
        cr.set_source(light)
        for part in strength:
            cr.paint_with_alpha(part)
    cr.restore()
    cr.push_group()
    cr.set_source(symbol)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_ADD)
    cr.paint_with_alpha(0.3)                    # brighter, but not whiter: red would turn pink
    cr.pop_group_to_source()
    cr.paint()


def put(cr, symbol, shines, scale):
    if shines:
        neon(cr, symbol, scale)
    else:
        cr.set_source(symbol)
        cr.paint()


def for_dwm(path, name, one_colour, size):
    """Keep the sign for do not disturb as a picture for dwm, in so many pixels. The line that tells dwm what it is: a shape
    that gets the colour of the bar, or a picture with colours of its own."""
    if name not in names('quiet'):              # it is gone
        name = USUAL['quiet']
    picture, scale = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size), size / SIZE
    cr = cairo.Context(picture)
    cr.scale(scale, scale)
    draw(cr, 'quiet', name, (1, 1, 1), one_colour, scale)
    os.makedirs(FOLDER, exist_ok=True)
    picture.write_to_png(path + '.new')
    os.replace(path + '.new', path)
    return 'bar quiet %s\n' % ('shape' if name in DRAWN['quiet'] or one_colour and is_shape('quiet', name) else 'picture')


def stamp(slot, name):
    """Changes when the picture with this name does; 0 for a drawn one."""
    path = file_of(slot, name) if name not in DRAWN[slot] else None
    return os.stat(path).st_mtime_ns if path else 0


def is_shape(slot, name):
    """Can this picture have the colour of the bar?"""
    path = file_of(slot, name) if name not in DRAWN[slot] else None
    found = path and loaded(path, os.stat(path).st_mtime_ns, SIZE)
    return bool(found and found[3])


def can_colour(slot, name):
    """Can this symbol have any colour? Only a picture that fills its ground cannot."""
    return name in DRAWN[slot] or not file_of(slot, name) or is_shape(slot, name)
