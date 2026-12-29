"""The real camera, for some seconds: on and off, load, video, busy. No picture of it is kept or shown.
Wi-Fi only looks at the network that is in use already."""
import fcntl

from desk import *

SWITCH, NODES = '/usr/local/libexec/camera-switch', '/sys/class/video4linux'
off = lambda: os.path.exists('/run/camera-off')
node = lambda: next('/dev/' + n for n in sorted(os.listdir(NODES)) if open('%s/%s/index' % (NODES, n)).read().strip() == '0')
used = lambda: subprocess.run(['fuser', '-s', *['/dev/' + n for n in os.listdir(NODES)]]).returncode == 0


def value(number):
    data, fd = bytearray(struct.pack('Ii', number, 0)), os.open(node(), os.O_RDWR | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, 0xC008561B, data)
    finally:
        os.close(fd)
    return struct.unpack('Ii', data)[1]


def load(pid, seconds=4):
    ticks = lambda: sum(map(int, open('/proc/%d/stat' % pid).read().rsplit(')', 1)[1].split()[11:13]))
    before = ticks()
    time.sleep(seconds)
    return (ticks() - before) / seconds


desk = Desk(235, sound='real')
was_off = off()
try:
    desk.env['PICTURE'] = 'camera'
    p = desk.camera(0.1)
    desk.check('it starts', desk.wait(lambda q: q.get('on') and q['page'] == 'view', 8) and not off())
    pid = desk.child(p)
    desk.check('50 Hz in the camera', value(0x980918) == 1)
    desk.check('sharper than by itself', value(0x98091B) == 4, value(0x98091B))
    time.sleep(1)
    print('    load of one core: preview %.0f %%' % load(pid), flush=True)
    desk.wheel(900, 500, 5)
    print('    load of one core: preview with zoom %.0f %%, cut by the graphics chip: %s' % (load(pid), desk.see()['fast']), flush=True)
    desk.key('0')
    try:
        value(0x9A090D)
        print('    this camera can zoom by itself', flush=True)
    except OSError:
        pass
    desk.key('v', 'space')
    time.sleep(0.6)
    print('    load of one core: video %.0f %%' % load(pid), flush=True)
    desk.key('space')
    time.sleep(1.4)
    frames, length = probe(desk.files('.mp4')[0], '-count_frames', '-select_streams', 'v', '-show_entries', 'stream=nb_read_frames,duration').split(',')[::-1]
    print('    video: %.1f pictures a second' % (int(frames) / float(length)), flush=True)
    desk.key('q')
    time.sleep(0.5)
    print('    load of one core: QR code %.0f %%' % load(pid), flush=True)
    desk.key('alt+2')
    desk.check('hidden: the camera is not in use', desk.wait(lambda q: not q['on'], 4) and not used())
    print('    load of one core: hidden %.1f %%' % load(pid), flush=True)
    desk.key('alt+1')
    desk.check('seen again', desk.wait(lambda q: q['on'], 4))
    subprocess.run(['sudo', '-n', SWITCH, 'off'])
    desk.check('turned off meanwhile: told', desk.wait(lambda q: 'The camera was turned off.' in q['texts'], 4))
    desk.press('Try again')
    desk.check('on again', desk.wait(lambda q: q['on'], 8))
    if was_off:
        desk.end(p)
        desk.check('off after closing', off())
        p = desk.camera(0.1)
        desk.wait(lambda q: q.get('on'), 8)
        desk.crash(p)
        desk.check('off after a crash', off())
finally:
    desk.close()
    if was_off and not off():
        subprocess.run(['sudo', '-n', SWITCH, 'off'])

code = """import sys; sys.dont_write_bytecode = True; sys.path.insert(0, %r)
from gi.repository import GLib
from camera_app.wifi import Joiner
loop, said = GLib.MainLoop(), []
j = Joiner(lambda text, busy: (said.append(text), busy or loop.quit()))
dev = j.net.default_device(); ap = dev.get_active_access_point(); name = ap.get_ssid().get_data().decode()
j.join({'name': name, 'password': ''}); GLib.timeout_add_seconds(8, loop.quit)
said and said[-1].startswith('Connected') or loop.run()
print(said[-1] == 'Connected to %%s.' %% name)""" % (REAL + '/.local/lib')
code2 = """import sys; sys.dont_write_bytecode = True; sys.path.insert(0, %r)
import gi; gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk
from camera_app import share
from camera_app.codes import wifi_of
made, loop = [], GLib.MainLoop()
real = share.squares
share.squares = lambda text: (made.append(text), real(text))[1]
s = share.Share(lambda *a: Gtk.Button(), None); said = []; box = Gtk.Box(); box.add(s.view)
s.ask(lambda e: (said.append(e), loop.quit())); GLib.timeout_add_seconds(6, loop.quit); said or loop.run()
name = s.net.default_device().get_active_access_point().get_ssid().get_data().decode()
w = wifi_of(made[0]); print(said == [None] and w['name'] == name and len(w['password']) > 7 and len(s.rows) > 20)""" % (REAL + '/.local/lib')
got = subprocess.run([sys.executable, '-c', code2], capture_output=True, text=True)
print('ok ' if got.stdout.strip() == 'True' else 'BAD', 't_real - Wi-Fi: a code of the network in use', got.stderr[-300:])
got = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True)
print('ok ' if got.stdout.strip() == 'True' else 'BAD', 't_real - Wi-Fi: the network in use is seen as connected', got.stderr[-300:])
