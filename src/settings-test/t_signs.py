"""The logos in the bar, chosen on the Bar page: those of the two buttons, drawn by quick-tray at once, the eye, the logo of the system,
the sign for do not disturb, drawn by dwm, a
picture of the user, and what happens when that is gone or none."""
import os
import subprocess
import sys

from PIL import Image, ImageDraw

import room

sys.path.insert(0, room.LIB + '/lib')
r = room.Room(293)
os.environ.update({key: r.env[key] for key in ('HOME', 'XDG_CONFIG_HOME', 'DISPLAY')})       # save() tells dwm
from bar_panels import desktop, signs  # noqa: E402

notes = open(r.home + '/notes', 'w')
buttons = lambda: r.screen('buttons').crop((0, 1172, 62, 1200))
quick, notif = (lambda: buttons().crop((2, 0, 30, 28)).tobytes()), (lambda: buttons().crop((32, 0, 60, 28)).tobytes())
FILES = r.home + '/files'
os.mkdir(FILES)
with open(r.config + '/user-dirs.dirs', 'w') as f:
    f.write('XDG_PICTURES_DIR="$HOME/Pictures"\n')


def paint(name, mode, ground, *shapes):
    image = Image.new(mode, (300, 200), ground)
    for place, colour in shapes:
        ImageDraw.Draw(image).ellipse(place, fill=colour)
    image.save('%s/%s' % (FILES, name))
    return '%s/%s' % (FILES, name)


def use(slot, path):
    """What the page does after the file was chosen."""
    return subprocess.run(['/usr/bin/python3', '-c', '''
import sys
sys.path.insert(0, %r)
from bar_panels import desktop, signs
from gi.repository import GLib
try:
    desktop.save(**{"sign_" + sys.argv[1]: signs.keep(sys.argv[1], sys.argv[2])})
except GLib.Error as e:
    sys.exit(e.message)''' % (room.LIB + '/lib'), slot, path], env=r.env, capture_output=True, text=True)


def pixel(slot):
    """The colour in the middle of a button."""
    return buttons().getpixel((16 if slot == 'quick' else 46, 14))


