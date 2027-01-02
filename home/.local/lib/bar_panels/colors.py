"""The colours chosen on the Appearance page of quick-settings (2026-12-22).

Every program and settings file of this desktop keeps the colours it was written with. This
module turns such a colour into the chosen one, so nothing has to be rewritten and "Default"
is always exactly the original look:

  blue tones          follow the accent colour
  dark greys          follow the background
  light greys, text   follow the text colour
  load, battery and   mean something: each has its own setting and changes only with that
  error colours
  pure black, white   stay

Accent, background and text are chosen for everything; the bar, the notifications, programs, the
lock with the login screen, and the terminal can have their own (see PARTS). Hue, strength and
lightness are changed in OKLCH, where equal steps look equal, so text stays as readable on a
green button as it was on the blue one.

The choice is in ~/.config/appearance/settings.json, only what differs from the original look;
without that file nothing changes. The appearance command writes it. Programs in C read a table
instead (appearance_colors.h).
"""
import functools
import json
import math
import os
import re

HOME = os.path.expanduser('~')
FOLDER = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.join(HOME, '.config'), 'appearance')
SETTINGS = os.path.join(FOLDER, 'settings.json')

# ---------------------------------------------------------------- what can be chosen
# The original colours, which are also the points everything else is measured from.
GENERAL = {'accent': '#6baaee', 'background': '#0f1216', 'text': '#dcdfe3'}
# Parts that follow GENERAL until they get a colour of their own. The settings are called bar_accent
# and so on. The lock and the login screen lie on a picture, so they have no background.
PARTS = {'bar': ('Bar', ('accent', 'background', 'text')),
         'notify': ('Notifications', ('accent', 'background', 'text')),
         'apps': ('Programs', ('accent', 'background', 'text')),
         'lock': ('Lock and login', ('accent', 'text')),
         'term': ('Terminal', ('accent', 'background', 'text'))}
TERM_BACKGROUND = '#000000'         # the terminal does not follow the general background
# Colours of the terminal: setting: (label, original, original of the bright one, number)
TERMINAL = {'term_red': ('Red', '#e5646e', '#f2888f', 1), 'term_green': ('Green', '#8ac5a5', '#b0dcc4', 2),
            'term_yellow': ('Yellow', '#e8a33d', '#ffb02e', 3), 'term_blue': ('Blue', '#508fec', '#87b6f2', 4),
            'term_magenta': ('Magenta', '#9b92c0', '#b4acd6', 5), 'term_cyan': ('Cyan', '#a1cad8', '#c4e0e9', 6)}
# Colours that mean something: setting: (label, original, darker tones that belong to it)
SIGNALS = {'load_normal': ('Normal', '#e1e5e8', ()), 'load_medium': ('Medium', '#ff8a1f', ()),
           'load_high': ('High', '#ff1a3c', ()), 'charging': ('Charging', '#39ff14', ('#145c06',)),
           'discharging': ('In use', '#1e9e3a', ('#0d4019',)),
           'alert': ('Low, alerts', '#ff4050', ('#7a1422', '#1c0b10')), 'error': ('Errors', '#e5646e', ())}
CORNERS = {'square': ('Square', 0), 'soft': ('Soft', 1), 'round': ('Round', 1.6)}

DEFAULT = dict(GENERAL)
DEFAULT.update(('%s_%s' % (part, kind), None) for part, (_, kinds) in PARTS.items() for kind in kinds)
DEFAULT.update((key, None) for key in (*TERMINAL, *SIGNALS))
COLOURS = tuple(DEFAULT)            # the settings that are colours; None: as everywhere, or original
DEFAULT.update(corners='soft', motion=True)

# Suggestions, by the kind of colour (see kind_of)
ACCENTS = (('Cobalt', '#6baaee'), ('Ice', '#8cc8e8'), ('Teal', '#4fb8ac'), ('Green', '#7dbb7a'),
           ('Amber', '#dba94f'), ('Orange', '#e08a55'), ('Red', '#dc5f5f'), ('Steel', '#a9bbc5'))
BACKGROUNDS = (('Black', '#020305'), ('Soft', '#0f1216'), ('Navy', '#0e1626'), ('Slate', '#1b232b'),
               ('Graphite', '#1c1d1f'), ('Pine', '#101a16'), ('Umber', '#1a1512'))
