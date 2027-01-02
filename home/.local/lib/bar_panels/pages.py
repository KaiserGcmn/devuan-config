"""What the panel of quick settings (panel.py) and the big settings window (settings.py) share: the state,
the tiles, the sliders and what all pages need. Each page is a class of its own, in page_*.py."""
import json
import os
import shutil
import subprocess
import sys
import time

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import common, desktop  # noqa: E402
from .audio import Audio  # noqa: E402
from .bluetooth import Bluetooth  # noqa: E402
from .common import DND_LEVEL, DWM_DND, STATE, dnd_level, esc, run_async, save_choice, spawn  # noqa: E402
from .devices import (  # noqa: E402
    CAMERA_STATE, CAMERA_SWITCH, KBD_NAMES, backlight, camera_state, kbd_light, night_light)
from .network import AIRPLANE, Network, signal_icon  # noqa: E402
from .page_bluetooth import BluetoothPage  # noqa: E402
from .page_power import PowerPages  # noqa: E402
from .page_sound import SoundPages  # noqa: E402
from .page_touchpad import TouchpadPage  # noqa: E402
from .page_wifi import WifiPage  # noqa: E402
from .power import battery, battery_details, power_icon  # noqa: E402
from .rows import Rows  # noqa: E402
from .ui import Tile, icon_button, icon_or, margins, show_if, text_label  # noqa: E402


