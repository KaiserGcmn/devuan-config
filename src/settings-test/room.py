"""A hidden desktop for the settings window: dwm, dunst, a sound server without speakers and a home folder
of its own (the display is the one of ../camera-test). Commands that would reach the real desktop are
stand-ins that only note their call in ~/calls. LIB=/some/folder tries a copy that has bin/ and lib/.
The system bus is the real one: do not click Wi-Fi, Bluetooth, power, the camera or the keyboard light."""
import json
import os
import shutil
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '../camera-test'))
import desk  # noqa: E402

REAL = os.path.expanduser('~')
LIB = os.environ.get('LIB') or REAL + '/.local'
STANDINS = ('pkill', 'dwm-services', 'xrdb', 'pavucontrol', 'nm-connection-editor', 'dwm-wallpaper', 'brightnessctl', 'sudo', 'xdg-open')
START = '''
import sys
sys.argv = sys.argv[1:]; sys.path.insert(0, %r)
from bar_panels import touchpad
def init(self, old=touchpad.Touchpads.__init__):
    old(self); self.ids = self.ids or [99]          # the hidden display has no touchpad
touchpad.Touchpads.__init__ = init


# Tells the test where something is on the screen: it writes "KIND TEXT" to ~/ask and reads ~/answer.
import json, os
from gi.repository import GLib
HOME = os.environ['HOME']


def all_widgets(w):
    yield w
    if hasattr(w, 'forall'):
        found = []
        w.forall(found.append)
        for child in found:
            yield from all_widgets(child)


def look(kind, text):
    from gi.repository import Gtk
    kinds = {'switch': Gtk.Switch, 'scale': Gtk.Scale, 'button': Gtk.Button, 'entry': Gtk.Entry}
    for top in Gtk.Window.list_toplevels():
        if not top.get_mapped():
            continue
        shown = [w for w in all_widgets(top) if w.get_mapped() and w.get_child_visible()]
        if kind == 'texts':
            return [w.get_text() for w in shown if isinstance(w, Gtk.Label)]
        if kind == 'below':             # how much of the page that is seen lies below the end that it can be moved to
            below = 0
            for w in shown:
                if isinstance(w, Gtk.ScrolledWindow):
                    inside = w.get_child().get_child()
                    ends = [c.translate_coordinates(inside, 0, c.get_allocated_height())[1] for c in all_widgets(inside) if c.get_mapped()]
                    below = max([below] + [end - round(w.get_vadjustment().get_upper()) for end in ends])
            return below
        if kind == 'cut':               # texts that have less room than they need, on the page that is seen
            return [w.get_text() for w in shown if isinstance(w, Gtk.Label) and w.get_line_wrap() and (
                w.get_layout().is_ellipsized() or w.get_layout().get_pixel_size()[1] > w.get_allocated_height())]
        if kind == 'short':             # texts whose last line is a single short word
            return [w.get_text() for w in shown if isinstance(w, Gtk.Label) and w.get_line_wrap() and w.get_layout().get_line_count() > 1
                    and len(w.get_text().encode()[w.get_layout().get_line_readonly(w.get_layout().get_line_count() - 1).start_index:]) < 9]
        if kind == 'bare':              # lines with a symbol and a name, and nothing that says what it is
            lines = [w.get_children() for w in shown if isinstance(w, Gtk.Box) and not w.get_ancestor(Gtk.ListBox)]
            inside = [[line[1]] if isinstance(line[1], Gtk.Label) else line[1].get_children() for line in lines
                      if len(line) > 1 and isinstance(line[0], Gtk.Image) and isinstance(line[1], (Gtk.Label, Gtk.Box))]
            return [words[0].get_text() for words in inside if len(words) == 1 and isinstance(words[0], Gtk.Label)]
        for label in shown:
            if kind == 'entry' and isinstance(label, Gtk.Entry) and label.get_placeholder_text() == text:
                return place(top, label) + [label.get_text()]
            if kind == 'tip' and isinstance(label, Gtk.Button) and label.get_tooltip_text() == text:      # one with a picture on it
                return place(top, label)
            if not isinstance(label, Gtk.Label) or label.get_text() != text:
                continue
            if kind == 'text' or kind == 'words' and label.get_ancestor(Gtk.ListBox) is None:      # words: not those in the list at the left
                return place(top, label) + [label.get_text()]
            w = label
            while w is not None:
                if kind == 'row' and (isinstance(w, Gtk.ListBoxRow) or w.get_style_context().has_class('qs-row')):
                    return place(top, w)
                if kind == 'button' and isinstance(w, Gtk.Button):
                    return place(top, w)
                inside = [i for i in all_widgets(w) if isinstance(i, kinds.get(kind, ()))] if kind in ('switch', 'scale') else []
                if inside:
                    return place(top, inside[0]) + [inside[0].get_active() if kind == 'switch' else inside[0].get_value()]
                w = w.get_parent()
    return None


def place(top, w):
    from gi.repository import Gtk
    page = w.get_ancestor(Gtk.ScrolledWindow)
    if page is not None and page.get_child() is not None:
        inside = page.get_child().get_child()
        y = w.translate_coordinates(inside, 0, 0)[1] if inside else 0
        adjustment = page.get_vadjustment()
        adjustment.set_value(min(max(0, y - 200), adjustment.get_upper() - adjustment.get_page_size()))
        page.check_resize()
    x, y = w.translate_coordinates(top, 0, 0)
    ox, oy = top.get_window().get_origin()[1:]
    return [ox + x, oy + y, w.get_allocated_width(), w.get_allocated_height()]


def ask():
    try:
        with open(HOME + '/ask') as f:
            kind, _, text = f.read().partition(' ')
        os.remove(HOME + '/ask')
    except FileNotFoundError:
        return True
    try:
        found = look(kind, text)
    except Exception as e:
        found = repr(e)
    with open(HOME + '/answer.new', 'w') as f:
        json.dump(found, f)
    os.replace(HOME + '/answer.new', HOME + '/answer')
    return True


GLib.timeout_add(20, ask)
exec(compile(open(sys.argv[0]).read(), sys.argv[0], 'exec'))
''' % (LIB + '/lib')


