"""One video."""
import threading
import time

from gi.repository import GLib, Gst

Gst.init(None)
BITRATE = 10000         # kbit/s
# With its own clock the microphone would give the pictures their times too. That clock jumps while the microphone
# wakes up, and then the video was broken or lost (found 2026-12-25).
SOUND = 'pulsesrc client-name=Camera provide-clock=false'
HARDWARE = all(Gst.ElementFactory.find(name) for name in ('vajpegdec', 'vapostproc', 'vah264enc'))



def prepare():
    """Loads what codes the sound. The first time it takes 70 ms, in which all of Python stands still, whatever
    thread it is in: better when the window changes to videos than when one starts. Later it costs nothing."""
    coder = Gst.ElementFactory.find('avenc_aac')
    if coder:                           # else the video says that it is missing
        threading.Thread(target=coder.load, daemon=True).start()


class Recorder:
    """It gets the camera's pictures from the window and codes them itself, so the preview does not
    notice when it starts or stops. ended(error) comes when the file is closed. The video keeps its
    size when the zoom changes; self.crop is the element for it."""

    def __init__(self, path, caps, zoom, sound, ended):
        self.path, self.ended, self.began, self.stopping = path, ended, time.monotonic(), 0
        self.pipe = self.pictures = self.crop = None
        self.ready = self.closed = False
        # The graphics chip keeps the camera's BT.601 colours whatever it is asked for, so the
        # hardware video is labelled that way (2:4:5:1); with bt709 the colours would be off.
        code = 'jpegparse ! vajpegdec ! videocrop name=crop ! vapostproc ' \
               '! video/x-raw(memory:VAMemory),format=NV12,width=1920,height=1080,colorimetry=2:4:5:1 ' \
               '! vah264enc rate-control=vbr bitrate=%d key-int-max=60' % BITRATE if HARDWARE else \
               'jpegdec ! videocrop name=crop ! videoscale ! videoconvert ' \
               '! video/x-raw,format=I420,width=1920,height=1080,colorimetry=bt709 ' \
               '! x264enc speed-preset=veryfast tune=zerolatency bitrate=%d key-int-max=60' % BITRATE
        text = 'appsrc name=pictures is-live=true format=time do-timestamp=true max-bytes=0 ! queue ! ' + code + \
               ' ! h264parse ! queue ! mux. mp4mux name=mux fragment-duration=1000 ' \
               'fragment-mode=first-moov-then-finalise ! filesink name=file '
        if sound:
            text += SOUND + ' ! audio/x-raw,rate=48000,channels=2 ! queue max-size-time=3000000000 ' \
                '! audioconvert ! avenc_aac bitrate=160000 ! aacparse ! queue ! mux.'
        # Starting takes 0.1 s and ending up to 0.4 s because of the microphone; the preview would stand still.
        self.starter = threading.Thread(target=self.start, args=(text, caps, zoom), daemon=True)
        self.starter.start()

    def start(self, text, caps, zoom):
        try:
            pipe = Gst.parse_launch(text)
        except GLib.Error as e:
            GLib.idle_add(self.close, e.message)
            return
        pipe.get_by_name('file').set_property('location', self.path)
        self.pictures, self.crop = pipe.get_by_name('pictures'), pipe.get_by_name('crop')
        self.pictures.set_property('caps', caps)
        zoom.apply(self.crop)
        bus = pipe.get_bus()
        bus.add_signal_watch()
        bus.connect('message::eos', lambda *_: self.close(None))
        bus.connect('message::error', lambda _b, m: self.close(m.parse_error()[0].message))
        self.pipe = pipe
        pipe.set_state(Gst.State.PLAYING)
        self.ready = True
        GLib.idle_add(zoom.apply, self.crop)        # it may have changed meanwhile

    def end(self):
        self.starter.join()
        if self.pipe:
            self.pipe.send_event(Gst.Event.new_eos())

    def add(self, buffer):
        """From the camera's thread."""
        if self.ready and not self.stopping:
            picture = buffer.copy_deep()        # the camera has only a few buffers
            picture.pts = picture.dts = Gst.CLOCK_TIME_NONE
            self.pictures.emit('push-buffer', picture)

    def stop(self):
        if not self.stopping:
            threading.Thread(target=self.end, daemon=True).start()
            self.stopping = GLib.timeout_add_seconds(6, self.give_up)

    def give_up(self):
        self.stopping = -1
        self.close('The video was not finished')
        return False

    def close(self, error):
        if self.closed:
            return
        self.closed = True
        if self.stopping > 0:
            GLib.source_remove(self.stopping)
        self.stopping = -1
        self.starter.join()
        if self.pipe:
            self.pipe.get_bus().remove_signal_watch()
            self.pipe.set_state(Gst.State.NULL)
        self.ended(error)
