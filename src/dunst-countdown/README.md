# dunst countdown bar (2026-12-10)

A 3 px bar on the bottom edge of the notification fills from left to right over the
notification's timeout (urgency highlight gradient: ice → cobalt); when it is full the notification closes.

- Patch: `dunst-countdown.patch` (dunst 1.13.2, 10 files). New settings:
  - `[global] countdown_bar_height = 3` (0 = off, default 0)
  - rule key `countdown_bar = no`: no bar is drawn for the notifications of that rule
  - Not drawn for notifications without a timeout (timeout 0, e.g. critical) and for notifications
    with their own progress bar (volume/brightness/battery HUD).
  - While the bar is on screen it redraws 20 frames per second (with 2 notifications ~4.5% of a single core).
- Installed: `~/.local/bin/dunst` (before /usr/bin in PATH; dwm-services
  starts it, see /etc/dwm/services.conf) and the D-Bus redirection
  `~/.local/share/dbus-1/services/org.knopwob.dunst.service`.
  apt's `/usr/bin/dunst` is left untouched; `dunstctl` comes from the package.
- dunstrc: `countdown_bar_height = 3`; low 5 s, normal 8 s; in the `[hud-osd]` and
  `[dwm-dnd]` rules `countdown_bar = no`.

## Build

    sh ~/.local/src/desktop-patches/dunst-countdown/build.sh

Downloads the release named in `build.sh` (1.13.2 since 2027-01-01, Devuan 6 has 1.12.2), compares its SHA-256,
applies the four patches, builds with Debian's hardening flags, runs the upstream
tests (does not install if they fail) and replaces `~/.local/bin/dunst`.
Then: `dwm-services restart dunst`

For a newer release change `UP` and `SUM` in `build.sh`. apt does not update this dunst. `built-from` holds the version of
Devuan's package at the time of the build; when that changes, system-check asks to have a look.

## Rollback

    rm ~/.local/bin/dunst ~/.local/share/dbus-1/services/org.knopwob.dunst.service
    dwm-services restart dunst

The packaged dunst does not recognise the new keys and only gives a warning; if wanted, the
`countdown_bar_height`, `countdown_bar_offset`, `countdown_bar`, `progress_bar_inline` and `pause_on_mouse_over` lines are deleted from dunstrc.

2026-12-17, two fixes in dunst-countdown.patch:
- queues.c: the first version put the countdown check between an `if` and its `else`. A popup without the bar (volume, brightness) then made dunst loop about 25,000 times a second while it was shown. `test_datachange_countdown` in test/queues.c catches this; build.sh runs it.
- x11/x.c: changes of the root window's name (the dwm status text, every second) are ignored. Each one made dunst ask the X server for the focus and the full screen state. Full screen is still noticed through ConfigureNotify (checked with `fullscreen = pushback`).

## Gaps between notifications (2026-12-22)

`dunst-gaps.patch`, applied by build.sh after the countdown patch. dunst draws all notifications in one window. Without a compositor the gaps (`gap_size`) were black bars. draw() now records where every notification is, and the X11 window is shaped to one rounded rectangle for each, so the gaps show what is below and clicks there go through.

## Details of the look (2026-12-29)

`dunst-details.patch`, applied by build.sh after the gaps patch:

- The gaps are see-through with square corners too (`corner_radius = 0`, as a theme can choose). Before, the window was only cut out when the corners were round, so black bars came back.
- The rest of a progress bar is a faint track in the text colour (14 %), so 55 % can be seen as 55 %.
- A tab in `format` moves what follows to the right end of the line. dunst knows only `\n`, so dunstrc writes the tab as `&#9;`.
- Beside a long text the icon stays at the first three lines instead of the middle of the card.

`xwd` shows the gaps black even when they are see-through (it reads windows with another visual as whole rectangles). Take test pictures of the root window with GDK.

## Pause under the pointer (2027-01-01)

`dunst-hover.patch`, applied after the details patch. dunst 1.13 can stop the time of a notification under the pointer
(`[experimental] pause_on_mouse_over`), but only on Wayland; the patch does it on X11 too. The pause begins when the pointer moves
on a notification, not when one appears under a pointer that was left there: that one would stay for ever. When the pointer
leaves, the time begins again from the start.

## Bars inside the card (2027-01-02)

`dunst-inline.patch`, applied last:

- `progress_bar_inline = yes` (rule): the progress bar stands in the line of the text, in place of the tab in `format`, so volume and
  brightness are one line: icon, bar, number. The number always gets the room of "100%", so the bar keeps its length. Without a tab
  there is no bar ("Volume muted" comes with the value 0). `test_progress_bar_inline` in test/draw.c checks this.
- `countdown_bar_offset` (global): how far above the bottom edge the countdown bar stands. Above 0 it also keeps the padding at both
  sides and has round ends; 0 is the line along the edge, as before.
