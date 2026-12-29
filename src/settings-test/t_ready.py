"""The process that waits and opens panels at once (bar_panels/ready.py), with quick-tray as its keeper."""
import os
import signal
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
ready = lambda: r.until(lambda: os.path.exists(SOCKET), 6)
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
    r.say(ready(), 'quick-tray keeps a process ready')
    waiting = processes('--ready')
    r.say(len(waiting) == 1 and panel() == 0, 'one, and it does not count as an open panel')

    def switches():
        with open('/proc/%d/status' % waiting[0]) as f:
            return sum(int(line.split()[1]) for line in f if 'ctxt_switches' in line)
    time.sleep(0.5)
    fast = '/sys/devices/cpu_core/cpus'
    if os.path.exists(fast):
        with open(fast) as f:
            first, last = f.read().strip().split('-')
        r.say(os.sched_getaffinity(waiting[0]) == set(range(int(first), int(last) + 1)), 'it will run on the fast cores')
    before = switches()
    time.sleep(2)
    r.say(switches() - before < 5, 'it sleeps while it waits: woken %d times in 2 s' % (switches() - before))

    # the Super key went down, or the pointer is on the button: it reads what it needs, and nothing else happens
    children = lambda: subprocess.run(['pgrep', '-P', str(waiting[0])], capture_output=True, text=True).stdout.split()
    hint = 'import sys; sys.path.insert(0, %r); from bar_panels import ready; ready.soon()' % (LIB + '/lib')
    for _ in range(3):
        subprocess.run([sys.executable, '-c', hint], env=r.env)
    time.sleep(1.2)
    r.say(processes('--ready') == waiting and not windows('quick-settings') and panel() == 0 and level() == '0' and not children(),
          'a hint opens nothing and leaves nothing')
    before = switches()
    time.sleep(2)
    r.say(switches() - before < 5, 'and it sleeps again: woken %d times in 2 s' % (switches() - before))

    # every window comes from it, with the class it has when the command makes it itself
    for args in (['quick-settings'], ['quick-settings', 'sound'], ['notif-center'], ['bar-panel', 'time', '1700'],
                 ['bar-panel', 'date', '1500'], ['bar-panel', 'cpu', '1000'], ['bar-panel', 'bat', '1500'], ['settings']):
        ready()
        waiting = processes('--ready')
        command(*args)
        window = shown(args[0])
        owner = r.do('xdotool', 'getwindowpid', window[0]).stdout.strip() if window else None
        good = bool(window) and int(owner) in waiting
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
    r.until(lambda: len(processes('--ready')) == 2)
    ready()
    waiting = [p for p in processes('--ready') if p != owner]
    command('settings', 'sound')
    time.sleep(1)
    r.say(len(waiting) == 1 and windows('settings') == first and [p for p in processes('--ready') if p != owner] == waiting,
          'a second start of the settings uses the open window, and it goes on waiting')
    r.key('alt+2')
    time.sleep(0.5)
    command('settings')
    r.say(r.until(lambda: windows('settings') not in ([], first)) and len(windows('settings')) == 1,
          'from another workspace the window comes there')
    owner = int(r.do('xdotool', 'getwindowpid', shown('settings')[0]).stdout)
    r.say(owner in waiting, 'and the waiting process makes it')
    r.key('Escape')
    r.say(r.until(lambda: not windows('settings') and len(processes('--ready')) == 1), 'after that one is waiting again')
    r.key('alt+1')

    ready()
    waiting = processes('--ready')
    command('quick-settings')
    r.until(lambda: windows('quick-settings'))
    r.until(lambda: len(processes('--ready')) == 2)
    r.say(ready() and set(waiting) < set(processes('--ready')), 'the next one is ready while the panel is open')
    r.say(len(os.sched_getaffinity(waiting[0])) == os.cpu_count() and os.sched_getaffinity(panel()) == os.sched_getaffinity(0),
          'the open one runs on all cores again')
    third = [p for p in processes('--ready') if p not in waiting]
    command('quick-settings')
    r.say(r.until(lambda: not windows('quick-settings') and processes('--ready') == third), 'a second start closes the panel, and it goes on waiting')
    command('quick-settings')
    r.until(lambda: windows('quick-settings'))
    end(panel(), signal.SIGTERM)            # what superkeys does with a swipe
    r.say(r.until(lambda: not windows('quick-settings')), 'a swipe can close it')

    # pressed again and again, faster than the panels can follow
    for i in range(24):
        press('quick-settings')
        time.sleep((i * 37 % 11) / 40)
    time.sleep(1)
    left = windows('quick-settings')
    r.say(len(left) <= 1, 'after 24 quick presses there is one panel or none: %d' % len(left))
    if left:
        command('quick-settings')
    r.say(r.until(lambda: not windows('quick-settings') and not os.path.exists(OPEN)), 'and it closes')
    r.say(r.until(lambda: ready() and len(processes('--ready')) == 1), 'one process waits again, none is left over')

    # what happens when something ends
    waiting = processes('--ready')
    os.kill(waiting[0], signal.SIGKILL)
    command('quick-settings')
    r.say(r.until(lambda: windows('quick-settings')), 'without a waiting process the command opens the panel itself')
    r.key('Escape')
    r.say(r.until(lambda: len(processes('--ready')) == 1 and processes('--ready') != waiting, 8) and ready(), 'and a new one is made')
    command('quick-settings')
    r.until(lambda: windows('quick-settings') and panel())
    end(panel(), signal.SIGKILL)
    r.say(r.until(lambda: not processes('pactl')) and panel() == 0, 'a panel that is killed leaves nothing behind')

    look = r.config + '/appearance/settings.json'
    r.until(lambda: len(processes('--ready')) == 1)
    ready()
    waiting = processes('--ready')
    os.utime(look)
    command('bar-panel', 'date', '1500')
    window = shown('bar-panel')
    r.say(bool(window) and int(r.do('xdotool', 'getwindowpid', window[0]).stdout) not in waiting, 'with other colours it steps aside')
    r.say(r.until(lambda: ready() and processes('--ready') and processes('--ready') != waiting), 'and a new one loads them')
    r.key('Escape')
    r.until(lambda: not windows('bar-panel'))

    ready()
    command('quick-settings')
    r.until(lambda: windows('quick-settings') and len(processes('--ready')) == 2)
    ready()
    tray.terminate()
    r.say(r.until(lambda: len(processes('--ready')) == 1) and bool(windows('quick-settings')), 'when quick-tray ends the waiting one goes too, an open panel stays')
    r.key('Escape')
    r.say(r.until(lambda: not processes('--ready')), 'nothing is left')
    notes.seek(0)
    strange = [line for line in notes if line.strip() and 'Could not connect: No such file' not in line]
    r.say(not strange, 'no other messages: %s' % ''.join(strange)[-1500:])
finally:
    r.close()
