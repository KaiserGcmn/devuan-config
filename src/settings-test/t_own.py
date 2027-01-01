"""A prompt of one's own on the Terminal page: written, put together with the buttons, or pasted from elsewhere; a real bash
shows what the page shows. t_prompt.py tries the parts."""
import os
import re
import subprocess
import time

import room

r = room.Room(301)
FOLDER = r.home + '/Documents/projects/website/src/pages'
ASK = '''
import sys
sys.path.insert(0, %r)
from bar_panels import desktop, own_prompt
print(''.join(piece[0] for piece in own_prompt.example(desktop.load())), end='')
''' % (room.LIB + '/lib')
CLIPBOARD = '''
import sys
import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gtk
Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(sys.argv[1], -1)
Gtk.main()
'''
plain = lambda text: re.sub(r'\x1b\][^\x07]*\x07|\x1b\[[\d;]*m|[\x01\x02\r]', '', text)
conf = lambda: r.read('.config/bash-prompt.conf')
own = lambda: r.chosen().get('prompt_own')
example = lambda: subprocess.run(['/usr/bin/python3', '-c', ASK], env=r.env, capture_output=True, text=True).stdout


def bash(before='true', term='rxvt-unicode-256color'):
    done = subprocess.run(['bash', '--norc', '--noprofile', '-i', '-c', '. ~/.bashrc; %s; __ps1_prompt; printf %%s "${PS1@P}"' % before], cwd=FOLDER,
                          env=dict(r.env, TERM=term), stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return done.stdout


def write(text):
    """Into the field, in place of what is there."""
    r.press('entry', 'Your prompt')
    r.key('ctrl+a')
    r.do('xdotool', 'type', '--delay', '4', text)
    time.sleep(0.3)


def paste(text):
    owner = r.start(['/usr/bin/python3', '-c', CLIPBOARD, text], env=r.env)
    time.sleep(0.5)
    r.press('entry', 'Your prompt')
    r.key('ctrl+a')
    r.key('ctrl+v')
    time.sleep(0.3)
    owner.terminate()


try:
    os.makedirs(FOLDER)
    git = lambda *words: subprocess.run(['git', '-c', 'user.name=x', '-c', 'user.email=x@x', *words], cwd=FOLDER, env=r.env, capture_output=True)
    git('init', '-q', '-b', 'main')
    git('commit', '-q', '--allow-empty', '-m', 'x')
    r.write('.config/desktop.json', {'prompt_greeting': False})
    with open(r.config + '/bash-prompt.conf', 'w') as f:
        f.write('quiet\n')
    parts = bash()
    r.page('terminal')
    r.press('button', 'My own')
    r.say(r.until(lambda: own() == '{date}/{time}/{user}/{host}/{flag} {folder}{git} {mark} '), 'it starts with the parts: %s' % own())
    # without the date and the time, as a minute can begin meanwhile
    r.say(plain(bash()).split('/', 2)[2] == plain(parts).split('/', 2)[2] == example().split('/', 2)[2], 'and looks the same: %r' % plain(bash()))
    r.picture('own')
    write('ben@{host} {folder} ')
    r.say(own().startswith('{date}') and r.shows('ben@'), 'what is written is shown, and not used before it is asked for')
    r.press('button', 'Mark')
    r.do('xdotool', 'type', ' ')
    r.key('Return')
    r.say(r.until(lambda: own() == 'ben@{host} {folder} {mark} '), 'a button writes its part where the cursor is: %r' % own())
    r.say(plain(bash()) == example() and re.fullmatch(r'ben@\S+ ~/\.\.\./projects/website/src/pages ❯ ', example()), 'bash has it: %r' % plain(bash()))
    r.say('(main)' not in bash() and '(' not in example(), 'no branch without its part')
    r.press('button', 'λ')
    r.press('button', 'Last 2')
    r.say(r.until(lambda: example().endswith('~/.../src/pages λ ')) and plain(bash()) == example(), 'mark and folders are those that are chosen: %r' % example())
    r.press('switch', 'Red mark after an error')
    r.say(r.until(lambda: r.chosen().get('prompt_red')) and '229;100;110' in bash('false') and '229;100;110' not in bash(), 'and it is red after an error')
    write('{red}X {#12ab34}[$?] {bold}\\w\\n$ ')
    r.press('button', 'Use')
    r.say(r.until(lambda: own() == '{red}X {#12ab34}[$?] {bold}\\w\\n$ ') and plain(bash('(exit 7)')).startswith('X [7] ~/.../src/pages\n$'), 'colours, bash\'s own words, a new line: %r' % plain(bash('(exit 7)')))
    r.say('\x1b[0;31m' in bash() and '18;171;52' in bash() and bash().endswith('\x1b[0m\x02'), 'the colours are there, and end before the command')
    r.picture('own-2')

    # ---- from elsewhere
    line = r"PS1='${debian_chroot:+($debian_chroot)}\[\033[01;32m\]\u@\h\[\033[00m\]:\[\033[01;34m\]\w\[\033[00m\]\$ '"
    paste('# the prompt\nexport ' + line + '\nalias ll="ls -l"\n')
    r.key('Return')
    r.say(r.until(lambda: own() == line[5:-1]), 'only the prompt of a whole ~/.bashrc: %r' % own())
    r.say(re.fullmatch(r'\S+@\S+:~/\.\.\./src/pages\$ ', plain(bash())) and plain(bash()) == example(), 'it looks as there: %r' % example())
    paste('PS1="$(touch hacked; echo run) `touch hacked2` \\u "')
    time.sleep(0.5)
    seen = [f for f in ('hacked', 'hacked2') if any(f in os.listdir(d) for d in (r.home, FOLDER, os.getcwd()))]
    r.say(not seen and r.shows('… … '), 'a command is not run for the example: %s' % seen)
    write('a ${x ')
    r.key('Return')
    r.say(r.shows('bash does not understand this') and own() == line[5:-1], 'nonsense is not taken')
    write('   ')
    r.key('Return')
    r.say(r.shows('Write something first') and own() == line[5:-1], 'nor nothing')

    # ---- back
    r.press('button', 'Parts')
    r.say(r.until(lambda: r.chosen().get('prompt_form') is None and 'own' not in conf()) and '/' in plain(bash()), 'the parts again: %r' % plain(bash()))
    r.press('button', 'My own')
    r.say(r.until(lambda: conf().endswith('own ' + line[5:-1] + '\n')) and r.chosen()['prompt_own'] == line[5:-1], 'the own one was kept')
    r.say('\x1b' not in bash(term='linux') and plain(bash(term='linux')).endswith('(main) $ '), 'a terminal without these colours keeps the plain one')
finally:
    r.close()
