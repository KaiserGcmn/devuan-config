"""Tells the login screen how fast the touchpad and the mouse are here: it runs before anyone has logged
in, as a user that cannot read the home folder. Read by cage-pointer (desktop-patches/cage-pointer)."""
import os
import sys

from . import desktop, touchpad

FOLDER = os.environ.get('LOGIN_SCREEN_FOLDER') or '/usr/local/share/login-screen'


def tell():
    pad, mouse = touchpad.load(), desktop.load()
    text = 'touchpad %g\nmouse %g%s\n' % (pad['speed'], mouse['mouse_speed'], ' flat' if mouse['mouse_flat'] else '')
    path = os.path.join(FOLDER, 'pointer')
    if not os.path.isdir(FOLDER):           # another login screen
        return
    try:
        try:
            with open(path) as f:
                if f.read() == text:
                    return
        except FileNotFoundError:
            pass
        with open(path + '.new', 'w') as f:
            f.write(text)
        os.chmod(path + '.new', 0o644)
        os.replace(path + '.new', path)
    except OSError as e:
        print('the login screen keeps its pointer speed: %s' % e, file=sys.stderr, flush=True)