TEXTS = (('Soft', '#dcdfe3'), ('Bright', '#edf0f4'), ('Neutral', '#dedede'), ('Dim', '#bcc1c6'),
         ('Cool', '#cfdbe8'), ('Green', '#d3dfd3'), ('Warm', '#e4ded5'))
SUGGESTED = {'accent': ACCENTS, 'background': BACKGROUNDS, 'text': TEXTS,
             'signal': (('White', '#e1e5e8'), ('Blue', '#6baaee'), ('Teal', '#3fc7b4'), ('Neon green', '#39ff14'),
                        ('Green', '#1e9e3a'), ('Yellow', '#ffd23f'), ('Orange', '#ff8a1f'), ('Red', '#ff1a3c')),
             'terminal': tuple((label, old) for label, old, _, _ in TERMINAL.values())
             + (('Orange', '#e08a55'), ('Steel', '#a9bbc5'))}
# kind: (least lightness, greatest lightness, greatest strength of the slider). The limits keep text
# readable on every background that can be chosen.
LIMITS = {'accent': (0.40, 0.95, 0.17), 'background': (0.0, 0.33, 0.06), 'text': (0.80, 1.0, 0.06),
          'signal': (0.50, 0.97, 0.30), 'terminal': (0.43, 0.97, 0.22)}
# One accent, background and text; the terminal keeps its colours.
SIMPLE = {
    'Original': {},
    'Midnight': {'accent': '#8cc8e8', 'background': '#020305'},
    'Graphite': {'accent': '#a9bbc5', 'background': '#1c1d1f', 'text': '#dedede'},
    'Abyss': {'accent': '#4fb8ac', 'background': '#061012', 'text': '#cfdcdc'},
    'Pine': {'accent': '#7dbb7a', 'background': '#101a16', 'text': '#d3dfd3'},
    'Sand': {'accent': '#cbb07a', 'background': '#17140f', 'text': '#e4ded5'},
    'Amber': {'accent': '#f0a830', 'background': '#0d0b07', 'text': '#e6dfd0'},
    'Copper': {'accent': '#c98250', 'background': '#140f0c', 'text': '#e2d9d0'},
    'Crimson': {'accent': '#dc5f5f', 'background': '#120e0f', 'text': '#dedede'},
    'Carbon': {'accent': '#e0483e', 'background': '#020305', 'text': '#dedede'}}
