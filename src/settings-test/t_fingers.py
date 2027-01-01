"""Fingerprints, with a stand-in for fprintd on a system bus of its own: the reader of the computer is not touched."""
import os
import subprocess

import room

r = room.Room(271)
bus = r.start(['dbus-daemon', '--session', '--nofork', '--address=unix:path=%s/system-bus' % r.home, '--print-address=1'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
r.env['DBUS_SYSTEM_BUS_ADDRESS'] = bus.stdout.readline().strip()
calls = lambda: r.read('fprint').splitlines()


def touch(how):
    with open(r.home + '/touch.new', 'w') as f:
        f.write(how)
    os.replace(r.home + '/touch.new', r.home + '/fprint.touch')
    return r.until(lambda: not os.path.exists(r.home + '/fprint.touch'))


try:
    r.start(['/usr/bin/python3', room.HERE + '/fprintd.py', r.home + '/fprint'], stderr=r.errors)
    r.until(lambda: 'net.reactivated.Fprint' in r.do('gdbus', 'call', '--address', r.env['DBUS_SYSTEM_BUS_ADDRESS'], '--dest', 'org.freedesktop.DBus',
                                                     '--object-path', '/', '--method', 'org.freedesktop.DBus.ListNames').stdout)
    p = r.page('session')
    r.say(r.shows('Right index finger') and 'Claim' not in calls(), 'the saved finger is shown, the reader stays free')
    r.press('row', 'Add a finger')
    r.say(r.shows('Left thumb') and [t for t in r.texts()].count('Right index finger') == 1, 'a saved finger is not offered again')
    r.press('button', 'Left thumb')
    r.say(r.until(lambda: 'EnrollStart left-thumb' in calls()) and r.shows('Touch the reader'), 'it asks for the finger')
    touch('ok')
    r.say(r.shows('Good. Lift the finger'), 'one reading')
    touch('retry')
    r.say(r.shows('Not read well, once more'), 'a bad one')
    r.picture('finger')
    touch('ok')
    touch('ok')
    r.say(r.shows('Add a finger') and r.shows('Left thumb') and r.until(lambda: calls()[-3:-1] == ['EnrollStop', 'Release']),
          'saved, and the reader is free again: %s' % calls()[-3:])

    r.press('row', 'Add a finger')
    r.press('button', 'Right thumb')
    r.shows('Touch the reader')
    touch('duplicate')
    r.say(r.shows('This finger is saved already.') and 'Right thumb' not in r.texts(), 'the same finger twice')
    r.press('row', 'Add a finger')
    r.press('button', 'Right thumb')
    r.shows('Touch the reader')
    r.press('button', 'Cancel')
    r.say(r.shows('Add a finger') and r.until(lambda: 'Release' in calls()[-2:]), 'cancel')
    r.press('row', 'Add a finger')
    r.press('button', 'Right thumb')
    r.shows('Touch the reader')
    before = calls().count('Release')
    r.press('row', 'Bar')
    r.say(r.until(lambda: calls().count('Release') > before), 'another page gives the reader back')

    r.press('row', 'Lock, shut down')
    r.shows('Left thumb')
    open(r.home + '/fprint.no', 'w').close()
    r.press('row', 'Left thumb')
    r.press('button', 'Forget')
    r.say(r.shows('Forget this finger') and 'DeleteEnrolledFinger left-thumb' not in calls(), 'it asks first')
    r.press('button', 'Forget this finger')
    r.say(r.shows('the password was not given') and r.shows('Left thumb'), 'no password, nothing changes')
    os.remove(r.home + '/fprint.no')
    for finger in ('Left thumb', 'Right index finger'):
        r.press('row', finger)
        r.press('button', 'Forget')
        r.press('button', 'Forget this finger')
        r.until(lambda: finger not in r.texts())
    r.say(r.until(lambda: 'Left thumb' not in r.texts() and 'Right index finger' not in r.texts()) and r.shows('Add a finger'), 'all are gone, one can be added')

    r.press('row', 'Add a finger')
    r.press('button', 'Right thumb')
    r.shows('Touch the reader')
    before = calls().count('Release')
    r.key('Escape')
    r.say(r.until(lambda: p.poll() is not None) and r.until(lambda: calls().count('Release') > before, 3), 'closing the window gives the reader back')
finally:
    r.close()
