"""Night light and do not disturb by the clock, as the settings window has it, and the lid. quick-tray keeps these: one timer that
runs only while there are hours, and for the lid a promise of elogind that ends with this process."""
import json
import os
import subprocess
import sys
import time

from gi.repository import Gio, GLib

from . import desktop
from .common import DWM_DND

# What was done last, so that a new start of quick-tray does not switch on again what you have switched off.
DONE = os.path.join(os.environ.get('XDG_RUNTIME_DIR') or '/tmp', 'desktop-hours-%d' % os.getuid())
LONGEST = 3600          # seconds: the clock or the time zone can be changed while it waits


def inside(hours, hour):
    """hours: [from, to], also over midnight; the same hour twice is the whole day."""
    start, end = hours
    return start <= hour < end if start < end else hour >= start or hour < end


def this_session():
    try:
        with open(os.path.join(os.path.dirname(DONE), 'dwm-session.pid')) as f:
            return f.read().strip()
    except OSError:
        return ''


class Hours:
    def __init__(self):
        self.source = 0
        try:
            with open(DONE) as f:
                self.done = json.load(f)
        except (OSError, ValueError):
            self.done = {}
        session = this_session()
        if self.done.get('session') != session:         # a new X server begins without night light
            self.done.pop('night', None)
            self.done['session'] = session
        self.lid = Lid()
        self.look()

    def look(self, *_):
        """Switch what has to be switched now, then wait for the next hour of the clock that matters."""
        if self.source:
            GLib.source_remove(self.source)
            self.source = 0
        now = desktop.load()
        self.lid.hold(now['lid'] == 'nothing')
        wishes = {name: now[name + '_hours'] for name in ('night', 'quiet') if now[name + '_hours']}
        time.tzset()
        clock = time.localtime()
        before = dict(self.done)
        for name in ('night', 'quiet'):
            on = name in wishes and inside(wishes[name], clock.tm_hour)
            # Only at the edges: between them everybody can switch as they like.
            if name in wishes and on != self.done.get(name, False):
                self.switch(name, on)
            self.done[name] = on
        if self.done != before:
            try:
                with open(DONE, 'w') as f:
                    json.dump(self.done, f)
            except OSError as e:
                print('%s: %s' % (DONE, e.strerror), file=sys.stderr)
        if wishes:
            passed = clock.tm_min * 60 + clock.tm_sec
            self.source = GLib.timeout_add_seconds(min(LONGEST, 3600 - passed) + 1, self.again)

    def again(self):
        self.source = 0
        self.look()
        return False

    @staticmethod
    def switch(name, on):
        try:
            if name == 'night':
                from .devices import night_light
                night_light(on)
            else:
                subprocess.run([DWM_DND, 'on' if on else 'off'], env=dict(os.environ, DWM_DND_DUNSTIFY='true'),
                               stdout=subprocess.DEVNULL, timeout=5)
        except (OSError, subprocess.SubprocessError) as e:
            print('quick-tray: %s by the clock: %s' % (name, e), file=sys.stderr)


def has_lid():
    try:
        with open('/proc/bus/input/devices') as f:
            return 'Name="Lid Switch"' in f.read()
    except OSError:
        return False


class Lid:
    """elogind locks the screen when the lid closes, unless a program of the session asks it not to."""
    handle = None

    def hold(self, on):
        if on == (self.handle is not None):
            return
        if not on:
            os.close(self.handle)
            self.handle = None
            return
        try:
            answer, files = Gio.bus_get_sync(Gio.BusType.SYSTEM, None).call_with_unix_fd_list_sync(
                'org.freedesktop.login1', '/org/freedesktop/login1', 'org.freedesktop.login1.Manager', 'Inhibit',
                GLib.Variant('(ssss)', ('handle-lid-switch', 'Settings', 'Nothing happens when the lid closes', 'block')),
                GLib.VariantType('(h)'), Gio.DBusCallFlags.NONE, 3000, None, None)
            self.handle = files.get(answer.unpack()[0])
        except GLib.Error as e:
            print('quick-tray: the lid: %s' % e.message, file=sys.stderr)
