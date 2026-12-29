"""dwm keeps the place of the two buttons of quick-tray at the left end of the bar: the tags stand still when the
buttons come, also when quick-tray is started again (after new colours); without it the place is given up."""
import signal
import threading
import time

import room

r = room.Room(276)
r.env['DBUS_SYSTEM_BUS_ADDRESS'] = 'unix:path=/nonexistent'     # quick-tray must not become the pairing agent here
end = False


def status():
    """What slstatus does: a text every second."""
    n = 0
    while not end:
        r.do('xsetroot', '-name', 'CPU  12%%|RAM  38%%|BAT  80%%|DATE 24.12.2026|TIME 14:19:%02d' % (n % 60))
        n += 1
        time.sleep(1)


def during(seconds, then):
    """The places the bar had from a call of then() on."""
    seen, stop = [], time.monotonic() + seconds
    p = then()
    while time.monotonic() < stop:
        x = r.bar()
        if x is not None and x not in seen:
            seen.append(x)
    return p, seen


def tray():
    """Its complaints about the missing system bus are no faults here."""
    return r.start([room.LIB + '/bin/quick-tray'], stderr=notes)


def docked():
    return bool(r.do('xdotool', 'search', '--onlyvisible', '--name', '^Quick settings and notifications$').stdout)


notes = open(r.home + '/notes', 'w')
try:
    first = r.bar()
    start = time.monotonic()
    threading.Thread(target=status, daemon=True).start()
    r.say(first and first > 40, 'the place is there before the buttons: %s' % first)
    p, seen = during(2, lambda: tray())
    r.say(seen == [first] and docked(), 'the tags stand still when they come: %s' % seen)
    _, seen = during(1, lambda: p.send_signal(signal.SIGTERM))
    r.say(seen == [first] and not docked(), 'and when they go: %s' % seen)
    p, seen = during(2, lambda: tray())
    r.say(seen == [first] and docked(), 'and when they come again: %s' % seen)
    p.kill()
    gone = time.monotonic()
    r.say(r.until(lambda: r.bar() == 0, 14) and 8.5 < time.monotonic() - gone < 12.5,
          'without them the place is given up after %.1f s' % (time.monotonic() - gone))
    p, seen = during(2, lambda: tray())
    r.say(seen[-1] == first and docked(), 'later they still find it: %s' % seen)
    p.terminate()
finally:
    end = True
    r.close()
