"""How dwm lays out the windows, chosen on the Windows page of the settings window. tagline.py writes these lines into the file
that dwm reads; dwm/tagcolors.h has what they mean. This module needs no GTK."""
CHOICES = {'window_layout': ('tile', 'float', 'mono'), 'window_new': ('main', 'last')}
LIMITS = {'window_main': (20, 80), 'window_gap': (0, 40)}       # percent, pixels
DEFAULTS = {'window_layout': 'tile', 'window_main': 55, 'window_gap': 0, 'window_new': 'main', 'window_follow': True}


def lines(wish):
    """What differs from config.h."""
    found = []
    for key, usual in DEFAULTS.items():
        value = wish[key]
        if value != usual:
            found.append('window %s %s\n' % (key[len('window_'):], 'no' if value is False else value))
    return ''.join(found)
