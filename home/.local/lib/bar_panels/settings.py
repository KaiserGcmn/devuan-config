"""The big window with all settings (2026-12-24): a list of pages at the left, the page at the right. The
pages are the ones of quick settings (pages.py) with more room, and a few that only this window has.

It is an ordinary window, unlike the panel: it stays open when something else is clicked. dwm lets it
float, because it says that it is a dialog."""
import cairo
import json
import os
import re
import signal
import subprocess
import sys
import threading

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import computer, desktop, page_wallpaper, popups, printers, prompt, ready, ui  # noqa: E402
from .clockwork import languages  # noqa: E402
from .common import DND_LEVEL, HERE, STATE, early, esc, run_async, spawn  # noqa: E402
from .devices import XRANDR, backlight, camera_state, kbd_light, night_light  # noqa: E402
from .hours import has_lid  # noqa: E402
from .motion import Cutter, bigger  # noqa: E402
from .page_bar import BarPage  # noqa: E402
from .page_clock import ClockPage  # noqa: E402
from .page_display import DisplayPage  # noqa: E402
from .page_effects import EffectsPage  # noqa: E402
from .page_keyboard import KeyboardPage  # noqa: E402
from .page_lock import LockPage  # noqa: E402
from .page_mixer import MixerPage  # noqa: E402
from .page_paired import PairedPage  # noqa: E402
from .page_printers import PrintersPage  # noqa: E402
from .page_programs import ProgramsPage  # noqa: E402
from .page_quick import QuickPage  # noqa: E402
from .page_saved import SavedPage  # noqa: E402
from .page_storage import StoragePage  # noqa: E402
from .page_terminal import TerminalPage  # noqa: E402
from .page_wallpaper import WallpaperPage  # noqa: E402
from .page_windows import WindowsPage  # noqa: E402
from .pages import Pages  # noqa: E402
from .power import battery, charge_limit  # noqa: E402
from .touchpad import Touchpads  # noqa: E402
from .ui import icon_button, margins, set_class, show_if, styled, text_label  # noqa: E402

