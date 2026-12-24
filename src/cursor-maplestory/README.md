# Cursor theme maplestory (2026-12-23)

The white glove of MapleStory as mouse pointer, like the Mouse X skin "MapleStory Cursors" by
Xyprec (centerpointgaming.com/cursors/maplestory-cursors), which needs a Windows program.

The drawings belong to the game (Nexon) and are not in this folder. `build.py` fetches them
from fixed addresses and checks their SHA-256:

- github.com/zaytri/maplestory-cursors: the hand, the click, grab, the coin, the lock, the
  magnifying glass and the green resize pointers
- "Original MapleStory" by Bubblez (rw-designer.com/cursor-set/original-maplestory-white,
  copy at github.com/MapleStory-Archive/maplestory-cursors): help, pencil, plus, arrow, text
- "Iconic Maplestory" by Kiara (rw-designer.com/cursor-set/maplestory-original): the bubble

If there is a folder `art/` with the files (NAME.cur or NAME.ani, names as in `ART`), it is used
instead. Do not publish it.

## Build and install

`./install.sh desktop maple-pointer` of devuan-config does all of it for one user, in
`~/.icons/maplestory`. By hand: `python3 -I build.py <out>/maplestory`, then copy the result to
`~/.icons/`, or to `/usr/share/icons/` (root:root) for all users and the login screen. It needs
`xcursorgen` (x11-apps), PIL and `../cursor-red-and-black/wincur.py`.

The names (the same 181), the sizes and the places where a theme is set are described in
`../cursor-red-and-black/README.md`. `URxvt.pointerColor` is #ffffff and `pointerColor2`
#000000, the colours of the text pointer. Running programs get the theme with
`DISPLAY=:0 python3 -I ../cursor-red-and-black/live-apply.py maplestory` if it is in
`/usr/share/icons`; programs that go by `XCURSOR_THEME` after the next login.

## Back to red-and-black

Put `red-and-black` into the files of that list and `URxvt.pointerColor` back to #ff0000. If
the theme was set for all users: the name in `/usr/share/glib-2.0/schemas/90_*cursor*` too, then
`glib-compile-schemas /usr/share/glib-2.0/schemas` and
`update-alternatives --set x-cursor-theme /usr/share/icons/red-and-black/cursor.theme`.
