"""Made photos of pages, with the true corners."""
import io
import math
import os
import random
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.environ.get('CAMERA_LIB') or os.path.expanduser('~/.local/lib'))     # CAMERA_LIB: a copy to try
sys.path.append(os.path.expanduser('~/.local/lib'))
from camera_app.document import coefficients
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'


def sheet(title='Page 1', wide=False):
    size = (1414, 1000) if wide else (1000, 1414)
    page = Image.new('RGB', size, (246, 244, 238))
    d, font = ImageDraw.Draw(page), ImageFont.truetype(FONT, 26)
    d.text((90, 70), title, (20, 20, 25), ImageFont.truetype(FONT, 60))
    for i, y in enumerate(range(190, size[1] - 90, 44)):
        d.text((90, y), 'Satır %d: düz yazı, ölçü ve şekil örnekleri çğıöşü' % i, (30, 30, 40), font)
    d.rectangle((size[0] - 290, 60, size[0] - 90, 160), fill=(190, 40, 40))
    return page


def photo(page, corners, size=(1920, 1080), table=(92, 70, 52), shade=0.35, noise=6, seed=1):
    """The page on a table, seen by a camera, with a shadow over it."""
    random.seed(seed)
    grain = Image.effect_noise(size, 40).filter(ImageFilter.GaussianBlur(2))
    view = ImageChops.multiply(Image.merge('RGB', [grain.point(lambda v, c=c: min(255, v * c // 110)) for c in table]), Image.new('RGB', size, (255,) * 3))
    d = ImageDraw.Draw(view)
    for _ in range(8):          # other things on the table
        x, y, r = random.randrange(size[0]), random.randrange(size[1]), random.randrange(20, 90)
        d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(random.randrange(20, 130) for _ in range(3)))
    source = [(0, 0), (page.width, 0), page.size, (0, page.height)]
    turn = coefficients(corners, source)
    view.paste(page.transform(size, Image.PERSPECTIVE, turn, Image.BICUBIC),
               mask=Image.new('L', page.size, 255).transform(size, Image.PERSPECTIVE, turn, Image.BICUBIC))
    light = Image.linear_gradient('L').rotate(35 + seed * 20, expand=True).crop((60, 60, 260, 260)).resize(size, Image.BILINEAR)
    view = ImageChops.multiply(view, Image.merge('RGB', [light.point(lambda v: int(255 * (1 - shade * v / 255)))] * 3))
    return Image.blend(view, Image.merge('RGB', [Image.effect_noise(size, 60) for _ in range(3)]), noise / 255).filter(ImageFilter.GaussianBlur(0.8))


def far(found, corners, size):
    return max(math.dist((x * size[0], y * size[1]), c) for (x, y), c in zip(found, corners))


def plain(light=1.0, ball=None):
    """What a camera without any grain would see."""
    im = Image.new('RGB', (1920, 1080))
    d = ImageDraw.Draw(im)
    for x in range(1920):
        d.line((x, 0, x, 1080), fill=tuple(round(light * v) for v in (40 + x * 170 // 1920, 60 + x * 120 // 1920, 200 - x * 140 // 1920)))
    for i in range(60):
        d.rectangle((100 + i * 28, 700, 112 + i * 28, 900), fill=tuple(round(light * v) for v in ((230, 230, 225), (25, 25, 30))[i % 2]))
    if ball is not None:
        d.ellipse((ball, 200, ball + 220, 420), fill=(200, 40, 40))
    return im


def noisy(i, **how):
    """Picture i of the camera, as a JPEG: the grain is different in each."""
    grain = ImageChops.offset(Image.effect_noise((1920, 1080), 6), i * 131, i * 77)
    out = io.BytesIO()
    ImageChops.add(plain(**how), Image.merge('RGB', [grain] * 3), 1, -128).save(out, 'JPEG', quality=90, subsampling='4:2:2')
    return out.getvalue()