APP = 'local.settings'
SIZE = 1000, 900
WIDEST = 780            # of a page: longer lines are hard to follow
NARROW = 720            # below this width the list shows only its icons
GROUPS = (              # title of the group, and its pages: name for the command, title, icon
    ('', (('main', 'Overview', 'go-home-symbolic'),)),
    ('Connections', (
        ('wifi', 'Wi-Fi, cable', 'network-wireless-symbolic'),
        ('bluetooth', 'Bluetooth', 'bluetooth-active-symbolic'))),
    ('Screen and sound', (
        ('display', 'Display', 'video-display-symbolic'),
        ('sound', 'Sound', 'audio-volume-high-symbolic'))),
    ('Desktop', (
        ('appearance', 'Appearance', 'applications-graphics-symbolic'),
        ('wallpaper', 'Wallpaper', 'preferences-desktop-wallpaper-symbolic'),
        ('bar', 'Bar', 'bottom-bar-symbolic'),
        ('quick', 'Quick settings', 'view-app-grid-symbolic'),
        ('windows', 'Windows', 'view-grid-symbolic'),
        ('terminal', 'Terminal', 'utilities-terminal-symbolic'),
        ('notifications', 'Notifications', 'preferences-system-notifications-symbolic'))),
    ('Devices', (
        ('keyboard', 'Keyboard and mouse', 'input-keyboard-symbolic'),
        ('touchpad', 'Touchpad', 'input-touchpad-symbolic'),
        ('privacy', 'Camera, microphone', 'camera-web-symbolic'),
        ('printers', 'Printers', 'printer-symbolic'))),
    ('System', (
        ('power', 'Power and battery', 'battery-good-symbolic'),
        ('programs', 'Programs', 'preferences-desktop-apps-symbolic'),
        ('clock', 'Time and language', 'preferences-system-time-symbolic'),
        ('storage', 'Storage', 'drive-harddisk-symbolic'),
        ('session', 'Lock, shut down', 'system-shutdown-symbolic'),
        ('about', 'About', 'help-about-symbolic'))),
)
PAGES = tuple(page for _, pages in GROUPS for page in pages)
ABOUT = {               # below the title of the page: what it is for
    'main': 'The switches that are needed most, and how this computer is doing. A click on a tile switches it, its arrow opens more about it.',
    'wifi': 'Networks in reach, the ones this computer remembers, VPN and cable. Click a network to join it or to change how it is used. '
            'The switch above turns Wi-Fi off and on.',
    'bluetooth': 'Headphones, speakers, mice, keyboards and gamepads without a cable. Click a device to connect it or to change how it is used.',
    'display': 'Light and colours of the screen, the size of the picture, the text and the pointer, and a second screen.',
    'sound': 'Where sound comes out, which microphone is used, how loud each program is, and the short sounds of the desktop.',
    'wallpaper': 'Picture, GIF or video behind the windows, and on the login and lock screen.',
    'bar': 'The strip at the edge of the screen: where it is, how big it is and what it shows. It follows every change at once.',
    'quick': 'The small window that the Super key opens: what it shows, and in which order. Here in Settings everything stays.',
    'windows': 'How windows share the screen. At any time Alt+T, Alt+M and Alt+F change the arrangement of the workspace you are on.',
    'terminal': 'What stands before each command, and how a terminal begins. Open terminals follow with their next line. '
                'Colours are on Appearance, the size of the text is on Display.',
    'notifications': 'The messages that appear in a corner of the screen: when, where, for how long, and from which programs.',
    'keyboard': 'Layout and behaviour of the keys, and the speed and the buttons of the mouse. A keyboard or a mouse that you connect later '
                'gets the same settings.',
    'touchpad': 'Speed, clicks and scrolling, and what swipes with three and four fingers do.',
    'privacy': 'Whether programs can see and hear you. What is off here is off for every program until you switch it on again.',
    'printers': 'Printers on a USB cable or in the network. Nearly all that were made since 2012 work without a driver.',
    'power': 'How fast the computer works, and so how warm and how loud it gets.',
    'programs': 'Which program opens a link or a file when you click it, and which ones start by themselves after the login.',
    'clock': 'The time zone, the language of programs, and how they write dates and money.',
    'storage': 'How full the disks are, what waits in the trash, and which folders take the most room.',
    'session': 'Leave the computer, choose when it locks, and what the locked screen shows.',
    'about': 'What is in this computer, how busy and how warm it is, and whether everything that belongs to the desktop runs.',
}
FIND = (                # page, what is on it, other words for it
    ('wifi', 'Networks', 'internet wireless connect password'), ('wifi', 'IP address, router', 'dns speed signal mac details'),
    ('wifi', 'Own address, name servers', 'fixed static ip dns router'), ('wifi', 'Cable', 'ethernet wired lan'),
    ('wifi', 'Saved networks', 'forget password'), ('wifi', 'USB or built-in adapter', 'tp-link intel'),
    ('wifi', 'Hidden network', 'another ssid add'), ('wifi', 'Network of a school or company', 'eduroam user name enterprise wpa 802.1x'),
    ('wifi', 'Show a password', 'saved qr code phone share'), ('wifi', 'Band, adapter address', 'mac random private 5 ghz 2.4'),
    ('wifi', 'Connect by itself, before the others', 'priority prefer automatic'), ('wifi', 'Network that costs money', 'metered limited data mobile'),
    ('wifi', 'IPv6', 'internet protocol'), ('wifi', 'VPN', 'wireguard openvpn tunnel'),
    ('main', 'Airplane mode', 'flight radio off'), ('main', 'System check', 'problems repair'),
    ('bluetooth', 'Pair a device', 'headphones gamepad controller add'),
    ('bluetooth', 'Bluetooth name of this computer', 'rename alias'), ('bluetooth', 'Let others find it', 'visible discoverable phone'),
    ('bluetooth', 'Rename a device', 'name'), ('bluetooth', 'Music or calls, codec', 'headset a2dp ldac aac sbc microphone profile'),
    ('bluetooth', 'Ask before a device connects', 'trust automatic'),
    ('sound', 'Balance', 'left right'), ('sound', 'Louder than 100 %', 'boost amplify'), ('sound', 'Sound card', 'profile output hdmi headphones'),
    ('sound', 'Where a program plays', 'output device move'), ('sound', 'Programs that record', 'microphone use'),
    ('sound', 'Volume', 'loud speaker output headphones hdmi'), ('sound', 'Volume of one program', 'mixer application'),
    ('sound', 'Microphone level', 'input recording'), ('sound', 'Effect sounds', 'volume keys charger usb device notification alert timer mute own file mp3 change loudness'),
    ('sound', 'Test the speakers', 'left right'), ('sound', 'Pause without headphones', 'unplug bluetooth music video stop'),
    ('display', 'Brightness', 'light dark backlight'), ('display', 'Night light', 'blue warm colour evening eyes'),
    ('display', 'Size of the picture', 'resolution'), ('display', 'Pictures a second', 'refresh rate hz'),
    ('display', 'Second screen', 'monitor projector hdmi mirror extend'),
    ('display', 'Size of the text', 'letters font bigger scale zoom'), ('display', 'Text in the terminal', 'letters font size'),
    ('display', 'Size of the pointer', 'mouse cursor bigger'),
    ('display', 'Night light by the clock', 'evening hours automatic schedule'), ('display', 'Turn the picture', 'rotate portrait upside down'),
    ('display', 'Screen off by itself', 'time idle energy dpms'), ('display', 'Black and white of a television', 'hdmi range grey limited full'),
    ('windows', 'How a workspace begins', 'layout tile mono float'), ('windows', 'Share of the main window', 'master size'),
    ('windows', 'Gap between windows', 'space distance'), ('windows', 'Place of a new window', 'order last master'),
    ('windows', 'Active under the pointer', 'focus follows mouse click'),
    ('quick', 'Tiles', 'switches buttons hide order move super'), ('quick', 'Sliders of quick settings', 'volume brightness microphone hide'), ('quick', 'Line at the bottom of quick settings', 'screenshot appearance touchpad battery hide'),
    ('bar', 'What the bar shows', 'processor cpu memory ram battery uptime running time panels hide order'), ('bar', 'Place of the bar', 'top bottom above below edge'),
    ('bar', 'Size of the bar', 'height higher bigger smaller thick'), ('bar', 'Text and symbols of the bar', 'size icons letters font bigger smaller'),
    ('bar', 'Date and clock', 'seconds time format'), ('bar', 'Colours of the numbers', 'workspace tags color page'), ('bar', 'Neon light of the numbers', 'glow shine bright workspace tags'), ('bar', 'Colours of the logos', 'symbols buttons color power bell quick settings notifications'),
    ('bar', 'Neon light of the logos', 'glow shine bright symbols buttons'), ('bar', 'Logos in the bar', 'symbols buttons icon power bell quick settings notifications do not disturb dnd sign own picture'),
    ('notifications', 'Do not disturb', 'quiet dnd'), ('notifications', 'Place of notifications', 'corner position popup'),
    ('notifications', 'How long notifications stay', 'time seconds'), ('notifications', 'Quiet programs', 'mute block'),
    ('notifications', 'Quiet by the clock', 'do not disturb night hours schedule'),
    ('power', 'Power mode', 'performance turbo ultra saver emergency auto speed fan'), ('power', 'Battery care', 'charge limit 80'),
    ('power', 'Low battery warning', 'level percent alert'), ('power', 'Battery health', 'capacity cycles'),
    ('privacy', 'Camera on or off', 'webcam'), ('privacy', 'Microphone on or off', 'mute'),
    ('keyboard', 'Keyboard light', 'backlight'), ('keyboard', 'Key repeat', 'delay speed hold'),
    ('keyboard', 'Layout of the keys', 'language turkish english qwerty input'), ('keyboard', 'Caps Lock key', 'escape ctrl control remap'), ('keyboard', 'Layout of the login screen', 'greetd password'),
    ('keyboard', 'Mouse speed', 'pointer acceleration'), ('keyboard', 'Left-handed mouse', 'buttons'),
    ('keyboard', 'Num Lock from the start', 'number pad digits'), ('keyboard', 'Key for signs', 'compose accent special letters'),
    ('keyboard', 'Keys one after the other', 'sticky accessibility shift one hand'), ('keyboard', 'Pointer with the number pad', 'mouse keys accessibility'),
    ('keyboard', 'Scroll with the middle button', 'mouse trackball'), ('keyboard', 'Middle button', 'mouse left right both emulation'),
    ('touchpad', 'Touchpad speed', 'pointer scrolling'), ('touchpad', 'Tap to click', ''),
    ('touchpad', 'Rests while you type', 'palm disable'), ('touchpad', 'Right click', 'press two fingers corner'), ('touchpad', 'Scroll at the edge', 'one finger'), ('touchpad', 'Swipes', 'gestures fingers workspace'),
    ('appearance', 'Themes', 'colour scheme dark look'), ('wallpaper', 'Pictures, GIFs and videos', 'background desktop change choose file'),
    ('wallpaper', 'Videos that save energy', 'powersave pause gif battery windows stop'), ('wallpaper', 'Picture of the login screen', 'background blur dark greeter'),
    ('wallpaper', 'Picture of the lock screen', 'background blur dark'), ('wallpaper', 'Plain black', 'no wallpaper empty'), ('wallpaper', 'Delete a picture', 'remove copy list'),
   
    ('terminal', 'Prompt of the terminal', 'bash shell ps1 date time name host git branch'), ('terminal', 'Mark and lines of the prompt', 'arrow two lines folders path error red'),
    ('terminal', 'My own prompt', 'ps1 bash custom write paste'), ('terminal', 'Logo when a terminal opens', 'fastfetch greeting'),
    ('appearance', 'Terminal colours', ''), ('appearance', 'Corners and motion', 'round square animation shape'),
    ('programs', 'Browser', 'web links http'), ('programs', 'PDF, pictures, videos, music, text', 'open with viewer player editor'),
    ('programs', 'Start with the session', 'autostart login startup begin'), ('clock', 'Time zone', 'city country hour'),
    ('clock', 'Is the clock right', 'internet ntp chrony date'), ('clock', 'Language', 'locale turkish english translate'),
    ('clock', 'Dates, money, paper', 'format region locale'), ('printers', 'Add a printer', 'usb network cups driver'),
    ('printers', 'Test page', 'print queue jobs'), ('about', 'Name of this computer', 'hostname rename'),
    ('storage', 'Free space', 'disk ssd full'), ('storage', 'Trash', 'empty delete'), ('storage', 'Biggest folders', 'size'),
    ('about', 'System, kernel, processor, BIOS', 'version computer model devuan'), ('about', 'Temperature', 'heat hot'),
    ('about', 'Memory in use', 'ram'), ('about', 'Helpers of the desktop', 'services restart'),
    ('session', 'Lock by itself', 'idle time screen saver'), ('session', 'What the lock screen shows', 'plan month battery network'),
    ('session', 'When the lid closes', 'laptop cover'), ('session', 'Change your password', 'passwd account user'),
    ('session', 'Fingerprints', 'finger reader add forget'), ('session', 'Restart, shut down, log out', 'power off reboot'),
)
ONLY_WITH = {           # found only on a computer that has it
    'Battery care': lambda: charge_limit() is not None, 'Low battery warning': battery, 'Battery health': battery,
    'When the lid closes': has_lid, 'Night light by the clock': lambda: night_light() is not None, 'Night light': lambda: night_light() is not None, 'Language': lambda: len(languages()) > 1,
    'Dates, money, paper': lambda: len(languages()) > 1, 'Brightness': lambda: backlight()[1], 'Keyboard light': kbd_light, 'Temperature': computer.heat}
