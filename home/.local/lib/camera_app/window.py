"""The camera window: preview, photo, video, QR code and document."""
import json
import math
import os
import signal
import sys
import threading
import time
import traceback
from urllib.parse import urlsplit

from gi.repository import Gdk, GdkPixbuf, GLib, Gst, Gtk

from bar_panels import colors, ui
from bar_panels.common import STATE, out, run_async, spawn
from bar_panels.devices import CAMERA_SWITCH, camera_state
from .codes import BY_GSTREAMER, load, read_file, text_of, wifi_of
from .controls import SETTINGS, Controls
from .gallery import Gallery, folder, taken
from .recorder import HARDWARE, Recorder
from .zoom import Zoom
try:
    from . import document
    from .page import Editor
except ImportError as e:            # no Pillow: no documents
    print('camera: %s' % e, file=sys.stderr)
    document = None

SOURCE = 'v4l2src name=source device=%s ! image/jpeg,width=1920,height=1080,framerate=30/1'
# The driver says 16 to 235 for black to white, but the pictures use 0 to 255: they would get too dark.
RANGE = ' ! capssetter caps=image/jpeg,colorimetry=1:4:7:1'
NODES = '/sys/class/video4linux'
CHOICES = os.path.join(STATE, 'camera-window.json')
MODES = (('photo', 'Photo'), ('video', 'Video'), ('qr', 'QR code')) + ((('doc', 'Document'),) if document else ())
TIMERS = (0, 3, 5, 10)
WAIT = 4                # seconds for the camera to appear after it was turned on
SCANS = 3               # pictures a second that are searched for a QR code
REST = 1500             # ms; then the camera rests if the window cannot be seen
STEP = 1.15             # zoom of one click of the wheel

CSS = b"""
window.camera { background-color: #0a0c0f; }
.camera label { font-family: "Maple Mono"; color: #c0c6cb; }
.camera .cam-bar { background-color: #0f1216; border-top: 1px solid #1a1e22; padding: 10px 16px; }
.camera label.cam-count { font-size: 120px; font-weight: 200; color: #e2e4e8;
  text-shadow: 0 0 12px rgba(0, 0, 0, 0.8); }
.camera label.cam-time { font-size: 11pt; font-weight: bold; color: #e2e4e8; background-color: rgba(10, 12, 15, 0.7);
  border-radius: 6px; padding: 4px 10px; }
button.cam-zoom { background-image: none; background-color: rgba(10, 12, 15, 0.7); border: none; box-shadow: none;
  text-shadow: none; border-radius: 6px; padding: 4px 10px; min-height: 0; min-width: 0; }
button.cam-zoom:hover { background-color: rgba(10, 12, 15, 0.95); }
.camera button.cam-zoom label { font-size: 11pt; font-weight: bold; color: #e2e4e8; }
.camera label.cam-hint { color: #e2e4e8; background-color: rgba(10, 12, 15, 0.85); border-radius: 6px;
  padding: 6px 12px; }
.camera label.cam-error { color: #e5646e; }
.camera .cam-flash { background-color: #e2e4e8; }
.camera label.cam-note { font-size: 11pt; }
.camera label.cam-name { font-size: 9pt; color: #8a959d; }
.camera .cam-card { background-color: rgba(15, 18, 22, 0.94); border: 1px solid #2b3238; border-radius: 6px;
  padding: 14px 16px; }
.camera label.cam-title { font-weight: bold; color: #e2e4e8; }
button.cam-mode, button.cam-shutter, button.cam-last { background-image: none; background-color: transparent;
  border: none; box-shadow: none; text-shadow: none; padding: 6px 12px; min-height: 0; min-width: 0; border-radius: 6px; }
button.cam-shutter { padding: 0; }
.camera button.cam-mode label { color: #8a959d; font-size: 10pt; }
.camera button.cam-mode:hover label { color: #dcdfe3; }
.camera button.cam-mode.on { background-color: #1c2128; }
.camera button.cam-mode.on label { color: #e2e4e8; }
.camera button.cam-mode:disabled label { color: #434b52; }
button.cam-last { padding: 0; border: 1px solid #2b3238; }
button.cam-last:hover { border-color: #6baaee; }
.camera label.cam-value { font-size: 9pt; color: #6baaee; }
"""


def camera_node():
    """/dev/videoN of the first camera; its other nodes carry only data about the picture."""
    try:
        for name in sorted(os.listdir(NODES)):
            with open(os.path.join(NODES, name, 'index')) as f:
                if f.read().strip() == '0' and os.access('/dev/' + name, os.R_OK | os.W_OK):
                    return '/dev/' + name
    except OSError:
        pass
    return None


def new_file(where, end):
    os.makedirs(where, exist_ok=True)
    base = os.path.join(where, time.strftime('%Y-%m-%d_%H-%M-%S'))
    name, n = base + end, 2
    while os.path.exists(name):
        name, n = '%s_%d%s' % (base, n, end), n + 1
    return name


def scans():
    return os.path.join(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS) or
                        os.path.expanduser('~/Documents'), 'Scans')


def short(path):
    return path.replace(os.path.expanduser('~'), '~', 1)


def small(jpeg, width=64, height=36):
    """The picture as a pixbuf that fits in there, or None."""
    loader = GdkPixbuf.PixbufLoader()

    def fit(loader, w, h):
        scale = min(width / w, height / h)
        loader.set_size(max(1, round(w * scale)), max(1, round(h * scale)))
    loader.connect('size-prepared', fit)
    try:
        loader.write(jpeg)
        loader.close()
    except GLib.Error as e:
        print('camera: %s' % e.message, file=sys.stderr)
        return None
    return loader.get_pixbuf()


def is_blank(jpeg):
    """Is it one grey nearly everywhere? The camera sends that, with a small sign in the middle,
    while its cover is closed. In a real picture hardly 5 % are alike."""
    pixbuf = small(jpeg)
    if pixbuf is None:
        return False
    data, step, line = pixbuf.get_pixels(), pixbuf.get_n_channels(), pixbuf.get_rowstride()
    greys = [0] * 256
    for y in range(pixbuf.get_height()):
        for x in range(y * line, y * line + pixbuf.get_width() * step, step):
            r, g, b = data[x:x + 3]
            if max(r, g, b) - min(r, g, b) <= 8:
                greys[g] += 1
    top = greys.index(max(greys))
    return sum(greys[max(0, top - 3):top + 4]) > 0.8 * pixbuf.get_width() * pixbuf.get_height()


