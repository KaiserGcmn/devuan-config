"""Processes that have loaded everything and wait, so a panel opens at once (2026-12-24).

Python, GTK, the fonts and the icons need about 0.3 seconds, which was felt at every click. So quick-tray
keeps processes ready (Keeper runs 'quick-settings --ready', which is serve() below). A command such as
quick-settings, notif-center, bar-panel or settings first asks for the window (ask()); superkeys and
quick-tray ask without starting a command. The process then is that window until it closes, and as soon as
the window stands still quick-tray prepares the next one.

That takes 0.4 seconds, so two of them wait (2026-12-29): with one, a key pressed again and again was late or
lost. They stand in a row and only the first answers. quick-tray holds the socket, so what is asked while none
is ready waits there for the next one. To close a panel none is needed.

The windows that are opened most are made already (ui.SPARE), but their start() fills them only when they are
asked for, so they never show anything old. Without a waiting process, or when a file of the package or the
chosen colours are newer than it, the command opens the window by itself, as before.

ask() is called by commands that have just started: import nothing big at the top."""
import gc
import os
import signal
import sys
import time

FOLDER = os.path.dirname(os.path.realpath(__file__))
RUNTIME = os.environ.get('XDG_RUNTIME_DIR') or os.path.expanduser('~/.cache')
SOCKET = os.path.join(RUNTIME, 'bar-panels')
OPEN = os.path.join(RUNTIME, 'bar-panel-open')      # the pid of the panel that is open, and its command
NAMES = ('quick-settings', 'notif-center', 'bar-panel', 'settings')
TOGGLES = 'quick-settings', 'notif-center'          # asked for again, without a page, these close
ANSWER = 0.5            # seconds; it answers within some thousandths, or as soon as one is ready


def ask(name, args=()):
    """Let the waiting process open this window, or close it if it is a panel that is open. False if it cannot."""
    pid = open_panel(name) if name in TOGGLES and not args else None
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
            return True
        except ProcessLookupError:      # it has just closed
            pass
    from _socket import AF_UNIX, SOCK_SEQPACKET, socket     # what the module socket wraps; that takes 10 ms to load
    s = socket(AF_UNIX, SOCK_SEQPACKET)
    try:
        s.settimeout(ANSWER)
        s.connect(SOCKET)
        s.send('\0'.join([FOLDER, os.environ.get('DISPLAY', ''), repr(time.monotonic()), name, *args]).encode())
        return s.recv(8) == b'yes'
    except OSError:
        return False
    finally:
        s.close()


def soon():
    """Quick settings may be asked for in a moment: the Super key went down, or the pointer is on its button.
    What it needs from other commands is asked for now and is there when the key is let go."""
    from _socket import AF_UNIX, SOCK_SEQPACKET, socket
    s = socket(AF_UNIX, SOCK_SEQPACKET)
    try:
        s.setblocking(False)
        s.connect(SOCKET)
        s.send('\0'.join([FOLDER, os.environ.get('DISPLAY', ''), repr(time.monotonic()), 'soon']).encode())
    except OSError:         # none is waiting: it is slower then
        pass
    finally:
        s.close()


# ---------------------------------------------------------------- the panel that is open
def opened():
    with open(OPEN, 'w') as f:
        f.write('%d %s' % (os.getpid(), os.path.basename(sys.argv[0])))


def closed():
    if open_panel() == os.getpid():
        os.remove(OPEN)


def open_panel(name=None):
    """The pid of quick settings, the notification list or a window of the bar, if one is open (and is this one)."""
    try:
        with open(OPEN) as f:
            pid, command = f.read().split()
        pid = int(pid)
        with open('/proc/%d/cmdline' % pid, 'rb') as f:
            program = os.path.basename(b''.join(f.read().split(b'\0')[1:2])).decode()
    except (OSError, ValueError):       # none, or it ended without a word
        return None
    return pid if program in NAMES and name in (None, command) else None


# ---------------------------------------------------------------- the waiting process
def listener():
    """The socket on which the windows are asked for."""
    import socket
    s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    if os.path.exists(SOCKET):      # of a process that ended
        os.remove(SOCKET)
    old = os.umask(0o177)
    s.bind(SOCKET)
    os.umask(old)
    s.listen()
    return s


