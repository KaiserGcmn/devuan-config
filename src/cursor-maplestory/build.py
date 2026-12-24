#!/usr/bin/python3 -I
"""Build the Xcursor theme "maplestory" from Windows pointers.

Usage: build.py <output theme dir>

The drawings belong to the game (Nexon) and are not part of this folder. They are taken from
art/ if you have that, else fetched from the addresses in ART.
"""
import hashlib
import os
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'cursor-red-and-black'))
import wincur  # noqa: E402

ZAYTRI = ('https://raw.githubusercontent.com/zaytri/maplestory-cursors/'
          '458bda2ca55c57dcaaa42d8389d02c95ed977eac/')
WHITE = ('https://raw.githubusercontent.com/MapleStory-Archive/maplestory-cursors/'
         '777e1116b6e4d8055b074253d9bfc405f671243a/original-maplestory-white/')
RW = 'https://www.rw-designer.com/cursor-download/'
# name: address, SHA-256
ART = {
    'point': (ZAYTRI + 'static/point.cur',
        '21dff98021f0e7dc753e5c06fc66fdba8ddca45da84ad436b2244462a9b6ef97'),
    'magnifying_glass': (ZAYTRI + 'static/magnifying_glass.cur',
        'f9fc809aa548f7df759dc69a38bd803d861151768ed607942442721e1a23bc4c'),
    'point_click': (ZAYTRI + 'animated/point_click.ani',
        '4b5dc62855cdf150946f5ff15d29112c5e2f8ea6256813426f98bab9b79c4dd8'),
    'grab': (ZAYTRI + 'animated/grab.ani',
        '9949f6ebe6b3bee40a1ec8dfc7c3802e13900af99336740e52c7914e7c23991d'),
    'meso_coin_gold': (ZAYTRI + 'animated/meso_coin_gold.ani',
        '6413248593a6ed42c29175bd5c5c7795cc3b610f46f1820ccae2826938459900'),
    'point_lock': (ZAYTRI + 'animated/point_lock.ani',
        '87a170dc2c80ec933436d86bb24d2adc1080a121a21f2b838778e0d4b246265d'),
    'point_vertical_green': (ZAYTRI + 'animated/point_vertical_green.ani',
        '72862e43ef7002c490a905e87b25e71e802dbbbde37c359b8a8d62513eb53012'),
    'point_horizontal_green': (ZAYTRI + 'animated/point_horizontal_green.ani',
        'eab7380df6f394a7c3612f376b36c0313d6bbe8a540e1ba1aa2629954b3fa02d'),
    'point_diagonal_green': (ZAYTRI + 'animated/point_diagonal_green.ani',
        'e325a85131e24cbc0d81bd50205fa5ec6465f4049cdf90516eadaff1ad0ad987'),
    'point_diagonal_2_green': (ZAYTRI + 'animated/point_diagonal_2_green.ani',
        '195b6944e96f11a4694cdf920712766c1078a0c4ae904579847a80a4848667fe'),
    'help': (WHITE + 'aero_helpsel.cur',
        '284a8af3e4544ef5b47c881bdbc4474f04bedb55333ae359d45e4bb2fe0e248a'),
    'pencil': (WHITE + 'aero_pen.cur',
        '5b605ef130892b780ce32db1cd247aa2c7c3b1777bb62d35193120981f51a396'),
    'plus': (WHITE + 'aero_prec.cur',
        '380076f999866a28003839bef9f8d82f94fa971ae2ce4dfb4e1c1a045fd70e51'),
    'arrow_up': (WHITE + 'aero_alt.cur',
        '7b39802b5903e24a9fc3c82187ef6dae5df72127a6a05b63ad7fa0c17b3969d4'),
    'text': (WHITE + 'aero_select.cur',
        'df2de2269ac181eca37be88f50613d4e64fe1bb32e597b442f681e470db33b14'),
    'bubble': (RW + '157708/Cursor_Working.ani',
        '34121bd8e552dc722db937a47a170bfbc90052dd09e2ddac38378d5912429cce'),
}

# The tip of the finger in point.cur. Every pointer with the hand points with this pixel,
# so the hand stays where it is when one pointer follows another.
TIP = (2, 1)
PALM = (12, 13)

# Nominal sizes: the art is drawn 1:1 at 24 (the session's cursor size); 48 is a 2x copy.
SIZES = ((24, 1), (48, 2))