try:
    r.say({'sign_' + slot: (*signs.DRAWN[slot], *signs.PICTURES[slot]) for slot in signs.DRAWN} == desktop.SIGNS
          and set(signs.NAMES) == {name for names in desktop.SIGNS.values() for name in names} | {'own'}, 'both files know the same symbols')
    r.page('bar')               # before quick-tray, which would open it in a process of its own
    # It must not become the pairing agent here.
    tray = r.start([room.LIB + '/bin/quick-tray'], env=dict(r.env, DBUS_SYSTEM_BUS_ADDRESS='unix:path=/nonexistent'), stderr=notes)
    r.until(lambda: len(set(quick())) > 4 and len(set(notif())) > 4)
    r.do('xdotool', 'mousemove', '900', '500')
    room.time.sleep(1)
    first = quick(), notif()
    r.say(r.shows('Logos') and r.shows('Power') and r.shows('Bell'), 'the page shows them')
    r.picture('signs')
    seen = {first[0]}
    for name in signs.names('quick')[1:]:
        desktop.save(sign_quick=name)
        r.until(lambda: quick() not in seen, 2)
        seen.add(quick())
    r.say(len(seen) == len(signs.names('quick')) and notif() == first[1], '%d symbols for quick settings, each at once' % len(seen))
    seen = {first[1]}
    for name in signs.names('notif')[1:]:
        desktop.save(sign_notif=name)
        r.until(lambda: notif() not in seen, 2)
        seen.add(notif())
    r.say(len(seen) == len(signs.names('notif')), '%d for the notifications' % len(seen))
    desktop.save(sign_quick='power', sign_notif='bell')
    r.say(r.until(lambda: (quick(), notif()) == first) and r.chosen() == {}, 'and back')
    r.beside('Quick settings', 707, 17)
    r.say(r.until(lambda: r.chosen() == {'sign_quick': 'dots'}) and r.until(lambda: quick() != first[0]) and r.shows('Dots'), 'a click on the page')
    r.beside('Quick settings', 569, 17)
    r.say(r.until(lambda: quick() == first[0]) and r.chosen() == {}, 'and on the usual one')

    desktop.save(sign_quick='iris')
    r.say(r.until(lambda: quick() != first[0]) and min(pixel('quick')) > 180, 'the eye has the colour of the bar: %s' % (pixel('quick'),))
    desktop.save(sign_tint=False)
    r.say(r.until(lambda: pixel('quick')[0] > 180 and pixel('quick')[1] < 90), 'or its own red: %s' % (pixel('quick'),))
    r.press('row', 'Form of the date')          # the page is made anew
    r.press('row', 'Form of the date')
    r.picture('signs-eye')

    # ---- a colour of their own
    place = lambda x, y: (r.beside('Colours of the logos', x, y), room.time.sleep(0.3))
    place(434, 105)                             # green, for the eye
    green = r.chosen().get('sign_colours', {}).get('quick')
    near = lambda slot, colour: any(max(abs(a - b) for a, b in zip(p, signs.rgb(colour))) < 12 / 255 for p in (
        tuple(v / 255 for v in p) for p in buttons().crop((2, 0, 30, 28) if slot == 'quick' else (32, 0, 60, 28)).getdata()))     # the bell is empty in the middle
    r.say(green and r.until(lambda: near('quick', green)) and notif() == first[1], 'a colour for one of them, also for a picture with its own: %s %s' % (green, pixel('quick')))
    place(320, 67)                              # the bell
    place(472, 105)
    amber = r.chosen()['sign_colours'].get('notif')
    r.say(amber not in (None, green) and r.until(lambda: near('notif', amber)) and near('quick', green), 'and one for the other: %s' % amber)
    r.picture('signs-colours')
    r.do('dunstctl', 'set-pause-level', '60')
    r.say(r.until(lambda: not near('notif', amber)), 'crossed out and darker while do not disturb is on')
    r.do('dunstctl', 'set-pause-level', '0')
    r.until(lambda: near('notif', amber))
    place(866, 67)
    r.say(r.chosen()['sign_colours'] == {'quick': amber, 'notif': amber} and r.until(lambda: near('quick', amber)), 'the same for both')
    # neon light, for each of them
    lit = lambda slot: sum(max(p) > 24 for p in buttons().crop((2, 0, 30, 28) if slot == 'quick' else (32, 0, 60, 28)).getdata())
    dark, plain = (lit('quick'), lit('notif')), (quick(), notif())
    r.press('switch', 'Neon light: Quick settings')
    r.say(r.until(lambda: lit('quick') > 1.6 * dark[0]) and r.chosen()['sign_neon'] == ['quick'] and lit('notif') < 1.2 * dark[1], 'one shines: %s, before %s' % ((lit('quick'), lit('notif')), dark))
    r.press('switch', 'Neon light: Notifications')
    r.say(r.until(lambda: lit('notif') > 1.6 * dark[1]) and sorted(r.chosen()['sign_neon']) == ['notif', 'quick'], 'and the other: %d' % lit('notif'))
    r.do('xdotool', 'mousemove', '900', '20')
    r.picture('signs-neon')
    buttons().resize((620, 280), Image.NEAREST).save(os.environ['SHOTS'] + '/bar-neon.png') if os.environ.get('SHOTS') else None
    r.press('switch', 'Neon light: Quick settings')
    r.press('switch', 'Neon light: Notifications')
    r.say(r.until(lambda: (quick(), notif()) == plain) and 'sign_neon' not in r.chosen(), 'and both are as before')
    use('notif', paint('full.png', 'RGB', (0, 0, 200)))
    r.press('row', 'Form of the date')          # the page is made anew
    r.press('row', 'Form of the date')
    place(434, 105)
    r.say(r.chosen()['sign_colours']['notif'] == amber and r.until(lambda: pixel('notif')[2] > 150), 'a picture that fills its ground keeps its colours')
    r.picture('signs-full')
    signs.remove('notif', desktop.load()['sign_notif'])
    desktop.save(sign_notif='bell', sign_quick='power', sign_tint=True)
    place(937, 67)
    r.say(r.until(lambda: (quick(), notif()) == first) and r.chosen() == {}, 'and as the bar again')

    shape = paint('../Pictures/shape.png', 'RGBA', (0, 0, 0, 0), ((100, 50, 200, 150), (255, 0, 0, 255)))
    r.beside('Quick settings', 938, 17)
    dialog = lambda: r.do('xdotool', 'search', '--onlyvisible', '--name', '^Picture for the bar$').stdout.split()
    r.until(dialog)
    room.time.sleep(0.6)
    r.screen('dialog')
    r.key('Down')               # the only picture in the folder
    r.key('Return')
    r.say(r.until(lambda: not dialog()) and r.until(lambda: quick() != first[0]) and r.chosen() == {'sign_quick': signs.own('quick')[0]} and r.shows('Own picture'),
          'a picture of the user, chosen in the window for it')
    r.picture('signs-own')
    size = Image.open(signs.file_of('quick', signs.own('quick')[0])).size
    r.say(abs(size[0] - size[1]) < 3 and size[0] > 60, 'without its empty edge: %dx%d' % size)
    r.say(pixel('quick') == buttons().getpixel((16, 10)) and max(pixel('quick')) - min(pixel('quick')) < 30, 'a shape has the colour of the bar: %s' % (pixel('quick'),))
    desktop.save(sign_tint=False)
    r.say(r.until(lambda: pixel('quick')[0] > 200 and pixel('quick')[1] < 60), 'or its own: %s' % (pixel('quick'),))
    photo = paint('photo.png', 'RGB', (0, 200, 0), ((0, 0, 60, 60), (0, 0, 255)))
    desktop.save(sign_tint=True)
    use('notif', photo)
    r.say(r.until(lambda: pixel('notif')[1] > 150 and pixel('notif')[0] < 60), 'a picture without a shape always has its own: %s' % (pixel('notif'),))
    r.until(lambda: pixel('quick') == buttons().getpixel((16, 10)))
    before = quick()
    use('quick', paint('other.png', 'RGBA', (0, 0, 0, 0), ((0, 90, 300, 110), (255, 255, 255, 255))))
    r.say(r.until(lambda: quick() != before) and (use('quick', shape), True)[1] and r.until(lambda: quick() == before), 'another picture in its place is seen at once')
    with open(FILES + '/broken.png', 'wb') as f:
        f.write(b'\x89PNG nothing')
    now = quick()
    empty = paint('empty.png', 'RGBA', (0, 0, 0, 0))
    said = [use('quick', path) for path in (FILES + '/broken.png', empty, FILES + '/none.png')]
    r.say(all(s.returncode and s.stderr for s in said) and quick() == now, 'none of a damaged, empty or missing file: %s' % [s.stderr.strip()[:50] for s in said])
    os.remove(signs.file_of('quick', desktop.load()['sign_quick']))
    desktop.save(sign_tint=False)
    r.say(r.until(lambda: quick() == first[0]), 'when the picture is gone the usual symbol is back')
    desktop.save(sign_quick='power', sign_notif='bell', sign_tint=True)

    # several pictures, and taking them away again on the page
    for path in signs.own('quick') + signs.own('notif'):
        for slot in signs.USUAL:
            signs.remove(slot, path)
    r.say(not os.listdir(signs.FOLDER) and os.path.exists(shape), 'removed: only the copies are gone')
    reds = [paint('red%d.png' % i, 'RGBA', (0, 0, 0, 0), ((100, 50, 140 + 60 * i, 150), (255, 0, 0, 255))) for i in range(3)]
    for path in reds + reds[:1]:
        use('quick', path)
    mine = signs.own('quick')
    r.say(len(mine) == 3 and r.chosen()['sign_quick'] == mine[0] and 'own' not in ''.join(signs.names('notif')), 'three pictures, the same one twice is one: %s' % mine)
    r.press('row', 'Form of the date')          # the page is made anew
    r.press('row', 'Form of the date')
    r.picture('signs-three')
    r.beside('Quick settings', 938, 17)
    r.say(not dialog(), 'no fourth one')
    drawn = quick()
    r.beside('Quick settings', 899, 4)                             # the cross of the last one
    r.say(r.until(lambda: signs.own('quick') == mine[:2]) and r.chosen()['sign_quick'] == mine[0] and quick() == drawn, 'the cross removes one that is not used')
    r.beside('Quick settings', 853, 4)
    r.say(r.until(lambda: signs.own('quick') == mine[1:2]) and r.until(lambda: quick() == first[0]) and r.chosen() == {},
          'and the one in use: the usual symbol is back')
    r.beside('Quick settings', 899, 4)
    r.say(r.until(lambda: signs.own('quick') == []) and r.chosen() == {}, 'and the last one')
    r.picture('signs-none')
    os.makedirs(signs.FOLDER, exist_ok=True)
    os.rename(use('notif', shape) and signs.file_of('notif', signs.own('notif')[0]), signs.FOLDER + '/notif.png')
    desktop.save(sign_notif='own')
    r.say(signs.names('notif')[-1] == 'own' and r.until(lambda: notif() != first[1]), 'one from the first version is known too')
    signs.remove('notif', 'own')
    desktop.save(sign_notif='bell')

    r.do('dunstctl', 'set-pause-level', '60')
    bell = r.until(lambda: notif() != first[1], 2) and notif()
    desktop.save(sign_notif='letter')
    r.say(bell and r.until(lambda: notif() not in (bell, first[1]), 2), 'crossed out while do not disturb is on')
    r.do('dunstctl', 'set-pause-level', '0')
    desktop.save(sign_notif='bell')
    r.say(r.until(lambda: notif() == first[1]), 'and not after it')
    r.say(not any(desktop.valid('sign_neon', wrong) for wrong in ('quick', ['quiet'], [['quick']], True)), 'nor is it a light')
    r.say(not any(desktop.valid('sign_colours', wrong) for wrong in ([], {'quick': 'red'}, {'quiet': '#ffffff'}, {'notif': None})), 'nonsense is no colour')

    # ---- the sign for do not disturb, which dwm draws
    sign = lambda: r.screen('sign').crop((1500, 1172, 1920, 1200))
    look = lambda: sign().tobytes()
    blue = lambda: sum(b > 150 and red < 130 for red, _, b in sign().crop((200, 0, 330, 28)).getdata())
    r.do('xsetroot', '-name', 'TIME 12:00:00')
    room.time.sleep(0.3)
    without = look()
    r.do('xsetroot', '-name', 'DND|TIME 12:00:00')
    r.say(r.until(lambda: look() != without) and not os.path.exists(desktop.QUIET), 'the usual sign for do not disturb needs no file')
    usual, seen = look(), {look()}
    for place in (753, 799, 845, 891):
        r.beside('Do not disturb', place, 17)
        r.until(lambda: look() not in seen, 2)
        seen.add(look())
    r.say(len(seen) == len(signs.names('quiet')) == 5 and r.chosen() == {'sign_quiet': 'sleep'} and r.shows('Zz'), 'five signs, each at once')
    r.picture('signs-quiet')
    desktop.save(bar_symbols=24)
    r.say(r.until(lambda: Image.open(desktop.QUIET).size == (24, 24)) and r.until(lambda: look() not in seen), 'it grows with the other symbols')
    desktop.save(bar_symbols=16)
    use('quiet', shape)
    mine = signs.own('quiet')
    r.say(r.until(lambda: blue() > 80) and r.chosen() == {'sign_quiet': mine[0]}, 'a shape of the user has the colour of the bar: %d pixels' % blue())
    desktop.save(sign_tint=False)
    red = lambda: sum(a > 200 and b < 60 for a, _, b in sign().getdata())
    r.say(r.until(lambda: red() > 80), 'or its own: %d pixels' % red())
    with open(desktop.QUIET, 'wb') as f:
        f.write(b'\x89PNG nothing')
    r.do('xprop', '-root', '-f', '_APPEARANCE_CHANGED', '32c', '-set', '_APPEARANCE_CHANGED', '1')
    r.say(r.until(lambda: look() == usual), 'a damaged file: the usual one')
    desktop.save(sign_tint=True)
    r.say(r.until(lambda: look() != usual), 'and the picture again after the next change')
    r.press('row', 'Form of the date')          # the page is made anew
    r.press('row', 'Form of the date')
    r.beside('Do not disturb', 899, 4)          # the cross
    r.say(r.until(lambda: look() == usual) and r.chosen() == {} and not os.listdir(signs.FOLDER), 'the cross brings the usual one back, nothing is left')
    with open(r.config + '/desktop.json', 'w') as f:
        f.write('{"sign_quick": "nonsense", "sign_notif": 7, "sign_quiet": "../x"}')
    room.time.sleep(0.4)
    r.say((quick(), notif()) == first and tray.poll() is None, 'nonsense in the file does no harm')
    tray.terminate()
finally:
    r.close()
