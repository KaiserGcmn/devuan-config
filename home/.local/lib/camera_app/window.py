"""The camera window: preview, photo, video, QR code and document."""
import errno
import json
import math
import os
import signal
import sys
import threading
import time
import traceback

from gi.repository import Gdk, GdkPixbuf, GLib, Gst, Gtk

from bar_panels import colors, ui
from bar_panels.common import STATE, out, run_async, spawn
from bar_panels.devices import CAMERA_SWITCH, camera_state
from . import early
from .codes import BY_GSTREAMER, link_of, load, read_file, text_of, wifi_of
from .controls import BEGIN, BY_HAND, SETTINGS, SHARES, Controls, is_by_hand, remembered
from .gallery import Gallery, folder, taken
from .preview import Preview
from .recorder import HARDWARE, Recorder, prepare
from .zoom import Zoom
try:
    from . import clean, document, light
    from .page import Editor
except ImportError as e:            # no Pillow: no documents, no light for a spot, and a photo is one picture of the camera
    print('camera: %s' % e, file=sys.stderr)
    clean = document = light = None

CHOICES = os.path.join(STATE, 'camera-window.json')
MODES = (('photo', 'Photo'), ('video', 'Video'), ('qr', 'QR code')) + ((('doc', 'Document'),) if document else ())
TIMERS = (0, 3, 5, 10)
WAIT = 4                # seconds for the camera to appear after it was turned on
SCANS = 3               # pictures a second that are searched for a QR code
REST = 1500             # ms; then the camera rests if the window cannot be seen
STEP = 1.15             # zoom of one click of the wheel
PAD_STEP = 1.05         # the same for a touchpad: two fingers make about six steps on 10 mm
STILL = 6               # pixels that the pointer may move during a click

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
        self.choice = {'mode': 'photo', 'mirror': False, 'sound': True, 'timer': 0, 'picture': {}, 'mains': 50, 'clean': True, 'smooth': True}
        self.read_choices()
        self.pipe = self.recorder = self.caps = self.controls = None
        self.wanted = []                # each gets the next picture of the camera
        self.count = self.counting = self.clock = self.waiting = self.hint_source = self.looking = self.writing = 0
        self.codes, self.at, self.from_file = [], 0, False      # the QR codes on the card
        self.link = None                # the one that Open opens
        self.chooser = None
        self.last_folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or os.path.expanduser('~')
        self.wifi = self.joiner = None  # the network of the QR code that is shown
        self.share = None               # shows the network in use as a QR code
        self.sheets, self.saved = [], None      # the pages of the document; where the last one went
        self.warned = False                     # that they could not be saved
        self.hidden = self.resting = False      # nobody can see the window; the camera is off for that
        self.sleeping = self.fitting = 0
        self.room = 1280, 720           # of the preview
        self.zoom, self.dragged = Zoom(), None      # dragged: where the pointer was
        self.pressed = None             # where a click began
        self.worth = None               # what it has learned about the light of the room
        self.light = self.spot_box = None       # sets the light for the spot that was clicked; the spot, also while the camera rests
        self.taking = False             # the pictures for one photo are on their way
        self.cleaning = 0               # photos that are being put together
        self.pinched = None             # the zoom when two fingers began to move apart or together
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
        self.view = self.preview = Preview(self.open_camera)    # the picture of the camera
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
                              Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK |
                              Gdk.EventMask.TOUCHPAD_GESTURE_MASK)
        for name, act in (('event', self.on_pinch), ('scroll-event', self.on_wheel), ('button-press-event', self.on_press),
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
        self.lit = button('Light: spot', self.end_light, 'cam-zoom')
        self.lit.set_tooltip_text('The light is set for the spot that you clicked. Click here to let the camera choose again (L)')
        self.lit.set_can_focus(False)
        self.lit.connect('enter-notify-event', lambda *_: self.light and self.preview.show_spot(self.spot_box, self.light.done))
        self.blank = ui.text_label('Nothing to see: the cover of the camera may be closed, or it is too dark.', 0.5, 'cam-hint')
        self.face = Gtk.Overlay()
        self.face.add(self.pages)
        middle, start, end, fill = Gtk.Align.CENTER, Gtk.Align.START, Gtk.Align.END, Gtk.Align.FILL
        for w, x, y in ((self.flash, fill, fill), (self.digits, middle, middle), (self.time, middle, start),
                        (self.hint, middle, end), (self.blank, middle, end)):
            self.lay_over(w, x, y)
            self.face.set_overlay_pass_through(w, True)
        signs = Gtk.Box(spacing=8)
        for w in (self.zoomed, self.lit):
            w.show_all()
            w.hide()
            w.set_no_show_all(True)
            signs.pack_start(w, False, False, 0)
        signs.set_halign(start)
        signs.set_valign(start)
        self.face.add_overlay(signs)
        ui.margins(signs, 14, 0, 0, 14)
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
        self.code_open = button('Open', lambda: spawn(['xdg-open', self.link]), 'qs-btn', 'primary')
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
        self.sliders = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.scales, self.by_hand = {}, {}
        mains, self.mains = self.choice_row('Lamp flicker', 'Lamps flicker with the mains: 50 Hz in Europe, 60 Hz in America',
                                            ((50, '50 Hz'), (60, '60 Hz')), lambda hertz: self.choose(mains=hertz))
        photos, self.cleans = self.choice_row('Clean photos', 'A photo is put together from 8 pictures, in the dark from 16 and '
                                              'made brighter: up to half of the grain goes. Off: one picture, as the camera made it',
                                              ((False, 'Off'), (True, 'On')), lambda on: self.choose(clean=on))
        dark, self.smooths = self.choice_row('In the dark', 'Smooth: always 30 pictures a second. Bright: the camera takes its time, '
                                             'about 20 pictures a second, and what moves is blurred',
                                             ((True, 'Smooth'), (False, 'Bright')), lambda on: self.choose(smooth=on))
        lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for w in (ui.text_label('Picture', 0.0, 'cam-title'), self.sliders, mains, dark, *((photos,) if clean else ()),
                  button('Back to normal', lambda: (self.end_light(), self.choose(picture={})), 'qs-btn')):
            lines.pack_start(w, False, False, 0)
        page = Gtk.ScrolledWindow()         # in a small window it is higher than the picture
        page.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        page.set_propagate_natural_height(True)
        page.add(lines)
        self.settings_card = ui.styled(Gtk.Box(), 'cam-card')
        self.settings_card.set_size_request(320, -1)
        self.settings_card.pack_start(page, True, True, 0)
        self.lay_over(self.settings_card, Gtk.Align.END, Gtk.Align.END)
        ui.margins(self.settings_card, 0, 14, 14, 0)

    @staticmethod
    def choice_row(name, tip, values, act):
        """A name and a button for each value. Returns the row and {value: button}."""
        row, buttons = Gtk.Box(spacing=2), {}
        text = ui.text_label(name, 0.0)
        text.set_tooltip_text(tip)
        row.pack_start(text, True, True, 0)
        for value, label in values:
            buttons[value] = button(label, lambda value=value: act(value), 'cam-mode')
            row.pack_start(buttons[value], False, False, 0)
        return row, buttons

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
        c['picture'] = remembered({k: v for k, v in c['picture'].items() if type(v) is int})

    def write_choices(self):
        self.writing = 0
        try:
            os.makedirs(STATE, exist_ok=True)
            with open(CHOICES, 'w') as f:
                json.dump(dict(self.choice, picture=remembered(self.choice['picture'])), f)
        except OSError as e:
            print('camera: %s: %s' % (CHOICES, e), file=sys.stderr)
        return False

    def choose(self, **values):
        if self.recorder or self.counting:      # not in the middle of it, except how it looks
            values = {k: v for k, v in values.items() if k in ('mirror', 'picture', 'mains', 'clean', 'smooth')}
        if not values:
            return
        self.choice.update(values)
        if 'mains' in values and self.light:    # it counts in flickers of the lamp
            self.light = None
            self.set_light(self.spot_box)
        if not self.writing:                    # a slider that is moved asks for this very often
            self.writing = GLib.timeout_add(400, self.write_choices)
        if self.controls and values.keys() & {'picture', 'mains', 'smooth'}:
            self.write_controls()
        if values.get('mode') == 'video':
            prepare()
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
        for buttons, value in ((self.mains, c['mains']), (self.cleans, c['clean']), (self.smooths, c['smooth'])):
            for name, b in buttons.items():
                ui.set_class(b, 'on', name == value)
        self.lit.set_visible(live and self.light is not None)
        for group, (buttons, sliders) in self.by_hand.items():
            hand = is_by_hand(c['picture'], group)
            for name, b in buttons.items():
                ui.set_class(b, 'on', name == hand and not (group == 'exposure' and self.light))
            sliders.set_visible(hand)
        self.settings.set_sensitive(live)
        ui.set_class(self.settings, 'on', self.settings_card.get_visible())
        if live:
            self.show_zoom()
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
        self.scales, self.by_hand = {}, {}
        names = Gtk.SizeGroup(mode=Gtk.SizeGroupMode.HORIZONTAL)
        for key, name, _number in SETTINGS:
            self.add_slider(self.sliders, key, name, names)
        for group, name, _number, _value, sliders in BY_HAND:
            if self.controls and group in self.controls.alone:
                row, buttons = self.choice_row(name, 'By hand, for example for a lamp that the camera gets wrong',
                                               ((False, 'Auto'), (True, 'By hand')),
                                               lambda hand, group=group: self.take_over(group, hand))
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                for key, label, _number in sliders:
                    self.add_slider(box, key, label, names)
                box.show_all()
                box.set_no_show_all(True)
                self.by_hand[group] = buttons, box
                row.set_margin_top(6)
                self.sliders.pack_start(row, False, False, 0)
                if group == 'exposure' and light:
                    self.sliders.pack_start(ui.text_label('Or click into the picture: right for that spot', 0.0, 'cam-name'), False, False, 0)
                self.sliders.pack_start(box, False, False, 0)
        self.sliders.show_all()

    # -------- the light for a spot
    def set_light(self, box):
        """box: a part of the camera's picture, as in Zoom.part(). Nothing happens with a camera whose exposure cannot be set."""
        if not light or not self.controls or 'exposure' not in self.controls.alone:
            return
        picture = self.choice['picture']
        if self.light is None:
            hand = (picture['time'], picture.get('gain', 0)) if 'time' in picture else None
            self.light = light.Light(self.controls.ranges, self.choice['mains'], hand, self.worth)
            if is_by_hand(picture, 'exposure'):         # from now on the spot decides
                self.choice['picture'] = remembered(picture)
        self.spot_box = box
        self.light.aim(box)
        self.preview.show_spot(box, False)
        self.show_choices()

    def on_light(self, now, found):
        """After a picture that was looked at."""
        if now is not self.light:           # it has ended meanwhile
            return False
        if found == light.LOST:
            self.end_light()
        elif found == light.WRITE:
            try:
                self.controls.write_light(now.values(), self.choice['mains'])
            except OSError as e:
                self.show_error('The camera did not take the setting: %s' % e.strerror)
                self.end_light()
            now.written(self.pipe.get_current_running_time() if self.pipe else None)
        if now.done and self.preview.spot and not self.preview.ready:
            self.preview.show_spot(self.spot_box, True)
        return False

    def forget_light(self):
        self.worth = self.light and self.light.worth or self.worth
        self.light = self.spot_box = self.preview.spot = None

    def end_light(self):
        """The camera decides by itself again."""
        if self.light:
            self.forget_light()
            if self.controls:
                self.write_controls()
            self.show_choices()

    def add_slider(self, box, key, name, names):
        if not self.controls or key not in self.controls.ranges:
            return
        low, high, own = self.controls.ranges[key]
        scale = self.scales[key] = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, *((0, 100, 1) if key in SHARES else (low, high, 1)))
        scale.set_draw_value(False)
        scale.set_can_focus(False)
        scale.set_value(self.shown_value(key, self.choice['picture'].get(key, own)))
        scale.connect('value-changed', self.on_slider, key)
        scale.connect('scroll-event', lambda s, _e: s.stop_emission_by_name('scroll-event'))    # it moves the card
        text = ui.text_label(name, 0.0)
        names.add_widget(text)
        row = Gtk.Box(spacing=12)
        row.pack_start(text, False, False, 0)
        row.pack_start(scale, True, True, 0)
        box.pack_start(row, False, False, 0)

    def shown_value(self, key, value):
        """Where the slider stands for it."""
        if key not in SHARES:
            return value
        low, high, _own = self.controls.ranges[key]
        return 100 * math.log(max(low, min(high, value)) / low) / math.log(high / low)

    def take_over(self, group, hand):
        """The camera does it by itself, or the user by hand."""
        keys = [key for name, _n, _c, _v, sliders in BY_HAND if name == group for key, _name, _number in sliders
                if key in self.controls.ranges]
        picture = {k: v for k, v in self.choice['picture'].items() if k not in keys}
        now = self.choice['picture']
        if group == 'exposure' and self.light:
            now = self.light.values()       # by hand it goes on from there
            self.forget_light()
        if hand:
            picture.update((k, now.get(k, BEGIN.get(k, self.controls.ranges[k][2]))) for k in keys)
            for k in keys:
                self.scales[k].set_value(self.shown_value(k, picture[k]))
        self.choose(picture=picture)

    def on_slider(self, scale, key):
        value, (low, high, own) = int(scale.get_value()), self.controls.ranges[key]
        by_hand = any(key == k for _g, _n, _c, _v, sliders in BY_HAND for k, _name, _number in sliders)
        if key in SHARES:
            value = round(low * (high / low) ** (scale.get_value() / 100))
            if abs(scale.get_value() - self.shown_value(key, own)) < 1:
                value = own             # the slider has whole steps
        if by_hand and key not in self.choice['picture']:
            return                      # it is set for the start, or the camera does it by itself again
        picture = {k: v for k, v in self.choice['picture'].items() if k != key}
        if value != own or by_hand:
            picture[key] = value
        if picture != self.choice['picture']:
            self.choose(picture=picture)

    def write_controls(self):
        picture = self.choice['picture']
        if self.light:
            self.light.compare_again()
        try:
            self.controls.write(dict(picture, **self.light.values()) if self.light else picture, self.choice['mains'], not self.choice['smooth'])
        except OSError as e:
            self.show_error('The camera did not take the setting: %s' % e.strerror)
        for key, scale in self.scales.items():      # after "Back to normal"
            if key not in picture:
                scale.set_value(self.shown_value(key, self.controls.ranges[key][2]))

    def let_go(self):
        """For the next program the exposure is automatic again, and as slow in the dark as it was."""
        if self.controls:
            try:
                self.controls.write(remembered(self.choice['picture']), self.choice['mains'])
            except OSError as e:
                if e.errno not in (errno.ENODEV, errno.ENOENT, errno.EACCES):    # else it was turned off meanwhile
                    print('camera: %s' % e, file=sys.stderr)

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
            if HARDWARE:
                self.preview.is_direct()        # takes 70 ms the first time, and the camera is not there yet

    def wait_for_node(self, end):
        self.waiting = 0
        node = early.camera_node()
        if node:
            self.start(node)
        elif time.monotonic() > end:
            self.say('The camera did not answer.')
        else:
            self.waiting = GLib.timeout_add(20, self.wait_for_node, end)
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
        # At best the graphics chip only decodes, and preview.py does the rest. Else it does everything at once
        # here: decode, mirror, scale to the window, RGB. Only with this label of the input and the one in
        # fit() the colours are right then.
        decode = 'jpegparse ! vajpegdec ! video/x-raw(memory:DMABuf)' if HARDWARE and self.preview.is_direct() else \
            'capssetter caps=image/jpeg,colorimetry=1:4:16:4 ! jpegparse ! vajpegdec ! videocrop name=crop ' \
            '! vapostproc name=flip ! capsfilter name=size' if HARDWARE else \
            'jpegdec ! videocrop name=crop ! videoscale ! videoflip name=flip ! videoconvert ! capsfilter name=size'
        # Without enable-last-sample=false the sink copies its last picture when the zoom, the mirror or the
        # size changes, and Intel's video driver (iHD) crashes in that copy from time to time.
        pipe = self.pipe = early.take(node) or early.new_pipeline(node)
        branches = [Gst.parse_bin_from_description(text, True) for text in (
            'queue max-size-buffers=2 leaky=downstream ! valve name=show ! ' + decode +
            ' ! appsink name=picture emit-signals=true sync=false async=false max-buffers=1 drop=true '
            'enable-last-sample=false',
            'queue max-size-buffers=4 leaky=downstream ! appsink name=frames emit-signals=true sync=false '
            'max-buffers=4 drop=true',
            'queue max-size-buffers=1 leaky=downstream ! valve name=scan drop=true ! videorate drop-only=true '
            '! image/jpeg,framerate=%d/1 ! jpegdec ! videocrop name=search ! videoscale ! video/x-raw,width=1280,height=720 '
            '! videoconvert ! zbar binary=true ! fakesink sync=false async=false enable-last-sample=false' % SCANS)]
        for branch in branches:
            pipe.add(branch)
        self.flip, self.scan, self.shown = (self.pipe.get_by_name(name) for name in ('flip', 'scan', 'show'))
        self.shown.set_property('drop', self.hidden)
        self.fit()
        self.show_zoom()
        self.pipe.get_by_name('frames').connect('new-sample', self.on_frame)
        pipe.get_by_name('t').get_static_pad('sink').add_probe(Gst.PadProbeType.BUFFER, self.on_arrival)
        self.preview.attach(self.pipe.get_by_name('picture'))
        bus = self.pipe.get_bus()
        bus.add_signal_watch()
        bus.connect('message::error', self.on_error)
        bus.connect('message::element', self.on_element)
        self.wanted = [lambda _jpeg: self.pages.set_visible_child_name('view')]     # show it once there is a picture
        self.looking = GLib.timeout_add(1000, self.look_for_cover)
        if self.spot_box:                   # the camera has only rested
            self.set_light(self.spot_box)
        self.show_choices()
        for branch in branches:         # the pictures may come already, so it has to be ready before it is linked
            branch.sync_state_with_parent()
            pipe.get_by_name('t').link(branch)
        pipe.set_state(Gst.State.PLAYING)
        if self.choice['mode'] == 'video':
            prepare()

    def on_room(self, _w, space):
        if (space.width, space.height) != self.room:
            self.room = space.width, space.height
            if not self.fitting:
                self.fitting = GLib.timeout_add(150, self.fit)

    def fit(self):
        """Let the graphics chip make the preview as small as it is shown: scaling it down later costs three
        times as much. Above 1280 it is the other way round, there a smaller picture is cheaper to draw."""
        self.fitting = 0
        if self.pipe and self.pipe.get_by_name('size'):
            width, height = max(160, min(1280, self.room[0])), max(90, min(720, self.room[1]))
            if width * 9 > height * 16:
                width = round(height * 16 / 9)
            else:
                height = round(width * 9 / 16)
            caps = Gst.Caps.from_string('video/x-raw,format=BGRx,width=%d,height=%d' % (width, height) +
                                        (',colorimetry=(string)2:1:7:1' if HARDWARE else ''))
            size = self.pipe.get_by_name('size')
            if size.get_state(0)[1] == Gst.State.NULL:
                size.set_property('caps', caps)
            else:       # between two pictures, as in Zoom.apply(): a picture on its way would have the old size
                self.flip.get_static_pad('sink').add_probe(
                    Gst.PadProbeType.BUFFER, lambda *_: (size.set_property('caps', caps), Gst.PadProbeReturn.REMOVE)[1])
        return False

    # -------- zoom
    def set_zoom(self, near, x=0.5, y=0.5):
        self.zoom.to(near, x, y)
        self.show_zoom()

    def show_zoom(self):
        if self.pipe:
            self.preview.look(self.zoom.part(), self.choice['mirror'])
            if self.flip:
                self.flip.set_property('video-direction', 'horiz' if self.choice['mirror'] else 'identity')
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
            source = e.get_source_device()
            pad = source is not None and source.get_source() == Gdk.InputSource.TOUCHPAD
            x, y = self.spot(e)
            self.set_zoom(self.zoom.near * (PAD_STEP if pad else STEP) ** -turned, max(0, min(1, x)), max(0, min(1, y)))
        return True

    def on_pinch(self, _w, e):
        """Two fingers on the touchpad move apart or together, as on a phone."""
        if e.type != Gdk.EventType.TOUCHPAD_PINCH:
            return False
        pinch = e.touchpad_pinch
        if pinch.phase == Gdk.TouchpadGesturePhase.BEGIN:
            seen = self.pipe is not None and self.pages.get_visible_child_name() == 'view'
            self.pinched = self.zoom.near if seen else None
        elif pinch.phase == Gdk.TouchpadGesturePhase.UPDATE and self.pinched and self.pipe:
            x, y = self.spot(pinch)
            self.set_zoom(self.pinched * pinch.scale, max(0, min(1, x)), max(0, min(1, y)))
        elif pinch.phase != Gdk.TouchpadGesturePhase.UPDATE:
            self.pinched = None
        return True

    def on_press(self, _w, e):
        if self.pipe and e.button == 1 and self.pages.get_visible_child_name() == 'view':
            self.pressed = e.x_root, e.y_root
            self.dragged = self.spot(e) if self.zoom.near > 1 else None
        return False

    def on_drag(self, _w, e):
        if self.pressed and math.dist(self.pressed, (e.x_root, e.y_root)) > STILL:
            self.pressed = None
        if self.dragged and self.pipe and not self.pressed:
            (x, y), (was_x, was_y) = self.spot(e), self.dragged
            self.zoom.move(was_x - x, was_y - y)
            self.dragged = x, y
            self.show_zoom()
        return False

    def on_release(self, _w, e):
        clicked, self.pressed, self.dragged = self.pressed, None, None
        if clicked and e.button == 1 and self.pipe:
            (x, y), (left, top, width, height) = self.spot(e), self.zoom.part()
            if 0 <= x <= 1 and 0 <= y <= 1:         # not beside the picture
                self.set_light(light and light.around(left + x * width, top + y * height, self.zoom.part()))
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
        self.let_go()
        self.taking = False
        if self.pipe:
            self.pipe.get_bus().remove_signal_watch()
            self.pipe.set_state(Gst.State.NULL)
            self.pipe, self.wanted = None, []
            self.preview.clear()
        self.controls = self.dragged = self.pressed = self.light = self.preview.spot = None
        self.lit.hide()
        self.blank.hide()
        self.zoomed.hide()
        self.show_settings(False)

    def on_error(self, _bus, message):
        error, detail = message.parse_error()
        print('camera: %s (%s)' % (error.message, detail), file=sys.stderr)
        if not error.matches(Gst.ResourceError.quark(), error.code) and self.preview.give_up():
            self.open_camera()
            return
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
        now = self.light
        if self.wanted and not (self.taking and now and not now.done):      # a photo waits until the light is right
            wanted, self.wanted = self.wanted, []
            GLib.idle_add(self.hand_out, wanted, buffer.extract_dup(0, buffer.get_size()))
        return Gst.FlowReturn.OK

    def on_arrival(self, _pad, info):
        """Each picture, in the thread of the camera, before anybody gets it. When an exposure gets shorter, this camera sends one
        that is broken off; the driver marks it. While the light for a spot is set, some are far too bright or dark."""
        buffer, now = info.get_buffer(), self.light
        if buffer.get_flags() & Gst.BufferFlags.CORRUPTED:
            return Gst.PadProbeReturn.DROP
        if now:
            taken = buffer.pts if buffer.pts != Gst.CLOCK_TIME_NONE else None
            if not (self.taking and now.done) and now.due(taken):       # the pictures for one photo have to be alike
                found = now.look(buffer.extract_dup(0, buffer.get_size()))
                if found or now.done and not self.preview.ready:
                    GLib.idle_add(self.on_light, now, found, priority=GLib.PRIORITY_DEFAULT)
            if now.hide:
                return Gst.PadProbeReturn.DROP
        return Gst.PadProbeReturn.OK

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
        self.link, host = link_of(text)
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
        """source: a picture as bytes, the path of one, or a function that makes one."""
        def ready(image, error):
            self.taking = False
            if error:
                self.show_error('That is not a picture that can be read.')
            elif self.choice['mode'] == 'doc' and not self.closing:
                self.close_camera()
                self.hide_hint()
                self.pages.set_visible_child_name('editor')
                self.bars.set_visible_child_name('editor')
                self.show_document()
                self.editor.open(image)
        self.work(lambda: document.read(source() if callable(source) else source), ready)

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
        self.sheets, self.saved, self.warned = [], path, False
        self.show_document()

    # -------- photos and videos
    def shoot(self):
        if self.taking:
            return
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
            self.take_many(self.edit_page if self.choice['mode'] == 'doc' else None)
            self.flash.show()
            GLib.timeout_add(90, lambda: (self.flash.hide(), False)[1])

    def take_many(self, page=None):
        """The next picture is the photo, and it is saved at once. Then as many as it takes to replace it by
        a clean one; if the camera goes off before that, the first one stays. page(source): for a document."""
        box, got, many, path, until = self.zoom.box(), [], 1, None, 0
        ours = self.light or {'time', 'brightness', 'gamma'} & set(self.choice['picture'])      # the user made it as bright as it is

        def on_picture(jpeg):
            nonlocal many, path, until
            if not got:
                if not page:
                    path = self.save_photo(self.zoom.cut(jpeg))
                if clean and self.choice['clean'] and (page or path) and not is_blank(jpeg):
                    many = clean.many(jpeg)
                    until = time.monotonic() + 0.06 * many      # a slow camera: fewer of them
            got.append(jpeg)
            if len(got) < many and time.monotonic() < until:
                self.wanted.append(on_picture)
                return
            if page:                    # self.taking ends when the page is there
                self.show_hint('Reading the page…')
                page((lambda: clean.merge(got, box, not ours)) if len(got) > 1 else self.zoom.cut(jpeg))
                return
            self.taking = False
            if len(got) > 1:
                self.cleaning += 1
                self.work(lambda: clean.merge(got, box, not ours), lambda photo, error: self.replace_photo(path, photo, error))
        self.taking = True
        self.wanted.append(on_picture)

    def save_photo(self, jpeg):
        """Returns its path."""
        try:
            path = new_file(folder(False), '.jpg')
            with open(path, 'wb') as f:
                f.write(jpeg)
        except OSError as e:
            self.show_error('Not saved: %s' % (e.strerror or e))
            return None
        self.show_newest(jpeg)
        return path

    def replace_photo(self, path, photo, error):
        self.cleaning -= 1
        try:
            if error:
                raise OSError(error)
            when, part = os.stat(path), os.path.join(os.path.dirname(path), '.%s.part' % os.path.basename(path))
            with open(part, 'wb') as f:
                f.write(photo)
            os.utime(part, ns=(when.st_atime_ns, when.st_mtime_ns))     # the gallery sorts by it
            os.replace(part, path)
        except FileNotFoundError:
            pass                        # deleted in the meantime
        except OSError as e:
            print('camera: %s stays as the camera made it: %s' % (path, e), file=sys.stderr)
        else:
            self.gallery.renew(path)
            self.show_newest()
        self.quit_when_done()

    def quit_when_done(self):
        """The window is closed, but a video or a photo was not finished yet."""
        if self.closing and not self.recorder and not self.cleaning:
            self.get_application().quit()

    def start_video(self):
        try:
            self.recorder = Recorder(new_file(folder(True), '.mp4'), self.caps, self.zoom, self.choice['sound'],
                                     self.video_ended)
        except (OSError, GLib.Error) as e:
            self.show_error('No video: %s' % (getattr(e, 'strerror', None) or getattr(e, 'message', e)))
            return
        self.first = None
        if self.choice['sound']:
            self.work(lambda: out(['pactl', 'get-source-mute', '@DEFAULT_SOURCE@']), self.tell_muted)
        self.wanted.append(lambda jpeg: setattr(self, 'first', self.zoom.cut(jpeg)))
        self.show_time()
        self.time.show()
        self.clock = GLib.timeout_add(250, self.show_time)
        self.show_choices()

    def tell_muted(self, answer, _error):
        if self.recorder and 'yes' in (answer or ''):
            self.show_hint('The microphone is muted: this video has no sound.')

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
        self.quit_when_done()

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
        elif key == Gdk.KEY_l and self.light:
            self.end_light()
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
        """A video that is running is finished first, and a photo too. Pages that cannot be saved hold it once."""
        self.save_document()            # pages that were not saved yet would be lost
        if self.sheets and not self.warned:
            self.warned = True
            self.show_error('The pages are not saved. Make room on the disk, or close once more to leave without them')
            return True
        self.closing = True
        self.gallery.stop()
        self.close_camera()
        self.close_code()
        for name in ('sleeping', 'fitting'):
            if getattr(self, name):
                GLib.source_remove(getattr(self, name))
                setattr(self, name, 0)
        if self.writing:
            GLib.source_remove(self.writing)
            self.write_choices()
        if self.recorder or self.cleaning:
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
