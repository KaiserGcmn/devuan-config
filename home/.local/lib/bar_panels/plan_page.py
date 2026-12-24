"""What stands under the month in bar-panel's calendar: the plans of the chosen day and the form
that makes or changes one. The plans themselves are in plans.py."""
import datetime
import os
import time

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gtk, Pango  # noqa: E402

from . import ui  # noqa: E402
from .common import esc  # noqa: E402
from .plans import MORNING, PLANS, Plan, Unreadable, plans_of, read_plans, typed_plan, write_plans  # noqa: E402

ROWS_HEIGHT = 154       # of the list, then it scrolls; half a row shows that there is more
REPEAT = (('once', 'Once'), ('daily', 'Daily'), ('weekly', 'Weekly'), ('monthly', 'Monthly'), ('yearly', 'Yearly'))
REMIND = {True: ((None, 'No'), (0, 'On time'), (10, '10 min'), (60, '1 hour'), (1440, '1 day')),    # with a time
          False: ((None, 'No'), (0, 'On the day'), (1440, 'Day before'))}                           # all day
CSS = b"""
.qs box.bp-plans { border-top: 1px solid #1a1e22; }
.qs label.bp-day-name { color: #dcdfe3; font-weight: bold; }
button.bp-plan { background-image: none; background-color: transparent; border: none; border-radius: 6px;
  box-shadow: none; text-shadow: none; padding: 5px 8px; min-height: 0; min-width: 0; color: #8a959d;
  -gtk-icon-shadow: none; transition: background-color 140ms ease-out; }
button.bp-plan:hover { background-color: #14181d; }
.qs button.bp-plan label.bp-title { color: #dcdfe3; }
.qs button.bp-plan label.bp-time { color: #a9bbc5; font-size: 9pt; }
.qs button.bp-plan.over label { color: #5e6a73; }
.qs button.bp-plan.over { color: #434b52; }
button.qs-btn.bp-days { padding: 5px 6px; }
"""


