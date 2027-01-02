"""What the camera took: one photo or video at a time, the newest first."""
import os
import sys

from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gst, Gtk

from . import look
from .base import spawn

PLACES = ((GLib.UserDirectory.DIRECTORY_PICTURES, '~/Pictures', '.jpg'),
          (GLib.UserDirectory.DIRECTORY_VIDEOS, '~/Videos', '.mp4'))


def folder(video):
    kind, fallback, _end = PLACES[video]
    return os.path.join(GLib.get_user_special_dir(kind) or os.path.expanduser(fallback), 'Camera')


def taken():
    """Every photo and video, the oldest first."""
    found = []
    for video, (_kind, _fallback, end) in enumerate(PLACES):
        try:
            with os.scandir(folder(video)) as entries:
                found += [(e.stat().st_mtime, e.path) for e in entries if e.name.endswith(end) and e.is_file()]
        except FileNotFoundError:
            pass
        except OSError as e:
            print('camera: %s' % e, file=sys.stderr)
    return [path for _when, path in sorted(found)]


def clock(ns):
    seconds = max(0, ns) // Gst.SECOND
    return '%02d:%02d' % (seconds // 60, seconds % 60)


class Gallery:
    """view is the picture, bar what stands under it. leave() goes back to the camera."""

    def __init__(self, leave):
        self.leave = leave
        self.files, self.at, self.pixbuf, self.player, self.playing, self.ticking = [], 0, None, None, False, 0
        self.photo = Gtk.DrawingArea()
        self.photo.connect('draw', self.draw)
        self.video = Gtk.EventBox()
        self.video.connect('button-press-event', lambda *_: self.play())
        self.trouble = look.text_label('', 0.5, 'cam-note')
        self.view = Gtk.Stack()
        for name, w in (('photo', self.photo), ('video', self.video), ('trouble', self.trouble)):
            self.view.add_named(w, name)

        back = look.styled(Gtk.Button(label='Back to the camera'), 'cam-mode')
        back.connect('clicked', lambda *_: self.leave())
        self.name = look.text_label('', 0.0, 'cam-name')
        left = Gtk.Box(spacing=14)
        left.pack_start(back, False, False, 0)
        left.pack_start(self.name, False, False, 0)
        self.older = look.icon_button('go-previous-symbolic', tip='Older (Left)')
        self.start = look.icon_button('media-playback-start-symbolic')
        self.newer = look.icon_button('go-next-symbolic', tip='Newer (Right)')
        middle = Gtk.Box(spacing=8)
        self.copy_button = look.icon_button('edit-copy-symbolic', tip='Copy (C); paste it before this window closes')
        self.open_button = look.icon_button('document-open-symbolic', tip='Open in its own program (O)')
        files = look.icon_button('folder-symbolic', tip='Show the folder')
        delete = look.icon_button('user-trash-symbolic', tip='Move to the trash (Delete)')
        right = Gtk.Box(spacing=8)
        for box, buttons in ((middle, ((self.older, lambda: self.move(-1)), (self.start, self.play), (self.newer, lambda: self.move(1)))),
                             (right, ((self.copy_button, self.copy), (self.open_button, self.open),
                                      (files, lambda: spawn(['xdg-open', os.path.dirname(self.files[self.at])])), (delete, self.delete)))):
            for b, act in buttons:
                b.image.set_pixel_size(20)
                b.set_can_focus(False)
                b.connect('clicked', lambda *_a, act=act: act())
                box.pack_start(b, False, False, 0)
        back.set_can_focus(False)
        self.start.set_size_request(-1, 56)     # as high as the bar of the camera
        for w in (back, *right.get_children(), *middle.get_children()):
            w.set_valign(Gtk.Align.CENTER)
        self.bar = look.styled(Gtk.Box(), 'cam-bar')
        self.bar.pack_start(left, False, False, 0)
        self.bar.set_center_widget(middle)
        self.bar.pack_end(right, False, False, 0)

    def show(self):
        """Look for files and show the newest. False if there are none."""
        self.files = taken()
        self.at = len(self.files) - 1
        self.load()
        return bool(self.files)

    def renew(self, path):
        """The file has changed."""
        if self.files and self.files[self.at] == path and self.pixbuf:
            self.load()

    def move(self, step):
        if 0 <= self.at + step < len(self.files):
            self.at += step
            self.load()

    def load(self):
        self.stop()
        self.pixbuf = None
        if not self.files:
            return
        path = self.files[self.at]
        video = path.endswith('.mp4')
        try:
            if video:
                self.open_video(path)
            else:
                self.pixbuf = GdkPixbuf.Pixbuf.new_from_file(path)
            self.view.set_visible_child_name('video' if video else 'photo')
        except GLib.Error as e:
            self.fail(e.message)
        self.photo.queue_draw()
        self.older.set_sensitive(self.at > 0)
        self.newer.set_sensitive(self.at < len(self.files) - 1)
        self.start.set_sensitive(video)
        self.copy_button.set_sensitive(self.pixbuf is not None)
        self.show_name()

    def fail(self, text):
        print('camera: %s: %s' % (self.files[self.at], text), file=sys.stderr)
        self.trouble.set_text('It cannot be shown: ' + text)
        self.view.set_visible_child_name('trouble')

    def show_name(self):
        text = '%d of %d' % (self.at + 1, len(self.files))
        if self.player and self.view.get_visible_child_name() == 'video':
            now, length = (self.player.query_position(Gst.Format.TIME), self.player.query_duration(Gst.Format.TIME))
            if now[0] and length[0]:
                text += '    %s / %s' % (clock(now[1]), clock(length[1]))
        self.name.set_text('%s    %s' % (text, os.path.basename(self.files[self.at])))     # the name may be cut off

    def draw(self, area, cr):
        if self.pixbuf:
            width, height = area.get_allocated_width(), area.get_allocated_height()
            scale = min(width / self.pixbuf.get_width(), height / self.pixbuf.get_height())
            cr.translate((width - self.pixbuf.get_width() * scale) / 2, (height - self.pixbuf.get_height() * scale) / 2)
            cr.scale(scale, scale)
            Gdk.cairo_set_source_pixbuf(cr, self.pixbuf, 0, 0)
            cr.paint()

    # -------- videos
    def open_video(self, path):
        """It waits on its first picture."""
        if self.player is None:
            sink = Gst.ElementFactory.make('gtksink', None)
            sink.set_property('enable-last-sample', False)      # see start() in window.py
            self.player = Gst.ElementFactory.make('playbin', None)
            self.player.set_property('video-sink', sink)
            self.video.add(sink.get_property('widget'))
            self.video.show_all()
            bus = self.player.get_bus()
            bus.add_signal_watch()
            bus.connect('message::eos', self.on_end)
            bus.connect('message::error', self.on_error)
            bus.connect('message::async-done', lambda *_: self.show_name())
        self.player.set_property('uri', Gst.filename_to_uri(path))
        self.player.set_state(Gst.State.PAUSED)

    def on_end(self, *_):
        self.set_playing(False)
        self.player.set_state(Gst.State.PAUSED)
        self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, 0)

    def on_error(self, _bus, message):
        self.stop()
        self.fail(message.parse_error()[0].message)

    def play(self):
        if self.files and self.view.get_visible_child_name() == 'video':
            self.set_playing(not self.playing)
            self.player.set_state(Gst.State.PLAYING if self.playing else Gst.State.PAUSED)

    def set_playing(self, playing):
        self.playing = playing
        self.start.image.set_from_icon_name('media-playback-%s-symbolic' % ('pause' if playing else 'start'), Gtk.IconSize.BUTTON)
        self.start.set_tooltip_text('Pause (Space)' if playing else 'Play (Space)')
        if self.ticking:
            GLib.source_remove(self.ticking)
        self.ticking = GLib.timeout_add(250, lambda: (self.show_name(), True)[1]) if playing else 0

    def stop(self):
        self.set_playing(False)
        if self.player:
            self.player.set_state(Gst.State.NULL)

    # -------- what can be done with it
    def copy(self):
        if self.pixbuf:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_image(self.pixbuf)
            self.name.set_text('Copied')

    def open(self):
        if self.files:
            if self.playing:
                self.play()
            spawn(['xdg-open', self.files[self.at]])

    def delete(self):
        if not self.files:
            return
        self.stop()
        try:
            Gio.File.new_for_path(self.files[self.at]).trash(None)
        except GLib.Error as e:
            self.name.set_text('Not deleted: ' + e.message)
            print('camera: %s' % e.message, file=sys.stderr)
            return
        del self.files[self.at]
        self.at = min(self.at, len(self.files) - 1)
        if self.files:
            self.load()
        else:
            self.leave()

    def on_key(self, key):
        act = {Gdk.KEY_Left: lambda: self.move(-1), Gdk.KEY_Right: lambda: self.move(1), Gdk.KEY_space: self.play,
               Gdk.KEY_Delete: self.delete, Gdk.KEY_c: self.copy, Gdk.KEY_o: self.open,
               Gdk.KEY_g: self.leave, Gdk.KEY_Escape: self.leave}.get(key)
        if act:
            act()
        return act is not None
