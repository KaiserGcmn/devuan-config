"""Paths and small helpers that need no window."""
import html
import os
import subprocess
import sys
import time

from gi.repository import Gio, GLib

STATE = os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'),
                     'quick-settings')
HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
PANEL_CMD = os.path.join(HERE, 'quick-settings')
DWM_DND = '/usr/local/bin/dwm-dnd'
DND_LEVEL = 60


EARLY = {}          # command -> (its process, when it was started)
FRESH = 1.0         # seconds; an older answer is not used, the command is asked again


def english():
    """The environment for a command whose answer is read here: in the language of the user it could not be."""
    return dict(os.environ, LC_ALL='C.UTF-8')


def early(*commands):
    """Start these now. run() takes their results later, so they run side by side while a window is built."""
    forget()
    for argv in map(tuple, commands):
        if argv in EARLY:
            continue
        try:
            EARLY[argv] = (subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=english()),
                           time.monotonic())
        except OSError:         # run() tries again and tells
            pass


def forget():
    """Drop the answers that are too old."""
    for argv, (process, began) in list(EARLY.items()):
        if time.monotonic() - began >= FRESH:
            del EARLY[argv]
            process.kill()
            process.communicate()


def run(argv, timeout=3):
    forget()
    process = EARLY.pop(tuple(argv), (None,))[0]
    if process is None:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=english())
    try:
        answer = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise
    return subprocess.CompletedProcess(argv, process.returncode, *answer)


def out(argv, timeout=3):
    try:
        result = run(argv, timeout)
    except (OSError, subprocess.SubprocessError) as e:
        print('quick-settings: %s' % e, file=sys.stderr)
        return ''
    if result.returncode:
        print('quick-settings: %s: exit %d: %s' % (' '.join(argv), result.returncode, result.stderr.strip()),
              file=sys.stderr)
    return result.stdout


def spawn(argv):
    try:   # GLib reaps the child itself
        GLib.spawn_async(argv, flags=GLib.SpawnFlags.SEARCH_PATH | GLib.SpawnFlags.STDOUT_TO_DEV_NULL)
    except GLib.Error as e:
        print('quick-settings: %s: %s' % (argv[0], e.message), file=sys.stderr)


def run_async(argv, done):
    """Run argv without waiting. done(error) gets None if it worked, else its message."""
    try:
        proc = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_PIPE)
    except GLib.Error as e:
        done(e.message)
        return

    def finished(p, res):
        try:
            _, _, err = p.communicate_utf8_finish(res)
            ok = p.get_successful()
        except GLib.Error as e:
            err, ok = e.message, False
        if not ok:
            print('quick-settings: %s: %s' % (' '.join(argv), (err or '').strip()), file=sys.stderr)
        done(None if ok else (err or '').strip() or '%s failed' % os.path.basename(argv[-2]))
    proc.communicate_utf8_async(None, None, finished)


def save_choice(path, value):
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with open(path, 'w') as f:
            f.write(value + '\n')
    except OSError as e:
        print('quick-settings: %s: %s' % (path, e), file=sys.stderr)


def esc(s):
    return html.escape(s, quote=False)


def dnd_level(bus, done):
    def got(conn, res):
        try:
            done(conn.call_finish(res).unpack()[0])
        except GLib.Error:
            done(0)
    bus.call('org.freedesktop.Notifications', '/org/freedesktop/Notifications', 'org.freedesktop.DBus.Properties',
             'Get', GLib.Variant('(ss)', ('org.dunstproject.cmd0', 'pauseLevel')), GLib.VariantType('(v)'),
             Gio.DBusCallFlags.NO_AUTO_START, 2000, None, got)
