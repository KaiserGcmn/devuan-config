"""The Storage page of the settings window: how full it is, what is big, and the trash."""
import os
import sys

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import computer  # noqa: E402
from .common import run_async, spawn  # noqa: E402
from .ui import margins, set_class  # noqa: E402

MOST = 10               # folders in the list
KNOWN = {'.cache': 'programs make it again', '.local': 'data of programs', '.config': 'settings of programs'}


class StoragePage:
    """Part of Settings (settings.py)."""
    folders = None                  # {path: bytes} of the home folder, counted once while the window is open
    counting = None                 # du, while it runs

    def rebuild_storage(self):
        box = self.storage_box
        self.clear(box)
        for name, used, both in computer.storage():
            self.use_line(box, name, used, both)
        self.trash_box = self.rows_box()
        box.pack_start(self.trash_box, False, False, 0)
        self.rebuild_trash()
        box.pack_start(self.part('Biggest folders at home'), False, False, 0)
        self.part_note(box, 'A click opens the folder. Those with a dot belong to programs: do not delete in them what you do not know.')
        self.folder_box = self.rows_box()
        box.pack_start(self.folder_box, False, False, 0)
        box.show_all()
        if self.folders is None:
            self.count_folders()
        self.show_folders()

    def use_line(self, box, name, used, both):
        share = used / both if both else 0
        label = self.fact(box, name, '%s of %s' % (computer.size(used), computer.size(both)))
        bar = margins(Gtk.ProgressBar(), 0, 12, 8, 12)
        bar.set_fraction(share)
        set_class(bar, 'full', share > 0.9)
        box.pack_start(bar, False, False, 0)
        return label, bar

    # ---------------------------------------------------------------- trash
    def rebuild_trash(self, error=None):
        box = self.trash_box
        self.clear(box)
        try:
            count = Gio.File.new_for_uri('trash:///').query_info('trash::item-count', 0, None).get_attribute_uint32('trash::item-count')
        except GLib.Error as e:
            print('settings: trash: %s' % e.message, file=sys.stderr)
            self.note(box, 'The trash cannot be read.')
            return
        size = computer.folder_size(os.path.join(GLib.get_user_data_dir(), 'Trash/files'))
        text = 'Empty' if not count else '%d %s, %s' % (count, 'thing' if count == 1 else 'things', computer.size(size))
        outer = self.row(box, 'user-trash-full-symbolic' if count else 'user-trash-symbolic', 'Trash', text, bool(count),
                         lambda: spawn(['xdg-open', 'trash:///']), about='What you delete in the file manager waits here and still takes room')
        if count:
            self.actions(outer, [self.asked('trash', 'Empty the trash', 'Delete for good', self.empty_trash, self.rebuild_trash),
                                 ('Look inside', False, lambda: spawn(['xdg-open', 'trash:///']))], error=error)
        box.show_all()

    def empty_trash(self):
        run_async(['gio', 'trash', '--empty'], lambda error: self.shows('storage') and self.rebuild_trash(error))

    # ---------------------------------------------------------------- folders
    def count_folders(self):
        """du tells each folder as soon as it has counted it; at the lowest priority, so nothing else waits."""
        self.folders = {}
        home = os.path.expanduser('~')
        try:
            self.counting = Gio.Subprocess.new(['nice', '-n', '19', 'ionice', '-c', '3', 'du', '-xk', '-d1', home],
                                               Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error as e:
            print('settings: %s' % e.message, file=sys.stderr)
            return
        stream = Gio.DataInputStream.new(self.counting.get_stdout_pipe())

        def got(s, res):
            try:
                line = s.read_line_finish_utf8(res)[0]
            except GLib.Error:
                line = None
            if line is None:
                self.counting = None
            else:
                number, _, path = line.partition('\t')
                if path != home:
                    self.folders[path] = int(number) * 1024
                stream.read_line_async(GLib.PRIORITY_DEFAULT, None, got)
            if self.shows('storage'):
                self.later('folders', self.show_folders)
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, got)

    def show_folders(self):
        box = self.folder_box
        self.clear(box)
        for path, size in sorted(self.folders.items(), key=lambda f: -f[1])[:MOST]:
            name = os.path.basename(path)
            about = KNOWN.get(name)
            self.row(box, 'folder-symbolic', name, computer.size(size) + (', ' + about if about else ''),
                     False, lambda p=path: spawn(['xdg-open', p]))
        if self.counting:
            self.note(box, 'Counting...')
        else:
            self.link(box, 'Count again', lambda: (self.count_folders(), self.show_folders()))
        box.show_all()

    def stop_counting(self):
        if self.counting:
            self.counting.force_exit()
