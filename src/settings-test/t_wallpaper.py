"""The Wallpaper page: the small pictures, and what dwm-wallpaper is told for the desktop, the login and the lock screen. Login and
lock only with a stand-in (paper.py), or the real screens would change; the desktop at last with the real program."""
import json
import os
import shutil
import subprocess
import sys
import time

import room
from PIL import Image

sys.path.insert(0, room.LIB + '/lib')
from bar_panels import page_wallpaper     # noqa: E402

r = room.Room(317)
W, COMMAND = r.config + '/dwm-desktop/wallpapers', r.home + '/bin/dwm-wallpaper'
calls = lambda: r.read('papers').splitlines() if os.path.exists(r.home + '/papers') else []
desk = lambda: json.loads(r.read('.config/dwm-desktop/wallpaper.json'))
cache = lambda: [f for f in os.listdir(r.home + '/.cache/appearance/pictures') if f.endswith('.jpg')] if os.path.isdir(r.home + '/.cache/appearance/pictures') else []
last = lambda *words: r.until(lambda: calls() and calls()[-1] == ' '.join(words))
RED, BLUE, GREEN = (200, 20, 20), (20, 20, 200), (20, 160, 20)


def seen(colour):
    """How many pixels of the window have this colour."""
    shot = r.screen('papers').convert('RGB').resize((480, 300))
    return sum(all(abs(a - b) < 24 for a, b in zip(p, colour)) for p in shot.getdata())



def program(text):
    """What is started as dwm-wallpaper from now on. Without the right to run the installed one would be found, and change the real
    login and lock screen: that happened once."""
    with open(COMMAND + '.new', 'w') as f:
        f.write(text)
    os.chmod(COMMAND + '.new', 0o755)
    os.replace(COMMAND + '.new', COMMAND)
    found = shutil.which('dwm-wallpaper', path=r.env['PATH'])
    if found != COMMAND or "'/usr/local/share/" in text or '"/usr/local/share/' in text:
        sys.exit('BAD this would change the real screens: %s' % found)


