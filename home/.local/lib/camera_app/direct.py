"""The graphics chip draws the camera's picture by itself (2026-12-25).

Before, the chip made each picture smaller and the processor read it back: 15 of the 20 ms between the camera
and the screen, and a quarter of one core. Here the decoded picture stays in the chip. EGL draws it into a
pixmap of the X server, with the zoom, the mirror and the size, and cairo puts the pixmap into the window like
any other picture, so the labels and cards over it work as before. Nothing has to be set up again when the
zoom, the mirror or the size changes; that is where Intel's video driver used to crash.

It needs DRI3 in the X server and a driver that shares its pictures (DMABuf). Else open_direct() returns None
and window.py takes the way through the memory. Everything here runs in GTK's thread. There is no Python
package for EGL on this system, so it is called through ctypes."""
import ctypes
import sys
from ctypes import CFUNCTYPE, byref, c_char_p, c_double, c_float, c_int, c_uint, c_ulong, c_void_p

import gi

gi.require_version('GdkX11', '3.0')
gi.require_version('GstAllocators', '1.0')
gi.require_version('GstVideo', '1.0')
from gi.repository import Gdk, GdkX11, GstAllocators, GstVideo

EXTERNAL = 0x8D65       # GL_TEXTURE_EXTERNAL_OES: a texture that turns YUV into RGB when it is read
VERTEX = b"""
attribute vec2 spot; uniform vec4 part; varying highp vec2 at;
void main() { at = part.xy + vec2(spot.x, 1.0 - spot.y) * part.zw; gl_Position = vec4(spot * 2.0 - 1.0, 0.0, 1.0); }"""
# Four spots for each pixel, else fine lines would flicker in a small window.
FRAGMENT = b"""#extension GL_OES_EGL_image_external : require
precision highp float; uniform samplerExternalOES picture; uniform vec2 apart; varying highp vec2 at;
void main() {
  vec2 other = vec2(apart.x, -apart.y);
  gl_FragColor = vec4((texture2D(picture, at + apart).rgb + texture2D(picture, at - apart).rgb +
                       texture2D(picture, at + other).rgb + texture2D(picture, at - other).rgb) / 4.0, 1.0); }"""


def libraries():
    egl, gl, x, cairo, gdk = (ctypes.CDLL(name) for name in ('libEGL.so.1', 'libGLESv2.so.2', 'libX11.so.6', 'libcairo.so.2', 'libgdk-3.so.0'))
    p, i, u, xid = c_void_p, c_int, c_uint, c_ulong
    for f, result, *takes in (
            (egl.eglGetProcAddress, p, c_char_p), (egl.eglInitialize, u, p, p, p), (egl.eglQueryString, c_char_p, p, i), (egl.eglBindAPI, u, u),
            (egl.eglChooseConfig, u, p, p, p, i, p), (egl.eglGetConfigAttrib, u, p, p, i, p), (egl.eglCreateContext, p, p, p, p, p),
            (egl.eglCreatePixmapSurface, p, p, p, xid, p), (egl.eglDestroySurface, u, p, p), (egl.eglMakeCurrent, u, p, p, p, p),
            (gl.glGetString, c_char_p, u), (gl.glUniform4f, None, i, c_float, c_float, c_float, c_float), (gl.glUniform2f, None, i, c_float, c_float),
            (gl.glClearColor, None, c_float, c_float, c_float, c_float),
            (x.XQueryExtension, i, p, c_char_p, p, p, p), (x.XDefaultRootWindow, xid, p), (x.XDefaultScreen, i, p), (x.XDefaultVisual, p, p, i),
            (x.XVisualIDFromVisual, xid, p), (x.XCreatePixmap, xid, p, xid, u, u, u), (x.XFreePixmap, i, p, xid),
            (x.XGetImage, p, p, xid, i, i, u, u, xid, i), (x.XGetPixel, xid, p, i, i), (x.XDestroyImage, i, p),
            (cairo.cairo_xlib_surface_create, p, p, xid, p, i, i), (cairo.cairo_surface_destroy, None, p), (cairo.cairo_surface_mark_dirty, None, p),
            (cairo.cairo_set_source_surface, None, p, p, c_double, c_double), (cairo.cairo_paint, None, p), (gdk.gdk_x11_display_get_xdisplay, p, p)):
        f.restype, f.argtypes = result, takes
    return egl, gl, x, cairo, gdk


