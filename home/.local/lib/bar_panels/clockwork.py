"""The time zone, whether the clock is right, and the languages. This module needs no GTK."""
import functools
import os
import re
import subprocess

from . import choices

ZONES = '/usr/share/zoneinfo'
ADMIN = '/usr/local/libexec/desktop-admin'      # root's part: time zone and name of the computer
LOCALE = os.path.join(choices.CONFIG, 'locale.conf')    # dwm-session reads it at the login
# What a country writes in its own way. Not the numbers, also not with another language: programs that read each other would meet
# a comma for a point.
FORMATS = 'LC_TIME', 'LC_MONETARY', 'LC_PAPER', 'LC_MEASUREMENT', 'LC_ADDRESS', 'LC_TELEPHONE', 'LC_NAME'


def zone():
    path = os.path.realpath('/etc/localtime')
    return path[len(ZONES) + 1:] if path.startswith(ZONES + '/') else ''


@functools.cache
def zones():
    """[('Europe/Istanbul', 'TR')] of all places that have a time of their own."""
    found = []
    for name in ('zone1970.tab', 'zone.tab'):
        try:
            with open('%s/%s' % (ZONES, name), encoding='utf-8') as f:
                found += [(line.split('\t')[2].strip(), line.split('\t')[0]) for line in f if line[0] != '#' and line.count('\t') >= 2]
        except OSError:
            pass
    return sorted(dict(found).items()) + [('UTC', '')]


@functools.cache
def countries():
    try:
        with open(ZONES + '/iso3166.tab', encoding='utf-8') as f:
            return dict(line.rstrip('\n').split('\t')[:2] for line in f if line[0] != '#' and '\t' in line)
    except OSError:
        return {}


def find_zones(words, most=12):
    """A town or a country: [(zone, label)]."""
    words, found = words.lower().split(), []
    for name, lands in zones() if words else ():
        text = '%s %s' % (name.replace('_', ' '), ' '.join(countries().get(c, c) for c in lands.split(',')))
        if all(w in text.lower() for w in words):
            found.append((name, town(name)))
    return found[:most]


def town(name):
    return name.rpartition('/')[2].replace('_', ' ') or '?'


def right():
    """How far the clock is from the time of the internet, in words; None if nothing watches it."""
    try:
        text = subprocess.run(['chronyc', '-n', 'tracking'], capture_output=True, text=True, timeout=3, env=dict(os.environ, LC_ALL='C.UTF-8')).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    off, leap = re.search(r'System time\s*:\s*([\d.]+) seconds', text), re.search(r'Leap status\s*:\s*(.*)', text)
    if not off or not leap:
        return None
    if 'Not synchronised' in leap[1]:
        return 'The time of the internet was not reached yet'
    return 'Right, from the internet' if float(off[1]) < 0.5 else '%.1f seconds wrong, it is being corrected' % float(off[1])


def computer_name():
    """The one from the next start on."""
    try:
        with open('/etc/hostname') as f:
            return f.read().strip()
    except OSError:
        return os.uname().nodename


# ---------------------------------------------------------------- languages
@functools.cache
def languages():
    """[('tr_TR.UTF-8', 'Turkish, Türkiye')] of those that are installed."""
    try:
        names = subprocess.run(['locale', '-a', '-v'], capture_output=True, text=True, timeout=5, errors='replace').stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = {}
    for block in names.split('locale: ')[1:]:
        name = block.split()[0]
        if not re.fullmatch(r'[a-z]{2,3}_[A-Z]{2}\.utf-?8', name):
            continue
        words = [re.search(r'%s \| (.*)' % key, block) for key in ('language', 'territory')]
        found[name.partition('.')[0] + '.UTF-8'] = ', '.join(w[1].strip() for w in words if w) or name
    return sorted(found.items(), key=lambda one: one[1])


def chosen_language():
    """(language, formats) from the file; '' is the one of the system."""
    try:
        with open(LOCALE) as f:
            now = dict(line.strip().partition('=')[::2] for line in f if '=' in line)
    except OSError:
        now = {}
    return now.get('LANG', ''), now.get(FORMATS[0], '')


def system_language():
    """The one that the login gives, as far as this session did not change it."""
    try:
        with open('/etc/default/locale') as f:
            found = re.search(r'^LANG="?([^"\s]*)', f.read(), re.M)
    except OSError:
        found = None
    return found[1] if found else 'C.UTF-8'


def choose_language(language, formats):
    lines = ['LANG=%s' % language, 'LC_NUMERIC=C.UTF-8'] * bool(language) + ['%s=%s' % (key, formats) for key in FORMATS if formats]
    if lines:
        os.makedirs(os.path.dirname(LOCALE), exist_ok=True)
        with open(LOCALE + '.new', 'w') as f:
            f.write('# Written by the settings window, read by dwm-session.\n' + '\n'.join(lines) + '\n')
        os.replace(LOCALE + '.new', LOCALE)
    elif os.path.exists(LOCALE):
        os.remove(LOCALE)
