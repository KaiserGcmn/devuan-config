"""The Programs page of the settings window: what opens a link or a file, and what starts with the session."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gio, GLib, Gtk, Pango  # noqa: E402

from . import autostart  # noqa: E402
from .ui import styled  # noqa: E402

KINDS = (       # name, icon, the type that decides, other types it stands for (with / at the end: all of them)
    ('Web pages', 'web-browser-symbolic', 'x-scheme-handler/http',
     ('x-scheme-handler/https', 'text/html', 'application/xhtml+xml')),
    ('E-mail links', 'mail-unread-symbolic', 'x-scheme-handler/mailto', ()),
    ('Folders', 'folder-symbolic', 'inode/directory', ()),
    ('Text', 'accessories-text-editor-symbolic', 'text/plain',
     ('text/markdown', 'text/x-log', 'application/x-shellscript', 'application/xml', 'application/json')),
    ('PDF', 'x-office-document-symbolic', 'application/pdf', ('application/x-pdf', 'application/acrobat')),
    ('Pictures', 'image-x-generic-symbolic', 'image/png', ('image/',)),
    ('Videos', 'video-x-generic-symbolic', 'video/mp4', ('video/', 'application/x-matroska', 'application/vnd.apple.mpegurl')),
    ('Music', 'audio-x-generic-symbolic', 'audio/mpeg', ('audio/', 'application/ogg', 'application/x-flac')),
    ('Archives', 'package-x-generic-symbolic', 'application/zip',
     ('application/x-tar', 'application/x-compressed-tar', 'application/gzip', 'application/x-7z-compressed', 'application/vnd.rar')),
)


def programs(kind):
    """(the one in use, all that can): those that the menu hides only if they are in use."""
    now = Gio.AppInfo.get_default_for_type(kind, False)
    found = {}
    for app in Gio.AppInfo.get_recommended_for_type(kind) + ([now] if now else []):
        if app.should_show() or now and app.get_id() == now.get_id():
            found.setdefault(app.get_id(), app)
    return now, found


def use(app, kind, others):
    """app opens the kind and those of the others that it knows."""
    known = app.get_supported_types() or []
    types = [kind] + [t for t in known if t != kind and any(t.startswith(o) if o.endswith('/') else t == o for o in others)]
    for t in types:
        app.set_as_default_for_type(t)


ABOUT = {'Web pages': 'Links in mails, chats and documents, and pages on the disk', 'E-mail links': 'A click on an address begins a new mail',
         'Folders': 'The file manager, also when a program shows you where a file is', 'Text': 'Notes, settings files and scripts',
         'PDF': 'Documents, papers and bills', 'Pictures': 'Photos and screenshots', 'Videos': 'Films and recordings', 'Music': 'Songs and other sound files',
         'Archives': 'Packed files such as .zip, .tar.gz and .7z'}


class ProgramsPage:
    """Part of Settings (settings.py)."""
    programs_error = start_error = None

    def rebuild_programs(self):
        box = self.programs_box
        self.clear(box)
        for name, icon, kind, others in KINDS:
            now, found = programs(kind)
            if not found:
                continue
            options = [(key, app.get_name()) for key, app in found.items()]
            if len(options) == 1:
                self.row(box, icon, name, options[0][1] + ', the only one', False, lambda: None, about=ABOUT[name])
            else:
                self.setting_choice(box, 'program ' + kind, icon, name, options, now and now.get_id(),
                                    lambda key, f=found, k=kind, o=others: self.use_program(f[key], k, o),
                                    self.rebuild_programs, 2, None if now else 'Not chosen', ABOUT[name])
        self.note(box, self.programs_error or 'It counts from now on, in every program that asks the system.')
        self.start_box = self.rows_box()
        box.pack_start(self.start_box, False, False, 0)
        self.rebuild_start()
        box.show_all()

    # ---------------------------------------------------------------- what starts with the session
    def rebuild_start(self):
        box = self.start_box
        self.clear(box)
        box.pack_start(self.part('Start with the session'), False, False, 0)
        self.part_note(box, 'They open by themselves after each login. Every one of them takes memory and makes the login a little slower.')
        found = autostart.entries()
        for path, name, command, on in found:
            opened = self.opened == path
            outer = self.row(box, 'media-playback-start-symbolic', name, 'Starts after the login' if on else 'Does not start' if on is False else 'Its program is not installed', opened,
                             lambda p=path: self.open_start(p))
            if opened:
                self.fact(outer, 'Command', command)
                buttons = [('Take it away', False, lambda p=path: self.change_start(autostart.remove, p))]
                if on is not None:
                    buttons.append(('Do not start it' if on else 'Start it', not on, lambda p=path, v=not on: self.change_start(autostart.switch, p, v)))
                self.actions(outer, buttons, error=self.start_error)
        is_open = self.opened == 'start'
        outer = self.row(box, 'list-add-symbolic', 'Add a program', None if found or is_open else 'None yet', is_open,
                         lambda: self.open_start('start'), about='Search one by its name, or type a command')
        if is_open:
            self.start_search(outer, {path.rpartition('/')[2] for path, *_ in found})
        box.show_all()

    def start_search(self, outer, there):
        search, grid = Gtk.Entry(), Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        search.set_placeholder_text('Search a program, or type a command')
        apps = sorted((a for a in Gio.AppInfo.get_all() if a.should_show() and isinstance(a, Gio.DesktopAppInfo)
                       and a.get_filename().rpartition('/')[2] not in there), key=lambda a: a.get_name().lower())

        def fill(*_):
            self.clear(grid)
            words = search.get_text().strip().lower()
            found = [a for a in apps if words in a.get_name().lower()][:12] if words else []
            for i, app in enumerate(found):
                b = styled(Gtk.Button(label=app.get_name()), 'qs-btn')
                b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
                b.connect('clicked', lambda *_a, a=app: self.change_start(autostart.add_program, a))
                grid.attach(b, i % 3, i // 3, 1, 1)
            if words and not found:
                b = styled(Gtk.Button(label='Add this command'), 'qs-btn', 'primary')
                b.connect('clicked', lambda *_: self.change_start(autostart.add_command, search.get_text().strip()))
                grid.attach(b, 0, 0, 1, 1)
            grid.show_all()
        search.connect('changed', fill)
        outer.pack_start(search, False, False, 0)
        outer.pack_start(grid, False, False, 0)
        if self.start_error:
            self.note(outer, self.start_error)

    def open_start(self, key):
        self.opened, self.start_error = None if self.opened == key else key, None
        self.set_focus(None)
        self.rebuild_start()

    def change_start(self, act, *args):
        try:
            act(*args)
            self.opened = self.start_error = None
        except (OSError, ValueError, GLib.Error) as e:
            self.start_error = 'Not done: %s' % (getattr(e, 'message', None) or e)
        self.set_focus(None)
        self.rebuild_start()

    def use_program(self, app, kind, others):
        try:
            use(app, kind, others)
            self.programs_error = None
        except GLib.Error as e:
            self.programs_error = 'Not changed: %s' % e.message
