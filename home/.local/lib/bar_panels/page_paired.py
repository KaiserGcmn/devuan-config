"""What the Bluetooth page has only in the settings window: this computer, and what a paired device can be told."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa: E402

from . import cards, desktop  # noqa: E402


class PairedPage:
    """Part of Settings (settings.py)."""
    renaming = None                 # path of the device or the adapter whose name is typed

    def bt_own(self, box):
        """At the top of the page."""
        name = self.bt.own('Alias') or self.bt.own('Name') or '?'
        box.pack_start(self.part('This computer'), False, False, 0)
        path = self.bt.adapter
        outer = self.row(box, 'computer-symbolic', 'Name', name, self.renaming == path, lambda: self.rename(path),
                         about='How phones and other devices see this computer. Click to change it')
        if self.renaming == path:
            self.name_form(outer, path, name, 'Empty: the name of the computer')
        self.setting_switch(box, 'view-reveal-symbolic', 'Others can find it', 'For %d minutes, so that you can pair it from a phone. Your own headphones or mouse do not need it' % round((self.bt.own('DiscoverableTimeout') or 180) / 60),
                            bool(self.bt.own('Discoverable')), self.bt.set_visible)
        box.pack_start(self.part('Devices'), False, False, 0)

    def bt_more(self, outer, d):
        """In the row of a device that is open."""
        if self.renaming == d['path']:
            self.name_form(outer, d['path'], d['name'], 'Empty: its own name')
            return
        asks = d['address'] in desktop.load()['bt_ask']
        self.setting_switch(outer, 'network-transmit-receive-symbolic', 'May connect by itself', 'When it is switched on near you. Off: you are asked each time', not asks,
                            lambda on: self.may_connect(d, on))
        card = next((c for c in cards.cards() if c['address'] == d['address']), None) if d['connected'] and d['sound'] else None
        if card:
            self.setting_choice(outer, 'use ' + d['path'], 'audio-headphones-symbolic', 'Used for', card['ways'], card['now'],
                                lambda way: cards.use(card['name'], way), self.rebuild_bt, 2,
                                about='Music sounds best, but without a microphone. For calls the microphone works and the sound is worse')
            found, now = cards.codecs(card['name'])
            if len(found) > 1:
                self.setting_choice(outer, 'codec ' + d['path'], 'audio-x-generic-symbolic', 'Codec', found, now,
                                    lambda codec: cards.use_codec(card['name'], codec), self.rebuild_bt, 3,
                                    about='How the sound is packed for the way. LDAC, aptX and AAC usually sound better than SBC; try another one if it '
                                          'breaks off')
        self.fact(outer, 'Address', d['address'])

    def open_bt(self, path):
        self.renaming = self.opened = None
        super().open_bt(path)

    def rename(self, path):
        self.renaming = None if self.renaming == path else path
        self.set_focus(None)
        self.rebuild_bt()

    def name_form(self, outer, path, name, hint):
        entry = Gtk.Entry()
        entry.set_text(name)
        entry.set_placeholder_text(hint)
        entry.set_max_length(60)

        def save(*_):
            text = entry.get_text().strip()
            self.renaming = None
            self.set_focus(None)
            self.bt.rename(path, text, self.bt_done(path))
        entry.connect('activate', save)
        self.actions(outer, [('Save', True, save), ('Cancel', False, lambda: self.rename(path))], entry, self.bt_error.get(path))

    def bt_done(self, path):
        def done(error):
            self.bt_error.pop(path, None)
            if error:
                self.bt_error[path] = 'Not changed: %s' % error
            self.bt.queue()
            if self.shows('bluetooth'):
                self.rebuild_bt()
        return done

    def may_connect(self, d, on):
        """BlueZ asks for a device that is not trusted, and the pairing agent (pairing.py) asks you if its address is in the list."""
        names = [a for a in desktop.load()['bt_ask'] if a != d['address']]
        desktop.save(bt_ask=names if on else names + [d['address']])
        self.bt.trust(d['path'], on, self.bt_done(d['path']))
