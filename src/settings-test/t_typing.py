"""The key for signs, Num Lock, keys one after the other and the number pad that moves the pointer, as the X server does them."""
import ctypes as C
import re
import time

import room

r = room.Room(310)
x, test = C.CDLL('libX11.so.6'), C.CDLL('libXtst.so.6')
x.XOpenDisplay.restype, x.XOpenDisplay.argtypes, x.XFlush.argtypes = C.c_void_p, [C.c_char_p], [C.c_void_p]
test.XTestFakeKeyEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
display = x.XOpenDisplay(r.env['DISPLAY'].encode())
SHIFT, MENU, A, B, E, QUOTE = 50, 135, 38, 56, 26, 11       # places on the keyboard; with Shift the 2 is the ' of Turkish Q
options = lambda: r.do('setxkbmap', '-query').stdout.partition('options:')[2].split('\n')[0].strip().split(',')
lamp = lambda name: re.search(name + r' Lock:\s+on', r.do('xset', 'q').stdout) is not None
FIELD = 'Try the keys here'


def typed(*keys):
    """What these keys write into the field. (xdotool puts something of its own between two keys.)"""
    r.press('entry', FIELD)
    r.do('xdotool', 'key', 'ctrl+a', 'key', 'BackSpace')
    time.sleep(0.1)
    for key in keys:
        for code, down in ((abs(key), key > 0),) if isinstance(key, float) else ((key, True), (key, False)):
            test.XTestFakeKeyEvent(display, int(code), down, 0)
            x.XFlush(display)
            time.sleep(0.03)
    time.sleep(0.15)
    return r.value('entry', FIELD)


def pointer():
    return [int(v) for v in re.findall(r'[xy]:(\d+)', r.do('xdotool', 'getmouselocation').stdout)]


try:
    superkeys = r.start([room.LIB + '/bin/superkeys'], stderr=r.errors)
    r.page('keyboard')
    r.press('button', 'Menu')
    r.say(r.until(lambda: 'compose:menu' in options()), 'the menu key writes signs: %s' % options())
    r.press('button', 'Esc')
    r.say(r.until(lambda: {'compose:menu', 'caps:escape'} <= set(options())), 'and Caps Lock is Esc beside it: %s' % options())
    got = typed(MENU, float(SHIFT), QUOTE, -float(SHIFT), E)
    r.say(got == 'é', "Menu, ' and e: %s" % got)
    r.press('button', 'None')
    r.press('button', 'Caps Lock')
    r.say(r.until(lambda: not {'compose:menu', 'caps:escape'} & set(options())) and r.chosen() == {}, 'both as before: %s' % r.chosen())

    r.press('switch', 'Num Lock from the start')
    r.say(r.until(lambda: lamp('Num')) and r.chosen() == {'key_num': True}, 'Num Lock is on')
    r.press('switch', 'Num Lock from the start')
    r.say(r.until(lambda: not lamp('Num')) and r.chosen() == {}, 'and off')

    r.press('switch', 'Keys one after the other')
    r.until(lambda: r.chosen() == {'key_sticky': True})
    time.sleep(0.2)
    got = typed(SHIFT, A, B)
    r.say(got == 'Ab', 'Shift waits for one key, also after a shortcut with two keys: %s' % got)
    r.do('setxkbmap', 'us')
    time.sleep(0.6)
    r.press('button', 'Esc')
    time.sleep(0.4)
    got = typed(SHIFT, A, B)
    r.say(got == 'Ab', 'also after another setting of the keys: %s' % got)
    r.press('button', 'Caps Lock')
    r.press('switch', 'Keys one after the other')
    r.until(lambda: r.chosen() == {})
    time.sleep(0.2)
    got = typed(SHIFT, A, B)
    r.say(got == 'ab', 'no longer: %s' % got)

    r.press('switch', 'Number pad moves the pointer')
    r.until(lambda: r.chosen() == {'key_pointer': True})
    time.sleep(0.2)
    r.do('xdotool', 'mousemove', '900', '600')
    for _ in range(3):
        r.do('xdotool', 'keydown', '80', 'sleep', '0.05', 'keyup', '80')
    x, y = pointer()
    r.say(x == 900 and y < 600, 'the 8 of the number pad moves the pointer up: %d, %d' % (x, y))
    r.press('switch', 'Number pad moves the pointer')
    r.until(lambda: r.chosen() == {})
    time.sleep(0.2)
    r.do('xdotool', 'mousemove', '900', '600')
    r.do('xdotool', 'keydown', '80', 'sleep', '0.05', 'keyup', '80')
    r.say(pointer() == [900, 600], 'and no longer')
    r.picture('typing')
finally:
    r.close()
