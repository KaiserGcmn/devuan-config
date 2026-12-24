"""What the panels on dwm's bar share. The commands are in ~/.local/bin: quick-settings and
quick-tray, settings, bar-panel, notif-center and appearance.

  ui.py          look, small widgets and the window that hangs on the bar
  motion.py      how the window opens, resizes and closes
  ready.py       the process that waits, with all of this loaded, and opens any of the windows at once
  colors.py      the colours chosen on the Appearance page
  panel.py       the panel of quick settings
  bar.py         the windows of the bar: clock, calendar, programs, system check
  notifications.py  the notification list and its recorder
  settings.py    the large window with all settings; computer.py reads what it says about the computer
  pages.py       what both have in common; the pages are in page_*.py and appearance.py; rows.py has the
                 rows they are made of
  desktop.py     settings that no other program keeps (~/.config/desktop.json), set again by superkeys;
                 screens.py does the screens, popups.py the notifications, choices.py reads the file
  tray.py        quick-tray; pairing.py is its Bluetooth agent
  plan_page.py   the plans in bar-panel's calendar; plans.py keeps them and reminds of them
  touchpad.py    the settings of the touchpad; superkeys uses it too
  network.py, bluetooth.py, audio.py, devices.py, power.py, clock.py
                 what the pages show and switch, without any window
  common.py      paths and small helpers
"""