class Server:
    """fds: from quick-tray, the socket, the end of a pipe that closes when the process before this one is gone
    from the row, and the end that this one closes for the next. Without them it is the only one."""

    def __init__(self, fds=()):
        from .ui import GLib, Gtk
        self.GLib, self.Gtk = GLib, Gtk
        # The other ends are in quick-tray. Programs that a window starts must not get them.
        self.keeper, self.words = os.dup(0), os.dup(1)
        null = os.open(os.devnull, os.O_RDWR)
        os.dup2(null, 0)
        os.dup2(2, 1)
        os.close(null)
        for fd in fds:
            os.set_inheritable(fd, False)
        self.socket, self.turn, self.place = fds or (None, None, None)
        self.age = age()
        self.request = None
        self.watches = [GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, self.keeper, GLib.IOCondition.HUP | GLib.IOCondition.IN,
                                              lambda *_: (os._exit(0), False)[1])]      # quick-tray has ended

    def wait(self):
        """Everything is loaded: stand in the row."""
        if self.turn is None:
            self.listen()           # and not a word: a quick-tray from before an update takes any for a window
        else:
            self.say(b'r')
            self.watches.append(self.GLib.unix_fd_add_full(self.GLib.PRIORITY_DEFAULT, self.turn, self.GLib.IOCondition.HUP,
                                                           self.first))

    def first(self, *_):
        self.watches.pop()          # this one
        os.close(self.turn)
        self.turn = None
        if age() == self.age:
            self.listen()
        else:
            self.close()
            self.Gtk.main_quit()
        return False

    def listen(self):
        import socket
        self.socket = listener() if self.socket is None else socket.socket(fileno=self.socket)
        self.socket.setblocking(False)
        self.watches.append(self.GLib.unix_fd_add_full(self.GLib.PRIORITY_DEFAULT, self.socket.fileno(),
                                                       self.GLib.IOCondition.IN, self.asked))

    def say(self, word):
        """To quick-tray. b'r': it is ready. b'.': its window stands still."""
        try:
            os.write(self.words, word)
        except OSError:         # a new quick-tray, with processes of its own
            pass

    def asked(self, *_):
        try:
            guest = self.socket.accept()[0]
        except BlockingIOError:     # it did not wait
            return True
        with guest:
            guest.settimeout(ANSWER)
            try:
                folder, display, began, name, *args = guest.recv(4096).decode().split('\0')
                # dwm asks too (panels.h) and does not know the folder.
                good = folder in (FOLDER, '') and display == os.environ.get('DISPLAY', '')
                if good and name == 'soon':
                    if time.monotonic() - float(began) < ANSWER:    # else it lay there while none was ready
                        self.soon()
                    return True
                good = good and name in NAMES
                old = age() != self.age
                guest.send(b'yes' if good and not old else b'no')
            except (OSError, ValueError):       # it did not wait for the answer
                return True
        if old:
            self.close()
            self.Gtk.main_quit()
        elif good:
            self.request = float(began), name, args
            self.Gtk.main_quit()
        return True

    def soon(self):
        from . import common, panel, ui
        ui.SPARE[panel.Panel].soon()
        self.GLib.timeout_add(int(common.FRESH * 1000) + 50, lambda: (common.forget(), False)[1])

    def close(self):
        for watch in self.watches:
            self.GLib.source_remove(watch)
        self.watches = []
        if self.place is None:
            os.remove(SOCKET)       # who asks now does it alone
        else:
            os.close(self.place)    # the next one answers from now on
        if isinstance(self.socket, int):
            os.close(self.socket)
        else:
            self.socket.close()


SERVER = None


def taken():
    """This process opens a window now and is not there for others any more."""
    if SERVER and SERVER.watches:
        SERVER.close()


CORES = '/sys/devices/cpu_core/cpus'     # the fast ones, where a processor has two or three kinds; such as 0-5
ALLOWED = []        # the cores of this process before fast_cores()


def fast_cores(wanted):
    """Keep this process on the fast cores, or let it run on all again. On a slow one a panel needs up to
    three times as long to open, and the kernel often wakes a process there."""
    if not wanted:
        if ALLOWED:
            os.sched_setaffinity(0, ALLOWED.pop())
        return
    try:
        with open(CORES) as f:
            ranges = [part.split('-') for part in f.read().strip().split(',')]
    except FileNotFoundError:       # all cores are alike
        return
    allowed = os.sched_getaffinity(0)
    fast = allowed & {cpu for ends in ranges for cpu in range(int(ends[0]), int(ends[-1]) + 1)}
    if fast:
        ALLOWED.append(allowed)
        os.sched_setaffinity(0, fast)


def settled():
    """The window stands still: a good moment to prepare the next process."""
    fast_cores(False)
    if SERVER and SERVER.words is not None:
        SERVER.say(b'.')
        os.close(SERVER.words)
        SERVER.words = None


