"""The Wallpaper page of the settings window (2027-01-02): what dwm-wallpaper can do, for the desktop, the login screen and
the lock screen. To choose from: the copies that papers.py keeps."""
import os
import re
import shlex
import shutil
import threading

import gi
gi.require_version('GdkPixbuf', '2.0')
gi.require_version('Gtk', '3.0')
from gi.repository import GdkPixbuf, Gio, GLib, Gtk, Pango     # noqa: E402

from . import colors, papers, picture   # noqa: E402
from .common import esc, run_async, spawn     # noqa: E402
from .ui import margins, set_class, show_if, styled, text_label     # noqa: E402

SCREENS = {'desktop': 'Desktop', 'login': 'Login screen', 'lock': 'Lock screen'}
DRAWN = {'login': '/usr/local/share/login-screen/background.png', 'lock': '/usr/local/share/lock-screen/background.png'}   # as in dwm-wallpaper
UNDO = os.path.join(os.environ.get('XDG_STATE_HOME') or os.path.join(colors.HOME, '.local/state'), 'dwm-wallpaper', 'undo.json')
SMALL, LARGE = (152, 95), (320, 200)        # in the list and at the top
NO_LOOK = {'blur': 0, 'dim': 0, 'fit': 'fill'}


def here():
    return shutil.which('dwm-wallpaper') is not None


def read_status(text):
    """{screen: what login and lock show} from `dwm-wallpaper status`: path, blur, dim and fit."""
    found = {}
    for screen, line in re.findall('(?m)^(Login|Lock): (.*)$', text):
        m = re.fullmatch(r'(.*) \(((?:blur|dim) [^()]*)\)', line)
        look = dict(part.split(' ', 1) for part in m[2].split(', ') if part.startswith(('blur ', 'dim '))) if m else {}
        path = m[1] if m else line
        found[screen.lower()] = {**NO_LOOK, **{name: float(value) for name, value in look.items()},
                                 'fit': 'contain' if m and 'contain' in m[2].split(', ') else 'fill',
                                 'path': path if path.startswith('/') else None,
                                 'says': 'The one of the login screen' if path.startswith('same') else 'Black'}
    return found


