"""The Bar page with the real slstatus and dwm, and what the lock screen shows (only its picture: nothing is locked here)."""
import datetime
import json
import os
import re
import signal

import room

SOURCE = room.HERE + '/../'
SLSTATUS = os.environ.get('SLSTATUS') or '/usr/local/bin/slstatus'
SAVER = os.environ.get('SAVER') or '/usr/local/libexec/saver-lock-plain'
r = room.Room(274)
name = lambda: (re.search(r'WM_NAME\(\w+\) = "(.*)"', r.do('xprop', '-root', 'WM_NAME').stdout) or ['', ''])[1]
words = lambda: [part.split()[0] for part in name().split('|')]
info = lambda: r.read('run/lock-screen/info').splitlines()
try:
    status = r.start([SLSTATUS])
    with open(r.home + '/bin/pkill', 'w') as f:
        f.write('#!/bin/sh\nkill -USR1 %d\n' % status.pid)
    r.until(lambda: 'TIME' in name())
    full = words()
    r.page('bar')
    r.press('switch', 'Processor')
    r.say(r.until(lambda: words() == full[1:], 1), 'the processor leaves the bar at once: %s' % words())
    r.press('switch', 'Memory')
    r.press('switch', 'Seconds')
    r.say(r.until(lambda: re.search(r'TIME \d\d:\d\d$', name()), 1), 'no seconds: %s' % name())
    r.press('row', 'Form of the date')
    today = datetime.date.today()
    r.press('button', today.strftime('%a %d %b'))
    r.say(r.until(lambda: today.strftime('DATE %a %d %b|') in name(), 1) and r.shows(today.strftime('%a %d %b')), 'another date: %s' % name())
    r.screen('bar-other')
    r.press('switch', 'Date')
    r.say(r.until(lambda: words()[-1] == 'TIME' and 'DATE' not in words(), 1) and r.until(lambda: 'Form of the date' not in r.texts()),
          'without the date its form is not asked')
    r.say(r.read('.config/slstatus.conf').splitlines()[1:] == ['hide cpu', 'hide ram', 'hide date', 'date %a %d %b', 'time %H:%M'], 'the file')
    for switch in ('Processor', 'Memory', 'Date', 'Seconds'):
        r.press('switch', switch)
    r.press('row', 'Form of the date')
    r.press('button', today.strftime('%d.%m.%Y'))
    r.say(r.until(lambda: words() == full and re.search(r'DATE \d\d\.\d\d\.\d{4}\|TIME \d\d:\d\d:\d\d$', name()), 2) and
          r.until(lambda: not os.path.exists(r.config + '/slstatus.conf')) and r.chosen() == {}, 'all as before: %s' % name())

    # ---- how long the computer has been on: only when it is asked for
    r.press('switch', 'Running time')
    r.say(r.until(lambda: words() == [*full[:-2], 'UP', *full[-2:]], 2) and r.chosen() == {'bar_uptime': True}, 'the running time stands after the battery: %s' % name())
    with open('/proc/uptime') as f:
        minutes = int(float(f.read().split()[0])) // 60
    near = ['UP ' + ('%dh %02dm' % (m // 60, m % 60) if m < 1440 else '%dd %02dh' % (m // 1440, m // 60 % 24)) for m in (minutes - 1, minutes, minutes + 1)]
    r.say(any(part in near for part in name().split('|')), 'and is right: %s' % near[1])
    r.say(r.shows('How long the computer has been on, such as 3h 05m'), 'its line says what it is')
    r.beside('Running time', 890, 17)
    r.say(r.until(lambda: words() == [*full[:-2], 'DATE', 'UP', 'TIME'], 2), 'it has a place like the others: %s' % words())
    r.beside('Running time', 865, 17)
    r.say(r.until(lambda: words() == [*full[:-2], 'UP', *full[-2:]], 2), 'and goes back')
    r.picture('uptime')
    r.press('switch', 'Running time')
    r.say(r.until(lambda: words() == full, 2) and r.until(lambda: r.chosen() == {}), 'off again, nothing is left: %s' % r.chosen())

    for _ in range(300):
        status.send_signal(signal.SIGUSR1)
        room.time.sleep(0.002)
    r.say(status.poll() is None and r.until(lambda: words() == full), 'three hundred signals do it no harm')
    status.terminate()
    r.say(status.wait(5) == 0, 'it ends cleanly')

    # ---- the lock screen
    tomorrow = datetime.date.today() + datetime.timedelta(1)
    os.makedirs(r.home + '/.local/share/bar-panel', exist_ok=True)
    r.start(['/usr/bin/python3', '-c', '''
import sys
sys.path.insert(0, %r)
import datetime
from gi.repository import GLib
from bar_panels import lock_info, plans
class Plan:
    title, time = 'Secret meeting', datetime.time(9, 30)
plans.plans_of = lambda items, day: [Plan] if day == datetime.date(*%r) else []
plans.read_plans = lambda: []
info = lock_info.LockInfo()
info.notifications(['discord', 'Thunar', 'discord'])
GLib.MainLoop().run()
''' % (room.LIB + '/lib', (tomorrow.year, tomorrow.month, tomorrow.day))], stderr=r.errors)
    r.say(r.until(lambda: 'plan Tomorrow 09:30, Secret meeting' in info() and 'notifications 3' in info()), 'all is told: %s' % [w.split()[0] for w in info()])
    r.say('from Discord 2, Thunar 1' in info() and (tomorrow.day == 1 or 'days %s %d' % (tomorrow.strftime('%Y-%m'), tomorrow.day) in info()),
          'the programs of the notifications, and the days that have a plan')
    r.press('row', 'Lock, shut down')
    r.press('button', 'Only when')
    r.say(r.until(lambda: 'plan Tomorrow 09:30, a plan' in info()) and 'Secret' not in ' '.join(info()), 'the plan without its name')
    for switch in ('New notifications', 'Month', 'Battery'):
        r.press('switch', switch)
    r.say(r.until(lambda: 'hide month' in info() and 'hide battery' in info()) and not [line for line in info() if line.startswith(('notifications', 'from'))], 'the rest is left out')
    r.press('button', 'Off')
    r.say(r.until(lambda: not [line for line in info() if line.startswith(('plan', 'days'))]), 'no plan')

    def ink(box, picture=None):
        """How many bright points there are in this part of the lock screen."""
        image = (picture or r.screen('locked')).convert('L').crop(box)
        return sum(image.histogram()[110:])
    window = r.do('xdotool', 'getwindowfocus').stdout        # noqa: F841  (dwm is up)
    r.start(['/usr/bin/python3', '-c', """import ctypes, time
x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p; d = ctypes.c_void_p(x.XOpenDisplay(None))
class A(ctypes.Structure): _fields_ = [('p', ctypes.c_long * 9), ('m', ctypes.c_long), ('q', ctypes.c_long), ('o', ctypes.c_int), ('r', ctypes.c_long * 2)]
w = x.XCreateSimpleWindow(d, x.XDefaultRootWindow(d), 0, 0, 1920, 1200, 0, 0, 0)
a = A(); a.o = 1; x.XChangeWindowAttributes(d, w, 1 << 9, ctypes.byref(a)); x.XMapRaised(d, w); x.XSync(d, 0)
open(%r, 'w').write(str(w)); time.sleep(1000)""" % (r.home + '/window')])
    r.until(lambda: r.read('window'))
    saver = r.start([SAVER], dict(r.env, XSCREENSAVER_WINDOW=r.read('window')))
    MONTH, BATTERY = (84, 290, 476, 540), (84, 1080, 180, 1110)
    r.until(lambda: ink((84, 60, 476, 200)) > 500)
    r.say(ink(MONTH) == 0 and ink((84, 60, 476, 200)) > 500, 'the picture has the clock and no month')
    without = ink(BATTERY)
    r.write('.config/desktop.json', {})
    r.say(r.until(lambda: ink(MONTH) > 300) and r.until(lambda: ink(BATTERY) != without or not os.path.isdir('/sys/class/power_supply/BAT0')),
          'they come back on the locked screen itself')
    saver.terminate()
    r.say(saver.wait(5) == 0, 'and it ends cleanly')
finally:
    r.close()
