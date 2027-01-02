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
| Quick settings: Wi-Fi, Bluetooth, sound, night light, power, appearance. All of it in a large window too, with everything else that can be set: saved networks and VPN, sound cards and balance, effect sounds (your own too), screens, letters and pointer, wallpapers of the desktop, login and lock, bar, windows, prompt, keyboard, mouse and touchpad, printers, programs that start with the session, time zone and language, lock screen, fingerprints | own | `home/.local/bin/quick-settings`, `settings` |
| What these panels share: pages, tray buttons, round corners without a compositor, one process kept ready so that they open at once | own | `home/.local/lib/bar_panels` |
| Colours and corners of everything at once, from quick settings or a terminal; also taken from the wallpaper | own | `home/.local/bin/appearance` |
| Camera: photos, videos, QR codes, documents to PDF, a click sets the light for that spot; keeps the camera off while it is closed | [camera-app](https://github.com/KaiserGcmn/camera-app), own, Python + GTK 3 + GStreamer | `home/.local/bin/camera`, `home/.local/lib/camera_app` |
| Notifications and their history | dunst with a countdown bar, own history panel | `src/dunst-countdown`, `home/.local/bin/notif-center` |
| Login screen: month, battery, list of the sessions and of the keyboard layouts (F9), pointer as fast as on the desktop | greetd, own screen in cage | `system/usr/local/libexec/greetd`, `src/cage-pointer` |
| Lock screen: clock, month, next three plans, new notifications and their programs (never what they say), network, battery, power buttons | xsecurelock 1.9.0 with its own screen and password field | `src/lock-plain`, `src/lock-core`, `system/usr/local/libexec/dwm-lock` |
| Wallpaper: picture, GIF or video, for desktop, login and lock | [dwm-wallpaper](https://github.com/KaiserGcmn/dwm-wallpaper), own | `system/usr/local/bin/dwm-wallpaper`, `src/xwinwrap` |
| Music and videos pause when the headphones they are heard in are unplugged or switched off; can be turned off in the settings | own | `system/usr/local/bin/audio-leds` |
| Helpers that are restarted when they end | own | `system/usr/local/bin/dwm-services`, `system/etc/dwm/services.conf` |
| Terminal | urxvt with faint text and a better resize | `src/urxvt`, `home/.Xresources` |
| GTK, Qt, icons, cursor, GRUB | AMOLED Black, Breeze Dark White, red-and-black or the glove of MapleStory, Devuan Neon | `home/.themes`, `icons`, `system/usr/share`, `system/boot`, `src/cursor-maplestory` |
| Font | [Maple Mono](https://github.com/subframe7536/maple-font) | `system/usr/local/share/fonts` |
| Local history of these files | own | `home/.local/bin/file-history` |
| Checks that the fixes of this laptop are still in place (badge in the bar, notices about updates that need a rebuild) | [system-check](https://github.com/KaiserGcmn/system-check), own | `system/usr/local/bin/system-check`, `system/etc/system-check` |
| Kernel 7.3 built by hand: config, steps, small initramfs | | `src/kernel`, `system/etc/initramfs-tools` |
| Settings for SpoofDPI: starts at login, used by Floorp, VS Code and Discord | [SpoofDPI](https://github.com/xvzc/SpoofDPI) 1.7.0 or newer (1.8.2 here), install it yourself | `system/usr/local/bin/spoofdpi-launch`, `home/.config/floorp`, `home/.local/bin/discord` |
| Firewall | nftables | `system/etc/nftables.conf`, `system/etc/init.d/host-firewall` |
| Quicker start of this laptop: GRUB loads the kernel before its menu, the start scripts wait for the display instead of every USB device | own | `system/etc/grub.d`, `system/etc/init.d/eudev` |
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

It asks about every part, shows the packages, the space they need, the packages that would have to go and the files it
would replace, and asks once more before it starts. `./install.sh --dry-run` only shows the plan.

| Part | What it installs |
|---|---|
| `desktop` | dwm with its bar, panels, notifications, lock screen, font and colours |
| `camera` | camera program: photos, videos, QR codes, documents to PDF; needs `desktop` |
| `wallpaper` | `dwm-wallpaper`: picture, GIF or video for the desktop, login and lock screen |
| `login` | the graphical login screen, in place of the login manager you have now |
| `shell` | bash prompt (what it shows is chosen in Settings > Terminal) and fastfetch; replaces `~/.bashrc` and `~/.profile` |
| `apps` | Thunar, Mousepad, qimgv, Zathura and VLC, with settings |
| `power` | TLP and its power modes with Super+P, without a password; turbo boost only in the mode Turbo |
| `system` | zram swap, weekly TRIM, disk warnings, stricter kernel settings |
| `firewall` | nftables: only the local network can open connections to this computer |
| `grub` | theme for the boot menu |

Then it offers these settings, explains each one, and asks only about those that make sense on your computer. Enter leaves
everything as it is.

| Setting | What it does |
|---|---|
| `keyboard` | the keyboard layout of the login screen, the desktop and the text consoles; otherwise that of the computer stays. Another one can be chosen later, in the settings and at the login screen; without questions: `keyboard=tr:f` |
| `maple-pointer` | the glove of MapleStory as mouse pointer on the desktop; its drawings belong to the game and are fetched from where fans have put them; needs `desktop` |
| `security-updates` | installs the security updates of Devuan every day |
| `hide-menu` | starts without showing the GRUB menu; F4, Shift or Esc shows it |
| `steady-wifi` | no power saving for Wi-Fi |
| `battery-limit` | stops charging at 80 %, so that the battery lasts more years; uses TLP |
| `camera-off` | cuts the camera off when you log in, until you turn it on in the quick settings; needs `desktop` |
| `history` | `file-history`: every hour a record of your settings and `/etc`, on your computer only |
| `no-avahi` | turns off `avahi-daemon` and `cups-browsed`, which search the network for printers |
| `no-nfs` | turns off `rpcbind` and `nfs-common`, the services for network folders of other Linux computers |

Later:

- `./install.sh check` looks whether the files, packages and services are still in place and working, and whether an
  installation stopped half way.
- `./install.sh update` gets the new version of this repository and installs it for all parts you have. Files that you
  changed yourself stay as they are; if such a file is new here as well, it tells you where the new one is. A file that
  the new version does not have any more goes, and yours of before comes back. Your answers stay as they are now: the
  keyboard layout, the camera, the charge limit, the services you turned off.
- `./install.sh undo` takes back the last run: replaced files return, new ones are removed, services that were turned off
  start again. What you changed since then is kept, and it says where. Packages stay.

Good to know:

- The login and lock screens check the password with `pam_unix` directly, so that a wrong one costs half a second and not
  three. If logins on your computer need more than that (an account from a server, an encrypted home folder, a second
  factor), the script sees it in `/etc/pam.d/common-auth` and both screens use that file. If you add such a thing later,
  run `./install.sh desktop login` again.
- With `power`, the modes Auto and Performance run without turbo boost: cooler and quieter, but slower. The mode Turbo
  turns it on; it is only in the quick settings, not with Super+P. If you always want turbo on the charger, set
  `CPU_BOOST_ON_AC=1` in `/etc/tlp.d/90-power-modes.conf`. With `CPU_SCALING_MAX_FREQ_ON_AC=3000000` as well, turbo
  stops at 3 GHz: this laptop does so (`system/etc/tlp.d`), as full turbo takes the power from the graphics in games.
  Turbo ends when you unplug the charger or restart; Auto comes back then.
- The mode Ultra saver is for emergencies and only in the quick settings, not with Super+P: the screen gets dim, the light
  of the keys goes off, wallpaper and lock screen are black. It ends when you connect the charger.
- The script is for one user of the computer. The rights to change the power mode, the charge limit and the camera
  without a password belong to the user who installed last.

The programs look for themselves what the computer has, so that they fit a desktop computer as well as a laptop. Without a
battery, a screen light that can be changed, a touchpad, a fingerprint reader, a lit keyboard, a camera, Wi-Fi or Bluetooth,
what belongs to it is not shown; what you plug in later comes by itself. The network tile shows the cable then, and the power
modes say nothing about a charger.

Nothing of the desktop acts by itself before you choose it: the hours of the night light and of do not disturb, the screen
that goes off, and programs that start with the session (`~/.config/autostart`) are all off in the beginning. The time zone
and the name of the computer belong to root: the settings ask for your password then. Another language counts for the
programs; the desktop itself speaks English.

By hand, if you want them:

- `src/camera-test`, `src/settings-test` and `src/lock-core/test*.py`: tests of the camera program, the settings window and
  the lock and login screens, in hidden displays.
- `src/polkit-agent`: the password window of mate-polkit without its message about a missing session manager. The
  packaged one is used without it.
- `src/dunst-countdown` and `src/urxvt`: patched dunst and urxvt. Their `build.sh` says what it needs. Afterwards copy
  `home/.local/share/dbus-1`, so that D-Bus starts the patched dunst as well.
- Floorp, VS Code, Discord and SpoofDPI settings: copy them from `home/` after you installed the programs. Put your user
  name in place of `USER`: `grep -rlw USER home system`. The folder `PROFILE` is your Floorp profile.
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
| Alt+1 … 9, with Shift | go to a tag, move the window there |
| Alt+J, Alt+K | next, previous window |
| Alt+H, Alt+L | narrower, wider main area |
| Alt+T, Alt+F, Alt+M | tiled, floating, one window at a time |
| Alt+Shift+Space | let one window float |
| Alt+N | do not disturb |
| Alt+Ctrl+L | lock |
| Alt+Shift+Q | log out |
| Super alone or with A, Super+N, Super+P | quick settings, notifications, power mode |
| Super+I | all settings in a large window; again to close it |
| three fingers on the touchpad: right, left, up, down (can be changed in quick settings) | next workspace, previous one, quick settings, notifications |
| four fingers on the touchpad: right, left, up, down | take the window along to the next workspace, the previous one, one window only, all windows again |
| Print | screenshot |

All of them are in `src/dwm/config.h` and `home/.local/bin/superkeys`. After a change of `config.h`, `src/dwm/build.sh install`
and then `dwm-restart` put the new dwm in the place of the running one; all windows stay open.

## Not included

- Passwords, keys, saved networks, addresses and serial numbers.
- Wallpapers and sounds, because they are not mine to share. Without other choices the effects use these sounds in `~/.config/dwm-desktop/sounds`:
  `Notificationrecieved.mp3`, `Soundleveltest.mp3`, `Usbdeviceconnected.mp3`, `Usbdevicedisconnected.mp3`,
  `Charging.mp3` and `NoCharging.mp3`. Put any sounds there, or add them on the Sound page of the settings, and choose one for each effect.
  Wallpapers added on the Wallpaper page are copied to `~/.config/dwm-desktop/wallpapers`.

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
- The theme Batman has the greys of [bedeaf/batman](https://github.com/bedeaf/batman): MIT, see `licenses/batman.txt`.
- xsecurelock and `src/lock-plain`, which is based on it: Apache 2.0, changed by me.
- xwinwrap: see `licenses/xwinwrap.txt`. snixembed: ISC.
- `system/etc/init.d/eudev`: the start script of the eudev package, LGPL 2.1 or later, changed by me.
- mate-polkit and its patch: LGPL 2. dunst patch: BSD 3-clause. urxvt patches: GPL 3.
- GTK theme: GPL 3, based on [Graphite](https://github.com/vinceliuice/Graphite-gtk-theme).
- Icons: LGPL 3, recoloured from KDE's Breeze.
- Mute LED, USB-C and VMD drivers, kernel config: GPL 2.
- Maple Mono: SIL OFL 1.1.
- Cursor: "Red and Black Cursor Set" by yeetboi, public domain. The drawings of the MapleStory glove belong to Nexon and
  are not in this repository; `src/cursor-maplestory/README.md` says where they come from.
- Fonts inside the GRUB theme: Maple Mono and GNU Unifont, SIL OFL 1.1.
