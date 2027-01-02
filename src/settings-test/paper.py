#!/usr/bin/python3
"""Stands in for dwm-wallpaper in t_wallpaper.py: keeps what it is told in $HOME, and writes down each call."""
import json
import os
import sys
import time

HOME, words = os.environ['HOME'], sys.argv[1:]
CONFIG, STATE = HOME + '/.config/dwm-desktop/wallpaper.json', HOME + '/paper.json'


def read(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


desk, screens = read(CONFIG), read(STATE)
if words[0] == 'status':
    for name in ('login', 'lock'):
        at = screens.get(name)
        print('%s: %s' % (name.capitalize(), '%s (blur %g, dim %g%s)' % (at['path'], at['blur'], at['dim'], ', contain' * (at['fit'] == 'contain')) if at else
                          'missing (plain black)' if name == 'login' else 'same as login (no lock background of its own)'))
    sys.exit()
with open(HOME + '/papers', 'a') as f:
    f.write(' '.join(words) + '\n')
time.sleep(0.2)
if words[-1].endswith('broken.png'):
    sys.exit('dwm-wallpaper: not a picture: broken.png')
options = {words[i][2:]: words[i + 1] for i in range(len(words) - 1) if words[i] in ('--blur', '--dim', '--fit')}
file = next((w for w in words[1:] if w.startswith('/')), None)
if words[0] in ('desktop', 'all', 'black'):
    if file or words[0] == 'black':
        desk = {**{k: v for k, v in desk.items() if k == 'powersave'}, 'path': file}
    if 'fit' in options:
        desk['fit'] = options['fit']
    for word, on in (('--powersave', True), ('--no-powersave', False)):
        if word in words:
            desk['powersave'] = on
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    with open(CONFIG, 'w') as f:
        json.dump(desk, f)
for name in ('login', 'lock'):
    if words[0] in (name, 'all'):
        at = {'blur': 4, 'dim': 55, 'fit': 'fill', 'path': desk.get('path'), **screens.get(name, {})}
        at.update({k: float(v) if k != 'fit' else v for k, v in options.items()}, **({'path': file} if file else {} if options else {'path': desk.get('path')}))
        screens[name] = at
with open(STATE, 'w') as f:
    json.dump(screens, f)
