"""A click into the picture sets the light for that spot: the window, its sign, and what ends it. A made room with a window."""
from desk import *

desk = Desk(243)
FACE, WINDOW = (480, 850), (1440, 250)
bright = lambda name, spot: sum(desk.screen(name).convert('L').getpixel((spot[0] + d, spot[1] + e)) for d in (-9, 0, 9) for e in (-9, 9)) / 6
right = lambda q: q.get('spot') and q['spot'][2]
says = lambda: open(desk.home + '/controls').read().splitlines()
auto = lambda: [980913 and v for n, v in json.loads(says()[-1])[2] if n == 0x9A0901] == [3]
SIGN = 'Light: spot'
try:
    p = desk.camera(PICTURE='room', COUNT='1')
    time.sleep(1.2)
    face, window = bright('before', FACE), bright('before', WINDOW)
    desk.check('by itself: a dark room and a white window', face < 100 and window > 250, (face, window))
    desk.check('no sign before a click', desk.spot(SIGN) is None and not desk.see()['spot'])
    start = time.monotonic()
    desk.do('xdotool', 'mousemove', *map(str, FACE), 'click', '1')
    shown = desk.wait(lambda q: q['sign'], 2)
    desk.check('a square shows where it is measured', shown)
    desk.check('a click on the dark part: right', desk.wait(right, 4), desk.see()['spot'])
    took = time.monotonic() - start
    time.sleep(0.2)
    now = bright('face', FACE)
    desk.check('it is brighter on the screen, and quickly', now > face + 20 and 108 < now < 155 and took < 1.6, (face, now, took))
    desk.check('the sign of it', desk.spot(SIGN) is not None)
    desk.check('the square goes away', desk.wait(lambda q: not q['sign'], 3))
    last = desk.see()['counted']['shown'][-1][0]
    desk.click(*WINDOW)
    desk.check('a click on the window: right', desk.wait(lambda q: right(q) and 'time' in q['spot'][1], 4), desk.see()['spot'])
    time.sleep(0.3)
    now = bright('window', WINDOW)
    desk.check('the window is not white any more', 108 < now < 165, now)
    shown = [v for t, v in desk.see()['counted']['shown'] if t > last]
    jumps = [(a, b) for a, b in zip(shown, shown[1:]) if abs(a - b) > 25]
    desk.check('one change, and no flash on the way', len(jumps) == 1, jumps)
    desk.click(*FACE)
    desk.wait(right, 4)
    desk.click(*WINDOW)
    desk.wait(lambda q: right(q) and 'time' in q['spot'][1], 4)
    counted = desk.see()['counted']
    desk.check('a picture that is broken off is not shown', counted['broken'] > 0 and not counted['shown broken'], counted)
    desk.key('space')
    desk.wait(lambda q: not q['busy'])
    photo = Image.open(desk.files('.jpg')[-1]).convert('L')
    desk.check('the photo is as the preview, and not made brighter', abs(photo.getpixel((WINDOW[0], WINDOW[1])) - now) < 12, (photo.getpixel(WINDOW), now))
    desk.click(*FACE)
    desk.wait(right, 4)
    desk.do('xdotool', 'mousemove', *map(str, WINDOW), 'click', '1', 'key', 'space')
    time.sleep(0.4)
    desk.wait(lambda q: not q['busy'])
    photo = Image.open(desk.files('.jpg')[-1]).convert('L')
    desk.check('a photo right after the click waits for the light', len(desk.files('.jpg')) == 2 and 108 < photo.getpixel(WINDOW) < 165, (len(desk.files('.jpg')), photo.getpixel(WINDOW)))
    # By hand from there
    desk.key('p')
    desk.screen('card')
    values = desk.see()['spot'][1]
    lines = len(says())
    card = desk.spot('Back to normal')
    desk.click(card[0], card[1] - 32)
    desk.check('a click on the card is none into the picture', desk.see()['spot'][0][0] > 0.5 and len(says()) == lines, desk.see()['spot'])
    hand, slider = desk.spot('By hand'), desk.spot('slider 5')      # the lower one; the other is between it and the sliders
    desk.click(hand[0], slider[1] + 34)
    picture = json.loads(says()[-1])[0]
    desk.check('by hand it goes on from there', (picture.get('time'), picture.get('gain')) == (values['time'], values['gain']) and not desk.see()['spot'], (picture, values))
    desk.key('p')
    desk.click(*FACE)
    desk.check('by hand, then a click: the spot decides', desk.wait(right, 4) and not any(k in json.loads(says()[-1])[0] for k in ('time',)), says()[-1])
    desk.key('l')
    desk.check('L: the camera decides again', not desk.see()['spot'] and desk.spot(SIGN) is None and auto() and 'lift' not in json.loads(says()[-1])[0], says()[-1])
    desk.click(*FACE)
    desk.wait(right)
    desk.press(SIGN)
    desk.check('a click on the sign too', not desk.see()['spot'] and auto())
    # Zoom, mirror, rest
    desk.wheel(960, 540, 5)
    desk.drag(900, 500, 1100, 560)
    desk.check('dragging with zoom is no click', not desk.see()['spot'])
    zoom = desk.see()['zoom']
    desk.click(960, 540)
    box = desk.see()['spot'][0]
    desk.check('with zoom the spot is smaller and in the right place', abs(box[2] - 0.07) < 0.002 and abs(box[0] + box[2] / 2 - (zoom[0] + zoom[2] / 2) / 1920) < 0.01, (box, zoom))
    desk.key('0', 'm')
    desk.click(*WINDOW)
    box = desk.see()['spot'][0]
    desk.screen('mirrored')
    desk.check('mirrored: the other side', abs(box[0] + box[2] / 2 - (1 - WINDOW[0] / 1920)) < 0.01, box)
    desk.key('alt+2')
    desk.check('hidden: the camera rests', desk.wait(lambda q: not q['on'], 5) and auto(), says()[-1])
    desk.key('alt+1')
    desk.check('seen again: the same spot', desk.wait(lambda q: q['on'] and right(q) and q['spot'][0] == box, 6), desk.see().get('spot'))
    desk.key('p')
    desk.press('Back to normal')
    desk.check('back to normal', not desk.see()['spot'] and auto())
    desk.key('p')
    # In a video
    desk.key('v', 'space')
    time.sleep(0.5)
    desk.click(*FACE)
    desk.check('in a video too', desk.wait(right, 4))
    desk.key('space')
    desk.end(p)
    desk.check('after the program the exposure is automatic again', auto() and 'lift' not in json.loads(says()[-1])[0], says()[-1])
finally:
    desk.close()
