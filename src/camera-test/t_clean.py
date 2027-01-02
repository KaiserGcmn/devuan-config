"""Photos out of several pictures, and the settings by hand."""
from papers import noisy, plain
from desk import *
from PIL import ImageChops, ImageStat

desk = Desk(240)
written = lambda: json.loads(open(desk.home + '/controls').read().split('\n')[-2])
idle = lambda q: q.get('on') and not q['busy']
grain = lambda path, light=1.0: ImageStat.Stat(ImageChops.subtract(Image.open(path).convert('L').crop((0, 0, 1920, 650)),
                                               plain(light).convert('L').crop((0, 0, 1920, 650)), 1, 128)).stddev[0]
try:
    for i in range(8):
        for name, light in (('day', 1.0), ('night', 0.25)):
            with open('%s/%s%d.jpg' % (desk.home, name, i), 'wb') as f:
                f.write(noisy(i, light=light))
    one = grain(desk.home + '/day0.jpg')
    p = desk.camera(PICTURE=desk.home + '/day%d.jpg')
    desk.key('space')
    desk.check('a photo is there at once', desk.wait(lambda _q: len(desk.files('.jpg')) == 1, 1))
    when = os.stat(desk.files('.jpg')[0]).st_mtime_ns
    desk.check('it is done soon', desk.wait(idle, 8))
    photo = desk.files('.jpg')[0]
    desk.check('and then clean', grain(photo) < 0.55 * one, (one, grain(photo)))
    desk.check('with its own time', os.stat(photo).st_mtime_ns == when)
    desk.key('space')
    desk.wait(lambda q: len(desk.files('.jpg')) == 2, 3)
    os.remove(desk.files('.jpg')[-1])
    desk.wait(idle, 8)
    desk.check('deleted meanwhile: it does not come back', len(desk.files('.jpg')) == 1 and not
               [n for n in os.listdir(os.path.dirname(photo)) if n.endswith('.part')])

    desk.key('p')
    desk.press('Off')
    desk.key('p')
    time.sleep(1.1)
    desk.key('space')
    desk.wait(idle, 4)
    desk.check('off: as the camera made it', open(desk.files('.jpg')[-1], 'rb').read() in [open('%s/day%d.jpg' % (desk.home, i), 'rb').read() for i in range(8)])

    desk.key('p')
    desk.screen('settings')
    desk.press('On')
    before = sum(k.startswith('slider') for k in desk.see())
    desk.click(desk.spot('By hand')[0], desk.spot('slider 5')[1] + 34)      # under the sliders; the other one is for the white balance
    desk.check('exposure by hand', desk.wait(lambda q: written()[0] == {'time': 333, 'gain': 100}, 3) and [0x9A0901, 1] in written()[2] and
               [0x9A0902, 300] in written()[2], written())
    desk.check('its sliders come', desk.wait(lambda q: sum(k.startswith('slider') for k in q) == before + 2 and 'slider 7' in q, 2), desk.see())
    desk.screen('settings by hand')
    x, y, _, width = desk.spot('slider 6')
    desk.click(x - width // 4, y)
    time.sleep(0.5)
    desk.check('a shorter time', written()[0]['time'] < 100, written())
    time.sleep(0.6)
    kept = json.load(open(desk.home + '/.local/state/%s/camera-window.json' % ('quick-settings' if DESKTOP else 'camera-app')))
    desk.check('not remembered', kept['picture'] == {} and kept['clean'] is True, kept)
    desk.end(p)
    desk.check('closed: the camera does it by itself again', [0x9A0901, 3] in written()[2] and 'time' not in written()[0], written())

    p = desk.camera(PICTURE=desk.home + '/night%d.jpg')
    desk.check('starts with it by itself', [0x9A0901, 3] in written()[2])
    count = len(desk.files('.jpg'))
    desk.key('space')
    desk.wait(lambda q: len(desk.files('.jpg')) == count + 1 and q['busy'], 3)
    time.sleep(1.2)                 # 16 pictures; then they are put together
    desk.end(p)                     # closes the window
    night, first = ImageStat.Stat(Image.open(desk.files('.jpg')[-1]).convert('L')).mean[0], ImageStat.Stat(Image.open(desk.home + '/night0.jpg').convert('L')).mean[0]
    desk.check('dark: brighter, also if the window closes meanwhile', night > 1.5 * first, (first, night))
    half = desk.camera(PICTURE=desk.home + '/day%d.jpg')
    other = desk.start(['/usr/bin/xterm'], stderr=subprocess.DEVNULL)
    time.sleep(0.6)
    desk.key('p')
    desk.screen('half')
    desk.end(half)
finally:
    desk.close()
