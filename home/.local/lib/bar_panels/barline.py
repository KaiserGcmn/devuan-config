"""Which panels the bar shows, in which order, and how it writes the date and the time. slstatus reads the choices from a small
file (~/.local/src/desktop-patches/slstatus, choice.c) when it starts and when it gets SIGUSR1. This module
needs no GTK."""
import os
import subprocess

from . import choices

FILE = os.path.join(choices.CONFIG, 'slstatus.conf')
PANELS = {'cpu': 'Processor', 'ram': 'Memory', 'battery': 'Battery', 'date': 'Date'}
DATES = {'%d.%m.%Y': '29.12.2026', '%d.%m': '29.12', '%a %d.%m': 'Tue 29.12', '%a %d %b': 'Tue 29 Dec', '%d %b %Y': '29 Dec 2026',
         '%Y-%m-%d': '2026-12-29'}
DATE = '%d.%m.%Y'
ORDER = 'cpu', 'ram', 'battery', 'date', 'time'         # from left to right, as in slstatus's config.h; the clock always stays


def in_order(wish):
    """All panels: first those in wish, then the others in their usual order."""
    return [*wish, *(name for name in ORDER if name not in wish)]


def text(hidden, date, seconds, order=()):
    lines = ['hide %s' % name for name in PANELS if name in hidden]
    if date != DATE:
        lines.append('date %s' % date)
    if not seconds:
        lines.append('time %H:%M')
    if in_order(order) != list(ORDER):
        lines.append('order %s' % ' '.join(in_order(order)))
    return '# Written by the Settings window.\n%s\n' % '\n'.join(lines) if lines else ''


def use(hidden, date, seconds, order=()):
    new = text(hidden, date, seconds, order)
    if new:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE + '.new', 'w') as f:
            f.write(new)
        os.replace(FILE + '.new', FILE)
    elif os.path.exists(FILE):
        os.remove(FILE)
    subprocess.run(['pkill', '-USR1', '-x', '-u', str(os.getuid()), 'slstatus'], timeout=5)
