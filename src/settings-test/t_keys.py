"""The layout of the keys and Caps Lock, with the real dwm and superkeys: the shortcuts move along with their letters."""
import ctypes as C
import os
import re
import subprocess
import time

import room

r = room.Room(275)
x = C.CDLL('libX11.so.6')
x.XOpenDisplay.restype, x.XOpenDisplay.argtypes = C.c_void_p, [C.c_char_p]
x.XGetKeyboardMapping.restype, x.XGetKeyboardMapping.argtypes = C.POINTER(C.c_ulong), [C.c_void_p, C.c_ubyte, C.c_int, C.POINTER(C.c_int)]
x.XKeysymToString.restype, x.XKeysymToString.argtypes = C.c_char_p, [C.c_ulong]
x.XCloseDisplay.argtypes = [C.c_void_p]
query = lambda: dict(re.findall(r'(\w+):\s+(\S+)', r.do('setxkbmap', '-query').stdout))
repeat = lambda: re.search(r'delay:\s+(\d+)\s+repeat rate:\s+(\d+)', r.do('xset', 'q').stdout).groups()
caps_on = lambda: 'Caps Lock:   on' in r.do('xset', 'q').stdout
tags = lambda: int(re.search(r'= (\d+)', r.do('xprop', '-root', '_DWM_RECOVER').stdout)[1])
LOGIN_SCREEN = os.environ.get('LOGIN_SCREEN') or '/usr/local/libexec/greetd/login-screen'


def first_places():
    """The first letter on every key: {name: keycode}. dwm looks only there."""
    d, each = x.XOpenDisplay(r.env['DISPLAY'].encode()), C.c_int()
    found = x.XGetKeyboardMapping(d, 8, 248, each)
    places = {}
    for i in range(248):
        name = x.XKeysymToString(found[i * each.value])
        places.setdefault(name.decode() if name else '', 8 + i)
    x.XCloseDisplay(d)
    return places


class AddMaster(C.Structure):
    _fields_ = [('type', C.c_int), ('name', C.c_char_p), ('send_core', C.c_int), ('enable', C.c_int), ('pad', C.c_long * 2)]


def new_keyboard():
    xi, d, two = C.CDLL('libXi.so.6'), x.XOpenDisplay(r.env['DISPLAY'].encode()), [C.c_int(2), C.c_int(4)]
    xi.XIQueryVersion(C.c_void_p(d), *map(C.byref, two))
    xi.XIChangeHierarchy(C.c_void_p(d), C.byref(AddMaster(1, b'another', 0, 1)), 1)
    x.XSync(C.c_void_p(d), 0)
    x.XCloseDisplay(d)


def code_opens(code):
    """Super and this key open the settings window, which was closed."""
    r.do('xdotool', 'keydown', 'super', 'key', str(code), 'keyup', 'super')
    there = r.until(lambda: r.windows('settings'), 3)
    if there:
        time.sleep(0.4)
        r.do('xdotool', 'keydown', 'super', 'key', str(code), 'keyup', 'super')
        r.until(lambda: not r.windows('settings'), 3)
    return bool(there)