HISTORY = os.path.join(os.path.dirname(STATE), 'notification-center', 'history.json')      # notif-recorder writes it
OTHER_NAMES = {'input': 'sound'}        # pages that are one here and two in quick settings

CSS = b"""
.qs .st-frame { border: 1px solid #3a4045; }      /* a border of the window itself would lie under the list */
.qs .st-side { background-color: #0e1115; border-right: 1px solid #1a1e22; }
.qs .st-side list { background-color: transparent; }
.qs .st-side row { background-color: transparent; border-radius: 6px; padding: 5px 12px; margin: 1px 0; outline: none;
  box-shadow: none; border: none; color: #8a959d; }
.qs .st-side row label { color: #c0c6cb; }
.qs .st-side row:hover { background-color: #14181d; }
.qs .st-side row:selected { background-color: #1e2430; color: #6baaee; }
.qs .st-side row:selected label { color: #e2e4e8; }
.qs .st-side entry { background-color: #14181d; border: 1px solid #262c32; border-radius: 6px; padding: 4px 8px;
  min-height: 22px; }
.qs .st-side row label.st-where { color: #8a959d; font-size: small; }
.qs .st-side label.st-group { color: #8a959d; font-size: small; }
.qs .st-side separator { background-color: #262c32; min-height: 1px; }
button.st-paper { background-image: none; background-color: transparent; border: 2px solid transparent; border-radius: 6px; padding: 2px; }
button.st-paper:hover { border-color: #39424c; }
button.st-paper.on { border-color: #6baaee; }
.st-paper-ground, .st-paper-black { background-color: #000000; }
.st-paper-black { border: 1px solid #262c32; }
.st-paper-kind { background-color: rgba(0, 0, 0, 0.7); color: #dcdfe3; border-radius: 4px; padding: 1px 6px; font-size: 85%; }
button.qs-icon.st-paper-cross { background-color: rgba(0, 0, 0, 0.7); color: #dcdfe3; border-radius: 4px; padding: 3px; min-width: 0; min-height: 0; }
button.qs-icon.st-paper-cross:hover { background-color: #1e2430; }
button.st-pick { background-image: none; background-color: transparent; border: 1px solid transparent; border-radius: 6px;
  box-shadow: none; padding: 0; min-width: 0; min-height: 0; }
button.st-pick:hover { background-color: #14181d; }
button.st-pick.on { background-color: #1e2430; border-color: #6baaee; }
.qs entry.error { color: #e5646e; }
.qs label.st-title { font-size: 16pt; font-weight: bold; color: #dcdfe3; }
.qs label.st-part { font-weight: bold; color: #dcdfe3; }
.qs label.st-key { color: #8a959d; }
.qs label.st-value { color: #dcdfe3; }
.st-window progressbar trough, .st-window progressbar progress { min-height: 5px; border: none; border-radius: 2px; background-image: none;
  box-shadow: none; }
.st-window progressbar trough { background-color: #262c32; }
.st-window progressbar progress { background-color: #6baaee; }
.st-window progressbar.full progress { background-color: #e5646e; }
"""
VERTICAL = Gtk.Orientation.VERTICAL


class Clamp(Gtk.Bin):
    """Its content is not wider than WIDEST and stands in the middle."""
    __gtype_name__ = 'SettingsClamp'

    def do_get_request_mode(self):
        """GTK asks only once, for a page that is not seen yet before it is filled. Left to GTK the answer is then
        that the height never changes, and the end of a page with texts that wrap is cut off."""
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_get_preferred_height_for_width(self, width):
        """Text that wraps needs more lines in the width that it gets than in the one of the window."""
        child = self.get_child()
        if not child or not child.get_visible():
            return 0, 0
        return child.get_preferred_height_for_width(min(width, max(WIDEST, child.get_preferred_width()[0])))

    def do_size_allocate(self, room):
        self.set_allocation(room)
        child = self.get_child()
        if child and child.get_visible():
            inner = Gdk.Rectangle()
            inner.width = min(room.width, max(WIDEST, child.get_preferred_width()[0]))
            inner.x, inner.y, inner.height = room.x + (room.width - inner.width) // 2, room.y, room.height
            child.size_allocate(inner)


