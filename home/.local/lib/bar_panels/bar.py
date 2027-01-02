"""What opens when a panel of dwm's bar is clicked (2026-12-17).

  bar-panel PANEL [X]    PANEL is the first word of the panel's text in small letters,
                         X the middle of the panel on the screen. dwm gives both
                         (panelcmd in its config.h).

  time          a clock, a stopwatch and a timer; the last two go on while the window is
                closed, and quick-tray rings when the timer ends. Type the length of the
                timer: 25 is minutes, 1:30 min:sec, 1:30:00 h:min:sec (a dot is a colon)
  date          calendar of the month with the plans of the chosen day; the wheel or the arrows
                change the month. A click on the month or the year in the title chooses another one.
                Start typing to add a plan: '14:00 Maths' or only a title. A click on another day
                moves the plan in the form there. quick-tray reminds of the plans (in
                ~/.local/share/bar-panel/plans.json)
  cpu, ram      the programs that use the most CPU or memory, every 2 seconds
  bat           the power page of quick-settings, above the battery (the power button of the
                bar has it too, in its own panel)
  check         what system-check found: every problem with its fix; buttons to check again
                and to mark a kernel message as known or a log message as solved (results in
                ~/.local/state/system-check/state.json, and a file in the runtime directory
                makes the red badge in the bar)

A second click on the same panel closes the window, like a click outside it or Esc.
The window behaviour and the look come from .ui (BarWindow, CSS).
"""
import collections
import concurrent.futures
import datetime
import functools
import json
import math
import os
import re
import sys
import time

NAME = 'local.barpanel.Window'
VIEWS = {'date': 'calendar', 'time': 'clock', 'cpu': 'cpu', 'ram': 'memory', 'bat': 'battery', 'check': 'check'}
ROWS = 8            # programs in the list
READERS = concurrent.futures.ThreadPoolExecutor(4)      # its threads start when they are needed
CHECK_STATE = os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.expanduser('~/.local/state'),
                           'system-check', 'state.json')
CHECK_SHARE = 0.7   # of the screen height the check window may take, then its list scrolls
PRESETS = (1, 5, 10, 25, 45)    # minutes
DAYS = ('Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su')
YEARS = 12          # on one page of the calendar's years
SCRIPTS = re.compile(r'(python|perl|ruby)[\d.]*$|(ba|da|z)?sh$')    # their scripts have names of their own


# ---------------------------------------------------------------- programs
def program(pid, comm):
    """Name that a program's processes share: Floorp has dozens with names like 'Web Content'."""
    try:
        exe = os.path.basename(os.readlink('/proc/%s/exe' % pid)).replace(' (deleted)', '')
    except OSError:     # another user's program
        return comm
    # A script has its own name in comm; some programs are stored as a version number.
    return comm if SCRIPTS.match(exe) or not re.search('[A-Za-z]{2}', exe) else exe


def read_cpu():
    """(busy, all) ticks of the whole processor, counted like slstatus does for the bar."""
    with open('/proc/stat') as f:
        v = [int(x) for x in f.readline().split()[1:8]]
    return sum(v) - v[3] - v[4], sum(v)


def read_ticks():
    """pid -> (start time, name, ticks used so far, pages of memory or None for a thread of the kernel)"""
    result = {}
    for pid in filter(str.isdigit, os.listdir('/proc')):
        try:
            with open('/proc/%s/stat' % pid) as f:
                head, tail = f.read().rsplit(')', 1)
        except OSError:     # it has just ended
            continue
        v = tail.split()
        result[pid] = int(v[19]), head.split('(', 1)[1], int(v[11]) + int(v[12]), int(v[21]) if v[20] != '0' else None
    return result


def read_memory(pid):
    """Bytes of a process. Memory shared by several processes is divided among them."""
    try:
        with open('/proc/%s/smaps_rollup' % pid) as f:
            for line in f:
                if line.startswith('Pss:'):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    try:                    # another user's program: without the shared part
        with open('/proc/%s/statm' % pid) as f:
            _, resident, shared = f.read().split()[:3]
        return (int(resident) - int(shared)) * os.sysconf('SC_PAGE_SIZE')
    except OSError:
        return 0


def memory_used():
    """(used, total) bytes, counted like slstatus (for the bar) and htop."""
    v = {}
    with open('/proc/meminfo') as f:
        for line in f:
            key, value = line.split(':')
            v[key] = int(value.split()[0]) * 1024
    cache = v['Buffers'] + v['Cached'] + v['SReclaimable'] - v['Shmem']
    return v['MemTotal'] - v['MemFree'] - cache, v['MemTotal']


class Programs:
    """CPU use since the last call and memory of the programs that use the most."""
    # The number that the kernel keeps per process may be behind by this much (three counters, each
    # with up to 32 pages per processor not added yet).
    BEHIND = 3 * 32 * (os.cpu_count() or 1)
    names = {}      # (pid, start time, name of the process) -> name of the program; the waiting process fills it

    def __init__(self):
        self.cpu, self.ticks = read_cpu(), read_ticks()

    @classmethod
    def learn(cls, ticks):
        """The names take a while to look up, so those that are known are kept."""
        cls.names = {key: cls.names.get(key) or program(pid, key[2]) for pid, (start, comm, _, pages) in ticks.items()
                     if pages is not None for key in ((pid, start, comm),)}

    def read(self):
        """Look again; returns the CPU percent of the whole processor."""
        (busy0, all0), old = self.cpu, self.ticks
        self.cpu, self.ticks = read_cpu(), read_ticks()
        span = max(1, self.cpu[1] - all0)
        self.learn(self.ticks)
        me = str(os.getpid())
        self.groups = collections.defaultdict(lambda: [[], 0, 0])   # name -> [processes, CPU percent, pages at most]
        for pid, (start, comm, used, pages) in self.ticks.items():
            if pid == me or pages is None:
                continue
            before = old.get(pid)
            g = self.groups[self.names[pid, start, comm]]
            g[0].append(pid)
            g[1] += 100 * (used - before[2] if before and before[0] == start else used) / span
            g[2] += pages + self.BEHIND
        self.sizes = {}     # name -> bytes
        return 100 * (self.cpu[0] - busy0) / span

    def top(self, sort, count):
        """[(name, processes, CPU percent, bytes)] of the programs with the most 'cpu' or 'memory', the
        first one first. The exact memory takes long to read (the kernel goes through every page), so it
        is read only until no other program can come before these."""
        order = (lambda cpu, size: (cpu, size)) if sort == 'cpu' else (lambda cpu, size: (size, cpu))
        page = os.sysconf('SC_PAGE_SIZE')
        most = sorted(((order(cpu, pages * page), name) for name, (_, cpu, pages) in self.groups.items()), reverse=True)
        found = []          # [(order, name)], the first one first
        for i, (limit, name) in enumerate(most):
            if len(found) >= count and found[count - 1][0] >= limit:
                break
            _, cpu, _ = self.groups[name]
            if name not in self.sizes:      # these and the next ones, side by side
                new = [n for _, n in most[i:i + (2 if found else count)] if n not in self.sizes]
                pids = [pid for n in new for pid in self.groups[n][0]]
                read = dict(zip(pids, READERS.map(read_memory, pids)))
                self.sizes.update((n, sum(read[pid] for pid in self.groups[n][0])) for n in new)
            if self.sizes[name]:        # 0: it has just ended
                found.append((order(cpu, self.sizes[name]), name))
                found.sort(reverse=True)
        return [(name, len(self.groups[name][0]), self.groups[name][1], self.sizes[name]) for _, name in found[:count]]


