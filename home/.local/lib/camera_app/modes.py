"""Which pictures a camera offers. The program works with JPEG of 1920 x 1080, 30 a second; a camera that has others gets its
best ones made into these, so that everything after it stays the same. Only the driver is asked, which takes no time."""
import fcntl
import os
import struct

WIDTH, HEIGHT, RATE = 1920, 1080, 30
FORMATS, SIZES, RATES = 0xc0405602, 0xc02c564a, 0xc034564b      # VIDIOC_ENUM_FMT, _FRAMESIZES and _FRAMEINTERVALS
KINDS = {b'MJPG': 'image/jpeg', b'JPEG': 'image/jpeg', b'YUYV': 'video/x-raw,format=YUY2', b'NV12': 'video/x-raw,format=NV12'}
SMOOTH = 24         # pictures a second: a smaller picture is better than fewer
MADE = (' ! videorate ! videoconvert ! videoscale ! video/x-raw,format=I420,width=%d,height=%d,pixel-aspect-ratio=1/1,framerate=%d/1,'
        'colorimetry=(string)1:4:7:1 ! jpegenc quality=92' % (WIDTH, HEIGHT, RATE))


def every(ask, number, form, *first):
    """The answers of the driver to one of these questions, until it has no more."""
    for index in range(200):
        data = bytearray(struct.calcsize(form))
        struct.pack_into('=I%ds' % len(b''.join(first)), data, 0, index, b''.join(first))
        try:
            ask(number, data)
        except OSError:
            return
        yield struct.unpack(form, data)


def offered(ask):
    """[(kind, width, height, pictures a second as a fraction)]; ask(number, data) is the ioctl."""
    found = []
    for _, _, _, _, code, _ in every(ask, FORMATS, '=III32s4s16s', struct.pack('=I', 1)):
        if code not in KINDS:
            continue
        for _, _, kind, width, height, _ in every(ask, SIZES, '=I4sIII24s', code):
            if kind != 1:       # 1: one size, and not a range of them
                continue
            for answer in every(ask, RATES, '=I4sIIIII24s', code, struct.pack('=II', width, height)):
                if answer[4] == 1 and answer[5]:
                    found.append((KINDS[code], width, height, (answer[6], answer[5])))
    return found


def best(found):
    """The one to take: smooth, then big (more than needed does not count), then JPEG, which has room on the cable."""
    def worth(mode):
        kind, width, height, (over, under) = mode
        rate = over / under
        return min(rate, SMOOTH), min(width * height, WIDTH * HEIGHT), kind == 'image/jpeg', -width * height, -abs(rate - RATE)
    return max(found, key=worth, default=None)


def source(node, usual):
    """What GStreamer reads the camera with; usual is for a camera that has what the program wants."""
    try:
        fd = os.open(node, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        return usual % node
    try:
        found = offered(lambda number, data: fcntl.ioctl(fd, number, data))
    finally:
        os.close(fd)
    mode = best(found)
    if mode is None or ('image/jpeg', WIDTH, HEIGHT, (RATE, 1)) in found:
        return usual % node
    return made('v4l2src name=source device=%s' % node, mode)


def made(camera, mode):
    kind, width, height, (over, under) = mode
    # Raw pictures use 16 to 235 for black to white, JPEG 0 to 255. From one YUV to another videoconvert forgets that.
    decode = ' ! jpegdec' if kind == 'image/jpeg' else ' ! videoconvert ! video/x-raw,format=BGRx'
    return '%s ! %s,width=%d,height=%d,framerate=%d/%d%s%s' % (camera, kind, width, height, over, under, decode, MADE)
