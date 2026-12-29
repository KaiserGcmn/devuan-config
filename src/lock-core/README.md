# lock-core: source of /usr/local/bin/xsecurelock-power

The screen locker core: xsecurelock 1.9.0 (Debian 1.9.0-1, which has no patches of its own) plus four
patches. The helper programs (authproto_pam, saver_multiplex) stay those of the Debian package; the
screen and the password panel are in `../lock-plain/`.

| File | What it is |
|---|---|
| `1-power-buttons.patch` | the local changes, new file `power_button.h` and hooks in `main.c` |
| `2-button-size.patch` | buttons 120x32 instead of 240x54 |
| `3-column.patch` | buttons at the bottom left, in the column of the lock screen |
| `4-button-icons.patch` | buttons 144 wide, room for a symbol before the label |
| `build.sh` | `./build.sh` builds, `./build.sh install` also installs, `./build.sh check` compares with the lost build |
| `test.py` | `./test.py OLD NEW` does the same things in both and compares; only hidden displays, no PAM, nothing can restart the computer |
| `test-start.py` | `./test-start.py [DWM-LOCK]` does the screen really lock while a menu, dmenu or another program holds the keyboard; 15 s, hidden displays 140 to 148, so only one run at a time |
| `test-black.py` | `./test-black.py [PANEL SAVER [DWM-LOCK]]` Ultra saver comes and goes on a locked screen, with and without the panel; 20 s, hidden display 176 |
| `test-keys.py` | `./test-keys.py [SUPERKEYS]` Ctrl+Alt+L with and without an open menu, up to the locked screen; not together with the other two |
| `test-login.py` | `./test-login.py [LOGIN-UI]` the login screen (`/usr/local/libexec/greetd/login-ui`): is any letter lost when typing right after a wrong password |
| `test-layout.py` | `./test-layout.py [LOGIN-UI [FOLDER]]` its list of keyboard layouts (F9): every key as in a cage that started with that layout |

## The program that starts it: /usr/local/libexec/dwm-lock

XSecureLock gives up after a second when another program holds the keyboard or the mouse. An open menu and
dmenu do that, and the screen stayed open without a word (found and fixed 2026-12-23). `dwm-lock` now stays
until the screen is unlocked: it closes the menu (Escape through XTest, dmenu also with pkill), starts the
locker again when it fails or crashes, takes the grab by force from normal windows, uses the packaged locker
after three failed starts, and shows a critical notification after the second failure.
From a text console `pkill -TERM xsecurelock` ends a lock.
It names the file `~/.local/state/power-mode-ultra` in `LOCK_BLACK_FILE`. power-mode keeps that file while Ultra
saver is on, and the screen and the panel in `../lock-plain/` watch it (inotify): black without picture, animation and
glass as long as it is there, also when it comes or goes on a locked screen (`LockWatchBlack` in `lock_common.h`).
It waits for the menu only as long as needed (0.2 s in all). While the key of the shortcut is down dwm holds
the keyboard, so the lock comes when it is let go.

dwm does not get Ctrl+Alt+L while a menu is open. `~/.local/bin/superkeys` sees the key even then (XInput2 raw
events) and asks for the lock if dwm did not.

## After a wrong password

PAM waits about half a second (`pam_faildelay` 0.5 s, `pam_unix nodelay` in `/etc/pam.d/dwm-fingerprint`; the
longest request counts, so `common-auth` with its 2 s cannot be included there). The panel then stays, says
"Wrong password" until the next key and asks again at once; upstream it closes and the next keys are lost.
Keys typed while the password is checked are dropped. If the helper crashes, the panel closes and starts afresh.
To test another build of the panel or the screen: `LOCK_PANEL=/path/auth_x11_plain LOCK_SAVER=/path/saver-lock-plain
./test.py OLD NEW`.

## What the patches change

- Restart and Shut down buttons at the bottom left of the primary monitor, at both edges of the column (72 px from the left, 45 px from the bottom,
  128 px between them; below each other with 4 px on a screen narrower than 548 px). The locker publishes them in the
  root property `_SKYNET_POWER_UI` (count, x, y, width, height, gap, horizontal, pressed+1, status 0,
  status 1, hover+1); the saver draws them and sets `_SKYNET_POWER_UI_SHOWN` to 1. Both names are a
  protocol with `../lock-plain/saver-lock-plain.c`: do not rename them.
- A click counts only if it is pressed and released on the same button, the password panel is up, the
  screen was not dark and SHOWN is 1. Events from XSendEvent do not count.
- F11 restarts and F12 shuts down, with or without the panel, but not while the screen is dark.
- The action is `/usr/bin/loginctl --no-ask-password reboot|poweroff`. `XSECURELOCK_POWER_TEST=1` only logs it.
- The mouse pointer is visible while the password panel is up.
- `XSECURELOCK_BLANK_WHILE_AUTH=1`: the screen also goes dark while the panel is up.
  `XSECURELOCK_FPRINT_TIMEOUT` (0 to 60 s) is added to the first wait.
- A key that wakes a dark screen is not passed on to the password.

## Where the source came from

The patch was lost with the old repository. On 2026-12-22 it was rebuilt from the debug information in the
binary. `1-power-buttons.patch` with the old options gives `../lock-plain/rollback/xsecurelock-power` back
byte for byte (`./build.sh check`, needs the same gcc 14.2.0-19 and binutils 2.44). Only the comments are new.

Differences between this build and the byte-patched one it replaces:

- linked with `-z now`, like the Debian package; the old one was not
- the button window is created as 244x32, not 492x54; it gets its real size before it is shown, in both
- one padding instruction less in `PowerButtonAt`

## To change something

Unpack the source, apply the patches, edit, and write the difference as `4-NAME.patch` (`build.sh` takes all
`*.patch` in order). Then `./build.sh` and `./test.py /usr/local/bin/xsecurelock-power ./xsecurelock-power`.

`dwm-lock` uses this program only while the installed xsecurelock package is exactly 1.9.0-1. After a new
version: check that the patches still fit, rebuild, test, then change `AUDITED_XSECURELOCK_VERSION` there.
