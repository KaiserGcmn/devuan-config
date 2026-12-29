"""The processes that wait and open panels at once (bar_panels/ready.py), with quick-tray as their keeper."""
import os
import select
import signal
import socket
import subprocess
import sys
import time

import room

LIB = room.LIB
r = room.Room(267)
r.env['DBUS_SYSTEM_BUS_ADDRESS'] = 'unix:path=/nonexistent'     # quick-tray must not become the pairing agent here
BIN = LIB + '/bin/'
notes = open(r.home + '/notes', 'w+')      # what they say; without the system bus there is no NetworkManager and so on
SOCKET = r.env['XDG_RUNTIME_DIR'] + '/bar-panels'
OPEN = r.env['XDG_RUNTIME_DIR'] + '/bar-panel-open'
FAST = '/sys/devices/cpu_core/cpus'
level = lambda: r.do('dunstctl', 'get-pause-level').stdout.strip()


def press(*args):
    return subprocess.Popen([BIN + args[0], *args[1:]], env=r.env, stderr=notes)


def command(*args):
    p = press(*args)
    try:
        p.wait(1)
    except subprocess.TimeoutExpired:       # no process was ready: it is the window itself
        pass


def processes(word):
    """The processes of this test with this word in their command."""
    found = []
    for pid in filter(str.isdigit, os.listdir('/proc')):
        try:
            with open('/proc/%s/cmdline' % pid, 'rb') as f:
                line = f.read().replace(b'\0', b' ').decode()
            if word in line:
                with open('/proc/%s/environ' % pid, 'rb') as f:
                    if ('DISPLAY=%s\0' % r.env['DISPLAY']).encode() in f.read():
                        found.append(int(pid))
        except OSError:
            pass
    return found


def row():
    """The processes that wait, the first one first; not those that have become a window."""
    age = lambda pid: int(open('/proc/%d/stat' % pid).read().rsplit(')', 1)[1].split()[19])
    owners = {int(r.do('xdotool', 'getwindowpid', w).stdout or 0) for name in ('quick-settings', 'notif-center', 'bar-panel', 'settings')
              for w in windows(name)}
    try:
        return sorted(set(processes('--ready')) - owners, key=age)
    except OSError:             # one ended meanwhile
        return row()


