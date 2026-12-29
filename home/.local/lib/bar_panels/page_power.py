"""The pages for the power mode and battery care, and for lock, log out, restart and shut down."""
import os

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from .common import esc, run_async, spawn  # noqa: E402
from .power import (  # noqa: E402
    CARE_LIMIT, CHARGE_LIMIT, POWER, POWER_MODE, charge_limit, on_charger, power_icon, power_in_effect,
    EVERYDAY, power_mode, power_order)
from .ui import margins, text_label  # noqa: E402

SESSION_ACTIONS = (   # key, name, icon, what it does. Lock acts at once, the others ask first.
    ('lock', 'Lock', 'system-lock-screen-symbolic', 'Alt+Ctrl+L too'),
    ('logout', 'Log out', 'system-log-out-symbolic', 'Close all programs and end the session'),
    ('reboot', 'Restart', 'system-reboot-symbolic', 'Close all programs and start again'),
    ('poweroff', 'Shut down', 'system-shutdown-symbolic', 'Close all programs and turn off'),
)


class PowerPages:
    """Part of Panel (panel.py)."""

    def update_power(self):
        mode = self.power_busy or power_mode()
        name = POWER[mode][0]
        tip = self.power_error
        if mode == 'auto':
            # The tile's first line says Auto and the second the mode in effect
            # ('Auto · performance' does not fit on one line).
            now = power_in_effect()
            name = POWER[now][0]
            tip = tip or 'Auto, %s now' % name.lower()
        self.t_power.set_title('Power · auto' if mode == 'auto' else 'Power mode')
        self.t_power.set(mode != 'auto', name, power_icon(mode), tip=tip)
        if self.shows('power') and self.power_signature() != self.power_sig:
            self.rebuild_power()

    def power_signature(self):
        """What the power page shows: it is built again when this changes."""
        return (self.power_busy or power_mode(), on_charger(), power_in_effect(), self.power_busy,
                self.power_error, charge_limit(), self.care_busy, self.care_error)

    def cycle_power(self):
        # After a mode that could not be set comes the one behind it, or this would never get past it.
        # Turbo and Ultra saver are only on the page, so that nobody gets into them by accident.
        mode = self.power_busy or self.power_failed or power_mode()
        self.set_power_mode(EVERYDAY[(EVERYDAY.index(mode) + 1) % len(EVERYDAY)] if mode in EVERYDAY else 'auto')

    def set_power_mode(self, mode):
        if self.power_busy:
            return
        self.power_error = self.power_failed = None
        if mode == power_mode():
            self.update_power()
            return
        self.power_busy = mode
        self.update_power()
        try:
            proc = Gio.Subprocess.new([POWER_MODE, mode], Gio.SubprocessFlags.STDOUT_SILENCE
                                      | Gio.SubprocessFlags.STDERR_PIPE)
        except GLib.Error as e:
            self.power_done(str(e.message))
            return

        def finished(p, res):
            try:
                _, _, err = p.communicate_utf8_finish(res)
                ok = p.get_successful()
            except GLib.Error as e:
                err, ok = e.message, False
            self.power_done(None if ok else (err or '').strip().replace('power-mode: ', '', 1)
                            or 'power-mode failed')
        proc.communicate_utf8_async(None, None, finished)

    def power_done(self, error):
        self.power_failed = self.power_busy if error else None
        self.power_busy, self.power_error = None, error
        self.update_power()

    def set_care(self, on):
        if self.care_busy:
            return
        self.care_busy, self.care_error = True, None
        self.rebuild_power()

        def done(error):
            self.care_busy, self.care_error = None, error
            self.rebuild_power()
        run_async(['sudo', '-n', CHARGE_LIMIT, str(CARE_LIMIT if on else 100)], done)

    def care_row(self, box):
        limit = charge_limit()
        if limit is None:
            return
        if self.care_busy:
            status = 'Switching...'
        elif self.care_error:
            status = self.care_error
        elif limit < 100:
            status = 'Charging stops at %d %%: the battery lasts more years' % limit
        else:
            status = 'Off: charges to 100 %%. On: stops at %d %%' % CARE_LIMIT
        line = margins(Gtk.Box(spacing=14), 8, 12, 8, 12)
        img = Gtk.Image.new_from_icon_name('battery-good-symbolic', Gtk.IconSize.BUTTON)
        img.set_pixel_size(18)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        texts.pack_start(text_label("<span foreground='#dcdfe3'>Battery care</span>"), False, False, 0)
        lab = text_label("<span foreground='%s' size='small'>%s</span>"
                         % ('#e5646e' if self.care_error else '#8a959d', esc(status)))
        lab.set_ellipsize(Pango.EllipsizeMode.NONE)
        lab.set_line_wrap(True)
        texts.pack_start(lab, False, False, 0)
        switch = Gtk.Switch()
        switch.set_valign(Gtk.Align.CENTER)
        switch.set_can_focus(False)
        self.set_switch(switch, limit < 100)
        switch.set_sensitive(not self.care_busy)
        switch.connect('notify::active', lambda s, _p: None if self.updating else self.set_care(s.get_active()))
        line.pack_start(img, False, False, 0)
        line.pack_start(texts, True, True, 0)
        line.pack_end(switch, False, False, 0)
        box.pack_start(line, False, False, 0)

    def rebuild_power(self):
        box = self.power_box
        self.clear(box)
        now = self.power_busy or power_mode()
        for mode in power_order():
            name, _, about = POWER[mode]
            here = mode == now
            status = 'Switching...' if mode == self.power_busy else about
            self.row(box, power_icon(mode), name, status, False, lambda m=mode: self.set_power_mode(m), bold=here,
                     mark='object-select-symbolic' if here else None)
        if self.power_error:
            lab = margins(text_label("<span foreground='#e5646e'>%s</span>" % esc(self.power_error)), 10, 8, 4, 8)
            lab.set_ellipsize(Pango.EllipsizeMode.NONE)
            lab.set_line_wrap(True)
            box.pack_start(lab, False, False, 0)
        self.care_row(box)
        self.note(box, ('On the charger now.' if on_charger() else 'On battery now.')
                  + ' Super+P goes through Auto, Performance and Power saver. Turbo ends when the charger is '
                  'unplugged and with a restart, Ultra saver when the charger is connected. The other choices stay.')
        self.power_sig = self.power_signature()
        box.show_all()
        self.fit()

    def session_click(self, key):
        if key == 'lock':
            self.session_do(key)
            return
        self.session_open = None if self.session_open == key else key
        self.session_error = None
        self.rebuild_session()

    def session_do(self, key):
        if key == 'lock':
            spawn(['xset', 's', 'activate'])     # xss-lock runs dwm-lock, like Alt+Ctrl+L
            self.step_aside()
        elif key == 'logout':
            # dwm-session ends the session when dwm ends with TERM, as after Alt+Shift+Q.
            spawn(['pkill', '-TERM', '-x', '-u', str(os.getuid()), 'dwm'])
            self.step_aside()
        else:
            def done(error):
                self.session_error = error
                if error:
                    self.rebuild_session()
            run_async(['loginctl', key], done)

    def rebuild_session(self):
        box = self.session_box
        self.clear(box)
        for key, name, icon, about in SESSION_ACTIONS:
            opened = key == self.session_open
            outer = self.row(box, icon, name, about, opened, lambda k=key: self.session_click(k))
            if opened:
                self.actions(outer, [(name, True, lambda k=key: self.session_do(k)),
                                     ('Cancel', False, lambda k=key: self.session_click(k))],
                             error=self.session_error)
        box.show_all()
        self.fit()
