"""Windows that are made before they are needed (ui.SPARE) show what is true when they open, not when they were made."""
import os
import subprocess
import sys

import room

INSIDE = r'''
import datetime, json, os, sys, time
LIB = sys.argv[1]
sys.path.insert(0, LIB + '/lib'); sys.argv = [LIB + '/bin/quick-settings']
from bar_panels import ui, ready, notifications, bar, plan_page, plans
from gi.repository import GLib, Gtk
def say(good, text): print('ok ' if good else 'BAD', text, flush=True)
def run(ms):
    GLib.timeout_add(ms, Gtk.main_quit); Gtk.main()
def texts(w, found=None):
    found = [] if found is None else found
    if isinstance(w, Gtk.Label) and w.get_mapped(): found.append(w.get_text())
    if hasattr(w, 'forall'): w.forall(lambda c: texts(c, found))
    return found
now = time.time()
def note(i, app, t): return {'app': app, 'id': i, 't': t, 'urgency': 'NORMAL', 'summary': 'Note %d' % i, 'body': 'Text %d' % i}
def store(items):
    with open(notifications.HISTORY + '.new', 'w') as f: json.dump(items, f)
    os.replace(notifications.HISTORY + '.new', notifications.HISTORY)
first = [note(1, 'Mail', now - 30), note(2, 'Chat', now - 20)]
store(first)
ready.prepare()
say(len(ui.SPARE) == 5 and not any(w.get_mapped() for w in ui.SPARE.values()), 'five windows are made and none is seen')
windows = bar.make_windows()

# notifications: one has gone and one has come while the window waited, and a minute has passed
panel = ui.SPARE.pop(notifications.make_panel())
panel.connect('destroy', lambda *_: None)
kept = [row for what, row in panel.rows.items() if what[1:2] == (1,)][0]
real = time.time
notifications.time.time = lambda: real() + 60
store([first[0], note(3, 'Mail', now + 50)])
panel.start(); panel.show_all(); run(400)
got = texts(panel)
say([t for t in got if t.startswith('Note')] == ['Note 3', 'Note 1'], 'the list is that of now, the newest first: %s' % got)
say('Mail  2' in got and not any('Chat' in t for t in got) and 'Notifications  2' in got, 'with the right numbers')
say('1 min' in got and 'now' in got, 'and the right times')
say([row for what, row in panel.rows.items() if what[1:2] == (1,)] == [kept], 'a card that is still right is not made again')
notifications.time.time = real
store([first[0], note(3, 'Mail', now + 50), note(4, 'Chat', now + 51), note(3, 'Mail', now + 50)]); run(700)
got = [t for t in texts(panel) if t.startswith('Note ')]
say(got == ['Note 3', 'Note 3', 'Note 1', 'Note 4'], 'new ones take their place in the open list, a double one too: %s' % got)
shown = [c for c in panel.listbox.get_children() if c is not panel.empty]
say(all(c.get_child_revealed() for c in shown) and len(shown) == 6 and not panel.follow, 'every row is open and the list stands still')
panel.remove(lambda it: it['app'] == 'Mail'); run(600)
say([t for t in texts(panel) if t.startswith('Note ')] == ['Note 4'], 'a program can be cleared')
panel.remove(lambda it: True); run(600)
empty = lambda: any(t.startswith('No new notifications') for t in texts(panel))
say(empty() and not panel.rows, 'and all of them')
store([note(5, 'Mail', now)]); run(700)
got = texts(panel)
say('Note 5' in got and not empty(), 'the next one replaces the line for an empty list')
say(panel.slide_goal == round(panel.slide_shown) < 200, 'the panel is as high as its content: %d' % panel.slide_goal)

# calendar: another day, another plan
calendar = ui.SPARE[windows['calendar']]
class Tomorrow(datetime.date):
    @classmethod
    def today(cls): return cls.fromordinal(datetime.datetime.now().toordinal() + 1)
plans.write_plans([plans.Plan(title='Made later', day=Tomorrow.today())])
day = datetime.date.today()
datetime.date = Tomorrow
calendar.start(1500); calendar.show_all(); run(400)
say(calendar.today == day + datetime.timedelta(1) == calendar.plans.day, 'the calendar is on the day it is opened')
say('Made later' in texts(calendar), 'and knows a plan made since: %s' % [t for t in texts(calendar) if not t.isdigit()][-4:])

# quick settings: told in advance, then the volume changes before the panel opens and once more after it
import subprocess
from bar_panels import common, panel as quick
def pactl(*w): subprocess.run(['pactl', *w], check=True)
panel = ui.SPARE.pop(quick.Panel)
panel.stack.get_toplevel().connect('destroy', lambda *_: None)
run(200); pactl('set-sink-volume', '@DEFAULT_SINK@', '61%'); panel.soon(); run(60)
say(panel.vol_value.get_text() == '61 %' and panel.is_fresh() and not common.EARLY, 'the hint reads the volume')
pactl('set-sink-volume', '@DEFAULT_SINK@', '42%'); pactl('set-source-mute', '@DEFAULT_SOURCE@', '1')
panel.start(); panel.show_all(); run(500)
say(panel.vol_value.get_text() == '42 %' and panel.audio.mic_muted, 'what changed since is shown as soon as it stands')
pactl('set-sink-volume', '@DEFAULT_SINK@', '17%'); run(250)
say(panel.vol_value.get_text() == '17 %', 'and every change after that')
panel.pad_btn.hide(); panel.updated -= 2
say(not panel.is_fresh(), 'after a second a hint does not count any more')

# the first height that is seen is already the final one: nothing moves when a window opens
clock = ui.SPARE[windows['clock']]
goals = []; slide_to = clock.slide_to
clock.slide_to = lambda height: (goals.append(height), slide_to(height))
clock.start(1700); clock.show_all(); run(400)
say(not goals and clock.slide_shown == clock.slide_goal > 100, 'a window has its height from the start: %d %s' % (clock.slide_goal, goals))
'''
SETTINGS = r'''
import os, re, subprocess, sys
LIB = sys.argv[1]
sys.path.insert(0, LIB + '/lib'); sys.argv = [LIB + '/bin/settings']
from bar_panels import ui, settings
from gi.repository import GLib, Gtk
def say(good, text): print('ok ' if good else 'BAD', text, flush=True)
def run(ms):
    GLib.timeout_add(ms, Gtk.main_quit); Gtk.main()
def texts(w, found=None):
    found = [] if found is None else found
    if isinstance(w, Gtk.Label) and w.get_mapped(): found.append(w.get_text())
    if hasattr(w, 'forall'): w.forall(lambda c: texts(c, found))
    return found
def volume(percent): subprocess.run(['pactl', 'set-sink-volume', '@DEFAULT_SINK@', percent], check=True)
def pages(w):
    found = {}
    for name in w.rows:
        w.go(name); run(350)
        found[name] = sorted(re.sub('[0-9.]+', '#', text) for text in texts(w))     # memory in use and so on go on changing
    return found
ui.prepare(ui.CSS, settings.CSS)
volume('80%')
ui.spare(settings.Settings)
early = ui.SPARE.pop(settings.Settings)
say(not early.get_mapped() and early.aside and len(early.stack.get_children()) == 1, 'the settings wait unseen, with one page, %d aside' % len(early.aside))
run(200); volume('33%'); early.updated -= 2
early.start('main'); run(500)
say(early.get_mapped() and not early.aside, 'the other pages are back when the window stands')
got = pages(early)
early.go('sound'); run(300)
say('33 %' in texts(early), 'with the volume of now')
early.destroy(); run(100)
w = settings.Settings(); w.start('main'); run(500)
now = pages(w); w.destroy(); run(100)
say(len(now) > 12 and got == now, 'made in advance, all %d pages show the same as made later: %s'
    % (len(now), {name: set(got[name]) ^ set(now[name]) for name in now if got[name] != now[name]}))
for name in 'sound', 'appearance', 'nonsense':
    w = settings.Settings(); w.start(name); run(500)
    say(w.get_mapped() and not w.aside and w.stack.get_visible_child_name() == ('main' if name == 'nonsense' else name),
        'it can start with the page %s: %s, %d aside' % (name, w.stack.get_visible_child_name(), len(w.aside)))
    w.destroy(); run(100)
w = settings.Settings(); w.start('main'); w.destroy(); run(200)
say(True, 'it can be closed before it is seen')
'''
r = room.Room(269)
try:
    for name, code in ('inside', INSIDE), ('settings', SETTINGS):
        path = '%s/%s.py' % (r.home, name)
        with open(path, 'w') as f:
            f.write(code)
        done = subprocess.run([sys.executable, path, room.LIB], env=dict(r.env, DBUS_SYSTEM_BUS_ADDRESS='unix:path=/nonexistent'),
                              capture_output=True, text=True, timeout=40)
        print(done.stdout, end='')
        strange = [line for line in done.stderr.splitlines() if line.strip() and 'Could not connect: No such file' not in line]
        r.say(done.returncode == 0 and not strange, 'no other messages: %s' % '\n'.join(strange)[-1500:])
finally:
    r.close()
