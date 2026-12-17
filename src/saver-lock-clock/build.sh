#!/bin/sh
# Builds saver-lock-clock next to this script. Install (root):
#   install -m 755 saver-lock-clock /usr/local/libexec/saver-lock-clock
set -eu
cd "$(dirname "$0")"
gcc -O2 -Wall -Wextra -o saver-lock-clock saver-lock-clock.c \
    $(pkg-config --cflags --libs x11 cairo cairo-xlib pangocairo)