class Pages(WifiPage, BluetoothPage, SoundPages, PowerPages, TouchpadPage, Rows):
    """A window with these pages calls begin(), makes its layout with the parts below and calls run() when
    it is opened; that fills it.
    It has self.stack, whose pages have the names that go() knows, and:

      fit()            the content has another height now
      step_aside()     something else opens: the panel closes, the big window stays
      shows(name)      this page can be seen
    """
    BIG = False                     # the window has room and stays open
    alone = False                   # only one page can be seen, and not the main one

    def begin(self):
        self.updating = self.running = False
        self.touched = {'volume': 0.0, 'light': 0.0, 'mic': 0.0}
        self.pending = {}
        self.wifi_open = self.bt_open = None    # the expanded row of each list
        self.bt_adding, self.bt_sig = False, None   # searching for new devices; what the page shows
        self.wifi_error, self.bt_error, self.bt_busy = {}, {}, {}
        self.wifi_busy = {}                     # these three are keyed by (adapter, ssid)
        self.wifi_need_pw = set()
        self.wifi_dev = None                    # interface of the adapter chosen on the Wi-Fi page
        self.power_busy = self.power_error = self.power_failed = self.power_sig = None
        self.cam_busy = self.cam_error = None   # the camera is being switched; why it failed
        self.care_busy = self.care_error = None    # the same for battery care
        self.session_open = self.session_error = None    # the action that asks first; why it failed
        self.touchpad_wish = {}         # what is not saved yet

        self.session = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.net = Network(self.net_changed)
        self.bt = Bluetooth(self.bt_changed)
        self.bt.start()
        self.updated = -common.FRESH
        self.audio = Audio(self.audio_changed, self.streams_changed if self.BIG else None)
        self.dnd, self.dnd_asked, self.night = 0, False, None
        self.appearance = None                  # its page is made when it is opened
        self.read_quick()

    def run(self):
        self.running = True
        self.connect('destroy', self.on_destroy)
        self.session.signal_subscribe('org.freedesktop.Notifications', 'org.freedesktop.DBus.Properties',
                                      'PropertiesChanged', '/org/freedesktop/Notifications', None,
                                      Gio.DBusSignalFlags.NONE, self.on_dunst_props)
        if not self.is_fresh():
            self.update_all()
        self.wait_for_answers()
        GLib.timeout_add_seconds(2, lambda: self.running and self.tick())

    def wait_for_answers(self):
        """The sound server and dunst answer within some thousandths of a second. Without this the window would
        appear with old states and change right away. Whoever takes longer is not waited for."""
        late = []
        timer = GLib.timeout_add(100, lambda: late.append(True))
        while (self.audio.asked or self.dnd_asked) and not late:
            GLib.MainContext.default().iteration(True)
        if not late:
            GLib.source_remove(timer)

    def is_fresh(self):
        if self.bt.queued:          # its news waits a moment in case there is more
            self.bt.read()
            self.updated = -common.FRESH
        return time.monotonic() - self.updated < common.FRESH

    def read_quick(self):
        """What quick settings shows. The settings window always shows everything."""
        self.quick = desktop.DEFAULTS if self.BIG else desktop.load()

    def update_all(self):
        """Fill everything that is seen first with what is true now."""
        self.read_quick()
        if not self.alone:
            self.audio.read()
            self.dnd_asked = True
            dnd_level(self.session, self.set_dnd)
            self.update_tiles(afresh=True)
            self.update_audio()
        self.stack.show_all()
        self.tick()
        if not self.alone:
            self.update_night()     # last: xrandr has had time to answer
        self.updated = time.monotonic()

    def shows(self, name):
        return self.stack.get_visible_child_name() == name

    def make_tiles(self):
        self.t_wifi = Tile('network-wireless-signal-excellent-symbolic', 'Wi-Fi', self.toggle_wifi, self.open_network)
        self.t_wifi.status.set_ellipsize(Pango.EllipsizeMode.MIDDLE)     # keeps the 2.4GHz or 5GHz at the end
        self.t_bt = Tile('bluetooth-active-symbolic', 'Bluetooth', self.toggle_bt, lambda: self.go('bluetooth'))
        self.t_air = Tile('airplane-mode-symbolic', 'Airplane mode', self.toggle_airplane)
        self.t_dnd = Tile('notifications-disabled-symbolic', 'Do not disturb', self.toggle_dnd)
        self.t_mic = Tile('audio-input-microphone-symbolic', 'Microphone', self.toggle_mic)
        # The arrow opens the camera program, which turns the camera on for itself if the tile is off.
        self.t_cam = Tile('camera-web-symbolic', 'Camera', self.toggle_camera,
                          self.open_camera if shutil.which('camera') else None)
        self.t_cam.buttons[-1].set_tooltip_text('Photo, video, QR code, document')
        self.t_power = Tile(power_icon('auto'), 'Power mode', self.cycle_power, lambda: self.go('power'))
        self.t_kbd = Tile(icon_or('keyboard-brightness-symbolic', 'input-keyboard-symbolic'), 'Keyboard light',
                          self.cycle_kbd)
        # Without the row for the brightness, which has the moon, or if it is asked for (desktop.has_tile()).
        self.t_night = Tile(icon_or('weather-clear-night-symbolic', 'night-light-symbolic'), 'Night light',
                            lambda: self.update_night(not self.night))
        self.t_night.here = False
        self.t_care = Tile('battery-good-symbolic', 'Battery care', self.toggle_care)
        self.tiles = (self.t_wifi, self.t_bt, self.t_air, self.t_dnd, self.t_mic, self.t_cam, self.t_power, self.t_kbd, self.t_night, self.t_care)
        for tile, name in zip(self.tiles, desktop.TILES):
            tile.key = name
        self.tile_grid, self.tiles_here = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True), []
        return self.tile_grid

    def place_tiles(self, afresh=False):
        """Only what this computer has gets a tile. What goes while the window is open stays until it is opened
        again (afresh): the other tiles must not jump away from the pointer."""
        if self.alone:
            return
        light, order = bool(backlight()[1]), desktop.tile_order(self.quick)
        here = [t for t in sorted(self.tiles, key=lambda t: order.index(t.key))
                if t.here and desktop.has_tile(self.quick, t.key, light) or not afresh and t in self.tiles_here]
        if here == self.tiles_here:
            return
        for tile in self.tiles_here:
            self.tile_grid.remove(tile)
        for i, tile in enumerate(here):
            self.tile_grid.attach(tile, i % 2, i // 2, 1, 1)
            tile.show_all()
        self.tiles_here = here
        self.fit()

    def make_sliders(self, arrows=True):
        """The rows for the screen, the volume and the microphone. arrows: buttons that open the pages."""
        def arrow(tip, page):
            b = icon_button('go-next-symbolic', tip=tip)
            b.connect('clicked', lambda *_: self.go(page))
            return b
        self.light_icon = icon_button('display-brightness-symbolic')
        self.light_icon.set_can_focus(False)
        self.night_btn = icon_button(icon_or('weather-clear-night-symbolic', 'night-light-symbolic'))
        self.night_btn.connect('clicked', lambda *_: self.update_night(not self.night))
        self.light_scale, self.light_value, light = self.light_row = self.slider_row(
            self.light_icon, self.on_light, self.night_btn if arrows else None)    # else the page has a switch for it
        self.mute_btn = icon_button('audio-volume-high-symbolic', tip='Mute')
        self.mute_btn.connect('clicked', lambda *_: spawn(['pactl', 'set-sink-mute', '@DEFAULT_SINK@', 'toggle']))
        self.vol_scale, self.vol_value, volume = self.volume_row = self.slider_row(
            self.mute_btn, self.on_volume, arrow('Sound output', 'sound') if arrows else None)
        self.mic_btn = icon_button('audio-input-microphone-symbolic', tip='Mute the microphone')
        self.mic_btn.connect('clicked', lambda *_: self.toggle_mic())
        self.mic_scale, self.mic_value, mic = self.mic_row = self.slider_row(
            self.mic_btn, self.on_mic_volume, arrow('Sound input', 'input') if arrows else None)
        return light, volume, mic

    def make_battery(self):
        """The line about the battery, and the longer one for the power page."""
        self.bat_icon = Gtk.Image()
        self.bat_icon.set_pixel_size(18)
        self.bat_label = text_label('')
        self.power_bat = margins(text_label(''), 12, 22, 2, 22)

    def open_page(self, name):
        """Show the page and fill it."""
        if name != 'bluetooth' and self.bt_adding:
            self.bt_adding = False
            self.bt.discover(False)
        if name == 'appearance' and self.appearance is None:
            from .appearance import make_page     # only when it is opened
            self.appearance = make_page(self)
            self.stack.add_named(self.appearance, 'appearance')
        elif name != 'appearance' and self.appearance is not None:
            self.appearance.drop()
        self.stack.set_visible_child_name(name)
        if name == 'wifi':
            self.net.scan()
            self.rebuild_wifi()
        elif name == 'bluetooth':
            self.rebuild_bt()
        elif name == 'sound':
            self.rebuild_sound()
        elif name == 'input':
            self.rebuild_input()
        elif name == 'power':
            self.rebuild_power()
        elif name == 'touchpad':
            self.opened = None
            self.rebuild_touchpad()
        elif name == 'session':
            self.session_open = self.session_error = None
            self.rebuild_session()

    def slider_row(self, left, on_change, more):
        for b in (left, more) if more else (left,):
            b.image.set_pixel_size(18)
        row = Gtk.Box(spacing=8)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_can_focus(False)
        scale.connect('value-changed', on_change)
        value = text_label('', 1.0, 'qs-value')
        value.set_width_chars(5)
        row.pack_start(left, False, False, 0)
        row.pack_start(scale, True, True, 0)
        row.pack_start(value, False, False, 0)
        if more:
            row.pack_start(more, False, False, 0)
        return scale, value, row

    def update_tiles(self, afresh=False):
        kind, name, strength = self.net.summary()
        wifi_on = self.net.wifi_enabled()
        if kind == 'wifi':
            icon, status, tip = signal_icon(strength), name, 'Connected to %s' % name
        elif kind == 'wired':
            icon, status, tip = 'network-wired-symbolic', name, 'Wired: %s' % name
        elif kind == 'connecting':
            icon, status, tip = 'network-wireless-signal-none-symbolic', 'Connecting', 'Connecting to %s' % name
        elif wifi_on:
            icon, status, tip = 'network-wireless-signal-none-symbolic', 'Not connected', None
        else:
            icon, status, tip = 'network-wireless-offline-symbolic', 'Off', None
        radio, cable = bool(self.net.wifi_devices()), kind == 'wired'
        self.t_wifi.set_title('Wi-Fi' if radio else 'Cable')
        if radio:
            self.t_wifi.set(wifi_on, status, icon, True, tip)
        else:
            self.t_wifi.set(cable, 'Connected' if cable else 'Connecting' if kind == 'connecting' else 'Not connected',
                            'network-wired-symbolic', bool(self.net.wired_devices() or self.net.wired_devices(managed=False)), tip if cable else None)

        connected = [d['name'] for d in self.bt.devices() if d['connected']] if self.bt.powered else []
        self.t_bt.set(self.bt.powered, connected[0] if connected else 'On' if self.bt.powered else 'Off',
                      'bluetooth-active-symbolic' if self.bt.powered else 'bluetooth-disabled-symbolic',
                      self.bt.available, 'Connected to ' + ', '.join(connected) if connected else None)
        air, dnd, a = os.path.exists(AIRPLANE), self.dnd >= DND_LEVEL, self.audio
        self.t_air.set(air, 'On' if air else 'Off', sensitive=air or radio or self.bt.available)
        self.t_dnd.set(dnd, 'On' if dnd else 'Off', tip='Only alerts get through' if dnd else None)
        self.t_mic.set(a.has_mic and not a.mic_muted, 'None' if not a.has_mic else 'Muted' if a.mic_muted else 'On',
                       'microphone-sensitivity-muted-symbolic' if a.mic_muted else 'audio-input-microphone-symbolic',
                       a.has_mic)
        self.update_camera()
        self.update_kbd()
        self.update_power()
        self.update_care()
        show_if(self.mic_row[2], a.has_mic and self.has_part('slider mic'))
        show_if(self.volume_row[2], self.has_part('slider volume'))
        self.show_light()
        self.place_tiles(afresh)

    def show_light(self):
        there = bool(backlight()[1])
        show_if(self.light_row[2], there and self.has_part('slider light'))
        self.t_night.here = self.night is not None

    def has_part(self, name):
        return name not in self.quick['quick_hide']

    def update_camera(self):
        state = camera_state()
        status = 'Switching...' if self.cam_busy else {'on': 'On', 'off': 'Off', 'none': 'None'}[state]
        tip = self.cam_error or ('Off for every program' if state == 'off' else None)
        self.t_cam.set(state == 'on', status, 'camera-disabled-symbolic' if state == 'off' else 'camera-web-symbolic',
                       state != 'none', tip)

    def update_kbd(self, level=None):
        k = kbd_light()
        if k is None:
            self.t_kbd.set(False, 'None', sensitive=False)
            return
        _, now, top = k
        level = now if level is None else level
        status = KBD_NAMES[level] if top == len(KBD_NAMES) - 1 else '%d %%' % round(100 * level / top)
        self.t_kbd.set(level > 0, status)

    def tick(self):
        cur, top = backlight()
        if top and time.monotonic() - self.touched['light'] > 0.8:
            self.set_scale(self.light_scale, round(100 * cur / top))
            self.light_value.set_text('%d %%' % round(100 * cur / top))
        self.show_light()
        self.update_power()     # the mode can change outside the panel (Super+P), the charger too
        self.update_kbd()       # the Fn keys change the keyboard light
        self.update_camera()
        self.update_care()
        self.place_tiles()
        b = battery()
        self.power_bat.set_visible(b is not None)
        shown = b is not None and self.has_part('battery')
        show_if(self.bat_icon, shown)
        if b is None:
            self.bat_label.set_text('')
        else:
            pct, icon, text, low = b
            self.bat_icon.set_from_icon_name(icon, Gtk.IconSize.BUTTON)
            self.bat_label.set_markup("<span foreground='%s' weight='bold'>%d %%</span>"
                                      "<span foreground='#8a959d'>  %s</span>"
                                      % ('#e5646e' if low else '#dcdfe3', pct, esc(text)))
            self.power_bat.set_markup(self.bat_label.get_label() + battery_details())
            if not shown:
                self.bat_label.set_text('')
        return True

    def set_scale(self, scale, value):
        self.updating = True
        scale.set_value(value)
        self.updating = False

    def set_switch(self, switch, on):
        self.updating = True
        switch.set_active(on)
        self.updating = False

    def net_changed(self):
        if not self.running:        # nobody has asked for the window yet
            self.updated = -common.FRESH
            return
        self.update_tiles()
        self.news('wifi', lambda: self.form or self.rebuild_wifi())     # the form for an address stays as it is

    def held(self):
        window = self.get_window()
        if window is None:
            return False
        return bool(window.get_device_position(window.get_display().get_default_seat().get_pointer())[3] & Gdk.ModifierType.BUTTON1_MASK)

    def news(self, page, make, wait=0, key=None):
        """Make the list of a page again, if it is shown, because something changed outside. Not while the mouse
        button is down, nor before a click that is on its way: what it was meant for would be gone, and the click lost."""
        key = key or page               # a page can have lists that change apart from each other
        if key in self.pending or not self.running or not self.shows(page):
            return

        def look():
            del self.pending[key]
            if self.held() or Gdk.events_pending():     # in this order: asking for the button brings the events
                self.news(page, make, 50, key)
            elif self.running and self.shows(page):
                make()
                self.check_resize()         # now, not with the next picture: until then a click meets nothing
            return False
        self.pending[key] = GLib.timeout_add(wait, look, priority=GLib.PRIORITY_DEFAULT_IDLE)

    def bt_changed(self):
        if not self.running:
            self.updated = -common.FRESH
            return
        self.update_tiles()
        self.news('bluetooth', lambda: self.typing() or self.bt_signature() != self.bt_sig and self.rebuild_bt())

    def set_dnd(self, level):
        self.dnd, self.dnd_asked = level, False
        self.update_tiles()

    def on_dunst_props(self, conn, sender, path, iface, signal_name, params):
        changed = params.unpack()[1]
        if 'pauseLevel' in changed:
            self.set_dnd(changed['pauseLevel'])

    def toggle_airplane(self):
        os.makedirs(STATE, mode=0o700, exist_ok=True)
        if os.path.exists(AIRPLANE):
            try:
                with open(AIRPLANE) as f:
                    saved = json.load(f)
            except (OSError, ValueError):
                saved = {}
            os.remove(AIRPLANE)
            if saved.get('wifi', True):
                self.net.set_wifi(True)
            if saved.get('bt'):
                self.bt.set_power(True)
        else:
            with open(AIRPLANE, 'w') as f:
                json.dump({'wifi': self.net.wifi_enabled(), 'bt': self.bt.powered}, f)
            self.net.set_wifi(False)
            if self.bt.powered:
                self.bt.set_power(False)
        self.update_tiles()

    def toggle_dnd(self):
        # The tile shows the state, so dwm-dnd's own pop-up is skipped.
        env = dict(os.environ, DWM_DND_DUNSTIFY='true')
        subprocess.run([DWM_DND, 'off' if self.dnd >= DND_LEVEL else 'on'], env=env,
                       stdout=subprocess.DEVNULL, timeout=5)

    def update_night(self, on=None):
        """Shows the state of night light; on switches it first."""
        try:
            self.night = night_light(on)
            tip = {True: 'Night light is on', False: 'Night light is off',
                   None: 'Night light: not supported by this display driver'}[self.night]
        except (OSError, subprocess.SubprocessError) as e:
            self.night, tip = None, 'Night light: xrandr failed'
            print('quick-settings: night light: %s' % e, file=sys.stderr)
        ctx = self.night_btn.get_style_context()
        (ctx.add_class if self.night else ctx.remove_class)('on')
        self.night_btn.set_sensitive(self.night is not None)
        self.night_btn.set_tooltip_text(tip)
        self.t_night.set(bool(self.night), 'On' if self.night else 'Off', tip=tip)
        self.show_light()
        self.place_tiles()

    def toggle_camera(self):
        state = camera_state()
        if self.cam_busy or state == 'none':
            return
        want = 'on' if state == 'off' else 'off'
        self.cam_busy, self.cam_error = want, None
        self.update_camera()

        def done(error):
            self.cam_busy, self.cam_error = None, error
            if error is None:
                save_choice(CAMERA_STATE, want)
            self.update_camera()
        run_async(['sudo', '-n', CAMERA_SWITCH, want], done)

    def cycle_kbd(self):
        k = kbd_light()
        if k is None:
            return
        self.set_kbd((k[1] + 1) % (k[2] + 1))

    def set_kbd(self, level):
        name = kbd_light()[0]
        # elogind sets it for the session's user; the sysfs file is writable by root and the
        # input group only, and brightnessctl does not ask elogind for LEDs.
        try:
            Gio.bus_get_sync(Gio.BusType.SYSTEM, None).call_sync(
                'org.freedesktop.login1', '/org/freedesktop/login1/session/auto', 'org.freedesktop.login1.Session',
                'SetBrightness', GLib.Variant('(ssu)', ('leds', name, level)), None, Gio.DBusCallFlags.NONE, 3000, None)
        except GLib.Error as e:
            print('quick-settings: keyboard light: %s' % e.message, file=sys.stderr)
            return
        self.update_kbd(level)      # the driver applies it a moment later

    def open_camera(self):
        spawn(['camera'])
        self.step_aside()

    def later(self, key, fn):
        """Run fn 40 ms after the last call with this key (slider drags)."""
        if key in self.pending:
            GLib.source_remove(self.pending[key])
        self.pending[key] = GLib.timeout_add(40, lambda: (self.pending.pop(key, None), fn(), False)[2])

    def on_light(self, scale):
        if self.updating:
            return
        self.touched['light'] = time.monotonic()
        v = int(scale.get_value())
        self.light_value.set_text('%d %%' % v)
        _, top = backlight()
        if top:
            raw = max((top + 19) // 20, round(v * top / 100))    # 5 % floor, like dwm-brightness
            self.later('light', lambda: spawn(['brightnessctl', '--class=backlight', '--quiet', 'set', str(raw)]))

    def typing(self):
        f = self.get_focus()
        return isinstance(f, Gtk.Entry) and bool(f.get_text())

    def busy(self):
        # While a device pairs, its code or PIN prompt (quick-tray) is outside the panel;
        # closing the panel would also cancel the pairing.
        return self.bt_pairing()

    def on_destroy(self, *_):
        self.running = False        # the sliders are gone, but news may still be on its way
        self.save_touchpad()
        self.audio.stop()
