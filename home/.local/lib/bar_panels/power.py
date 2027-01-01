"""Battery, charge limit and power mode: sysfs, TLP and power-mode."""
import functools
import glob
import os

from .common import HERE
from .ui import icon_or

SUPPLIES = '/sys/class/power_supply'
CHARGE_LIMIT = '/usr/local/libexec/charge-limit'    # charge-limit 80|100
CARE_LIMIT = 80                                     # battery care stops charging here
POWER_MODE = os.path.join(HERE, 'power-mode')
TLP_MANUAL = '/run/tlp/manual_mode'     # TLP's manual mode: 0 = AC settings, 1 = battery settings
TLP_LAST = '/run/tlp/last_pwr'         # the settings TLP applied last: 0 = AC, 1 = battery
ULTRA = os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'),
                     'power-mode-ultra')     # power-mode keeps it while Ultra saver is on
NO_TURBO = '/sys/devices/system/cpu/intel_pstate/no_turbo'   # Intel: 0 = turbo on
BOOST = '/sys/devices/system/cpu/cpufreq/boost'              # other CPUs: 1 = turbo on
CPU = '/proc/cpuinfo'
CLOCK = '/sys/devices/system/cpu/cpu0/cpufreq'               # the limit in effect and the highest clock
POWER_ORDER = ('auto', 'performance', 'saver', 'turbo', 'ultra')
EVERYDAY = ('auto', 'performance', 'saver')     # a click on the tile goes through these, like Super+P
POWER = {   # mode: (name, icon, what it does); auto shows the icon of the mode in effect
    'auto': ('Auto', None, 'AC: performance, battery: saver'),
    'performance': ('Performance', 'power-profile-balanced-symbolic',
                    'Fast, and cooler than Turbo'),
    'turbo': ('Turbo', 'power-profile-performance-symbolic',
              'For heavy work: the most speed and heat'),
    'saver': ('Power saver', 'power-profile-power-saver-symbolic',
              'Long battery life, no turbo'),
    'ultra': ('Ultra saver', 'battery-caution-symbolic',
              'For emergencies: dim screen, black wallpaper'),
}
PLUGGED_IN = {'auto': 'The usual: the same as Performance', 'saver': 'Cool and quiet, no turbo'}    # without a battery


def supply(directory, name):
    try:
        with open(os.path.join(directory, name)) as f:
            return f.read().strip()
    except OSError:
        return ''


def find_battery():
    """The folder of the computer's battery, or None: BAT0, BAT1, CMB0... as the firmware calls
    it. The batteries of mice and headsets have the scope Device. slstatus and battery-alerts
    choose the same one."""
    for d in sorted(glob.glob(SUPPLIES + '/*')):
        if supply(d, 'type') == 'Battery' and supply(d, 'scope') != 'Device' and supply(d, 'present') != '0':
            return d
    return None