def programs_seen():
    """The programs in the list of notifications."""
    try:
        with open(HISTORY) as f:
            return {str(entry['app']) for entry in json.load(f) if entry.get('app')} - {'Settings'}
    except (OSError, ValueError, TypeError, AttributeError):
        return set()


class Settings(BarPage, ClockPage, DisplayPage, EffectsPage, KeyboardPage, LockPage, MixerPage, PairedPage, PrintersPage, ProgramsPage, QuickPage, SavedPage, StoragePage,
               TerminalPage, WallpaperPage, WindowsPage, Pages, Gtk.Window):
    letter_watch = None                  # what tells of other letters
    BIG = True
    STYLE = CSS                     # for the Appearance page, which gives the window other colours

    def __init__(self):
        """Makes the window; the waiting process does it before it is asked for (ready.py). start() fills it."""
        super().__init__(title='Settings')
        self.set_wmclass('settings', 'Settings')
        styled(self, 'qs', 'st-window', 'still')      # still: no colour fades until it is seen
        self.set_icon_name('applications-system-symbolic')
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.narrow = self.small_sig = self.kbd_wish = None
        self.going = False
        self.aside = {}                 # pages that are not in the stack, see put_aside()
        self.begin()
        self.make_battery()
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.stack.set_homogeneous(False)       # else GTK measures all pages before the first picture

        wide = styled(Gtk.Box(), 'st-frame')
        wide.pack_start(self.side(), False, False, 0)
        over = Gtk.Overlay()
        over.add(self.stack)
        close = margins(icon_button('window-close-symbolic', tip='Close (Esc)'), 18, 18, 0, 0)
        close.set_halign(Gtk.Align.END)
        close.set_valign(Gtk.Align.START)
        close.set_can_focus(False)
        close.connect('clicked', lambda *_: self.close())
        over.add_overlay(close)
        wide.pack_start(over, True, True, 0)
        self.add(wide)
        self.make_pages()
        wide.show_all()         # now: later it would bring back what a page has hidden
        self.connect('key-press-event', self.on_key)

    def make_ready(self):
        """Do what takes long, for a window that is asked for later: styles, sizes, letters, icons."""
        self.update_all()
        self.go('main')
        self.picture(*self.size())
        self.get_child().unmap()    # what is mapped would move when it is changed
        self.put_aside()

    def put_aside(self):
        """Take the pages that are not seen out of the stack until the window is there. GTK works out the style
        of all that is in a window before it shows it, also of what is hidden: 15 ms for these pages."""
        for page in self.stack.get_children():
            if page is not self.stack.get_visible_child():
                self.aside[self.stack.child_get_property(page, 'name')] = page
                self.stack.remove(page)

    def bring_back(self, *names):
        for name in names:
            if name in self.aside:
                self.stack.add_named(self.aside.pop(name), name)

    def update_all(self):
        for page in self.aside.values():
            page.show_all()             # as Pages does it with the stack
        super().update_all()

    def picture(self, width, height):
        """What the window will show, drawn beside the screen."""
        self.realize()
        wide = self.get_child()
        wide.map()                  # GTK draws only what is mapped; the X window itself is not
        room = Gdk.Rectangle()
        room.width, room.height = width, height
        wide.get_preferred_width(), wide.get_preferred_height_for_width(width)
        wide.size_allocate(room)
        picture = self.get_window().create_similar_surface(cairo.Content.COLOR, width, height)
        to = cairo.Context(picture)
        Gtk.render_background(self.get_style_context(), to, 0, 0, width, height)
        wide.draw(to)
        return picture

    def is_right(self):
        """Has it been made for the devices that are here now?"""
        with Touchpads() as pads:
            return bool(pads.ids) == ('touchpad' in self.rows) and prompt.is_read() == ('terminal' in self.rows) \
                and printers.here() == ('printers' in self.rows)

    def start(self, page):
        """It was asked for: show what is true now."""
        size = self.size()
        self.set_default_size(*size)
        self.seen = self.connect('map-event', self.on_seen)
        self.connect('size-allocate', self.on_size)
        letters = Gtk.Settings.get_default()
        self.letter_watch = letters, letters.connect('notify::gtk-xft-dpi', self.on_letters)
        self.run()
        GLib.idle_add(self.audio.listen, priority=GLib.PRIORITY_LOW)     # after the first picture
        self.go(page)
        self.put_aside()
        # The X server shows this as soon as the window appears; GTK would first lay everything out again.
        picture = self.picture(*size)
        self.get_window().set_background_pattern(cairo.SurfacePattern(picture))
        self.show()

    def on_letters(self, *_):
        """Other letters while it is open: the size that goes with them, around the same middle."""
        window, (width, height) = self.get_window(), self.size()
        if window is not None and self.get_mapped():
            _, x, y = window.get_origin()
            area = self.monitor_area()
            left, top = x + (window.get_width() - width) // 2, y + (window.get_height() - height) // 2
            self.move(max(area.x, min(left, area.x + area.width - width)), max(area.y, min(top, area.y + area.height - height)))
            self.resize(width, height)

    def on_screen(self):
        """Is it on the workspace that is seen? dwm keeps the windows of the others to the left of the screen."""
        window = self.get_window()
        return window is not None and window.get_origin()[1] + window.get_width() > 0

    def on_seen(self, *_):
        self.disconnect(self.seen)
        GLib.idle_add(self.stands, priority=GLib.PRIORITY_LOW)
        return False

    def stands(self):
        """The first picture is on the screen."""
        if not self.get_window():   # closed already
            return False
        Cutter(self.get_window()).no_background()
        self.bring_back(*list(self.aside))
        self.get_style_context().remove_class('still')
        ready.settled()
        return False

    def size(self):
        """More than SIZE when bigger letters were chosen."""
        area = self.monitor_area()
        return tuple(min(round(side * bigger()), room - 80) for side, room in zip(SIZE, (area.width, area.height)))

    def monitor_area(self):
        display = Gdk.Display.get_default()
        _, x, y = display.get_default_seat().get_pointer().get_position()
        return display.get_monitor_at_point(x, y).get_geometry()

    # ---------------------------------------------------------------- the frame
    def side(self):
        with Touchpads() as pads:
            has_pad = bool(pads.ids)
        box = self.side_box = styled(Gtk.Box(orientation=VERTICAL), 'st-side')
        self.name = margins(text_label('Settings', cls='st-title'), 18, 16, 16, 24)
        box.pack_start(self.name, False, False, 0)
        self.find = margins(Gtk.SearchEntry(), 0, 12, 10, 12)
        self.find.set_placeholder_text('Search')
        self.find.set_width_chars(8)
        self.find.connect('search-changed', lambda *_: self.show_found())
        self.find.connect('activate', lambda *_: self.open_found(self.found.get_row_at_index(0)))
        self.find.connect('stop-search', lambda *_: self.find.set_text(''))
        box.pack_start(self.find, False, False, 0)
        self.list = margins(Gtk.ListBox(), 0, 12, 12, 12)
        self.list.set_selection_mode(Gtk.SelectionMode.BROWSE)
        self.rows, self.row_names, self.group_names = {}, [], []
        self.list.set_header_func(self.group_header)
        for group, (name, title, icon) in ((group, page) for group, pages in GROUPS for page in pages):
            if name == 'touchpad' and not has_pad or name == 'terminal' and not prompt.is_read() or name == 'printers' and not printers.here() \
                    or name == 'wallpaper' and not page_wallpaper.here():
                continue
            if name == 'power' and not battery():
                title, icon = 'Power', 'power-profile-balanced-symbolic'
            row = Gtk.ListBoxRow()
            line = Gtk.Box(spacing=14)
            img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON)
            img.set_pixel_size(18)
            label = text_label(title)
            label.set_ellipsize(Pango.EllipsizeMode.NONE)
            line.pack_start(img, False, False, 0)
            line.pack_start(label, True, True, 0)
            row.add(line)
            row.page, row.about, row.group = name, title, group
            self.rows[name] = row
            self.row_names.append(label)
            self.list.add(row)
        self.list.connect('row-selected', lambda _l, row: row and not self.going and self.go(row.page))
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.found = margins(Gtk.ListBox(), 0, 12, 12, 12)
        self.found.connect('row-activated', lambda _l, row: self.open_found(row))
        both = Gtk.Box(orientation=VERTICAL)
        both.pack_start(self.list, False, False, 0)
        both.pack_start(self.found, False, False, 0)
        self.found.set_no_show_all(True)
        scroll.add(both)
        box.pack_start(scroll, True, True, 0)
        return box

    def group_header(self, row, before):
        """The title above the first page of a group; a line instead where the list shows only its icons."""
        if not before or before.group == row.group or row.get_header():
            return
        label, line = margins(text_label(row.group, cls='st-group'), 11, 12, 3, 12), margins(Gtk.Separator(), 6, 10, 6, 10)
        box = Gtk.Box(orientation=VERTICAL)
        for part in (label, line):
            part.set_no_show_all(True)
            box.pack_start(part, False, False, 0)
        label.set_visible(not self.narrow)
        line.set_visible(bool(self.narrow))
        self.group_names.append((label, line))
        box.show()
        row.set_header(box)

    # ---------------------------------------------------------------- search
    def show_found(self):
        words = self.find.get_text().lower().split()
        self.clear(self.found)
        titles = {name: row.about for name, row in self.rows.items()}
        things = [(name, title, '') for name, title in titles.items()] + [f for f in FIND if f[0] in titles]
        hits = [(name, title) for name, title, more in things
                if words and all(w in ('%s %s %s' % (title, more, titles[name])).lower() for w in words)
                and (title not in ONLY_WITH or ONLY_WITH[title]())]        # last: it may ask the hardware
        for name, title in hits[:14]:
            row = Gtk.ListBoxRow()
            row.page = name
            texts = Gtk.Box(orientation=VERTICAL, spacing=1)
            for text, cls in ((title, None), (titles[name], 'st-where')) if title != titles[name] else ((title, None),):
                label = text_label(esc(text), cls=cls)
                label.set_max_width_chars(20)
                texts.pack_start(label, False, False, 0)
            row.add(texts)
            row.set_tooltip_text(title)
            row.show_all()
            self.found.add(row)
        if words and not hits:
            row = Gtk.ListBoxRow(selectable=False, activatable=False)
            row.add(text_label('Nothing found'))
            row.show_all()
            self.found.add(row)
        self.side_box.set_size_request(self.side_box.get_allocated_width() if words else -1, -1)     # the results are shorter
        self.list.set_visible(not words)
        self.found.set_visible(bool(words))

    def open_found(self, row):
        page = getattr(row, 'page', None)
        if page:
            self.find.set_text('')
            self.show_found()
            self.go(page)
            self.rows[page].grab_focus()

    def on_size(self, _w, room):
        narrow = room.width < NARROW
        if narrow != self.narrow:
            self.narrow = narrow
            GLib.idle_add(self.show_names, not narrow)

    def show_names(self, wanted):
        self.name.set_visible(wanted)
        self.find.set_visible(wanted)
        if not wanted:
            self.find.set_text('')
        self.list.set_margin_top(0 if wanted else 14)
        for label, row in zip(self.row_names, self.rows.values()):
            label.set_visible(wanted)
            row.set_tooltip_text(None if wanted else row.about)
        for label, line in self.group_names:
            label.set_visible(wanted)
            line.set_visible(not wanted)
        return False

    def frame(self, name, title, *parts, on_switch=None, more=None):
        """A page: its title, a switch for all of it, and the parts below each other. Returns the switch."""
        head = Gtk.Box(spacing=14)
        head.pack_start(text_label(title, cls='st-title'), True, True, 0)
        top = margins(Gtk.Box(orientation=VERTICAL, spacing=6), 18, 56, 12, 28)
        top.pack_start(head, False, False, 0)
        if name in ABOUT:
            top.pack_start(self.page_text(ABOUT[name]), False, False, 0)
        switch = None
        if on_switch:
            switch = Gtk.Switch()
            switch.set_valign(Gtk.Align.CENTER)
            switch.set_can_focus(False)
            switch.connect('notify::active', lambda s, _p: None if self.updating else on_switch(s.get_active()))
            head.pack_end(switch, False, False, 0)
        body = margins(Gtk.Box(orientation=VERTICAL, spacing=10), 4, 28, 24, 28)
        for part in parts:
            body.pack_start(part, False, False, 0)
        if more:
            label, command = more
            link = margins(styled(Gtk.Button(label=label), 'qs-link'), 6, 0, 0, 8)
            link.set_halign(Gtk.Align.START)
            link.connect('clicked', lambda *_: spawn(command))
            body.pack_start(link, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.clamp(body))
        page = Gtk.Box(orientation=VERTICAL)
        page.pack_start(self.clamp(top), False, False, 0)
        page.pack_start(scroll, True, True, 0)
        self.stack.add_named(page, name)
        return switch

    @staticmethod
    def page_text(text):
        """What a page is for, below its title."""
        label = text_label("<span foreground='#8a959d'>%s</span>" % esc(text))
        label.set_ellipsize(Pango.EllipsizeMode.NONE)
        label.set_line_wrap(True)
        return label

    @staticmethod
    def clamp(content):
        inner = Clamp()
        inner.add(content)
        return inner

    @staticmethod
    def rows_box():
        return Gtk.Box(orientation=VERTICAL, spacing=2)

    def make_pages(self):
        boxes = [self.rows_box() for _ in range(32)]
        (self.main_box, self.wifi_box, self.bt_box, self.sound_box, self.input_box, self.display_box, self.notify_box,
         self.power_box, self.privacy_box, self.touchpad_box, self.about_box, self.session_box, self.keyboard_box,
         self.programs_box, self.storage_box, self.streams_box, self.effects_box, self.warn_box, self.lock_box,
         self.helper_box, self.bar_box, self.finger_box, self.pause_box, self.terminal_box,
         self.output_box, self.windows_box, self.clock_box, self.printers_box, self.name_box, self.paper_box,
         self.care_box, self.quick_box) = boxes
        light, volume, mic = self.make_sliders(arrows=False)
        for row in (light, volume, mic):
            margins(row, 4, 12, 4, 8)
        self.frame('main', 'Overview', self.make_tiles(), self.part('This computer'), self.main_box)
        self.wifi_switch = self.frame('wifi', 'Wi-Fi, cable', self.wifi_box, on_switch=self.net.set_wifi,
                                      more=('More network settings', ['nm-connection-editor']))
        self.bt_switch = self.frame('bluetooth', 'Bluetooth', self.bt_box, on_switch=self.bt.set_power)
        self.frame('sound', 'Sound', self.part('Output'), volume, self.sound_box, self.output_box, self.pause_box, self.part('Input'), mic, self.input_box,
                   self.part('Programs'), self.streams_box, self.part('Effects'), self.effects_box,
                   more=('More volume settings', ['pavucontrol']))
        self.light_title = self.part('Brightness')
        self.frame('display', 'Display', self.light_title, light, self.display_box)
        self.frame('bar', 'Bar', self.bar_box)
        self.frame('quick', 'Quick settings', self.quick_box)
        self.frame('wallpaper', 'Wallpaper', self.paper_box)
        self.frame('windows', 'Windows', self.windows_box)
        self.frame('terminal', 'Terminal', self.terminal_box)
        self.frame('notifications', 'Notifications', self.notify_box)
        self.frame('power', 'Power and battery' if battery() else 'Power', margins(self.power_bat, 2, 12, 4, 12), self.power_box, self.care_box, self.warn_box)
        self.frame('privacy', 'Camera, microphone', self.privacy_box)
        self.frame('touchpad', 'Touchpad', self.touchpad_box)
        self.frame('keyboard', 'Keyboard and mouse', self.keyboard_box)
        self.frame('programs', 'Programs', self.programs_box)
        self.frame('clock', 'Time and language', self.clock_box)
        self.frame('printers', 'Printers', self.printers_box)
        self.frame('storage', 'Storage', self.storage_box)
        self.frame('about', 'About', self.name_box, self.about_box, self.helper_box)
        self.frame('session', 'Lock, shut down', self.session_box, self.lock_box, self.finger_box)

    # ---------------------------------------------------------------- what Pages asks for
    def fit(self):
        pass                        # the page scrolls

    def step_aside(self):
        pass

    def shows(self, name):
        return super().shows(OTHER_NAMES.get(name, name))

    def go(self, name):
        name = OTHER_NAMES.get(name, name)
        if name not in self.rows:
            name = 'main'
        self.opened = self.sure = self.form = self.shown = self.renaming = self.nearby = None
        self.leave_fingers()
        self.bring_back(name)
        self.going = True
        self.list.select_row(self.rows[name])
        self.going = False
        self.open_page(name)
        if name == 'sound':
            self.streams_seen = None
        for make in {'main': (self.rebuild_main,), 'about': (self.rebuild_name, self.rebuild_about, self.rebuild_helpers), 'power': (self.rebuild_warn,),
                     'sound': (self.rebuild_input, self.rebuild_streams, self.rebuild_pause, self.rebuild_effects), 'session': (self.rebuild_lock, self.look_for_fingers),
                     'bar': (self.rebuild_bar,), 'terminal': (self.rebuild_terminal,), 'windows': (self.rebuild_windows,), 'wallpaper': (self.open_wallpaper,),
                     'clock': (self.rebuild_clock,), 'printers': (self.rebuild_printers,),
                     'programs': (self.rebuild_programs,), 'storage': (self.rebuild_storage,)}.get(name, ()):
            make()
        self.small_sig = None
        self.show_small()
        focus = self.get_focus()
        if focus is None or focus.is_ancestor(self.list):
            self.rows[name].grab_focus()

    def on_key(self, _w, e):
        if e.keyval == Gdk.KEY_f and e.state & Gdk.ModifierType.CONTROL_MASK and self.find.get_visible():
            self.find.grab_focus()
            return True
        if e.keyval == Gdk.KEY_Escape and self.find.get_text():
            self.find.set_text('')
            return True
        if e.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def tick(self):
        super().tick()
        if self.shows('main'):
            self.rebuild_main()
        elif self.shows('about'):
            self.show_use()
        return True

    # ---------------------------------------------------------------- pages that follow what the tiles show
    def update_tiles(self, afresh=False):
        super().update_tiles(afresh)
        self.show_small()

    def update_camera(self):
        super().update_camera()
        self.show_small()

    def update_kbd(self, level=None):
        super().update_kbd(level)
        self.kbd_wish = level       # the driver needs a moment for it
        self.show_small()

    def show_light(self):
        super().show_light()
        show_if(self.light_title, self.light_row[2].get_visible())

    def update_night(self, on=None):
        super().update_night(on)
        self.show_small()

    def show_small(self):
        """Build the visible one of these pages again if something on it has changed."""
        if not getattr(self, 'rows', None) or not hasattr(self, 't_dnd'):
            return                  # the window is still being made
        make = next((make for name, make in (('display', self.rebuild_display), ('notifications', self.rebuild_notify), ('quick', self.rebuild_quick),
                                             ('privacy', self.rebuild_privacy),
                                             ('keyboard', self.rebuild_keyboard)) if self.shows(name)), None)
        if make is None:
            return
        sig = (make.__name__, self.night, kbd_light(), self.kbd_wish, self.dnd >= DND_LEVEL, camera_state(), self.cam_busy, self.cam_error,
               self.audio.has_mic, self.audio.mic_muted, [tile.here for tile in self.tiles])
        if sig != self.small_sig:
            first, self.small_sig = self.small_sig is None, sig
            if first:
                make()
            else:
                self.after_click(make)

    def rebuild_notify(self):
        box, now = self.notify_box, desktop.load()
        self.clear(box)
        self.setting_switch(box, 'notifications-disabled-symbolic', 'Do not disturb',
                            'No pop-ups and no sound for them; only alerts get through, such as a low battery. What you missed waits in the list. '
                            'Alt+N does the same', self.dnd >= DND_LEVEL,
                            lambda _on: self.toggle_dnd())
        self.setting_hours(box, 'quiet_hours', 'Quiet by itself', 'Do not disturb comes on and goes off at the hours you choose, for example at night. '
                           'In between you can still switch it yourself', [22, 7], self.rebuild_notify)
        self.row(box, 'view-list-symbolic', 'Show the list', 'Opens all messages that came in, also those that made no pop-up (Super+N)', False,
                 lambda: spawn([os.path.join(HERE, 'notif-center')]))
        box.pack_start(self.part('Pop-ups'), False, False, 0)
        change = lambda **what: (desktop.save(**what), self.show_popup())
        self.setting_choice(box, 'popup place', 'view-grid-symbolic', 'Place', list(popups.PLACES.items()), now['popup_place'],
                            lambda v: change(popup_place=v), self.rebuild_notify,
                            about='The corner or the edge of the screen where they appear. A sample shows you the new place at once')
        self.setting_chips(box, 'preferences-system-time-symbolic', 'They stay for', 'Then they go by themselves and can be read in the list. Alerts stay until you click them',
                           [(4, '4 s'), (8, '8 s'), (15, '15 s'), (30, '30 s')], now['popup_time'],
                           lambda v: (change(popup_time=v), self.rebuild_notify()))
        names = sorted({*programs_seen(), *now['popup_quiet']}, key=str.lower)
        box.pack_start(self.part('Programs'), False, False, 0)
        self.part_note(box, 'Switched off, a program only reaches the list, without a pop-up. Its alerts still appear.' if names else
                  'Every program that sends a notification appears here, and you can make it quiet.')
        for name in names:
            self.setting_switch(box, 'preferences-desktop-apps-symbolic', name, None, name not in now['popup_quiet'],
                                lambda on, n=name: self.set_quiet(n, not on))
        box.show_all()

    @staticmethod
    def show_popup():
        spawn(['notify-send', '-a', 'Settings', '-h', 'string:x-dunst-stack-tag:settings', 'Notifications appear here', 'And stay this long'])

    @staticmethod
    def set_quiet(name, quiet):
        names = [n for n in desktop.load()['popup_quiet'] if n != name]
        desktop.save(popup_quiet=names + [name] if quiet else names)

    def rebuild_privacy(self):
        box = self.privacy_box
        self.clear(box)
        state = camera_state()
        if state == 'none':
            self.note(box, 'No camera.')
        else:
            about = 'Switching...' if self.cam_busy else self.cam_error or (
                'Programs can use it. Switch it off when nobody should see you, whatever a program does' if state == 'on' else
                'Off for every program, and its light cannot come on. In a video call you have no picture until you switch it on')
            self.setting_switch(box, 'camera-web-symbolic', 'Camera', about, (self.cam_busy or state) == 'on',
                                lambda _on: self.toggle_camera())
        if self.audio.has_mic:
            self.setting_switch(box, 'audio-input-microphone-symbolic', 'Microphone',
                                'Programs hear only silence. In a call nobody hears you until you switch it on' if self.audio.mic_muted else
                                'Programs can hear you. Switch it off and they record only silence',
                                not self.audio.mic_muted, lambda _on: self.toggle_mic())
        else:
            self.note(box, 'No microphone.')
        if GLib.find_program_in_path('camera'):
            self.row(box, 'camera-photo-symbolic', 'Open the camera program', 'Takes photos and videos, reads QR codes and scans documents', False,
                     self.open_camera)
        box.show_all()

    # ---------------------------------------------------------------- overview and about
    def rebuild_main(self):
        used, both = computer.memory()
        facts, now = [], battery()
        if now:
            facts.append((now[1], 'Battery', '%d %%, %s' % (now[0], now[2]) if now[2] else '%d %%' % now[0], lambda: self.go('power')))
        checks = computer.checks()
        if checks:
            facts.append(('object-select-symbolic' if checks[0] else 'dialog-warning-symbolic', 'System check', checks[1],
                          lambda: spawn([os.path.join(HERE, 'bar-panel'), 'check'])))
        disks = computer.storage()
        if disks:
            facts.append(('drive-harddisk-symbolic', 'Storage', '%s free of %s' % (
                computer.size(disks[0][2] - disks[0][1]), computer.size(disks[0][2])), lambda: self.go('storage')))
        if both:
            facts.append(('media-flash-symbolic', 'Memory', '%s in use of %s' % (
                computer.size(used), computer.size(both)), lambda: self.go('about')))
        seen = [fact[:3] for fact in facts]
        if seen == getattr(self, 'main_seen', None):
            return
        self.main_seen = seen
        self.clear(self.main_box)
        for icon, name, text, act in facts:
            self.row(self.main_box, icon, name, text, False, act)
        self.main_box.show_all()

    def rebuild_about(self):
        box = self.about_box
        self.clear(box)
        for name, value in (('Computer', computer.model()), ('System', computer.system()), ('Kernel', os.uname().release),
                            ('Processor', computer.processor()), ('BIOS', computer.bios()),
                            ('Packages', '%d' % computer.packages())):
            if value:
                self.fact(box, name, value)
        self.time = self.fact(box, 'Running for', '')
        self.uses = []
        box.pack_start(self.part('In use'), False, False, 0)
        for name, used, both in [('Memory', *computer.memory())] + computer.storage():
            self.uses.append(self.use_line(box, name, used, both))
        heat = computer.heat()
        if heat:
            box.pack_start(self.part('Temperature'), False, False, 0)
        self.heat = {name: self.fact(box, name, '') for name, _ in heat}
        checks = computer.checks()
        if checks:
            box.pack_start(self.part('System check'), False, False, 0)
            self.row(box, 'object-select-symbolic' if checks[0] else 'dialog-warning-symbolic', checks[1], None, False,
                     lambda: spawn([os.path.join(HERE, 'bar-panel'), 'check']),
                     about='It looks at everything that was repaired or added on this computer, and tells you when something is no longer as it '
                           'should be, for example after an update. A click shows the list')
        self.show_use(heat)
        box.show_all()

    def show_use(self, heat=None):
        self.time.set_text(computer.running())
        for (label, bar), (used, both) in zip(self.uses, [computer.memory()] + [disk[1:] for disk in computer.storage()]):
            share = used / both if both else 0
            label.set_text('%s of %s' % (computer.size(used), computer.size(both)))
            bar.set_fraction(share)
            set_class(bar, 'full', share > 0.9)
        self.looks = 0 if heat is not None else self.looks + 1
        for name, degrees in computer.heat(slow=self.looks % 5 == 0) if heat is None else heat:
            if name in self.heat:
                self.heat[name].set_text('%.0f °C' % degrees)

    # ---------------------------------------------------------------- small parts of other pages
    def rebuild_helpers(self):
        """The programs that dwm-services keeps running."""
        box = self.helper_box
        self.clear(box)
        try:
            listing = subprocess.run(['dwm-services'], capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.TimeoutExpired):
            return
        found = re.findall(r'(?m)^(\S+)\s+(not needed|\S+)', listing)
        # Not installed, or with nothing to do on this computer, such as battery-alerts without a battery.
        found = [(name, state) for name, state in found if state not in ('missing', 'not needed', 'finished')]
        if not found:
            return
        box.pack_start(self.part('Helpers of the desktop'), False, False, 0)
        down, is_open = [name for name, state in found if state != 'running'], self.opened == 'helpers'

        def click():
            self.opened = None if is_open else 'helpers'
            self.rebuild_helpers()
        self.row(box, 'dialog-warning-symbolic' if down else 'object-select-symbolic',
                 '%d of %d run' % (len(found) - len(down), len(found)),
                 None, False, click, mark='pan-up-symbolic' if is_open else 'pan-down-symbolic',
                 about='Not running: ' + ', '.join(down) if down else
                       'Small programs that the desktop needs all the time, for example for the wallpaper, the buttons in the bar and the sounds. '
                       'One that ends is started again by itself. A click shows them')
        for name, state in found if is_open else ():
            self.setting_chips(box, 'system-run-symbolic', name, state, [(name, 'Start again')], None, self.restart_helper)
        box.show_all()

    def restart_helper(self, name):
        run_async(['dwm-services', 'restart', name], lambda error: self.shows('about') and self.rebuild_helpers())

    def rebuild_power(self):
        super().rebuild_power()
        self.clear(self.care_box)
        if battery() is not None:
            self.care_box.pack_start(self.part('Battery'), False, False, 0)
            self.care_row(self.care_box)
            self.care_box.show_all()

    def rebuild_warn(self):
        box, (low, high) = self.warn_box, desktop.LIMITS['battery_low']
        self.clear(box)
        if battery() is None:
            return
        self.setting_slider(box, 'battery-caution-symbolic', 'Low battery', (low, high), desktop.load()['battery_low'], '%d %%',
                            lambda v: self.later('low', lambda: desktop.save(battery_low=round(v))),
                            about='At this charge a message tells you to connect the charger. A second one comes at 10 % and stays until you do')
        box.show_all()

    @staticmethod
    def after_click(make):
        """Not from inside the switch that was just moved: it goes away with the page."""
        GLib.idle_add(lambda: (make(), False)[1])

    def on_destroy(self, *_):
        if self.letter_watch:
            self.letter_watch[0].disconnect(self.letter_watch[1])
        super().on_destroy()
        self.leave_fingers()
        self.leave_papers()
        self.stop_counting()
        if self.trial:              # the window went away before the new picture was kept
            subprocess.run(['xrandr', *self.trial[0]], timeout=10)


