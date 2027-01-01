"""The Printers page of the settings window."""
import threading

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk  # noqa: E402

from . import printers  # noqa: E402
from .common import spawn  # noqa: E402


class PrintersPage:
    """Part of Settings (settings.py)."""
    nearby = None                   # [(address, name)] after a search
    printer_busy = printer_error = None

    def rebuild_printers(self):
        box = self.printers_box
        self.clear(box)
        try:
            found, usual = printers.printers()
        except printers.Failed as e:
            self.note(box, 'The printers cannot be read: %s' % e)
            found, usual = [], None
        if not found:
            self.note(box, 'No printer is set up. Below you can look for one.')
        for p in found:
            name, opened = p['name'], self.opened == 'printer ' + p['name']
            words = [p['state']] + ['%d waiting' % p['jobs']] * bool(p['jobs']) + ['used when nothing else is chosen'] * (name == usual)
            outer = self.row(box, 'printer-symbolic', name.replace('_', ' '), ', '.join(words), opened, lambda k='printer ' + name: self.open_printer(k),
                             bold=name == usual)
            if opened:
                self.fact(outer, 'Address', p['where'])
                do = lambda act, n=name: lambda: self.printer_do(act, n)
                buttons = [self.asked('printer ' + name, 'Remove', 'Remove this printer', do(printers.remove), self.rebuild_printers),
                           ('Print a test page', False, do(printers.test))]
                if p['jobs']:
                    buttons.append(('Stop all that waits', False, do(printers.stop)))
                if name != usual:
                    buttons.append(('Use it always', True, do(printers.use)))
                self.actions(outer, buttons)
        box.pack_start(self.part('Add a printer'), False, False, 0)
        if self.printer_busy:
            self.note(box, self.printer_busy)
        else:
            self.row(box, 'view-refresh-symbolic', 'Look for printers', 'On the USB ports and in the network. The printer has to be switched on', False, self.look_for_printers)
            for where, name in self.nearby or ():
                self.row(box, 'list-add-symbolic', name, where.partition('?')[0], False, lambda w=where, n=name: self.printer_do(printers.add, w, n))
            if self.nearby == []:
                self.note(box, 'None was found.')
            opened = self.opened == 'address'
            outer = self.row(box, 'network-wired-symbolic', 'By its address', 'For one in the network that is not found. Its display or its own menu shows the address', opened,
                             lambda: self.open_printer('address'))
            if opened:
                entry = Gtk.Entry()
                entry.set_placeholder_text('Such as 192.168.1.20')
                entry.connect('activate', lambda *_: self.add_address(entry.get_text()))
                self.actions(outer, [('Add', True, lambda: self.add_address(entry.get_text()))], entry)
        if self.printer_error:
            self.note(box, self.printer_error)
        self.link(box, 'All settings of CUPS', lambda: spawn(['xdg-open', 'http://localhost:631/']))
        box.show_all()

    def open_printer(self, key):
        self.opened, self.sure, self.printer_error = None if self.opened == key else key, None, None
        self.set_focus(None)
        self.rebuild_printers()

    def add_address(self, words):
        try:
            where = printers.address(words)
        except printers.Failed as e:
            self.printer_error = str(e)
            self.set_focus(None)
            self.rebuild_printers()
            return
        self.printer_do(printers.add, where, 'Printer ' + words.strip().rpartition('//')[2].partition('/')[0])

    def printer_do(self, act, *args):
        """CUPS asks the printer, and that can take long."""
        self.in_background('Talking to the printer…', lambda: act(*args), lambda _done: setattr(self, 'nearby', None))

    def look_for_printers(self):
        def look():
            return printers.found([p['where'] for p in printers.printers()[0]])
        self.in_background('Looking for printers…', look, lambda hits: setattr(self, 'nearby', hits))

    def in_background(self, words, work, then):
        self.printer_busy, self.printer_error = words, None
        self.opened = self.sure = None
        self.set_focus(None)
        self.rebuild_printers()

        def end(result, error):
            self.printer_busy = None
            self.printer_error = 'It did not work: %s' % error if error else None
            if not error:
                then(result)
            if self.running and self.shows('printers'):
                self.rebuild_printers()
            return False

        def go():
            try:
                result, error = work(), None
            except printers.Failed as e:
                result, error = None, str(e)
            GLib.idle_add(end, result, error)
        threading.Thread(target=go, daemon=True).start()