def ordinal(n):
    return '%d%s' % (n, 'th' if 10 < n < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th'))


def plan_text(plan, day):
    """When it is, in words: 'Every Wednesday at 14:00'"""
    text = {'once': '%A %-d %B', 'daily': 'Every day', 'weekly': 'Every %A',
            'monthly': 'The %s of every month' % ordinal(plan.day.day), 'yearly': 'Every year on %-d %B'}[plan.repeat]
    first = plan.day if plan.repeat != 'once' else day
    return first.strftime(text) + (plan.time.strftime(' at %H:%M') if plan.time else ', all day')


def remind_text(plan, day, now):
    if plan.remind is None:
        return 'No reminder'
    if plan.repeat != 'once':       # the same on every day
        when = datetime.datetime.combine(day, plan.time or MORNING) - datetime.timedelta(minutes=plan.remind)
        return 'Reminder at %s%s' % (when.strftime('%H:%M'), '' if when.date() == day else ' the day before')
    if plan.reminder(day) <= now:
        return 'Too late for a reminder'
    when = datetime.datetime.fromtimestamp(plan.reminder(day))
    return 'Reminder ' + when.strftime('at %H:%M' if when.date() == day else 'on %a %-d %b at %H:%M')


class Plans(Gtk.Box):
    """changed() is called when the days with plans or the chosen day may look different."""

    def __init__(self, win, changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        ui.styled(self, 'bp-plans')
        self.win, self.changed = win, changed
        self.day = datetime.date.today()
        self.edited = self.opened = None        # the plan in the form and the day it was opened on
        self.repeat, self.remind = 'once', {}
        self.load()

        head = ui.margins(Gtk.Box(spacing=8), 10, 18, 2, 18)
        head.set_size_request(-1, 26)       # the same without the button
        self.name = ui.text_label('', 0.0, 'bp-day-name')
        head.pack_start(self.name, True, True, 0)
        self.add_button = ui.icon_button('list-add-symbolic', tip='Add a plan (or start typing)')
        self.add_button.image.set_pixel_size(18)
        self.add_button.set_can_focus(False)
        self.add_button.connect('clicked', lambda *_: self.open_form())
        head.pack_end(self.add_button, False, False, 0)
        self.pack_start(head, False, False, 0)
        self.stack = Gtk.Stack()
        win.pages(self.stack, Gtk.StackTransitionType.CROSSFADE)
        self.stack.add_named(self.make_list(), 'list')
        self.stack.add_named(self.make_form(), 'form')
        self.pack_start(self.stack, False, False, 0)
        self.stack.show_all()
        self.show_day(self.day)

    def load(self):
        self.stamp = self.age()
        try:
            self.plans, self.damaged = read_plans(), None
        except Unreadable as e:
            self.plans, self.damaged = [], str(e)

    @staticmethod
    def age():
        try:
            return os.stat(PLANS).st_mtime_ns
        except FileNotFoundError:
            return None

    def changed_since(self):
        return self.age() != self.stamp

    # -------- layout
    def make_list(self):
        self.rows = ui.margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), 0, 10, 0, 10)
        scroll = Gtk.ScrolledWindow(overlay_scrolling=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(ROWS_HEIGHT)
        scroll.add(self.rows)
        return ui.margins(scroll, 0, 0, 12, 0)

    def make_form(self):
        form = ui.margins(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6), 4, 18, 14, 18)
        self.entry = Gtk.Entry(max_length=120, placeholder_text='14:00 Maths, or without a time')
        self.entry.connect('changed', lambda *_: self.check_form())
        self.entry.connect('activate', lambda *_: self.save())
        form.pack_start(self.entry, False, False, 0)
        self.hint = ui.text_label('', 0.0, 'bp-dim')
        self.hint.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.hint.set_line_wrap(True)
        self.hint.set_lines(2)
        form.pack_start(self.hint, False, False, 0)
        self.chips = []         # (button, is it chosen?)
        form.pack_start(ui.margins(ui.text_label('Repeat', 0.0, 'bp-dim'), 4, 0, 0, 0), False, False, 0)
        form.pack_start(self.make_chips(REPEAT, lambda: self.repeat, self.choose_repeat), False, False, 0)
        form.pack_start(ui.margins(ui.text_label('Reminder', 0.0, 'bp-dim'), 4, 0, 0, 0), False, False, 0)
        self.reminds = Gtk.Stack()
        for timed, choices in REMIND.items():
            row = self.make_chips(choices, lambda timed=timed: self.remind.get(timed),
                                  lambda value, timed=timed: self.choose_remind(timed, value))
            self.reminds.add_named(row, str(timed))
        form.pack_start(self.reminds, False, False, 0)
        self.actions = Gtk.Stack()
        self.save_button, _, self.delete_button = self.make_actions(
            'save', ('Save', self.save), ('Cancel', self.close_form), ('Delete', self.delete))
        ui.styled(self.save_button, 'primary')
        self.make_actions('delete', ('This day', lambda: self.leave_out(False)),
                          ('From here on', lambda: self.leave_out(True)), ('All days', self.delete_all))
        form.pack_start(ui.margins(self.actions, 8, 0, 0, 0), False, False, 0)
        return form

    def make_chips(self, choices, chosen, choose):
        row = Gtk.Box(spacing=5)
        for value, label in choices:
            b = ui.styled(Gtk.Button(label=label), 'qs-btn', 'bp-preset')
            b.set_can_focus(False)
            b.connect('clicked', lambda *_a, value=value: choose(value))
            row.pack_start(b, True, True, 0)
            self.chips.append((b, lambda value=value: chosen() == value))
        return row

    def make_actions(self, name, *actions):
        row, buttons = Gtk.Box(spacing=8, homogeneous=name == 'save'), []
        for label, action in actions:
            b = ui.styled(Gtk.Button(label=label), 'qs-btn', 'bp-big' if name == 'save' else 'bp-days')
            b.set_can_focus(False)
            b.connect('clicked', lambda *_a, action=action: action())
            row.pack_start(b, True, True, 0)
            buttons.append(b)
        self.actions.add_named(row, name)
        return buttons

    # -------- the day
    def form_open(self):
        return self.stack.get_visible_child_name() == 'form'

    def show_day(self, day):
        """Another day: list its plans, or move the plan in the form to it."""
        self.day = day
        self.name.set_text(day.strftime('%A %-d %B' if day.year == datetime.date.today().year else '%a %-d %B %Y'))
        if self.form_open():
            self.actions.set_visible_child_name('save')
            self.check_form()
        else:
            self.fill()

    def fill(self):
        for row in self.rows.get_children():
            row.destroy()
        now = time.time()
        today = datetime.date.fromtimestamp(now)
        for plan in plans_of(self.plans, self.day):
            row = ui.styled(Gtk.Button(), 'bp-plan')
            row.set_can_focus(False)
            ui.set_class(row, 'over', plan.start(self.day) <= now if plan.time else self.day < today)
            line = Gtk.Box(spacing=8)
            when = ui.text_label(plan.time.strftime('%H:%M') if plan.time else 'All day', 0.0, 'bp-time')
            when.set_width_chars(7)
            title = ui.text_label(esc(plan.title), 0.0, 'bp-title')
            line.pack_start(when, False, False, 0)
            line.pack_start(title, True, True, 0)
            if plan.repeat != 'once':
                image = Gtk.Image.new_from_icon_name('media-playlist-repeat-symbolic', Gtk.IconSize.BUTTON)
                image.set_pixel_size(12)
                line.pack_end(image, False, False, 0)
            row.add(line)
            row.set_tooltip_text('%s\n%s' % (plan.title, plan_text(plan, self.day)))
            row.connect('clicked', lambda *_a, plan=plan: self.open_form(plan))
            self.rows.pack_start(row, False, False, 0)
        if not self.rows.get_children():
            text = 'Nothing planned'
            if self.damaged:
                path = self.damaged.replace(os.path.expanduser('~'), '~', 1)
                text = "<span foreground='#e5646e'>The plans cannot be read:\n%s</span>" % esc(path)
            self.rows.pack_start(ui.margins(ui.text_label(text, 0.0, 'bp-dim'), 5, 8, 5, 8), False, False, 0)
        self.add_button.set_sensitive(not self.damaged)     # nothing may write over a damaged file
        self.rows.show_all()
        self.win.fit()

    # -------- the form
    def open_form(self, plan=None, text=''):
        if self.damaged:
            return
        self.edited, self.opened = plan, self.day
        self.repeat, self.remind = 'once', {True: 10, False: 0}
        if plan:
            self.repeat, self.remind[plan.time is not None] = plan.repeat, plan.remind
            text = plan.time.strftime('%H:%M ') + plan.title if plan.time else plan.title
        self.delete_button.set_visible(plan is not None)
        self.actions.set_visible_child_name('save')
        self.add_button.hide()
        self.entry.set_text(text)
        self.check_form()
        self.stack.set_visible_child_name('form')
        self.entry.grab_focus()
        self.entry.set_position(-1)

    def close_form(self):
        self.edited = self.opened = None
        self.add_button.show()
        self.fill()
        self.win.set_focus(None)
        self.stack.set_visible_child_name('list')

    def typed(self):
        """The plan as it stands in the form. ValueError tells what is wrong."""
        when, title = typed_plan(self.entry.get_text())
        old = self.edited
        plan = Plan(title, self.day, when, self.repeat, self.remind[when is not None], saved=time.time())
        if old and old.repeat == self.repeat != 'once' and self.day == self.opened:
            plan.day, plan.until, plan.skip = old.day, old.until, old.skip      # the same days as before
        return plan

    def check_form(self, error=None):
        try:
            plan = self.typed()
            good = bool(plan.title)
            text = esc('%s\n%s' % (plan_text(plan, self.day), remind_text(plan, self.day, time.time())))
            self.reminds.set_visible_child_name(str(plan.time is not None))
        except ValueError as e:
            good, error = False, '%s\n' % e
        self.hint.set_markup("<span foreground='#e5646e'>%s</span>" % esc(error) if error else text)
        self.save_button.set_sensitive(good)
        for button, chosen in self.chips:
            ui.set_class(button, 'on', chosen())

    def choose_repeat(self, value):
        self.repeat = value
        self.check_form()

    def choose_remind(self, timed, value):
        self.remind[timed] = value
        self.check_form()

    # -------- changes
    def store(self, new):
        """Put new (None: nothing) in the place of the plan in the form."""
        plans = [p for p in self.plans if p is not self.edited] + ([new] if new else [])
        try:
            write_plans(plans)
        except OSError as e:
            self.check_form('Not saved: %s\n' % (e.strerror or e))
            return
        self.plans = plans
        self.close_form()
        self.changed()

    def save(self):
        if self.save_button.get_sensitive():
            self.store(self.typed())

    def delete(self):
        if self.edited.repeat == 'once':
            self.store(None)
        else:
            self.actions.set_visible_child_name('delete')

    def delete_all(self):
        self.store(None)

    def leave_out(self, later):
        self.store(self.edited.without(self.opened, later))

    # -------- keys
    def on_key(self, e):
        """True if the key was for the plans."""
        if self.form_open():
            if e.keyval != Gdk.KEY_Escape:
                return False
            if self.actions.get_visible_child_name() == 'delete':
                self.actions.set_visible_child_name('save')
            else:
                self.close_form()
            return True
        if e.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.MOD4_MASK):
            return False
        char = chr(Gdk.keyval_to_unicode(e.keyval))
        if e.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.open_form()
        elif char.isprintable() and not char.isspace():
            self.open_form(text=char)
        else:
            return False
        return True
