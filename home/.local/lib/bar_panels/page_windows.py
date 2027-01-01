"""The Windows page of the settings window: how dwm lays them out. It follows at once."""
from . import desktop, windows

LAYOUTS = [('tile', 'Beside each other'), ('mono', 'One at a time'), ('float', 'Free')]


class WindowsPage:
    """Part of Settings (settings.py)."""

    def rebuild_windows(self):
        box, now = self.windows_box, desktop.load()
        self.clear(box)
        change = lambda **what: (desktop.save(**what), self.rebuild_windows())
        self.setting_chips(box, 'view-grid-symbolic', 'Workspaces begin', 'Before they have windows. Beside each other: you see all. One at a time: each fills the screen. '
                           'Free: you place them yourself', LAYOUTS, now['window_layout'], lambda v: change(window_layout=v))
        self.setting_slider(box, 'view-dual-symbolic', 'Main window', desktop.LIMITS['window_main'], now['window_main'], '%d %%',
                            lambda v: self.later('main', lambda: self.set_windows(window_main=round(v))), step=5,
                            about='How wide the big window at the left is. Alt+H and Alt+L change it on one workspace')
        self.setting_slider(box, 'view-fullscreen-symbolic', 'Gap between', desktop.LIMITS['window_gap'], now['window_gap'], '%d px',
                            lambda v: self.later('gap', lambda: self.set_windows(window_gap=round(v))), step=2,
                            about='Empty space around windows beside each other. One that is alone still fills the screen')
        self.setting_chips(box, 'window-new-symbolic', 'A new window', 'Where it opens: as the big one at the left, or below the others at the right', [('main', 'Takes the main place'), ('last', 'Goes last')],
                           now['window_new'], lambda v: change(window_new=v))
        self.setting_switch(box, 'input-mouse-symbolic', 'Active under the pointer', 'The window under the pointer gets what you type, without a click. Off: you click a window first',
                            now['window_follow'], lambda on: self.set_windows(window_follow=on))
        self.windows_reset = self.link(box, 'Back to the defaults', lambda: change(**windows.DEFAULTS))
        box.show_all()
        self.show_windows_reset()

    def set_windows(self, **changes):
        desktop.save(**changes)
        self.show_windows_reset()

    def show_windows_reset(self):
        now = desktop.load()
        self.windows_reset.set_visible(any(now[key] != usual for key, usual in windows.DEFAULTS.items()))