def battery():
    """(percent, icon, text, low) or None without a battery."""
    found = find_battery()
    if not found:
        return None

    def rd(name):
        return supply(found, name)

    def num(*names):
        for n in names:
            v = rd(n)
            if v.lstrip('-').isdigit():
                return abs(int(v))
        return 0

    cap = rd('capacity')
    if not cap.isdigit():
        return None
    pct, status = int(cap), rd('status')
    now, full, rate = num('charge_now', 'energy_now'), num('charge_full', 'energy_full'), \
        num('current_now', 'power_now')
    limit = num('charge_control_end_threshold') or 100

    def span(hours):
        mins = int(round(hours * 60))
        return '%d h %02d min' % (mins // 60, mins % 60) if mins >= 60 else '%d min' % mins

    step = min(100, pct // 10 * 10)
    if status == 'Discharging':
        text = span(now / rate) + ' left' if rate and now else 'On battery'
        icon = 'battery-level-%d-symbolic' % step
    elif status == 'Charging':
        goal = full * min(limit, 100) / 100
        text = 'Charging, %s to %d %%' % (span((goal - now) / rate), limit) if rate and goal > now else 'Charging'
        icon = 'battery-level-%d-charging-symbolic' % step
    else:
        text = 'Plugged in, held at %d %%' % limit if limit < 100 and pct >= limit - 3 else 'Plugged in'
        icon = 'battery-level-%d-charging-symbolic' % step
    return pct, icon_or(icon, 'battery-symbolic'), text, status == 'Discharging' and pct <= 10


def battery_details():
    """Second line on the power page: power now, health and charge cycles, as markup."""
    found = find_battery()
    if not found:
        return ''

    def rd(name):
        try:
            return abs(int(supply(found, name)))
        except ValueError:
            return 0

    parts = []
    watts = rd('power_now') / 1e6 or rd('current_now') * rd('voltage_now') / 1e12
    if watts >= 0.05:
        parts.append('%.1f W' % watts)
    full, new = rd('charge_full') or rd('energy_full'), rd('charge_full_design') or rd('energy_full_design')
    if full and new:
        parts.append('%d %% of new capacity' % round(100 * full / new))
    if rd('cycle_count'):
        parts.append('%d cycles' % rd('cycle_count'))
    return "\n<span foreground='#8a959d' size='small'>%s</span>" % ', '.join(parts) if parts else ''


def charge_limit():
    """The battery's charge limit in percent, or None if it has none."""
    found = find_battery()
    try:
        return int(supply(found, 'charge_control_end_threshold')) if found else None
    except ValueError:
        return None


def on_charger():
    """A computer without a battery always is. Some laptops that charge through USB-C have no supply of
    the kind Mains; there the battery tells."""
    found = find_battery()
    if found is None:
        return True
    mains = [supply(d, 'online') for d in glob.glob(SUPPLIES + '/*') if supply(d, 'type') == 'Mains']
    return '1' in mains if mains else supply(found, 'status') != 'Discharging'


@functools.cache
def knows_turbo():
    """Intel's switch is there for a CPU without turbo boost as well, so the CPU is asked too: ida is Intel's word for it and
    cpb that of AMD. Other kinds of CPU have no such list, there the switch alone counts."""
    with open(CPU) as f:
        flags = next((line.split() for line in f if line.startswith('flags')), None)
    return flags is None or 'ida' in flags or 'cpb' in flags


def turbo():
    """Is turbo boost on, without a limit for the clock? None if this computer has none, or no switch for it."""
    if not knows_turbo():
        return None
    for path, on in ((NO_TURBO, '0'), (BOOST, '1')):
        try:
            with open(path) as f:
                return f.read().strip() == on and not clock_limited()
        except OSError:
            pass
    return None


def clock_limited():
    """Performance may have turbo boost up to a lower clock than the CPU can do."""
    try:
        with open(CLOCK + '/scaling_max_freq') as limit, open(CLOCK + '/cpuinfo_max_freq') as top:
            return int(limit.read()) < int(top.read())
    except (OSError, ValueError):
        return False


def power_order():
    """The modes that this computer has, in the order of the page."""
    there = {'turbo': turbo() is not None, 'ultra': find_battery() is not None or os.path.exists(ULTRA)}
    return [mode for mode in POWER_ORDER if there.get(mode, True)]


def power_about(mode):
    """What the mode does, in a few words, and without Turbo where there is none."""
    words = (None if find_battery() else PLUGGED_IN.get(mode)) or POWER[mode][2]
    if turbo() is None:
        words = 'Fast' if mode == 'performance' else words.replace(', no turbo', '')
    return words


def power_mode():
    """TLP's mode, as power-mode sets it: 'auto', 'performance', 'turbo', 'saver' or 'ultra'.
    Turbo is TLP's AC mode with full turbo boost; Performance has none, or up to a limit."""
    try:
        with open(TLP_MANUAL) as f:
            manual = f.read().strip()
    except OSError:
        return 'auto'
    if manual == '0':
        return 'turbo' if turbo() else 'performance'
    if manual == '1':
        return 'ultra' if os.path.exists(ULTRA) else 'saver'
    return 'auto'


def power_in_effect():
    """The settings TLP runs now: 'performance' or 'saver'. In auto mode this is what
    TLP really switched to, so a switch that did not happen shows."""
    try:
        with open(TLP_LAST) as f:
            last = f.read().strip()
    except OSError:
        last = None
    if last in ('0', '1'):
        return 'performance' if last == '0' else 'saver'
    return 'performance' if on_charger() else 'saver'


def power_icon(mode):
    if mode == 'auto':
        mode = power_in_effect()
    return POWER[mode][1]
