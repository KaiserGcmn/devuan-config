"""A hidden display with dwm and a sound server without speakers, and hands for the camera window.
Nothing of it shows on the real screen. Each test uses its own display number and home folder."""
import getpass
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time

from PIL import Image

from where import COMMAND, DESKTOP, HERE, LIB, REAL, SWITCH      # noqa: F401

CHIP = os.environ.get('CHIP', '')      # 1: a hidden X server where the graphics chip draws by itself
KEEP = os.environ.get('SHOTS')          # a folder for the pictures of the screen, if they are wanted
PARENT = """import ctypes, time
ctypes.CDLL(None).prctl(1, 15)        # it ends with the test, also when that is killed
x = ctypes.CDLL('libX11.so.6'); x.XOpenDisplay.restype = ctypes.c_void_p
d = ctypes.c_void_p(x.XOpenDisplay(None)); w = x.XCreateSimpleWindow(d, x.XDefaultRootWindow(d), 0, 0, 1920, 1200, 0, 0, 0)
x.XSync(d, 0); print(w, flush=True); time.sleep(100000)"""

signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))      # a test that is stopped cleans up as well


class Desk:
    def __init__(self, number, sound='null'):
        self.name, self.bad, self.running = os.path.basename(sys.argv[0])[:-3] + (' chip' if CHIP else ''), 0, []
        number += 100 if CHIP else 0
        self.home = tempfile.mkdtemp(prefix='camera-test-')
        for d in ('run', 'bin', 'Pictures'):
            os.makedirs(os.path.join(self.home, d), 0o700)
        if os.path.isdir(REAL + '/.themes'):
            shutil.copytree(REAL + '/.themes', self.home + '/.themes', symlinks=True)     # not a link: appearance writes there
        self.env = {'DISPLAY': ':%d' % number, 'HOME': self.home, 'PATH': self.home + '/bin:/usr/bin:/bin', 'LANG': os.environ.get('ROOM_LANG') or 'en_US.UTF-8',
                    'XDG_RUNTIME_DIR': self.home + '/run', 'NO_AT_BRIDGE': '1', 'XDG_CONFIG_HOME': REAL + '/.config', 'LOGIN_SCREEN_FOLDER': self.home,
                    'GSETTINGS_BACKEND': 'memory', 'CAMERA_LIB': LIB, 'CHIP': CHIP, 'GDK_BACKEND': 'x11', 'REAL_USER': getpass.getuser()}
        if CHIP:                # Xephyr has no DRI3, so the graphics chip could not draw by itself there
            env = {k: v for k, v in os.environ.items() if k not in ('DISPLAY', 'WAYLAND_DISPLAY')}
            self.start(['cage', '--', 'Xwayland', self.env['DISPLAY'], '-dpi', '96', '-ac', '-noreset', '-nolisten', 'tcp', '-br'],
                       dict(env, XDG_RUNTIME_DIR=self.home + '/run', WLR_BACKENDS='headless', WLR_LIBINPUT_NO_DEVICES='1', WLR_RENDERER='gles2'),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            parent = self.start([sys.executable, '-I', '-c', PARENT], os.environ, stdout=subprocess.PIPE, text=True)
            self.start(['Xephyr', self.env['DISPLAY'], '-parent', parent.stdout.readline().strip(), '-screen', '1920x1200', '-dpi', '96',
                        '-ac', '-noreset', '-nolisten', 'tcp', '-br'], os.environ, stderr=subprocess.DEVNULL)
        while self.do('xdpyinfo').returncode:
            time.sleep(0.1)
        if CHIP:
            self.do('xrandr', '--output', 'XWAYLAND0', '--mode', '1920x1200')
        bus = self.start(['dbus-daemon', '--session', '--nofork', '--address=unix:path=%s/bus' % self.home, '--print-address=1'], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True)
        self.env['DBUS_SESSION_BUS_ADDRESS'] = bus.stdout.readline().strip()
        if sound == 'null':     # without its own server the tone would come out of the speakers
            self.env['PULSE_SERVER'] = 'unix:%s/pulse.sock' % self.home
            self.start(['/usr/bin/pulseaudio', '-n', '--daemonize=no', '--exit-idle-time=-1', '--disable-shm',
                        '--realtime=no', '--high-priority=no',      # forty servers asking at once fill the limit of rtkit, which the real one needs too
                        '-L', 'module-null-sink',
                        '-L', 'module-native-protocol-unix auth-anonymous=1 socket=%s/pulse.sock' % self.home], stderr=subprocess.DEVNULL)
        else:
            self.env.update(PULSE_SERVER='unix:/run/user/%d/pulse/native' % os.getuid(), PULSE_COOKIE=REAL + '/.config/pulse/cookie')
        # with a bar as it is by itself: the places in the tests are those of its usual size
        self.start([os.environ.get('DWM') or shutil.which('dwm')], dict(self.env, XDG_CONFIG_HOME=self.home + '/.config'), stderr=subprocess.DEVNULL)
        time.sleep(0.5)
        self.do('xdotool', 'mousemove', '960', '600')
        self.muted('no')

    def start(self, command, env=None, **more):
        p = subprocess.Popen(command, env=env or self.env, **more)
        self.running.append(p)
        return p

    def do(self, *command):
        return subprocess.run(command, env=dict(self.env, LC_ALL='en_US.UTF-8'), capture_output=True, text=True)      # a test reads the answer

    def camera(self, wait=None, **env):
        """Returns when the window shows the camera or says why not, or after so many seconds."""
        if os.path.exists(self.home + '/spots'):
            os.remove(self.home + '/spots')         # of the window before
        with open(self.home + '/messages', 'a') as f:
            p = self.start(['/usr/bin/python3', HERE + '/wrap.py'], dict(self.env, **env), stderr=f)
        if wait is None:
            self.wait(lambda q: 'page' in q and (q['on'] and q['page'] == 'view' or q['page'] == 'note' and 'Starting the camera…' not in q['texts']), 15)
        else:
            time.sleep(wait)
        return p

    def end(self, p):
        p.terminate()
        return p.wait(10)

    def child(self, p):
        return int(subprocess.run(['pgrep', '-P', str(p.pid)], capture_output=True, text=True).stdout.split()[0])

    def crash(self, p):
        os.kill(self.child(p), signal.SIGKILL)
        return p.wait(6)

    def muted(self, word):
        with open(self.home + '/bin/pactl', 'w') as f:
            f.write('#!/bin/sh\necho Mute: %s\n' % word)
        os.chmod(self.home + '/bin/pactl', 0o755)

    # -------- look
    def see(self):
        time.sleep(0.15)
        try:
            with open(self.home + '/spots') as f:
                return json.load(f)
        except FileNotFoundError:       # the window is not there yet
            return {'texts': []}

    def texts(self):
        return ' | '.join(self.see()['texts'])

    def spot(self, name):
        return next((v for k, v in self.see().items() if k.startswith(name)), None)

    def wait(self, test, seconds=6):
        end = time.monotonic() + seconds
        while not test(self.see()):
            if time.monotonic() > end:
                return False
        return True

    def screen(self, name, window=None):
        raw = subprocess.run(['xwd', '-silent'] + (['-id', window] if window else ['-root']), env=self.env, capture_output=True).stdout
        h = struct.unpack('>25I', raw[:100])
        start = h[0] + h[19] * 12
        image = Image.frombytes('RGB', (h[4], h[5]), raw[start:start + h[12] * h[5]], 'raw', 'BGRX' if h[11] == 32 else 'BGR', h[12], 1)
        if KEEP:
            image.save('%s/%s-%s.png' % (KEEP, self.name, name))
        return image

    def files(self, *ends):
        return sorted(os.path.join(d, f) for d, _, names in os.walk(self.home) for f in names
                      if f.endswith(ends) and 'Trash' not in d and '/Camera' in d or f.endswith('.pdf') and '.pdf' in ends)

    # -------- touch
    def key(self, *keys):
        self.do('xdotool', 'key', *keys)
        time.sleep(0.25)

    def click(self, x, y):
        self.do('xdotool', 'mousemove', str(int(x)), str(int(y)), 'click', '1')
        time.sleep(0.25)

    def wheel(self, x, y, clicks):
        self.do('xdotool', 'mousemove', str(x), str(y), 'click', '--repeat', str(abs(clicks)), '--delay', '30', '4' if clicks > 0 else '5')
        time.sleep(0.4)

    def pinch(self, x, y, *scales):
        with open(self.home + '/pinch.new', 'w') as f:
            json.dump([x, y, *scales], f)
        os.rename(self.home + '/pinch.new', self.home + '/pinch')
        time.sleep(0.4)

    def drag(self, x, y, to_x, to_y):
        self.do('xdotool', 'mousemove', str(x), str(y), 'mousedown', '1', 'mousemove', str((x + to_x) // 2), str((y + to_y) // 2),
                'sleep', '0.05', 'mousemove', str(to_x), str(to_y), 'sleep', '0.05', 'mouseup', '1')
        time.sleep(0.3)

    def press(self, name):
        self.click(*self.spot(name)[:2])

    def choose(self, path):
        """In the window that asks for a file."""
        self.wait(lambda q: q['dialog'])
        time.sleep(0.5)
        self.do('xdotool', 'type', '/')
        time.sleep(0.2)
        self.key('ctrl+a')
        self.do('xdotool', 'type', '--delay', '12', path)
        time.sleep(0.4)
        self.key('Return')
        if self.see()['dialog']:
            self.key('Return')

    # -------- judge
    def check(self, what, good, more=''):
        self.bad += not good
        print('ok ' if good else 'BAD', self.name, '-', what, '' if good else more, flush=True)

    def close(self):
        for p in reversed(self.running):
            p.terminate()
            p.wait()
        with open(self.home + '/messages') as f:
            said = [line for line in f.read().splitlines() if line and 'measure available space' not in line]
        print('   ', self.name, 'messages:', '\n      '.join(said) or 'none', flush=True)
        shutil.rmtree(self.home, ignore_errors=True)


def bars(a, b, row_a, row_b):
    """The largest difference in each colour bar of two pictures."""
    return [max(abs(p - q) for p, q in zip(a.getpixel((x, row_a)), b.getpixel((x, row_b)))) for x in range(130, 1900, 274)]


def probe(path, *what):
    return subprocess.run(['ffprobe', '-v', 'error', *what, '-of', 'csv=p=0', path], capture_output=True, text=True).stdout.strip()


def qr(text, squares=1):
    """A QR code as a picture without a margin."""
    rows = subprocess.run(['/usr/bin/node', HERE + '/qr.js', text], capture_output=True, text=True, check=True).stdout.split()
    image = Image.new('L', (len(rows),) * 2)
    image.putdata([0 if c == '1' else 255 for row in rows for c in row])
    return image.resize((len(rows) * squares,) * 2, Image.NEAREST)


def held(image, turned=0):
    """In front of the camera, on grey."""
    white = Image.new('L', (image.width + 80,) * 2, 255)
    white.paste(image, (40, 40))
    white, wall = white.rotate(turned, expand=True, fillcolor=200), Image.new('L', (1920, 1080), 200)
    wall.paste(white, ((1920 - white.width) // 2, (1080 - white.height) // 2))
    return wall.convert('RGB')
