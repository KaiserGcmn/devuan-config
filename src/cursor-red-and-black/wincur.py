#!/usr/bin/python3 -I
"""Read Windows .cur / .ani cursors: frames as RGBA PIL images with hotspots and delays.

Usage (preview): wincur.py <file>...   prints size, hotspot and frame count per file.
"""
import struct
import sys
from io import BytesIO

from PIL import Image


def parse_ico(data):
    """Return [(image, xhot, yhot)] for every entry of an ICO/CUR file."""
    reserved, kind, count = struct.unpack_from('<HHH', data, 0)
    if reserved != 0 or kind not in (1, 2):
        raise ValueError('not an ICO/CUR file')
    out = []
    for i in range(count):
        w, h, colours, _, xhot, yhot, size, offset = struct.unpack_from('<BBBBHHII', data, 6 + 16 * i)
        blob = data[offset:offset + size]
        if blob[:8] == b'\x89PNG\r\n\x1a\n':
            img = Image.open(BytesIO(blob)).convert('RGBA')
        else:
            img = parse_dib(blob)
        if kind == 1:                       # icon inside an .ani: no hotspot
            xhot = yhot = 0
        out.append((img, xhot, yhot))
    return out


def parse_dib(blob):
    hsize, w, h2, planes, bpp, compression = struct.unpack_from('<IiiHHI', blob, 0)
    h = h2 // 2                             # XOR image + AND mask
    if compression != 0:
        raise ValueError('compressed DIB not supported')
    palette = []
    off = hsize
    if bpp <= 8:
        ncol = struct.unpack_from('<I', blob, 32)[0] or (1 << bpp)
        for k in range(ncol):
            b, g, r, _ = blob[off + 4 * k: off + 4 * k + 4]
            palette.append((r, g, b))
        off += 4 * ncol
    stride = ((w * bpp + 31) // 32) * 4
    mask_off = off + stride * h
    mask_stride = ((w + 31) // 32) * 4
    img = Image.new('RGBA', (w, h))
    px = img.load()
    any_alpha = False
    for y in range(h):
        row = off + stride * (h - 1 - y)
        mrow = mask_off + mask_stride * (h - 1 - y)
        for x in range(w):
            if bpp == 32:
                b, g, r, a = blob[row + 4 * x: row + 4 * x + 4]
                any_alpha |= a != 0
            elif bpp == 24:
                b, g, r = blob[row + 3 * x: row + 3 * x + 3]
                a = 255
            else:
                bit = (blob[row + (x * bpp) // 8] >> (8 - bpp - (x * bpp) % 8)) & ((1 << bpp) - 1)
                r, g, b = palette[bit]
                a = 255
            masked = (blob[mrow + x // 8] >> (7 - x % 8)) & 1 if mask_off + mask_stride * h <= len(blob) else 0
            px[x, y] = (r, g, b, a if bpp == 32 else (0 if masked else 255))
    if bpp == 32 and not any_alpha:         # old 32-bit cursors without alpha: use the mask
        for y in range(h):
            mrow = mask_off + mask_stride * (h - 1 - y)
            for x in range(w):
                masked = (blob[mrow + x // 8] >> (7 - x % 8)) & 1
                r, g, b, _ = px[x, y]
                px[x, y] = (r, g, b, 0 if masked else 255)
    return img


def parse_ani(data):
    """Return [(image, xhot, yhot, delay_ms)] in display order."""
    if data[:4] != b'RIFF' or data[8:12] != b'ACON':
        raise ValueError('not an ANI file')
    frames, rates, seq, header = [], None, None, None

    def chunks(buf, start, end):
        pos = start
        while pos + 8 <= end:
            cid, size = buf[pos:pos + 4], struct.unpack_from('<I', buf, pos + 4)[0]
            yield cid, pos + 8, size
            pos += 8 + size + (size & 1)

    for cid, pos, size in chunks(data, 12, len(data)):
        if cid == b'anih':
            header = struct.unpack_from('<9I', data, pos)
        elif cid == b'rate':
            rates = list(struct.unpack_from('<%dI' % (size // 4), data, pos))
        elif cid == b'seq ':
            seq = list(struct.unpack_from('<%dI' % (size // 4), data, pos))
        elif cid == b'LIST' and data[pos:pos + 4] == b'fram':
            for fid, fpos, fsize in chunks(data, pos + 4, pos + size):
                if fid == b'icon':
                    frames.append(parse_ico(data[fpos:fpos + fsize])[0])
    if header is None:
        raise ValueError('ANI without anih')
    nframes, nsteps, jif = header[1], header[2], header[7]
    order = seq or list(range(len(frames)))
    out = []
    for step, idx in enumerate(order[:nsteps or len(order)]):
        j = rates[step] if rates else jif
        img, xh, yh = frames[idx]
        out.append((img, xh, yh, max(1, round(j * 1000 / 60))))
    return out


def load(path):
    with open(path, 'rb') as f:
        return parse(f.read())


def parse(data):
    if data[:4] == b'RIFF':
        return parse_ani(data)
    img, xh, yh = max(parse_ico(data), key=lambda e: e[0].width)
    return [(img, xh, yh, 0)]


if __name__ == '__main__':
    for path in sys.argv[1:]:
        frames = load(path)
        img, xh, yh, _ = frames[0]
        print('%-34s %dx%d hot %d,%d frames %d delays %s' % (
            path.rsplit('/', 1)[-1], img.width, img.height, xh, yh, len(frames),
            sorted({d for *_, d in frames})))
