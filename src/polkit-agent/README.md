# The password window of polkit

Source of `/usr/local/libexec/polkit-mate-authentication-agent-1`, recovered on 2026-12-22 from the
installed program (its own source had been lost). It is mate-polkit 1.26.1 with one change:

- `no-session-manager.patch`: the original asks for the session manager of MATE or GNOME and prints
  "Failed to register client" when there is none, as under dwm. Now it looks first and does not start one.

The rebuilt program has the same instructions as the installed one. Only the order in which
one function stores two values differs; that is the compiler's choice. So the installed one was left in place.

`./build.sh` builds it here, `./build.sh install` also installs it (from the next login). Never install
`libpolkit-agent-1-dev` on this computer: it removes the elogind library of polkit. The script only
unpacks its headers in a temporary folder.

If this program is missing, dwm-services starts the one of the package mate-polkit
(`/usr/libexec/polkit-mate-authentication-agent-1`), which does the same apart from that message.