try:
    status = page_wallpaper.read_status('Playing: x\nLogin: /a (1)/b.png (blur 2, dim 10, contain, 3.1 s loop)\nLock: same as login (no lock background of its own)\n')
    r.say(status['login'] == {'path': '/a (1)/b.png', 'blur': 2, 'dim': 10, 'fit': 'contain', 'says': 'Black'} and status['lock']['path'] is None
          and 'login' in status['lock']['says'], 'the answer of the program is understood: %s' % status['login'])
    program(open(room.HERE + '/paper.py').read())
    os.makedirs(W)
    for name, colour in (('red.png', RED), ('blue.jpg', BLUE), ('broken.png', (90, 90, 90)), ('torn.png', None), ('notes.txt', None), ('.hidden.png', None)):
        if colour:
            Image.new('RGB', (640, 400), colour).save('%s/%s' % (W, name))
        else:
            with open('%s/%s' % (W, name), 'w') as f:
                f.write('no picture')
    Image.new('P', (320, 200)).save(W + '/still.gif')
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', 'color=c=0x14a014:s=640x400:r=10:d=2', '-pix_fmt', 'yuv420p', W + '/green film.mp4'], check=True)
    r.write('.config/dwm-desktop/wallpaper.json', {'path': W + '/red.png'})
    r.page('wallpaper')
    r.say(r.until(lambda: len(cache()) == 5) and r.until(lambda: seen(BLUE) > 300 and seen(GREEN) > 300 and seen(RED) > 2000), 'the pictures of the folder, and a large one of the wallpaper')
    texts = r.texts()
    r.say(all(name not in texts for name in ('notes.txt', '.hidden.png')) and 'GIF' in texts and 'Video' in texts, 'nothing else, and what moves is marked')
    r.say(r.until(lambda: not r.ask('tip', 'torn.png')) and r.ask('tip', 'broken.png'), 'a file that cannot be read is left out')
    r.picture('wallpaper-page')
    r.press('tip', 'green film.mp4')
    r.say(last('desktop', W + '/green film.mp4') and r.until(lambda: r.shows('green film.mp4')) and r.until(lambda: seen(GREEN) > 2000), 'a click uses one')
    r.press('button', 'Without windows')
    r.say(last('desktop', '--powersave') and r.until(lambda: desk().get('powersave') is True), 'a video stops for windows')
    r.press('button', 'Until covered')
    r.say(last('desktop', '--no-powersave') and r.until(lambda: desk().get('powersave') is False), 'and does not')
    r.press('button', 'Whole')
    r.say(last('desktop', '--fit', 'contain') and r.until(lambda: desk().get('fit') == 'contain'), 'the whole picture')
    r.press('button', 'Automatic')
    r.say(last('desktop', W + '/green film.mp4') and r.until(lambda: 'fit' not in desk()), 'and as the program thinks')
    r.press('button', 'Use there')
    r.say(last('all', W + '/green film.mp4'), 'login and lock too')
    r.press('tip', 'broken.png')
    r.say(r.until(lambda: r.shows('not a picture')) and desk()['path'].endswith('.mp4'), 'the page says what went wrong')
    r.say(r.read('errors').count('\n') <= 2 and 'not a picture' in r.read('errors'), 'and the log too')
    r.errors.truncate(0), r.errors.seek(0)
    r.press('tip', 'Black')
    r.say(last('black') and r.until(lambda: desk()['path'] is None), 'plain black')
    r.press('tip', 'blue.jpg')
    r.until(lambda: desk()['path'] and desk()['path'].endswith('blue.jpg'))

    r.press('button', 'Login screen')
    r.say(r.until(lambda: r.shows('green film.mp4') and r.shows('Darkness')), 'the login screen has the one from before')
    r.press('tip', 'red.png')
    r.say(last('login', W + '/red.png') and r.until(lambda: json.loads(r.read('paper.json'))['login']['path'].endswith('red.png')), 'a picture of its own')
    r.until(lambda: r.shows('red.png'))
    time.sleep(0.5)
    before = len(calls())
    for share in (0.5, 0.6, 0.7):
        r.press('scale', 'Blur', share)
    r.say(r.until(lambda: len(calls()) > before) and calls()[-1].startswith('login --blur ') and calls()[-1].endswith('--dim 55'), 'blur: %s' % calls()[-1])
    time.sleep(1.2)
    r.say(len(calls()) - before <= 3 and json.loads(r.read('paper.json'))['login']['blur'] > 25, 'the last place of the slider counts: %s' % calls()[before:])
    r.press('scale', 'Darkness', 0.2)
    r.say(r.until(lambda: json.loads(r.read('paper.json'))['login']['dim'] < 30) and json.loads(r.read('paper.json'))['login']['blur'] > 25, 'darkness, and the blur stays')
    time.sleep(0.6)
    r.press('button', 'As the desktop')
    r.say(last('login') and r.until(lambda: json.loads(r.read('paper.json'))['login']['path'].endswith('blue.jpg')), 'as the desktop')
    r.until(lambda: r.shows('blue.jpg'))
    r.press('button', 'Preview')
    r.say(last('preview', 'login'), 'preview')
    r.press('button', 'Lock screen')
    r.until(lambda: r.shows('green film.mp4'))
    r.press('button', 'Whole')
    r.say(last('lock', '--fit', 'contain'), 'the lock screen by itself')
    r.picture('wallpaper-lock')

    # a copy is deleted for good, but not without asking
    cross = lambda name: r.ask('tip', 'Delete ' + name)
    r.say(r.until(lambda: cross('red.png')) and not cross('blue.jpg') and not cross('green film.mp4'), 'a cross on each that no screen uses')
    copied = len(cache())
    r.press('tip', 'Delete broken.png')
    r.say(r.shows('Delete for good?') and os.path.exists(W + '/broken.png'), 'the cross asks first')
    r.picture('wallpaper-sure')
    r.press('button', 'Keep')
    r.say(r.until(lambda: cross('broken.png')) and os.path.exists(W + '/broken.png'), 'no: it stays')
    r.press('tip', 'Delete broken.png')
    r.until(lambda: r.ask('button', 'Delete'))
    r.press('button', 'Delete')
    r.say(r.until(lambda: not os.path.exists(W + '/broken.png')) and r.until(lambda: cross('red.png')) and not r.ask('tip', 'broken.png') and len(cache()) == copied - 1
          and not os.path.exists(r.home + '/.local/share/Trash'), 'yes: it is gone, its small copy too, and not in the trash')
    os.chmod(W, 0o555)
    r.press('tip', 'Delete still.gif')
    r.until(lambda: r.ask('button', 'Delete'))
    r.press('button', 'Delete')
    r.say(r.shows('still.gif: Permission denied') and os.path.exists(W + '/still.gif'), 'a folder that may not be changed: the page says so')
    os.chmod(W, 0o755)

    # new ones are copied; the file they come from is not needed any more
    os.mkdir(r.home + '/wallpapers')
    Image.new('RGB', (640, 400), (200, 200, 20)).save(r.home + '/wallpapers/yellow ü 100%.png')
    Image.new('RGB', (640, 400), (20, 200, 200)).save(r.home + '/wallpapers/red.png')       # another picture with a name that is there
    shutil.copy(W + '/blue.jpg', r.home + '/wallpapers/blue.jpg')
    with open(r.home + '/wallpapers/bad.png', 'w') as f:
        f.write('no picture')
    dialog = lambda: r.do('xdotool', 'search', '--onlyvisible', '--name', '^Pictures, GIFs and videos').stdout.split()

    def add(*names):
        r.press('button', 'Add…')
        r.until(dialog)
        time.sleep(0.7)
        if names:
            r.do('xdotool', 'type', '--delay', '20', '/')       # the line for a path
            time.sleep(0.3)
            r.do('xdotool', 'key', 'ctrl+a')
            r.do('xdotool', 'type', '--delay', '20', r.home + '/wallpapers/' + names[0])
            time.sleep(0.3)
        else:                       # all in the folder in which it begins
            x, y, w, h = [int(line.split('=')[1]) for line in r.do('xdotool', 'getwindowgeometry', '--shell', dialog()[0]).stdout.split()[1:5]]
            r.click(x + w // 2, y + 160)
            r.do('xdotool', 'key', 'ctrl+a')
            time.sleep(0.3)
            r.screen('dialog')
        r.do('xdotool', 'key', 'Return')
        if not r.until(lambda: not dialog(), 2):
            r.do('xdotool', 'key', 'Return')
        return r.until(lambda: not dialog())
    add('yellow ü 100%.png')
    r.say(r.until(lambda: calls()[-1] == 'lock %s/yellow ü 100%%.png' % W), 'a single one is copied and used from there: %s' % calls()[-1])
    r.until(lambda: r.shows('yellow ü 100%.png'))
    before = len(calls())
    add()
    r.say(r.until(lambda: r.shows('bad.png is no picture')) and sorted(f for f in os.listdir(W) if f != 'notes.txt') ==
          sorted(['.hidden.png', 'blue.jpg', 'green film.mp4', 'red 2.png', 'red.png', 'still.gif', 'torn.png', 'yellow ü 100%.png']) and len(calls()) == before,
          'several are added; the same one twice is one, another one with its name gets a number: %s' % sorted(os.listdir(W)))
    shutil.rmtree(r.home + '/wallpapers')

    # the real program, only for the desktop of this hidden display
    # and with login and lock pictures in the folder of this test
    for name in ('login-screen', 'lock-screen'):
        os.makedirs('%s/share/%s' % (r.home, name))
    with open('/usr/local/bin/dwm-wallpaper') as f:
        real = f.read()
    program(real.replace('/usr/local/share/', r.home + '/share/'))
    stamp = [os.stat(p).st_mtime_ns for p in page_wallpaper.DRAWN.values() if os.path.exists(p)]
    r.press('button', 'Desktop')
    r.until(lambda: r.shows('Use there'))
    r.press('tip', 'red.png')
    r.say(r.until(lambda: desk()['path'].endswith('red.png')), 'the real one takes a picture')
    r.until(lambda: r.shows('red.png'))
    r.do('xdotool', 'mousemove', '5', '300')
    r.say(r.until(lambda: r.screen('papers').convert('RGB').getpixel((40, 600)) == RED), 'and shows it: %s' % (r.screen('papers').convert('RGB').getpixel((40, 600)),))
    r.press('button', 'Whole')
    r.say(r.until(lambda: desk().get('fit') == 'contain'), 'the whole picture')
    time.sleep(0.5)
    r.press('button', 'Automatic')
    r.say(r.until(lambda: not desk().get('fit')) and desk()['path'].endswith('red.png'), 'and as the program thinks')
    time.sleep(0.5)
    r.press('button', 'Without windows')
    r.say(r.until(lambda: desk().get('powersave') is True) and desk()['path'].endswith('red.png'), 'powersave')
    time.sleep(0.5)
    r.press('button', 'Undo')
    r.say(r.until(lambda: not desk().get('powersave')), 'undo')
    r.press('button', 'Use there')
    r.say(r.until(lambda: all(os.path.exists('%s/share/%s/background.png' % (r.home, name)) for name in ('login-screen', 'lock-screen'))), 'login and lock too')
    r.say([os.stat(p).st_mtime_ns for p in page_wallpaper.DRAWN.values() if os.path.exists(p)] == stamp, 'the real login and lock screen are as before')
finally:
    r.close()