def answers():
    """Does the first one answer? A name that it does not know changes nothing."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with s:
        s.settimeout(0.5)
        try:
            s.connect(SOCKET)
            s.send('\0'.join(['', r.env['DISPLAY'], repr(time.monotonic()), 'nothing']).encode())
            return s.recv(8) == b'no'
        except OSError:
            return False


def ready():
    """Two wait and have loaded everything: that is when they keep to the fast cores."""
    loaded = lambda pid: not os.path.exists(FAST) or len(os.sched_getaffinity(pid)) < os.cpu_count()
    return r.until(lambda: len(row()) == 2 and all(map(loaded, row())) and answers(), 6)


def windows(name):
    """Without the buttons of quick-tray, which have the class of quick settings."""
    return [w for w in r.windows(name) if r.do('xdotool', 'getwindowpid', w).stdout.strip() != str(tray.pid)]


def shown(name):
    r.until(lambda: windows(name))
    return windows(name)


def end(pid, how):
    if pid > 0:             # 0 would be this test and all it started
        os.kill(pid, how)


def panel():
    """The pid of the open panel as superkeys sees it."""
    code = 'import sys; sys.path.insert(0, %r); from bar_panels import ready; print(ready.open_panel() or 0)' % (LIB + '/lib')
    return int(subprocess.run([sys.executable, '-c', code], env=r.env, capture_output=True, text=True).stdout)


try:
    r.until(lambda: r.do('dunstctl', 'is-paused').stdout.strip() == 'false')
    tray = r.start([BIN + 'quick-tray'], stderr=notes)
    r.say(ready(), 'quick-tray keeps processes ready')
    waiting = row()
    r.say(len(waiting) == 2 and panel() == 0, 'two, and they do not count as an open panel')

    def switches():
        return sum(int(line.split()[1]) for pid in waiting for line in open('/proc/%d/status' % pid) if 'ctxt_switches' in line)
    time.sleep(0.5)
    if os.path.exists(FAST):
        with open(FAST) as f:
            first, last = f.read().strip().split('-')
        r.say(os.sched_getaffinity(waiting[0]) == set(range(int(first), int(last) + 1)), 'it will run on the fast cores')
    before = switches()
    time.sleep(2)
    r.say(switches() - before < 8, 'they sleep while they wait: woken %d times in 2 s' % (switches() - before))

    # the Super key went down, or the pointer is on the button: it reads what it needs, and nothing else happens
    children = lambda: subprocess.run(['pgrep', '-P', str(waiting[0])], capture_output=True, text=True).stdout.split()
    hint = 'import sys; sys.path.insert(0, %r); from bar_panels import ready; ready.soon()' % (LIB + '/lib')
    for _ in range(3):
        subprocess.run([sys.executable, '-c', hint], env=r.env)
    time.sleep(1.2)
    r.say(row() == waiting and not windows('quick-settings') and panel() == 0 and level() == '0' and not children(),
          'a hint opens nothing and leaves nothing')
    before = switches()
    time.sleep(2)
    r.say(switches() - before < 8, 'and they sleep again: woken %d times in 2 s' % (switches() - before))

    # every window comes from it, with the class it has when the command makes it itself
    for args in (['quick-settings'], ['quick-settings', 'sound'], ['notif-center'], ['bar-panel', 'time', '1700'],
                 ['bar-panel', 'date', '1500'], ['bar-panel', 'cpu', '1000'], ['bar-panel', 'bat', '1500'], ['settings']):
        ready()
        waiting = row()
        command(*args)
        window = shown(args[0])
        owner = r.do('xdotool', 'getwindowpid', window[0]).stdout.strip() if window else None
        good = bool(window) and int(owner) == waiting[0]
        if args[0] != 'settings':
            good = good and panel() == int(owner)
        if args[0] == 'notif-center':
            good = good and level() == '50'
        found = r.do('xprop', '-id', window[0], 'WM_CLASS').stdout.split('=')[-1].strip() if window else ''
        good = good and found == '"%s", "%s"' % (args[0], args[0].capitalize())
        r.key('Escape')
        good = good and r.until(lambda: not windows(args[0]) and not os.path.exists(OPEN))
        r.say(good, '%s: %s' % (' '.join(args), found))
    r.say(r.until(lambda: level() == '0'), 'notifications pop up again after their panel is closed')

    # a second start of the settings brings the open window; the waiting process is not used up by that
    command('settings')
    first = shown('settings')
    owner = int(r.do('xdotool', 'getwindowpid', first[0]).stdout) if first else 0
    ready()
    waiting = row()
    command('settings', 'sound')
    time.sleep(1)
    r.say(len(waiting) == 2 and windows('settings') == first and row() == waiting,
          'a second start of the settings uses the open window, and they go on waiting')
    r.key('alt+2')
    time.sleep(0.5)
    command('settings')
    r.say(r.until(lambda: windows('settings') not in ([], first)) and len(windows('settings')) == 1,
          'from another workspace the window comes there')
    owner = int(r.do('xdotool', 'getwindowpid', shown('settings')[0]).stdout)
    r.say(owner == waiting[0], 'and a waiting process makes it')
    # Super+I
    ready()
    waiting = row()
    command('settings', 'toggle')
    r.say(r.until(lambda: not windows('settings')) and row() == waiting, 'Super+I closes it, and they go on waiting')
    command('settings', 'toggle')
    first = shown('settings')
    r.key('alt+1')
    time.sleep(0.5)
    command('settings', 'toggle')
    r.say(bool(first) and r.until(lambda: windows('settings') not in ([], first)) and len(windows('settings')) == 1,
          'opens it again, and brings it from another workspace')
    command('settings', 'toggle')
    r.say(r.until(lambda: not windows('settings') and len(processes('--ready')) == 2), 'after that two are waiting again')

    ready()
    waiting = row()
    command('quick-settings')
    r.until(lambda: windows('quick-settings'))
    r.say(ready() and row()[0] == waiting[1], 'the next one is ready while the panel is open, the second is the first now')
    r.say(len(os.sched_getaffinity(waiting[0])) == os.cpu_count() and os.sched_getaffinity(panel()) == os.sched_getaffinity(0),
          'the open one runs on all cores again')
    others = row()
    command('quick-settings')
    r.say(r.until(lambda: not windows('quick-settings') and row() == others == processes('--ready')), 'a second start closes the panel, and they go on waiting')
    command('quick-settings')
    r.until(lambda: windows('quick-settings'))
    end(panel(), signal.SIGTERM)            # what superkeys does with a swipe
    r.say(r.until(lambda: not windows('quick-settings')), 'a swipe can close it')

    # two different panels, one right after the other: a waiting process makes each of them
    ready()
    waiting = row()
    command('quick-settings')
    r.until(lambda: panel() == waiting[0])
    command('notif-center')
    window = shown('notif-center')
    r.say(bool(window) and int(r.do('xdotool', 'getwindowpid', window[0]).stdout) == waiting[1], 'the second waiting process makes the next panel')
    # both are used: a third one comes from the process that is being prepared, if it is ready soon enough
    command('bar-panel', 'date', '1500')
    r.say(len(shown('bar-panel')) == 1, 'and a third one opens too')
    for _ in range(3):
        r.key('Escape')
        time.sleep(0.2)
    r.say(r.until(lambda: not os.path.exists(OPEN) and level() == '0') and ready() and len(processes('--ready')) == 2, 'after that two wait again')

    # pressed again and again, faster than the panels can follow
    presses = []
    for i in range(24):
        presses.append(press('quick-settings'))
        time.sleep((i * 37 % 11) / 40)
    r.until(lambda: all(p.poll() is not None or p.pid == panel() for p in presses))
    time.sleep(1)
    left = windows('quick-settings')
    r.say(len(left) <= 1, 'after 24 quick presses there is one panel or none: %d' % len(left))
    if left:
        command('quick-settings')
    r.say(r.until(lambda: not windows('quick-settings') and not os.path.exists(OPEN)), 'and it closes')
    r.say(ready() and len(processes('--ready')) == 2, 'two processes wait again, none is left over')

    # what happens when something ends
    waiting = row()
    os.kill(waiting[0], signal.SIGKILL)
    command('quick-settings')
    window = shown('quick-settings')
    r.say(bool(window) and int(r.do('xdotool', 'getwindowpid', window[0]).stdout) == waiting[1], 'when the first one is killed the second answers')
    r.key('Escape')
    r.say(ready() and not set(waiting) & set(row()), 'and new ones are made')
    for pid in row():
        os.kill(pid, signal.SIGKILL)
    command('quick-settings')
    r.say(r.until(lambda: windows('quick-settings')), 'without a waiting process the panel opens too')
    r.key('Escape')
    r.say(r.until(lambda: not windows('quick-settings')) and ready(), 'and new ones are made')
    command('quick-settings')
    r.until(lambda: windows('quick-settings') and panel())
    end(panel(), signal.SIGKILL)
    r.say(r.until(lambda: not processes('pactl')) and panel() == 0, 'a panel that is killed leaves nothing behind')

    look = r.config + '/appearance/settings.json'
    ready()
    waiting = row()
    os.utime(look)
    command('bar-panel', 'date', '1500')
    window = shown('bar-panel')
    r.say(bool(window) and int(r.do('xdotool', 'getwindowpid', window[0]).stdout) not in waiting, 'with other colours they step aside')
    r.say(ready() and not set(waiting) & set(row()), 'and new ones load them')
    r.key('Escape')
    r.until(lambda: not windows('bar-panel'))

    ready()
    command('quick-settings')
    r.until(lambda: windows('quick-settings'))
    ready()
    tray.terminate()
    r.say(r.until(lambda: not row()) and bool(windows('quick-settings')), 'when quick-tray ends the waiting ones go too, an open panel stays')
    r.key('Escape')
    r.say(r.until(lambda: not processes('--ready')), 'nothing is left')

    # a quick-tray from before an update of these files knows one waiting process, and takes any word for a window
    alone = subprocess.Popen([BIN + 'quick-settings', '--ready'], env=r.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=notes)
    r.until(answers)
    r.say(answers() and not select.select([alone.stdout], [], [], 0.5)[0], 'alone it waits too, and says nothing yet')
    command('quick-settings')
    r.say(bool(shown('quick-settings')) and bool(select.select([alone.stdout], [], [], 2)[0]), 'it says a word when its window stands')
    command('quick-settings')
    r.say(r.until(lambda: alone.poll() is not None) and not processes('--ready'), 'and ends with it')
    notes.seek(0)
    strange = [line for line in notes if line.strip() and 'Could not connect: No such file' not in line]
    r.say(not strange, 'no other messages: %s' % ''.join(strange)[-1500:])
finally:
    r.close()
