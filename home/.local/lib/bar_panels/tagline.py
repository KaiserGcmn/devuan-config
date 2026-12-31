"""Colours of their own for the numbers of the workspaces, and the place of the bar. dwm reads them from a small file
(~/.local/src/desktop-patches/dwm/tagcolors.h) when it starts and when it is told. This module needs no GTK."""
import os
import subprocess
import time

from . import choices, colors

FILE = os.path.join(choices.CONFIG, 'dwm-tags.conf')
COUNT = 9               # tags in dwm's config.h
# The accents of the Appearance page, and what they lack.
COLOURS = (*colors.ACCENTS, ('Yellow', '#f0d060'), ('White', '#edf0f4'))


def valid(value):
    return isinstance(value, dict) and all(
        key in map(str, range(1, COUNT + 1)) and colors.is_colour(colour) for key, colour in value.items())


def fit(colour):
    """The colour, light enough to be read on the bar."""
    return colors.fit('load_normal', colour.lower())


def use(wish, top=False):
    if wish or top:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE + '.new', 'w') as f:
            f.write('# Written by the Settings window.\n' + 'bar top\n' * top
                    + ''.join('%s %s\n' % item for item in sorted(wish.items())))
        os.replace(FILE + '.new', FILE)
    elif os.path.exists(FILE):
        os.remove(FILE)
    # The same word as after new colours: dwm reads them all again.
    subprocess.run(['xprop', '-root', '-f', '_APPEARANCE_CHANGED', '32c', '-set', '_APPEARANCE_CHANGED',
                    str(int(time.time()) & 0x7fffffff)], timeout=5)
