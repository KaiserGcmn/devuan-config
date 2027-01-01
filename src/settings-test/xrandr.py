#!/usr/bin/python3 -I
"""xrandr of a laptop with a second screen, for the tests: it keeps its state in ~/screens and changes nothing."""
import json
import os
import sys

FILE = os.path.join(os.environ['HOME'], 'screens')
FIRST = {
    'HDMI-1': {'edid': '00ffffffffffff0010ac', 'modes': {'1920x1080': ['60.00', '50.00'], '1280x720': ['60.00']},
               'on': False, 'mode': '1920x1080', 'rate': '60.00', 'pos': [0, 0], 'primary': False, 'ctm': [1, 0, 0, 0, 1, 0, 0, 0, 1]},
    'eDP-1': {'edid': '00ffffffffffff0009e5', 'modes': {'1920x1200': ['60.00', '48.00'], '1920x1080': ['59.93'], '1280x720': ['60.00']},
              'on': True, 'mode': '1920x1200', 'rate': '60.00', 'pos': [0, 0], 'primary': True, 'ctm': [1, 0, 0, 0, 1, 0, 0, 0, 1]},
}
try:
    with open(FILE) as f:
        state = json.load(f)
except FileNotFoundError:
    state = FIRST
size = lambda s: [int(n) for n in s['mode'].split('x')]
words, now, changed = sys.argv[1:], None, False
LOOKED = FILE + '-looked'       # like the X server: no EDID before the first full look at the screens
if '--current' not in words:
    open(LOOKED, 'w').close()
while words:
    word = words.pop(0)
    if word in ('--current', '--prop', '--verbose'):
        continue
    changed = True
    if word == '--output':
        now = state[words.pop(0)]
    elif word == '--off':
        now['on'] = now['primary'] = False
    elif word == '--auto':
        now['on'], now['mode'] = True, next(iter(now['modes']))
        now['rate'] = now['modes'][now['mode']][0]
    elif word == '--mode':
        now['on'], now['mode'] = True, words.pop(0)
        now['rate'] = now['modes'][now['mode']][0]
    elif word == '--rate':
        now['rate'] = words.pop(0)
        if now['rate'] not in now['modes'][now['mode']]:
            sys.exit('xrandr: cannot find mode')
    elif word == '--pos':
        now['pos'] = [int(n) for n in words.pop(0).split('x')]
    elif word == '--primary':
        for s in state.values():
            s['primary'] = s is now
    elif word in ('--right-of', '--left-of', '--above', '--same-as'):
        other = state[words.pop(0)]
        now['pos'] = {'--right-of': [size(other)[0], 0], '--same-as': [0, 0]}.get(word, [0, 0])
        if word in ('--left-of', '--above'):
            other['pos'] = [size(now)[0], 0] if word == '--left-of' else [0, size(now)[1]]
    elif word == '--set':
        name = words.pop(0)
        if name == 'CTM':
            now['ctm'] = [float(n) for n in words.pop(0).split(',')]
        else:
            assert name == 'Broadcast RGB'
            now['range'] = words.pop(0)
    elif word == '--rotate':
        now['turn'] = words.pop(0)
    else:
        sys.exit('xrandr: unrecognized option ' + word)
if changed:
    with open(FILE + '-new', 'w') as f:
        json.dump(state, f)
    os.replace(FILE + '-new', FILE)     # at once: a test may be reading it
    sys.exit()
print('Screen 0: minimum 320 x 200, current 1920 x 1200, maximum 16384 x 16384')
for name, s in state.items():
    turn = s.get('turn', 'normal')
    seen = 'x'.join(s['mode'].split('x')[::-1] if turn in ('left', 'right') else s['mode'].split('x'))
    place = ' %s+%d+%d%s' % (seen, *s['pos'], '' if turn == 'normal' else ' ' + turn) if s['on'] else ''
    print('%s connected%s%s (normal left inverted right x axis y axis) 302mm x 189mm' % (name, ' primary' * s['primary'], place))
    if os.path.exists(LOOKED):
        print('\tEDID: \n\t\t%s' % s['edid'])
    print('\tCTM: \t%s\n\tBroadcast RGB: %s' % (' '.join('%g' % n for n in s['ctm']), s.get('range', 'Automatic')))
    for mode, rates in s['modes'].items():
        print('   %-12s' % mode + ' '.join('%7s%s%s' % (r, '*' if s['on'] and (mode, r) == (s['mode'], s['rate']) else ' ',
                                                      '+' if r == rates[0] else ' ') for r in rates))
print('DP-1 disconnected (normal left inverted right x axis y axis)')
