"""The plans of bar-panel's calendar: bar-panel shows and changes them, quick-tray reminds of them."""
import calendar
import dataclasses
import datetime
import json
import os
import re
import sys
import time

from gi.repository import Gio, GLib

from .common import STATE, esc, spawn

FOLDER = os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share'), 'bar-panel')
PLANS = os.path.join(FOLDER, 'plans.json')
REMINDED = os.path.join(STATE, 'reminded')      # the time of the last look for reminders
REPEATS = ('once', 'daily', 'weekly', 'monthly', 'yearly')
MORNING = datetime.time(9)          # reminders of a plan without a time count from here
MISSED = 7 * 24 * 3600              # older reminders are not made up for after a login
LOOK_AHEAD = 3600                   # look again at least every hour, in case the system clock is set
LISTED = 6                          # missed plans named in one notification
TYPED_TIME = re.compile(r'(\d{1,2})([:.])(\d{2})(?:\s+|$)')


@dataclasses.dataclass(eq=False)
class Plan:
    title: str
    day: datetime.date              # the first day
    time: datetime.time = None      # None: all day
    repeat: str = 'once'
    remind: int = None              # minutes before, None: no reminder
    until: datetime.date = None     # the last day of a repeated plan
    skip: frozenset = frozenset()   # days on which a repeated plan is left out
    saved: float = 0.0              # when it was written; it reminds only of what comes after that

    def on(self, day):
        """Is it planned for this day? The 31st is the last day in a shorter month."""
        if day < self.day or day in self.skip or (self.until and day > self.until):
            return False
        if self.repeat == 'once':
            return day == self.day
        if self.repeat == 'daily':
            return True
        if self.repeat == 'weekly':
            return (day - self.day).days % 7 == 0
        if self.repeat == 'yearly' and day.month != self.day.month:
            return False
        return day.day == min(self.day.day, calendar.monthrange(day.year, day.month)[1])

    def start(self, day):
        return datetime.datetime.combine(day, self.time or MORNING).timestamp()

    def reminder(self, day):
        """When to remind of it. If that was over when the plan was made: when it starts."""
        start = self.start(day)
        when = start - self.remind * 60
        return start if when <= self.saved < start else when

    def without(self, day, later=False):
        """The plan without this day, or without it and all later ones; None if nothing is left."""
        if self.repeat == 'once' or (later and day <= self.day):
            return None
        plan = dataclasses.replace(self, until=day - datetime.timedelta(1)) if later else \
            dataclasses.replace(self, skip=self.skip | {day})
        if plan.until and not any(plan.on(plan.day + datetime.timedelta(n))
                                  for n in range((plan.until - plan.day).days + 1)):
            return None
        return plan

    def pack(self):
        return {'title': self.title, 'day': self.day.isoformat(), 'time': self.time and self.time.strftime('%H:%M'),
                'repeat': self.repeat, 'remind': self.remind, 'until': self.until and self.until.isoformat(),
                'skip': sorted(day.isoformat() for day in self.skip), 'saved': self.saved}

    @classmethod
    def unpack(cls, data):
        date = datetime.date.fromisoformat
        plan = cls(data['title'], date(data['day']), data['time'] and datetime.time.fromisoformat(data['time']),
                   data['repeat'], data['remind'], data['until'] and date(data['until']),
                   frozenset(map(date, data['skip'])), data['saved'])
        if not isinstance(plan.title, str) or plan.repeat not in REPEATS \
                or not isinstance(plan.remind, (int, type(None))) or not isinstance(plan.saved, (int, float)):
            raise ValueError('not a plan: %r' % (data,))
        return plan


class Unreadable(Exception):
    pass


def read_plans():
    """All plans. Unreadable if the file is damaged: then nothing may write over it."""
    try:
        with open(PLANS) as f:
            return [Plan.unpack(data) for data in json.load(f)]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError) as e:
        print('%s: %s: %r' % (GLib.get_prgname(), PLANS, e), file=sys.stderr)
        raise Unreadable(PLANS) from e