class App(Gio.Application):
    """One window for all starts of the command. A later start shows its page there; without a page ('')
    the window stays as it is, and 'toggle' (Super+I) closes it if it is on the screen. Gtk.Application would first look for the session managers of GNOME and Xfce,
    the portal and gvfs, which takes 50 ms."""

    def __init__(self, page):
        super().__init__(application_id=APP)
        self.page, self.window, self.again = page, None, None
        action = Gio.SimpleAction.new('page', GLib.VariantType('s'))
        action.connect('activate', lambda _a, value: self.open(value.unpack()))
        self.add_action(action)

    def do_activate(self):
        self.open(self.page)

    def open(self, page):
        w = self.window
        if page == 'toggle':
            if w is not None and w.on_screen():
                w.close()
                return
            page = ''
        if w is not None and not w.is_active():     # on another workspace or below something: dwm would only mark it
            self.again = page or w.stack.get_visible_child_name() or 'main'
            w.destroy()             # the last window: run() goes on
            return
        if w is None:
            early(XRANDR)           # answers while the window is made
            ui.prepare(ui.CSS, CSS)
            ready.taken()
            w = ui.SPARE.pop(Settings, None)
            if w is None or not w.is_right():
                w = Settings()
            self.window = w
            w.start(page or 'main')
            self.hold()             # until the window is closed
            w.connect('destroy', lambda _w: self.release())
        elif page:
            w.go(page)


def run(page):
    """Opens the window and returns when it is closed; False if one is open already, which then shows the page."""
    app = App(page)
    app.register(None)
    if app.get_is_remote():
        app.activate_action('page', GLib.Variant('s', page))
        app.get_dbus_connection().flush_sync(None)
        return False
    for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, number,
                             lambda: ((app.window.close() if app.window else app.quit()), True)[1])
    status = app.run([])
    if app.again:
        for thread in threading.enumerate():        # a picture or a video is still being copied
            if thread is not threading.main_thread() and not thread.daemon:
                thread.join()
        # start again, then the window is on top, on the workspace that is seen
        os.execv(sys.executable, [sys.executable, sys.argv[0], app.again])
    return status


def main(args):
    return run(args[0] if args else '')
