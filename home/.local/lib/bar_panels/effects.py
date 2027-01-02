"""The effect sounds (2027-01-01): which file each one plays and how loud. dwm-sound plays them; it reads the choices from
~/.config/effect-sounds.conf and knows the same usual sounds (settings-test/t_effects.py compares them).

To choose from: the files in ~/.config/dwm-desktop/sounds. The usual ones are there, and copies of what the user added in the settings window.
"""
import itertools
import os
import re

from gi.repository import Gio, GLib

from . import choices

CONF = os.path.join(choices.CONFIG, 'effect-sounds.conf')
KEPT = os.path.join(choices.CONFIG, 'dwm-desktop', 'sounds')
KINDS = ('.aac', '.aif', '.aiff', '.flac', '.m4a', '.mp3', '.oga', '.ogg', '.opus', '.wav', '.wma')
NONE, USUAL = 'none', '-'
EFFECTS = {             # the usual file and loudness
    'volume': ('Soundleveltest.mp3', 100), 'notification': ('Notificationrecieved.mp3', 100),
    'alert': ('Notificationrecieved.mp3', 100), 'timer': ('Notificationrecieved.mp3', 100),
    'usb-in': ('Usbdeviceconnected.mp3', 80), 'usb-out': ('Usbdevicedisconnected.mp3', 80),
    'charger-in': ('Charging.mp3', 80), 'charger-out': ('NoCharging.mp3', 80)}


def chosen():
    """{effect: [loudness, file, NONE or USUAL]}, all of them."""
    now = {effect: [loud, USUAL] for effect, (_file, loud) in EFFECTS.items()}
    try:
        with open(CONF, encoding='utf-8', errors='replace') as f:
            lines = [line.rstrip('\n').split(' ', 2) for line in f]
    except FileNotFoundError:
        return now
    for effect, loud, file in (line for line in lines if len(line) == 3 and line[0] in EFFECTS):
        if re.fullmatch('100|[1-9][0-9]?', loud):
            now[effect][0] = int(loud)
        if file in (NONE, USUAL) or file.startswith('/'):
            now[effect][1] = file
    return now


def usual(effect):
    return os.path.join(KEPT, EFFECTS[effect][0])


def playing(effect):
    """(loudness, file) as dwm-sound plays it now; the file is None if there is no sound."""
    loud, file = chosen()[effect]
    if file == NONE:
        return loud, None
    return loud, next((path for path in (file, usual(effect)) if path != USUAL and os.access(path, os.R_OK)), None)


def choose(effect, file=None, loud=None):
    """Another file (NONE for no sound) or loudness for this effect."""
    now = chosen()
    if file:
        now[effect][1] = USUAL if file == usual(effect) else file
    if loud:
        now[effect][0] = loud
    write(now)


def write(now):
    lines = ['%s %d %s\n' % (effect, loud, file) for effect, (loud, file) in now.items() if (file, loud) != (USUAL, EFFECTS[effect][1])]
    if lines:
        with open(CONF + '.new', 'w', encoding='utf-8') as f:
            f.writelines(lines)
        os.replace(CONF + '.new', CONF)
    elif os.path.exists(CONF):
        os.remove(CONF)


def title(file):
    return os.path.splitext(os.path.basename(file))[0]


def sounds():
    """All files that can be chosen, by name."""
    found = [e.path for e in os.scandir(KEPT) if e.name.lower().endswith(KINDS) and not e.name.startswith('.') and e.name.isprintable()
             and e.is_file()] if os.path.isdir(KEPT) else []
    return sorted(found, key=lambda file: title(file).casefold())


def removable(file):
    """The usual ones stay: an effect gets its own again when the sound that was chosen for it goes."""
    return os.path.dirname(file) == KEPT and file not in map(usual, EFFECTS)


def users(file):
    """The effects that have this sound."""
    return [effect for effect, choice in chosen().items() if choice[1] == file]


def keep(file, done):
    """Keep a copy of this sound, then done(its file), or done(None) if there is no sound in it."""
    os.makedirs(KEPT, exist_ok=True)
    new = os.path.join(KEPT, '.new')

    def finished(process, result):
        try:
            process.wait_finish(result)
            good = process.get_successful() and seconds(new) > 0
        except GLib.Error:
            good = False
        if good:
            done(settle(new, title(file)))
        else:
            if os.path.exists(new):
                os.remove(new)
            done(None)
    Gio.Subprocess.new(['dwm-sound', '--keep', file, new], Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_SILENCE).wait_async(None, finished)


def seconds(flac):
    """The length, from the head of a FLAC file."""
    with open(flac, 'rb') as f:
        head = int.from_bytes(f.read(26)[18:], 'big')
    return (head & (1 << 36) - 1) / (head >> 44)


def settle(new, name):
    """Give the copy its name. The same sound twice is one."""
    name = re.sub(r'[^\w .()+&-]', '', name).strip(' .')[:40].strip(' .') or 'Sound'
    with open(new, 'rb') as f:
        data = f.read()
    for number in itertools.count(1):
        file = os.path.join(KEPT, '%s%s.flac' % (name, ' %d' % number if number > 1 else ''))
        if not os.path.exists(file):
            os.replace(new, file)
            return file
        with open(file, 'rb') as f:
            if f.read() == data:
                os.remove(new)
                return file


def remove(file):
    """Delete a sound for good. Only the copy: the file it was made from stays. Its effects get their usual sound again."""
    if removable(file) and os.path.exists(file):
        os.remove(file)
    now = chosen()
    for choice in now.values():
        if choice[1] == file:
            choice[1] = USUAL
    write(now)
