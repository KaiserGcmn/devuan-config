"""Corners, pages, PDF, Wi-Fi codes and QR codes in files, without a window."""
import io
import os
import struct
import subprocess
import sys
import tempfile
import time

from papers import far, photo, sheet
from desk import held, qr
from camera_app import clean, controls, document, modes
from camera_app.codes import link_of, read_file, wifi_of
from gi.repository import GLib
from PIL import Image, ImageChops, ImageStat


def check(what, good, more=''):
    print('ok ' if good else 'BAD', 'unit -', what, '' if good else more, flush=True)


D = tempfile.mkdtemp(prefix='camera-test-')


def camera(offers):
    """A driver that answers as the kernel does; offers: {format: {(width, height): [(numerator, denominator)]}}."""
    def ask(number, data):
        index, code = struct.unpack_from('=I4s', data)
        if number == modes.FORMATS:
            assert code == struct.pack('=I', 1) and len(data) == 64
            answer = 44, [struct.pack('=4s', c) for c in offers]
        elif number == modes.SIZES:
            assert len(data) == 44
            answer = 8, [struct.pack('=III', 1, *size) for size in offers[code]]
        else:
            assert len(data) == 52
            answer = 16, [struct.pack('=III', 1, *rate) for rate in offers[code][struct.unpack_from('=II', data, 8)]]
        if index >= len(answer[1]):
            raise OSError(22, 'no more')
        data[answer[0]:answer[0] + len(answer[1][index])] = answer[1][index]
    return ask


FAST, SLOW = [(1, 30), (1, 15)], [(1, 5)]
for name, offers, wanted in (
        ('full HD as JPEG', {b'MJPG': {(640, 480): FAST, (1920, 1080): FAST}, b'YUYV': {(1920, 1080): SLOW}}, ('image/jpeg', 1920, 1080, (30, 1))),
        ('only 720p', {b'YUYV': {(1280, 720): [(1, 10)], (640, 480): FAST}, b'MJPG': {(1280, 720): FAST, (640, 480): FAST}}, ('image/jpeg', 1280, 720, (30, 1))),
        ('an old one without JPEG', {b'YUYV': {(1280, 720): [(1, 10)], (640, 480): FAST}}, ('video/x-raw,format=YUY2', 640, 480, (30, 1))),
        ('only 60 a second', {b'MJPG': {(1920, 1080): [(1, 60)], (1280, 720): [(1, 60)]}}, ('image/jpeg', 1920, 1080, (60, 1))),
        ('4K too', {b'MJPG': {(3840, 2160): FAST, (1920, 1080): [(1, 25)]}}, ('image/jpeg', 1920, 1080, (25, 1))),
        ('only 4K', {b'H264': {(3840, 2160): FAST}, b'NV12': {(3840, 2160): FAST}}, ('video/x-raw,format=NV12', 3840, 2160, (30, 1))),
        ('nothing that is known', {b'H264': {(1920, 1080): FAST}}, None)):
    got = modes.best(modes.offered(camera(offers)))
    check('a camera with %s: %s' % (name, got), got == wanted)
check('a camera that is not there', modes.source('/nonexistent', 'usual %s') == 'usual /nonexistent')
page, HD, PHONE = sheet(), (1920, 1080), (3000, 4000)
cases = {'held straight': (page, [(640, 60), (1330, 70), (1320, 1030), (650, 1020)], HD, {}),
         'tilted back': (page, [(720, 90), (1240, 85), (1400, 1020), (560, 1030)], HD, {}),
         'turned': (page, [(820, 40), (1430, 250), (1080, 1040), (480, 800)], HD, {}),
         'across': (sheet(wide=True), [(330, 130), (1570, 150), (1600, 1000), (300, 980)], HD, {}),
         'strong shadow': (page, [(640, 60), (1330, 70), (1320, 1030), (650, 1020)], HD, {'shade': 0.6, 'seed': 3}),
         'light table': (page, [(640, 60), (1330, 70), (1320, 1030), (650, 1020)], HD, {'table': (165, 158, 150), 'shade': 0.15}),
         'phone': (page, [(420, 380), (2500, 460), (2680, 3550), (300, 3420)], PHONE, {'seed': 2})}
for name, (paper, corners, size, how) in cases.items():
    view = photo(paper, corners, size, **how)
    start = time.monotonic()
    found = document.find_corners(view)
    took, limit = time.monotonic() - start, size[0] * 0.008
    off = found and far(found, corners, size)
    check('%s: corners %s px off, %.0f ms' % (name, off and round(off), took * 1000), bool(found) and off < limit)
    if found and name in ('tilted back', 'phone'):
        start = time.monotonic()
        flat = Image.open(io.BytesIO(document.flatten(view, found)))
        took = time.monotonic() - start
        want = paper.resize(flat.size).convert('L').resize((40, 56), Image.BOX)
        # Words and lines in the same places, whatever the light was.
        off = ImageStat.Stat(ImageChops.difference(flat.convert('L').resize((40, 56), Image.BOX), want)).mean[0]
        edge = ImageStat.Stat(flat.convert('L').crop((60, 60, 160, 2200))).mean[0]
        rim = max(ImageStat.Stat(ImageChops.invert(flat.convert('L').crop(box))).mean[0] for box in ((0, 200, 4, 2100), (1650, 200, 1654, 2100), (200, 0, 1400, 4), (200, 2335, 1400, 2339)))
        check('%s: nothing of the table at the edge (%.0f)' % (name, rim), rim < 12)
        check('%s: flat, %s, differs by %.0f, margin %.0f, %.0f ms' % (name, flat.size, off, edge, took * 1000),
              flat.size == (1654, 2339) and off < 18 and edge > 245)
