"""One clean photo out of several pictures that were taken right after each other.

The grain is different in each picture, so it goes away in their mean: measured with this laptop's camera,
eight pictures have half the grain of one. What moved is taken from one picture alone, else it would leave
a shadow. If the camera had too little light, the photo is also made brighter; with so little grain it can."""
import io
import threading

from PIL import Image, ImageChops, ImageFilter, ImageMath, ImageStat

MANY, MANY_DARK = 8, 16         # pictures for one photo
DARK = 90                       # mean brightness; the camera aims at 140 and stays below this without light
LIFT = 2.0                      # so many times brighter at most
FULL = 16                       # weight of a picture where nothing moved
SAME, MOVED = 3, 8              # difference to the first picture: below it nothing moved, above it something did
WEIGHTS = [round(FULL * max(0, min(1, (MOVED - d) / (MOVED - SAME)))) for d in range(256)]
SMALL = 4                       # movement is looked for in a picture so many times smaller, where the grain is gone
FINE = 64                       # steps between two levels of brightness while it is calculated
ONE = threading.Lock()          # one photo after the other


def many(jpeg):
    """How many pictures to take, by the first one."""
    with Image.open(io.BytesIO(jpeg)) as image:
        image.draft('L', (240, 135))
        return MANY_DARK if ImageStat.Stat(image.convert('L')).mean[0] < DARK else MANY


def planes(jpeg, box):
    """Brightness and the two colours, as they are in the file."""
    with Image.open(io.BytesIO(jpeg)) as image:
        image.draft('YCbCr', image.size)
        left, top, width, height = box
        return image.convert('YCbCr').crop((left, top, left + width, top + height)).split()


def sharpness(picture):
    """By a quarter of the picture, its middle."""
    width, height = picture[0].size
    middle = picture[0].crop((width // 4, height // 4, width * 3 // 4, height * 3 // 4))
    return ImageStat.Stat(ImageChops.difference(middle, middle.filter(ImageFilter.BoxBlur(2)))).mean[0]


def weights(picture, small):
    """How much of it counts, for each pixel. small: the best picture, made smaller."""
    grey, blue, red = (ImageChops.difference(p.reduce(SMALL), s) for p, s in zip(picture, small))
    colour = ImageChops.lighter(blue, red)
    w = ImageChops.lighter(grey, ImageChops.add(colour, colour)).point(WEIGHTS)
    return w.filter(ImageFilter.MinFilter(3)).resize(picture[0].size, Image.Resampling.BILINEAR)    # a little around it too


def lift(histogram):
    """How many times brighter the darkest parts become."""
    total, k = sum(histogram), 1.0
    while k < LIFT and sum(n * curve(v, k) for v, n in enumerate(histogram)) < DARK * total:
        k += 0.05
    return k


def curve(value, k):
    """k times brighter in the dark, less in the light, and white stays white."""
    return value * k / (1 + (k - 1) * value / 255)


def merge(jpegs, box, brighter=True):
    """box: left, top, width and height of the part. Returns the photo as a JPEG."""
    with ONE:
        first = [planes(jpeg, box) for jpeg in jpegs[:3]]
        best = max(first, key=sharpness)
        small = [p.reduce(SMALL) for p in best]
        sums, weight = [ImageMath.lambda_eval(lambda a: a['p'] * FULL, p=p) for p in best], Image.new('I', best[0].size, FULL)
        for i, jpeg in enumerate(jpegs):
            picture = first[i] if i < len(first) else planes(jpeg, box)
            if picture is best:
                continue
            w = weights(picture, small)
            sums = [ImageMath.lambda_eval(lambda a: a['s'] + a['p'] * a['w'], s=s, p=p, w=w) for s, p in zip(sums, picture)]
            weight = ImageMath.lambda_eval(lambda a: a['t'] + a['w'], t=weight, w=w)
        sums = [ImageMath.lambda_eval(lambda a: a['s'] * FINE / a['t'], s=s, t=weight) for s in sums]
        k = lift(best[0].histogram()) if brighter else 1.0
        vivid = 1 + (k - 1) / 2         # else the brighter picture looks pale
        steps = range(255 * FINE + 1)
        light = [round(curve(v / FINE, k)) for v in steps]
        colours = [max(0, min(255, round(128 + (v / FINE - 128) * vivid))) for v in steps]
        out = io.BytesIO()
        Image.merge('YCbCr', [s.point(t + t[-1:] * (65536 - len(t)), 'L') for s, t in zip(sums, (light, colours, colours))]).save(
            out, 'JPEG', quality=95, subsampling='4:2:2')
        return out.getvalue()
