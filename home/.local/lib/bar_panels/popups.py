"""Where and how long dunst shows notifications, and which programs only reach the list. The choices are a
file next to dunstrc, which stays as it is. This module needs no GTK."""
import os
import re
import subprocess
import sys

from . import choices

FILE = os.path.join(choices.CONFIG, 'dunst/dunstrc.d/95-settings.conf')
GAP = 16                # as in dunstrc
PLACES = {'top-left': 'Top left', 'top-center': 'Top', 'top-right': 'Top right',
          'bottom-left': 'Bottom left', 'bottom-center': 'Bottom', 'bottom-right': 'Bottom right'}


def text(place, seconds, quiet, bar_top=False, bar=28):
    """bar is the height of dwm's bar, at the lower or the upper edge of the screen."""
    parts = []
    if place or bar_top:
        place = place or 'top-right'        # as in dunstrc, but below the bar
        parts.append('[global]\n    origin = %s\n    offset = (%d, %d)' % (
            place, 0 if place.endswith('center') else GAP, GAP + bar * (place.startswith('top') == bar_top)))
    if seconds:
        parts.append('[urgency_low]\n    timeout = %ds' % max(2, round(seconds * 5 / 8)))
        parts.append('[urgency_normal]\n    timeout = %ds' % seconds)
    for i, name in enumerate(quiet):
        # Two rules, because one knows only one urgency: critical alerts still appear.
        for urgency in ('low', 'normal'):
            parts.append('[quiet-%d-%s]\n    appname = "^%s$"\n    msg_urgency = %s\n    skip_display = yes' % (
                i + 1, urgency, re.sub(r'[^\w -]', '.', name), urgency))    # a dot is any character
    return '\n\n'.join(parts)


def use(place, seconds, quiet, bar_top=False, bar=28):
    """None is what dunstrc says."""
    new = text(place, seconds, quiet, bar_top, bar)
    if new:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE + '.new', 'w') as f:
            f.write('# Written by the Settings window. Change dunstrc or the settings, not this file.\n\n' + new + '\n')
        os.replace(FILE + '.new', FILE)
    elif os.path.exists(FILE):
        os.remove(FILE)
    else:
        return
    try:
        done = subprocess.run(['dunstctl', 'reload'], capture_output=True, text=True, timeout=5)
        if done.returncode:
            print('dunstctl reload: %s' % done.stderr.strip(), file=sys.stderr, flush=True)
    except (OSError, subprocess.TimeoutExpired) as e:
        print('dunstctl reload: %s' % e, file=sys.stderr, flush=True)
