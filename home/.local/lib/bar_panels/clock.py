"""Stopwatch and timer: bar-panel shows them, quick-tray rings when the timer ends."""
import json
import os
import sys
import time

from gi.repository import Gio, GLib

from .common import STATE, spawn

CLOCK = os.path.join(STATE, 'clock.json')     # see read_clock


def read_clock():
    """Stopwatch and timer of bar-panel's clock. Running ones are kept as the time they
    started or end, so they go on while the window is closed and after a new login."""
    data = {'stopwatch': {'since': None, 'before': 0}, 'timer': {'length': 300, 'end': None, 'left': 300}}
    try:
        with open(CLOCK) as f:
            saved = json.load(f)
        for part, values in data.items():
            for key in values:
                value = saved[part][key]
                if not isinstance(value, (int, float)) and not (value is None and key in ('since', 'end')):
                    raise ValueError('%s %s is %r' % (part, key, value))
                values[key] = value
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError) as e:
        print('%s: %s: %r' % (GLib.get_prgname(), CLOCK, e), file=sys.stderr)
    return data


def write_clock(data):
    os.makedirs(STATE, exist_ok=True)
    with open(CLOCK + '.new', 'w') as f:
        json.dump(data, f)
    os.replace(CLOCK + '.new', CLOCK)


def length_text(seconds):
    parts = ((seconds // 3600, 'h'), (seconds // 60 % 60, 'min'), (seconds % 60, 's'))
    return ' '.join('%d %s' % part for part in parts if part[0]) or '0 s'


class TimerAlarm:
    """Waits for the end of the timer. bar-panel writes the end into CLOCK."""

    def __init__(self):
        self.source = 0
        os.makedirs(STATE, exist_ok=True)
        self.monitor = Gio.File.new_for_path(STATE).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.monitor.connect('changed', self.on_file)
        self.arm()

    def on_file(self, _monitor, *args):
        if any(isinstance(f, Gio.File) and f.get_path() == CLOCK for f in args[:2]):
            self.arm()

    def arm(self):
        if self.source:
            GLib.source_remove(self.source)
            self.source = 0
        end = read_clock()['timer']['end']
        if end is not None:     # look again every hour, in case the system clock is set
            self.source = GLib.timeout_add(int(min(max(0, end - time.time()), 3600) * 1000), self.check)

    def check(self):
        self.source = 0
        data = read_clock()
        timer = data['timer']
        if timer['end'] is None or timer['end'] - time.time() > 0.05:
            self.arm()
            return False
        text = length_text(round(timer['length']))
        if time.time() - timer['end'] > 60:     # it ended while nobody was logged in
            text += ', ended at ' + time.strftime('%H:%M', time.localtime(timer['end']))
        timer.update(end=None, left=timer['length'])
        try:
            write_clock(data)
        except OSError as e:    # a full disk: it rings all the same
            print('quick-tray: the timer: %s' % e.strerror, file=sys.stderr)
        spawn(['dunstify', '-a', 'clock-timer', 'Timer finished', text])
        spawn(['sh', '-c', 'for i in 1 2 3; do dwm-sound timer; done'])
        return False