# Palettes that editors and terminals share, with their own colours for the terminal.
PALETTES = {
    'Batman': {'accent': '#e0e0e0', 'background': '#000000', 'text': '#c0c0c0',     # github.com/bedeaf/batman (MIT)
               'term_red': '#505050', 'term_green': '#686868', 'term_yellow': '#808080', 'term_blue': '#585858',
               'term_magenta': '#707070', 'term_cyan': '#888888'},
    'Nord': {'accent': '#88c0d0', 'background': '#2e3440', 'text': '#d8dee9', 'term_background': '#2e3440',
             'term_red': '#bf616a', 'term_green': '#a3be8c', 'term_yellow': '#ebcb8b', 'term_blue': '#81a1c1',
             'term_magenta': '#b48ead', 'term_cyan': '#88c0d0'},
    'Gruvbox': {'accent': '#d79921', 'background': '#282828', 'text': '#ebdbb2', 'term_background': '#282828',
                'term_red': '#fb4934', 'term_green': '#b8bb26', 'term_yellow': '#fabd2f', 'term_blue': '#83a598',
                'term_magenta': '#d3869b', 'term_cyan': '#8ec07c'},
    'Tokyo Night': {'accent': '#7aa2f7', 'background': '#1a1b26', 'text': '#c0caf5', 'term_background': '#1a1b26',
                    'term_red': '#f7768e', 'term_green': '#9ece6a', 'term_yellow': '#e0af68', 'term_blue': '#7aa2f7',
                    'term_magenta': '#bb9af7', 'term_cyan': '#7dcfff'},
    'Everforest': {'accent': '#a7c080', 'background': '#2d353b', 'text': '#d3c6aa', 'term_background': '#2d353b',
                   'term_red': '#e67e80', 'term_green': '#a7c080', 'term_yellow': '#dbbc7f', 'term_blue': '#7fbbb3',
                   'term_magenta': '#d699b6', 'term_cyan': '#83c092'},
    'Kanagawa': {'accent': '#7e9cd8', 'background': '#1f1f28', 'text': '#dcd7ba', 'term_background': '#1f1f28',
                 'term_red': '#c34043', 'term_green': '#76946a', 'term_yellow': '#c0a36e', 'term_blue': '#7e9cd8',
                 'term_magenta': '#957fb8', 'term_cyan': '#6a9589'},
    'Dragon': {'accent': '#8ba4b0', 'background': '#181616', 'text': '#c5c9c5', 'term_background': '#181616',
               'term_red': '#c4746e', 'term_green': '#8a9a7b', 'term_yellow': '#c4b28a', 'term_blue': '#8ba4b0',
               'term_magenta': '#a292a3', 'term_cyan': '#8ea4a2'},
    'One Dark': {'accent': '#61afef', 'background': '#21252b', 'text': '#abb2bf', 'term_background': '#21252b',
                 'term_red': '#e06c75', 'term_green': '#98c379', 'term_yellow': '#e5c07b', 'term_blue': '#61afef',
                 'term_magenta': '#c678dd', 'term_cyan': '#56b6c2'},
    'Solarized': {'accent': '#268bd2', 'background': '#002b36', 'text': '#93a1a1', 'term_background': '#002b36',
                  'term_red': '#dc322f', 'term_green': '#859900', 'term_yellow': '#b58900', 'term_blue': '#268bd2',
                  'term_magenta': '#d33682', 'term_cyan': '#2aa198'},
    'Ayu Dark': {'accent': '#e6b450', 'background': '#0b0e14', 'text': '#bfbdb6', 'term_background': '#0b0e14',
                 'term_red': '#ea6c73', 'term_green': '#7fd962', 'term_yellow': '#f9af4f', 'term_blue': '#53bdfa',
                 'term_magenta': '#cda1fa', 'term_cyan': '#90e1c6'},
    'Monokai': {'accent': '#e6db74', 'background': '#272822', 'text': '#fdfff1', 'term_background': '#272822',
                'term_red': '#f92672', 'term_green': '#a6e22e', 'term_yellow': '#e6db74', 'term_blue': '#66d9ef',
                'term_magenta': '#ae81ff', 'term_cyan': '#a1efe4'},
    'Material': {'accent': '#ff9800', 'background': '#212121', 'text': '#eeffff', 'term_background': '#212121',
                 'term_red': '#ff5370', 'term_green': '#c3e88d', 'term_yellow': '#ffcb6b', 'term_blue': '#82aaff',
                 'term_magenta': '#c792ea', 'term_cyan': '#89ddff'},
    'Night Owl': {'accent': '#82aaff', 'background': '#011627', 'text': '#d6deeb', 'term_background': '#011627',
                  'term_red': '#ef5350', 'term_green': '#22da6e', 'term_yellow': '#addb67', 'term_blue': '#82aaff',
                  'term_magenta': '#c792ea', 'term_cyan': '#21c7a8'},
    'Moonfly': {'accent': '#79dac8', 'background': '#080808', 'text': '#bdbdbd', 'term_background': '#080808',
                'term_red': '#ff5454', 'term_green': '#8cc85f', 'term_yellow': '#e3c78a', 'term_blue': '#80a0ff',
                'term_magenta': '#cf87e8', 'term_cyan': '#79dac8'}}
# What a palette has beyond that, by the names of the terminal; the others get theirs from the six above and the text.
# 8 is #383838 in the original, which cannot be read on black: here it is the step that was free.
SHADES = {'Batman': {'foreground': '#a0a0a0', 'cursorColor': '#a0a0a0', 'colorUL': '#c0c0c0', 'highlightColor': '#202020',
                     'highlightTextColor': '#e0e0e0', 'color7': '#a0a0a0', 'color8': '#606060', 'color9': '#787878',
                     'color10': '#909090', 'color11': '#b0b0b0', 'color12': '#989898', 'color13': '#a8a8a8', 'color14': '#c0c0c0',
                     'color15': '#e0e0e0'}}
THEMES = {**SIMPLE, **PALETTES}
OWN_THEMES = os.path.join(FOLDER, 'themes.json')
MOST_THEMES = 20

HEX = re.compile(r'#[0-9a-fA-F]{6}(?![0-9a-fA-F])')
RGB = re.compile(r'(rgba?\(\s*)(\d{1,3})(\s*,\s*)(\d{1,3})(\s*,\s*)(\d{1,3})(?=\s*[,)])')
RADIUS = re.compile(r'(border(?:-(?:top|bottom)-(?:left|right))?-radius:\s*)([^;}]+)')
PANGO = re.compile(r'''(foreground=['"])(#[0-9a-fA-F]{6})(?=['"])''')
LARGEST_RADIUS = 10     # larger ones are pills and circles: a switch stays a switch


