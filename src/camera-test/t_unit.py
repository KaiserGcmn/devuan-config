"""Corners, pages, PDF, Wi-Fi codes and QR codes in files, without a window."""
import io
import os
import subprocess
import sys
import tempfile
import time

from papers import far, photo, sheet
from desk import held, qr
from camera_app import document
from camera_app.codes import read_file, wifi_of
from gi.repository import GLib
from PIL import Image, ImageChops, ImageStat


def check(what, good, more=''):
    print('ok ' if good else 'BAD', 'unit -', what, '' if good else more, flush=True)


D = tempfile.mkdtemp(prefix='camera-test-')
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
