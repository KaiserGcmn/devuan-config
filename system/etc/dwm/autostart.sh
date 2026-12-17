#!/bin/sh
# Things dwm does once at login. Helpers that stay running are listed in
# /etc/dwm/services.conf; dwm-services starts them and restarts any that ends.

# Bring back the power mode chosen in the panel or with Super+P
# (~/.local/bin/power-mode; TLP forgets it at a reboot).
if command -v power-mode >/dev/null 2>&1; then
    power-mode restore &
fi

# Warn if a Debian update replaced the local urxvt build (faint text, resize
# fix); the same check runs after every apt run.
if [ -x /usr/local/libexec/urxvt-local-check ]; then
    (sleep 5; /usr/local/libexec/urxvt-local-check) &
fi
