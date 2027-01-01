"""dwm-restart and dwm-session: a new dwm takes the place of the running one and the windows stay; a broken one is not
used, one that stops later is given up for the one from before; quitting still ends the session.
SESSION=/file and RESTART=/file try other versions of the two."""
import os
import re
import shutil
import signal
import subprocess
import time

import room

SESSION, RESTART = os.environ.get('SESSION') or '/usr/local/bin/dwm-session', os.environ.get('RESTART') or '/usr/local/bin/dwm-restart'
GOOD = os.environ.get('DWM') or '/usr/local/bin/dwm'
r = room.Room(300)
r.env.pop('XDG_STATE_HOME', None)
DWM, STATE = r.home + '/installed/dwm', r.home + '/.local/state/dwm-session'


def copy(path, name):
    """A program of this test: with the dwm that is "installed" here, and without the real keyring."""
    with open(path) as f:
        text = f.read().replace('/usr/local/bin/dwm\n', DWM + '\n').replace("'/usr/local/bin/dwm'", repr(DWM)).replace(
            '/usr/local/bin/dwm new', DWM + ' new').replace('-x /usr/bin/gnome-keyring-daemon', '-x /nonexistent')
    with open(r.home + '/' + name, 'w') as f:
        f.write(text)
    os.chmod(r.home + '/' + name, 0o755)
    return r.home + '/' + name


def install(text=None, more=b''):
    """A dwm of its own contents each time, or a script in its place."""
    with open(DWM + '.new', 'wb') as f:
        f.write(text.encode() if text else open(GOOD, 'rb').read() + more)
    os.chmod(DWM + '.new', 0o755)
    os.replace(DWM + '.new', DWM)


def children(pid):
    with open('/proc/%d/task/%d/children' % (pid, pid)) as f:
        return [int(p) for p in f.read().split()]


def name(pid):
    try:
        with open('/proc/%d/comm' % pid) as f:
            return f.read().strip()
    except OSError:
        return ''


dwm = lambda: next((p for p in children(session.pid) if name(p) == 'dwm'), None) if session.poll() is None else None
up = lambda: 'window id' in r.do('xprop', '-root', '_NET_SUPPORTING_WM_CHECK').stdout and bool(r.do('xdotool', 'search', '--onlyvisible', '--class', '^dwm$').stdout)
calls = lambda: [line for line in r.read('calls').splitlines() if line.startswith('notify-send')]


def again(*words):
    p = subprocess.run([restart, *words], env=r.env, capture_output=True, text=True, timeout=30)
    r.until(up)
    time.sleep(0.3)
    return p.returncode, (p.stdout + p.stderr).strip()


def windows():
    """Tags, floating or not, and the layout of every workspace, and the places of the windows that are seen."""
    found = {}
    for n in 'abcd':
        w = r.do('xdotool', 'search', '--name', '^win-%s$' % n).stdout.split()[0]
        x, y, wide, high = (int(v) for v in re.findall(r'(?:X|Y|WIDTH|HEIGHT)=(-?\d+)', r.do('xdotool', 'getwindowgeometry', '--shell', w).stdout))
        found[n] = r.do('xprop', '-id', w, '-notype', '_DWM_RECOVER').stdout.split('=')[1].split(',')[:3], wide, high, (x, y) if x >= 0 else None
    name = lambda: r.do('xdotool', 'getwindowname', r.do('xdotool', 'getwindowfocus').stdout.strip()).stdout.strip()
    here, order = name(), []
    for n in (2, 1):                    # MONO on 2: which one is in front
        r.key('alt+%d' % n)
        order.append(name())
    return found, r.do('xprop', '-root', '_DWM_RECOVER_VIEWS').stdout, here, order


def begin():
    p = r.start(['/bin/sh', session_file], env=r.env)
    r.until(lambda: os.path.exists(r.env['XDG_RUNTIME_DIR'] + '/dwm-session.pid') and up())
    time.sleep(0.4)
    return p


