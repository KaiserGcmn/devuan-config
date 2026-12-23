"""A photo of a page becomes a page: find its corners, lay it flat, make the paper white, write a PDF.
Only Pillow is needed. Corners are fractions of the picture, from the top left one clockwise."""
import io
import math
import os
import re

from PIL import Image, ImageFilter, ImageMath, ImageOps

DPI = 200
LONG = 2339             # pixels: the long side of A4 at DPI
A4 = 297 / 210
WORK = 960              # the corners are searched in a picture of this size
INSET = 0.992           # a little inside the corners, so that no line of the table is left at the edge
WHOLE = ((0.04, 0.04), (0.96, 0.04), (0.96, 0.96), (0.04, 0.96))     # when no page was found


def read(source):
    """The picture of a file, or of the bytes of one, the right way up."""
    with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as image:
        return ImageOps.exif_transpose(image).convert('RGB')


# -------- the corners
def area(points):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))) / 2


def threshold(histogram):
    """Otsu: the grey that parts the picture best into dark and light."""
    total, everything = sum(histogram), sum(i * n for i, n in enumerate(histogram))
    best, at, count, weight = -1, 128, 0, 0
    for i, n in enumerate(histogram):
        count, weight = count + n, weight + i * n
        if 0 < count < total:
            apart = (everything * count / total - weight) ** 2 / (count * (total - count))
            if apart > best:
                best, at = apart, i
    return at


def light_areas(data, width, height, level):
    """The connected areas that are lighter than level: (pixels, outline points)."""
    mask = data.translate(bytes(i > level for i in range(256)))
    parent, runs, before = [], [], []

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for y in range(height):
        row = []
        for m in re.finditer(b'\x01+', mask[y * width:(y + 1) * width]):
            me = len(parent)
            parent.append(me)
            runs.append((y, m.start(), m.end()))
            for start, end, other in before:
                if start < m.end() and m.start() < end:
                    parent[root(other)] = root(me)
            row.append((m.start(), m.end(), me))
        before = row
    areas = {}
    for i, (y, start, end) in enumerate(runs):
        pixels, points = areas.setdefault(root(i), ([0], []))
        pixels[0] += end - start
        points += (start, y), (end, y), (start, y + 1), (end, y + 1)
    return [(pixels[0], points) for pixels, points in areas.values() if pixels[0] > 0.06 * width * height]


def hull(points):
    points = sorted(set(points))

    def half(points):
        out = []
        for p in points:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) <= \
                    (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]):
                out.pop()
            out.append(p)
        return out[:-1]
    return half(points) + half(points[::-1])


def largest_quad(points):
    """The largest four-cornered shape with its corners on this outline."""
    while len(points) > 32:         # leave out what matters least
        n = len(points)
        points.pop(min(range(n), key=lambda i: area([points[i - 1], points[i], points[(i + 1) % n]])))
    best, quad, n = 0, None, len(points)
    for i in range(n):
        for j in range(i + 2, n):
            sides = [max(((area([points[i], points[k], points[j]]), k) for k in part), default=None)
                     for part in (range(i + 1, j), [k % n for k in range(j + 1, i + n)])]
            if all(sides) and sides[0][0] + sides[1][0] > best:
                best, quad = sides[0][0] + sides[1][0], [points[i], points[sides[0][1]], points[j], points[sides[1][1]]]
    return quad


def in_order(points):
    x, y = sum(p[0] for p in points) / 4, sum(p[1] for p in points) / 4
    points = sorted(points, key=lambda p: math.atan2(p[1] - y, p[0] - x))
    first = min(range(4), key=lambda i: sum(points[i]))
    return points[first:] + points[:first]


def find_corners(image):
    """The corners of a light page on something darker, or None."""
    small = image.convert('L')
    small.thumbnail((WORK, WORK))
    small = small.filter(ImageFilter.GaussianBlur(1.5))
    (width, height), data, best, found = small.size, small.tobytes(), 0, None
    otsu = threshold(small.histogram())
    for level in sorted({max(1, min(253, otsu + step)) for step in (-30, -15, 0, 15, 30, 45)}):
        for pixels, points in light_areas(data, width, height, level):
            outline = hull(points)
            quad = largest_quad(list(outline)) if len(outline) > 3 else None
            if quad is None:
                continue
            size = area(quad)
            straight, filled = size / area(outline), pixels / size
            shortest = min(math.dist(a, b) for a, b in zip(quad, quad[1:] + quad[:1]))
            if straight < 0.92 or filled < 0.6 or size > 0.97 * width * height or shortest < 0.12 * width:
                continue
            score = straight ** 4 * min(filled, 0.95) * math.sqrt(size)
            if score > best:
                best, found = score, quad
    return found and [(x / width, y / height) for x, y in in_order(found)]


# -------- the page
def coefficients(target, source):
    """What Pillow needs to fetch each point of target from source: 8 equations, solved by Gauss."""
    rows = []
    for (x, y), (u, v) in zip(target, source):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    for i in range(8):
        pivot = max(range(i, 8), key=lambda k: abs(rows[k][i]))
        rows[i], rows[pivot] = rows[pivot], rows[i]
        rows[i] = [value / rows[i][i] for value in rows[i]]
        for k in range(8):
            if k != i and rows[k][i]:
                rows[k] = [a - rows[k][i] * b for a, b in zip(rows[k], rows[i])]
    return [row[8] for row in rows]


def white_paper(image):
    """Divide by the light on the paper, so that shadows go and the paper gets white."""
    width, height = image.size
    light = image.resize((max(1, width // 12), max(1, height // 12)), Image.BOX)
    light = light.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(5)).resize(image.size, Image.BILINEAR)
    channels = [ImageMath.lambda_eval(lambda a: a['convert'](a['min'](a['p'] * 255 / a['max'](a['l'], 40), 255), 'L'), p=p, l=l)
                for p, l in zip(image.split(), light.split())]
    # The paper is a little below its lightest spots, and ink is never quite black.
    return Image.merge('RGB', channels).point([max(0, min(255, round((v - 45) * 255 / 180))) for v in range(256)] * 3)


def flatten(image, corners, white=True):
    """The page between these corners as a JPEG."""
    points = [(x * image.width, y * image.height) for x, y in corners]
    x, y = sum(p[0] for p in points) / 4, sum(p[1] for p in points) / 4
    points = [(x + (px - x) * INSET, y + (py - y) * INSET) for px, py in points]
    top, right, bottom, left = (math.dist(points[i], points[(i + 1) % 4]) for i in range(4))
    wide, high = max(1, (top + bottom) / 2), max(1, (left + right) / 2)
    ratio = max(wide, high) / min(wide, high)
    if 1.22 < ratio < 1.62:             # tilted A4, most likely
        ratio = A4
    size = (round(LONG / ratio), LONG) if high >= wide else (LONG, round(LONG / ratio))
    target = [(0, 0), (size[0], 0), size, (0, size[1])]
    page = image.transform(size, Image.PERSPECTIVE, coefficients(target, points), Image.BICUBIC)
    out = io.BytesIO()
    (white_paper(page) if white else page).save(out, 'JPEG', quality=88, dpi=(DPI, DPI))
    return out.getvalue()


def write_pdf(pages, path):
    """pages: JPEGs of flatten()."""
    images = [Image.open(io.BytesIO(page)) for page in pages]
    part = path + '.part'
    try:
        images[0].save(part, 'PDF', save_all=True, append_images=images[1:], resolution=DPI, quality=82)
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)
