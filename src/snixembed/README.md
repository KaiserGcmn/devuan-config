# snixembed

snixembed 0.3.3 (git.sr.ht/~steef/snixembed): shows StatusNotifierItem icons in the XEmbed
tray of dwm. Upstream's own description is in README.upstream.md.

    ./build.sh            build here
    ./build.sh install    build and install to /usr/local/bin (old one kept as ./previous)

A running snixembed keeps the old program: `dwm-services restart snixembed` starts the new one.

## Local changes

The installed program was not plain 0.3.3: it has local changes whose source was lost. They
were written again on 2026-12-22 from the installed binary (its debug information and
disassembly).

- `src/proxyicon.vala`: calls to an item do not block (2 s timeout, no activation by D-Bus);
  the menu is made on the first right click and shown once its entries have arrived (2 s at
  most; none for `/` and `/NO_DBUSMENU`); the menu has a group for the shortcuts of its entries,
  so that they are shown (libdbusmenu-gtk needs one from the program and logged "assertion
  'GTK_IS_ACCEL_GROUP (accel_group)' failed" three times for each such entry), and the shown
  shortcut follows the program; an icon that vanishes is closed properly; the
  tray title is the item's title, else its id, else "Application"; "image-missing" until the
  icon loads; pixmaps are checked (at most 1024x1024, data of the right size) and converted
  in a copy.
- `src/proxyserver.vala`: the old icon is closed when an item vanishes or registers again.
- `src/statusnotifieritem.vala`: one icon update at a time (a later NewIcon gives one more
  round); if a property cannot be read the cached one is kept and the error logged once.
- `version.vala`: `0.3.3-local2`.

Some lines of these files carry line numbers into the log messages (`proxyicon.vala:24`,
`:148`, `statusnotifieritem.vala:120`); moving them changes only that number.

build.sh passes the flags of dpkg-buildflags (-O2, hardening, immediate binding) and strips
the program. Do not run `make clean`: it deletes `version.vala`.