def write_plans(plans):
    os.makedirs(FOLDER, mode=0o700, exist_ok=True)
    new = PLANS + '.new'
    with open(new, 'w', opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        json.dump([plan.pack() for plan in plans], f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(new, PLANS)


def plans_of(plans, day):
    """The plans of one day in the order of the day; those without a time come first."""
    return sorted((p for p in plans if p.on(day)), key=lambda p: (p.time or datetime.time.min, p.time is not None,
                                                                 p.title.casefold()))


def typed_plan(text):
    """(time or None, title) of a line such as '14:00 Maths' or 'Pay the rent'."""
    text = ' '.join(text.split())
    m = TYPED_TIME.match(text)
    if not m:
        return None, text
    try:
        return datetime.time(int(m[1]), int(m[3])), text[m.end():]
    except ValueError:
        if m[2] == '.':         # a number, such as 3.75
            return None, text
        raise ValueError('%s is not a time' % m[0].strip()) from None


def day_text(day, today):
    """'today', 'tomorrow', 'yesterday' or 'on Fri 25 Dec'"""
    near = {0: 'today', 1: 'tomorrow', -1: 'yesterday'}.get((day - today).days)
    return near or 'on ' + day.strftime('%a %-d %b' if day.year == today.year else '%a %-d %b %Y')


# ---------------------------------------------------------------- reminders
def reminders(plans, after, until):
    """[(when, plan, day)] of the reminders after the one time and not after the other."""
    first = datetime.date.fromtimestamp(after)
    days = [first + datetime.timedelta(n)       # a reminder is at most one day before its plan
            for n in range((datetime.date.fromtimestamp(until) - first).days + 2)]
    found = []
    for plan in plans:
        for day in days if plan.remind is not None else ():
            if plan.on(day) and max(after, plan.saved) < plan.reminder(day) <= until:
                found.append((plan.reminder(day), plan, day))
    return sorted(found, key=lambda r: r[0])


def reminder_text(plan, day, now):
    """'At 14:00, in 10 min', 'Tomorrow at 14:00', 'Today' or, if it is over, 'Was yesterday at 14:00'"""
    today = datetime.date.fromtimestamp(now)
    text = day_text(day, today)
    if plan.time is None:
        return 'Was ' + text if day < today else text[0].upper() + text[1:]
    at = 'at ' + plan.time.strftime('%H:%M')
    left = plan.start(day) - now
    if left <= -60:
        return 'Was %s' % at if day == today else 'Was %s %s' % (text, at)
    if left > 12 * 3600 or (day != today and left > 3600):
        return '%s %s' % (text[0].upper() + text[1:], at)
    minutes = round(left / 60)
    hours = '%d h' % (minutes // 60) if minutes >= 60 else ''
    span = ' '.join(filter(None, (hours, '%d min' % (minutes % 60) if minutes % 60 else '')))
    return 'At %s, %s' % (at[3:], 'in ' + span if span else 'now')


class PlanAlarm:
    """Shows the reminders. bar-panel writes the plans into PLANS."""

    def __init__(self):
        self.source, self.looked = 0, 0.0
        os.makedirs(FOLDER, mode=0o700, exist_ok=True)
        os.makedirs(STATE, exist_ok=True)
        self.monitor = Gio.File.new_for_path(FOLDER).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.monitor.connect('changed', self.on_file)
        self.look()

    def on_file(self, _monitor, *args):
        if any(isinstance(f, Gio.File) and f.get_path() == PLANS for f in args[:2]):
            self.look()

    def last_look(self, now):
        try:
            with open(REMINDED) as f:
                return float(f.read())
        except FileNotFoundError:
            return 0.0
        except (OSError, ValueError) as e:
            print('%s: %s: %r' % (GLib.get_prgname(), REMINDED, e), file=sys.stderr)
            return now

    def look(self):
        """Remind of everything that became due since the last look, then wait for the next."""
        if self.source:
            GLib.source_remove(self.source)
            self.source = 0
        try:
            plans = [p for p in read_plans() if p.remind is not None]
        except Unreadable:
            return
        if not plans:
            return
        time.tzset()            # the time zone may have been changed
        now = time.time()
        due = reminders(plans, max(self.last_look(now), self.looked, now - MISSED), now)
        self.looked = now
        try:
            with open(REMINDED + '.new', 'w') as f:
                f.write('%f\n' % now)
            os.replace(REMINDED + '.new', REMINDED)
        except OSError as e:    # a full disk: remind all the same
            print('%s: %s: %s' % (GLib.get_prgname(), REMINDED, e.strerror), file=sys.stderr)
        self.show(due, now)
        coming = reminders(plans, now, now + LOOK_AHEAD)
        wait = coming[0][0] - now if coming else LOOK_AHEAD
        self.source = GLib.timeout_add(int(wait * 1000) + 20, self.again)

    def again(self):
        self.source = 0
        self.look()
        return False

    def show(self, due, now):
        today = datetime.date.fromtimestamp(now)
        latest = {id(plan): (plan, day) for _, plan, day in due}    # a daily plan was missed once, not 7 times
        missed = []
        for plan, day in latest.values():
            if day < today if plan.time is None else plan.start(day) <= now - 60:
                missed.append((plan, day))
            else:
                self.notify(plan.title, reminder_text(plan, day, now))
        if len(missed) == 1:
            self.notify(missed[0][0].title, reminder_text(*missed[0], now))
        elif missed:        # they came while nobody was logged in
            lines = ['%s: %s' % (plan.title, reminder_text(plan, day, now)[4:]) for plan, day in missed[-LISTED:]]
            if len(missed) > LISTED:
                lines.append('and %d more' % (len(missed) - LISTED))
            self.notify('Missed plans', '\n'.join(lines))

    @staticmethod
    def notify(title, text):
        spawn(['dunstify', '-a', 'calendar-plan', '--', title, esc(text)])
