"""The lock screen on the Lock page of the settings window: when it comes, what it shows, and the fingerprints."""
from . import desktop
from .fingers import FINGERS, Reader
from .power import battery

LOCK_AFTER = ((0, 'Never'), (2, '2 min'), (5, '5 min'), (10, '10 min'), (15, '15 min'), (30, '30 min'))
PARTS = {'month': ('x-office-calendar-symbolic', 'The days of this month below the clock'),
         'notifications': ('preferences-system-notifications-symbolic', 'How many, and from which programs; never what they say'),
         'battery': ('battery-good-symbolic', 'Its level, and whether it charges'),
         'network': ('network-wireless-symbolic', 'The name of the network in use')}


class LockPage:
    """Part of Settings (settings.py)."""
    reader = None

    def rebuild_lock(self):
        box, now = self.lock_box, desktop.load()
        self.clear(box)
        box.pack_start(self.part('Lock by itself'), False, False, 0)
        self.setting_choice(box, 'lock', 'system-lock-screen-symbolic', 'When nobody is here', LOCK_AFTER, now['lock_after'],
                            lambda minutes: desktop.save(lock_after=minutes), self.rebuild_lock)
        self.note(box, 'After this time without a key or the pointer. Players in full screen can hold it off. The lid and the '
                       'power button always lock.')
        box.pack_start(self.part('What the lock screen shows'), False, False, 0)
        self.setting_chips(box, 'alarm-symbolic', 'Next plans', 'From the calendar of the bar; a dot marks their days',
                           [('all', 'Show it'), ('time', 'Only when'), ('off', 'Off')], now['lock_plan'],
                           lambda v: (desktop.save(lock_plan=v), self.rebuild_lock()))
        for name, (icon, about) in PARTS.items():
            if name != 'battery' or battery() is not None:
                self.setting_switch(box, icon, desktop.LOCK_PARTS[name], about, name not in now['lock_hide'],
                                    lambda on, n=name: self.set_hidden('lock_hide', n, not on))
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
        self.note(box, reader.error or 'The password always works too.')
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