class Direct:
    """Raises OSError if it cannot work here."""

    def __init__(self):
        display = Gdk.Display.get_default()
        if not isinstance(display, GdkX11.X11Display):
            raise OSError('not on X11')
        self.trap = display
        self.egl, self.gl, self.x, self.cairo, gdk = libraries()
        self.server = gdk.gdk_x11_display_get_xdisplay(hash(display))       # hash() of a GObject is its address
        if not self.x.XQueryExtension(self.server, b'DRI3', *(byref(c_int()) for _ in range(3))):
            raise OSError('the X server has no DRI3')
        functions = {}
        for name, result, *takes in (('eglGetPlatformDisplayEXT', c_void_p, c_uint, c_void_p, c_void_p),
                                     ('eglCreateImageKHR', c_void_p, c_void_p, c_void_p, c_uint, c_void_p, c_void_p),
                                     ('eglDestroyImageKHR', c_uint, c_void_p, c_void_p),
                                     ('glEGLImageTargetTexture2DOES', None, c_uint, c_void_p)):
            address = self.egl.eglGetProcAddress(name.encode())
            if not address:
                raise OSError('no %s' % name)
            functions[name] = CFUNCTYPE(result, *takes)(address)
        self.create_image, self.destroy_image = functions['eglCreateImageKHR'], functions['eglDestroyImageKHR']
        self.to_texture = functions['glEGLImageTargetTexture2DOES']
        self.display = functions['eglGetPlatformDisplayEXT'](0x31D5, self.server, None)     # EGL_PLATFORM_X11
        if not self.display or not self.egl.eglInitialize(self.display, None, None):
            raise OSError('EGL does not start')
        if b'EGL_EXT_image_dma_buf_import_modifiers' not in self.egl.eglQueryString(self.display, 0x3055):
            raise OSError('EGL cannot take pictures of the chip')
        self.egl.eglBindAPI(0x30A0)                                         # OpenGL ES
        self.visual = self.x.XDefaultVisual(self.server, self.x.XDefaultScreen(self.server))
        self.config = self.find_config()
        self.context = self.egl.eglCreateContext(self.display, self.config, None, (c_int * 3)(0x3098, 2, 0x3038))     # version 2
        if not self.context:
            raise OSError('no context')
        self.size = self.pixmap = self.target = self.surface = self.program = None
        self.resize(16, 16)
        if b'llvmpipe' in self.gl.glGetString(0x1F01) or b'softpipe' in self.gl.glGetString(0x1F01):
            raise OSError('there is no graphics chip')
        self.try_it()
        self.prepare()

    def find_config(self):
        """The one with the colours of the screen, for pixmaps."""
        wanted = (c_int * 11)(0x3033, 2, 0x3040, 4, 0x3024, 8, 0x3021, 0, 0x3025, 0, 0x3038)    # pixmap, ES 2, red, alpha, depth
        found, count, value = (c_void_p * 64)(), c_int(), c_int()
        self.egl.eglChooseConfig(self.display, wanted, found, 64, byref(count))
        for config in found[:count.value]:
            self.egl.eglGetConfigAttrib(self.display, config, 0x302E, byref(value))             # EGL_NATIVE_VISUAL_ID
            if value.value == self.x.XVisualIDFromVisual(self.visual):
                return config
        raise OSError('EGL has not the colours of the screen')

    def try_it(self):
        """Some X servers do not say that they keep their pixmaps to themselves; the window would stay black."""
        self.gl.glClearColor(1, 0, 1, 1)
        self.gl.glClear(0x4000)
        self.gl.glFlush()
        image = self.x.XGetImage(self.server, self.pixmap, 8, 8, 1, 1, 0xFFFFFF, 2)
        seen = image and self.x.XGetPixel(image, 0, 0) & 0xFFFFFF
        if image:
            self.x.XDestroyImage(image)
        if seen != 0xFF00FF:
            raise OSError('the X server does not share its pixmaps')

    def prepare(self):
        gl = self.gl
        self.program = gl.glCreateProgram()
        for kind, text in ((0x8B31, VERTEX), (0x8B30, FRAGMENT)):
            shader, good, log = gl.glCreateShader(kind), c_int(), ctypes.create_string_buffer(400)
            gl.glShaderSource(shader, 1, (c_char_p * 1)(text), None)
            gl.glCompileShader(shader)
            gl.glGetShaderiv(shader, 0x8B81, byref(good))
            if not good.value:
                gl.glGetShaderInfoLog(shader, 400, None, log)
                raise OSError(log.value.decode(errors='replace').strip())
            gl.glAttachShader(self.program, shader)
        gl.glBindAttribLocation(self.program, 0, b'spot')
        gl.glLinkProgram(self.program)
        gl.glUseProgram(self.program)
        self.part, self.apart = (gl.glGetUniformLocation(self.program, name) for name in (b'part', b'apart'))
        self.corners = (c_float * 8)(0, 0, 1, 0, 0, 1, 1, 1)                # GL reads it from here each time
        gl.glVertexAttribPointer(0, 2, 0x1406, 0, 0, self.corners)
        gl.glEnableVertexAttribArray(0)
        texture = c_uint()
        gl.glGenTextures(1, byref(texture))
        gl.glBindTexture(EXTERNAL, texture)
        for what in (0x2801, 0x2800):                                       # smaller and larger: smooth
            gl.glTexParameteri(EXTERNAL, what, 0x2601)

    def new_pixmap(self, width, height):
        return self.x.XCreatePixmap(self.server, self.x.XDefaultRootWindow(self.server), width, height, 24)

    def resize(self, width, height):
        """A new pixmap. An error of the X server would end the program without the trap."""
        if self.size == (width, height):
            return
        self.trap.error_trap_push()
        old = self.surface, self.target, self.pixmap
        self.pixmap = self.new_pixmap(width, height)
        self.target = self.egl.eglCreatePixmapSurface(self.display, self.config, self.pixmap, None)
        good = self.target and self.egl.eglMakeCurrent(self.display, self.target, self.target, self.context)
        self.surface = self.cairo.cairo_xlib_surface_create(self.server, self.pixmap, self.visual, width, height)
        if old[0]:
            self.cairo.cairo_surface_destroy(old[0])
            self.egl.eglDestroySurface(self.display, old[1])
            self.x.XFreePixmap(self.server, old[2])
        if self.trap.error_trap_pop() or not good:
            raise OSError('no pixmap for the picture')
        self.size = width, height
        self.gl.glViewport(0, 0, width, height)

    def draw(self, sample, width, height, part, mirror):
        """The part of a decoded picture (left, top, width, height; 0 to 1) in this size. OSError if the chip refuses."""
        caps, buffer = sample.get_caps().get_structure(0), sample.get_buffer()
        meta, count = GstVideo.buffer_get_video_meta(buffer), buffer.n_memory()
        code, _, modifier = (caps.get_string('drm-format') or '').partition(':')
        if meta is None or not code:
            raise OSError('not a picture of the chip')
        modifier = int(modifier or '0', 16)
        # The camera's pictures are BT.601 and use 0 to 255, whatever the driver says (see README).
        tell = [0x3057, meta.width, 0x3056, meta.height, 0x3271, int.from_bytes(code.encode(), 'little'), 0x327B, 0x327F, 0x327C, 0x3282]
        for i in range(meta.n_planes):
            fd = GstAllocators.dmabuf_memory_get_fd(buffer.peek_memory(min(i, count - 1)))
            tell += [0x3272 + 3 * i, fd, 0x3273 + 3 * i, meta.offset[i], 0x3274 + 3 * i, meta.stride[i],
                     0x3443 + 2 * i, modifier & 0xFFFFFFFF, 0x3444 + 2 * i, modifier >> 32]
        self.resize(width, height)
        image = self.create_image(self.display, None, 0x3270, None, (c_int * (len(tell) + 1))(*(c_int(v).value for v in tell), 0x3038))
        if not image:
            raise OSError('the chip does not share this picture (0x%x)' % self.egl.eglGetError())
        self.to_texture(EXTERNAL, image)
        left, top, wide, high = part
        smaller = wide * meta.width / width                                 # pixels of the camera for one of the window
        apart = max(0, min(smaller / 4, (smaller - 1) / 2))
        self.gl.glUniform2f(self.apart, apart / meta.width, apart / meta.height)
        self.gl.glUniform4f(self.part, left + wide if mirror else left, top, -wide if mirror else wide, high)
        self.gl.glDrawArrays(5, 0, 4)
        self.gl.glFlush()
        self.destroy_image(self.display, image)
        if self.gl.glGetError():
            raise OSError('the chip did not draw the picture')
        self.cairo.cairo_surface_mark_dirty(self.surface)

    def paint(self, cr, x, y):
        """What draw() made, at this spot. cr: pycairo's Context; the cairo_t is the first thing in it (py3cairo.h)."""
        context = c_void_p.from_address(id(cr) + object.__basicsize__)
        self.cairo.cairo_set_source_surface(context, self.surface, x, y)
        self.cairo.cairo_paint(context)


def open_direct():
    """None if it cannot work here."""
    try:
        return Direct()
    except (OSError, AttributeError) as e:      # AttributeError: a function is missing in a library
        print('camera: the pictures go through the memory: %s' % e, file=sys.stderr)
        return None