try:
    from importlib.machinery import SourceFileLoader
    room.sys.path.insert(0, room.LIB + '/lib')
    layout = SourceFileLoader('layout', room.LIB + '/lib/bar_panels/layout.py').load_module()
    everything = layout.everything()
    r.say(len(everything) > 400 and all(layout.valid(name) for name in everything) and {name for name, _ in layout.LAYOUTS} <= set(everything),
          '%d layouts and variants are known' % len(everything))
    r.say(layout.search('bepo')[0] == ('fr(bepo)', 'French (BEPO)') and layout.search('turkish f')[0] == ('tr(f)', 'Turkish F') and
          layout.search('zzz') == layout.search(' ') == [], 'the search finds them')
    r.say(layout.label('us,ru') == 'English US, Russian' and layout.label('fr,tr(bepo,f)') == 'French (BEPO), Turkish F', 'names of several')
    r.say([layout.cannot_type(name) for name in ('fr', 'cz', 'tr(f)', 'jp')] == [''] * 4 and len(layout.cannot_type('ru')) == 26, 'which one cannot type a password')
    for text, wanted in (('XKBLAYOUT="tr"\nXKBVARIANT=""\n', 'tr'), ("XKBLAYOUT='tr'\nXKBVARIANT=f # mine\n", 'tr(f)'), ('XKBLAYOUT="us,ru"\nXKBVARIANT=","\n', 'us,ru'), ('', 'us')):
        with open(r.home + '/system-keyboard', 'w') as f:
            f.write(text)
        layout.SYSTEM = r.home + '/system-keyboard'
        r.say(layout.usual() == wanted, 'the layout of the system: %s' % layout.usual())
    with open(r.home + '/system-keyboard', 'w') as f:
        f.write('XKBLAYOUT="us"\nXKBOPTIONS="caps:shift,compose:ralt"\n')
    r.say(layout.command('', 'lock')[-4:] == ['-option', 'caps:shift', '-option', 'compose:ralt'] and
          layout.command('de', 'ctrl')[-4:] == ['-option', 'compose:ralt', '-option', 'ctrl:nocaps'], 'the options of the system stay, only one says what Caps Lock does')
    layout.SYSTEM = '/etc/default/keyboard'

    # ---- in the window
    usual = layout.usual()
    r.do(*layout.command('', 'lock'))
    r.do('xset', 'r', 'rate', '400', '40')
    at_first = query()
    keys = r.program('superkeys')
    time.sleep(0.5)
    old_i = first_places()['i']
    r.say(code_opens(old_i), 'Super+I opens the settings (key %d)' % old_i)
    p = r.page('keyboard')
    r.press('row', 'Layout')
    r.picture('layout')
    r.press('button', 'English US')
    r.say(r.until(lambda: query()['layout'] == 'us') and r.chosen() == {'key_layout': 'us'}, 'English, at once')
    r.say(r.shows('Type your password with this layout'), 'it tells what the lock screen does')
    r.say(repeat() == ('400', '40'), 'the key repeat stays: %s %s' % repeat())
    r.press('entry', 'Try the keys here')
    r.do('xdotool', 'key', '34', '47')              # the keys right of P and of L
    r.picture('typed')
    r.do('xdotool', 'key', 'ctrl+a', 'ctrl+x')
    r.key('Escape')
    r.until(lambda: p.poll() is not None)

    new_i = first_places()['i']
    r.say(new_i != old_i and code_opens(new_i), 'Super+I moved along with its letter: key %d -> %d' % (old_i, new_i))
    r.say(not code_opens(old_i), 'and the old key is free')
    for number in (3, 1):
        r.do('xdotool', 'key', 'alt+%d' % number)
        r.say(r.until(lambda: tags() == 1 << number - 1, 2), 'dwm: Alt+%d' % number)

    # ---- any other layout
    p = r.page('keyboard')
    r.press('row', 'Layout')
    r.press('entry', 'Search all layouts')
    r.do('xdotool', 'type', 'russia')
    r.press('button', 'Russian')
    r.say(r.shows('Russian has no Latin letters') and query()['layout'] == 'us', 'one that cannot type a password is refused')
    r.press('entry', 'Search all layouts')
    r.do('xdotool', 'type', 'bepo')
    r.say(r.shows('French (BEPO, AFNOR)') and not [t for t in r.texts() if 'Latin letters' in t], 'the search')
    r.picture('search')
    r.press('button', 'French (BEPO)')
    r.say(r.until(lambda: (query()['layout'], query().get('variant')) == ('fr', 'bepo')) and r.chosen() == {'key_layout': 'fr(bepo)'}, 'any layout')
    r.press('row', 'Layout')
    r.say(r.shows('French (BEPO)') and 'French' in r.texts(), 'it is among the usual ones then')
    r.press('button', 'French')
    r.until(lambda: query().get('variant') is None)
    r.key('Escape')
    r.until(lambda: p.poll() is not None)
    r.say(first_places().get('i') == 31 and code_opens(31), 'French: Super+I')
    r.do('setxkbmap', 'ru')
    time.sleep(0.3)
    r.say('i' not in first_places() and code_opens(31), 'Russian, set by hand: Super+I where a US keyboard has it')
    p = r.page('keyboard')
    r.press('row', 'Layout')
    r.press('button', 'English US')
    r.until(lambda: query()['layout'] == 'us')
    r.key('Escape')
    r.until(lambda: p.poll() is not None)

    # ---- the login screen
    told = lambda: r.read('keyboard')
    p = r.page('keyboard')
    r.say(told() == 'us\n' and r.shows('Login screen too') and r.shows('lock screen and the login screen'), 'the login screen follows by itself: %r' % told())
    r.press('switch', 'Login screen too')
    r.say(r.until(lambda: not os.path.exists(r.home + '/keyboard')) and r.chosen() == {'key_layout': 'us', 'key_login': False} and
          not r.shows('lock screen and the login screen'), 'unless it is told not to')
    r.press('switch', 'Login screen too')
    r.say(r.until(lambda: told() == 'us\n') and r.chosen() == {'key_layout': 'us'}, 'and again')
    r.picture('login')
    r.press('row', 'Layout')
    r.press('button', 'Turkish F')
    r.say(r.until(lambda: told() == 'tr f\n') and query().get('variant') == 'f', 'another layout there too: %r' % told())
    r.press('row', 'Layout')
    r.press('button', dict(layout.offered())[usual])
    r.say(r.until(lambda: not os.path.exists(r.home + '/keyboard')) and r.chosen() == {} and r.until(lambda: 'Login screen too' not in r.texts()),
          'with the layout of the system there is nothing to follow')
    r.press('row', 'Layout')
    r.press('button', 'English US')
    r.until(lambda: query()['layout'] == 'us')
    r.key('Escape')
    r.until(lambda: p.poll() is not None)

    # ---- Caps Lock
    p = r.page('keyboard')
    r.do('xdotool', 'key', '66')
    r.say(r.until(caps_on, 1), 'Caps Lock is on')
    r.press('button', 'Esc')
    r.say(r.until(lambda: query().get('options') == 'caps:escape') and not caps_on(), 'now it is Esc, and it did not stay on')
    r.press('button', 'Ctrl')
    r.say(r.until(lambda: query().get('options') == 'ctrl:nocaps') and first_places().get('Control_L') == 37 and query()['layout'] == 'us', 'Ctrl')
    r.press('button', 'Nothing')
    r.say(r.until(lambda: query().get('options') == 'caps:none'), 'nothing')
    r.press('button', 'Esc')
    r.until(lambda: query().get('options') == 'caps:escape')
    r.do('xdotool', 'key', '66')
    r.say(r.until(lambda: p.poll() is not None), 'as Esc it closes the window')

    # ---- a keyboard that is plugged in, and the next session
    r.do(*layout.command('', 'lock'))
    new_keyboard()
    r.say(r.until(lambda: query()['layout'] == 'us' and query().get('options') == 'caps:escape', 3), 'a new keyboard gets it too')
    keys.terminate()
    keys.wait(5)
    r.do(*layout.command('', 'lock'))
    r.program('superkeys')
    r.say(r.until(lambda: query()['layout'] == 'us' and query().get('options') == 'caps:escape', 3), 'and the next session')
    r.say(r.until(lambda: code_opens(new_i), 4), 'with Super+I in the right place')

    r.page('keyboard')
    r.press('row', 'Layout')
    r.press('button', dict(layout.offered())[usual])
    r.say(r.until(lambda: query()['layout'] == at_first['layout']) and r.chosen() == {'key_caps': 'escape'} and
          'Type your password' not in ' '.join(r.texts()), 'back to the layout of the system')
    r.press('button', 'Back to the defaults')
    r.say(r.until(lambda: query() == at_first) and r.chosen() == {}, 'and all defaults: %s' % query())

    # ---- the script of the login screen, in a cage that nobody sees
    with open(LOGIN_SCREEN) as f:
        script = f.read()
    seen, file = r.home + '/seen', r.home + '/login-keyboard'
    parts = {'/usr/local/share/login-screen/keyboard': file, '/usr/local/libexec/greetd/login-ui': r.home + '/ui',
             'exec /usr/local/libexec/greetd/tuigreet-capslock': 'exec true', 'logger ': ': '}
    r.say(all(part in script for part in parts), 'the script has all its parts')
    for part, other in parts.items():
        script = script.replace(part, other)
    with open(r.home + '/login-screen', 'w') as f:
        f.write(script)

    def ui(status):
        with open(r.home + '/ui', 'w') as f:
            f.write('#!/bin/sh\necho "$XKB_DEFAULT_LAYOUT $XKB_DEFAULT_VARIANT" >>%s\nexit $((%s))\n' % (seen, status))
        os.chmod(r.home + '/ui', 0o755)

    def login(line):
        with open(file, 'wb') as f:
            f.write(line)
        open(seen, 'w').close()
        subprocess.run(['sh', r.home + '/login-screen'], timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env={'HOME': r.home, 'WLR_BACKENDS': 'headless', 'WLR_LIBINPUT_NO_DEVICES': '1', 'WLR_RENDERER': 'pixman'})
        return r.read('seen').splitlines()
    ui('0')
    of_system = ['%s %s' % (layout.system().get('XKBLAYOUT') or 'us', layout.system().get('XKBVARIANT') or '')]
    good = True
    for name, _ in layout.LAYOUTS:
        words = name.rstrip(')').split('(')
        got = login((' '.join(words) + '\n').encode())
        if got != [' '.join((words + [''])[:2])]:
            good = False
            print(name, got)
    r.say(good, 'the login screen gets every layout that is offered')
    lines = {name: ' '.join(name.rstrip(')').split('(')) for name in everything}
    check = re.search(r'(?s)\nother_layout\(\) \{.*?\n\}\n', script)[0]
    done = subprocess.run(['sh', '-c', check + 'while read -r line; do echo "$line" >%s; other_layout || echo "$line"; done' % file],
                          input='\n'.join(lines.values()) + '\n', capture_output=True, text=True).stdout.split('\n')[:-1]
    r.say(not done, 'and takes all %d: %s' % (len(lines), done[:8]))
    wrong = {}
    for line in (b'', b'\n', b'us', b'zz\n', b'tr nothing\n', b'us; touch %s/ran\n' % r.home.encode(), b'$(touch %s/ran)\n' % r.home.encode(),
                 b'../symbols/us\n', b'/etc/passwd\n', b'us intl more\n', b'US\n', b'tr .*\n', b'\xff\xfe\x00\n', b'-f\n', b'us -v\n'):
        got = login(line)
        if got != of_system:
            wrong[line] = got
    r.say(not wrong and not os.path.exists(r.home + '/ran'), 'anything else leaves the layout of the system: %s' % wrong)
    ui('$(wc -l <%s) < 2' % seen)
    r.say(login(b'us\n') == ['us ', *of_system], 'if it does not start with it, the second attempt has that of the system')
finally:
    r.close()
