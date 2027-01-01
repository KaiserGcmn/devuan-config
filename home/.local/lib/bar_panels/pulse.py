"""One connection to PulseAudio, through its own library (libpulse) and GLib's main loop.

Asking with pactl starts a process for every question, four at each opening of quick settings and
one more to listen. A question costs almost nothing here, and while nobody asks nothing runs.
Nothing waits either: the answers arrive in the main loop, within a thousandth of a second or so."""
import ctypes as C

SINK, SOURCE, STREAM, RECORD, SERVER = 0, 1, 2, 3, 7       # what an event is about (pa_subscription_event_type)
READY, FAILED, ENDED = 4, 5, 6                  # pa_context_state
NO_AUTOSPAWN = 1
NORMAL = 0x10000                                # 100 %
NOTE = C.CFUNCTYPE(None, C.c_void_p, C.c_void_p)
EVENT = C.CFUNCTYPE(None, C.c_void_p, C.c_int, C.c_uint32, C.c_void_p)


class Info(C.Structure):
    """The beginning of pa_sink_info and of pa_source_info, which are alike up to here."""
    class Sample(C.Structure):
        _fields_ = [('format', C.c_int), ('rate', C.c_uint32), ('channels', C.c_uint8)]

    class Channels(C.Structure):        # pa_channel_map and pa_cvolume
        _fields_ = [('count', C.c_uint8), ('values', C.c_uint32 * 32)]
    _fields_ = [('name', C.c_char_p), ('index', C.c_uint32), ('description', C.c_char_p), ('sample', Sample),
                ('map', Channels), ('owner_module', C.c_uint32), ('volume', Channels), ('mute', C.c_int)]


ANSWER = C.CFUNCTYPE(None, C.c_void_p, C.POINTER(Info), C.c_int, C.c_void_p)


def load():
    pulse, loop = C.CDLL('libpulse.so.0'), C.CDLL('libpulse-mainloop-glib.so.0')
    void, text = C.c_void_p, C.c_char_p
    for lib, name, result, *arguments in (
            (loop, 'pa_glib_mainloop_new', void, void), (loop, 'pa_glib_mainloop_get_api', void, void),
            (pulse, 'pa_context_new', void, void, text),
            (pulse, 'pa_context_connect', C.c_int, void, text, C.c_int, void),
            (pulse, 'pa_context_disconnect', None, void), (pulse, 'pa_context_unref', None, void),
            (pulse, 'pa_context_get_state', C.c_int, void),
            (pulse, 'pa_context_set_state_callback', None, void, NOTE, void),
            (pulse, 'pa_context_set_subscribe_callback', None, void, EVENT, void),
            (pulse, 'pa_context_subscribe', void, void, C.c_int, void, void),
            (pulse, 'pa_context_get_sink_info_by_name', void, void, text, ANSWER, void),
            (pulse, 'pa_context_get_source_info_by_name', void, void, text, ANSWER, void),
            (pulse, 'pa_operation_unref', None, void)):
        call = getattr(lib, name)
        call.restype, call.argtypes = result, arguments
    return pulse, loop.pa_glib_mainloop_get_api(loop.pa_glib_mainloop_new(None))


class Pulse:
    """on_ready() and on_end() tell when the connection stands and when it is gone, on_event(what) that
    something changed: SINK, SOURCE, STREAM (a program plays), RECORD or SERVER."""
    library = None

    def __init__(self, name, on_ready, on_end, on_event):
        if Pulse.library is None:
            Pulse.library = load()
        self.lib, api = Pulse.library
        self.on_ready, self.on_end, self.on_event = on_ready, on_end, on_event
        self.context, self.ready = self.lib.pa_context_new(api, name.encode()), False
        # libpulse keeps only the address of these, so they must live as long as the connection.
        self.calls = NOTE(self.state), EVENT(lambda _c, kind, _i, _u: self.on_event(kind & 0x0f)), ANSWER(self.answer)
        self.asked = {}         # number of a question -> what to do with its answer
        self.lib.pa_context_set_state_callback(self.context, self.calls[0], None)
        self.lib.pa_context_set_subscribe_callback(self.context, self.calls[1], None)
        self.lib.pa_context_connect(self.context, None, NO_AUTOSPAWN, None)     # state() tells if it fails

    def state(self, _context, _user):
        now = self.lib.pa_context_get_state(self.context)
        if now == READY:
            self.ready = True
            self.on_ready()
        elif now in (FAILED, ENDED):
            self.ready = False
            self.on_end()

    def listen(self, *what):
        self.started(self.lib.pa_context_subscribe(self.context, sum(1 << kind for kind in what), None, None))

    def ask(self, kind, done):
        """done(volume in percent, muted, volume of each channel) for the sink or source in use; done(None, None, []) if there
        is none. The loudest channel counts."""
        number = max(self.asked, default=0) + 1
        self.asked[number] = done
        call, name = ((self.lib.pa_context_get_sink_info_by_name, b'@DEFAULT_SINK@') if kind == SINK
                      else (self.lib.pa_context_get_source_info_by_name, b'@DEFAULT_SOURCE@'))
        self.started(call(self.context, name, self.calls[2], number))

    def answer(self, _context, info, end, number):
        # First the answer, then once more with end set; only that if there is no such device.
        done = self.asked.pop(number, None)
        if done:
            found = None if end else info.contents
            each = list(found.volume.values[:found.volume.count]) if found else []
            done(*((max(each, default=0) * 100 + NORMAL // 2) // NORMAL, bool(found.mute), each) if found else (None, None, each))

    def started(self, operation):
        if operation:
            self.lib.pa_operation_unref(operation)

    def close(self):
        """No call comes any more after this."""
        if self.context:
            self.lib.pa_context_set_state_callback(self.context, NOTE(), None)
            self.lib.pa_context_set_subscribe_callback(self.context, EVENT(), None)
            self.lib.pa_context_disconnect(self.context)
            self.lib.pa_context_unref(self.context)
            self.context, self.ready, self.asked = None, False, {}
