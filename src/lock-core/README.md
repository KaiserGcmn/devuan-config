# lock-core: source of /usr/local/bin/xsecurelock-power

The screen locker core: xsecurelock 1.9.0 (Debian 1.9.0-1, which has no patches of its own) plus two
patches. The helper programs (authproto_pam, saver_multiplex) stay those of the Debian package; the
screen and the password panel are in `../lock-plain/`.

| File | What it is |
|---|---|
| `1-power-buttons.patch` | the local changes, new file `power_button.h` and hooks in `main.c` |
| `2-button-size.patch` | buttons 120x32 instead of 240x54 |
| `build.sh` | `./build.sh` builds, `./build.sh install` also installs, `./build.sh check` compares with the lost build |
| `test.py` | `./test.py OLD NEW` does the same things in both and compares; only hidden displays, no PAM, nothing can restart the computer |

## What the patches change

- Restart and Shut down buttons at the bottom right of the primary monitor. The locker publishes them in the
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

Unpack the source, apply both patches, edit, and write the difference as `3-NAME.patch` (`build.sh` takes all
`*.patch` in order). Then `./build.sh` and `./test.py /usr/local/bin/xsecurelock-power ./xsecurelock-power`.

`dwm-lock` uses this program only while the installed xsecurelock package is exactly 1.9.0-1. After a new
version: check that the patches still fit, rebuild, test, then change `AUDITED_XSECURELOCK_VERSION` there.