def age():
    """Changes when a file of this package, the chosen look or the size of the letters does."""
    from . import colors, lettering
    found = []
    for path in [e.path for e in os.scandir(FOLDER) if e.name.endswith('.py')] + [colors.SETTINGS, lettering.XSETTINGS]:
        try:
            found.append((path, os.stat(path).st_mtime_ns))
        except FileNotFoundError:
            pass
    return sorted(found)


def opener(name):
    """The function that opens this window and returns when it is closed; False if there was nothing to open."""
    from . import bar, notifications, panel, settings
    return {'quick-settings': panel.main, 'notif-center': notifications.main, 'bar-panel': bar.main,
            'settings': settings.main}[name]


def prepare():
    """Load everything and make the windows that are opened most. They are filled when they are asked for."""
    from . import bar, notifications, panel, plan_page, settings, ui
    ui.prepare(ui.CSS, bar.CSS, plan_page.CSS, notifications.CSS, settings.CSS)
    windows = bar.make_windows()
    for make in (panel.Panel, notifications.make_panel(), windows['calendar'], windows['clock'], windows['cpu']):
        ui.spare(make)
    bar.Programs.learn(bar.read_ticks())
    ui.OutsideClicks.connect()
    ui.find_bars()
    gc.collect()
    gc.freeze()         # else Python looks through all of this again while a window opens


def later():
    """The settings window too, but only when nothing else is left to do: it is asked for less often."""
    from . import settings, ui
    if SERVER.watches:          # else this process is a window already
        ui.spare(settings.Settings)
    return False


def serve(fds):
    global SERVER
    from .ui import Gdk, GLib
    SERVER = Server(fds)
    from . import appearance, ui      # noqa: F401  (loaded now, for later)
    prepare()
    fast_cores(True)            # until the window stands still
    SERVER.wait()
    GLib.idle_add(later, priority=GLib.PRIORITY_LOW)
    folder = os.path.dirname(os.path.abspath(sys.argv[0]))
    while True:
        ui.Gtk.main()
        if SERVER.request is None:      # it is too old
            return
        (ui.STARTED, name, args), SERVER.request = SERVER.request, None
        sys.argv = [os.path.join(folder, name), *args]
        GLib.set_prgname(name)          # the window class
        Gdk.set_program_class(name.capitalize())
        time.tzset()                    # the time zone may have been changed while it waited
        if opener(name)(args) is not False:
            return


# ---------------------------------------------------------------- in quick-tray
class Keeper:
    """Keeps processes waiting, one behind the other."""
    WAITING = 2
    LONG = 10           # seconds; one that fails sooner is not started again at once

    def __init__(self, command):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib, self.command = Gio, GLib, command
        self.waiting, self.failed = set(), 0
        self.socket = listener()
        self.turn, place = os.pipe()    # closes when the last one in the row is gone from it
        os.close(place)
        self.fill()

    def fill(self):
        """One more if there are too few. It says when it is ready, then the next one is started."""
        if len(self.waiting) < self.WAITING:
            self.start()
        return False

    def start(self):
        turn, place = os.pipe()
        launcher = self.Gio.SubprocessLauncher.new(self.Gio.SubprocessFlags.STDIN_PIPE | self.Gio.SubprocessFlags.STDOUT_PIPE)
        for number, fd in enumerate((os.dup(self.socket.fileno()), os.dup(self.turn), place), 3):
            launcher.take_fd(fd, number)
        try:
            process = launcher.spawnv([*self.command, '--ready', '3', '4', '5'])
        except self.GLib.Error as e:
            print('quick-tray: no panel is kept ready: %s' % e.message, file=sys.stderr)
            os.close(turn)
            self.again()
            return
        finally:
            launcher.close()
        os.close(self.turn)
        self.turn = turn
        self.waiting.add(process)
        process.wait_async(None, self.ended, time.monotonic())
        self.listen(process)

    def listen(self, process):
        process.get_stdout_pipe().read_bytes_async(1, self.GLib.PRIORITY_LOW, None, self.said, process)

    def said(self, pipe, result, process):
        try:
            word = pipe.read_bytes_finish(result).get_data()
        except self.GLib.Error:
            word = None
        if not word:                    # it has ended
            return
        if word == b'.':                # it has become a window that stands still now
            self.waiting.discard(process)
        else:
            self.listen(process)
        self.failed = 0
        self.fill()

    def ended(self, process, result, began):
        process.wait_finish(result)
        if process not in self.waiting:
            return
        self.waiting.discard(process)
        if process.get_successful() or time.monotonic() - began > self.LONG:
            self.failed = 0
            self.fill()
        else:
            self.again()

    def again(self):
        """Later, and less and less often."""
        self.failed += 1
        self.GLib.timeout_add_seconds(min(300, 2 ** self.failed), self.fill)
