"""`camera --check`: is everything there that the program needs? The packages are those of Debian, Devuan and Ubuntu."""
import ctypes
import shutil

import gi
from gi.repository import Gst

NEEDED = {
    'gstreamer1.0-plugins-base': ('appsink', 'playbin', 'videoconvert', 'videorate', 'videoscale'),
    'gstreamer1.0-plugins-good': ('v4l2src', 'capssetter', 'jpegdec', 'jpegenc', 'mp4mux', 'pulsesrc', 'videocrop', 'videoflip'),
    'gstreamer1.0-plugins-bad': ('h264parse', 'jpegparse', 'zbar'),
    'gstreamer1.0-libav': ('avenc_aac',),
    'gstreamer1.0-gtk3': ('gtksink',)}
CHIP = 'vajpegdec', 'vapostproc', 'vah264enc'


def check():
    """Returns the exit status."""
    missing, notes = [], []
    Gst.init(None)
    for package, elements in NEEDED.items():
        if not all(map(Gst.ElementFactory.find, elements)):
            missing.append(package)
    chip = all(map(Gst.ElementFactory.find, CHIP))
    if not chip and not Gst.ElementFactory.find('x264enc'):
        missing.append('gstreamer1.0-plugins-ugly')
    for package, name, version in (('gir1.2-gst-plugins-base-1.0', 'GstVideo', '1.0'), ('gir1.2-nm-1.0', 'NM', '1.0')):
        try:
            gi.require_version(name, version)
        except ValueError:
            missing.append(package)
    for package, module in (('python3-gi-cairo', 'gi._gi_cairo'), ('python3-pil', 'PIL.ImageMath')):
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    try:
        ctypes.CDLL('libqrencode.so.4')
    except OSError:
        missing.append('libqrencode4')
    if not shutil.which('pactl'):
        notes.append('Without pactl (pulseaudio-utils) a muted microphone is not noticed.')
    notes.append('Videos are coded by the graphics chip.' if chip else 'Videos are coded by the processor: the graphics chip has no VA-API for it.')
    print('\n'.join(notes))
    if missing:
        print('Missing: %s' % ' '.join(missing))
        return 1
    print('Nothing is missing.')
    return 0