# ---------------------------------------------------------------- OKLCH
def to_lch(colour):
    r, g, b = (((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92
               for v in (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    x = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    y = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s, math.hypot(x, y),
            math.degrees(math.atan2(y, x)) % 360)


def to_rgb(light, chroma, hue):
    """Red, green and blue from 0 to 1; outside that range when no screen can show the colour."""
    x, y = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
    l = (light + 0.3963377774 * x + 0.2158037573 * y) ** 3
    m = (light - 0.1055613458 * x - 0.0638541728 * y) ** 3
    s = (light - 0.0894841775 * x - 1.2914855480 * y) ** 3
    linear = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
              -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
              -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
    return [1.055 * v ** (1 / 2.4) - 0.055 if v > 0.0031308 else 12.92 * v for v in linear]


def to_hex(light, chroma, hue):
    """The nearest colour a screen can show: the same lightness and hue, less strength if needed."""
    light = min(1.0, max(0.0, light))
    rgb = to_rgb(light, chroma, hue)
    if any(not -0.001 <= v <= 1.001 for v in rgb):
        low, high = 0.0, chroma
        for _ in range(16):
            half = (low + high) / 2
            if all(-0.001 <= v <= 1.001 for v in to_rgb(light, half, hue)):
                low = half
            else:
                high = half
        rgb = to_rgb(light, low, hue)
    return '#%02x%02x%02x' % tuple(round(255 * min(1.0, max(0.0, v))) for v in rgb)


def shine(colour):
    """How much light a colour gives, from 0 to 1."""
    r, g, b = (((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92
               for v in (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    """WCAG contrast of two colours, from 1 to 21."""
    a, b = sorted((shine(a), shine(b)))
    return (b + 0.05) / (a + 0.05)


# ---------------------------------------------------------------- the choice
def kind_of(key):
    """accent, background, text, signal or terminal: what the setting key colours."""
    if key in SIGNALS:
        return 'signal'
    if key in TERMINAL:
        return 'terminal'
    return key.rpartition('_')[2]


def original(key):
    """The colour a setting has in the original look."""
    if key in SIGNALS or key in TERMINAL:
        return (SIGNALS.get(key) or TERMINAL.get(key))[1]
    return TERM_BACKGROUND if key == 'term_background' else GENERAL[kind_of(key)]


def follows(key):
    """True for a setting that takes the colour chosen for everything until it has its own."""
    return DEFAULT[key] is None and kind_of(key) in GENERAL and key != 'term_background'


def shown(settings, key):
    """The colour to show for a setting: its own, else the one it follows."""
    if settings[key] is not None:
        return settings[key]
    return settings[kind_of(key)] if follows(key) else original(key)


def fit(key, colour):
    """colour, made lighter or darker as far as the limits of its kind ask for it."""
    low, high, _ = LIMITS[kind_of(key)]
    light, chroma, hue = to_lch(colour)
    if low - 0.004 <= light <= high + 0.004:        # to_hex() rounds: do not move it twice
        return colour
    return to_hex(min(high, max(low, light)), chroma, hue)


def is_colour(value):
    return isinstance(value, str) and re.fullmatch('#[0-9a-fA-F]{6}', value) is not None


def clean(raw):
    """Settings with every missing or wrong value replaced by the default."""
    result = dict(DEFAULT)
    if not isinstance(raw, dict):
        return result
    for key in COLOURS:
        value = raw.get(key)
        if key in GENERAL and isinstance(value, str):       # the first version saved names
            value = {name.lower(): c for name, c in SUGGESTED[key]}.get(value, value)
        if is_colour(value):
            value = fit(key, value.lower())
            if key in GENERAL or follows(key) or value != original(key):     # else it is the default
                result[key] = value
    if isinstance(raw.get('corners'), str) and raw['corners'] in CORNERS:
        result['corners'] = raw['corners']
    if isinstance(raw.get('motion'), bool):
        result['motion'] = raw['motion']
    return result


def changed(settings):
    """Only what differs from the original look: the form in which a choice is saved."""
    return {key: value for key, value in settings.items() if value != DEFAULT[key]}


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):       # not there yet, or damaged
        return None


def read(path=SETTINGS):
    return clean(load_json(path))


def with_theme(settings, theme):
    """settings with the colours of a theme; corners and animations stay."""
    keep = {key: value for key, value in settings.items() if key not in COLOURS}
    return clean({**theme, **keep})


def shades(settings):
    """The SHADES of the palette that the terminal has now, {} if it has none or a colour was changed."""
    keys = (*TERMINAL, 'term_accent', 'term_background', 'term_text')
    for name, found in SHADES.items():
        theme = clean(PALETTES[name])
        if all(shown(settings, key) == shown(theme, key) for key in keys):
            return found
    return {}


def own_themes():
    """The themes saved by the user: name: colours."""
    raw = load_json(OWN_THEMES)
    if not isinstance(raw, dict):
        return {}
    return {name: {k: v for k, v in changed(clean(theme)).items() if k in COLOURS}
            for name, theme in list(raw.items())[:MOST_THEMES] if theme_name(name) == name}


def theme_name(text):
    """text as the name of an own theme, or None if it cannot be one."""
    text = ' '.join(text.split())
    if not 1 <= len(text) <= 20 or not text.isprintable() or text.lower() in map(str.lower, THEMES):
        return None
    return text


COBALT, DARK, PALE = (to_lch(GENERAL[kind]) for kind in ('accent', 'background', 'text'))
READABLE = 4.5                          # least contrast of the accent on the background
ON_FILL = '#e2e4e8'         # the text on a button that is chosen


def between(value, low, high):
    """0 at low or below, 1 at high or above."""
    return min(1.0, max(0.0, (value - low) / (high - low)))


def related(colour, old, new, turn=1.0):
    """The tone that is to new what colour is to old. Lightness follows only for tones near old: the
    dark fills behind text and the pale ones keep their own."""
    (light, chroma, hue), (l0, c0, h0), (l1, c1, h1) = to_lch(colour), old, new
    near = max(0.0, 1 - abs(light - l0) / 0.25)
    return (light + (l1 - l0) * near, chroma * c1 / c0 if c0 > 0.02 else c1 * chroma / max(chroma, c0),
            h1 + ((hue - h0 + 180) % 360 - 180) * turn)


class Look:
    """Turns the original colours into the chosen ones, for everything or for one of PARTS."""

    def __init__(self, settings=None, part=None):
        self.settings = s = clean(settings) if settings is not None else read()
        self.chosen = {kind: s[kind] for kind in GENERAL}
        if part:
            self.chosen.update((kind, shown(s, '%s_%s' % (part, kind))) for kind in PARTS[part][1])
        if part == 'term' and shown(s, 'term_background') == TERM_BACKGROUND:
            self.chosen['background'] = GENERAL['background']       # black: its greys are the original ones
        self.signals = {}
        for key, (_, old, darker) in SIGNALS.items():
            if s[key] is not None and s[key] != old:
                self.signals[old] = s[key]
                self.signals.update((c, to_hex(*related(c, to_lch(old), to_lch(s[key])))) for c in darker)
        self.plain = self.chosen == GENERAL and not self.signals
        self.scale = CORNERS[s['corners']][1]
        self.accent, self.back, self.fore = (to_lch(self.chosen[k]) for k in ('accent', 'background', 'text'))
        # A choice that is only lighter or darker keeps the slight tints of the single tones.
        self.same_back, self.same_fore = (
            abs(new[1] - old[1]) < 0.0045 and (abs((new[2] - old[2] + 180) % 360 - 180) < 15 or new[1] < 0.002 < old[1])
            for new, old in ((self.back, DARK), (self.fore, PALE)))
        self.colour = functools.lru_cache(maxsize=None)(self._colour)
        if self.chosen['accent'] != GENERAL['accent'] or self.chosen['background'] != GENERAL['background']:
            light, chroma, hue = self.accent
            while light < 0.95 and contrast(to_hex(light, chroma, hue), self.chosen['background']) < READABLE:
                light += 0.01
            self.accent = light, chroma, hue

    def _colour(self, colour):
        colour = colour.lower()
        if self.plain or colour in ('#000000', '#ffffff'):
            return colour
        if colour in self.signals:
            return self.signals[colour]
        for kind in ('background', 'text'):
            if colour == GENERAL[kind]:
                return self.chosen[kind]
        light, chroma, hue = to_lch(colour)
        tint = chroma / light if light else 0
        lift = self.back[0] - DARK[0]                                           # of the background
        if 222 <= hue <= 285 and (tint >= 0.1 or chroma >= 0.05):              # the blues
            new = (light, chroma, hue)
            if self.accent != COBALT:
                new = related(colour, COBALT, self.accent, 0.5)
                if light < 0.55:                    # a fill with text on it does not get lighter
                    new = (min(light, new[0]), *new[1:])
            raised = max(0.0, lift) * between(0.42 - light, 0, 0.15)            # fills on a lighter background
            if raised:
                new = (new[0] + raised, *new[1:])
            if light < 0.55:                        # and the text on it stays as readable as it was
                words = self.colour(ON_FILL)
                while new[0] > 0.05 and contrast(to_hex(*new), words) < min(READABLE, contrast(colour, ON_FILL)):
                    new = (new[0] - 0.01, *new[1:])
            return colour if new == (light, chroma, hue) else to_hex(*new)
        if tint >= 0.1:                                                         # colours that mean something
            return colour
        if light < 0.45:                                                        # backgrounds and lines
            if self.chosen['background'] == GENERAL['background']:
                return colour
            if not self.same_back:
                chroma, hue = self.back[1] * min(1.1, light / DARK[0]), self.back[2]
            if lift < 0:                # a card, a line or a button stands out from black as it did from the original
                part = (shine(self.chosen['background']) + 0.05) / (shine(GENERAL['background']) + 0.05)
                old = shine(colour)
                return to_hex(light * (max(0.0, (old + 0.05) * part - 0.05) / old) ** (1 / 3), chroma, hue)
            return to_hex(light + lift * between(0.55 - light, 0, 0.25), chroma, hue)   # lines move less than surfaces
        shift = (self.fore[0] - PALE[0]) * between(light, 0.45, 0.8)
        shift += max(0.0, lift) * 0.8 * between(0.95 - light, 0, 0.35)          # the dim ones must stay readable
        if self.chosen['text'] != GENERAL['text'] and not self.same_fore:
            chroma, hue = self.fore[1], self.fore[2]
        elif not shift:
            return colour
        return to_hex(light + shift, chroma, hue)

    def radius(self, pixels):
        return round(pixels * self.scale) if pixels <= LARGEST_RADIUS else pixels

    def rgb(self, colour):
        """For cairo: three numbers from 0 to 1."""
        colour = self.colour(colour)
        return tuple(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5))

    def text(self, text):
        """Any text with colours written as #rrggbb, rgb(r, g, b) or rgba(r, g, b, a)."""
        if self.plain:
            return text

        def triple(m):
            values = [int(m[i]) for i in (2, 4, 6)]
            if max(values) > 255:
                return m[0]
            new = self.colour('#%02x%02x%02x' % tuple(values))
            r, g, b = (int(new[i:i + 2], 16) for i in (1, 3, 5))
            return '%s%d%s%d%s%d' % (m[1], r, m[3], g, m[5], b)

        def single(m):
            new = self.colour(m[0])
            return m[0] if new == m[0].lower() else new         # unchanged ones keep their spelling
        return RGB.sub(triple, HEX.sub(single, text))

    def css(self, css):
        """A GTK style sheet: its colours and its corners."""
        text = self.text(css.decode() if isinstance(css, bytes) else css)
        if self.scale != 1:
            def corners(m):
                sizes = re.sub(r'(\d+)px', lambda n: '%dpx' % self.radius(int(n[1])), m[2])
                return m[1] + sizes
            text = RADIUS.sub(corners, text)
        return text.encode() if isinstance(css, bytes) else text

    def markup(self, text):
        """Pango markup: only the colours in its tags."""
        return text if self.plain else PANGO.sub(lambda m: m[1] + self.colour(m[2]), text)


LOOK = Look()


def paint_labels(Gtk):
    """Let every label of this program show the chosen colours. A label remembers its original
    markup, so repaint() can give it other colours."""
    if hasattr(Gtk.Label, 'plain_set_markup'):
        return
    Gtk.Label.plain_set_markup = Gtk.Label.set_markup

    def set_markup(label, text):
        label.original_markup = text
        label.plain_set_markup(LOOK.markup(text))
    Gtk.Label.set_markup = set_markup

    plain_set_text = Gtk.Label.set_text

    def set_text(label, text):
        label.original_markup = None
        plain_set_text(label, text)
    Gtk.Label.set_text = set_text


def repaint(widget):
    """Give all labels in widget the colours of LOOK."""
    if getattr(widget, 'original_markup', None) is not None:
        widget.plain_set_markup(LOOK.markup(widget.original_markup))
    if hasattr(widget, 'forall'):
        widget.forall(repaint)