def button(name, act, *classes):
    b = ui.styled(Gtk.Button(label=name), *classes)
    b.set_can_focus(False)          # Space is the shutter
    b.connect('clicked', lambda *_: act())
    return b


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title='Camera')
        self.set_default_size(960, 620)
        self.set_icon_name('camera-photo')
        ui.styled(self, 'camera')
        self.choice = {'mode': 'photo', 'mirror': True, 'sound': True, 'timer': 0, 'picture': {}, 'mains': 50}
        self.read_choices()
        self.pipe = self.recorder = self.caps = self.controls = None
        self.wanted = []                # each gets the next picture of the camera
        self.count = self.counting = self.clock = self.waiting = self.hint_source = self.looking = self.writing = 0
        self.codes, self.at, self.from_file = [], 0, False      # the QR codes on the card
        self.chooser = None
        self.last_folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or os.path.expanduser('~')
        self.wifi = self.joiner = None  # the network of the QR code that is shown
        self.share = None               # shows the network in use as a QR code
        self.sheets, self.saved = [], None      # the pages of the document; where the last one went
        self.hidden = self.resting = False      # nobody can see the window; the camera is off for that
        self.sleeping = self.fitting = 0
        self.room = 1280, 720           # of the preview
        self.zoom, self.dragged = Zoom(), None      # dragged: where the pointer was
        self.closing = False
        self.build()
        self.add_events(Gdk.EventMask.VISIBILITY_NOTIFY_MASK)
        self.connect('visibility-notify-event', self.on_visibility)
        self.connect('key-press-event', self.on_key)
        self.connect('delete-event', self.on_close)
        self.show_choices()
        self.show_newest()

    # -------- layout
    def build(self):
        self.view = Gtk.Box()           # holds the picture of the camera
        self.note = ui.text_label('', 0.5, 'cam-note')
        self.note.set_line_wrap(True)
        self.note.set_justify(Gtk.Justification.CENTER)
        self.again = button('Try again', self.open_camera, 'qs-btn')
        self.again.set_halign(Gtk.Align.CENTER)
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        page.set_valign(Gtk.Align.CENTER)
        page.pack_start(self.note, False, False, 0)
        page.pack_start(self.again, False, False, 0)
        self.gallery = Gallery(self.leave_gallery)
        self.pages = Gtk.Stack()
        self.editor = Editor(button, self.work, self.on_page) if document else None
        self.pages.connect('size-allocate', self.on_room)
        self.pages.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.BUTTON_PRESS_MASK |
                              Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK)
        for name, act in (('scroll-event', self.on_wheel), ('button-press-event', self.on_press),
                          ('motion-notify-event', self.on_drag), ('button-release-event', self.on_release)):
            self.pages.connect(name, act)
        for name, w in (('note', page), ('view', self.view), ('gallery', self.gallery.view)) + \
                ((('editor', self.editor.view),) if self.editor else ()):
            self.pages.add_named(w, name)
        self.flash = ui.styled(Gtk.Box(), 'cam-flash')
        self.digits = ui.text_label('', 0.5, 'cam-count')
        self.time = ui.text_label('', 0.5, 'cam-time')
        self.hint = ui.text_label('', 0.5, 'cam-hint')
        self.zoomed = button('', lambda: self.set_zoom(1), 'cam-zoom')
        self.zoomed.set_tooltip_text('Show the whole picture (0)')
        self.zoomed.set_can_focus(False)
        self.blank = ui.text_label('Nothing to see: the cover of the camera may be closed.', 0.5, 'cam-hint')
        self.face = Gtk.Overlay()
        self.face.add(self.pages)
        middle, start, end, fill = Gtk.Align.CENTER, Gtk.Align.START, Gtk.Align.END, Gtk.Align.FILL
        for w, x, y in ((self.flash, fill, fill), (self.digits, middle, middle), (self.time, middle, start),
                        (self.hint, middle, end), (self.blank, middle, end)):
            self.lay_over(w, x, y)
            self.face.set_overlay_pass_through(w, True)
        self.lay_over(self.zoomed, start, start)
        ui.margins(self.zoomed, 14, 0, 0, 14)
        ui.margins(self.time, 14, 0, 0, 0)
        ui.margins(self.hint, 0, 0, 14, 0)
        ui.margins(self.blank, 0, 0, 56, 0)
        self.build_code()
        self.build_settings()
        self.build_document()
        self.bars = Gtk.Stack()
        self.bars.add_named(self.build_bar(), 'camera')
        self.bars.add_named(self.gallery.bar, 'gallery')
        if self.editor:
            self.bars.add_named(self.editor.bar, 'editor')
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.pack_start(self.face, True, True, 0)
        box.pack_start(self.bars, False, False, 0)
        self.add(box)

    def lay_over(self, w, x, y):
        """Put it over the picture; it stays hidden until it is needed."""
        w.show_all()
        w.hide()
        w.set_no_show_all(True)
        w.set_halign(x)
        w.set_valign(y)
        self.face.add_overlay(w)

    def build_code(self):
        """The card with the text of a QR code."""
        self.code_text = ui.text_label('', 0.0)
        self.code_text.set_line_wrap(True)
        self.code_text.set_line_wrap_mode(2)        # Pango.WrapMode.WORD_CHAR: links have no spaces
        self.code_text.set_lines(5)
        self.code_text.set_max_width_chars(56)
        self.code_copy = button('Copy', self.copy_code, 'qs-btn')
        self.code_open = button('Open', lambda: spawn(['xdg-open', self.codes[self.at]]), 'qs-btn', 'primary')
        self.code_join = button('Connect', self.join_wifi, 'qs-btn', 'primary')
        self.code_note = ui.text_label('', 0.0, 'cam-name')
        self.code_next = button('', lambda: self.show_code((self.at + 1) % len(self.codes)), 'qs-btn')
        row = Gtk.Box(spacing=8)
        for b in (self.code_open, self.code_join, self.code_copy, self.code_next, button('Close', self.close_code, 'qs-btn')):
            row.pack_start(b, False, False, 0)
        self.code_card = ui.styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12), 'cam-card')
        self.code_card.pack_start(self.code_text, False, False, 0)
        self.code_card.pack_start(self.code_note, False, False, 0)
        self.code_card.pack_start(row, False, False, 0)
        self.lay_over(self.code_card, Gtk.Align.CENTER, Gtk.Align.END)
        ui.margins(self.code_card, 0, 0, 14, 0)

    def build_document(self):
        """The card with the pages so far."""
        self.sheet = Gtk.Image()
        self.doc_text = ui.text_label('', 0.0)
        self.doc_save = button('Save PDF', self.save_document, 'qs-btn', 'primary')
        self.doc_save.set_tooltip_text('Save it in %s (S)' % short(scans()))
        self.doc_drop = button('Remove last', self.drop_sheet, 'qs-btn')
        self.doc_open = button('Open', lambda: spawn(['xdg-open', self.saved]), 'qs-btn', 'primary')
        self.doc_close = button('Close', self.forget_document, 'qs-btn')
        row = Gtk.Box(spacing=8)
        for b in (self.doc_save, self.doc_drop, self.doc_open, self.doc_close):
            row.pack_start(b, False, False, 0)
        self.doc_card = ui.styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12), 'cam-card')
        for w in (self.sheet, self.doc_text, row):
            self.doc_card.pack_start(w, False, False, 0)
        self.lay_over(self.doc_card, Gtk.Align.END, Gtk.Align.START)
        ui.margins(self.doc_card, 14, 14, 0, 0)

    def build_settings(self):
        """The card with the settings of the picture. Its sliders come when the camera is there."""
        self.sliders = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        mains = Gtk.Box(spacing=2)
        text = ui.text_label('Lamp flicker', 0.0)
        text.set_tooltip_text('Lamps flicker with the mains: 50 Hz in Europe, 60 Hz in America')
        mains.pack_start(text, True, True, 0)
        self.mains = {}
        for hertz in (50, 60):
            self.mains[hertz] = button('%d Hz' % hertz, lambda hertz=hertz: self.choose(mains=hertz), 'cam-mode')
            mains.pack_start(self.mains[hertz], False, False, 0)
        self.settings_card = ui.styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14), 'cam-card')
        self.settings_card.set_size_request(280, -1)
        for w in (ui.text_label('Picture', 0.0, 'cam-title'), self.sliders, mains,
                  button('Back to normal', lambda: self.choose(picture={}), 'qs-btn')):
            self.settings_card.pack_start(w, False, False, 0)
        self.lay_over(self.settings_card, Gtk.Align.END, Gtk.Align.END)
        ui.margins(self.settings_card, 0, 14, 14, 0)

    def build_bar(self):
        self.newest_image = Gtk.Image()
        self.newest = ui.styled(Gtk.Button(), 'cam-last')
        self.newest.add(self.newest_image)
        self.newest.set_size_request(66, 38)
        self.newest.connect('clicked', lambda *_: self.open_gallery())
        modes = Gtk.Box(spacing=2)
        self.modes = {}
        for mode, name in MODES:
            self.modes[mode] = button(name, lambda mode=mode: self.choose(mode=mode), 'cam-mode')
            modes.pack_start(self.modes[mode], False, False, 0)
        self.shutter = ui.styled(Gtk.Button(), 'cam-shutter')
        self.shutter.set_halign(Gtk.Align.CENTER)       # the stack is as wide as the buttons for QR codes
        self.shutter.set_valign(Gtk.Align.CENTER)
        self.ring = Gtk.DrawingArea()
        self.ring.set_size_request(56, 56)
        self.ring.connect('draw', self.draw_shutter)
        self.shutter.add(self.ring)
        self.shutter.connect('clicked', lambda *_: self.shoot())
        self.choose_file = button('Choose a picture', self.ask_file, 'qs-btn')
        self.choose_file.set_tooltip_text('Read the QR code in a picture file (F)')
        self.choose_file.set_valign(Gtk.Align.CENTER)
        self.middle = Gtk.Stack()
        self.middle.add_named(self.shutter, 'shutter')
        self.share_wifi = button('Share Wi-Fi', self.open_share, 'qs-btn')
        self.share_wifi.set_tooltip_text('Show the network in use as a QR code for a phone (W)')
        self.share_wifi.set_valign(Gtk.Align.CENTER)
        codes = Gtk.Box(spacing=8)
        codes.pack_start(self.choose_file, False, False, 0)
        codes.pack_start(self.share_wifi, False, False, 0)
        codes.set_halign(Gtk.Align.CENTER)
        self.middle.add_named(codes, 'file')
        self.timer = ui.icon_button('alarm-symbolic')
        self.timer.show_all()
        self.timer.set_no_show_all(True)
        self.timer_value = ui.text_label('', 0.0, 'cam-value')
        self.sound = ui.icon_button('audio-input-microphone-symbolic')
        self.sound.show_all()
        self.sound.set_no_show_all(True)
        self.mirror = ui.icon_button('object-flip-horizontal-symbolic', tip='Mirror the preview (M)')
        self.page_file = ui.icon_button('document-open-symbolic', tip='Use a picture file as the page (F)')
        self.page_file.show_all()
        self.page_file.set_no_show_all(True)
        self.settings = ui.icon_button('display-brightness-symbolic', tip='Settings of the picture (P)')
        for b, act in ((self.timer, self.next_timer), (self.sound, lambda: self.choose(sound=not self.choice['sound'])),
                       (self.mirror, lambda: self.choose(mirror=not self.choice['mirror'])),
                       (self.page_file, self.ask_file), (self.settings, self.show_settings)):
            b.image.set_pixel_size(20)
            b.connect('clicked', lambda *_a, act=act: act())
        left, right = Gtk.Box(spacing=14), Gtk.Box(spacing=8)
        for w in (modes, self.newest):
            left.pack_start(w, False, False, 0)
        for w in (self.timer_value, self.timer, self.sound, self.page_file, self.mirror, self.settings):
            right.pack_start(w, False, False, 0)
        for w in (*left.get_children(), *right.get_children()):
            w.set_valign(Gtk.Align.CENTER)
        for b in (self.shutter, self.timer, self.sound, self.page_file, self.mirror, self.settings, self.newest):
            b.set_can_focus(False)
        bar = ui.styled(Gtk.Box(), 'cam-bar')
        bar.pack_start(left, False, False, 0)
        bar.set_center_widget(self.middle)
        bar.pack_end(right, False, False, 0)
        return bar

    def draw_shutter(self, area, cr):
        size = area.get_allocated_width()
        live = self.pipe is not None
        colour = lambda value: cr.set_source_rgb(*colors.LOOK.rgb(value))
        cr.translate(size / 2, size / 2)
        colour('#dcdfe2' if live else '#434b52')
        cr.set_line_width(3)
        cr.arc(0, 0, size / 2 - 2, 0, 2 * math.pi)
        cr.stroke()
        colour('#434b52' if not live else '#6baaee' if self.choice['mode'] == 'video' else '#dcdfe2')
        if self.recorder:
            cr.rectangle(-9, -9, 18, 18)
        else:
            cr.arc(0, 0, size / 2 - 7, 0, 2 * math.pi)
        cr.fill()

    # -------- what is chosen
    def read_choices(self):
        try:
            with open(CHOICES) as f:
                self.choice.update((k, v) for k, v in json.load(f).items() if type(v) is type(self.choice.get(k)))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError) as e:
            print('camera: %s: %s' % (CHOICES, e), file=sys.stderr)
        c = self.choice
        c['mode'] = c['mode'] if c['mode'] in dict(MODES) else 'photo'
        c['timer'] = c['timer'] if c['timer'] in TIMERS else 0
        c['mains'] = c['mains'] if c['mains'] in (50, 60) else 50
        c['picture'] = {k: v for k, v in c['picture'].items() if type(v) is int}

    def write_choices(self):
        self.writing = 0
        try:
            os.makedirs(STATE, exist_ok=True)
            with open(CHOICES, 'w') as f:
                json.dump(self.choice, f)
        except OSError as e:
            print('camera: %s: %s' % (CHOICES, e), file=sys.stderr)
        return False

    def choose(self, **values):
        if self.recorder or self.counting:      # not in the middle of it, except how it looks
            values = {k: v for k, v in values.items() if k in ('mirror', 'picture', 'mains')}
        if not values:
            return
        self.choice.update(values)
        if not self.writing:                    # a slider that is moved asks for this very often
            self.writing = GLib.timeout_add(400, self.write_choices)
        if self.controls and ('picture' in values or 'mains' in values):
            self.write_controls()
        self.show_choices()

    def next_timer(self):
        self.choose(timer=TIMERS[(TIMERS.index(self.choice['timer']) + 1) % len(TIMERS)])

    def show_choices(self):
        c, idle, live = self.choice, not self.recorder and not self.counting, self.pipe is not None
        for mode, b in self.modes.items():
            ui.set_class(b, 'on', mode == c['mode'])
            b.set_sensitive(idle)
        ui.set_class(self.mirror, 'on', c['mirror'])
        ui.set_class(self.timer, 'on', c['timer'])
        self.timer.set_tooltip_text('Timer: %s (T)' % ('%d seconds' % c['timer'] if c['timer'] else 'off'))
        self.timer_value.set_text('%d s' % c['timer'] if c['timer'] and c['mode'] != 'qr' else '')
        self.sound.set_visible(c['mode'] == 'video')
        self.page_file.set_visible(c['mode'] == 'doc')
        self.show_document()
        self.sound.image.set_from_icon_name('audio-input-microphone-symbolic' if c['sound'] else
                                            'microphone-disabled-symbolic', Gtk.IconSize.BUTTON)
        self.sound.set_tooltip_text('Videos %s sound (S)' % ('with' if c['sound'] else 'without'))
        ui.set_class(self.sound, 'on', c['sound'])
        self.sound.set_sensitive(idle)
        self.timer.set_sensitive(idle)
        self.timer.set_visible(c['mode'] != 'qr')
        for hertz, b in self.mains.items():
            ui.set_class(b, 'on', hertz == c['mains'])
        self.settings.set_sensitive(live)
        ui.set_class(self.settings, 'on', self.settings_card.get_visible())
        if live:
            self.flip.set_property('video-direction', 'horiz' if c['mirror'] else 'identity')
            self.scan.set_property('drop', c['mode'] != 'qr')
        if c['mode'] != 'qr':
            self.close_code()
        self.middle.set_visible_child_name('file' if c['mode'] == 'qr' else 'shutter')
        self.shutter.set_sensitive(live)
        self.shutter.set_tooltip_text('Stop (Space)' if self.recorder else
                                      'Start the video (Space)' if c['mode'] == 'video' else
                                      'Take the page (Space)' if c['mode'] == 'doc' else 'Take a photo (Space)')
        self.ring.queue_draw()

    # -------- the settings of the picture
    def show_settings(self, wanted=None):
        self.settings_card.set_visible(not self.settings_card.get_visible() if wanted is None else wanted)
        self.show_choices()

    def fill_settings(self):
        for w in self.sliders.get_children():
            self.sliders.remove(w)
        self.scales = {}
        for key, name, _number in SETTINGS:
            if self.controls and key in self.controls.ranges:
                low, high, own = self.controls.ranges[key]
                scale = self.scales[key] = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
                scale.set_draw_value(False)
                scale.set_can_focus(False)
                scale.set_value(self.choice['picture'].get(key, own))
                scale.connect('value-changed', self.on_slider, key)
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                box.pack_start(ui.text_label(name, 0.0), False, False, 0)
                box.pack_start(scale, False, False, 0)
                self.sliders.pack_start(box, False, False, 0)
        self.sliders.show_all()

    def on_slider(self, scale, key):
        value, own = int(scale.get_value()), self.controls.ranges[key][2]
        picture = {k: v for k, v in self.choice['picture'].items() if k != key}
        if value != own:
            picture[key] = value
        if picture != self.choice['picture']:
            self.choose(picture=picture)

    def write_controls(self):
        picture = self.choice['picture']
        try:
            self.controls.write(picture, self.choice['mains'])
        except OSError as e:
            self.show_error('The camera did not take the setting: %s' % e.strerror)
        for key, scale in self.scales.items():      # after "Back to normal"
            if key not in picture:
                scale.set_value(self.controls.ranges[key][2])

    # -------- the camera
    def say(self, text, again=True):
        self.note.set_text(text)
        self.again.set_visible(again)
        self.pages.set_visible_child_name('note')

    def open_camera(self):
        self.close_camera()
        self.say('Starting the camera…', again=False)
        state = camera_state()
        if state == 'none':
            self.say('No camera was found.')
        elif state == 'on':
            self.wait_for_node(time.monotonic() + WAIT)
        else:
            def done(error):
                if error:
                    self.say('The camera could not be turned on:\n' + error)
                elif self.closing:
                    self.get_application().quit()
                else:
                    self.wait_for_node(time.monotonic() + WAIT)
            with open(self.get_application().mark, 'w'):    # the command turns it off again
                pass
            run_async(['sudo', '-n', CAMERA_SWITCH, 'on'], done)

    def wait_for_node(self, end):
        self.waiting = 0
        node = camera_node()
        if node:
            self.start(node)
        elif time.monotonic() > end:
            self.say('The camera did not answer.')
        else:
            self.waiting = GLib.timeout_add(100, self.wait_for_node, end)
        return False

    def start(self, node):
        try:
            self.controls = Controls(node)
        except OSError as e:
            print('camera: no settings: %s' % e, file=sys.stderr)
            self.controls = None
        self.fill_settings()
        if self.controls:
            self.write_controls()
        # The graphics chip does everything at once: decode, mirror, scale to the window, RGB. Only with
        # this label of the input and the one in fit() the colours are right.
        decode = 'capssetter caps=image/jpeg,colorimetry=1:4:16:4 ! jpegparse ! vajpegdec ! videocrop name=crop ' \
            '! vapostproc name=flip' if HARDWARE else \
            'jpegdec ! videocrop name=crop ! videoscale ! videoflip name=flip ! videoconvert'
        # Without enable-last-sample=false the sink copies its last picture when the zoom, the mirror or the
        # size changes, and Intel's video driver (iHD) crashes in that copy from time to time.
        self.pipe = Gst.parse_launch(
            (SOURCE % node if '%s' in SOURCE else SOURCE) + RANGE + ' ! tee name=t '
            't. ! queue max-size-buffers=2 leaky=downstream ! valve name=show ! ' + decode +
            ' ! capsfilter name=size ! gtksink name=picture sync=false async=false enable-last-sample=false '
            't. ! queue max-size-buffers=4 leaky=downstream ! appsink name=frames emit-signals=true sync=false '
            'max-buffers=4 drop=true '
            't. ! queue max-size-buffers=1 leaky=downstream ! valve name=scan drop=true ! videorate drop-only=true '
            '! image/jpeg,framerate=%d/1 ! jpegdec ! videocrop name=search ! videoscale ! video/x-raw,width=1280,height=720 '
            '! videoconvert ! zbar binary=true ! fakesink sync=false async=false enable-last-sample=false' % SCANS)
        self.flip, self.scan, self.shown = (self.pipe.get_by_name(name) for name in ('flip', 'scan', 'show'))
        self.shown.set_property('drop', self.hidden)
        self.fit()
        self.show_zoom()
        self.pipe.get_by_name('frames').connect('new-sample', self.on_frame)
        for child in self.view.get_children():
            self.view.remove(child)
        picture = self.pipe.get_by_name('picture').get_property('widget')
        self.view.pack_start(picture, True, True, 0)
        picture.show()
        bus = self.pipe.get_bus()
        bus.add_signal_watch()
        bus.connect('message::error', self.on_error)
        bus.connect('message::element', self.on_element)
        self.wanted = [lambda _jpeg: self.pages.set_visible_child_name('view')]     # show it once there is a picture
        self.looking = GLib.timeout_add(1000, self.look_for_cover)
        self.show_choices()
        self.pipe.set_state(Gst.State.PLAYING)

    def on_room(self, _w, space):
        if (space.width, space.height) != self.room:
            self.room = space.width, space.height
            if not self.fitting:
                self.fitting = GLib.timeout_add(150, self.fit)

    def fit(self):
        """Let the graphics chip make the preview as small as it is shown: scaling it down later costs three
        times as much. Above 1280 it is the other way round, there a smaller picture is cheaper to draw."""
        self.fitting = 0
        if self.pipe:
            width, height = max(160, min(1280, self.room[0])), max(90, min(720, self.room[1]))
            if width * 9 > height * 16:
                width = round(height * 16 / 9)
            else:
                height = round(width * 9 / 16)
            self.pipe.get_by_name('size').set_property('caps', Gst.Caps.from_string(
                'video/x-raw,format=BGRx,width=%d,height=%d' % (width, height) +
                (',colorimetry=(string)2:1:7:1' if HARDWARE else '')))
        return False

    # -------- zoom
    def set_zoom(self, near, x=0.5, y=0.5):
        self.zoom.to(near, x, y)
        self.show_zoom()

    def show_zoom(self):
        if self.pipe:
            for crop in (self.pipe.get_by_name('crop'), self.pipe.get_by_name('search'), self.recorder and self.recorder.crop):
                if crop:
                    self.zoom.apply(crop)
        self.zoomed.set_label('%.1f×' % self.zoom.near)
        self.zoomed.set_visible(self.pipe is not None and self.zoom.near > 1)

    def spot(self, e):
        """Where the pointer is in the picture of the camera that is shown, 0 to 1, and how large that is."""
        _, x, y = self.get_window().get_origin()
        left, top = self.view.translate_coordinates(self, 0, 0)
        width, height = self.view.get_allocated_width(), self.view.get_allocated_height()
        wide = min(width, height * 16 / 9)
        high = wide * 9 / 16
        x, y = (e.x_root - x - left - (width - wide) / 2) / wide, (e.y_root - y - top - (height - high) / 2) / high
        return (1 - x if self.choice['mirror'] else x), y

    def on_wheel(self, _w, e):
        if self.pipe is None or self.pages.get_visible_child_name() != 'view':
            return False
        smooth, _x, turned = e.get_scroll_deltas()
        if not smooth:
            turned = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(e.direction, 0)
        if turned:
            x, y = self.spot(e)
            self.set_zoom(self.zoom.near * STEP ** -turned, max(0, min(1, x)), max(0, min(1, y)))
        return True

    def on_press(self, _w, e):
        if self.pipe and e.button == 1 and self.zoom.near > 1 and self.pages.get_visible_child_name() == 'view':
            self.dragged = self.spot(e)
        return False

    def on_drag(self, _w, e):
        if self.dragged and self.pipe:
            (x, y), (was_x, was_y) = self.spot(e), self.dragged
            self.zoom.move(was_x - x, was_y - y)
            self.dragged = x, y
            self.show_zoom()
        return False

    def on_release(self, *_):
        self.dragged = None
        return False

    # -------- nobody looks
    def on_visibility(self, _w, event):
        """Another tag, another window above it, or the lock screen."""
        self.hidden = event.state == Gdk.VisibilityState.FULLY_OBSCURED
        if self.pipe:
            self.shown.set_property('drop', self.hidden)
        if self.hidden:
            if not self.sleeping:
                self.sleeping = GLib.timeout_add(REST, self.rest)
            return False
        if self.sleeping:
            GLib.source_remove(self.sleeping)
            self.sleeping = 0
        if self.resting:
            self.resting = False
            self.open_camera()
        return False

    def rest(self):
        """The camera goes off until the window is seen again. A video, a countdown go on."""
        if self.recorder or self.counting or self.waiting or self.chooser:
            return True                 # look again later
        self.sleeping = 0
        if self.pipe:
            self.close_camera()
            self.say('', again=False)
            self.resting = True
        return False

    def close_camera(self):
        self.stop_count()
        for name in ('waiting', 'looking'):
            if getattr(self, name):
                GLib.source_remove(getattr(self, name))
                setattr(self, name, 0)
        if self.recorder:
            self.recorder.stop()
        if self.pipe:
            self.pipe.get_bus().remove_signal_watch()
            self.pipe.set_state(Gst.State.NULL)
            self.pipe, self.wanted = None, []
        self.controls = self.dragged = None
        self.blank.hide()
        self.zoomed.hide()
        self.show_settings(False)

    def on_error(self, _bus, message):
        error, detail = message.parse_error()
        print('camera: %s (%s)' % (error.message, detail), file=sys.stderr)
        self.close_camera()
        self.close_code()
        if error.matches(Gst.ResourceError.quark(), Gst.ResourceError.BUSY) or 'busy' in (detail or '').lower():
            self.say('Another program is using the camera.')
        elif camera_state() == 'off':
            self.say('The camera was turned off.')
        else:
            self.say('The camera stopped:\n' + error.message)

    def on_frame(self, sink):
        """From the camera's thread: every picture, as the JPEG that the camera made."""
        sample = sink.emit('pull-sample')
        if sample is None:
            return Gst.FlowReturn.EOS
        buffer, recorder = sample.get_buffer(), self.recorder
        self.caps = sample.get_caps()
        if recorder:
            recorder.add(buffer)
        if self.wanted:
            wanted, self.wanted = self.wanted, []
            GLib.idle_add(self.hand_out, wanted, buffer.extract_dup(0, buffer.get_size()))
        return Gst.FlowReturn.OK

    def hand_out(self, wanted, jpeg):
        for act in wanted:
            if self.pipe:
                act(jpeg)
        return False

    def look_for_cover(self):
        self.wanted.append(lambda jpeg: self.blank.set_visible(is_blank(jpeg) and not self.codes))
        return True

    # -------- QR codes
    def on_element(self, _bus, message):
        text = text_of(message)
        if text and text not in self.codes and self.choice['mode'] == 'qr' and not self.from_file and not self.chooser \
                and not (self.joiner and self.joiner.wanted):
            self.codes = [text]
            self.show_code(0)

    def show_code(self, at):
        self.at, text = at, self.codes[at]
        wifi = self.wifi = wifi_of(text)
        if wifi:
            text = 'Wi-Fi network: ' + wifi['name']
        self.code_text.set_text(text)
        self.code_copy.set_label('Copy the password' if wifi else 'Copy')
        self.code_copy.set_visible(not wifi or bool(wifi['password']))
        self.code_join.set_visible(bool(wifi))
        self.code_join.set_sensitive(True)
        self.code_note.hide()
        self.code_next.set_label('Next (%d of %d)' % (at + 1, len(self.codes)))
        self.code_next.set_visible(len(self.codes) > 1)
        try:
            link = urlsplit(text)
            host = link.hostname if link.scheme in ('http', 'https') else None
        except ValueError:
            host = None
        self.code_open.set_visible(bool(host))
        if host:                    # say where it really leads
            self.code_open.set_label('Open %s' % (host if len(host) < 40 else host[:4] + '…' + host[-34:]))
        self.code_card.show()

    def copy_code(self):
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.wifi['password'] if self.wifi else self.codes[self.at], -1)
        self.code_copy.set_label('Copied')

    def join_wifi(self):
        if self.joiner is None:
            from .wifi import Joiner        # libnm is only needed for this
            self.joiner = Joiner(self.tell_wifi)
        self.joiner.join(self.wifi)

    def tell_wifi(self, text, busy):
        self.code_note.set_text(text)
        self.code_note.show()
        self.code_join.set_sensitive(not busy)

    def open_share(self):
        if self.share is None:
            from .share import Share        # libnm and libqrencode are only needed for this
            self.share = Share(button, self.leave_share)
            for stack, w in ((self.pages, self.share.view), (self.bars, self.share.bar)):
                w.show_all()
                stack.add_named(w, 'share')

        def ready(error):
            if error:
                self.show_hint(error)
            elif self.choice['mode'] == 'qr' and not self.closing and self.bars.get_visible_child_name() == 'camera':
                self.close_camera()
                self.close_code()
                self.hide_hint()
                self.pages.set_visible_child_name('share')
                self.bars.set_visible_child_name('share')
        self.share.ask(ready)

    def leave_share(self):
        self.share.close()
        self.bars.set_visible_child_name('camera')
        self.open_camera()

    def close_code(self):
        if self.joiner:
            self.joiner.stop()
        self.codes, self.at, self.from_file = [], 0, False
        self.code_card.hide()

    def ask_file(self):
        """Let the user choose a picture; its QR codes come on the same card."""
        if self.chooser:
            self.chooser.present()
            return
        self.chooser = Gtk.FileChooserDialog(title='Choose a picture of the page' if self.choice['mode'] == 'doc' else
                                             'Choose a picture with a QR code', transient_for=self, modal=True,
                                             action=Gtk.FileChooserAction.OPEN)
        self.chooser.add_buttons('Cancel', Gtk.ResponseType.CANCEL, 'Choose', Gtk.ResponseType.ACCEPT)
        self.chooser.set_default_response(Gtk.ResponseType.ACCEPT)
        pictures = Gtk.FileFilter()
        pictures.set_name('Pictures')
        pictures.add_pixbuf_formats()
        for end in BY_GSTREAMER:
            pictures.add_pattern('*' + end)
            pictures.add_pattern('*' + end.upper())
        self.chooser.add_filter(pictures)
        self.chooser.set_current_folder(self.last_folder)
        preview = Gtk.Image()
        ui.margins(preview, 0, 12, 0, 0)
        self.chooser.set_preview_widget(preview)
        self.chooser.connect('update-preview', self.show_preview, preview)
        self.chooser.connect('response', self.on_file)
        self.chooser.show()

    def show_preview(self, chooser, preview):
        path, pixbuf = chooser.get_preview_filename(), None
        if path and os.path.isfile(path):
            try:
                pixbuf = load(path, 220)
                if pixbuf.get_has_alpha():      # black on nothing would be black on black
                    pixbuf = pixbuf.composite_color_simple(pixbuf.get_width(), pixbuf.get_height(),
                                                           GdkPixbuf.InterpType.NEAREST, 255, 8, 0xffffff, 0xffffff)
            except GLib.Error:
                pass                # not a picture: no preview
        preview.set_from_pixbuf(pixbuf)
        chooser.set_preview_widget_active(pixbuf is not None)

    def on_file(self, chooser, response):
        path = chooser.get_filename() if response == Gtk.ResponseType.ACCEPT else None
        self.last_folder = chooser.get_current_folder() or self.last_folder
        self.chooser = None
        chooser.destroy()
        if path:
            self.close_code()
            self.hide_hint()
            if self.choice['mode'] == 'doc':
                self.edit_page(path)
            else:
                self.work(lambda: read_file(path), lambda codes, error: self.show_codes(os.path.basename(path), codes, error))

    def work(self, act, then):
        """act() in its own thread, because it takes a moment; then(result, error) here."""
        def run():
            result = error = None
            try:
                result = act()
            except Exception as e:
                if not isinstance(e, (GLib.Error, OSError)):
                    traceback.print_exc()
                error = getattr(e, 'message', None) or str(e) or type(e).__name__
            GLib.idle_add(lambda: (then(result, error), False)[1])
        threading.Thread(target=run, daemon=True).start()

    def show_codes(self, name, codes, error):
        if self.choice['mode'] != 'qr' or self.closing:
            return
        if codes:
            self.codes, self.from_file = codes, True    # the camera does not replace it
            self.show_code(0)
        elif error:
            print('camera: %s' % error, file=sys.stderr)
            self.show_hint('%s is not a picture that can be read.' % name, True)
        else:
            self.show_hint('No QR code was found in %s.' % name)

    # -------- documents
    def edit_page(self, source):
        """source: a picture as bytes, or the path of one."""
        def ready(image, error):
            if error:
                self.show_error('That is not a picture that can be read.')
            elif self.choice['mode'] == 'doc' and not self.closing:
                self.close_camera()
                self.hide_hint()
                self.pages.set_visible_child_name('editor')
                self.bars.set_visible_child_name('editor')
                self.show_document()
                self.editor.open(image)
        self.work(lambda: document.read(source), ready)

    def on_page(self, sheet):
        """From the editor: a page, or None to take it again."""
        self.editor.close()
        self.bars.set_visible_child_name('camera')
        if sheet:
            self.sheets.append(sheet)
            self.saved = None
        self.open_camera()

    def show_document(self):
        count = len(self.sheets)
        self.doc_card.set_visible(self.choice['mode'] == 'doc' and self.bars.get_visible_child_name() == 'camera' and
                                  bool(count or self.saved))
        if count:
            self.sheet.set_from_pixbuf(small(self.sheets[-1], 180, 180))
            self.doc_text.set_text('%d page%s' % (count, '' if count == 1 else 's'))
        elif self.saved:
            self.doc_text.set_text('Saved: ' + short(self.saved))
        self.sheet.set_visible(bool(count))
        for b, wanted in ((self.doc_save, count), (self.doc_drop, count), (self.doc_open, not count), (self.doc_close, not count)):
            b.set_visible(bool(wanted))

    def drop_sheet(self):
        self.sheets.pop()
        self.show_document()

    def forget_document(self):
        self.saved = None
        self.show_document()

    def save_document(self):
        if not self.sheets:
            return
        try:
            path = new_file(scans(), '.pdf')
            document.write_pdf(self.sheets, path)
        except (OSError, ValueError) as e:
            self.show_error('Not saved: %s' % (getattr(e, 'strerror', None) or e))
            return
        self.sheets, self.saved = [], path
        self.show_document()

    # -------- photos and videos
    def shoot(self):
        if self.counting:
            self.stop_count()
        elif self.recorder:
            self.recorder.stop()
        elif self.pipe and self.choice['mode'] != 'qr' and self.pages.get_visible_child_name() == 'view':
            if self.choice['timer']:
                self.count = self.choice['timer']
                self.counting = GLib.timeout_add(1000, self.count_down)
                self.digits.set_text(str(self.count))
                self.digits.show()
                self.show_choices()
            else:
                self.fire()

    def count_down(self):
        self.count -= 1
        if self.count > 0:
            self.digits.set_text(str(self.count))
            return True
        self.counting = 0
        self.stop_count()
        self.fire()
        return False

    def stop_count(self):
        if self.counting:
            GLib.source_remove(self.counting)
            self.counting = 0
        self.digits.hide()
        self.show_choices()

    def fire(self):
        self.hide_hint()
        if self.choice['mode'] == 'video':
            self.start_video()
        else:
            act = self.edit_page if self.choice['mode'] == 'doc' else self.save_photo
            self.wanted.append(lambda jpeg: act(self.zoom.cut(jpeg)))
            self.flash.show()
            GLib.timeout_add(90, lambda: (self.flash.hide(), False)[1])

    def save_photo(self, jpeg):
        try:
            with open(new_file(folder(False), '.jpg'), 'wb') as f:
                f.write(jpeg)
        except OSError as e:
            self.show_error('Not saved: %s' % (e.strerror or e))
            return
        self.show_newest(jpeg)

    def start_video(self):
        try:
            self.recorder = Recorder(new_file(folder(True), '.mp4'), self.caps, self.zoom, self.choice['sound'],
                                     self.video_ended)
        except (OSError, GLib.Error) as e:
            self.show_error('No video: %s' % (getattr(e, 'strerror', None) or getattr(e, 'message', e)))
            return
        self.first = None
        if self.choice['sound'] and 'yes' in out(['pactl', 'get-source-mute', '@DEFAULT_SOURCE@']):
            self.show_hint('The microphone is muted: this video has no sound.')
        self.wanted.append(lambda jpeg: setattr(self, 'first', self.zoom.cut(jpeg)))
        self.show_time()
        self.time.show()
        self.clock = GLib.timeout_add(250, self.show_time)
        self.show_choices()

    def show_time(self):
        if self.recorder and not self.recorder.stopping:
            seconds = int(time.monotonic() - self.recorder.began)
            self.time.set_text('Recording %02d:%02d' % (seconds // 60, seconds % 60))
        return True

    def video_ended(self, error):
        recorder, self.recorder = self.recorder, None
        if self.clock:
            GLib.source_remove(self.clock)
            self.clock = 0
        self.time.hide()
        self.show_choices()
        if error:
            self.show_error('Video: ' + error)
        if os.path.exists(recorder.path) and not os.path.getsize(recorder.path):
            os.remove(recorder.path)
        self.show_newest(self.first)
        if self.closing:
            self.get_application().quit()

    # -------- what was taken
    def show_newest(self, jpeg=None):
        """The newest photo or video as a small picture; a click opens the gallery."""
        files, pixbuf = taken(), None
        if files and jpeg:
            pixbuf = small(jpeg)
        elif files and files[-1].endswith('.jpg'):
            try:
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(files[-1], 64, 36, False)
            except GLib.Error as e:
                print('camera: %s: %s' % (files[-1], e.message), file=sys.stderr)
        if pixbuf:
            self.newest_image.set_from_pixbuf(pixbuf)
        else:
            self.newest_image.set_from_icon_name('video-x-generic-symbolic' if files and files[-1].endswith('.mp4')
                                                 else 'image-x-generic-symbolic', Gtk.IconSize.BUTTON)
        self.newest.set_sensitive(bool(files))
        self.newest.set_tooltip_text('Photos and videos (G)' if files else 'No photos or videos yet')

    def open_gallery(self):
        """The camera rests meanwhile, so its light goes off."""
        if self.recorder or self.counting or not self.gallery.show():
            return
        self.close_camera()
        self.close_code()
        self.hide_hint()
        self.pages.set_visible_child_name('gallery')
        self.bars.set_visible_child_name('gallery')
        self.show_document()

    def leave_gallery(self):
        self.gallery.stop()
        self.bars.set_visible_child_name('camera')
        self.show_newest()
        self.open_camera()

    # -------- messages
    def show_error(self, text):
        print('camera: %s' % text, file=sys.stderr)
        self.show_hint(text, True)

    def show_hint(self, text, error=False):
        self.hide_hint()
        ui.set_class(self.hint, 'cam-error', error)
        self.hint.set_text(text)
        self.hint.show()
        self.hint_source = GLib.timeout_add_seconds(8, self.hide_hint, False)

    def hide_hint(self, running=True):
        if running and self.hint_source:
            GLib.source_remove(self.hint_source)
        self.hint_source = 0
        self.hint.hide()
        return False

    # -------- window
    def on_key(self, _w, e):
        if e.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.MOD4_MASK):
            return False
        key = Gdk.keyval_to_lower(e.keyval)
        if self.bars.get_visible_child_name() == 'gallery':
            return self.gallery.on_key(key)
        if self.bars.get_visible_child_name() == 'editor':
            return self.editor.on_key(key)
        if self.bars.get_visible_child_name() == 'share':
            if key in (Gdk.KEY_Escape, Gdk.KEY_w):
                self.leave_share()
            return key in (Gdk.KEY_Escape, Gdk.KEY_w)
        if key in (Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.shoot()
        elif key == Gdk.KEY_Escape:
            self.stop_count()
            self.close_code()
            self.show_settings(False)
        elif key == Gdk.KEY_v:
            self.choose(mode='photo' if self.choice['mode'] == 'video' else 'video')
        elif key == Gdk.KEY_q:
            self.choose(mode='photo' if self.choice['mode'] == 'qr' else 'qr')
        elif key == Gdk.KEY_d and document:
            self.choose(mode='photo' if self.choice['mode'] == 'doc' else 'doc')
        elif key == Gdk.KEY_s and self.choice['mode'] == 'doc':
            self.save_document()
        elif key == Gdk.KEY_w and self.choice['mode'] == 'qr':
            self.open_share()
        elif key == Gdk.KEY_f and self.choice['mode'] in ('qr', 'doc'):
            self.ask_file()
        elif key == Gdk.KEY_m:
            self.choose(mirror=not self.choice['mirror'])
        elif key == Gdk.KEY_s and self.choice['mode'] == 'video':
            self.choose(sound=not self.choice['sound'])
        elif key == Gdk.KEY_t and self.choice['mode'] != 'qr':
            self.next_timer()
        elif key == Gdk.KEY_p and self.pipe:
            self.show_settings()
        elif key == Gdk.KEY_g:
            self.open_gallery()
        elif key in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add) and self.pipe:
            self.set_zoom(self.zoom.near * STEP)
        elif key in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract) and self.pipe:
            self.set_zoom(self.zoom.near / STEP)
        elif key in (Gdk.KEY_0, Gdk.KEY_KP_0) and self.pipe:
            self.set_zoom(1)
        else:
            return False
        return True

    def on_close(self, *_):
        """A video that is running is finished first."""
        self.closing = True
        self.gallery.stop()
        self.close_camera()
        self.close_code()
        self.save_document()            # pages that were not saved yet would be lost
        for name in ('sleeping', 'fitting'):
            if getattr(self, name):
                GLib.source_remove(getattr(self, name))
                setattr(self, name, 0)
        if self.writing:
            GLib.source_remove(self.writing)
            self.write_choices()
        if self.recorder:
            self.hide()
            return True
        return False


class App(Gtk.Application):
    mark = None         # a file that says: the camera was turned on for this window

    def do_activate(self):
        window = self.get_active_window()
        if window is None:
            Gtk.Settings.get_default().set_property('gtk-icon-theme-name', 'Adwaita')   # see ui.run_window
            provider = Gtk.CssProvider()
            provider.load_from_data(colors.LOOK.css(ui.CSS.replace(b'.qs ', b'.camera ') + CSS))
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                     Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            window = Window(self)
            window.show_all()
            window.open_camera()
        window.present()


def run(mark):
    """Returns the exit status."""
    GLib.set_prgname('camera')
    app = App(application_id='local.camera')
    app.mark = mark
    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, number,
                             lambda: (app.get_active_window() and app.get_active_window().close(), True)[1])
    return app.run([])