for name, view in {'no page': Image.effect_noise(HD, 50).convert('RGB'), 'one grey': Image.new('RGB', HD, (51, 51, 51)), 'all white': Image.new('RGB', HD, (250, 250, 250))}.items():
    found = document.find_corners(view)
    check('%s: nothing found' % name, found is None, found)
one, two = document.flatten(photo(page, cases['turned'][1]), [(x / 1920, y / 1080) for x, y in cases['turned'][1]]), document.flatten(sheet(wide=True), [(0, 0), (1, 0), (1, 1), (0, 1)], False)
document.write_pdf([one, two], D + '/x.pdf')
info = subprocess.run(['pdfinfo', '-f', '1', '-l', '2', D + '/x.pdf'], capture_output=True, text=True)
lines = [line.split(':')[1].split('pts')[0].split() for line in info.stdout.splitlines() if 'size:' in line and 'pts' in line]
check('PDF: 2 pages in A4, %d KB' % (os.path.getsize(D + '/x.pdf') // 1024), [[round(float(v) / 10) for v in s if v != 'x'] for s in lines] == [[60, 84], [84, 60]], info)
check('PDF: no rest left', os.listdir(D) == ['x.pdf'])
try:
    document.write_pdf([one], '/nonexistent/x.pdf')
    check('PDF: error for a folder that is missing', False)
except OSError:
    check('PDF: error for a folder that is missing', True)

for text, want in {'WIFI:T:WPA;S:Okul Ağı;P:gizli123;;': ('Okul Ağı', 'gizli123'), 'WIFI:S:a\\;b\\:c\\\\d;T:WPA2;P:p\\"q\\,;H:true;;': ('a;b:c\\d', 'p"q,'),
                   'wifi:T:nopass;S:Open;;': ('Open', ''), 'WIFI:P:S\\;T;S:x;T:SAE;': ('x', 'S;T'), 'WIFI:S:x;P:12345678': ('x', '12345678'),
                   'WIFI:T:WEP;S:old;P:abcde;;': None, 'WIFI:T:WPA2-EAP;S:uni;I:me;P:x;;': None, 'WIFI:T:WPA;P:x;;': None, 'https://x.org': None}.items():
    got = wifi_of(text)
    check('Wi-Fi code ' + text, (got and (got['name'], got['password'])) == want, got)

from camera_app.share import squares, wifi_text
wrong = []
for length in (1, 20, 60, 150, 400, 900):
    text = ('çok uzun bir yazı; ' * 60)[:length]
    rows = squares(text)
    image = Image.new('L', (len(rows),) * 2)
    image.putdata([0 if black else 255 for row in rows for black in row])
    image.resize((len(rows) * 5,) * 2, Image.NEAREST).save(D + '/own.png')
    if read_file(D + '/own.png') != [text]:
        wrong.append(length)
check('own QR codes can be read, 1 to 900 letters', not wrong, wrong)
for name, kind, password in (('Ev', 'WPA', 'düz;yazı:1\\2,"3'), ('a;b\\', 'SAE', '12345678'), ('Open', None, None)):
    got = wifi_of(wifi_text(name, kind, password))
    check('own Wi-Fi code of ' + name, got == {'name': name, 'password': password or ''}, got)

A, B, C = 'https://www.devuan.org/os/install', 'WIFI:T:WPA;S:Okul Ağı;P:gizli;;', 'düz yazı'
clear = Image.new('RGBA', (qr(A, 8).width,) * 2, (0, 0, 0, 0))
clear.paste((0, 0, 0, 255), (0, 0), qr(A, 8).point(lambda v: 255 - v))
desk = Image.effect_noise((4000, 3000), 60).convert('RGB')
desk.paste(held(qr(A, 16)).crop((560, 140, 1360, 940)).rotate(17, expand=True, fillcolor=(128,) * 3), (2000, 1200))
three = Image.new('L', (1920, 1080), 235)
for i, text in enumerate((A, B, C)):
    three.paste(qr(text, 6), (200 + i * 600, 300))
exif = Image.Exif()
exif[0x0112] = 6
for name, image, want, how in (('plain.png', qr(A, 10), [A], {}), ('one-pixel-squares.png', qr(A), [A], {}), ('small.jpg', qr(B, 8), [B], {'quality': 60}),
                               ('light-on-dark.png', qr(A, 9).point(lambda v: 255 - v), [A], {}), ('clear.png', clear, [A], {}), ('clear.webp', clear, [A], {'lossless': True}),
                               ('phone.jpg', desk, [A], {'quality': 80}), ('three.png', three, [A, B, C], {}), ('turned.jpg', qr(B, 8), [B], {'exif': exif.tobytes()}),
                               ('şekil ğ.WEBP', qr(C, 7), [C], {'format': 'WEBP'}), ('none.png', Image.effect_noise((900, 600), 50), [], {})):
    image.save(D + '/' + name, **how)
    got = read_file(D + '/' + name)
    check('QR file ' + name, sorted(got) == sorted(want), got)
with open(D + '/text.png', 'w') as f:
    f.write('hello')
open(D + '/empty.webp', 'w').close()
for name in ('text.png', 'empty.webp', 'missing.jpg'):
    try:
        check('QR file ' + name, False, read_file(D + '/' + name))
    except GLib.Error:
        check('QR file %s: an error' % name, True)
subprocess.run(['rm', '-r', D])

# a clean photo out of several pictures
from papers import noisy, plain
FULL = 0, 0, 1920, 1080
grain = lambda jpeg, truth, box=(0, 0, 1920, 650): ImageStat.Stat(ImageChops.subtract(
    Image.open(io.BytesIO(jpeg)).convert('L').crop(box), truth.convert('L').crop(box), 1, 128)).stddev[0]
mean = lambda jpeg: ImageStat.Stat(Image.open(io.BytesIO(jpeg)).convert('RGB')).mean
truth, still = plain(), [noisy(i) for i in range(8)]
start = time.monotonic()
merged = clean.merge(still, FULL)
took = time.monotonic() - start
check('clean photo: less than half the grain', grain(merged, truth) < 0.5 * grain(still[0], truth), (grain(still[0], truth), grain(merged, truth)))
check('clean photo: the same colours', max(abs(a - b) for a, b in zip(mean(still[0]), mean(merged))) < 1, (mean(still[0]), mean(merged)))
check('clean photo: quick', took < 6, took)
check('clean photo: the zoom', Image.open(io.BytesIO(clean.merge(still, (480, 270, 960, 540)))).size == (960, 540))
flying = [noisy(i, ball=300 + 60 * i) for i in range(8)]
best = max(range(3), key=lambda i: clean.sharpness(clean.planes(flying[i], FULL)))
off = lambda jpeg: ImageChops.difference(Image.open(io.BytesIO(jpeg)).convert('RGB'), plain(ball=300 + 60 * best)).convert('L').filter(
    clean.ImageFilter.BoxBlur(3)).crop((250, 150, 1100, 470)).getextrema()[1]
check('clean photo: no shadow of what moved', off(clean.merge(flying, FULL)) < off(flying[best]) + 6, (off(clean.merge(flying, FULL)), off(flying[best])))
dark = [noisy(i, light=0.25) for i in range(16)]
check('more pictures in the dark', (clean.many(still[0]), clean.many(dark[0])) == (8, 16))
lit, asis = clean.merge(dark, FULL), clean.merge(dark, FULL, False)
check('dark: brighter', 1.5 * mean(dark[0])[1] < mean(lit)[1] <= 2.1 * mean(dark[0])[1], (mean(dark[0]), mean(lit)))
check('dark: not if the user chose it', abs(mean(asis)[1] - mean(dark[0])[1]) < 1.5, (mean(dark[0]), mean(asis)))
check('bright: stays as it is', clean.lift(Image.new('L', (100, 100), 120).histogram()) == 1)

# what is written into the camera
c = controls.Controls.__new__(controls.Controls)
c.ranges = {'brightness': (-64, 64, 0), 'time': (10, 2500, 156), 'gain': (0, 100, 0), 'warmth': (2800, 6500, 4600)}
c.alone = {'exposure': 3, 'white': 1}
B, G, AE, T, AW, W = 0x980900, 0x980913, 0x9A0901, 0x9A0902, 0x98090C, 0x98091A
check('camera: everything by itself', c.values({}, 50) == [(B, 0), (G, 0), (AE, 3), (AW, 1)], c.values({}, 50))
hand = c.values({'time': 333, 'gain': 60, 'warmth': 9999}, 50)
check('camera: by hand, first the switch', hand == [(B, 0), (AE, 1), (T, 300), (G, 60), (AW, 0), (W, 6500)], hand)
check('camera: no stripes of lamps', [controls.steady(t, m) for t, m in ((333, 50), (333, 60), (149, 50), (40, 50), (100, 50))] == [300, 333, 100, 40, 100])
# The button with the link names the host where a browser really goes.
for text, host in (('https://www.neu.edu.tr/a?b=c#d', 'www.neu.edu.tr'), ('https://good.example@evil.example/', 'evil.example'),
                   ('https://evil.example\\@good.example/', 'evil.example'), ('https://good.example\t.evil.example/', 'good.example.evil.example'),
                   ('https://\u0430pple.com/', 'xn--pple-43d.com'), ('http://192.168.1.1:8080/', '192.168.1.1'), ('javascript:alert(1)', None),
                   ('http://a b.example/', None), ('d\u00fcz metin', None), ('http://[', None)):
    link, found = link_of(text)
    check('link %r: %s' % (text, host), found == host and (link is None or '\\' not in link and '\t' not in link), (link, found))
