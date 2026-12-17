# urxvt local build

Installed 2026-12-14 as `rxvt-unicode 9.31-3+b2.local1` (stock 9.31 plus the
two patches below; replaced the earlier `.faint1` build).

## sgr-faint.patch: SGR 2 (faint)

Stock rxvt-unicode 9.31 ignores SGR 2 (`//case 2: // low intensity` in
`src/command.C`), so dim text (hints in command-line programs, git and
others) showed at full brightness.
- SGR 2 sets a `faint` flag. The foreground is drawn as a copy of the
  selected colour blended 40 % over the cell background (kitty's default
  `dim_opacity` 0.4), placed in urxvt's hidden 24-bit colour cube
  (`map_rgb24_color`), so no new rendition bit is needed (all 32 are used).
- The undimmed colour is kept in `faint_fg`. Colour changes while faint are
  dimmed too; a background change re-dims against the new background.
- SGR 21/22 (normal intensity) and SGR 0/reset turn it off; DECSC/DECRC save
  and restore it.

## resize-top.patch: screen anchored at the top on resize

Stock `scr_reset` (`src/screen.C`) keeps the bottom row in place. Under dwm,
a terminal shrinks whenever another one opens, so the top lines (fastfetch)
went to the scrollback. A big shrink also moved the cursor off its line: bash
redrew the prompt on an empty screen, and after growing back the window
showed several prompts with gaps between them.
- Primary screen only. A shorter window first drops the blank rows below the
  cursor and the last written line. Lines go to the scrollback only when the
  content does not fit, and the cursor line always stays on screen.
- A taller window pulls lines back from the scrollback only when the screen
  is full, so shrink + grow is a round trip. Otherwise it gets blank rows at
  the bottom, taken from unused ring-buffer slots (or the oldest scrollback
  lines when the scrollback is full).
- The secondary screen (less, vim, ...) keeps the stock behaviour, since
  those programs redraw it anyway.

Rebuild after a Debian update of rxvt-unicode: see `build.sh`. `/usr/local/libexec/urxvt-local-check`
(apt Post-Invoke hook + dwm autostart) warns when that happens. Rollback:
`apt-get install --reinstall rxvt-unicode=<Debian version>`.
