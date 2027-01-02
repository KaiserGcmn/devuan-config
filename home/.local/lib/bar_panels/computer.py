"""What the settings window says about the computer. Everything is read from files, nothing is asked over the network."""
import json
import os
import re
import time

from .common import STATE

CHECK_STATE = os.path.join(os.path.dirname(STATE), 'system-check', 'state.json')


def first_line(path):
    try:
        with open(path) as f:
            return f.readline().strip()
    except OSError:
        return ''


def size(number):
    """1024 as people say it: 15.2 GB."""
    for unit in ('B', 'kB', 'MB', 'GB', 'TB'):
        if number < 1000 or unit == 'TB':
            return '%.*f %s' % (0 if number >= 100 or unit in ('B', 'kB') else 1, number, unit)
        number /= 1024


def model():
    maker, name = (first_line('/sys/class/dmi/id/' + n) for n in ('sys_vendor', 'product_name'))
    maker = maker.split()[0] if maker else ''
    if maker.upper().startswith('ASUS'):
        maker = 'ASUS'
    return name if name.upper().startswith(maker.upper()) else ('%s %s' % (maker, name)).strip()


def system():
    try:
        with open('/etc/os-release') as f:
            found = re.search(r'^PRETTY_NAME="?([^"\n]*)', f.read(), re.M)
    except OSError:
        found = None
    return found[1] if found else os.uname().sysname


def processor():
    try:
        with open('/proc/cpuinfo') as f:
            found = re.search(r'^model name\s*:\s*(.*)', f.read(), re.M)
    except OSError:
        found = None
    name = re.sub(r'\((R|TM|tm|r)\)| CPU| @.*', '', found[1]) if found else os.uname().machine
    return '%s, %d threads' % (' '.join(name.split()), os.cpu_count() or 1)


def bios():
    version, date = (first_line('/sys/class/dmi/id/' + n) for n in ('bios_version', 'bios_date'))
    parts = date.split('/')
    if len(parts) == 3:                     # month/day/year
        date = '%s-%s-%s' % (parts[2], parts[0], parts[1])
    return '%s, %s' % (version, date) if version and date else version


def running():
    try:
        minutes = int(float(first_line('/proc/uptime').split()[0])) // 60
    except (IndexError, ValueError):
        return ''
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    return ' '.join('%d %s' % (n, unit) for n, unit in ((days, 'd'), (hours, 'h'), (minutes, 'min')) if n) or 'just started'


def memory():
    """(used, all) in bytes."""
    try:
        with open('/proc/meminfo') as f:
            lines = dict(re.findall(r'^(\w+):\s+(\d+) kB', f.read(), re.M))
        return (int(lines['MemTotal']) - int(lines['MemAvailable'])) * 1024, int(lines['MemTotal']) * 1024
    except (OSError, KeyError):
        return 0, 0


def storage():
    """[(name, used, all)] of the file systems with the system and with the home folder."""
    found = []
    for name, path in (('Storage', '/'), ('Storage, home', os.path.expanduser('~'))):
        try:
            device, s = os.stat(path).st_dev, os.statvfs(path)
        except OSError:
            continue
        if device not in [d for d, *_ in found]:
            free = s.f_bavail * s.f_frsize
            used = (s.f_blocks - s.f_bfree) * s.f_frsize
            found.append((device, name, used, used + free))
    return [entry[1:] for entry in found]


def folder_size(path):
    """Bytes of the files in it; fine for a trash, too slow for a home folder."""
    total = 0
    for folder, _, names in os.walk(path):
        for name in names:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                pass
    return total


def packages():
    try:
        with open('/var/lib/dpkg/status', errors='replace') as f:
            return f.read().count('\nStatus: install ok installed\n')
    except OSError:
        return 0


HEAT = (('coretemp', 'Processor'), ('k10temp', 'Processor'), ('amdgpu', 'Graphics'), ('nouveau', 'Graphics'), ('nvme', 'SSD'), ('spd5118', 'Memory'), ('iwlwifi_1', 'Wi-Fi'))


def heat(slow=True):
    """[(name, degrees Celsius)] of the parts that tell it. An SSD needs 40 ms for the answer: not slow leaves it out."""
    found = {}
    base = '/sys/class/hwmon'
    try:
        places = sorted(os.listdir(base))
    except OSError:
        return []
    names = dict(HEAT)
    for place in places:
        kind = first_line(os.path.join(base, place, 'name'))
        part = names.get(kind) if slow or kind != 'nvme' else None
        value = first_line(os.path.join(base, place, 'temp1_input')) if part else ''
        if value.lstrip('-').isdigit():
            found.setdefault(part, int(value) / 1000)
    return [(part, found[part]) for part in dict.fromkeys(names.values()) if part in found]


def checks():
    """(good, text) from the last run of system-check, or None if there is none."""
    try:
        with open(CHECK_STATE) as f:
            data = json.load(f)
        bad, count, when = len(data['problems']), data.get('checks'), data.get('checked')
        text = '%d found' % bad if bad else 'All %d checks pass' % count if isinstance(count, int) else 'Nothing found'
        if isinstance(when, (int, float)):
            text += time.strftime(', %-d %b %H:%M', time.localtime(when))
        return not bad, text
    except (OSError, ValueError, KeyError, TypeError):
        return None
