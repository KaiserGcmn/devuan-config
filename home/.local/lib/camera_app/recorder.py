"""One video."""
import time

from gi.repository import GLib, Gst

Gst.init(None)
BITRATE = 10000         # kbit/s
SOUND = 'pulsesrc client-name=Camera'
HARDWARE = all(Gst.ElementFactory.find(name) for name in ('vajpegdec', 'vapostproc', 'vah264enc'))


class Recorder:
    """It gets the camera's pictures from the window and codes them itself, so the preview does not
    notice when it starts or stops. ended(error) comes when the file is closed. The video keeps its
    size when the zoom changes; self.crop is the element for it."""

    def __init__(self, path, caps, zoom, sound, ended):
        self.path, self.ended, self.began, self.stopping = path, ended, time.monotonic(), 0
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
        self.pipe = Gst.parse_launch(text)
        self.pipe.get_by_name('file').set_property('location', path)
        self.pictures, self.crop = self.pipe.get_by_name('pictures'), self.pipe.get_by_name('crop')
        self.pictures.set_property('caps', caps)
        zoom.apply(self.crop)
        bus = self.pipe.get_bus()
        bus.add_signal_watch()
        bus.connect('message::eos', lambda *_: self.close(None))
        bus.connect('message::error', lambda _b, m: self.close(m.parse_error()[0].message))
        self.pipe.set_state(Gst.State.PLAYING)

    def add(self, buffer):
        """From the camera's thread."""
        if not self.stopping:
            picture = buffer.copy_deep()        # the camera has only a few buffers
            picture.pts = picture.dts = Gst.CLOCK_TIME_NONE
            self.pictures.emit('push-buffer', picture)

    def stop(self):
        if not self.stopping:
            self.pipe.send_event(Gst.Event.new_eos())
            self.stopping = GLib.timeout_add_seconds(6, self.give_up)

    def give_up(self):
        self.stopping = -1
        self.close('The video was not finished')
        return False

    def close(self, error):
        if self.pipe is None:
            return
        if self.stopping > 0:
            GLib.source_remove(self.stopping)
        self.stopping = -1
        self.pipe.get_bus().remove_signal_watch()
        self.pipe.set_state(Gst.State.NULL)
        self.pipe = None
        self.ended(error)
