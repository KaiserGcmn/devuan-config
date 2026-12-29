"""The Bar page of the settings window: what the bar at the edge of the screen shows."""
import time

from . import barline, desktop
from .power import battery

ABOUT = {'cpu': ('applications-system-symbolic', 'A click on it lists the busiest programs'),
         'ram': ('media-flash-symbolic', 'A click on it lists the biggest programs'),
         'battery': ('battery-good-symbolic', 'The warnings come without it too'),
         'date': ('x-office-calendar-symbolic', 'A click on it opens the calendar with your plans')}


class BarPage:
    """Part of Settings (settings.py)."""

    def rebuild_bar(self):
        box, now = self.bar_box, desktop.load()
        self.clear(box)
        for name, (icon, about) in ABOUT.items():
            if name != 'battery' or battery() is not None:
                self.setting_switch(box, icon, barline.PANELS[name], about, name not in now['bar_hide'],
                                    lambda on, n=name: self.set_bar(n, on))
        box.pack_start(self.part('Date and time'), False, False, 0)
        if 'date' not in now['bar_hide']:
            forms = [(form, time.strftime(form)) for form in barline.DATES]
            self.setting_choice(box, 'bar date', 'x-office-calendar-symbolic', 'Form of the date', forms, now['bar_date'],
                                lambda form: desktop.save(bar_date=form), self.rebuild_bar)
        self.setting_switch(box, 'preferences-system-time-symbolic', 'Seconds', 'The clock itself always stays', now['bar_seconds'],
                            lambda on: desktop.save(bar_seconds=on))
        box.show_all()

    def set_bar(self, name, on):
        self.set_hidden('bar_hide', name, not on)
        if name == 'date':          # its form is of no use without it
            self.after_click(self.rebuild_bar)
