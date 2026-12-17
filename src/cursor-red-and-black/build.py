#!/usr/bin/python3 -I
"""Build the Xcursor theme "red-and-black" from the Windows set.

Usage: build.py <dir with the .cur/.ani files> <output theme dir>
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wincur  # noqa: E402

# Windows file number -> X cursor names (the first one gets the file, the rest are links)
NAMES = {
    1: 'left_ptr default arrow top_left_arrow left_arrow context-menu copy alias link '
       'dnd-copy dnd-link dnd-none wayland-cursor leftbutton middlebutton rightbutton mouse man '
       'boat bogosity box_spiral gobbler gumby heart rtl_logo sailboat shuttle spider star trek umbrella '
       '1081e37283d90000800003c07f3ef6bf 6407b0e94181790501fd1e167b474872 '
       'b66166c04f8c3109214a4fbd64a50fc8 3085a0e285430894940527032f8b26df '
       '640fb0e74195791501fd1ed57b41487f a2a266d0498c3104214a47bd64ab0fc8',
    2: 'help question_arrow whats_this left_ptr_help dnd-ask '
       '5c6cd98b3f3ebcb1f9c7f1c204630408 d9ce0ab605698f320427677b458ad60b',
    3: 'progress left_ptr_watch half-busy 3ecb610c1bf2410f44200f48c40d3599 '
       '00000000000000020006000e7e9ffc3f 08e8e1c95fe2fc01f976f1e063a24ccd',
    4: 'wait watch clock coffee_mug',
    5: 'crosshair cross tcross cross_reverse diamond_cross cell plus color-picker zoom-in zoom-out '
       'target dot dotbox dot_box_mask draped_box iron_cross',
    6: 'text xterm ibeam vertical-text',
    7: 'pencil draft draft_large draft_small spraycan',
    8: 'not-allowed no-drop dnd-no-drop forbidden circle crossed_circle X_cursor x-cursor pirate '
       '03b6e0fcb3499374a867c041f52298f0',
    9: 'ns-resize n-resize s-resize row-resize size_ver v_double_arrow sb_v_double_arrow '
       'double_arrow top_side bottom_side top_tee bottom_tee split_v size-ver '
       '00008160000006810000408080010102 '
       '2870a09082c103050810ffdffffe0204',
    10: 'ew-resize e-resize w-resize col-resize size_hor h_double_arrow sb_h_double_arrow '
        'left_side right_side left_tee right_tee split_h size-hor '
        '028006030e0e7ebffc7f7070c0600140 14fef782d02440884392942c11205230',
    11: 'nwse-resize nw-resize se-resize size_fdiag bd_double_arrow top_left_corner '
        'bottom_right_corner ul_angle lr_angle sizing size-fdiag c7088f0f3e6c8088236ef8e1e3e70000',
    12: 'nesw-resize ne-resize sw-resize size_bdiag fd_double_arrow top_right_corner '
        'bottom_left_corner ur_angle ll_angle size-bdiag fcf1c3c7cd4491d801f1e1c78f100000',
    13: 'move fleur all-scroll all-resize size_all dnd-move grabbing closedhand icon exchange '
        '4498f0e0c1937ffe01fd06f973665830 9081237383d90e509aa00f00170e968f fcf21c00b30f7e3f83fe0dfd12e71cff',
    14: 'up-arrow up_arrow center_ptr sb_up_arrow based_arrow_up',
    15: 'pointer hand hand1 hand2 pointing_hand grab openhand e29285e634086352946a0e7090d73106 '
        '9d800788f1b08800ae810202380a0822 5aca4d189052212118709018842178c0',
}
# Derived cursors: (Windows file number, transform) -> names
DERIVED = {
    (1, 'mirror'): 'right_ptr',
    (14, 'rot180'): 'down-arrow down_arrow sb_down_arrow based_arrow_down',
    (14, 'rot90'): 'left-arrow sb_left_arrow',
    (14, 'rot270'): 'right-arrow right_arrow sb_right_arrow',
}
# Nominal sizes: the native 32 px art is tagged 24 (the session's cursor size) so that
# libXcursor, which rescales to the requested size, draws it 1:1; 48 is a crisp 2x copy.
SIZES = ((24, 1), (48, 2))

# No Inherits: every name any installed theme or the X core cursor font knows is covered,
# so nothing falls back to a black and white cursor.
INDEX = """[Icon Theme]
Name=Red and Black
Comment=Red and Black cursors by yeetboi (rw-designer.com, public domain), converted from the Windows set
"""
# For the x-cursor-theme alternative (/usr/share/icons/default/index.theme)
CURSOR_THEME = """[Icon Theme]
Inherits=red-and-black
"""


def transform(img, xh, yh, how):
    """Return the image and hotspot after a mirror or rotation (square images)."""
    w = img.width
    if how == 'mirror':
        return img.transpose(0), w - 1 - xh, yh                 # FLIP_LEFT_RIGHT
    if how == 'rot180':
        return img.transpose(3), w - 1 - xh, w - 1 - yh         # ROTATE_180
    if how == 'rot90':                                          # counter-clockwise
        return img.transpose(2), yh, w - 1 - xh                 # ROTATE_90
    if how == 'rot270':                                         # clockwise
        return img.transpose(4), w - 1 - yh, xh                 # ROTATE_270
    raise ValueError(how)


def main(src, out):
    src, out = Path(src), Path(out)
    files = {int(p.name.split('-')[0]): p for p in src.iterdir() if p.suffix in ('.cur', '.ani')}
    cursors = out / 'cursors'
    cursors.mkdir(parents=True, exist_ok=True)
    (out / 'index.theme').write_text(INDEX)
    (out / 'cursor.theme').write_text(CURSOR_THEME)
    jobs = [((num, None), names) for num, names in NAMES.items()] + list(DERIVED.items())
    with tempfile.TemporaryDirectory() as tmp:
        for (num, how), names in jobs:
            names = names.split()
            frames = wincur.load(str(files[num]))
            if how:
                frames = [transform(img, xh, yh, how) + (delay,) for img, xh, yh, delay in frames]
            lines = []
            for nominal, scale in SIZES:
                for k, (img, xh, yh, delay) in enumerate(frames):
                    png = Path(tmp) / ('%s-%d-%d.png' % (names[0], nominal, k))
                    img.resize((img.width * scale, img.height * scale), 0).save(png)   # 0 = nearest
                    line = '%d %d %d %s' % (nominal, xh * scale, yh * scale, png)
                    lines.append(line + (' %d' % delay if len(frames) > 1 else ''))
            cfg = Path(tmp) / (names[0] + '.cfg')
            cfg.write_text('\n'.join(lines) + '\n')
            subprocess.run(['xcursorgen', str(cfg), str(cursors / names[0])], check=True)
            for alias in names[1:]:
                link = cursors / alias
                if link.is_symlink() or link.exists():
                    link.unlink()
                os.symlink(names[0], link)
    print('cursors:', len(jobs), 'names:', sum(len(n.split()) for _, n in jobs))


if __name__ == '__main__':
    main(*sys.argv[1:3])
