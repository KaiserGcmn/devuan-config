# devuan-config

My desktop on Devuan 6 (excalibur): dwm on X11, with sysvinit and elogind, no systemd.
It runs on an ASUS ExpertBook B3405CCA (Intel Core Ultra 7 255H, 1920x1200).

Black background, dimmed white text, steel grey, blue for what is selected. Red is kept for warnings.

## What it is made of

| Part | Program | Where |
|---|---|---|
| Window manager and bar | dwm 6.8 with a tray and clickable panels | `src/dwm` |
| Texts of the bar | slstatus 1.1 | `src/slstatus` |
| Icons of programs that do not use the old tray | [snixembed](https://git.sr.ht/~steef/snixembed) 0.3.3 that does not wait for them | `src/snixembed` |
| Program menu | dmenu 5.4 as a rounded window in the middle | `src/dmenu`, `home/.local/bin/dmenu` |
| Bar panels: clock, timer, calendar with plans and reminders, top programs, battery | own, Python + GTK 3 | `home/.local/bin/bar-panel` |
| Quick settings: Wi-Fi, Bluetooth, sound, night light, power, appearance | own | `home/.local/bin/quick-settings` |
| What these panels share: pages, tray buttons, sliding and round corners without a compositor | own | `home/.local/lib/bar_panels` |
| Colours and corners of everything at once, from quick settings or a terminal | own | `home/.local/bin/appearance` |
| Camera: photos, videos, QR codes, documents to PDF; keeps the camera off while it is closed | own, Python + GTK 3 + GStreamer | `home/.local/bin/camera`, `home/.local/lib/camera_app` |
| Notifications and their history | dunst with a countdown bar, own history panel | `src/dunst-countdown`, `home/.local/bin/notif-center` |
| Login screen | greetd, own screen in cage | `system/usr/local/libexec/greetd` |
| Lock screen | xsecurelock 1.9.0 with its own clock, password field and power buttons | `src/lock-plain`, `src/lock-core`, `system/usr/local/libexec/dwm-lock` |
| Wallpaper: picture, GIF or video, for desktop, login and lock | [dwm-wallpaper](https://github.com/KaiserGcmn/dwm-wallpaper), own | `system/usr/local/bin/dwm-wallpaper`, `src/xwinwrap` |
| Helpers that are restarted when they end | own | `system/usr/local/bin/dwm-services`, `system/etc/dwm/services.conf` |
| Terminal | urxvt with faint text and a better resize | `src/urxvt`, `home/.Xresources` |
| GTK, Qt, icons, cursor, GRUB | AMOLED Black, Breeze Dark White, red-and-black, Devuan Neon | `home/.themes`, `icons`, `system/usr/share`, `system/boot` |
| Font | [Maple Mono](https://github.com/subframe7536/maple-font) | `system/usr/local/share/fonts` |
| Local history of these files | own | `home/.local/bin/file-history` |
| Checks that the fixes of this laptop are still in place (badge in the bar, notices about updates that need a rebuild) | [system-check](https://github.com/KaiserGcmn/system-check), own | `system/usr/local/bin/system-check`, `system/etc/system-check` |
| Kernel 7.3 built by hand: config, steps, small initramfs | | `src/kernel`, `system/etc/initramfs-tools` |
| Settings for SpoofDPI: starts at login, used by Floorp, VS Code and Discord | [SpoofDPI](https://github.com/xvzc/SpoofDPI) 1.5.5, install it yourself | `system/usr/local/bin/spoofdpi-launch`, `home/.config/floorp`, `home/.local/bin/discord` |
| Firewall | nftables | `system/etc/nftables.conf`, `system/etc/init.d/host-firewall` |
| Drivers: mute LED, USB-C ports missing at boot (ASUS B3405CCA, Linux 7.3), NVMe behind Intel VMD (Linux 6.12 only) | | `src/expertbook-mute-led`, `src/expertbook-ucsi`, `src/vmd-mtl016` |

## Folders

- `home/` is copied from `~`, `system/` from `/`.
- `src/` has the sources and patches of the programs that are compiled. `src/dwm/README.md` explains how to change the bar.
- `system-root/` has the `sudo` rules, which only root can read; `update.py` does not refresh them.
- `icons/` has the icon theme as an archive.

## Installing

For Devuan 6 on amd64 with sysvinit, as your own user:

    git clone https://github.com/KaiserGcmn/devuan-config
    cd devuan-config
    ./install.sh

It asks about every part, shows the packages and the files it would replace, and asks once more before it starts.
`./install.sh --dry-run` only shows the plan.

| Part | What it installs |
|---|---|
| `desktop` | dwm with its bar, panels, notifications, lock screen, font and colours |
| `camera` | camera program: photos, videos, QR codes, documents to PDF; needs `desktop` |
| `wallpaper` | `dwm-wallpaper`: picture, GIF or video for the desktop, login and lock screen |
| `login` | the graphical login screen, in place of the login manager you have now |
| `shell` | bash prompt and fastfetch; replaces `~/.bashrc` and `~/.profile` |
| `apps` | Thunar, Mousepad, qimgv, Zathura and VLC, with settings |
| `power` | TLP, and Super+P for the power mode without a password |
| `system` | zram swap, weekly TRIM, disk warnings, stricter kernel settings |
| `firewall` | nftables: only the local network can open connections to this computer |
| `grub` | theme for the boot menu |
| `no-avahi` | turns off `avahi-daemon` and `cups-browsed`, which search the network for printers; asked only if they are on |

`./install.sh undo` takes back the last run: replaced files return, new ones are removed, services that were turned off
start again. Packages stay.

The login and lock screens check the password with `pam_unix` directly, so that a wrong one costs half a second and not
three. If you log in another way (LDAP, a security key), change `/etc/pam.d/greetd` and `/etc/pam.d/dwm-fingerprint`.

The battery in the bar is the one Linux calls `BAT0`. Without it the bar shows `--%`.

By hand, if you want them:

- `src/camera-test` and `src/lock-core/test*.py`: tests of the camera program and of the lock and login screens, in hidden
  displays.
- `src/polkit-agent`: the password window of mate-polkit without its message about a missing session manager. The
  packaged one is used without it.
- `src/dunst-countdown` and `src/urxvt`: patched dunst and urxvt. Their `build.sh` says what it needs. Afterwards copy
  `home/.local/share/dbus-1`, so that D-Bus starts the patched dunst as well.
- Floorp, VS Code, Discord and SpoofDPI settings: copy them from `home/` after you installed the programs. Put your user
  name in place of `USER`: `grep -rlw USER home system`. The folder `PROFILE` is your Floorp profile.
- `file-history`, an hourly record of these files: add this line with `crontab -e`

      3 * * * * $HOME/.local/bin/file-history save

- `system/etc/insserv/overrides/unattended-upgrades`: with elogind and unattended-upgrades a shutdown can wait 4 seconds
  for nothing. Copy it to `/etc/insserv/overrides` and run `sudo update-rc.d unattended-upgrades defaults`.
- `src/xorg-exit-hang`: changes the Xorg program itself to work around
  [Devuan bug #994](https://bugs.devuan.org/994). Read its README first.

Only for my laptop, so the script leaves them out: everything named `expertbook`, the drivers and the kernel in `src/`,
and the settings under `[-]` in `parts.txt`.

From elsewhere, unchanged:

- [bottom](https://github.com/ClementTsang/bottom) (`btm`), opened from the CPU and RAM panels
- [xpadneo](https://github.com/atar-axis/xpadneo) 0.10.5, Xbox controller over Bluetooth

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
| Super alone or with A, Super+N, Super+P | quick settings, notifications, power mode |
| Print | screenshot |

All of them are in `src/dwm/config.h` and `home/.local/bin/superkeys`.

## Not included

- Passwords, keys, saved networks, addresses and serial numbers.
- Wallpapers and sounds, because they are not mine to share. The scripts look for these sounds in `~/customsounds`:
  `Notificationrecieved.mp3`, `Soundleveltest.mp3`, `Usbdeviceconnected.mp3`, `Usbdevicedisconnected.mp3`,
  `Charging.mp3` and `NoCharging.mp3`.

Without SpoofDPI, take the proxy lines out of Floorp's `user.js` and
`http.proxy` out of the VS Code settings.

## Keeping it up to date

`./update.py` copies everything listed in `files.txt` again, takes out what `private.local` lists (that file is never committed) and then looks for private data:
this computer's addresses, Wi-Fi names, disk ids and serial numbers, and anything that looks like a key or an e-mail
address. It commits nothing. `./update.py check` only looks.

## Licences

My own scripts and settings are under the MIT licence (`LICENSE`). The rest keeps its own licence, with the texts in
`licenses/`:

- dwm and dmenu: MIT. slstatus: ISC.
- xsecurelock and `src/lock-plain`, which is based on it: Apache 2.0, changed by me.
- xwinwrap: see `licenses/xwinwrap.txt`. snixembed: ISC.
- mate-polkit and its patch: LGPL 2. dunst patch: BSD 3-clause. urxvt patches: GPL 3.
- GTK theme: GPL 3, based on [Graphite](https://github.com/vinceliuice/Graphite-gtk-theme).
- Icons: LGPL 3, recoloured from KDE's Breeze.
- Mute LED, USB-C and VMD drivers, kernel config: GPL 2.
- Maple Mono: SIL OFL 1.1.
- Cursor: "Red and Black Cursor Set" by yeetboi, public domain.
- Fonts inside the GRUB theme: Maple Mono and GNU Unifont, SIL OFL 1.1.
