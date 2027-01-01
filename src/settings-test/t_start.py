"""What does things by itself, all of it off until it is chosen: programs that start with the session, night light and do not
disturb by the clock, the lid. And the tiles of quick settings."""
import json
import os
import subprocess
import sys
import time

import room

r = room.Room(308)
FOLDER = r.config + '/autostart'
entry = lambda name: r.read('.config/autostart/' + name)
HOURS = '''
import json, os, sys, time
sys.path.insert(0, %r)
from bar_panels import hours
did, real = [], time.localtime
hours.Hours.switch = staticmethod(lambda name, on: did.append([name, on]))
hours.Lid.hold = lambda self, on: None
keeper = None
for word in sys.argv[1:]:
    if word == 'new':
        keeper = None
        continue
    hour, minute = map(int, word.split(':'))
    hours.time.localtime = lambda *a, t=(2027, 1, 1, hour, minute, 30, 4, 1, 0): time.struct_time(t)
    keeper = keeper or hours.Hours()
    keeper.look()
    did.append(word)
waits = []
hours.GLib.timeout_add_seconds = lambda s, _f: waits.append(s) or 0
keeper.source = 0
keeper.look()
print(json.dumps([did, waits]))
''' % (room.LIB + '/lib')


def hours(*times):
    """What was switched at these times of the clock, and how long it waits for the next one."""
    if os.path.exists(r.home + '/hours'):
        os.remove(r.home + '/hours')
    env = dict(r.env, XDG_RUNTIME_DIR=r.home + '/clock')
    os.makedirs(r.home + '/clock', exist_ok=True)
    for name in os.listdir(r.home + '/clock'):
        os.remove(r.home + '/clock/' + name)
    done = subprocess.run(['/usr/bin/python3', '-c', HOURS, *times], env=env, capture_output=True, text=True)
    if done.returncode:
        print(done.stderr)
    return json.loads(done.stdout)


def typed(hint, text):
    r.press('entry', hint)
    r.do('xdotool', 'key', 'ctrl+a')
    r.do('xdotool', 'type', text)


