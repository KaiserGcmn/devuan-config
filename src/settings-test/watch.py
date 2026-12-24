"""Sees when a window appears, from outside: used by speed.py and t_bar.py."""
import ctypes as C
import time


class Watch:
    """Looks at the screen itself: a strip through the place of the panel, about every thousandth of a second."""
    WIDE, ALL_PLANES, ZPIXMAP = 24, C.c_ulong(-1), 2

    class Image(C.Structure):
        _fields_ = [('width', C.c_int), ('height', C.c_int), ('xoffset', C.c_int), ('format', C.c_int), ('data', C.c_void_p),
                    ('byte_order', C.c_int), ('unit', C.c_int), ('bit_order', C.c_int), ('pad', C.c_int), ('depth', C.c_int),
                    ('line', C.c_int)]

    def __init__(self, name, middle, high=1172):
        self.x = C.CDLL('libX11.so.6')
        self.x.XOpenDisplay.restype, self.x.XDefaultRootWindow.restype = C.c_void_p, C.c_ulong
        self.x.XGetImage.restype = C.POINTER(self.Image)
        self.d = C.c_void_p(self.x.XOpenDisplay(name.encode()))
        self.place = C.c_ulong(self.x.XDefaultRootWindow(self.d)), middle - self.WIDE // 2, 0, self.WIDE, high
        self.before = self.look()

    def look(self):
        image = self.x.XGetImage(self.d, *self.place, self.ALL_PLANES, self.ZPIXMAP)
        line, high = image.contents.line, image.contents.height
        data = C.string_at(image.contents.data, line * high)
        self.x.XFree(C.c_void_p(image.contents.data))
        self.x.XFree(image)
        return data

    def run(self, seconds):
        """[(time, picture)], every one that differs from the one before."""
        end, seen = time.monotonic() + seconds, [(0, self.before)]
        while time.monotonic() < end:
            data = self.look()
            if data != seen[-1][1]:
                seen.append((time.monotonic(), data))
            time.sleep(0.0005)
        self.x.XCloseDisplay(self.d)
        return seen[1:]

    def result(self, began, seen):
        """Milliseconds until something was seen and until the whole panel was there (a clock in it may go on),
        and the number of pictures until then."""
        line = len(self.before) // self.place[-1]
        rows = lambda data: [data[i:i + line] for i in range(0, len(data), line)]
        old, last = rows(self.before), rows(seen[-1][1])
        panel = [i for i, row in enumerate(last) if row != old[i]]
        whole = len(seen) - 1
        for i in range(len(seen) - 2, -1, -1):
            now = rows(seen[i][1])
            if sum(now[k] != last[k] for k in panel) > len(panel) * 0.08:
                break
            whole = i
        return [1000 * (seen[0][0] - began), 1000 * (seen[whole][0] - began), whole + 1]
