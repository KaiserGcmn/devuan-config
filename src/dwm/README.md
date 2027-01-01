# dwm for this desktop

Source of `/usr/local/bin/dwm` since 2026-12-17. It is dwm 6.8 with a system tray and
status panels. Before that day the installed binary had no source and was changed byte by byte.

| File | What is in it |
|---|---|
| config.h | colours, fonts, sizes, tags, layouts, keys and mouse buttons. Most changes need only this file |
| appearance_colors.h | reads the colour table; the same file is in ../dmenu and ../lock-plain |
| panels.h | CPU, RAM, battery, running time, date and time panels: drawing, symbols (cairo), colour by load |
| neon.h | light around the numbers of the workspaces, if it is switched on (Settings > Bar, `bar neon` in tagcolors.h) |
| systray.h | system tray: place, order, showing and hiding of icons |
| tagcolors.h | what the Bar page of the settings window chooses: colours for the numbers of the workspaces, place and size of the bar; and its Windows page: how a workspace begins, share of the main window, gap, place of a new window, active under the pointer or after a click |
| pertag.h | a layout, a share of the master area and a number of windows there for every workspace |
| recover.h | keeps tags, order, floating places and views on the X server (_DWM_RECOVER), so a dwm started after a crash restores them |
| dwm.c | the window manager. Differs from upstream in drawbar, the calls to the two files above, `autostart`, and a few fixes from upstream's git |
| drw.c, drw.h, util.c, util.h | from dwm 6.8; drw.c measures "..." again when other fonts are loaded |
| build.sh | `./build.sh` builds, `./build.sh install` also installs (next login) and keeps the old binary as `previous` |
| compare.py | runs two builds in hidden displays and compares the screens pixel by pixel |

Needs gcc, make, libx11-dev, libxft-dev, libxinerama-dev, libfontconfig-dev, libcairo2-dev (all installed).

Colours in config.h are the defaults. `~/.config/appearance/bar` (or below `$XDG_CONFIG_HOME`), written by
`appearance`, replaces them: lines of `#compiled #new`. A change of the root property `_APPEARANCE_CHANGED`
loads it again; `_DWM_BAR_COLOR` on the root window says which background the bar has.

The height of the bar, the size of its text and of its symbols can be chosen (`~/.config/dwm-tags.conf`, tagcolors.h);
`sizebar()` works them out, and the bar is never lower than what stands in it. `bar_panels/tagline.py` counts in the
same way, for the sliders and the notifications. Icons of other programs are 12 pixels higher than the symbols.

The symbols are one family: drawn 16 pixels high, lines of 1.5 whose outer edge is on the pixel grid, centred on
the digits. The power symbol and the bell of quick-tray (`~/.local/bin/quick-settings`) follow the same rules.
The battery shows its level itself; a bolt (charging) or a plug (on mains) stands beside it. Gauges have round
ends, or straight ones when Appearance is set to square corners.

## Changing something

1. Edit config.h (or panels.h) and run `./build.sh`.
2. Compare with the installed one; only what you meant to change may differ:

       for p in windows tray monitors; do ./compare.py /usr/local/bin/dwm ./dwm -p $p -o /tmp/dwm-$p & done; wait

3. `./build.sh install`, then log out and in. Never restart a running dwm: the session ends with it.

## Things other programs rely on

- The bar window has the class ("dwm", "dwm"); notif-center and quick-settings look for it.
- A tray icon that docks with `0x51534231` in `data.l[3]` is pinned (quick-tray); all others are added on the right of the tray.
- Since 2026-12-30 its place is kept free from the start of dwm and while quick-tray is started again
  (`pinroom` in systray.h), so the tags do not jump; after `pinwait` seconds (config.h) without it the place is given up.
- Since 2026-12-21 that pinned icon sits at the left end of the bar, before the tags, in a window of its own;
  the other icons stay in the tray on the right. The bar window then starts right of it (x > the monitor's x):
  quick-settings and notif-center open their panels at the left end when they see that.
- The status text is the root window's name, with `|` between panels (slstatus, see panels.h). `DND` comes from dwm-dnd and is drawn as a bell crossed out, or as the sign chosen in Settings > Bar > Logos (`bar quiet` in tagcolors.h).
- cairo uses MIT-SHM, whose events have numbers above LASTEvent: run() must check the number before it looks up a handler.
- When dwm ends it must not destroy the tray window, or the programs with an icon end with X errors.
- /etc/dwm/autostart.sh runs once at start.
- A left click on a status panel asks the process that quick-tray keeps ready (`askpanel()` in panels.h, socket
  `$XDG_RUNTIME_DIR/bar-panels`, see `bar_panels/ready.py`), in the process made by spawn(), so dwm never waits. If
  none answers it runs `bar-panel NAME X` (`panelcmd` in config.h): the first word of the panel's
  text in small letters and the middle of the panel on the screen. A new panel needs a line in VIEWS of bar-panel.
- The first line of `$XDG_RUNTIME_DIR/system-check` (else `~/.cache/system-check`) is shown as a red badge, the
  first status panel, while the file exists and is not empty (system-check writes it). A click runs `bar-panel check X`.
- A tray icon that asks for the size it has already gets a ConfigureNotify all the same: GTK draws nothing until it comes.
- The mouse wheel on the title or the panels runs `dwm-volume wheel-up` or `wheel-down`.

## Compared with the binary before 2026-12-17

Same look: in 157 compared screens the only differences are the fixes below. Same keys, except the last point.

- The layout names are in capitals: TILE, FLOAT, MONO (2026-12-29).
- The tray is laid out only when an icon or the bar changes. It was done at every status text, which woke
  each program with an icon 2 to 3 times a second.
- An icon that asks to be hidden is hidden. An icon that docks again is not counted twice.
- Programs get the real XEMBED message (upstream sends it under a wrong name).
- The tray moves to another monitor at once, not with the next status text.
- Alt+7, 8 and 9 are free for other programs. They belonged to tags that do not exist: Alt+7 went back to the
  previous tag like Alt+Tab, the Shift and Ctrl forms did nothing.
