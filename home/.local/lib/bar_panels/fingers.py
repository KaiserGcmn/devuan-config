"""Fingerprints: fprintd through D-Bus. It asks for the password itself, through the password window of the
session, before it saves or forgets a finger."""
from gi.repository import Gio, GLib

NAME, MANAGER, DEVICE = 'net.reactivated.Fprint', 'net.reactivated.Fprint.Manager', 'net.reactivated.Fprint.Device'
FINGERS = [(side + '-' + part, (side + ' ' + part.replace('-', ' ')).capitalize()) for side in ('right', 'left')
           for part in ('index-finger', 'thumb', 'middle-finger', 'ring-finger', 'little-finger')]
AGAIN = {
    'enroll-swipe-too-short': 'Too short, once more',
    'enroll-finger-not-centered': 'Put the finger in the middle of the reader',
    'enroll-remove-and-retry': 'Lift the finger, then touch again',
}
ENDS = {
    'enroll-duplicate': 'This finger is saved already.',
    'enroll-data-full': 'The reader has no room for another finger.',
    'enroll-disconnected': 'The reader is gone.',
}
WAIT = GLib.MAXINT32    # the password window has no time limit


class Reader:
    """fingers: the saved ones, or None without a reader. While one is being saved, saving is its name, step how
    often it was read, steps how often it must be and hint what to do. on_change runs after each change."""

    def __init__(self, on_change):
        self.on_change = on_change
        self.path = self.fingers = self.saving = self.error = None
        self.step, self.steps, self.hint, self.busy = 0, 0, '', False
        self.signal, self.round = 0, 0
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            self.bus = None

    def call(self, path, interface, method, args, done, failed=None, timeout=5000):
        """done(answer) or failed(what went wrong). An answer that belongs to something given up is dropped."""
        number = self.round

        def finished(bus, result):
            try:
                answer, error = bus.call_finish(result).unpack(), None
            except GLib.Error as e:
                answer, error = None, e
            if number != self.round:
                return
            if error is None:
                done(answer)
            elif failed:
                failed(error)
        self.bus.call(NAME, path, interface, method, args, None, Gio.DBusCallFlags.NONE, timeout, None, finished)

    # ---------------------------------------------------------------- which are saved
    def look(self):
        """Ask for the saved fingers."""
        if self.bus is None or self.busy:
            return
        if self.path is None:
            self.call('/net/reactivated/Fprint/Manager', MANAGER, 'GetDefaultDevice', None, self.found)
        else:
            self.call(self.path, DEVICE, 'ListEnrolledFingers', GLib.Variant('(s)', ('',)), self.listed, self.none_listed)

    def found(self, answer):
        self.path = answer[0]
        self.call(self.path, 'org.freedesktop.DBus.Properties', 'Get', GLib.Variant('(ss)', (DEVICE, 'num-enroll-stages')),
                  lambda a: setattr(self, 'steps', a[0]))
        self.look()

    def listed(self, answer):
        self.fingers = list(answer[0])
        self.on_change()

    def none_listed(self, error):
        if 'NoEnrolledPrints' in (Gio.DBusError.get_remote_error(error) or ''):
            self.listed(([],))
        else:
            self.path = self.fingers = None
            self.on_change()

    # ---------------------------------------------------------------- change them
    def claim(self, then):
        self.busy, self.error = True, None
        self.call(self.path, DEVICE, 'Claim', GLib.Variant('(s)', ('',)), lambda _a: then(), self.failed, WAIT)

    def save(self, finger):
        self.saving, self.step, self.hint = finger, 0, 'Waiting for your password'
        self.claim(lambda: self.call(self.path, DEVICE, 'EnrollStart', GLib.Variant('(s)', (finger,)), self.started, self.failed, WAIT))
        self.signal = self.bus.signal_subscribe(NAME, DEVICE, 'EnrollStatus', self.path, None, Gio.DBusSignalFlags.NONE, self.read)
        self.on_change()

    def started(self, _answer):
        if not self.step:
            self.hint = 'Touch the reader and lift the finger, again and again'
        self.on_change()

    def read(self, _bus, _sender, _path, _interface, _name, args):
        result, ended = args.unpack()
        if not self.saving:
            return
        if result == 'enroll-stage-passed':
            self.step += 1
            self.hint = 'Good. Lift the finger and touch again'
        elif not ended:
            self.hint = AGAIN.get(result, 'Not read well, once more')
        if ended:
            self.error = None if result == 'enroll-completed' else ENDS.get(result, 'The finger was not saved. Try it again.')
            self.call(self.path, DEVICE, 'EnrollStop', None, self.let_go, self.let_go)
        self.on_change()

    def forget(self, finger):
        self.claim(lambda: self.call(self.path, DEVICE, 'DeleteEnrolledFinger', GLib.Variant('(s)', (finger,)), self.let_go,
                                     self.failed, WAIT))
        self.on_change()

    def failed(self, error):
        name = (Gio.DBusError.get_remote_error(error) or '').rpartition('.')[2]
        self.error = {'PermissionDenied': 'Nothing was changed: the password was not given.',
                      'AlreadyInUse': 'Another program uses the reader now.'}.get(name, 'The reader does not answer. Try it again.')
        self.let_go()

    def let_go(self, *_):
        """It is over, however it went: the reader is free for the lock screen again."""
        self.end()
        self.call(self.path, DEVICE, 'Release', None, lambda _a: self.look(), lambda _e: self.look())
        self.on_change()

    def end(self):
        if self.signal:
            self.bus.signal_unsubscribe(self.signal)
        self.saving, self.signal, self.busy = None, 0, False
        self.round += 1

    def cancel(self):
        """Give up what is being saved."""
        if not self.busy:
            return
        self.end()
        self.call(self.path, DEVICE, 'EnrollStop', None, self.let_go, self.let_go)
        self.on_change()
