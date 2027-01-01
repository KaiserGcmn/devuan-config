# slstatus

slstatus 1.1 of suckless.org: the text of the status panels, written once a second to the
name of the root window, where dwm reads it (`../dwm/panels.h`).

    ./build.sh            build here
    ./build.sh install    build and install to /usr/local/bin (old one kept as ./previous)

`./slstatus -s` prints the text to stdout instead. A running slstatus keeps the old program:
`dwm-services restart slstatus` starts the new one.

## Local changes

- `config.h`: the panels, their order and texts.
- `choice.c`: what the user chose in the Settings window (`~/.config/slstatus.conf`): hidden panels, their order, the form of
  the date and of the time. Read at the start and at SIGUSR1.
- `components/dnd.c` (`dnd_panel`): `DND|` while the marker of do-not-disturb exists.
- `components/battery.c` (`battery_panel`): cells, percent and arrow (`↑` charging, `↓`
  discharging, `•` full or not charging on mains, `?` unknown). Mains is found by the type
  of the entries in /sys/class/power_supply, and so is the battery, whatever its name. A capacity
  outside 0-100 counts as unreadable. Without a battery there is no panel.
- `components/uptime.c` (`uptime`): how long the computer has been on, `3h 05m` or `2d 03h`. Only with the line
  `show uptime` in that file.
- `components/ram.c` (`ram_perc`): the formula of htop (Shmem and SReclaimable).

This source was recovered from the installed binary on 2026-12-22; the original was lost.
`config.def.h`, the man page and the install targets of upstream are left out, and since 2027-01-01
also its components that this bar does not show (wifi, volume, disk, ...) and the parts for the BSDs.
