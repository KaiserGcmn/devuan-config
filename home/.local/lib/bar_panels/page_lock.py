"""The lock screen on the Lock page of the settings window: when it comes, what it shows, and the fingerprints."""
from gi.repository import GLib

from . import desktop, hours
from .common import spawn
from .fingers import FINGERS, Reader
from .power import battery

LOCK_AFTER = ((0, 'Never'), (2, '2 min'), (5, '5 min'), (10, '10 min'), (15, '15 min'), (30, '30 min'))
PARTS = {'month': ('x-office-calendar-symbolic', 'A small calendar with the days of this month, below the clock'),
         'notifications': ('preferences-system-notifications-symbolic', 'How many there are, and from which programs. What they say is never shown'),
         'battery': ('battery-good-symbolic', 'How full it is, and whether it charges'),
         'network': ('network-wireless-symbolic', 'The name of the network in use. Switch it off if nobody needs to know it')}


def terminal():
    return next(([name] for name in ('urxvt', 'x-terminal-emulator') if GLib.find_program_in_path(name)), ['xterm'])


class LockPage:
    """Part of Settings (settings.py)."""
    reader = None

    def rebuild_lock(self):
        box, now = self.lock_box, desktop.load()
        self.clear(box)
        box.pack_start(self.part('Lock by itself'), False, False, 0)
        self.setting_choice(box, 'lock', 'system-lock-screen-symbolic', 'When nobody is here', LOCK_AFTER, now['lock_after'],
                            lambda minutes: desktop.save(lock_after=minutes), self.rebuild_lock,
                            about='After this time without a key or the pointer. A film in full screen can hold it off. The power button always locks')
        if hours.has_lid():
            self.setting_chips(box, 'computer-symbolic', 'When the lid closes',
                               'Lock: whoever opens it needs your password. Nothing: it goes on as it is, for example with music', [('lock', 'Lock'), ('nothing', 'Nothing')], now['lid'],
                               lambda v: (desktop.save(lid=v), self.rebuild_lock()))
        box.pack_start(self.part('What the lock screen shows'), False, False, 0)
        self.setting_chips(box, 'alarm-symbolic', 'Next plans', 'From the calendar of the bar, with a dot on their days. Only when: the time, but not what it is, because everybody can read it',
                           [('all', 'Show it'), ('time', 'Only when'), ('off', 'Off')], now['lock_plan'],
                           lambda v: (desktop.save(lock_plan=v), self.rebuild_lock()))
        for name, (icon, about) in PARTS.items():
            if name != 'battery' or battery() is not None:
                self.setting_switch(box, icon, desktop.LOCK_PARTS[name], about, name not in now['lock_hide'],
                                    lambda on, n=name: self.set_hidden('lock_hide', n, not on))
        box.pack_start(self.part('Password'), False, False, 0)
        self.row(box, 'dialog-password-symbolic', 'Change your password', 'For the login, the lock screen and sudo. A terminal opens and asks for the old one first, then '
                 'twice for the new one', False,
                 lambda: spawn([*terminal(), '-e', 'sh', '-c', 'passwd; printf "\\nEnter closes this window. "; read -r _']))
        box.show_all()

    @staticmethod
    def set_hidden(key, name, hidden):
        names = [n for n in desktop.load()[key] if n != name]
        desktop.save(**{key: names + [name] if hidden else names})

    # ---------------------------------------------------------------- fingerprints
    def look_for_fingers(self):
        if self.reader is None:
            self.reader = Reader(lambda: self.shows('session') and self.rebuild_fingers())
        self.rebuild_fingers()
        self.reader.look()

    def leave_fingers(self):
        if self.reader is not None:
            self.reader.cancel()

    def rebuild_fingers(self):
        """Nothing at all on a computer without a reader."""
        box, reader = self.finger_box, self.reader
        self.clear(box)
        if reader.fingers is None:
            return
        names, icon = dict(FINGERS), 'auth-fingerprint-symbolic'
        box.pack_start(self.part('Fingerprints'), False, False, 0)
        if reader.saving:
            outer = self.row(box, icon, names[reader.saving], reader.hint, True, lambda: None)
            if reader.steps and reader.step:
                outer.pack_start(self.finger_bar(reader.step / reader.steps), False, False, 0)
            self.actions(outer, [('Cancel', False, reader.cancel)])
            box.show_all()
            return
        for finger in reader.fingers:
            key = 'finger ' + finger
            opened = self.opened == key
            outer = self.row(box, icon, names.get(finger, finger), 'Opens the lock screen', opened, lambda k=key: self.open_finger(k))
            if opened:
                self.actions(outer, [self.asked(key, 'Forget', 'Forget this finger', lambda f=finger: self.forget_finger(f),
                                                self.rebuild_fingers)])
        free = [(finger, name) for finger, name in FINGERS if finger not in reader.fingers]
        if free and not reader.busy:
            self.setting_choice(box, 'new finger', 'list-add-symbolic', 'Add a finger', free, None, reader.save, self.rebuild_fingers, 2,
                                status='It asks for your password first')
        self.note(box, reader.error or 'A saved finger opens the lock screen. The password always works too.')
        box.show_all()

    @staticmethod
    def finger_bar(share):
        from .ui import Gtk
        bar = Gtk.ProgressBar()
        bar.set_fraction(min(1, share))
        return bar

    def open_finger(self, key):
        self.opened, self.sure = None if self.opened == key else key, None
        self.rebuild_fingers()

    def forget_finger(self, finger):
        self.opened = None
        self.reader.forget(finger)