NAMES = {
    'point': 'left_ptr default arrow top_left_arrow left_arrow context-menu '
             'wayland-cursor leftbutton middlebutton rightbutton mouse man '
             'boat bogosity box_spiral gobbler gumby heart rtl_logo sailboat shuttle spider star trek umbrella',
    'copy': 'copy dnd-copy 1081e37283d90000800003c07f3ef6bf 6407b0e94181790501fd1e167b474872 '
            'b66166c04f8c3109214a4fbd64a50fc8',
    'link': 'alias link dnd-link 3085a0e285430894940527032f8b26df '
            '640fb0e74195791501fd1ed57b41487f a2a266d0498c3104214a47bd64ab0fc8',
    'help': 'help question_arrow whats_this left_ptr_help dnd-ask '
            '5c6cd98b3f3ebcb1f9c7f1c204630408 d9ce0ab605698f320427677b458ad60b',
    'bubble': 'progress left_ptr_watch half-busy 3ecb610c1bf2410f44200f48c40d3599 '
              '00000000000000020006000e7e9ffc3f 08e8e1c95fe2fc01f976f1e063a24ccd',
    'coin': 'wait watch clock coffee_mug',
    'plus': 'crosshair cross tcross cross_reverse diamond_cross cell plus color-picker '
            'target dot dotbox dot_box_mask draped_box iron_cross',
    'glass': 'zoom-in zoom-out',
    'text': 'text xterm ibeam',
    'text_vertical': 'vertical-text',
    'pencil': 'pencil draft draft_large draft_small spraycan',
    'lock': 'not-allowed no-drop dnd-no-drop forbidden circle crossed_circle X_cursor x-cursor pirate '
            '03b6e0fcb3499374a867c041f52298f0',
    'vertical': 'ns-resize n-resize s-resize row-resize size_ver v_double_arrow sb_v_double_arrow '
                'double_arrow top_side bottom_side top_tee bottom_tee split_v size-ver '
                '00008160000006810000408080010102 2870a09082c103050810ffdffffe0204',
    'horizontal': 'ew-resize e-resize w-resize col-resize size_hor h_double_arrow sb_h_double_arrow '
                  'left_side right_side left_tee right_tee split_h size-hor '
                  '028006030e0e7ebffc7f7070c0600140 14fef782d02440884392942c11205230',
    'diagonal': 'nwse-resize nw-resize se-resize size_fdiag bd_double_arrow top_left_corner '
                'bottom_right_corner ul_angle lr_angle sizing size-fdiag c7088f0f3e6c8088236ef8e1e3e70000',
    'diagonal_2': 'nesw-resize ne-resize sw-resize size_bdiag fd_double_arrow top_right_corner '
                  'bottom_left_corner ur_angle ll_angle size-bdiag fcf1c3c7cd4491d801f1e1c78f100000',
    'grab': 'move fleur all-scroll all-resize size_all',
    'closed_hand': 'grabbing closedhand dnd-move dnd-none icon exchange '
                   '4498f0e0c1937ffe01fd06f973665830 9081237383d90e509aa00f00170e968f '
                   'fcf21c00b30f7e3f83fe0dfd12e71cff',
    'open_hand': 'grab openhand 5aca4d189052212118709018842178c0',
    'click': 'pointer hand hand1 hand2 pointing_hand '
             'e29285e634086352946a0e7090d73106 9d800788f1b08800ae810202380a0822',
    'mirror': 'right_ptr',
    'up': 'up-arrow up_arrow center_ptr sb_up_arrow based_arrow_up',
    'down': 'down-arrow down_arrow sb_down_arrow based_arrow_down',
    'left': 'left-arrow sb_left_arrow',
    'right': 'right-arrow right_arrow sb_right_arrow',
}

# No Inherits: NAMES has every name of the installed themes and of the X core cursor font.
INDEX = """[Icon Theme]
Name=MapleStory
Comment=The glove of MapleStory, converted from Windows pointers (see the README of its source)
"""
# For the x-cursor-theme alternative (/usr/share/icons/default/index.theme)
CURSOR_THEME = """[Icon Theme]
Inherits=maplestory
"""


drawings = {}


def get_drawings():
    def get(name):
        address, checksum = ART[name]
        own = HERE / 'art' / (name + address[-4:])
        if own.exists():
            data = own.read_bytes()
        else:
            request = urllib.request.Request(address, headers={'User-Agent': 'devuan-config'})
            with urllib.request.urlopen(request, timeout=20) as answer:
                data = answer.read()
        if hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError(f'{address}: this is not the file it was')
        return data

    with ThreadPoolExecutor(8) as pool:
        drawings.update(zip(ART, pool.map(get, ART)))