class WallpaperPage:
    """Part of Settings (settings.py)."""
    paper = 'desktop'           # the screen that the page is about
    paper_error = paper_busy = None
    paper_copying = False
    paper_round = 0             # of the thread that brings the small pictures; an older one stops
    paper_slow, paper_waits = 0, {}

    def open_wallpaper(self):
        """The page is opened: login and lock are asked for, which takes 0.1 s."""
        self.paper_waits, self.paper_looks, self.paper_seen = {}, {}, {}
        self.paper_error = None
        self.rebuild_wallpaper()
        self.read_papers()

    def read_papers(self, rebuild=True):
        def done(process, result):
            try:
                looks = read_status(process.communicate_utf8_finish(result)[1] or '')
            except GLib.Error:
                looks = {}
            if not self.in_destruction() and looks != self.paper_looks:
                self.paper_looks = looks
                if rebuild and self.paper != 'desktop':
                    self.rebuild_wallpaper()
                self.show_crosses()
        try:
            Gio.Subprocess.new(['dwm-wallpaper', 'status'], Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE
                               ).communicate_utf8_async(None, None, done)
        except GLib.Error:
            pass

    def paper_now(self):
        """What the screen has: path, fit, and blur and dim or powersave."""
        if self.paper != 'desktop':
            return self.paper_looks.get(self.paper) or dict(NO_LOOK, path=None, says='')
        about = colors.load_json(picture.CONFIG)
        about = about if isinstance(about, dict) else {}
        return {'path': picture.wallpaper(), 'fit': about.get('fit'), 'powersave': about.get('powersave') is True, 'says': 'Black'}

    def rebuild_wallpaper(self):
        box, now, screen = self.paper_box, self.paper_now(), self.paper
        self.clear(box)
        self.paper_images = []
        self.setting_chips(box, 'video-display-symbolic', 'Screen', 'Each of them can have a picture of its own', list(SCREENS.items()), screen, self.show_paper)
        self.paper_top(box, now)
        if screen == 'desktop':
            self.setting_chips(box, 'media-playback-pause-symbolic', 'Videos and GIFs play',
                               'An open window can stop them, which saves energy',
                               [(False, 'Until covered'), (True, 'Without windows')], now['powersave'],
                               lambda on: self.set_paper('desktop', '--powersave' if on else '--no-powersave'))
            self.setting_chips(box, 'zoom-fit-best-symbolic', 'Size', 'Fill cuts off what does not fit. Whole leaves black edges. Automatic chooses',
                               [(None, 'Automatic'), ('fill', 'Fill'), ('contain', 'Whole')], now['fit'],
                               lambda fit: self.set_paper('desktop', *(['--fit', fit] if fit else [now['path'] or ''])) if now['path'] else None)
            line = self.setting_line(box, 'system-lock-screen-symbolic')
            line.pack_start(self.setting_texts('Login and lock screen too', 'They get this picture, with the blur and the darkness that they have'), True, True, 0)
            self.paper_button(line, 'Use there', lambda: self.set_paper('all', now['path']), now['path'])
        else:
            look = {name: now[name] for name in ('blur', 'dim')}

            def change(name, value):
                look[name] = value
                self.paper_rest = screen, '--blur', '%d' % look['blur'], '--dim', '%d' % look['dim']
                if self.paper_slow:
                    GLib.source_remove(self.paper_slow)
                # The picture is drawn anew each time, so not before the slider rests.
                self.paper_slow = GLib.timeout_add(300, draw)

            def draw():
                self.paper_slow = 0
                self.set_paper(*self.paper_rest, slider=True)
                return False
            for name, icon, title, top, about in (('blur', 'blur-symbolic', 'Blur', 50, 'At 0 the picture is sharp'),
                                                  ('dim', 'display-brightness-symbolic', 'Darkness', 100, 'So that clock and texts can be read. At 100 it is black')):
                slider = self.setting_slider(box, icon, title, (0, top), look[name], '%d' if name == 'blur' else '%d %%',
                                             lambda v, n=name: change(n, round(v)), about=about)
                slider.set_sensitive(bool(now['path']))
            self.setting_chips(box, 'zoom-fit-best-symbolic', 'Size', 'Fill cuts off what does not fit. Whole leaves black edges',
                               [('fill', 'Fill'), ('contain', 'Whole')], now['fit'], lambda fit: self.set_paper(screen, '--fit', fit) if now['path'] else None)
        self.paper_list(box, now)
        box.show_all()
        self.show_crosses()
        self.show_busy()
        self.paper_round += 1
        threading.Thread(target=self.bring_pictures, args=(self.paper_round, self.paper_images), daemon=True).start()

    def paper_top(self, box, now):
        """The picture in use, its name, and what can be done with it."""
        line = margins(Gtk.Box(spacing=18), 8, 12, 10, 12)
        # Login and lock are shown as they are drawn, with blur and darkness.
        shown = now['path'] if self.paper == 'desktop' else DRAWN[self.paper] if os.path.exists(DRAWN[self.paper]) else DRAWN['login']
        line.pack_start(self.paper_image(shown, LARGE), False, False, 0)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        side.set_valign(Gtk.Align.CENTER)
        name = self.setting_texts(os.path.basename(now['path']) if now['path'] else now['says'] or '', papers.kind(now['path']) if now['path'] else None)
        side.pack_start(name, False, False, 0)
        buttons = Gtk.Box(spacing=8)
        self.paper_button(buttons, 'Add…', self.choose_papers, tip='Copies a file into the list and uses it. You can also choose several, they are only added')
        if self.paper != 'desktop':
            self.paper_button(buttons, 'As the desktop', lambda: self.set_paper(self.paper))
        side.pack_start(buttons, False, False, 0)
        buttons = Gtk.Box(spacing=8)
        if self.paper != 'desktop':
            self.paper_button(buttons, 'Preview', lambda: self.set_paper('preview', self.paper), tip='Shows the whole screen. Any key closes it')
        self.paper_button(buttons, 'Undo', lambda: self.set_paper('undo'), os.path.exists(UNDO), 'Takes back the last change. Once more brings it back')
        side.pack_start(buttons, False, False, 0)
        self.paper_says = text_label('')
        self.paper_says.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.paper_says.set_line_wrap(True)
        self.paper_says.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.paper_says.set_max_width_chars(40)
        side.pack_start(self.paper_says, False, False, 0)
        line.pack_start(side, True, True, 0)
        box.pack_start(line, False, False, 0)

    @staticmethod
    def paper_button(line, label, act, possible=True, tip=None):
        b = styled(Gtk.Button(label=label), 'qs-btn')
        b.set_valign(Gtk.Align.CENTER)
        b.set_sensitive(bool(possible))
        b.set_tooltip_text(tip)
        b.connect('clicked', lambda *_: act())
        line.pack_start(b, False, False, 0)

    def paper_image(self, path, size):
        """A place for a small picture; bring_pictures() fills it."""
        image = Gtk.Image()
        image.set_size_request(*size)
        styled(image, 'st-paper-ground' if path else 'st-paper-black')
        if path:
            self.paper_images.append((image, path, size))
        return image

    def paper_list(self, box, now):
        """The copies that are kept, and for the desktop plain black."""
        found = papers.kept()
        box.pack_start(self.part('Pictures'), False, False, 0)
        self.part_note(box, 'Copies of what you added, in %s. A click uses one, its cross deletes the copy. What a screen uses stays.'
                       % papers.KEPT.replace(colors.HOME, '~', 1) if found else 'With Add you choose pictures, GIFs and videos. They are copied and wait here.')
        flow = margins(Gtk.FlowBox(), 4, 12, 8, 12)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_min_children_per_line(2)
        flow.set_max_children_per_line(4)
        flow.set_column_spacing(6)
        flow.set_row_spacing(6)
        used = os.path.realpath(now['path']) if now['path'] else None
        self.paper_crosses = {}
        for path in ([None] if self.paper == 'desktop' else []) + found:
            b = styled(Gtk.Button(), 'st-paper')
            b.set_halign(Gtk.Align.CENTER)
            set_class(b, 'on', path == used if path else not used)
            b.set_tooltip_text(os.path.basename(path) if path else 'Black')
            over = Gtk.Overlay()
            over.add(self.paper_image(path, SMALL))
            what = papers.kind(path) if path else 'Black'
            if what != 'Picture':
                sign = margins(text_label(esc(what), cls='st-paper-kind'), 0, 4, 4, 0)
                sign.set_halign(Gtk.Align.END)
                sign.set_valign(Gtk.Align.END)
                over.add_overlay(sign)
            b.add(over)
            b.connect('clicked', lambda _b, p=path: self.set_paper(self.paper, p) if p else self.set_paper('black'))
            if path:
                b = self.with_cross(b, 'Delete %s' % os.path.basename(path), lambda p=path: self.ask_remove(p))
                b.set_halign(Gtk.Align.CENTER)
                self.paper_crosses[path] = margins(styled(b.get_children()[1], 'st-paper-cross'), 7, 7, 0, 0)
            flow.add(b)
        for child in flow.get_children():
            child.set_can_focus(False)          # the button in it has the focus
        box.pack_start(flow, False, False, 0)

    def show_crosses(self):
        """Not on what one of the screens uses: after the next start its picture would be missing."""
        used = {os.path.realpath(p) for p in [picture.wallpaper()] + [look['path'] for look in self.paper_looks.values()] if p}
        for path, cross in self.paper_crosses.items():
            show_if(cross, bool(self.paper_looks) and os.path.realpath(path) not in used)

    def ask_remove(self, path):
        """Its place in the list asks first: a copy is deleted for good."""
        tile = self.paper_crosses[path].get_parent()
        place = tile.get_parent()
        box = styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), 'st-paper-black')
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.CENTER)
        box.set_size_request(*SMALL)
        inside = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        inside.set_halign(Gtk.Align.CENTER)
        inside.set_valign(Gtk.Align.CENTER)
        inside.pack_start(text_label('Delete for good?', 0.5), False, False, 0)

        def keep():
            box.destroy()
            place.add(tile)

        def delete():
            try:
                papers.remove(path)
            except OSError as e:
                self.paper_error = '%s: %s' % (os.path.basename(path), e.strerror)
            self.rebuild_wallpaper()
        buttons = Gtk.Box(spacing=6)
        for label, act in (('Delete', delete), ('Keep', keep)):
            self.paper_button(buttons, label, lambda a=act: self.after_click(a))
        inside.pack_start(buttons, False, False, 0)
        box.pack_start(inside, True, True, 0)
        place.remove(tile)
        place.add(box)
        place.show_all()

    def bring_pictures(self, number, wanted):
        """In a thread: make the small pictures that are missing and hand them over one by one."""
        for image, path, size in wanted:
            if number != self.paper_round:
                return
            file = papers.small(path)
            if not file:
                GLib.idle_add(self.leave_out, number, image)
                continue
            key = file, size
            if key not in self.paper_seen:
                try:
                    self.paper_seen[key] = GdkPixbuf.Pixbuf.new_from_file_at_scale(file, *size, False)
                except GLib.Error:
                    continue
            GLib.idle_add(lambda i=image, p=self.paper_seen[key]: (number == self.paper_round and i.set_from_pixbuf(p), False)[1])
        papers.forget_old()

    def leave_out(self, number, image):
        """A file of the list that is no picture after all."""
        if number == self.paper_round and image.get_ancestor(Gtk.FlowBoxChild):
            image.get_ancestor(Gtk.FlowBoxChild).hide()
        return False

    # -------- changes
    def show_paper(self, screen):
        self.paper, self.paper_error = screen, None
        self.after_click(self.rebuild_wallpaper)

    def choose_papers(self):
        kinds = Gtk.FileFilter()
        kinds.set_name('Pictures and videos')
        kinds.add_mime_type('image/*')
        kinds.add_mime_type('video/*')
        self.choose_file('Pictures, GIFs and videos', 'Add', GLib.UserDirectory.DIRECTORY_PICTURES, self.add_papers, kinds, start=papers.first_folder(), many=True)

    def add_papers(self, paths):
        """Copy them, beside the window: a video can be large. A single one is used at once."""
        screen = self.paper

        def work():
            found, bad = [], []
            for path in paths:
                try:
                    copy = papers.keep(path)
                except OSError as e:
                    bad.append('%s: %s' % (os.path.basename(path), e.strerror))
                    continue
                if copy:
                    found.append(copy)
                else:
                    bad.append('%s is no picture and no video' % os.path.basename(path))
            GLib.idle_add(done, found, bad)

        def done(found, bad):
            self.paper_copying = False
            if self.in_destruction():
                return
            if len(paths) == 1 and found:
                self.set_paper(screen, found[0])
            else:
                self.paper_error = '. '.join(bad) or None
                self.rebuild_wallpaper()
        self.paper_copying, self.paper_error = True, None
        self.show_busy()
        threading.Thread(target=work).start()       # not a daemon: a copy is finished when the window is closed

    def set_paper(self, *words, slider=False):
        """dwm-wallpaper with these words. One change after the other; of two places of a slider only the last one counts."""
        if self.paper_busy:
            self.paper_waits[(words[0], slider or words)] = words, slider
            return
        self.paper_busy, self.paper_error = words, None
        self.show_busy()

        def done(error):
            if self.in_destruction():
                return
            self.paper_busy, self.paper_error = None, error
            if self.paper_waits:
                words, slider_next = self.paper_waits.pop(next(iter(self.paper_waits)))
                self.set_paper(*words, slider=slider_next)
            elif slider and not error:          # the slider may still be held: only the picture at the top is new
                self.show_busy()
                self.paper_round += 1
                threading.Thread(target=self.bring_pictures, args=(self.paper_round, self.paper_images), daemon=True).start()
                self.read_papers(rebuild=False)
            else:
                self.read_papers()
                self.rebuild_wallpaper()
        run_async(['dwm-wallpaper', *words], done)

    def leave_papers(self):
        """The window closes: what still waits is done without it, one after the other."""
        waits = [words for words, _slider in self.paper_waits.values()]
        if self.paper_slow:
            GLib.source_remove(self.paper_slow)
            self.paper_slow = 0
            waits.append(self.paper_rest)
        if waits:
            spawn(['sh', '-c', '; '.join(shlex.join(['dwm-wallpaper', *words]) for words in waits)])

    def show_busy(self):
        if self.paper_error:
            text = "<span foreground='#e5646e' size='small'>%s</span>" % esc(self.paper_error.removeprefix('dwm-wallpaper: '))
        else:
            text = "<span foreground='#8a959d' size='small'>Working…</span>" if self.paper_copying or self.paper_busy and self.paper_busy[0] != 'preview' else ''
        self.paper_says.set_markup(text)
