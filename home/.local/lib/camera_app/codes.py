"""QR codes: the text of what zbar found, and the search in a picture file."""
import re
from urllib.parse import urlsplit

import gi

gi.require_version('GdkPixbuf', '2.0')
from gi.repository import GdkPixbuf, GLib, Gst

Gst.init(None)
LARGEST = 2400          # pixels; a larger picture is made smaller first
NEGATIVE = bytes(range(255, -1, -1))
# Common on the web, but GdkPixbuf does not know them without another package. GStreamer does.
BY_GSTREAMER = tuple(end for end, decoder in (('.webp', 'webpdec'), ('.avif', 'dav1ddec'))
                     if Gst.ElementFactory.find(decoder))


def text_of(message):
    """The text of the QR code in a message of zbar, or None. zbar needs binary=true, because it
    guesses the letters otherwise: 'düz' became Chinese."""
    found = message.get_structure()
    if found is None or found.get_name() != 'barcode' or found.get_string('type') != 'QR-Code':
        return None
    data = found.get_value('symbol-bytes').get_data()
    try:
        text = data.decode()
    except UnicodeDecodeError:
        text = data.decode('latin-1')
    return text.replace('\0', '') or None


def search(pixels, width, height):
    """The codes in packed RGB pixels, whose lines are padded to 4 bytes."""
    pipe = Gst.parse_launch('appsrc name=in format=time ! videoconvert ! zbar binary=true ! fakesink sync=false')
    source, bus, found = pipe.get_by_name('in'), pipe.get_bus(), []
    source.set_property('caps', Gst.Caps.from_string(
        'video/x-raw,format=RGB,width=%d,height=%d,framerate=1/1' % (width, height)))
    pipe.set_state(Gst.State.PLAYING)
    try:
        buffer = Gst.Buffer.new_wrapped(pixels)
        buffer.pts = 0
        source.emit('push-buffer', buffer)
        source.emit('end-of-stream')
        while True:
            message = bus.timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.ELEMENT | Gst.MessageType.EOS |
                                             Gst.MessageType.ERROR)
            if message is None or message.type != Gst.MessageType.ELEMENT:
                return found
            text = text_of(message)
            if text and text not in found:
                found.append(text)
    finally:
        pipe.set_state(Gst.State.NULL)


def on_paper(picture, width, height, negative):
    """The picture in this size on white with a margin, as pixels for search(): a code may be cut
    out without its margin, or stand on nothing. negative is for light codes on dark."""
    margin = max(16, width // 12, height // 12)
    paper = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width + 2 * margin, height + 2 * margin)
    paper.fill(0x000000ff if negative else 0xffffffff)
    # Small ones grow without a blur, so that the squares stay sharp.
    how = GdkPixbuf.InterpType.NEAREST if width > picture.get_width() else GdkPixbuf.InterpType.BILINEAR
    picture.composite(paper, margin, margin, width, height, margin, margin,
                      width / picture.get_width(), height / picture.get_height(), how, 255)
    pixels = paper.read_pixel_bytes().get_data()
    pixels += bytes(paper.get_rowstride() * paper.get_height() - len(pixels))      # the last line is not padded
    return pixels.translate(NEGATIVE) if negative else pixels, paper.get_width(), paper.get_height()


def load(path, largest):
    """The picture as a pixbuf, made smaller if it is larger than that. GLib.Error if it is not one."""
    kind, width, height = GdkPixbuf.Pixbuf.get_file_info(path)
    if kind is None and path.lower().endswith(BY_GSTREAMER):
        pipe = Gst.parse_launch('filesrc name=file ! decodebin ! videoconvert ! video/x-raw,format=RGBA ! gdkpixbufsink name=out')
        pipe.get_by_name('file').set_property('location', path)
        pipe.set_state(Gst.State.PLAYING)
        message = pipe.get_bus().timed_pop_filtered(10 * Gst.SECOND, Gst.MessageType.EOS | Gst.MessageType.ERROR)
        picture = pipe.get_by_name('out').get_property('last-pixbuf')
        pipe.set_state(Gst.State.NULL)
        if picture is not None:
            scale = min(1, largest / max(picture.get_width(), picture.get_height()))
            return picture if scale == 1 else picture.scale_simple(
                max(1, round(picture.get_width() * scale)), max(1, round(picture.get_height() * scale)), GdkPixbuf.InterpType.BILINEAR)
        if message is not None and message.type == Gst.MessageType.ERROR:
            raise message.parse_error()[0]
    if max(width, height) > largest:
        return GdkPixbuf.Pixbuf.new_from_file_at_size(path, largest, largest)
    return GdkPixbuf.Pixbuf.new_from_file(path)


def read_file(path):
    """The texts of all QR codes in a picture; GLib.Error if it is not a picture."""
    picture = load(path, LARGEST)
    width, height = picture.get_width(), picture.get_height()
    longest = max(width, height)
    sizes = [1] + ([800 / longest] if longest > 1000 else []) + ([max(2, 600 // longest)] if longest < 400 else [])
    for negative in (False, True):
        for scale in sizes:
            found = search(*on_paper(picture, max(1, round(width * scale)), max(1, round(height * scale)), negative))
            if found:
                return found
    return []


def link_of(text):
    """(link, host) of a link to a web page, else (None, None). The host is where a browser really goes: it reads \\
    as /, so https://evil.example\\@good.example leads to evil.example, and it leaves out line ends and tabs.
    Letters of other alphabets that look like Latin ones show as xn--…"""
    link = re.sub(r'[\t\r\n]', '', text.strip()).replace('\\', '/')
    try:
        parts = urlsplit(link)
        host = parts.hostname if parts.scheme in ('http', 'https') else None
        if host and not host.isascii():
            host = host.encode('idna').decode()
    except ValueError:              # also UnicodeError: no browser could go there
        return None, None
    return (link, host) if host and re.fullmatch(r'[a-z0-9._:-]+', host) else (None, None)


def wifi_of(text):
    """{'name': …, 'password': …} of the QR code of a Wi-Fi network, or None. In it ; : , \\ and "
    are written with a \\ before them."""
    if not text.upper().startswith('WIFI:'):
        return None
    fields = {}
    for key, value in re.findall(r'([A-Za-z0-9]+):((?:\\.|[^;\\])*);', text[5:] + ';', re.S):
        fields.setdefault(key.upper(), re.sub(r'\\(.)', r'\1', value))
    kind = fields.get('T', '').upper()
    if not fields.get('S') or kind not in ('', 'NOPASS', 'WPA', 'WPA2', 'WPA3', 'SAE'):
        return None             # WEP and company networks need more than a name and a password
    return {'name': fields['S'], 'password': '' if kind == 'NOPASS' else fields.get('P', '')}