def art(name, spot=None):
    """[(picture, (x, y), ms)] of a drawing, with its own hotspot or this one."""
    return [(im, spot or (x, y), ms) for im, x, y, ms in wincur.parse(drawings[name])]


def hand(name, *places):
    """A pointer whose hand is at these places (one for each frame): the tip points."""
    return [(im, (x + TIP[0], y + TIP[1]), ms) for (im, _, ms), (x, y) in zip(art(name), places, strict=True)]


def turned(frames, how):
    """Turned by a quarter ('left', 'right') or half ('half') or mirrored. The pictures are square."""
    out = []
    for im, (x, y), ms in frames:
        e = im.width - 1
        method, spot = {
            'mirror': (Image.Transpose.FLIP_LEFT_RIGHT, (e - x, y)),
            'half': (Image.Transpose.ROTATE_180, (e - x, e - y)),
            'left': (Image.Transpose.ROTATE_90, (y, e - x)),
            'right': (Image.Transpose.ROTATE_270, (e - y, x))}[how]
        out.append((im.transpose(method), spot, ms))
    return out


def with_badge(frames, badge, place):
    out = []
    for im, spot, ms in frames:
        im = im.copy()
        im.alpha_composite(badge.crop(badge.getbbox()), place)
        out.append((im, spot, ms))
    return out


def pointers():
    point, up, grab = art('point', TIP), art('arrow_up'), art('grab', PALM)
    return {
        'point': point,
        'copy': with_badge(point, art('plus')[0][0], (20, 20)),
        'link': with_badge(point, turned(up, 'right')[0][0], (19, 22)),
        'help': art('help', TIP),
        'bubble': hand('bubble', *[(0, 1)] * 6),
        'coin': art('meso_coin_gold', (12, 12)),
        'plus': art('plus', (15, 15)),
        'glass': art('magnifying_glass', (8, 8)),
        'text': art('text'),
        'text_vertical': turned(art('text'), 'left'),
        'pencil': art('pencil'),
        'lock': art('point_lock', TIP),
        # here the hand moves by a pixel from frame to frame: the arrows move instead
        'vertical': hand('point_vertical_green', (14, 5), (14, 6), (14, 7)),
        'horizontal': hand('point_horizontal_green', (13, 5), (14, 5), (15, 5)),
        'diagonal': hand('point_diagonal_green', (12, 7), (13, 8), (14, 9)),
        'diagonal_2': hand('point_diagonal_2_green', (12, 7), (13, 8), (14, 9)),
        'grab': grab,
        'closed_hand': grab[-1:],
        'open_hand': grab[:1],
        'click': art('point_click', TIP),
        'mirror': turned(point, 'mirror'),
        'up': up,
        'down': turned(up, 'half'),
        'left': turned(up, 'left'),
        'right': turned(up, 'right'),
    }


def main(out):
    get_drawings()
    out = Path(out)
    cursors = out / 'cursors'
    cursors.mkdir(parents=True)
    (out / 'index.theme').write_text(INDEX)
    (out / 'cursor.theme').write_text(CURSOR_THEME)
    made = pointers()
    assert made.keys() == NAMES.keys()
    with tempfile.TemporaryDirectory() as tmp:
        for key, frames in made.items():
            first, *others = NAMES[key].split()
            lines = []
            for nominal, scale in SIZES:
                for k, (im, (x, y), ms) in enumerate(frames):
                    png = Path(tmp) / f'{key}-{nominal}-{k}.png'
                    im.resize((im.width * scale, im.height * scale), Image.Resampling.NEAREST).save(png)
                    lines.append(f'{nominal} {x * scale} {y * scale} {png}' + (f' {ms}' if len(frames) > 1 else ''))
            config = Path(tmp) / (key + '.cfg')
            config.write_text('\n'.join(lines) + '\n')
            subprocess.run(['xcursorgen', str(config), str(cursors / first)], check=True)
            for name in others:
                os.symlink(first, cursors / name)
    print('pointers:', len(made), 'names:', len(list(cursors.iterdir())))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        main(sys.argv[1])
    except (OSError, ValueError) as error:
        sys.exit(f'build.py: {error}')
