# Cursor theme red-and-black (2026-12-14)

Source: `~/Downloads/red-and-black-2.zip`, "Red and Black Cursor Set" by yeetboi
(rw-designer.com/cursor-set/red-and-black-2), public domain. It is a Windows set:
14 `.cur` files and 3 `.ani` files, 32x32 px.

Installed system-wide as `/usr/share/icons/red-and-black` (root-owned, not from a
package). It is also the system default cursor through the `x-cursor-theme`
alternative (priority 100, manual), so root programs, the greeter and programs that read
no user settings use it too. The alternative was DMZ-White before. There is no copy in
`~/.icons`.

## Rebuild

`python3 -I build.py <unzipped folder> <out>/red-and-black`, then copy the result to
`/usr/share/icons/` (root:root). It needs `xcursorgen` (x11-apps) and PIL. `wincur.py` reads `.cur`/`.ani` (DIB or PNG frames, hotspots,
`rate`/`seq` timing).

## Sizes

The native 32 px art is tagged with nominal size 24, the session's `Xcursor.size`.
libXcursor rescales a cursor to the requested size relative to its nominal size
(`XCURSOR_RESIZED`), so a 32-tagged image would be shrunk to 24 and blurred. Tagged 24,
it is drawn 1:1. Size 48 is a crisp 2x copy for HiDPI requests.

## Names

`build.py` NAMES maps each Windows role to X/CSS names and legacy hash names. DERIVED
adds rotated or mirrored copies: right_ptr and the down/left/right arrows. Together they
cover every name in the installed cursor themes (Adwaita, breeze, Breeze_Light, DMZ) and
all 77 X core cursor font names (181 names in total). So the theme has no `Inherits`:
nothing can fall back to a black-and-white cursor. Location-Select and Person-Select
have no X name and are not installed.

## Live switch

`DISPLAY=:0 python3 -I live-apply.py [THEME]` swaps every named cursor that running programs
(dwm included) already use for the one of the theme, red-and-black if none is given (XFixesChangeCursorByName), so no
restart is needed. Programs started later from a session whose environment still names
another theme (`XCURSOR_THEME`) pick it up only after the next login.

## Where the theme is set

System-wide: the `x-cursor-theme` alternative (X11, programs without user settings)
and `/usr/share/glib-2.0/schemas/90_red-and-black-cursor.gschema.override`
(GSettings default `cursor-theme`). The greetd login screen is GTK3 on Wayland
(cage), where GTK takes the cursor theme from GSettings only. After changing the
override, run `glib-compile-schemas /usr/share/glib-2.0/schemas`.

Per user:

The cursor size stays 24 in all of these:
- `~/.Xresources` (`Xcursor.theme`)
- `~/.xprofile` (`XCURSOR_THEME`, which dwm and its children inherit at login)
- `~/.config/gtk-3.0/settings.ini`
- `~/.config/gtk-4.0/settings.ini`
- `~/.gtkrc-2.0`
- `~/.config/xsettingsd/xsettingsd.conf` (`Gtk/CursorThemeName`)
- `~/.icons/default/index.theme` (`Inherits`)
- `~/.Xresources` `URxvt.pointerColor` #ff0000 / `URxvt.pointerColor2` #000000: urxvt
  recolours its pointer to these two colours (default: foreground and background), so
  they must be the two colours of the text cursor in this theme.

Rollback: put `Adwaita` back in those places, then run
`update-alternatives --set x-cursor-theme /usr/share/icons/DMZ-White/cursor.theme` and
`update-alternatives --remove x-cursor-theme /usr/share/icons/red-and-black/cursor.theme`.
