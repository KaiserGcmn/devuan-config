"""The Touchpad page: pointer, scrolling, tapping and what the swipes do."""
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk  # noqa: E402

from . import touchpad  # noqa: E402
from .ui import margins, styled  # noqa: E402

SWITCHES = (    # setting, name, icon, what it does
    ('natural', 'Natural scrolling', 'object-flip-vertical-symbolic', 'The page follows the fingers'),
    ('tap', 'Tap to click', 'input-touchpad-symbolic', 'Two fingers: right, three: middle'),
    ('drag_lock', 'Keep hold while dragging', 'list-drag-handle-symbolic',
     'Lifting the finger does not drop it'),
    ('off_with_mouse', 'Off with a mouse', 'input-mouse-symbolic', 'No touchpad while a mouse is connected'),
)
MORE = (        # only in the settings window
    ('rest_typing', 'Rests while you type', 'input-keyboard-symbolic', 'The palm does not move the pointer'),
    ('fingers_click', 'Press with two fingers for right', 'input-touchpad-symbolic', 'Off: press the right corner for it'),
    ('edge', 'Scroll at the edge', 'object-flip-vertical-symbolic', 'One finger at the right edge instead of two anywhere'),
    ('flat', 'Same speed always', 'media-playback-pause-symbolic', 'A fast finger does not make the pointer faster'),
    ('left', 'Left-handed', 'object-flip-horizontal-symbolic', 'The left and the right click change places'),
)
LONG = {        # for the settings window, which has room
    'speed': 'How far it goes when you move the finger. The login screen uses the same speed',
    'scroll': 'How far a page moves when you scroll',
    'natural': 'The page moves with your fingers, as on a phone. Off: the other way round, as with the wheel of a mouse',
    'tap': 'A tap is enough, you need not press: one finger clicks, two are the right button, three the middle one',
    'drag_lock': 'While you drag something you can lift the finger for a moment, for example at the edge, without dropping it',
    'off_with_mouse': 'The touchpad does nothing while a mouse is connected, so that your palm cannot move the pointer',
    'rest_typing': 'The touchpad does nothing while you write, so that your palm cannot move the pointer. Switch it off for games that need both',
    'fingers_click': 'Press down with two fingers for the right button, with three for the middle one. Off: press the lower right corner',
    'edge': 'One finger along the right edge scrolls. Off: two fingers anywhere do it',
    'flat': 'The pointer goes equally far at any speed. Off: a quick move goes further',
    'left': 'The left and the right click change places',
    'swipe_length': 'How far three or four fingers move before it counts. Make it longer if it happens by mistake',
    'right_is_next': 'Three fingers to the right go to the next workspace. Off: to the one before',
}
GESTURES = (
    ('three_up', 'Three fingers up', 'go-up-symbolic'),
    ('three_down', 'Three fingers down', 'go-down-symbolic'),
    ('four_up', 'Four fingers up', 'go-up-symbolic'),
    ('four_down', 'Four fingers down', 'go-down-symbolic'),
)


class TouchpadPage:
    """Part of Panel (panel.py)."""

    def rebuild_touchpad(self):
        box = self.touchpad_box
        self.clear(box)
        with touchpad.Touchpads() as pads:
            there = pads.now()
        long = LONG if self.BIG else {}
        now = {key: value for key, value in {**touchpad.load(), **there}.items() if key in there or key not in touchpad.DEVICE or not there}
        self.setting_slider(box, 'input-touchpad-symbolic', 'Pointer', (0, 100), (now['speed'] + 1) * 50,
                            '%d %%', lambda v: self.set_touchpad(speed=round(v / 50 - 1, 2)), about=long.get('speed'))
        # The driver takes the way for one step, so less of it is faster.
        self.setting_slider(box, 'input-mouse-symbolic', 'Scrolling', (30, 150),
                            100 * touchpad.SCROLL / now['scroll'], '%d %%',
                            lambda v: self.set_touchpad(scroll=max(10, min(50, round(100 * touchpad.SCROLL / v)))), about=long.get('scroll'))
        for key, name, icon, about in SWITCHES + (MORE if self.BIG else ()):
            if key not in now:          # this touchpad or its driver cannot do it
                continue
            self.setting_switch(box, icon, name, long.get(key, about), now[key], lambda on, k=key: self.set_touchpad(**{k: on}))
        if self.BIG:
            box.pack_start(self.part('Swipes'), False, False, 0)
            self.part_note(box, 'Three fingers to the side change the workspace, four take the window along. What the swipes up and down do, you choose here.')
        self.setting_slider(box, 'gesture-two-finger-swipe-right-symbolic', 'Swipe length', (4, 30),
                            now['swipe_length'], '%d mm', lambda v: self.set_touchpad(swipe_length=round(v)), about=long.get('swipe_length'))
        self.setting_switch(box, 'go-next-symbolic', 'Right is the next workspace',
                            long.get('right_is_next', 'Off: right goes back to the one before'), now['right_is_next'],
                            lambda on: self.set_touchpad(right_is_next=on))
        for key, name, icon in GESTURES:
            opened = key == self.gesture_open
            outer = self.row(box, icon, name, touchpad.ACTIONS[now[key]], opened, lambda k=key: self.open_gesture(k))
            if opened:
                grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
                for i, (action, label) in enumerate(touchpad.ACTIONS.items()):
                    b = styled(Gtk.Button(label=label), 'qs-btn')
                    if action == now[key]:
                        styled(b, 'primary')
                    b.connect('clicked', lambda *_a, k=key, a=action: self.choose_gesture(k, a))
                    grid.attach(b, i % 2, i // 2, 1, 1)
                outer.pack_start(grid, False, False, 0)
        if not self.BIG:
            self.note(box, 'Three fingers to the side change the workspace, four take the window along.')
        self.touchpad_reset = margins(styled(Gtk.Button(label='Back to the defaults'), 'qs-link'), 6, 8, 4, 8)
        self.touchpad_reset.set_halign(Gtk.Align.START)
        self.touchpad_reset.connect('clicked', lambda *_: self.reset_touchpad())
        box.pack_start(self.touchpad_reset, False, False, 0)
        box.show_all()
        self.touchpad_reset.set_visible(any(now.get(key, value) != value for key, value in touchpad.DEFAULTS.items()))
        self.fit()

    def set_touchpad(self, **changes):
        """The device follows at once; the file is written when a slider rests."""
        device = {key: value for key, value in changes.items() if key in touchpad.DEVICE}
        if device:
            with touchpad.Touchpads() as pads:
                pads.set(**device)
        self.touchpad_reset.show()
        self.touchpad_wish.update(changes)
        self.later('touchpad', self.save_touchpad)

    def save_touchpad(self):
        wish, self.touchpad_wish = self.touchpad_wish, {}
        if wish:
            touchpad.save(**wish)

    def reset_touchpad(self):
        self.touchpad_wish, self.gesture_open = {}, None
        touchpad.reset()
        self.rebuild_touchpad()

    def open_gesture(self, key):
        self.gesture_open = None if self.gesture_open == key else key
        self.save_touchpad()
        self.rebuild_touchpad()

    def choose_gesture(self, key, action):
        self.touchpad_wish[key], self.gesture_open = action, None
        self.save_touchpad()
        self.rebuild_touchpad()
