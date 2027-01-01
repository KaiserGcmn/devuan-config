"""Zoom with the wheel, keys and dragging: preview, photo, video, QR code, page."""
import random

from desk import *

desk = Desk(238)
# A picture that tells where a pixel comes from: red grows to the right, green downwards.
where = Image.merge('RGB', (Image.linear_gradient('L').rotate(90).resize((1920, 1080)), Image.linear_gradient('L').resize((1920, 1080)),
                            Image.new('L', (1920, 1080), 90)))
where.save(desk.home + '/where.png')
far = held(qr('https://www.devuan.org/os/far-away?' + 'x' * 60, 2))
far.save(desk.home + '/far.png')
at = lambda image, x, y: image.getpixel((x, y))[:2]
apart = lambda a, b: max(abs(p - q) for p, q in zip(a, b))
try:
    p = desk.camera(PICTURE=desk.home + '/where.png')
    left, right = (at(desk.screen('a'), x, 500)[0] for x in (200, 1700))
    desk.check('not mirrored unless it is asked for', left < right - 40, (left, right))
    whole = desk.screen('whole')
    desk.check('no sign without zoom', '×' not in desk.texts())
    desk.wheel(500, 300, 5)
    now, near = desk.see(), desk.screen('near')
    desk.check('5 clicks: 2 times', now['zoom'][2] == 960 and '2.0×' in now['texts'], (now['zoom'], now['texts']))
    desk.check('the graphics chip cuts, the preview keeps its size', now['fast'] and now['preview'] == ([1920, 1080] if now['direct'] else [1280, 720]), now)
    desk.check('what is under the pointer stays', apart(at(whole, 500, 300), at(near, 500, 300)) < 4, (at(whole, 500, 300), at(near, 500, 300)))
    desk.check('the rest is larger', at(near, 1700, 300)[0] < at(whole, 1700, 300)[0] - 40)
    desk.key('space')
    time.sleep(0.6)
    photo = Image.open(desk.files('.jpg')[0]).convert('RGB')
    top = (desk.see()['zoom'], photo.size)
    off = [apart(at(near, x, y + 7), at(photo, x // 2, y // 2)) for x in (60, 900, 1850) for y in (200, 500, 1000)]
    desk.check('the photo is the part that shows', photo.size == (960, 540) and max(off) < 6, (top, off))
    desk.drag(900, 500, 1300, 700)
    end = time.monotonic() + 3
    while apart(at(near, 900, 500), at(moved := desk.screen('moved'), 1300, 700)) >= 4 and time.monotonic() < end:
        time.sleep(0.05)            # it shows with the next picture
    desk.check('dragging moves the picture with the pointer', apart(at(near, 900, 500), at(moved, 1300, 700)) < 4, (at(near, 900, 500), at(moved, 1300, 700), desk.see()['zoom']))
    desk.drag(300, 300, 1800, 1000)
    desk.drag(300, 300, 1800, 1000)
    desk.check('not beyond the edge', desk.see()['zoom'][:2] == [0, 0], desk.see()['zoom'])
    desk.key('m')
    before = desk.screen('mirror')
    desk.wheel(1500, 700, 2)
    desk.check('mirrored: under the pointer it stays too', apart(at(before, 1500, 700), at(desk.screen('mirror2'), 1500, 700)) < 4)
    before = desk.screen('mirror3')
    desk.drag(900, 500, 1100, 440)
    desk.check('mirrored: dragging too', apart(at(before, 900, 500), at(desk.screen('mirror4'), 1100, 440)) < 4)
    desk.wheel(900, 500, 30)
    desk.check('at most 4 times', desk.see()['zoom'][2:] == [480, 270] and '4.0×' in desk.see()['texts'])
    desk.key('0')
    desk.check('0: the whole picture', desk.see()['zoom'] == [0, 0, 1920, 1080] and '×' not in desk.texts())
    desk.key('plus', 'plus', 'minus')
    desk.check('keys', desk.see()['zoom'][2] == 1664, desk.see()['zoom'])
    desk.press('1.1×')
    desk.check('a click on the sign: the whole picture', desk.see()['zoom'][2] == 1920)
    whole = desk.screen('unpinched')
    desk.pinch(500, 300, 1.2, 1.6, 2)
    now, near = desk.see(), desk.screen('pinched')
    desk.check('fingers apart: 2 times', now['zoom'][2] == 960 and '2.0×' in now['texts'], (now['zoom'], now['texts']))
    desk.check('fingers apart: what is under the pointer stays', apart(at(whole, 500, 300), at(near, 500, 300)) < 4, (at(whole, 500, 300), at(near, 500, 300)))
    desk.pinch(500, 300, 1.1, 1.5)
    desk.check('again apart: it goes on from there', desk.see()['zoom'][2] == 640, desk.see()['zoom'])
    desk.pinch(900, 500, 3, 9)
    desk.check('fingers apart: at most 4 times', desk.see()['zoom'][2] == 480, desk.see()['zoom'])
    desk.pinch(900, 500, 0.8, 0.5)
    desk.check('fingers together: half of that', desk.see()['zoom'][2] == 960, desk.see()['zoom'])
    desk.pinch(900, 500, 0.5, 0.1)
    desk.check('fingers together: the whole picture', desk.see()['zoom'] == [0, 0, 1920, 1080] and '×' not in desk.texts(), desk.see()['zoom'])
    desk.key('g')
    desk.pinch(900, 500, 1.5, 2)
    desk.check('fingers apart in the gallery do nothing', desk.see()['zoom'][2] == 1920, desk.see()['zoom'])
    desk.key('Escape')
    desk.wheel(900, 1130, 3)
    desk.wheel(300, 1140, 3)
    desk.check('the wheel over the bar does nothing', desk.see()['zoom'][2] == 1920)

    desk.key('m', 'v', 'space')
    time.sleep(1)
    random.seed(4)
    for _ in range(25):
        desk.do('xdotool', 'mousemove', str(random.randint(50, 1850)), str(random.randint(50, 1000)), 'click', '--repeat', '3', '--delay', '8', random.choice('445'))
    desk.key('0')
    desk.wheel(1900, 1080, 9)
    box = desk.see()['zoom']
    time.sleep(0.5)
    desk.key('space')
    time.sleep(1.5)
    video = desk.files('.mp4')[0]
    size, count = probe(video, '-select_streams', 'v', '-show_entries', 'stream=width,height'), probe(video, '-count_frames', '-select_streams', 'v', '-show_entries', 'stream=nb_read_frames,duration').split(',')
    desk.check('the video keeps its size and speed', size == '1920,1080' and 28 < int(count[1]) / float(count[0]) < 32, (size, count))
    subprocess.run(['ffmpeg', '-v', 'error', '-sseof', '-0.3', '-i', video, '-frames:v', '1', desk.home + '/last.png'])
    last = Image.open(desk.home + '/last.png').convert('RGB')
    want = [at(where, box[0] + x * box[2] // 1920, box[1] + y * box[3] // 1080) for x, y in ((100, 100), (960, 540), (1800, 1000))]
    off = [apart(w, at(last, *q)) for w, q in zip(want, ((100, 100), (960, 540), (1800, 1000)))]
    desk.check('zoom works in a running video', max(off) < 8, (off, box))
    desk.key('d', 'space')
    desk.check('a page is the part that shows', desk.wait(lambda q: q['page'] == 'editor' and 'picture' in q, 4))
    desk.end(p)

    p = desk.camera(PICTURE=desk.home + '/far.png')
    desk.key('q')
    time.sleep(1.5)
    desk.check('a far QR code cannot be read', 'far-away' not in desk.texts())
    desk.wheel(960, 547, 7)
    desk.check('with zoom it can', desk.wait(lambda q: 'far-away' in ' '.join(q['texts']), 4), desk.texts())
    desk.screen('qr')
    desk.end(p)
finally:
    desk.close()