class Room(desk.Desk):
    def __init__(self, number, look=None):
        super().__init__(number)
        self.good = self.wrong = 0
        self.config, state = self.home + '/.config', self.home + '/.local/state'
        os.makedirs(self.config + '/appearance')
        shutil.copytree(REAL + '/.config/dunst', self.config + '/dunst', ignore=lambda _d, names: {'95-settings.conf'} & set(names))
        for name in ('gtk-3.0', 'mimeapps.list'):
            if os.path.exists('%s/.config/%s' % (REAL, name)):
                (shutil.copytree if name == 'gtk-3.0' else shutil.copy)('%s/.config/%s' % (REAL, name), '%s/%s' % (self.config, name))
        chosen = {}
        if os.path.exists(REAL + '/.config/appearance/settings.json'):
            with open(REAL + '/.config/appearance/settings.json') as f:
                chosen = json.load(f)
        self.write('.config/appearance/settings.json', dict(chosen, **(look or {})))
        if os.path.exists(REAL + '/.local/state/system-check'):
            shutil.copytree(REAL + '/.local/state/system-check', state + '/system-check')
        self.write('.local/state/notification-center/history.json', [{'app': 'Ferdium'}, {'app': 'Discord (beta)'}])
        os.remove(self.home + '/bin/pactl')         # for the camera tests
        for name in STANDINS:
            with open('%s/bin/%s' % (self.home, name), 'w') as f:
                f.write('#!/bin/sh\necho "%s $*" >>%s/calls\n' % (name, self.home))
                if name == 'dwm-services':
                    f.write('[ $# = 0 ] && printf "dunst running 1 2 min\\nslstatus ended - 3 s\\nwallpaper       not needed       -  3 s\\nspoofdpi missing - 3 s\\n"; true\n')
            os.chmod('%s/bin/%s' % (self.home, name), 0o755)
        self.env.update(XDG_CONFIG_HOME=self.config, LOGIN_SCREEN_FOLDER=self.home, PYTHONDONTWRITEBYTECODE='1',
                        PATH='%s/bin:%s/bin:%s/.local/bin:/usr/local/bin:/usr/bin:/bin' % (self.home, LIB, REAL))
        shutil.copy(os.environ.get('BASHRC') or REAL + '/.bashrc', self.home + '/.bashrc')     # the page Terminal is there only with it
        shutil.copy(HERE + '/xrandr.py', self.home + '/bin/xrandr')
        os.chmod(self.home + '/bin/xrandr', 0o755)
        with open(self.home + '/start.py', 'w') as f:
            f.write(START)
        self.errors = open(self.home + '/errors', 'w')
        self.start([REAL + '/.local/bin/dunst'], stderr=self.errors)
        # Asked before it is up, D-Bus would start a second one.
        self.until(lambda: 'true' in self.do('gdbus', 'call', '--session', '--dest', 'org.freedesktop.DBus', '--object-path', '/',
                                             '--method', 'org.freedesktop.DBus.NameHasOwner', 'org.freedesktop.Notifications').stdout)

    def write(self, name, data):
        os.makedirs(os.path.dirname('%s/%s' % (self.home, name)), exist_ok=True)
        with open('%s/%s' % (self.home, name), 'w') as f:
            json.dump(data, f)

    def read(self, name):
        try:
            with open('%s/%s' % (self.home, name)) as f:
                return f.read()
        except FileNotFoundError:
            return ''

    def chosen(self):
        return json.loads(self.read('.config/desktop.json') or '{}')

    def program(self, name, *words):
        return self.start(['/usr/bin/python3', self.home + '/start.py', '%s/bin/%s' % (LIB, name), *words], stderr=self.errors)

    def windows(self, name='settings'):
        while True:
            found = self.do('xdotool', 'search', '--onlyvisible', '--class', '^%s$' % name)
            if 'BadWindow' not in found.stderr:     # a window went away while it looked: it gives up then
                return found.stdout.split()

    def bar(self):
        """Where dwm's bar with the tags starts: right of 0 when the two buttons, or the place kept for them, are before it."""
        for w in self.do('xdotool', 'search', '--onlyvisible', '--class', '^dwm$').stdout.split():
            about = dict(line.split('=') for line in self.do('xdotool', 'getwindowgeometry', '--shell', w).stdout.split() if '=' in line)
            if int(about.get('HEIGHT', 0)) < 60:
                return int(about['X'])
        return None

    def side(self, x):
        """A place in a panel that opens over the two buttons, given as if it opened at the right end of the bar."""
        return 1920 - x if self.bar() else x

    def until(self, test, seconds=8):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if test():
                return True
            time.sleep(0.05)
        return False

    def page(self, name):
        p = self.program('settings', name)
        self.until(self.windows)
        time.sleep(0.9)
        return p

    def ask(self, kind, text=''):
        with open(self.home + '/ask.new', 'w') as f:
            f.write('%s %s' % (kind, text))
        os.replace(self.home + '/ask.new', self.home + '/ask')
        self.until(lambda: os.path.exists(self.home + '/answer'), 4)
        answer = json.loads(self.read('answer') or 'null')
        if answer is not None or os.path.exists(self.home + '/answer'):
            os.remove(self.home + '/answer')
        return answer

    def texts(self):
        return self.ask('texts') or []

    def shows(self, text):
        return self.until(lambda: any(text in t for t in self.texts()), 4)

    def press(self, kind, text, share=0.5):
        """A real click on the row, button, switch, scale or entry with this text. False if it is not there."""
        first = self.ask(kind, text)            # this scrolls to it
        time.sleep(0.15)
        spot = self.ask(kind, text) if isinstance(first, list) else None
        if not isinstance(spot, list):
            print('BAD no %s "%s": %s' % (kind, text, first))
            return False
        x, y, width, height = spot[:4]
        if kind == 'row':                       # an open row has buttons further down
            height = min(height, 40)
        self.click(x + width * share, y + height / 2)
        time.sleep(0.3)
        return True

    def value(self, kind, text):
        spot = self.ask(kind, text)
        return spot[4] if isinstance(spot, list) else None

    def picture(self, name):
        """The settings window, 1000x900 in the middle of the screen; a place in it is a place for tap()."""
        image = self.screen(name).crop((460, 150, 1460, 1050))
        if os.environ.get('SHOTS'):
            image.save('%s/%s.png' % (os.environ['SHOTS'], name))
        return image

    def tap(self, x, y):
        self.click(460 + x, 150 + y)
        time.sleep(0.25)

    def beside(self, text, x, y):
        """A click at x of the window, y below the upper edge of this text; the page scrolls to it."""
        self.ask('words', text)
        time.sleep(0.15)
        self.click(460 + x, self.ask('words', text)[1] + y)
        time.sleep(0.25)

    def say(self, good, text):
        print('ok ' if good else 'BAD', text, flush=True)

    def close(self):
        messages = self.read('errors')
        if messages:
            print('BAD messages:', messages)
        for p in reversed(self.running):
            p.terminate()
        for p in self.running:
            p.wait(10)
        for _ in range(20):         # what the bus had started (gvfsd-metadata) ends a moment later, and still writes
            shutil.rmtree(self.home, ignore_errors=True)
            if not os.path.exists(self.home):
                return
            time.sleep(0.05)
        shutil.rmtree(self.home)
