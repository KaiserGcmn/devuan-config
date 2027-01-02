"""The panel of quick settings: the window on the bar, its main page and the frame of the others."""
import os

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gtk  # noqa: E402

from .common import HERE, early, esc, spawn  # noqa: E402
from .devices import XRANDR  # noqa: E402
from .pages import Pages  # noqa: E402
from .touchpad import Touchpads  # noqa: E402
from .ui import (  # noqa: E402
    PANEL_NAME, SPARE, BarWindow, click_turn, close_panel, icon_button, icon_or, margins, run_window, show_if, styled, text_label)


EARLY = XRANDR,         # what the main page asks at the start


class Panel(Pages, BarWindow):
    WIDTH = 420

    def __init__(self):
        super().__init__('Quick settings')
        self.start_page, self.alone, self.heads = 'main', False, []
        self.devices = None
        self.begin()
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
        page.pack_start(self.power_bat, False, False, 0)
        page.reorder_child(self.power_bat, 1)
        self.stack.add_named(page, 'power')
        page, self.touchpad_box, _ = self.sub_page('Touchpad', None, None, None)
        self.stack.add_named(page, 'touchpad')
        self.add(self.stack)

        self.connect('key-press-event', self.on_key)
        self.connect('destroy', Gtk.main_quit)

    def start(self, page='main', middle=None):
        """With middle, the x of a panel of the bar, the window stands above that panel and has only
        this page: no way back to the others."""
        self.start_page, self.alone = page, middle is not None
        if self.alone:
            self.set_title('Battery')
            for head, back in self.heads:
                head.set_margin_start(22)
                back.set_no_show_all(True)
                back.hide()
        self.run()
        if page != 'main':
            self.go(page)
        super().start(middle)

    def make_ready(self):
        # With what is true now: the first drawing loads the symbols, and most will be the same later.
        self.update_tiles()
        self.update_audio()
        self.tick()
        super().make_ready()

    def soon(self):
        """It may be asked for in a moment (ready.soon()): do now what takes long and has no effect outside."""
        early(*EARLY)
        self.update_all()
        self.slider.natural(self.wide(), 0)

    def update_all(self):
        # GTK's own list follows the devices without asking; which of them is a touchpad has to be asked.
        if self.alone:
            return super().update_all()
        devices = {d.get_name() for d in Gdk.Display.get_default().get_default_seat().get_slaves(Gdk.SeatCapabilities.ALL)}
        if devices != self.devices:
            self.devices = devices
            with Touchpads() as pads:
                self.has_pad = bool(pads.ids)
        super().update_all()
        for name, button in (('touchpad', self.pad_btn), ('look', self.look_btn), ('shot', self.shot_btn)):
            show_if(button, self.has_part(name) and (name != 'touchpad' or self.has_pad))
        show_if(self.slider_box, any(row.get_visible() for row in self.slider_box))
        self.fit()

    def main_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        body = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14), 16, 16, 14, 16)
        body.pack_start(self.make_tiles(), False, False, 0)

        sliders = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8), 0, 0, 0, 8)
        for row in self.make_sliders():
            sliders.pack_start(row, False, False, 0)
        self.slider_box = sliders
        body.pack_start(sliders, False, False, 0)
        page.pack_start(body, False, False, 0)

        foot = margins(Gtk.Box(spacing=12), 10, 18, 10, 28)
        wrap = margins(styled(Gtk.EventBox(), 'qs-foot'), 0, 1, 1, 1)     # inside the window's border
        wrap.add(foot)
        self.make_battery()
        foot.pack_start(self.bat_icon, False, False, 0)
        foot.pack_start(self.bat_label, True, True, 0)
        shot = icon_button(icon_or('screen-cut-symbolic', 'edit-cut-symbolic'),      # own drawing, see icons/
                           tip='Screenshot (the Print key too)')
        shot.connect('clicked', lambda *_: self.screenshot())
        look = icon_button(icon_or('applications-graphics-symbolic', 'preferences-desktop-wallpaper-symbolic'),
                           tip='Appearance: colours, corners, wallpaper')
        look.connect('clicked', lambda *_: self.go('appearance'))
        pad = icon_button('input-touchpad-symbolic', tip='Touchpad: speed, scrolling, swipes')
        pad.connect('clicked', lambda *_: self.go('touchpad'))
        off = icon_button('system-shutdown-symbolic', tip='Lock, log out, restart or shut down')
        off.connect('clicked', lambda *_: self.go('session'))
        self.pad_btn, self.look_btn, self.shot_btn = pad, look, shot        # update_all() hides what is not wanted or not there
        gear = icon_button('applications-system-symbolic', tip='All settings, in a large window (Super+I)')
        gear.connect('clicked', lambda *_: (spawn([os.path.join(HERE, 'settings')]), self.leave()))
        for b in (pad, look, shot, gear, off):
            b.image.set_pixel_size(18)
            foot.pack_start(b, False, False, 0)
        page.pack_start(wrap, False, False, 0)
        return page

    def sub_page(self, title, on_switch, more_label, more_cmd):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        head = margins(Gtk.Box(spacing=10), 11, 18, 11, 12)
        wrap = styled(Gtk.EventBox(), 'qs-head')
        wrap.add(head)
        back = icon_button('go-previous-symbolic', tip='Back')
        back.connect('clicked', lambda *_: self.go('main'))
        head.pack_start(back, False, False, 0)
        self.heads.append((head, back))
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
        scroll.set_max_content_height(480)
        box = margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2), 8, 10, 8, 10)
        scroll.add(box)
        page.pack_start(scroll, False, False, 0)
        if more_label:
            link = styled(Gtk.Button(label=more_label), 'qs-link')
            link.connect('clicked', lambda *_: (spawn(more_cmd), self.step_aside()))
            foot = margins(Gtk.Box(), 10, 18, 10, 18)
            foot.pack_start(link, False, False, 0)
            fwrap = margins(styled(Gtk.EventBox(), 'qs-foot'), 0, 1, 1, 1)
            fwrap.add(foot)
            page.pack_start(fwrap, False, False, 0)
        return page, box, switch

    def stands(self):
        super().stands()
        if not self.alone:
            self.audio.listen()
        self.tick()             # what has changed since update_all()

    def go(self, name):
        self.open_page(name)

    def step_aside(self):
        self.destroy()

    def screenshot(self):
        # The panel closes first; flameshot waits until it is gone from the screen.
        spawn(['flameshot', 'gui', '--delay', '400'])
        self.destroy()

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


def to_ask():
    """The commands to start before the panel is made: none if soon() was in time."""
    window = SPARE.get(Panel)
    return () if window and window.is_fresh() else EARLY


def main(args):
    """Opens the panel or closes the open one; False if it opened nothing."""
    if args:
        return click_turn(PANEL_NAME, args[0]) and run_window(PANEL_NAME, Panel, args[0], early=to_ask())
    return not close_panel(PANEL_NAME) and run_window(PANEL_NAME, Panel, early=to_ask())
