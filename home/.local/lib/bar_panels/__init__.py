"""What the panels on dwm's bar share. The commands are in ~/.local/bin: quick-settings and
quick-tray, bar-panel, notif-center and appearance.

  ui.py          look, small widgets and the window that hangs on the bar
  motion.py      how the window opens, resizes and closes
  colors.py      the colours chosen on the Appearance page
  panel.py       the panel of quick settings; its pages are in page_*.py and appearance.py
  tray.py        quick-tray; pairing.py is its Bluetooth agent
  plan_page.py   the plans in bar-panel's calendar; plans.py keeps them and reminds of them
  network.py, bluetooth.py, audio.py, devices.py, power.py, clock.py
                 what the pages show and switch, without any window
  common.py      paths and small helpers
"""
