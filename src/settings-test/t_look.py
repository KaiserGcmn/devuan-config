"""The appearance command: the files it writes for btm and Qt programs, and the corners of claude-askpass."""
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
LIB = os.environ.get('LIB') or os.path.expanduser('~/.local')
REAL, home = os.path.expanduser('~'), tempfile.mkdtemp(prefix='look-test-')
os.environ.update(HOME=home, XDG_CONFIG_HOME=home + '/.config', LOGIN_SCREEN_FOLDER=home)
os.environ.pop('DISPLAY', None)             # nothing of the running desktop is told


def say(good, text):
    print('ok ' if good else 'BAD', text)


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace('-', '_'), '%s/bin/%s' % (LIB, name))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def read(path):
    try:
        with open(home + '/.config/' + path) as f:
            return f.read()
    except FileNotFoundError:
        return None


try:
    for part in ('bottom/bottom.toml', 'qt5ct/qt5ct.conf'):
        os.makedirs(os.path.dirname(home + '/.config/' + part))
        shutil.copy(REAL + '/.config/' + part, home + '/.config/' + part)
    sys.path.insert(0, LIB + '/lib')
    ap = load('appearance')
    ap.LOGIN_TABLE = home + '/login'        # not the one of this computer
    palette = home + '/.config/appearance/qt.conf'
    qt5ct = re.sub('(?m)^color_scheme_path=.*', 'color_scheme_path=' + ap.QT_ORIGINAL, read('qt5ct/qt5ct.conf'))
    ap.store(ap.QT5CT, qt5ct)
    bottom = read('bottom/bottom.toml')
    blues = lambda text: re.findall('(?i)6baaee|508fec|5aa9ff|3d8bff', text or '')
    choose = lambda **s: ap.choose(ap.colors.clean({**ap.colors.DEFAULT, **s}))

    choose(accent='#e0483e', background='#020305', text='#dedede', corners='square')
    new = read('appearance/bottom.toml')
    say(new and '"#e0483e"' in new and not blues(new) and blues(bottom), 'btm: the accent instead of the blues')
    say(new and len(new.splitlines()) == len(bottom.splitlines()) and '#8ac5a5' in new, 'btm: the rest stays')
    new = read('appearance/qt.conf')
    lists = lambda text: [len(line.split(',')) for line in text.splitlines() if '=' in line]
    with open(ap.QT_ORIGINAL) as f:
        old = f.read()
    say(new and not blues(new) and lists(new) == lists(old) and len(re.findall('#ff[0-9a-f]{6}', new)) == sum(lists(old)),
        'Qt: a whole palette without the blues')
    say('color_scheme_path=%s\n' % palette in read('qt5ct/qt5ct.conf'), 'Qt: qt5ct.conf names it')
    ask = load('claude-askpass')
    css = ask.chosen_colours(ask.CSS).decode()
    say(set(re.findall(r'border-radius: (\d+)px', css)) == {'0'} and '#e0483e' in css, 'askpass: square corners, accent')
    choose(corners='round')
    css = ask.chosen_colours(ask.CSS).decode()
    say(set(re.findall(r'border-radius: (\d+)px', css)) == {'13', '10'}, 'askpass: round corners')
    choose()
    say(read('appearance/bottom.toml') is None and read('appearance/qt.conf') is None, 'default: both files go')
    say(read('qt5ct/qt5ct.conf') == qt5ct and read('bottom/bottom.toml') == bottom, 'default: the originals are as before')
    say(ask.chosen_colours(ask.CSS) == ask.CSS, 'default: askpass has its original look')
    other = qt5ct.replace(ap.QT_ORIGINAL, '/usr/share/qt5ct/colors/darker.conf')
    ap.store(ap.QT5CT, other)
    choose(accent='#e0483e')
    say(read('qt5ct/qt5ct.conf') == other, 'another palette chosen in qt5ct stays')

    # the themes
    c = ap.colors
    ready = {name: c.clean(theme) for name, theme in c.THEMES.items()}
    terminal = lambda settings: {name: new for name, _, _, new in ap.terminal_colours(c.Look(settings, 'term'))}
    greys = [terminal(ready['Batman'])['color%d' % i] for i in range(1, 16)]
    say(len(set(greys)) == 15 and all(g[1:3] == g[3:5] == g[5:] for g in greys) and min(c.contrast(g, '#000000') for g in greys) > 2.5,
        'Batman: as many greys as there are colours, all to be seen on black')
    say(not c.shades(c.clean({**ready['Batman'], 'term_red': '#e5646e'})) and c.shades({**ready['Batman'], 'alert': '#ff8a1f', 'corners': 'round'})
        and not any(c.shades(s) for name, s in ready.items() if name != 'Batman'), 'they belong to its terminal only')
    far = lambda a, b: sum(weight * sum((int(a[k][i:i + 2], 16) - int(b[k][i:i + 2], 16)) ** 2 for i in (1, 3, 5)) ** 0.5
                           for k, weight in (('accent', 1), ('background', 2), ('text', 0.5)))
    near = min((far(ready[a], ready[b]), a, b) for a in ready for b in ready if a < b)
    say(near[0] > 50, 'no two themes look alike; the nearest: %.0f %s, %s' % near)
    on_fill = lambda look, fill: c.contrast(look.colour(fill), look.colour('#e2e4e8'))
    worst = min((on_fill(c.Look(s), '#3760a3'), name) for name, s in ready.items())
    under = min((on_fill(c.Look(s), '#416cb2'), name) for name, s in ready.items())
    say(worst[0] > 4.4 and under[0] > 3.9, 'the text on a chosen button can be read in every theme; the least: %.1f %s, under the pointer %.1f %s' % (*worst, *under))
    surfaces = ('#13161c', '#171b21', '#1a1e22', '#1e2430', '#2b3238', '#3a4045')         # cards, buttons, under the pointer, lines
    flat = []
    for name, theme in {**ready, 'black': {'background': '#000000'}}.items():
        look = c.Look(theme)
        steps = [c.contrast(look.colour(s), look.colour('#0f1216')) / c.contrast(s, '#0f1216') for s in surfaces]
        light = [c.contrast(look.colour(s), '#000000') for s in surfaces]
        if min(steps) < 0.96 or light != sorted(light):
            flat.append('%s %.2f' % (name, min(steps)))
    say(not flat, 'cards, buttons and lines stand out from the background in every theme as in the original %s' % flat)

    # which file btm gets
    script = open(LIB + '/bin/btm').read().replace('exec "$real"', 'printf "%s|"')
    called = lambda *a: subprocess.run(['sh', '-c', script, 'btm', *a], capture_output=True, text=True).stdout
    mine = home + '/.config/appearance/bottom.toml'
    say(called('-b') == '--config_location|%s|-b|' % mine, 'btm gets the chosen colours')
    say(called('-C', '/x') == '-C|/x|', 'btm: a file given by hand wins')
    os.unlink(mine)
    say(called('-b') == '-b|', 'btm without a choice')
finally:
    shutil.rmtree(home)
