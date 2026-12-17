#!/usr/bin/python3 -I
"""Shrink the lock screen power buttons in xsecurelock-power to the size of
the login screen's text buttons (Restart / Shut down).

Each button was 240x54 with a 12 px gap and 28 px margins; now 120x32 with a
4 px gap, 28 px from the right and 24 px from the bottom (as login-ui; wide
enough for the key hint, "Shut down  F12"). The
locker only places the buttons and hit-tests clicks; saver-lock-plain draws
them from the published geometry.

usage: patch_power_buttons.py INPUT OUTPUT
"""
import hashlib
import sys

# file offset: (old bytes, new bytes, meaning)
PATCHES = [
    (0x62b6, 'ef', '77', 'PowerButtonAt: width - 1 (239 -> 119)'),
    (0x62da, '35', '1f', 'PowerButtonAt: height - 1 (53 -> 31)'),
    (0x63ad, 'f0', '78', 'PowerButtonPublish: width (240 -> 120)'),
    (0x63c2, '36', '20', 'PowerButtonPublish: height (54 -> 32)'),
    (0x63d7, '0c', '04', 'PowerButtonPublish: gap (12 -> 4)'),
    (0x652c, '36', '20', 'PowerButtonPlace, side by side: block height (54 -> 32)'),
    (0x6531, 'ec01', 'f400', 'side by side: block width (492 -> 244)'),
    (0x6536, 'fc', '7c', 'side by side: second button x (252 -> 124)'),
    (0x6543, '36', '20', 'side by side: window height (54 -> 32)'),
    (0x6549, 'ec01', 'f400', 'side by side: window width (492 -> 244)'),
    (0x655c, 'e4', 'e8', 'bottom margin (28 -> 24)'),
    (0x65e1, '78', '44', 'stacked: block height (120 -> 68)'),
    (0x65e6, 'f0', '78', 'stacked: block width (240 -> 120)'),
    (0x65f0, '78', '44', 'stacked: window height (120 -> 68)'),
    (0x65f6, 'f0', '78', 'stacked: window width (240 -> 120)'),
    (0x65fb, '42', '24', 'stacked: second button y (66 -> 36)'),
]

src, dst = sys.argv[1], sys.argv[2]
data = bytearray(open(src, 'rb').read())
for off, old, new, what in PATCHES:
    old_b, new_b = bytes.fromhex(old), bytes.fromhex(new)
    have = bytes(data[off:off + len(old_b)])
    if have != old_b:
        sys.exit(f'{src}: unexpected bytes at {off:#x}: {have.hex()} (want {old}); {what}')
    data[off:off + len(old_b)] = new_b
open(dst, 'wb').write(data)
print('in ', hashlib.sha256(open(src, 'rb').read()).hexdigest())
print('out', hashlib.sha256(bytes(data)).hexdigest())
