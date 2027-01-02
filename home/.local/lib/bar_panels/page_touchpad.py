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
PARTS = (       # of the settings window
    ('Pointer', ('speed', 'flat')),
    ('Clicks', ('tap', 'fingers_click', 'drag_lock', 'left')),
    ('Scrolling', ('scroll', 'natural', 'edge')),
    ('Off by itself', ('rest_typing', 'off_with_mouse')),
)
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
        if self.BIG:
            for title, keys in PARTS:
                if any(key in now for key in keys):
                    box.pack_start(self.part(title), False, False, 0)
                    for key in keys:
                        self.touchpad_row(box, key, now, long)
        else:
            for key in ('speed', 'scroll', *(key for key, *_ in SWITCHES)):
                self.touchpad_row(box, key, now, long)
        if self.BIG:
            box.pack_start(self.part('Swipes'), False, False, 0)
            self.part_note(box, 'Three fingers to the side change the workspace, four take the window along. What the swipes up and down do, you choose here.')
        self.setting_slider(box, 'gesture-two-finger-swipe-right-symbolic', 'Swipe length', (4, 30),
                            now['swipe_length'], '%d mm', lambda v: self.set_touchpad(swipe_length=round(v)), about=long.get('swipe_length'))
        self.setting_switch(box, 'go-next-symbolic', 'Right is the next workspace',
                            long.get('right_is_next', 'Off: right goes back to the one before'), now['right_is_next'],
                            lambda on: self.set_touchpad(right_is_next=on))
        for key, name, icon in GESTURES:
            self.setting_choice(box, key, icon, name, list(touchpad.ACTIONS.items()), now[key],
                                lambda action, k=key: self.touchpad_wish.update({k: action}), self.rebuild_gestures, 2)
        if not self.BIG:
            self.note(box, 'Three fingers to the side change the workspace, four take the window along.')
        self.touchpad_reset = margins(styled(Gtk.Button(label='Back to the defaults'), 'qs-link'), 6, 8, 4, 8)
        self.touchpad_reset.set_halign(Gtk.Align.START)
        self.touchpad_reset.connect('clicked', lambda *_: self.reset_touchpad())
        box.pack_start(self.touchpad_reset, False, False, 0)
        box.show_all()
        self.touchpad_reset.set_visible(any(now.get(key, value) != value for key, value in touchpad.DEFAULTS.items()))
        self.fit()

    def touchpad_row(self, box, key, now, long):
        if key not in now:          # this touchpad or its driver cannot do it
            return
        if key == 'speed':
            self.setting_slider(box, 'input-touchpad-symbolic', 'Speed' if self.BIG else 'Pointer', (0, 100), (now['speed'] + 1) * 50,
                                '%d %%', lambda v: self.set_touchpad(speed=round(v / 50 - 1, 2)), about=long.get('speed'))
        elif key == 'scroll':
            # The driver takes the way for one step, so less of it is faster.
            self.setting_slider(box, 'input-mouse-symbolic', 'Speed' if self.BIG else 'Scrolling', (30, 150),
                                100 * touchpad.SCROLL / now['scroll'], '%d %%',
                                lambda v: self.set_touchpad(scroll=max(10, min(50, round(100 * touchpad.SCROLL / v)))), about=long.get('scroll'))
        else:
            name, icon, about = next(row[1:] for row in SWITCHES + MORE if row[0] == key)
            self.setting_switch(box, icon, name, long.get(key, about), now[key], lambda on: self.set_touchpad(**{key: on}))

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
        self.touchpad_wish, self.opened = {}, None
        touchpad.reset()
        self.rebuild_touchpad()

    def rebuild_gestures(self):
        self.save_touchpad()
        self.rebuild_touchpad()