def size_text(n):
    return '%.1f GB' % (n / 2 ** 30) if n >= 2 ** 30 else '%d MB' % round(n / 2 ** 20)


def percent_text(p):
    return '%.1f %%' % p if p < 9.95 else '%d %%' % round(p)


def span_text(seconds):
    seconds = int(seconds)
    if seconds >= 3600:
        return '%d:%02d:%02d' % (seconds // 3600, seconds // 60 % 60, seconds % 60)
    return '%02d:%02d' % (seconds // 60, seconds % 60)


def typed_seconds(text):
    """Seconds of 25 (minutes), 1:30 or 1:30:00; None while it is not complete."""
    parts = text.split(':')
    if len(parts) > 3 or not all(parts):
        return None
    numbers = [int(part) for part in parts]
    if len(numbers) == 1:
        return numbers[0] * 60
    return sum(n * unit for n, unit in zip(reversed(numbers), (1, 60, 3600)))


def read_check():
    """The results of system-check as {'checked', 'checks', 'problems', 'notes'}, or None while there are
    none. Notes are news such as a new kernel release, not faults."""
    try:
        with open(CHECK_STATE) as f:
            data = json.load(f)
        problems = [p for p in data['problems'] if isinstance(p, dict)]
        notes = [p for p in data.get('notes', []) if isinstance(p, dict)]
        checked, checks = data.get('checked'), data.get('checks')
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print('bar-panel: %s: %r' % (CHECK_STATE, e), file=sys.stderr)
        return None
    number = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    return {'checked': number(checked), 'checks': number(checks), 'problems': problems, 'notes': notes}


def when_text(seconds, short=False):
    """'18 Dec 14:05'; with short, only the time of a time today."""
    try:
        when = datetime.datetime.fromtimestamp(seconds)
    except (OverflowError, OSError, ValueError):
        return '?'
    if short and when.date() == datetime.date.today():
        return when.strftime('%H:%M')
    return when.strftime('%-d %b %H:%M')


# ---------------------------------------------------------------- windows
CSS = b"""
.qs label.bp-clock { font-size: 42px; font-weight: 200; color: #e2e4e8; }
button.bp-day { background-color: transparent; background-image: none; border: 1px solid transparent;
  border-radius: 6px; box-shadow: none; text-shadow: none; padding: 0; min-height: 28px; min-width: 32px; }
button.bp-day:hover { background-color: #14181d; }
button.bp-day.bp-picked { background-color: #1c2128; border-color: #3a4045; }
.qs button.bp-day.bp-weekend label { color: #8a959d; }
.qs button.bp-day.bp-other label { color: #434b52; }
button.bp-day.bp-today { background-color: #3760a3; }
button.bp-day.bp-today.bp-picked { border-color: #6baaee; }
.qs button.bp-day.bp-today label { color: #e2e4e8; font-weight: bold; }
.qs box.bp-dot { background-color: transparent; border-radius: 2px; min-width: 4px; min-height: 4px; }
.bp-planned box.bp-dot { background-color: #6baaee; }
.bp-planned.bp-other box.bp-dot { background-color: #434b52; }
.bp-planned.bp-today box.bp-dot { background-color: #e2e4e8; }
.qs button.bp-month { padding: 0; }
.qs button.bp-month label { font-size: 11pt; font-weight: bold; color: #dcdfe3; }
.qs button.bp-month:hover label, .qs button.bp-month.on label { color: #6baaee; }
.qs label.bp-dim { color: #8a959d; font-size: 9pt; }
button.bp-sort { background-image: none; background-color: transparent; border: none; box-shadow: none;
  text-shadow: none; padding: 0; min-height: 0; min-width: 0; }
.qs button.bp-sort label { color: #8a959d; font-size: 9pt; }
.qs button.bp-sort:hover label { color: #dcdfe3; }
.qs button.bp-sort.on label { color: #6baaee; }
button.bp-tab { background-image: none; background-color: transparent; border: none; border-radius: 6px;
  box-shadow: none; text-shadow: none; padding: 6px 0; min-height: 0; min-width: 0; }
button.bp-tab:hover { background-color: rgba(255, 255, 255, 0.04); }
button.bp-tab.on { background-color: #1c2128; }
.qs button.bp-tab label { color: #8a959d; font-size: 9pt; }
.qs button.bp-tab:hover label { color: #dcdfe3; }
.qs button.bp-tab.on label { color: #e2e4e8; }
.qs progressbar trough { background-color: #262c32; background-image: none; border: none; border-radius: 2px;
  min-height: 4px; min-width: 0; }
.qs progressbar progress { background-color: #6baaee; background-image: none; border: none; border-radius: 2px;
  min-height: 4px; min-width: 0; margin: 0; }
.qs button.qs-btn:disabled, .qs button.qs-btn:disabled label { color: #5e6a73; }
.qs button.qs-btn.primary:disabled { background: #1b2026; border-color: #2b3238; }
button.qs-btn.bp-big { padding: 5px 12px; }
button.qs-btn.bp-small { padding: 2px 10px; }
.qs box.bp-mark { background-color: #ff4050; border-radius: 3px; min-width: 6px; min-height: 6px; }
.qs box.bp-mark.note { background-color: #8a959d; }
.qs box.bp-fix { background-color: #13161c; border: 1px solid #2b3238; border-radius: 6px; padding: 6px 8px; }
.qs label.bp-fix { font-size: 9pt; color: #c0c6cb; }
.qs label.bp-raw { font-feature-settings: "calt=0, liga=0"; }
button.qs-btn.bp-preset { padding: 4px 0; min-width: 0; }
button.qs-btn.bp-preset.on { border-color: #6baaee; color: #e2e4e8; }
button.bp-tab, .qs button.bp-tab label, .qs button.bp-sort label, .qs button.bp-month {
  transition: background-color 140ms ease-out, color 140ms ease-out; }
"""


@functools.cache
def make_windows():
    from . import clock, colors, plan_page, ui
    from .common import HERE, esc, spawn
    from gi.repository import Gdk, Gio, GLib, Gtk, Pango
    vertical = Gtk.Orientation.VERTICAL

    class BarPanel(ui.BarWindow):
        def __init__(self, title):
            super().__init__(title)
            self.page = Gtk.Box(orientation=vertical)
            head = self.head_box = ui.margins(Gtk.Box(spacing=8), 12, 18, 12, 18)
            wrap = ui.styled(Gtk.EventBox(), 'qs-head')
            wrap.add(head)
            self.head_left, self.head_right = ui.text_label(''), ui.text_label('', 1.0)
            head.pack_start(self.head_left, True, True, 0)
            head.pack_end(self.head_right, False, False, 0)
            self.page.pack_start(wrap, False, False, 0)
            self.add(self.page)
            self.connect('key-press-event', self.on_key)
            self.connect('destroy', Gtk.main_quit)

        def head(self, title, right=''):
            self.head_left.set_markup("<span foreground='#dcdfe3' weight='bold' size='11264'>%s</span>" % esc(title))
            self.head_right.set_markup("<span foreground='#8a959d'>%s</span>" % esc(right))

        def on_key(self, _w, e):
            if e.keyval == Gdk.KEY_Escape:
                self.leave()
                return True
            return False

    def color(cr, value):
        cr.set_source_rgb(*colors.LOOK.rgb(value))

    def wheel(event, rest):
        """(whole steps down, what is left over) of a scroll event."""
        if event.direction == Gdk.ScrollDirection.SMOOTH:
            rest += event.get_scroll_deltas()[2]
            return int(rest), rest - int(rest)
        return {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(event.direction, 0), 0.0

    class Clock(BarPanel):
        WIDTH = 320
        DIAL = 196
        PAGES = ('clock', 'Clock'), ('stopwatch', 'Stopwatch'), ('timer', 'Timer')

        def __init__(self):
            super().__init__('Clock')
            self.now = datetime.datetime.now()
            self.source, self.scrolled = 0, 0.0
            self.typed = None           # the length being typed
            self.stamp = self.state = None
            self.stack = Gtk.Stack()
            self.pages(self.stack, Gtk.StackTransitionType.CROSSFADE)
            self.page.pack_start(ui.margins(self.stack, 18, 18, 14, 18), False, False, 0)

            self.dial = self.drawing(self.draw_dial)
            self.digits = ui.text_label('', 0.5, 'bp-clock')
            self.add_page('clock', self.dial, self.digits)

            self.stop_digits = ui.text_label('', 0.5, 'bp-clock')
            self.stop_go, self.stop_reset, buttons = self.buttons(self.stopwatch_go, self.stopwatch_reset)
            self.add_page('stopwatch', self.stop_digits, buttons)

            self.timer_digits = ui.text_label('', 0.5, 'bp-clock')
            self.timer_edit = Gtk.EventBox(visible_window=False)
            self.timer_edit.add(self.timer_digits)
            self.timer_bar = Gtk.ProgressBar()      # the time left
            self.timer_edit.connect('button-press-event', lambda _w, e: e.button == 1 and self.type_length(''))
            self.presets = {}
            choice = Gtk.Box(spacing=5, homogeneous=True)
            for minutes in (-1,) + PRESETS + (1,):
                step = len(choice.get_children()) in (0, len(PRESETS) + 1)
                b = ui.styled(Gtk.Button(label=('%+d' if step else '%d') % minutes), 'qs-btn', 'bp-preset')
                b.set_can_focus(False)
                b.set_tooltip_text('One minute %s (mouse wheel)' % ('less' if minutes < 0 else 'more') if step
                                   else '%d min' % minutes)
                b.connect('clicked', lambda *_a, m=minutes, step=step: self.set_minutes(m, step))
                choice.pack_start(b, True, True, 0)
                if not step:
                    self.presets[minutes] = b
            self.timer_line = Gtk.Stack()
            self.timer_line.add_named(choice, 'choice')
            self.timer_ends = ui.text_label('', 0.5, 'bp-dim')
            self.timer_line.add_named(self.timer_ends, 'ends')
            self.timer_hint = ui.text_label('', 0.5, 'bp-dim')
            self.timer_line.add_named(self.timer_hint, 'hint')
            self.timer_go, self.timer_reset, buttons = self.buttons(self.timer_start, self.timer_stop)
            self.add_page('timer', self.timer_edit, self.timer_bar, self.timer_line, buttons)

            tabs = ui.margins(Gtk.Box(homogeneous=True, spacing=4), 0, 18, 14, 18)
            self.tabs = {}
            for name, title in self.PAGES:
                b = ui.styled(Gtk.Button(), 'bp-tab')
                b.add(ui.text_label(title, 0.5))
                b.set_can_focus(False)
                b.connect('clicked', lambda *_a, name=name: self.show_page(name))
                tabs.pack_start(b, True, True, 0)
                self.tabs[name] = b
            self.page.pack_start(tabs, False, False, 0)
            self.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
            self.connect('scroll-event', self.on_scroll)
            self.stack.show_all()

        def start(self, middle):
            self.tick()
            super().start(middle)

        # -------- layout
        def add_page(self, name, *rows):
            box = Gtk.Box(orientation=vertical, spacing=14)
            box.set_valign(Gtk.Align.CENTER)
            for row in rows:
                box.pack_start(row, False, False, 0)
            self.stack.add_named(box, name)

        def drawing(self, draw):
            area = Gtk.DrawingArea()
            area.set_size_request(self.DIAL, self.DIAL)
            area.set_halign(Gtk.Align.CENTER)
            area.connect('draw', draw)
            return area

        def buttons(self, on_go, on_reset):
            box = Gtk.Box(spacing=8, homogeneous=True)
            box.set_halign(Gtk.Align.CENTER)
            go, reset = ui.styled(Gtk.Button(), 'qs-btn', 'bp-big', 'primary'), ui.styled(Gtk.Button(label='Reset'), 'qs-btn', 'bp-big')
            for b, action in ((go, on_go), (reset, on_reset)):
                b.set_size_request(112, -1)
                b.set_can_focus(False)
                b.connect('clicked', lambda *_a, action=action: action())
                box.pack_start(b, True, True, 0)
            return go, reset, box

        # -------- state
        def view(self):
            return 'clock'

        def shown(self):
            return self.stack.get_visible_child_name()

        def show_page(self, name):
            self.typed = None
            self.stack.set_visible_child_name(name)
            self.tick()
            self.fit()

        def load(self):
            """Reads the file again if it changed; quick-tray does that when the timer ends."""
            stamp = os.stat(clock.CLOCK).st_mtime_ns if os.path.exists(clock.CLOCK) else 0
            if stamp != self.stamp:
                self.stamp, self.state = stamp, clock.read_clock()

        def change(self, part, **values):
            self.load()
            self.state[part].update(values)
            clock.write_clock(self.state)
            self.tick()

        def elapsed(self):
            s = self.state['stopwatch']
            return s['before'] + (max(0, time.time() - s['since']) if s['since'] is not None else 0)

        def stopwatch_go(self):
            if self.state['stopwatch']['since'] is None:
                self.change('stopwatch', since=time.time())
            else:
                self.change('stopwatch', since=None, before=self.elapsed())

        def stopwatch_reset(self):
            self.change('stopwatch', since=None, before=0)

        def remaining(self):
            t = self.state['timer']
            return t['left'] if t['end'] is None else max(0, t['end'] - time.time())

        def timer_idle(self):
            t = self.state['timer']
            return t['end'] is None and t['left'] == t['length']

        def type_length(self, text):
            if self.timer_idle():
                self.typed = text
                self.tick()
            return True

        def typed_length(self):
            """Seconds typed, or None if they are no length for a timer."""
            seconds = typed_seconds(self.typed)
            return seconds if seconds and seconds < 24 * 3600 else None

        def timer_start(self):
            if self.typed:
                length = self.typed_length()
                if length:
                    self.typed = None
                    self.change('timer', length=length, left=length, end=time.time() + length)
                return
            self.typed = None
            if self.state['timer']['end'] is None:
                self.change('timer', end=time.time() + self.state['timer']['left'])
            elif self.remaining() > 0:
                self.change('timer', end=None, left=self.remaining())

        def timer_stop(self):
            self.typed = None
            self.change('timer', end=None, left=self.state['timer']['length'])

        def set_minutes(self, minutes, step):
            if self.timer_idle():
                self.typed = None
                if step:
                    minutes += round(self.state['timer']['length'] / 60)
                length = 60 * max(1, min(minutes, 24 * 60 - 1))
                self.change('timer', length=length, left=length)

        # -------- what is shown
        def tick(self):
            if self.source:
                GLib.source_remove(self.source)
            self.now = datetime.datetime.now()
            self.load()
            watch, timer, page = self.state['stopwatch'], self.state['timer'], self.shown()
            left = math.ceil(self.remaining() - 0.02)
            self.head(self.now.strftime('%A, %-d %B %Y'))
            wait = 1002 - self.now.microsecond // 1000      # just after the next full second
            if page == 'clock':
                self.digits.set_markup("%s<span foreground='#8a959d'>%s</span>"
                                       % (self.now.strftime('%H:%M'), self.now.strftime(':%S')))
                self.dial.queue_draw()
            elif page == 'stopwatch':
                spent = self.elapsed()
                self.stop_digits.set_markup("%s<span foreground='#8a959d'>.%d</span>"
                                            % (span_text(spent), spent * 10 % 10))
                self.stop_go.set_label('Pause' if watch['since'] is not None else 'Continue' if spent else 'Start')
                self.stop_reset.set_sensitive(spent > 0)
                if watch['since'] is not None:
                    wait = 100
            else:
                idle = self.timer_idle()
                if not idle:
                    self.typed = None
                typing = self.typed is not None
                if typing:
                    self.timer_digits.set_markup("%s<span foreground='#6baaee'>|</span>" % (
                        self.typed or "<span foreground='#5e6a73'>%s</span>" % span_text(left)))
                    length = self.typed_length() if self.typed else None
                    self.timer_hint.set_text(
                        clock.length_text(length) + ', Enter starts' if length
                        else 'The limit is 23:59:59' if (typed_seconds(self.typed) if self.typed else 0)
                        else '25 = minutes, 1:30 = min:sec')
                else:
                    self.timer_digits.set_text(span_text(left))
                self.timer_go.set_sensitive(not self.typed or bool(length))
                self.timer_edit.set_tooltip_text('Click or type to set a time' if idle and not typing else None)
                self.timer_go.set_label('Pause' if timer['end'] is not None else 'Start' if idle else 'Continue')
                self.timer_reset.set_sensitive(typing or not idle)
                self.timer_line.set_visible_child_name('hint' if typing else 'choice' if idle else 'ends')
                self.timer_ends.set_text(time.strftime('Ends at %H:%M', time.localtime(timer['end']))
                                         if timer['end'] is not None else 'Paused')
                for minutes, b in self.presets.items():
                    ctx = b.get_style_context()
                    (ctx.add_class if minutes * 60 == timer['length'] else ctx.remove_class)('on')
                self.timer_bar.set_fraction(self.remaining() / timer['length'])
                self.timer_bar.set_opacity(0 if idle else 1)        # its place stays
                if timer['end'] is not None and self.remaining() > 0:
                    wait = int(self.remaining() % 1 * 1000) + 5
            for name, title in self.PAGES:
                ctx = self.tabs[name].get_style_context()
                (ctx.add_class if name == page else ctx.remove_class)('on')
                if name != page and name == 'timer' and timer['end'] is not None:
                    title = span_text(left)
                elif name != page and name == 'stopwatch' and watch['since'] is not None:
                    title = span_text(self.elapsed())
                self.tabs[name].get_child().set_text(title)
            self.source = GLib.timeout_add(wait, self.again)

        def again(self):
            self.source = 0
            self.tick()
            return False

        def on_scroll(self, _w, e):
            step, self.scrolled = wheel(e, self.scrolled)
            if step and self.shown() == 'timer':
                self.set_minutes(-step, True)
            return True

        def on_key(self, w, e):
            if self.shown() == 'timer' and self.type_key(e):
                return True
            names = [name for name, _ in self.PAGES]
            step = {Gdk.KEY_Left: -1, Gdk.KEY_Right: 1}.get(e.keyval)
            if step:
                self.show_page(names[(names.index(self.shown()) + step) % len(names)])
            elif e.keyval == Gdk.KEY_space and self.shown() == 'stopwatch':
                self.stopwatch_go()
            elif e.keyval == Gdk.KEY_space and self.shown() == 'timer':
                self.timer_start()
            else:
                return super().on_key(w, e)
            return True

        def type_key(self, e):
            """Keys that type the length of the timer; True if this was one."""
            if not self.timer_idle() or e.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
                return False
            char = chr(Gdk.keyval_to_unicode(e.keyval))
            if char in '0123456789':
                self.type_length(((self.typed or '') + char)[:8])
            elif char in ':.,' and self.typed:
                if self.typed[-1] != ':' and self.typed.count(':') < 2:
                    self.type_length((self.typed + ':')[:8])
            elif e.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                self.timer_start()
            elif self.typed is None:
                return False
            elif e.keyval == Gdk.KEY_BackSpace:
                self.type_length(self.typed[:-1])
            elif e.keyval == Gdk.KEY_Escape:
                self.type_length(None)
            else:
                return False
            return True

        # -------- drawing
        def draw_dial(self, widget, cr):
            """The dial of the bar's time panel, larger."""
            def line(turn, start, end, width, value):
                x, y = math.sin(turn * 2 * math.pi), -math.cos(turn * 2 * math.pi)
                color(cr, value)
                cr.set_line_width(width)
                cr.move_to(x * start, y * start)
                cr.line_to(x * end, y * end)
                cr.stroke()

            r = self.DIAL / 2
            cr.translate(widget.get_allocated_width() / 2, widget.get_allocated_height() / 2)
            cr.set_line_cap(1)      # round
            color(cr, '#13161c')
            cr.arc(0, 0, r - 2, 0, 2 * math.pi)
            cr.close_path()
            cr.fill_preserve()
            color(cr, '#3a4045')
            cr.set_line_width(2)
            cr.stroke()
            for i in range(12):
                line(i / 12, r - (20 if i % 3 == 0 else 16), r - 11, 2, '#dcdfe2' if i % 3 == 0 else '#5e6a73')
            second = self.now.second
            minute = self.now.minute + second / 60
            hour = self.now.hour % 12 + minute / 60
            line(hour / 12, 0, r * 0.50, 5, '#dcdfe2')
            line(minute / 60, 0, r * 0.74, 3, '#dcdfe2')
            line(second / 60, -r * 0.14, r * 0.80, 1.6, '#6baaee')
            color(cr, '#6baaee')
            cr.arc(0, 0, 5, 0, 2 * math.pi)
            cr.fill()
            color(cr, '#13161c')
            cr.arc(0, 0, 2, 0, 2 * math.pi)
            cr.fill()

    class Calendar(BarPanel):
        WIDTH = 320

        def __init__(self):
            super().__init__('Calendar')
            self.today = datetime.date.today()
            self.shown = self.today.replace(day=1)
            self.scrolled = 0.0
            bar = self.head_box     # the month and its arrows are the title
            bar.remove(self.head_left)
            self.titles = {}
            for view in ('months', 'years'):     # no tooltip: it would lie on the first row
                b = ui.styled(Gtk.Button(label=''), 'qs-link', 'bp-month')
                b.set_can_focus(False)
                b.connect('clicked', lambda *_a, view=view: self.show_view(view))
                bar.pack_start(b, False, False, 0)
                self.titles[view] = b
            self.arrows = {}
            for icon, step in (('go-next-symbolic', 1), ('go-previous-symbolic', -1)):
                b = self.arrows[step] = ui.icon_button(icon)
                b.set_can_focus(False)
                b.image.set_pixel_size(18)
                b.connect('clicked', lambda *_a, step=step: self.turn(step))
                bar.pack_end(b, False, False, 0)
            self.back = ui.styled(Gtk.Button(label='Today'), 'qs-link')      # while another day shows
            self.back.set_can_focus(False)
            self.back.get_child().show()
            self.back.set_no_show_all(True)
            self.back.connect('clicked', lambda *_: self.pick(self.today))
            bar.pack_end(self.back, False, False, 0)
            grid = ui.margins(Gtk.Grid(column_homogeneous=True, row_spacing=3), 12, 14, 12, 14)
            for i, day in enumerate(DAYS):
                grid.attach(ui.margins(ui.text_label(day, 0.5, 'bp-dim'), 0, 0, 6, 0), i, 0, 1, 1)
            self.cells = []         # (button, label)
            for i in range(42):     # always six weeks, so the window keeps its height
                b = ui.styled(Gtk.Button(), 'bp-day')
                b.set_can_focus(False)
                b.set_halign(Gtk.Align.CENTER)
                b.connect('clicked', lambda *_a, i=i: self.pick(self.day_of(i)))
                face, label = Gtk.Overlay(), ui.text_label('', 0.5)
                dot = ui.margins(ui.styled(Gtk.Box(), 'bp-dot'), 0, 0, 2, 0)      # this day has a plan
                dot.set_halign(Gtk.Align.CENTER)
                dot.set_valign(Gtk.Align.END)
                face.add(label)
                face.add_overlay(dot)
                face.set_overlay_pass_through(dot, True)
                b.add(face)
                grid.attach(b, i % 7, 1 + i // 7, 1, 1)
                self.cells.append((b, label))
            self.first_year = 0     # of the page of years
            self.views = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=140)
            self.views.add_named(grid, 'days')      # all as high as the days, so nothing moves
            self.months = self.add_choice('months', self.choose_month)
            self.years = self.add_choice('years', self.choose_year)
            self.views.show_all()
            self.page.pack_start(self.views, False, False, 0)
            self.plans = plan_page.Plans(self, self.fill)
            self.page.pack_start(self.plans, False, False, 0)
            self.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
            self.connect('scroll-event', self.on_scroll)
            self.fill()

        def start(self, middle):
            if self.plans.changed_since():
                self.plans.load()
                self.pick(self.today)
            else:
                self.plans.show_day(self.plans.day)     # some of them are over since it was made
            self.new_day()
            GLib.timeout_add_seconds(5, self.new_day)
            super().start(middle)

        def view(self):
            return 'calendar'

        def add_choice(self, view, choose):
            """A page of 12 buttons: the months, or years."""
            grid = ui.margins(Gtk.Grid(column_homogeneous=True, row_homogeneous=True, column_spacing=8,
                                       row_spacing=8), 14, 14, 14, 14)
            buttons = []
            for i in range(12):
                b = ui.styled(Gtk.Button(label=''), 'bp-day')
                b.set_can_focus(False)
                b.set_hexpand(True)
                b.set_vexpand(True)
                b.connect('clicked', lambda *_a, i=i: choose(i))
                grid.attach(b, i % 3, i // 3, 1, 1)
                buttons.append(b)
            self.views.add_named(grid, view)
            return buttons

        def chosen_view(self):
            return self.views.get_visible_child_name()

        def show_view(self, view):
            """The months or years to choose from; the same again goes back to the days."""
            self.views.set_visible_child_name('days' if view == self.chosen_view() else view)
            self.first_year = self.shown.year - 4       # the present one in the second row
            self.fill()

        def choose_month(self, i):
            self.show_view('days')
            self.go(self.shown.replace(month=i + 1))

        def choose_year(self, i):
            year = self.first_year + i
            self.show_view('days')
            self.go(self.shown.replace(year=year))

        def turn(self, step):
            """The arrows and the wheel: the next month, year or page of years."""
            view = self.chosen_view()
            if view == 'years':
                first = self.first_year + step * YEARS
                if first + YEARS > datetime.MINYEAR and first <= datetime.MAXYEAR:
                    self.first_year = first
                    self.fill()
            else:
                self.move_month(step * 12 if view == 'months' else step)

        def go(self, day):
            self.shown = day.replace(day=1)
            self.fill()

        def day_of(self, i):
            """The day in cell i, None before year 1 and after 9999."""
            try:
                return datetime.date.fromordinal(self.shown.toordinal() - self.shown.weekday() + i)
            except ValueError:
                return None

        def pick(self, day):
            if day:
                self.plans.show_day(day)
                self.views.set_visible_child_name('days')
                self.go(day)

        def move_month(self, step):
            n = self.shown.year * 12 + self.shown.month - 1 + step
            if 12 <= n < 9999 * 12:
                self.go(datetime.date(n // 12, n % 12 + 1, 1))

        def new_day(self):
            if self.today != datetime.date.today():
                here = self.shown == self.today.replace(day=1)
                follow = self.plans.day == self.today and not self.plans.form_open()
                self.today = datetime.date.today()
                if follow:
                    self.plans.show_day(self.today)
                self.go(self.today if here else self.shown)
            return True

        def fill(self):
            view = self.chosen_view()
            for name, title in (('months', self.shown.strftime('%B')), ('years', str(self.shown.year))):
                self.titles[name].set_label(title)
                ui.set_class(self.titles[name], 'on', view == name)
            unit = {'days': 'month', 'months': 'year', 'years': '%d years' % YEARS}[view]
            self.arrows[1].set_tooltip_text('Next ' + unit)
            self.arrows[-1].set_tooltip_text('Previous ' + unit)
            self.back.set_visible(self.shown != self.today.replace(day=1) or self.plans.day != self.today)
            for i, button in enumerate(self.months):
                button.set_label(datetime.date(2000, i + 1, 1).strftime('%b'))
                ui.set_class(button, 'bp-today', (self.shown.year, i + 1) == (self.today.year, self.today.month))
                ui.set_class(button, 'bp-picked', i + 1 == self.shown.month)
            for i, button in enumerate(self.years):
                year = self.first_year + i
                exists = datetime.MINYEAR <= year <= datetime.MAXYEAR
                button.set_label(str(year) if exists else '')
                button.set_sensitive(exists)
                ui.set_class(button, 'bp-today', year == self.today.year)
                ui.set_class(button, 'bp-picked', year == self.shown.year)
            for i, (button, label) in enumerate(self.cells):
                day = self.day_of(i)
                label.set_text(str(day.day) if day else '')
                button.set_sensitive(day is not None)
                for name, on in (('bp-today', day == self.today), ('bp-weekend', day and day.weekday() > 4),
                                 ('bp-other', day and day.month != self.shown.month),
                                 ('bp-picked', day == self.plans.day),
                                 ('bp-planned', day and any(plan.on(day) for plan in self.plans.plans))):
                    ui.set_class(button, name, on)

        def on_scroll(self, _w, e):
            step, self.scrolled = wheel(e, self.scrolled)
            if step:
                self.turn(step)
            return True

        def on_key(self, w, e):
            if e.keyval == Gdk.KEY_Escape and self.chosen_view() != 'days':
                self.show_view('days')
                return True
            if self.plans.on_key(e):
                return True
            if self.plans.form_open():      # the text field uses the arrows
                return False
            step = {Gdk.KEY_Left: -1, Gdk.KEY_Page_Up: -1, Gdk.KEY_Right: 1, Gdk.KEY_Page_Down: 1}.get(e.keyval)
            years = {Gdk.KEY_Up: -1, Gdk.KEY_Down: 1}.get(e.keyval)
            if step or years and self.chosen_view() == 'years':
                self.turn(step or years)
            elif years:
                self.move_month(years * 12)
            elif e.keyval == Gdk.KEY_Home:
                self.pick(self.today)
            else:
                return super().on_key(w, e)
            return True

    class Load(BarPanel):
        WIDTH = 392

        def __init__(self):
            super().__init__('Programs')
            self.programs, self.sort, self.cpu = None, 'cpu', 0
            grid = ui.margins(Gtk.Grid(row_spacing=8, column_spacing=14), 12, 18, 14, 18)
            name = ui.text_label('Program', 0.0, 'bp-dim')
            name.set_hexpand(True)
            grid.attach(name, 0, 0, 1, 1)
            self.heads = {}
            for i, (key, title) in enumerate((('cpu', 'CPU'), ('memory', 'Memory'))):
                b = ui.styled(Gtk.Button(), 'bp-sort')
                b.add(ui.text_label(title, 1.0))
                b.set_tooltip_text('Sort by %s' % (title if key == 'cpu' else 'memory'))
                b.set_can_focus(False)
                b.connect('clicked', lambda *_a, key=key: self.sort_by(key))
                grid.attach(b, 1 + i, 0, 1, 1)
                self.heads[key] = b
            self.rows = []
            for i in range(ROWS):
                cells = ui.text_label(' '), ui.text_label('', 1.0), ui.text_label('', 1.0)
                cells[0].set_max_width_chars(1)     # a long name is cut, not the window made wider
                cells[1].set_width_chars(6)
                cells[2].set_width_chars(7)
                for k, cell in enumerate(cells):
                    grid.attach(cell, k, 1 + i, 1, 1)
                self.rows.append(cells)
            self.page.pack_start(grid, False, False, 0)
            # In the folder of these programs it is only the wrapper with the colours.
            if any(os.access(f + '/btm', os.X_OK) for f in os.get_exec_path() if f != HERE):
                link = ui.styled(Gtk.Button(label='Open btm'), 'qs-link')
                link.connect('clicked', lambda *_: (spawn(['urxvt', '-e', 'btm']), self.destroy()))
                foot = ui.margins(Gtk.Box(), 8, 14, 8, 14)
                foot.pack_start(link, False, False, 0)
                wrap = ui.margins(ui.styled(Gtk.EventBox(), 'qs-foot'), 0, 1, 1, 1)
                wrap.add(foot)
                self.page.pack_start(wrap, False, False, 0)

        def start(self, middle, programs, sort):
            self.programs, self.sort = programs, sort
            self.update()
            # The first numbers come from the short time since the click; soon there are better ones.
            GLib.timeout_add(300, lambda: (self.update(), GLib.timeout_add_seconds(2, self.update), False)[2])
            super().start(middle)

        def view(self):
            return self.sort

        def sort_by(self, key):
            self.sort = key
            self.fill()

        def update(self):
            self.cpu = self.programs.read()
            self.fill()
            return True

        def fill(self):
            used, total = memory_used()
            self.head('CPU %d %%' % round(self.cpu) if self.sort == 'cpu'
                      else 'Memory %d %%' % (100 * used // total),
                      '%.1f of %.1f GB' % (used / 2 ** 30, total / 2 ** 30) if self.sort == 'memory' else '')
            for key, b in self.heads.items():
                ctx = b.get_style_context()
                (ctx.add_class if key == self.sort else ctx.remove_class)('on')
            top = self.programs.top(self.sort, ROWS)
            for i, (name, cpu, memory) in enumerate(self.rows):
                if i >= len(top):
                    for cell in (name, cpu, memory):
                        cell.set_text(' ')
                    continue
                title, count, percent, size = top[i]
                name.set_markup("<span foreground='#dcdfe3'>%s</span>%s" % (
                    esc(title), "<span foreground='#8a959d' size='small'>  %d processes</span>" % count
                    if count > 1 else ''))
                for cell, text, key in ((cpu, percent_text(percent), 'cpu'), (memory, size_text(size), 'memory')):
                    cell.set_markup("<span foreground='%s'>%s</span>" % (
                        '#dcdfe3' if key == self.sort else '#8a959d', text))

    class Check(BarPanel):
        """The results of system-check. The list scrolls when the window would be too high."""
        WIDTH = 420

        def __init__(self):
            super().__init__('System check')
            self.running, self.error = False, None
            self.marks = []             # the 'Mark as known' / 'Mark as solved' buttons on the page now
            self.body = Gtk.Box(orientation=vertical)
            self.scroll = Gtk.ScrolledWindow()
            self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            self.scroll.add(self.body)
            self.page.pack_start(self.scroll, False, False, 0)
            self.again = ui.styled(Gtk.Button(label='Check again'), 'qs-btn')
            self.again.set_can_focus(False)
            self.again.connect('clicked', lambda *_: self.run(['system-check', '--now']))
            foot = ui.margins(Gtk.Box(), 9, 14, 9, 14)
            foot.pack_start(self.again, False, False, 0)
            self.foot = ui.margins(ui.styled(Gtk.EventBox(), 'qs-foot'), 0, 1, 1, 1)
            self.foot.add(foot)
            self.page.pack_start(self.foot, False, False, 0)

        def start(self, middle):
            disp = Gdk.Display.get_default()
            _, px, py = disp.get_default_seat().get_pointer().get_position()
            self.limit = int(CHECK_SHARE * disp.get_monitor_at_point(px, py).get_geometry().height)
            self.fill(read_check())
            super().start(middle)

        def view(self):
            return 'check'

        # -------- layout
        def words(self, text, *classes, markup=False):
            """A label that wraps (at any character if a word is too long) instead of widening the window."""
            lab = ui.styled(ui.text_label('', 0.0), *classes)
            if markup:
                lab.set_markup(text)
            else:
                lab.set_text(text)
            lab.set_ellipsize(Pango.EllipsizeMode.NONE)
            lab.set_line_wrap(True)
            lab.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            return lab

        def note(self, text, shade='#8a959d', size='medium'):
            self.body.pack_start(ui.margins(self.words("<span foreground='%s' size='%s'>%s</span>"
                                                       % (shade, size, esc(text)), markup=True),
                                            16, 18, 16, 18), False, False, 0)

        def problem(self, p, line):
            """One problem; line: draw the thin separator below it."""
            title = str(p.get('title') or p.get('id') or 'Problem')
            box = ui.margins(Gtk.Box(orientation=vertical, spacing=6), 12, 18, 12, 18)
            top = Gtk.Box(spacing=9)
            mark = ui.styled(Gtk.Box(), 'bp-mark', *(['note'] if p.get('kind') == 'note' else []))
            mark.set_valign(Gtk.Align.START)    # by the first line of a title that wraps
            mark.set_margin_top(7)
            top.pack_start(mark, False, False, 0)
            top.pack_start(self.words("<span foreground='#dcdfe3' weight='bold'>%s</span>" % esc(title),
                                      markup=True), True, True, 0)
            box.pack_start(top, False, False, 0)
            if isinstance(p.get('since'), (int, float)):
                box.pack_start(self.words('since ' + when_text(p['since']), 'bp-dim'), False, False, 0)
            if p.get('detail'):
                box.pack_start(self.words(str(p['detail']), 'bp-raw'), False, False, 0)
            if p.get('fix'):
                box.pack_start(self.words('Fix', 'bp-dim'), False, False, 0)
                fix = self.words(str(p['fix']), 'bp-fix', 'bp-raw')
                fix.set_selectable(True)
                fix.set_can_focus(False)    # a label that can take the focus starts with its text selected
                fix.connect('button-press-event', lambda w, e: (w.set_can_focus(True), False)[1])    # for Ctrl+C
                well = ui.styled(Gtk.Box(), 'bp-fix')
                well.pack_start(fix, True, True, 0)
                box.pack_start(well, False, False, 0)
            if p.get('can_mark_known') is True and p.get('id'):
                # a kernel message: harmless from now on; a log check: solved, later messages count
                b = ui.styled(Gtk.Button(label='Mark as solved' if p.get('kind') == 'log' else 'Mark as known'),
                              'qs-btn', 'bp-small')
                b.set_can_focus(False)
                b.set_halign(Gtk.Align.START)
                b.connect('clicked', lambda *_: self.run(['system-check', 'known', str(p['id'])], b))
                box.pack_start(b, False, False, 0)
                self.marks.append(b)
            wrap = ui.styled(Gtk.EventBox(), 'qs-head') if line else Gtk.EventBox()
            wrap.add(box)
            return wrap

        def fill(self, state):
            """Shows the results read from state.json (None: there are none yet)."""
            for child in self.body.get_children():
                child.destroy()
            self.marks = []
            if state is None:
                self.head('System check')
                self.note('No results yet.')
            else:
                self.head('System check', 'checked ' + when_text(state['checked'], True) if state['checked'] else '')
                shown = state['problems'] + state['notes']
                if not state['problems']:
                    self.note('All %d checks pass.' % state['checks'] if state['checks'] else 'All checks pass.')
                for i, p in enumerate(shown):
                    self.body.pack_start(self.problem(p, i + 1 < len(shown)), False, False, 0)
            if self.error:
                self.note(self.error, '#e5646e', 'small')
            self.page.show_all()
            # The list is as high as its text at this width, but the window may take only CHECK_SHARE of
            # the screen: the list gets what the head and the foot leave and scrolls if that is not enough.
            # (The scrolled window cannot work out the height of wrapped lines by itself.)
            bars = sum(w.get_preferred_height()[1] for w in (self.head_box.get_parent(), self.foot))
            need = self.body.get_preferred_height_for_width(self.wide() - 2)[1]
            self.scroll.set_min_content_height(min(need, max(120, self.limit - bars - 2)))
            self.scroll.get_vadjustment().set_value(0)
            self.fit()

        # -------- commands
        def run(self, argv, mark=None):
            """Runs system-check without waiting for it, then reads the results again."""
            if self.running:
                return
            self.running, self.error = True, None
            self.again.set_label('Checking…')
            self.again.set_sensitive(False)
            for b in self.marks:
                b.set_sensitive(False)
            if mark:
                mark.set_label('Marking…')
            try:
                proc = Gio.Subprocess.new(argv, Gio.SubprocessFlags.STDOUT_SILENCE
                                          | Gio.SubprocessFlags.STDERR_PIPE)
            except GLib.Error as e:
                self.finished(e.message)
                return

            def ended(p, res):
                try:
                    _, _, err = p.communicate_utf8_finish(res)
                    ok = p.get_successful()
                except GLib.Error as e:
                    err, ok = e.message, False
                lines = (err or '').strip().splitlines()
                self.finished(None if ok else lines[-1] if lines else 'system-check failed')
            proc.communicate_utf8_async(None, None, ended)

        def finished(self, error):
            self.running, self.error = False, error
            self.again.set_label('Check again')
            self.again.set_sensitive(True)
            self.fill(read_check())

    return {'clock': Clock, 'calendar': Calendar, 'cpu': Load, 'memory': Load, 'check': Check}


def main(args):
    """False if there is nothing to open."""
    view = VIEWS.get(args[0]) if args else None
    if view is None:            # a panel without a window, such as DND
        return False
    middle = int(args[1]) if len(args) > 1 else None
    more = [Programs(), view] if view in ('cpu', 'memory') else []    # the first reading, before GTK loads
    from . import plan_page, ui
    if not ui.click_turn(NAME, view):
        return False
    if view == 'battery':
        from .panel import Panel
        return ui.run_window(NAME, Panel, 'power', middle)
    return ui.run_window(NAME, make_windows()[view], middle, *more, sheets=(ui.CSS, CSS, plan_page.CSS))