try:
    old = next(p for p in r.running if p.args[0].endswith('/dwm'))
    old.kill()
    old.wait()
    os.mkdir(r.home + '/installed')
    os.makedirs(r.home + '/.local/bin')
    for program in ('dwm-wallpaper', 'setxkbmap', 'dbus-update-activation-environment', 'dwm-sound', 'notify-send', 'pulseaudio', 'power-mode', 'appearance'):
        with open('%s/.local/bin/%s' % (r.home, program), 'w') as f:
            f.write('#!/bin/sh\necho "%s $*" >>%s/calls\n' % (program, r.home))
        os.chmod('%s/.local/bin/%s' % (r.home, program), 0o755)
    for program in ('xss-lock', 'dwm-services'):
        with open('%s/.local/bin/%s' % (r.home, program), 'w') as f:
            f.write('#!/bin/sh\nexec sleep 1000\n')
        os.chmod('%s/.local/bin/%s' % (r.home, program), 0o755)
    with open(r.home + '/.local/bin/xss-lock', 'w') as f:       # one that nobody may look at, as the keyring is
        f.write('#!/usr/bin/python3\nimport ctypes, time\nctypes.CDLL(None).prctl(4, 0)\ntime.sleep(1000)\n')
    session_file, restart = copy(SESSION, 'dwm-session'), copy(RESTART, 'dwm-restart')
    install()
    code, said = again()
    r.say(code == 1 and 'older dwm-session' in said, 'without a session that knows it nothing is touched: %s' % said)
    session = begin()
    terms = []
    for n, names in ((1, 'ab'), (2, 'cd')):
        r.key('alt+%d' % n)
        for one in names:
            terms.append(r.start(['urxvt', '-T', 'win-' + one, '-e', 'sleep', '1000'], stderr=subprocess.DEVNULL))
            time.sleep(0.5)
    r.key('alt+m')
    r.key('alt+j')               # not the one that came last
    r.key('alt+1')
    r.key('alt+l')
    r.key('alt+j')
    before, pid, started = windows(), dwm(), r.read('calls').count('power-mode restore')
    code, said = again()
    r.say(code == 0 and 'already' in said and dwm() == pid, 'the same dwm is left alone: %s' % said)

    # ---- what the settings window does, when a setting is for dwm
    shutil.copy(restart, r.home + '/bin/dwm-restart')
    def save(*changes):
        """One after the other in one program, as a slider does."""
        p = subprocess.run(['/usr/bin/python3', '-c', 'import sys, time; sys.path.insert(0, %r)\nfrom bar_panels import desktop\n'
                            'for c in %r: desktop.save(**c); time.sleep(0.2)' % (room.LIB + '/lib', changes)], env=r.env, capture_output=True, text=True)
        return p.stderr.strip()
    blue = {'tag_colours': {'9': '#6baaee'}}
    said = save(blue)
    time.sleep(1)
    r.say(not said and dwm() == pid, 'a setting does nothing to the newest dwm: %s' % said)
    install(more=b'for a setting')
    said = save({'lock_after': 5})
    time.sleep(1)
    r.say(not said and dwm() == pid, 'nor does one that is not for dwm')
    said = save({'tag_colours': {}}, blue, {'tag_colours': {}}, {'bar_seconds': False})
    r.say(r.until(lambda: dwm() not in (None, pid) and up(), 15) and not said, 'one for dwm brings the dwm that was installed meanwhile %s' % said)
    time.sleep(1)
    r.say(windows() == before and all(t.poll() is None for t in terms) and not calls(), 'with all windows, and without a word')
    pid = dwm()
    install(more=b'for a colour')
    subprocess.run([room.LIB + '/bin/appearance', 'set', 'accent=#dba94f'], env=r.env, capture_output=True)
    r.say(r.until(lambda: dwm() not in (None, pid) and up(), 15), 'so does a colour')
    time.sleep(1)
    pid = dwm()
    install('#!/bin/sh\n[ "$1" = -v ] && echo tried >>%s/calls && exit 1\nexit 3\n' % r.home)
    save(blue, {'tag_colours': {}}, blue, {'tag_colours': {}})
    time.sleep(3)
    r.say(dwm() == pid and r.read('calls').splitlines().count('tried') == 1, 'a broken one is tried once, not with every change')

    install(more=b'another one')
    code, said = again()
    r.say(code == 0 and dwm() not in (None, pid) and windows() == before and all(t.poll() is None for t in terms), 'a new one takes its place, everything stays: %s' % said)
    r.say(not calls() and r.read('calls').count('power-mode restore') == started, 'no word about a crash, and nothing of the login runs again')

    pid = dwm()
    install('#!/bin/sh\n[ "$1" = -v ] && exit 1\necho "cannot do this" >&2\nexit 3\n')
    code, said = again()
    r.say(code == 1 and 'cannot do this' in said and dwm() == pid and windows() == before, 'a broken one is not used: %s' % said)
    install('#!/bin/sh\nexec /nonexistent/dwm "$@"\n')
    code, said = again()
    r.say(code == 1 and dwm() == pid, 'nor one that does not start: %s' % said)

    install('#!/bin/sh\n[ "$1" = -v ] && exit 1\n[ "$DISPLAY" = %s ] && { sleep 1; exit 3; }\nexec %s "$@"\n' % (r.env['DISPLAY'], GOOD))
    again()
    r.say(r.until(lambda: len(calls()) == 1, 8) and r.until(up) and 'one from before' in calls()[0], 'one that stops after a second: %s' % calls())
    time.sleep(0.6)
    r.say(os.readlink('/proc/%d/exe' % dwm()) == STATE + '/before/dwm' and windows() == before, 'the one from before goes on with all windows')
    os.kill(dwm(), signal.SIGKILL)
    r.say(r.until(lambda: len(calls()) == 2) and r.until(lambda: dwm() and up()) and 'crashed' in calls()[1], 'a crash is still a crash')
    time.sleep(0.6)
    r.say(os.readlink('/proc/%d/exe' % dwm()) == STATE + '/before/dwm' and windows() == before, 'and the broken one does not come back')
    install(more=b'repaired')
    code, said = again()
    r.say(code == 0 and os.readlink('/proc/%d/exe' % dwm()) == DWM and windows() == before, 'the next good one is used again')

    r.key('alt+shift+q')
    r.say(r.until(lambda: session.poll() is not None) and not os.path.exists(r.env['XDG_RUNTIME_DIR'] + '/dwm-session.pid'), 'Alt+Shift+Q ends the session')
    session = begin()
    os.kill(dwm(), signal.SIGTERM)
    r.say(r.until(lambda: session.poll() is not None), 'dwm told to end by others ends it too')
    print('\n'.join(line for line in r.read('.local/state/dwm-session/session.log').splitlines() if 'dwm-session: ' in line)[-900:] if os.environ.get('LOG') else '', end='')
finally:
    r.close()
