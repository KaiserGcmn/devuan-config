"""Themes from the colours of the wallpaper: the colours that are found, what is stored, the command and the page."""
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

import room

sys.path.insert(0, room.LIB + '/lib')
r = room.Room(277)
os.environ.update({key: r.env[key] for key in ('HOME', 'XDG_CONFIG_HOME', 'LOGIN_SCREEN_FOLDER')})
os.environ.pop('XDG_CACHE_HOME', None)
from bar_panels import colors, picture  # noqa: E402

folder = tempfile.mkdtemp(dir=r.home)


def paint(name, ground, *spots):
    image = Image.new('RGB', (960, 600), ground)
    for i, spot in enumerate(spots):
        ImageDraw.Draw(image).ellipse((40 + 220 * i, 200, 240 + 220 * i, 400), fill=spot)
    image.save('%s/%s' % (folder, name))
    return '%s/%s' % (folder, name)


def use(path):
    r.write('.config/dwm-desktop/wallpaper.json', {'path': path})


def command(*words):
    return subprocess.run([room.LIB + '/bin/appearance', *words], env=r.env, capture_output=True, text=True)


chosen = lambda: json.loads(r.read('.config/appearance/settings.json') or '{}')
stored = lambda: json.loads(r.read('.cache/appearance/picture.json') or '{}')
try:
    red, two = paint('red.png', '#08090c', '#d02020'), paint('two.png', '#0a1020', '#3060d0', '#3060d0', '#e09020')
    r.say(list(picture.look(red)) == ['Red'], 'a red spot: %s' % picture.look(red))
    r.say(list(picture.look(two)) == ['Blue', 'Orange'], 'two colours, the larger one first: %s' % list(picture.look(two)))
    r.say(list(picture.look(paint('grey.png', '#202020', '#c0c0c0'))) == ['Grey'], 'a grey picture gives grey')
    many = [picture.look(paint('%d.png' % i, ground, spot)) for i, (ground, spot) in enumerate(
        (g, s) for g in ('#000000', '#ffffff', '#ffff00', '#400000') for s in ('#ff0000', '#00ff00', '#0000ff', '#ffffff', '#010101'))]
    r.say(all(many) and all(colors.clean(t)[k] == t[k] for found in many for t in found.values() for k in t),
          'pure colours too: every theme is within the limits')
    r.say(all(colors.contrast(t['text'], t['background']) > 9 for found in many for t in found.values()), 'and its text can be read')
    video = folder + '/two.mp4'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-loop', '1', '-i', two, '-t', '2', '-pix_fmt', 'yuv420p', video], check=True)
    r.say(list(picture.look(video)) == ['Blue', 'Orange'], 'a video')
    with open(folder + '/broken.png', 'wb') as f:
        f.write(b'\x89PNG no picture')
    r.say(picture.look(folder + '/broken.png') == {} and picture.look(folder + '/none.png') == {}, 'nothing from a damaged or missing file')
    r.say(not stored(), 'only the wallpaper is stored')

    before = chosen()
    done = command('match')
    r.say(done.returncode and 'no picture' in done.stderr and chosen() == before, 'without a wallpaper the command says so')
    done = command('match', folder + '/broken.png')
    r.say(done.returncode and 'no colours' in done.stderr and chosen() == before, 'and with a damaged one')
    use(two)
    done = command('match')
    r.say(done.returncode == 0 and 'Blue' in done.stdout and 'Orange' in done.stdout and colors.to_lch(chosen()['accent'])[2] > 240
          and chosen().get('corners') == before.get('corners'), 'match: %s' % done.stdout.strip())
    r.say(list(stored()['themes']) == ['Blue', 'Orange'] and picture.known(two) == picture.look(two), 'it is stored now')
    command('undo')
    r.say(chosen() == before, 'undo')

    use(red)
    r.say(picture.known(red) is None, 'another wallpaper is not known yet')
    p = r.page('appearance')
    r.say(r.shows('From the wallpaper') and list(stored()['themes']) == ['Red'], 'the page looks at it and offers it')
    r.picture('wallpaper-themes')
    r.tap(298, 363)             # the first card of the page; they are drawn, they have no labels
    r.say(r.shows('Only shown here so far') and chosen() == before, 'a card shows its colours')
    r.picture('wallpaper-chosen')
    r.press('button', 'Apply')
    r.say(r.until(lambda: chosen().get('accent') == picture.known(red)['Red']['accent']), 'Apply')
    r.until(lambda: 'Applying…' not in r.texts(), 15)
    use(two)
    r.press('button', 'Shape')
    r.press('button', 'Themes')
    r.say(r.until(lambda: list(stored()['themes']) == ['Blue', 'Orange']) and r.shows('From the wallpaper'), 'a wallpaper chosen meanwhile')
    r.press('button', 'Undo')
    r.say(r.until(lambda: chosen() == before, 15), 'Undo')
    use(None)
    r.press('button', 'Shape')
    r.press('button', 'Themes')
    r.say(r.until(lambda: 'From the wallpaper' not in r.texts()), 'plain black offers nothing')
    p.terminate()
finally:
    r.close()
