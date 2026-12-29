"""Themes made from the colours of the desktop wallpaper (2026-12-30).

Every colour that stands out in the picture gives one theme, the strongest first: that colour is the
accent, the background is as dark as the dark parts of the picture and has a trace of their hue, and so
has the text. The result is kept in ~/.cache/appearance/picture.json, so a picture is looked at only once.
"""
import collections
import json
import math
import os
import subprocess

from . import colors

CONFIG = os.path.join(os.path.dirname(colors.FOLDER), 'dwm-desktop', 'wallpaper.json')      # written by dwm-wallpaper
CACHE = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.join(colors.HOME, '.cache'), 'appearance', 'picture.json')
VERSION = 1             # of the rules below; another one makes the stored result worthless
MOST = 4                # themes
WIDTH, HEIGHT = 96, 60  # a picture is made this small first
APART = 40              # degrees between the hues of two themes
NAMES = ((34, 'Red'), (74, 'Orange'), (102, 'Yellow'), (155, 'Green'), (205, 'Teal'), (275, 'Blue'), (320, 'Violet'),
         (355, 'Pink'), (361, 'Red'))


def wallpaper():
    """The file on the desktop, or None for plain black."""
    about = colors.load_json(CONFIG)
    path = about.get('path') if isinstance(about, dict) else None
    if not isinstance(path, str):
        return None
    path = os.path.join(colors.HOME, os.path.expanduser(path))
    return path if os.path.isfile(path) else None


def pixels(path):
    """How often each colour is in the picture, or in up to four moments of the first 20 seconds of a video."""
    raw = subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-skip_frame', 'nokey', '-t', '20', '-i', path,
                          '-an', '-sn', '-frames:v', '4', '-fps_mode', 'passthrough',
                          '-vf', 'scale=%d:%d:flags=area' % (WIDTH, HEIGHT), '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'],
                         stdin=subprocess.DEVNULL, capture_output=True, timeout=20).stdout
    # Steps of 8 are fine enough, and leave few colours to work out.
    return collections.Counter(zip(*(iter(byte & 0xf8 | 4 for byte in raw),) * 3))


def between(a, b):
    """Degrees from hue a to hue b, at most 180."""
    return abs((a - b + 180) % 360 - 180)


def mean(parts):
    """The mean colour (lightness, strength, hue) of a list of (weight, (lightness, strength, hue))."""
    total = sum(weight for weight, _ in parts) or 1
    x = sum(weight * c * math.cos(math.radians(h)) for weight, (_, c, h) in parts) / total
    y = sum(weight * c * math.sin(math.radians(h)) for weight, (_, c, h) in parts) / total
    return (sum(weight * light for weight, (light, _, _) in parts) / total, math.hypot(x, y),
            math.degrees(math.atan2(y, x)) % 360)


def themes(count):
    """{name: theme} for the colours counted by pixels(); empty without any."""
    seen = [(number, colors.to_lch('#%02x%02x%02x' % colour)) for colour, number in count.items()]
    total = sum(number for number, _ in seen)
    if not total:
        return {}
    # The dark third is what the eye takes for the ground.
    seen.sort(key=lambda part: part[1][0])
    dark, room = [], total / 3
    for number, colour in seen:
        dark.append((number, colour))
        room -= number
        if room <= 0:
            break
    light, chroma, hue = mean(dark)
    ground = (min(0.20, max(0.10, light)), min(0.016, chroma), hue)
    # Strong colours count more than large areas: a lamp in the night is what one remembers.
    strong = [(number * c * c * min(1, (l - 0.2) / 0.3), (l, c, h)) for number, (l, c, h) in seen if c > 0.045 and l > 0.25]
    rows = [sum(w for w, (_, _, h) in strong if between(h, at) <= 15) for at in range(0, 360, 5)]
    found = []
    while strong and len(found) < MOST:
        at = max(range(len(rows)), key=rows.__getitem__)
        if rows[at] <= 0 or rows[at] < 0.04 * sum(w for w, _ in strong):
            break
        l, c, h = mean([(w * part[1], part) for w, part in strong if between(part[2], at * 5) <= 15])
        found.append((min(0.80, max(0.62, l)), min(0.17, max(0.07, c * 1.1)), h))
        rows = [0 if between(i * 5, h) < APART else row for i, row in enumerate(rows)]
    if not found:                       # a grey picture
        found = [(0.80, min(0.02, chroma), hue)]
    result = {}
    for l, c, h in found:
        name = 'Grey' if c < 0.03 else next(name for end, name in NAMES if h < end)
        result[name + ' 2' if name in result else name] = {
            'accent': colors.to_hex(l, c, h), 'background': colors.to_hex(*ground),
            'text': colors.to_hex(0.90, min(0.008, ground[1]), ground[2])}
    return result


def key(path):
    about = os.stat(path)
    return [VERSION, path, about.st_mtime_ns, about.st_size]


def known(path):
    """The stored themes of this picture, or None if it was not looked at yet."""
    stored = colors.load_json(CACHE)
    try:
        if stored['key'] == key(path):
            return {name: {kind: theme[kind] for kind in colors.GENERAL} for name, theme in stored['themes'].items()}
    except (OSError, KeyError, TypeError, AttributeError):
        pass
    return None


def look(path):
    """The themes of a picture or video, by looking at it; those of the wallpaper are stored. Empty if it cannot be read."""
    try:
        about, found = key(path), themes(pixels(path))
        if found and path == wallpaper():
            os.makedirs(os.path.dirname(CACHE), exist_ok=True)
            with open(CACHE + '.new', 'w') as f:
                json.dump({'key': about, 'themes': found}, f)
            os.replace(CACHE + '.new', CACHE)
        return found
    except (OSError, subprocess.SubprocessError):
        return {}
