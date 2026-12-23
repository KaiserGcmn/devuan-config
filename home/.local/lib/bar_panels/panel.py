"""The panel of quick settings: its main page and what all pages share. Each page is a class
of its own, in page_*.py."""
import json
import os
import shutil
import subprocess
import sys
import time

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from .audio import Audio  # noqa: E402
from .bluetooth import Bluetooth  # noqa: E402
from .common import DND_LEVEL, DWM_DND, STATE, dnd_level, esc, run_async, save_choice, spawn  # noqa: E402
from .devices import (  # noqa: E402
    CAMERA_STATE, CAMERA_SWITCH, KBD_NAMES, backlight, camera_state, kbd_light, night_light)
from .network import AIRPLANE, Network, signal_icon  # noqa: E402
from .page_bluetooth import BluetoothPage  # noqa: E402
from .page_power import PowerPages  # noqa: E402
from .page_sound import SoundPages  # noqa: E402
from .page_wifi import WifiPage  # noqa: E402
from .power import battery, battery_details, power_icon  # noqa: E402
from .ui import BarWindow, Tile, icon_button, icon_or, margins, styled, text_label  # noqa: E402


class Panel(WifiPage, BluetoothPage, SoundPages, PowerPages, BarWindow):
    WIDTH = 420

    def __init__(self, page='main', middle=None):
        """With middle, the x of a panel of the bar, the window stands above that panel and has only
        this page: no way back to the others."""
        super().__init__('Quick settings' if middle is None else 'Battery', middle)
        self.start_page, self.alone = page, middle is not None
        self.updating = False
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

        self.session = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.net = Network(self.net_changed)
        self.bt = Bluetooth(self.bt_changed)
        self.audio = Audio(self.audio_changed)
        self.dnd = 0

        self.stack = Gtk.Stack()
        self.pages(self.stack, Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.stack.set_hhomogeneous(True)
        self.stack.add_named(self.main_page(), 'main')
        page, self.wifi_box, self.wifi_switch = self.sub_page('Wi-Fi', self.net.set_wifi,
                                                              'More Wi-Fi settings', ['nm-connection-editor'])
        self.stack.add_named(page, 'wifi')
        page, self.bt_box, self.bt_switch = self.sub_page('Bluetooth', self.bt.set_power, None, None)
        self.stack.add_named(page, 'bluetooth')
        page, self.sound_box, _ = self.sub_page('Sound output', None, 'More volume settings', ['pavucontrol'])
        self.stack.add_named(page, 'sound')
        page, self.input_box, _ = self.sub_page('Sound input', None, 'More volume settings', ['pavucontrol'])
        self.stack.add_named(page, 'input')
        page, self.session_box, _ = self.sub_page('Power', None, None, None)
        self.stack.add_named(page, 'session')
        page, self.power_box, _ = self.sub_page('Power mode', None, None, None)
        self.power_bat = margins(text_label(''), 12, 22, 2, 22)
        page.pack_start(self.power_bat, False, False, 0)
        page.reorder_child(self.power_bat, 1)
        self.stack.add_named(page, 'power')
        self.appearance = None                  # its page is made when it is opened
        self.add(self.stack)

        self.connect('key-press-event', self.on_key)
        self.connect('destroy', self.on_destroy)
        self.session.signal_subscribe('org.freedesktop.Notifications', 'org.freedesktop.DBus.Properties',
                                      'PropertiesChanged', '/org/freedesktop/Notifications', None,
                                      Gio.DBusSignalFlags.NONE, self.on_dunst_props)
        dnd_level(self.session, self.set_dnd)
        self.update_tiles()
        self.update_audio()
        self.stack.show_all()
        self.tick()
        if self.start_page != 'main':
            self.go(self.start_page)
        GLib.timeout_add_seconds(2, self.tick)

    def main_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14), 16, 16, 14, 16)
        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        self.t_wifi = Tile('network-wireless-signal-excellent-symbolic', 'Wi-Fi', self.toggle_wifi,
                           lambda: self.go('wifi'))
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
        for i, t in enumerate((self.t_wifi, self.t_bt, self.t_air, self.t_dnd, self.t_mic, self.t_cam,
                               self.t_power, self.t_kbd)):
            grid.attach(t, i % 2, i // 2, 1, 1)
        body.pack_start(grid, False, False, 0)

        sliders = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8), 0, 0, 0, 8)
        self.light_icon = icon_button('display-brightness-symbolic')
        self.light_icon.set_can_focus(False)
        self.night_btn = icon_button(icon_or('weather-clear-night-symbolic', 'night-light-symbolic'))
        self.night_btn.connect('clicked', lambda *_: self.update_night(not self.night))
        self.update_night()
        self.light_scale, self.light_value, row = self.slider_row(self.light_icon, self.on_light, self.night_btn)
        sliders.pack_start(row, False, False, 0)
        self.mute_btn = icon_button('audio-volume-high-symbolic', tip='Mute')
        self.mute_btn.connect('clicked', lambda *_: spawn(['pactl', 'set-sink-mute', '@DEFAULT_SINK@', 'toggle']))
        more = icon_button('go-next-symbolic', tip='Sound output')
        more.connect('clicked', lambda *_: self.go('sound'))
        self.vol_scale, self.vol_value, row = self.slider_row(self.mute_btn, self.on_volume, more)
        sliders.pack_start(row, False, False, 0)
        self.mic_btn = icon_button('audio-input-microphone-symbolic', tip='Mute the microphone')
        self.mic_btn.connect('clicked', lambda *_: self.toggle_mic())
        more = icon_button('go-next-symbolic', tip='Sound input')
        more.connect('clicked', lambda *_: self.go('input'))
        self.mic_scale, self.mic_value, row = self.slider_row(self.mic_btn, self.on_mic_volume, more)
        sliders.pack_start(row, False, False, 0)
        body.pack_start(sliders, False, False, 0)
        page.pack_start(body, False, False, 0)

        foot = margins(Gtk.Box(spacing=12), 10, 18, 10, 28)
        wrap = margins(styled(Gtk.EventBox(), 'qs-foot'), 0, 1, 1, 1)     # inside the window's border
        wrap.add(foot)
        self.bat_icon = Gtk.Image()
        self.bat_icon.set_pixel_size(18)
        self.bat_label = text_label('')
        foot.pack_start(self.bat_icon, False, False, 0)
        foot.pack_start(self.bat_label, True, True, 0)
        shot = icon_button(icon_or('screen-cut-symbolic', 'edit-cut-symbolic'),      # own drawing, see icons/
                           tip='Screenshot (the Print key too)')
        shot.connect('clicked', lambda *_: self.screenshot())
        look = icon_button(icon_or('applications-graphics-symbolic', 'preferences-desktop-wallpaper-symbolic'),
                           tip='Appearance: colours, corners, wallpaper')
        look.connect('clicked', lambda *_: self.go('appearance'))
        off = icon_button('system-shutdown-symbolic', tip='Lock, log out, restart or shut down')
        off.connect('clicked', lambda *_: self.go('session'))
        for b in (look, shot, off):
            b.image.set_pixel_size(18)
            foot.pack_start(b, False, False, 0)
        page.pack_start(wrap, False, False, 0)
        return page

    def slider_row(self, left, on_change, more):
        for b in (left, more):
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
        row.pack_start(more, False, False, 0)
        return scale, value, row

    def sub_page(self, title, on_switch, more_label, more_cmd):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        head = margins(Gtk.Box(spacing=10), 11, 18, 11, 22 if self.alone else 12)
        wrap = styled(Gtk.EventBox(), 'qs-head')
        wrap.add(head)
        if not self.alone:
            back = icon_button('go-previous-symbolic', tip='Back')
            back.connect('clicked', lambda *_: self.go('main'))
            head.pack_start(back, False, False, 0)
        head.pack_start(text_label("<span foreground='#dcdfe3' weight='bold' size='11264'>%s</span>" % esc(title)),
                        True, True, 0)
        switch = None
        if on_switch:
            switch = Gtk.Switch()
            switch.set_valign(Gtk.Align.CENTER)
            switch.set_can_focus(False)
            switch.connect('notify::active', lambda s, _p: None if self.updating else on_switch(s.get_active()))
            head.pack_end(switch, False, False, 0)
        page.pack_start(wrap, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(380)
        box = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2), 8, 10, 8, 10)
        scroll.add(box)
        page.pack_start(scroll, False, False, 0)
        if more_label:
            link = styled(Gtk.Button(label=more_label), 'qs-link')
            link.connect('clicked', lambda *_: (spawn(more_cmd), self.destroy()))
            foot = margins(Gtk.Box(), 10, 18, 10, 18)
            foot.pack_start(link, False, False, 0)
            fwrap = margins(styled(Gtk.EventBox(), 'qs-foot'), 0, 1, 1, 1)
            fwrap.add(foot)
            page.pack_start(fwrap, False, False, 0)
        return page, box, switch

    def go(self, name):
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
        elif name == 'session':
            self.session_open = self.session_error = None
            self.rebuild_session()

    def update_tiles(self):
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
        self.t_wifi.set(wifi_on, status, icon, bool(self.net.wifi_devices()), tip)

        connected = [d['name'] for d in self.bt.devices() if d['connected']] if self.bt.powered else []
        self.t_bt.set(self.bt.powered, connected[0] if connected else 'On' if self.bt.powered else 'Off',
                      'bluetooth-active-symbolic' if self.bt.powered else 'bluetooth-disabled-symbolic',
                      self.bt.available, 'Connected to ' + ', '.join(connected) if connected else None)
        air, dnd, a = os.path.exists(AIRPLANE), self.dnd >= DND_LEVEL, self.audio
        self.t_air.set(air, 'On' if air else 'Off')
        self.t_dnd.set(dnd, 'On' if dnd else 'Off', tip='Only alerts get through' if dnd else None)
        self.t_mic.set(a.has_mic and not a.mic_muted, 'None' if not a.has_mic else 'Muted' if a.mic_muted else 'On',
                       'microphone-sensitivity-muted-symbolic' if a.mic_muted else 'audio-input-microphone-symbolic',
                       a.has_mic)
        self.update_camera()
        self.update_kbd()
        self.update_power()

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
        self.light_scale.set_sensitive(bool(top))
        self.update_power()     # the mode can change outside the panel (Super+P), the charger too
        self.update_kbd()       # the Fn keys change the keyboard light
        self.update_camera()
        b = battery()
        self.power_bat.set_visible(b is not None)
        if b is None:
            self.bat_label.set_markup("<span foreground='#8a959d'>No battery</span>")
            self.bat_icon.set_from_icon_name('battery-missing-symbolic', Gtk.IconSize.BUTTON)
        else:
            pct, icon, text, low = b
            self.bat_icon.set_from_icon_name(icon, Gtk.IconSize.BUTTON)
            self.bat_label.set_markup("<span foreground='%s' weight='bold'>%d %%</span>"
                                      "<span foreground='#8a959d'>  %s</span>"
                                      % ('#e5646e' if low else '#dcdfe3', pct, esc(text)))
            self.power_bat.set_markup(self.bat_label.get_label() + battery_details())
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
        self.update_tiles()
        if self.stack.get_visible_child_name() == 'wifi':
            self.rebuild_wifi()

    def bt_changed(self):
        self.update_tiles()
        if self.stack.get_visible_child_name() == 'bluetooth' and self.bt_signature() != self.bt_sig:
            self.rebuild_bt()

    def set_dnd(self, level):
        self.dnd = level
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
        name, level, top = k
        level = (level + 1) % (top + 1)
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
        self.destroy()

    def screenshot(self):
        # The panel closes first; flameshot waits until it is gone from the screen.
        spawn(['flameshot', 'gui', '--delay', '400'])
        self.destroy()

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

    def clear(self, box):
        for child in box.get_children():
            child.destroy()

    def note(self, box, text):
        lab = margins(text_label("<span foreground='#8a959d'>%s</span>" % esc(text)), 14, 12, 14, 12)
        lab.set_ellipsize(Pango.EllipsizeMode.NONE)
        lab.set_line_wrap(True)
        lab.set_max_width_chars(44)      # the page asks for the height of these lines
        box.pack_start(lab, False, False, 0)

    def row(self, box, icon, title, status, opened, on_click, bold=False, mark=None):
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
        if status:
            texts.pack_start(text_label("<span foreground='#8a959d' size='small'>%s</span>" % esc(status)),
                             False, False, 0)
        top.pack_start(img, False, False, 0)
        top.pack_start(texts, True, True, 0)
        if mark:
            m = Gtk.Image.new_from_icon_name(mark, Gtk.IconSize.BUTTON)
            m.set_pixel_size(18)
            top.pack_end(m, False, False, 0)
        outer.pack_start(top, False, False, 0)
        ev.add(outer)
        ev.connect('enter-notify-event', lambda w, e: styled(w, 'hover') and False)
        ev.connect('leave-notify-event', lambda w, e: (w.get_style_context().remove_class('hover')
                                                       if e.detail != Gdk.NotifyType.INFERIOR else None) and False)
        ev.connect('button-release-event', lambda w, e: (on_click(), True)[1] if e.button == 1 else False)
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

    def typing(self):
        f = self.get_focus()
        return isinstance(f, Gtk.Entry) and bool(f.get_text())

    def on_key(self, _w, e):
        if e.keyval == Gdk.KEY_Escape:
            if not self.alone and self.view() not in ('main', self.start_page):
                self.go('main')
            else:
                self.leave()
            return True
        return False

    def view(self):
        # The same page in the other window is not the same view: see click_turn.
        return 'battery' if self.alone else self.stack.get_visible_child_name()

    def busy(self):
        # While a device pairs, its code or PIN prompt (quick-tray) is outside the panel;
        # closing the panel would also cancel the pairing.
        return self.bt_pairing()

    def on_destroy(self, *_):
        self.audio.stop()
        Gtk.main_quit()
