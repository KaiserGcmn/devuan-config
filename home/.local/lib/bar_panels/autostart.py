"""Programs that start with the session: the files in ~/.config/autostart, as on every other desktop, so programs that put
themselves there start too. quick-tray runs them once, when the bar is there."""
import os
import re
import sys

from gi.repository import Gio, GLib

from . import choices

FOLDER = os.path.join(choices.CONFIG, 'autostart')
SWITCH = 'X-GNOME-Autostart-enabled'        # what other programs look at too
GROUP = 'Desktop Entry'


def read(path):
    entry = GLib.KeyFile()
    try:
        entry.load_from_file(path, GLib.KeyFileFlags.KEEP_COMMENTS | GLib.KeyFileFlags.KEEP_TRANSLATIONS)
        return entry if entry.get_string(GROUP, 'Exec') else None
    except GLib.Error:
        return None


def truth(entry, key, usual):
    try:
        return entry.get_boolean(GROUP, key)
    except GLib.Error:
        return usual


def text(entry, key):
    try:
        return entry.get_locale_string(GROUP, key, None)
    except GLib.Error:
        return ''


def app_of(path):
    """The program of this file; None if it is not installed, which PyGObject says with a TypeError."""
    try:
        return Gio.DesktopAppInfo.new_from_filename(path)
    except TypeError:
        return None


def entries():
    """[(path, name, command, on)] of those that are for this desktop; on is None if the program is not installed."""
    found = []
    for name in sorted(os.listdir(FOLDER)) if os.path.isdir(FOLDER) else ():
        path = os.path.join(FOLDER, name)
        entry = read(path) if name.endswith('.desktop') else None
        if entry is not None:
            app = app_of(path)
            if app is not None and not app.get_show_in(None):
                continue
            on = None if app is None else not truth(entry, 'Hidden', False) and truth(entry, SWITCH, True)
            found.append((path, text(entry, 'Name') or name[:-len('.desktop')], text(entry, 'Exec'), on))
    return found


def switch(path, on):
    entry = read(path)
    if entry is not None:
        entry.set_boolean(GROUP, SWITCH, on)
        if on and truth(entry, 'Hidden', False):
            entry.set_boolean(GROUP, 'Hidden', False)
        entry.save_to_file(path)


def add_program(app):
    """app: one from the menu. Its own file is copied, without what is only for the menu."""
    entry = read(app.get_filename())
    if entry is None:
        return
    for group in entry.get_groups()[0]:
        if group != GROUP:
            entry.remove_group(group)
    for key in {'Actions', 'DBusActivatable', 'NoDisplay', 'Hidden'} & set(entry.get_keys(GROUP)[0]):
        entry.remove_key(GROUP, key)
    write(entry, os.path.basename(app.get_filename()))


def add_command(words):
    """Anything that can be typed in a terminal. ValueError if it cannot be started."""
    if words.startswith('~/'):          # a shell knows it, the file does not
        words = os.path.expanduser('~') + words[1:]
    try:
        first = GLib.shell_parse_argv(words)[1][0]
    except GLib.Error as e:
        raise ValueError(e.message)
    if not GLib.find_program_in_path(first):
        raise ValueError('There is no program %s' % first)
    entry = GLib.KeyFile()
    for key, value in (('Type', 'Application'), ('Name', os.path.basename(first)), ('Exec', words.replace('%', '%%'))):
        entry.set_string(GROUP, key, value)
    base, number = re.sub(r'[^\w.-]', '-', os.path.basename(first)), 1
    while os.path.exists(os.path.join(FOLDER, 'command-%s-%d.desktop' % (base, number))):
        number += 1
    write(entry, 'command-%s-%d.desktop' % (base, number))


def write(entry, name):
    os.makedirs(FOLDER, exist_ok=True)
    entry.save_to_file(os.path.join(FOLDER, name))


def remove(path):
    os.remove(path)


def run():
    """Once in a session: quick-tray itself may be started again."""
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if not runtime or not os.path.isdir(FOLDER):
        return
    try:
        with open(os.path.join(runtime, 'dwm-session.pid')) as f:
            session = f.read().strip()
    except OSError:                     # no session of dwm-session, such as a test
        return
    mark = os.path.join(runtime, 'autostart-done')
    try:
        with open(mark) as f:
            if f.read().strip() == session:
                return
    except OSError:
        pass
    with open(mark, 'w') as f:
        f.write(session + '\n')
    for path, name, _command, on in entries():
        if not on:
            continue
        try:
            app_of(path).launch([], None)
        except GLib.Error as e:
            print('quick-tray: %s does not start: %s' % (name, e.message), file=sys.stderr)
