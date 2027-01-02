"""The page about quick settings, the small window that the Super key opens: what is in it, and in which order."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa: E402

from . import desktop  # noqa: E402
from .devices import backlight  # noqa: E402
from .power import CARE_LIMIT, battery  # noqa: E402
from .ui import icon_or, margins, styled  # noqa: E402

ABOUT = {       # of the tiles
    'wifi': ('network-wireless-symbolic', 'Turns Wi-Fi off and on. Its arrow opens the networks'),
    'bluetooth': ('bluetooth-active-symbolic', 'Turns Bluetooth off and on. Its arrow opens the devices'),
    'air': ('airplane-mode-symbolic', 'Wi-Fi and Bluetooth off with one click, and back as they were with the next'),
    'dnd': ('notifications-disabled-symbolic', 'Only alerts get through while it is on'),
    'mic': ('audio-input-microphone-symbolic', 'Mutes the microphone for every program'),
    'camera': ('camera-web-symbolic', 'Cuts the camera off for every program. Its arrow opens the camera program'),
    'power': ('power-profile-balanced-symbolic', 'Each click takes the next power mode. Its arrow lists them all'),
    'kbd': ('input-keyboard-symbolic', 'Each click makes the light of the keys one step stronger, the last one turns it off'),
    'night': ('weather-clear-night-symbolic', 'Warmer colours for the evening. The moon beside the brightness does the same'),
    'care': ('battery-good-symbolic', 'Charging stops at %d %%, which lets the battery last more years' % CARE_LIMIT),
}
SLIDERS = (
    ('light', 'display-brightness-symbolic', 'Brightness', 'With the moon for night light beside it'),
    ('volume', 'audio-volume-high-symbolic', 'Volume', 'Its arrow opens the list of speakers and headphones'),
    ('mic', 'audio-input-microphone-symbolic', 'Microphone', 'How loud others hear you. Its arrow opens the list of microphones'),
)
BOTTOM = (
    ('battery', 'battery-good-symbolic', 'Battery', 'How full it is, and for how long that is enough'),
    ('touchpad', 'input-touchpad-symbolic', 'Touchpad', 'Opens its speed, scrolling and swipes'),
    ('look', 'applications-graphics-symbolic', 'Appearance', 'Opens the themes, colours and wallpapers'),
    ('shot', icon_or('screen-cut-symbolic', 'edit-cut-symbolic'), 'Screenshot', 'Takes a picture of the screen, as the Print key does'),
)


class QuickPage:
    def rebuild_quick(self):
        box, now = self.quick_box, desktop.load()
        self.clear(box)
        title = Gtk.Box()
        title.pack_start(self.part('Tiles'), True, True, 0)
        if any(now[key] for key in desktop.QUICK):
            usual = margins(styled(Gtk.Button(label='Reset all'), 'qs-link'), 10, 12, 0, 0)
            usual.connect('clicked', lambda *_: self.set_quick(**{key: [] for key in desktop.QUICK}))
            title.pack_end(usual, False, False, 0)
        box.pack_start(title, False, False, 0)
        self.part_note(box, 'The large switches, two in a line. The arrows move one further to the front or to the back, the switch takes it out.')
        here = {tile.key for tile in self.tiles if tile.here}
        names = [name for name in desktop.tile_order(now) if name in here]
        light = bool(backlight()[1])
        for i, name in enumerate(names):
            icon, about = ABOUT[name]
            self.setting_place(box, icon, desktop.TILES[name], about, ('Further to the front', 'Further to the back'), i, len(names),
                               lambda step, i=i: self.move_tile(names[i], names[i + step]),
                               desktop.has_tile(now, name, light), lambda on, n=name: self.set_tile(n, on))

        there = {'light': light, 'mic': self.audio.has_mic, 'battery': battery() is not None, 'touchpad': 'touchpad' in self.rows}
        for title, note, rows in (('Sliders', None, SLIDERS), ('Line at the bottom', 'The buttons for all settings and for shutting down always stay.', BOTTOM)):
            box.pack_start(self.part(title), False, False, 0)
            if note:
                self.part_note(box, note)
            for name, icon, label, about in rows:
                if there.get(name, True):
                    key = name if rows is BOTTOM else 'slider ' + name
                    self.setting_switch(box, icon, label, about, key not in now['quick_hide'], lambda on, k=key: self.set_quick_part(k, on))
        box.show_all()

    def set_quick(self, **changes):
        desktop.save(**changes)
        self.after_click(self.rebuild_quick)

    def set_tile(self, name, on):
        now = desktop.load()
        hide, more = ([n for n in now[key] if n != name] for key in ('tiles_hide', 'tiles_more'))
        self.set_quick(tiles_hide=hide + [name] * (not on), tiles_more=more + [name] * (on and name in desktop.EXTRA))

    def move_tile(self, name, other):
        """These two change places; one that this computer does not have keeps its own."""
        order = desktop.tile_order(desktop.load())
        a, b = order.index(name), order.index(other)
        order[a], order[b] = order[b], order[a]
        self.set_quick(tiles_order=[] if order == list(desktop.TILES) else order)

    def set_quick_part(self, name, on):
        self.set_hidden('quick_hide', name, not on)
        self.after_click(self.rebuild_quick)        # without the brightness, night light gets a tile
