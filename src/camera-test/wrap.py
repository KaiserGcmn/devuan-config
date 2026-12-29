"""The camera program with a made picture and tone instead of the camera, the microphone and Wi-Fi.
It writes where its buttons are and what it does to ~/spots, for desk.py."""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, '/home/%s/.local/lib' % os.environ['REAL_USER'])
if os.environ.get('CAMERA_LIB'):       # a copy to try before it is installed
    sys.path.insert(0, os.environ['CAMERA_LIB'])
from camera_app import controls, early, recorder, window
from gi.repository import Gdk, GLib, Gst
import bar_panels.network
import spy
if os.environ.get('CHIP'):
    import shared       # noqa: F401

HOME, picture = os.environ['HOME'], os.environ.get('PICTURE', 'bars')
if picture != 'camera':
    size = 'format=I420,width=1920,height=1080,framerate=30/1,colorimetry=(string)1:4:7:1'
    early.SOURCE = 'videotestsrc is-live=true pattern=smpte ! video/x-raw,%s ! timeoverlay font-desc="Sans 60" ! jpegenc' % size \
        if picture == 'bars' else \
        'multifilesrc location=%s start-index=0 stop-index=7 loop=true caps="image/jpeg,framerate=30/1" ! identity sleep-time=33000 ' \
        '! image/jpeg,width=1920,height=1080' % picture if '%' in picture else \
        'filesrc location=%s ! pngdec ! imagefreeze is-live=true ! videoconvert ! video/x-raw,%s ! jpegenc quality=92' % (picture, size)
    recorder.SOUND = 'audiotestsrc is-live=true freq=440'
    early.camera_state = window.camera_state = lambda: os.environ.get('STATE', 'on')
    early.camera_node = lambda: '/dev/null' if window.camera_state() == 'on' else None

    class Controls(controls.Controls):
        def __init__(self, node):       # as the laptop's camera
            self.ranges = {'brightness': (-64, 64, 0), 'contrast': (0, 64, 32), 'colour': (0, 128, 64), 'gamma': (72, 500, 100),
                           'sharpness': (0, 6, 3), 'backlight': (0, 2, 1), 'time': (10, 2500, 156), 'gain': (0, 100, 0),
                           'warmth': (2800, 6500, 4600)}
            self.alone = {'exposure': 3, 'white': 1}

        def write(self, picture, mains, slower=None):
            with open(HOME + '/controls', 'a') as f:
                f.write(json.dumps([picture, mains, self.values(picture, mains), slower]) + '\n')
    window.Controls = Controls


class Saved:
    """The saved network in use, as libnm shows it: OWN_WIFI is its kind."""
    def __init__(self, kind):
        self.kind = kind

    get_active_connection = get_connection = get_setting_wireless = get_ssid = lambda self: None if self.kind == 'none' else self
    get_data = lambda self: 'Ev; Ağı'.encode()
    get_hidden = lambda self: False
    get_setting_wireless_security = lambda self: None if self.kind == 'open' else self
    get_key_mgmt = lambda self: self.kind
    get_secrets_async = lambda self, name, cancel, done: GLib.idle_add(lambda: (done(self, None), False)[1])
    get_secrets_finish = lambda self, result: GLib.Variant('a{sa{sv}}', {'802-11-wireless-security': {'psk': GLib.Variant('s', 'a;b:c\\\\d9')}})


class Network:
    """Knows 'Okul Ağı' (new), 'Ev' (saved) and says yes after a second, but not to a wrong password."""
    client = True

    def __init__(self, changed):
        self.changed, self.state = changed, {}

    def wifi_enabled(self):
        return True

    def default_device(self):
        return Saved(os.environ.get('OWN_WIFI', 'wpa-psk'))

    def scan(self):
        pass

    def networks(self, only=None):
        return [{'ssid': name, 'saved': name == 'Ev', 'state': self.state.get(name), 'dev': only} for name in ('Ev', 'Okul Ağı')]

    def connect(self, n, password, done):
        with open(HOME + '/joined', 'a') as f:
            f.write(json.dumps([n['ssid'], password]) + '\n')
        if n['ssid'] == 'Ev' or password == 'giz;li\\8':
            GLib.timeout_add(1000, lambda: (self.state.update({n['ssid']: 'connected'}), self.changed(), False)[2])
        done(None)


bar_panels.network.Network = Network


def more(w, found):
    if isinstance(w, window.Window):
        pinch(w)
        size = w.pipe and w.pipe.get_by_name('picture').get_static_pad('sink').get_current_caps()
        direct, crop = w.pipe and w.preview.direct, w.pipe and w.pipe.get_by_name('crop')
        found.update(on=w.pipe is not None and w.pipe.get_state(0)[1] == Gst.State.PLAYING, page=w.pages.get_visible_child_name(),
                     zoom=w.zoom.box(), fast=bool(direct) or 'memory:VAMemory' in (crop and crop.get_static_pad('src').get_current_caps() or Gst.Caps()).to_string(), direct=bool(direct),
                     hidden=w.hidden, busy=w.taking or w.cleaning > 0, sheets=len(w.sheets), corners=w.editor and w.editor.corners,
                     preview=list(direct.size) if direct else [size.get_structure(0).get_int(k)[1] for k in ('width', 'height')] if size else None)
        if w.editor and w.editor.image:
            left, top, scale = w.editor.place()
            x, y = w.editor.view.translate_coordinates(w, 0, 0)
            found['picture'] = x + left, y + top, scale * w.editor.image.width, scale * w.editor.image.height


def pinch(w):
    """Fingers on a touchpad, which a hidden display does not have: ~/pinch holds x, y and the scales."""
    try:
        with open(HOME + '/pinch') as f:
            x, y, *scales = json.load(f)
        os.remove(HOME + '/pinch')
    except (FileNotFoundError, ValueError):
        return
    for i, scale in enumerate([1, *scales, scales[-1]]):
        e = Gdk.Event.new(Gdk.EventType.TOUCHPAD_PINCH)
        e.touchpad_pinch.phase = Gdk.TouchpadGesturePhase(0 if i == 0 else 2 if i > len(scales) else 1)
        e.touchpad_pinch.scale, e.touchpad_pinch.x_root, e.touchpad_pinch.y_root = scale, x, y
        w.pages.emit('event', e)


run = window.run
window.run = lambda mark: (GLib.timeout_add(60, spy.write, more), run(mark))[1]
command = '%s/bin/camera' % os.path.dirname(os.environ['CAMERA_LIB']) if os.environ.get('CAMERA_LIB') else \
    '/home/%s/.local/bin/camera' % os.environ['REAL_USER']
with open(command) as f:
    exec(compile(f.read(), command, 'exec'), {'__name__': '__main__', '__file__': command})
