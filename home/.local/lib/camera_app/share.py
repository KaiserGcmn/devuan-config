"""Show the Wi-Fi network in use as a QR code, so that a phone can join it."""
import ctypes

from gi.repository import GLib, Gtk

from bar_panels import ui
from bar_panels.network import Network

MARGIN = 4              # squares of white around the code, as the standard wants
KINDS = {'wpa-psk': 'WPA', 'sae': 'SAE'}


class Code(ctypes.Structure):
    _fields_ = [('version', ctypes.c_int), ('width', ctypes.c_int), ('data', ctypes.POINTER(ctypes.c_ubyte))]


def squares(text):
    """The rows of the QR code: True is black. libqrencode comes with GStreamer's plugins."""
    library = ctypes.CDLL('libqrencode.so.4', use_errno=True)
    library.QRcode_encodeData.restype = ctypes.POINTER(Code)
    library.QRcode_encodeData.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
    library.QRcode_free.argtypes = [ctypes.POINTER(Code)]
    data = text.encode()
    code = library.QRcode_encodeData(len(data), data, 0, 1)     # the smallest that fits, correction M
    if not code:
        raise OSError(ctypes.get_errno(), 'no QR code for this text')
    try:
        width, data = code.contents.width, code.contents.data
        return [[bool(data[y * width + x] & 1) for x in range(width)] for y in range(width)]
    finally:
        library.QRcode_free(code)


def wifi_text(name, kind, password, hidden=False):
    escaped = [''.join('\\' + c if c in '\\;,:"' else c for c in part) for part in (name, password or '')]
    return 'WIFI:T:%s;S:%s;%s%s;' % (kind or 'nopass', escaped[0], 'P:%s;' % escaped[1] if kind else '', 'H:true;' if hidden else '')


class Share:
    """view is the code, bar what stands under it. leave() goes back to the camera."""

    def __init__(self, button, leave):
        self.net = self.rows = None
        self.view = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        self.paper = Gtk.DrawingArea()
        self.paper.connect('draw', self.draw)
        self.name = ui.text_label('', 0.5, 'cam-title')
        note = ui.text_label('Scan it with the camera of a phone. Everyone who sees it can join.', 0.5, 'cam-name')
        self.view.set_valign(Gtk.Align.CENTER)
        self.view.pack_start(self.paper, False, False, 0)
        self.view.pack_start(self.name, False, False, 0)
        self.view.pack_start(note, False, False, 0)
        ui.margins(self.view, 28, 28, 28, 28)
        self.bar = ui.styled(Gtk.Box(), 'cam-bar')
        self.bar.set_size_request(-1, 77)       # as high as the bar of the camera
        back = button('Back to the camera', leave, 'cam-mode')
        back.set_valign(Gtk.Align.CENTER)
        self.bar.pack_start(back, False, False, 0)

    def ask(self, done):
        """Make the code of the network in use, then done(None), or done(what is wrong)."""
        if self.net is None:
            self.net = Network(lambda: None)
        dev = self.net.default_device() if self.net.client else None
        active = dev.get_active_connection() if dev else None
        saved = active.get_connection() if active else None
        if saved is None:
            done('This computer is not connected to Wi-Fi.')
            return
        wifi, security = saved.get_setting_wireless(), saved.get_setting_wireless_security()
        name, kind = bytes(wifi.get_ssid().get_data()).decode('utf-8', 'replace'), None

        def show(password):
            try:
                self.rows = squares(wifi_text(name, kind, password, wifi.get_hidden()))
            except OSError as e:
                done('No QR code: %s' % e)
                return
            self.name.set_text(name)
            room = self.view.get_parent()
            side = min(560, room.get_allocated_width() - 56, room.get_allocated_height() - 150)
            self.paper.set_size_request(-1, max(180, side))
            self.paper.queue_draw()
            done(None)

        def got(con, result):
            try:
                password = con.get_secrets_finish(result).unpack().get('802-11-wireless-security', {}).get('psk')
            except GLib.Error as e:
                done('The password cannot be read: %s' % e.message)
                return
            if password:
                show(password)
            else:
                done('The password of %s is not saved here.' % name)
        if security is None:
            show(None)
            return
        kind = KINDS.get(security.get_key_mgmt())
        if kind is None:            # a company network, or WEP
            done('%s needs more than a password, a QR code cannot hold that.' % name)
        else:
            saved.get_secrets_async('802-11-wireless-security', None, got)

    def close(self):
        """Do not keep the password longer than needed."""
        self.rows = None

    def draw(self, area, cr):
        if not self.rows:
            return
        width, height, count = area.get_allocated_width(), area.get_allocated_height(), len(self.rows) + 2 * MARGIN
        size = max(1, min(width, height) // count)         # whole pixels keep the squares sharp
        cr.translate((width - size * count) // 2, (height - size * count) // 2)
        cr.set_source_rgb(1, 1, 1)      # black on white in every theme, phones want it so
        cr.rectangle(0, 0, size * count, size * count)
        cr.fill()
        cr.set_source_rgb(0, 0, 0)
        for y, row in enumerate(self.rows):
            for x, black in enumerate(row):
                if black:
                    cr.rectangle((x + MARGIN) * size, (y + MARGIN) * size, size, size)
        cr.fill()
