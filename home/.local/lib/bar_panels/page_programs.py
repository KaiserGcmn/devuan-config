"""The Default programs page of the settings window: what opens a link or a file."""
from gi.repository import Gio, GLib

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


class ProgramsPage:
    """Part of Settings (settings.py)."""
    programs_error = None

    def rebuild_programs(self):
        box = self.programs_box
        self.clear(box)
        for name, icon, kind, others in KINDS:
            now, found = programs(kind)
            if not found:
                continue
            options = [(key, app.get_name()) for key, app in found.items()]
            if len(options) == 1:
                self.row(box, icon, name, options[0][1] + ', the only one', False, lambda: None)
            else:
                self.setting_choice(box, 'program ' + kind, icon, name, options, now and now.get_id(),
                                    lambda key, f=found, k=kind, o=others: self.use_program(f[key], k, o),
                                    self.rebuild_programs, 2, None if now else 'Not chosen')
        self.note(box, self.programs_error or 'It counts for links and files opened from now on, in every program that asks the system.')
        box.show_all()

    def use_program(self, app, kind, others):
        try:
            use(app, kind, others)
            self.programs_error = None
        except GLib.Error as e:
            self.programs_error = 'Not changed: %s' % e.message