try:
    r.page('programs')
    r.press('row', 'Add a program')
    typed('Search a program, or type a command', 'thunar')
    r.press('button', 'Thunar File Manager')
    r.say(r.until(lambda: os.path.exists(FOLDER)) and r.shows('Starts after the login'), 'a program starts with the session')
    name = os.listdir(FOLDER)[0]
    r.say('Exec=thunar' in entry(name) and '[Desktop Action' not in entry(name), 'its file is a copy: %s' % name)
    r.press('row', 'Add a program')
    typed('Search a program, or type a command', 'no-such-thing now')
    r.press('button', 'Add this command')
    r.say(r.shows('There is no program no-such-thing'), 'a command that does not exist is refused')
    typed('Search a program, or type a command', 'touch started here')
    r.press('button', 'Add this command')
    r.say(r.until(lambda: 'Exec=touch started here' in entry('command-touch-1.desktop')), 'one that does is taken')
    r.press('row', 'Thunar File Manager')
    r.press('button', 'Do not start it')
    r.say(r.until(lambda: 'X-GNOME-Autostart-enabled=false' in entry(name)) and r.shows('Does not start'), 'it can wait without going away')
    r.picture('start')

    # The session: quick-tray starts them once, also if it is started again itself.
    runtime = r.home + '/session'
    os.mkdir(runtime, 0o700)
    env = dict(r.env, XDG_RUNTIME_DIR=runtime, DBUS_SYSTEM_BUS_ADDRESS='unix:path=/nonexistent')
    go = lambda: subprocess.run(['/usr/bin/python3', '-c', 'import sys; sys.path.insert(0, %r); from bar_panels import autostart; autostart.run()' % (room.LIB + '/lib')], env=env, cwd=r.home)
    made = lambda: [os.path.exists(r.home + '/' + n) for n in ('started', 'here')]
    go()
    r.say(made() == [False, False], 'outside of a session nothing starts')
    for session, wanted in (('100', True), ('100', False), ('200', True)):
        with open(runtime + '/dwm-session.pid', 'w') as f:
            f.write(session + '\n')
        go()
        got = r.until(lambda: all(made()), 3 if wanted else 0.5)
        r.say(got == wanted, 'session %s: %s' % (session, 'started' if got else 'not again'))
        for n in ('started', 'here'):
            if os.path.exists(r.home + '/' + n):
                os.remove(r.home + '/' + n)
    r.say(not r.do('pgrep', '-u', str(os.getuid()), '-f', r.home + '.*thunar').stdout, 'the one that waits does not')
    r.press('row', 'touch')
    r.press('button', 'Take it away')
    r.say(r.until(lambda: os.listdir(FOLDER) == [name]), 'taken away')

    r.program('settings', 'notifications').wait(8)
    r.say(hours('21:00', '23:00')[0] == ['21:00', '23:00'], 'nothing happens by the clock before it is chosen')
    r.press('switch', 'Quiet by itself')
    r.say(r.until(lambda: r.chosen() == {'quiet_hours': [22, 7]}), 'quiet from 22 to 7')
    r.press('row', 'From')
    r.press('button', '23:00')
    r.say(r.until(lambda: r.chosen() == {'quiet_hours': [23, 7]}), 'from 23')
    r.picture('quiet')
    did, waits = hours('22:10', '23:00', '02:00', 'new', '03:00', '06:59', '07:00', '12:00', '23:00')
    r.say(did == ['22:10', ['quiet', True], '23:00', '02:00', '03:00', '06:59', ['quiet', False], '07:00', '12:00', ['quiet', True], '23:00'],
          'on at 23, off at 7, and nothing between them, also after a new start: %s' % did)
    r.say(waits == [3571], 'it looks again at the next hour: %s s' % waits)
    r.press('switch', 'Quiet by itself')
    r.say(r.until(lambda: r.chosen() == {}), 'off again')
    # The whole way: the running quick-tray sees the change in the settings and tells dunst.
    quiet = lambda: int(r.do('dunstctl', 'get-pause-level').stdout or 0) >= 60
    now = time.localtime().tm_hour
    tray = r.start([room.LIB + '/bin/quick-tray'], env=dict(r.env, DBUS_SYSTEM_BUS_ADDRESS='unix:path=/nonexistent'), stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    before = quiet()
    r.write('.config/desktop.json', {'quiet_hours': [now, (now + 2) % 24]})
    r.say(not before and r.until(quiet), 'quick-tray makes it quiet')
    r.write('.config/desktop.json', {'quiet_hours': [(now + 3) % 24, (now + 4) % 24]})
    r.say(r.until(lambda: not quiet()), 'and ends it')
    r.write('.config/desktop.json', {})
    tray.terminate()
    r.program('settings', 'display').wait(8)
    if r.ask('switch', 'Night light by itself'):
        r.press('switch', 'Night light by itself')
        r.say(r.until(lambda: r.chosen() == {'night_hours': [20, 7]}), 'night light from 20 to 7')
        r.press('switch', 'Night light by itself')

    # The lid: elogind tells who holds it.
    HOLD = 'import sys, time; sys.path.insert(0, %r); from bar_panels.hours import Lid; l = Lid(); l.hold(True); print(1, flush=True); sys.stdin.readline(); l.hold(False); print(2, flush=True); sys.stdin.readline()' % (room.LIB + '/lib')
    held = lambda: 'handle-lid-switch' in subprocess.run(['gdbus', 'call', '--system', '--dest', 'org.freedesktop.login1', '--object-path', '/org/freedesktop/login1',
                                                          '--method', 'org.freedesktop.login1.Manager.ListInhibitors'], capture_output=True, text=True).stdout
    sys.path.insert(0, room.LIB + '/lib')
    with open('/proc/bus/input/devices') as f:
        lid = 'Name="Lid Switch"' in f.read()
    r.program('settings', 'session').wait(8)
    r.say(('When the lid closes' in r.texts()) == lid, 'the lid is offered only where there is one: %s' % lid)
    if lid and not held():
        p = subprocess.Popen(['/usr/bin/python3', '-c', HOLD], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=r.errors, text=True)
        p.stdout.readline()
        r.say(held(), 'elogind leaves the lid alone')
        p.stdin.write('\n'), p.stdin.flush(), p.stdout.readline()
        r.say(r.until(lambda: not held()), 'and watches it again')
        p.stdin.write('\n'), p.stdin.close(), p.wait(5)
        r.press('button', 'Nothing')
        r.say(r.until(lambda: r.chosen() == {'lid': 'nothing'}), 'it is saved')
        r.press('button', 'Lock', 0.5)

    r.program('settings', 'bar').wait(8)
    r.press('row', 'Tiles')
    r.press('button', 'Airplane mode')
    r.press('button', 'Camera')
    r.say(r.until(lambda: sorted(r.chosen().get('tiles_hide', [])) == ['air', 'camera']), 'two tiles are left out: %s' % r.chosen())
    r.picture('tiles')
    r.do('xdotool', 'key', 'Escape')
    r.until(lambda: not r.windows())
    r.program('quick-settings')
    r.until(lambda: r.windows('quick-settings'))
    time.sleep(0.8)
    texts = r.texts()
    r.say('Airplane mode' not in texts and 'Camera' not in texts and 'Do not disturb' in texts, 'quick settings shows the others: %s' % [t for t in texts if t in ('Wi-Fi', 'Bluetooth', 'Do not disturb', 'Microphone')])
    r.screen('tiles-panel')
finally:
    r.close()
