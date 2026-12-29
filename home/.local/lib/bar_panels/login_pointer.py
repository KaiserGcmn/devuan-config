"""Tells the login screen how fast the touchpad and the mouse are here, and which layout the keys have if it
should have the same: it runs before anyone has logged in, as a user that cannot read the home folder.
"pointer" is read by cage-pointer (desktop-patches/cage-pointer), "keyboard" by login-screen."""
import os
import sys

from . import desktop, touchpad

FOLDER = os.environ.get('LOGIN_SCREEN_FOLDER') or '/usr/local/share/login-screen'


def tell():
    pad, now = touchpad.load(), desktop.load()
    if not os.path.isdir(FOLDER):           # another login screen
        return
    store('pointer', 'touchpad %g\nmouse %g%s\n' % (pad['speed'], now['mouse_speed'], ' flat' if now['mouse_flat'] else ''))
    store('keyboard', now['key_login'] and ' '.join(now['key_layout'].rstrip(')').split('(')) + '\n')     # "tr f"


def store(name, text):
    """Without a text (or with an empty line) there is no such file."""
    path = os.path.join(FOLDER, name)
    try:
        if not text or not text.strip():
            if os.path.exists(path):
                os.remove(path)
            return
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
        print('the login screen keeps its %s: %s' % (name, e), file=sys.stderr, flush=True)
