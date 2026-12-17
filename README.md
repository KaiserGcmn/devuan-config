# devuan-config

My desktop on Devuan 6 (excalibur): dwm on X11, with sysvinit and elogind, no systemd.
It runs on an ASUS ExpertBook B3405CCA (Intel Core Ultra 7 255H, 1920x1200).

Black background, dimmed white text, steel grey, blue for what is selected. Red is kept for warnings.

## What it is made of

| Part | Program | Where |
|---|---|---|
| Window manager and bar | dwm 6.8 with a tray and clickable panels | `src/dwm` |
| Bar panels: clock, calendar, timer, top programs, power | own, Python + GTK 3 | `home/.local/bin/bar-panel` |
| Quick settings: Wi-Fi, Bluetooth, sound, night light | own | `home/.local/bin/quick-settings` |
| Notifications and their history | dunst with a countdown bar, own history panel | `src/dunst-countdown`, `home/.local/bin/notif-center` |
| Login screen | greetd, own screen in cage | `system/usr/local/libexec/greetd` |
| Lock screen | xsecurelock with its own clock and password field | `src/lock-plain`, `system/usr/local/libexec/dwm-lock` |
| Wallpaper: picture, GIF or video, for desktop, login and lock | own | `system/usr/local/bin/dwm-wallpaper` |
| Helpers that are restarted when they end | own | `system/usr/local/bin/dwm-services`, `system/etc/dwm/services.conf` |
| Terminal | urxvt with faint text and a better resize | `src/urxvt`, `home/.Xresources` |
| GTK, Qt, icons, cursor, GRUB | AMOLED Black, Breeze Dark White, red-and-black, Devuan Neon | `home/.themes`, `icons`, `system/usr/share`, `system/boot` |
| Font | [Maple Mono](https://github.com/subframe7536/maple-font) | `system/usr/local/share/fonts` |
| Local history of these files | own | `home/.local/bin/file-history` |
| Notices about updates that need a rebuild | own | `home/.local/bin/update-watch` |
| Kernel 7.3 built by hand: config, steps, small initramfs | | `src/kernel`, `system/etc/initramfs-tools` |
| Web traffic and Discord through SpoofDPI, with a second attempt after a reset | [SpoofDPI](https://github.com/xvzc/SpoofDPI) 1.5.5, patched | `src/spoofdpi`, `system/usr/local/bin/spoofdpi-launch`, `home/.config/floorp` |
| Firewall | nftables | `system/etc/nftables.conf`, `system/etc/init.d/host-firewall` |
| Drivers: mute LED, NVMe behind Intel VMD (Linux 6.12 only) | | `src/expertbook-mute-led`, `src/vmd-mtl016` |

## Folders

- `home/` is copied from `~`, `system/` from `/`.
- `src/` has the sources and patches of the programs that are compiled. `src/dwm/README.md` explains how to change the bar.
  `src/lock-auth-ui` and `src/saver-lock-clock` belong to the older lock screen, which `dwm-lock` still knows as a fallback.
- `prebuilt/` has x86-64 programs for Devuan 6. The changed source of five of them is lost: dmenu 5.4 (centred),
  slstatus 1.1 (texts of the bar), xsecurelock 1.9.0 (power buttons on the lock screen),
  [xwinwrap](https://github.com/mmhobi7/xwinwrap) 0.9 (`-pause-hidden` pauses a GIF or video wallpaper that is covered)
  and tuigreet-battery. `stest` and [snixembed](https://git.sr.ht/~steef/snixembed) 0.3.3 are unchanged.
- `system-root/` has the `sudo` rules, which only root can read; `update.py` does not refresh them.
- `icons/` has the icon theme as an archive.

## Using it

This is a copy of my own setup, not an installer, and it has not been tried on another computer.
Take the parts you want.

1. Install the packages: `sudo apt install $(grep -v '^#' packages.txt)`
2. Copy what you want from `home/` to `~` and from `system/` to `/`, and the programs in `prebuilt/` to
   `/usr/local/bin` (tuigreet-battery to `/usr/local/libexec`). Some files need your user name in place of `USER`:
   `grep -rlw USER home system system-root`
3. Build dwm: `cd src/dwm && ./build.sh install`. `src/lock-plain`, `src/urxvt`, `src/dunst-countdown` and
   `src/spoofdpi` have a `build.sh` too. Some programs expect these folders in `~/.local/src/desktop-patches`.
4. Unpack the icons: `tar -C ~/.local/share/icons -xf icons/breeze-dark-white.tar.xz`
5. Turn on the init scripts you copied: `sudo update-rc.d NAME defaults`
6. Reload the font list with `fc-cache`. For hourly records of `file-history`, add this line with `crontab -e`:

       3 * * * * $HOME/.local/bin/file-history save

7. Super+P changes the power mode without a password only with `system-root/etc/sudoers.d/30-power-mode`.
   Check it with `visudo -cf FILE` before you copy it to `/etc/sudoers.d`.

Made for this laptop, so leave them out on another one: everything named `expertbook`, `nvme-shutdown-audit`,
`src/vmd-mtl016`, `src/rtw88-tplink-led`, `system/etc/tlp.d`, `system/etc/default/grub.d`, `system/etc/initramfs-tools`,
`system/etc/modprobe.d/tplink-led-driver.conf` and `system/etc/NetworkManager`. `xorg-seat-lock-fix` changes the Xorg program itself to work around
[Devuan bug #994](https://bugs.devuan.org/994); read `src/xorg-exit-hang/README.md` before using it.

From elsewhere, unchanged:

- [bottom](https://github.com/ClementTsang/bottom) (`btm`), opened from the CPU and RAM panels
- [xpadneo](https://github.com/atar-axis/xpadneo) 0.10.5, Xbox controller over Bluetooth
- [rtw88](https://github.com/lwfinger/rtw88) at a56bcd26e770, TP-Link USB Wi-Fi on Linux 6.12; only its `dkms.conf` is here

## Keys

| Keys | What they do |
|---|---|
| Alt+Return, Alt+P | terminal, program menu |
| Alt+Q | close the window |
| Alt+1 … 6, with Shift | go to a tag, move the window there |
| Alt+J, Alt+K | next, previous window |
| Alt+H, Alt+L | narrower, wider main area |
| Alt+T, Alt+F, Alt+M | tiled, floating, one window at a time |
| Alt+Shift+Space | let one window float |
| Alt+N | do not disturb |
| Alt+Ctrl+L | lock |
| Alt+Shift+Q | log out |
| Super+A, Super+N, Super+P | quick settings, notifications, power mode |
| Print | screenshot |

All of them are in `src/dwm/config.h` and `home/.local/bin/superkeys`.

## Not included

- Passwords, keys, saved networks, addresses and serial numbers.
- My restyled polkit window: its changed source is lost and the licence does not let me share the program alone. The
  stock `mate-polkit` window is used without it. The same goes for an older lock screen that is only a fallback.
- Wallpapers and sounds, because they are not mine to share. The scripts look for these sounds in `~/customsounds`:
  `Notificationrecieved.mp3`, `Soundleveltest.mp3`, `Usbdeviceconnected.mp3`, `Usbdevicedisconnected.mp3`,
  `Charging.mp3` and `NoCharging.mp3`.

## Keeping it up to date

`./update.py` copies everything listed in `files.txt` again, takes out what `private.local` lists (that file is never committed) and then looks for private data:
this computer's addresses, Wi-Fi names, disk ids and serial numbers, and anything that looks like a key or an e-mail
address. It commits nothing. `./update.py check` only looks.

## Licences

My own scripts and settings are under the MIT licence (`LICENSE`). The rest keeps its own licence, with the texts in
`licenses/`:

- dwm and dmenu: MIT. slstatus: ISC.
- xsecurelock and `src/lock-plain`, which is based on it: Apache 2.0, changed by me.
- SpoofDPI patch: Apache 2.0. xwinwrap: see `licenses/xwinwrap.txt`. snixembed: ISC.
- dunst patch: BSD 3-clause. urxvt patches: GPL 3.
- GTK theme: GPL 3, based on [Graphite](https://github.com/vinceliuice/Graphite-gtk-theme).
- Icons: LGPL 3, recoloured from KDE's Breeze.
- Mute LED and VMD drivers, kernel config: GPL 2.
- Maple Mono: SIL OFL 1.1.
- Cursor: "Red and Black Cursor Set" by yeetboi, public domain.
- Fonts inside the GRUB theme: Maple Mono and GNU Unifont, SIL OFL 1.1.
