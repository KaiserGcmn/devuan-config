"""What bash writes before a command. ~/.bashrc reads the choices from a small file before each prompt, so the
terminals that are open follow with their next one; it starts no program for it. The prompt is made of parts that
can be left out, or it is one of the user's own (own_prompt.py). This module needs no GTK."""
import getpass
import os
import re
import socket
import time

from . import choices

FILE = os.path.join(choices.CONFIG, 'bash-prompt.conf')
BASHRC = os.path.expanduser('~/.bashrc')
COLOURS = os.path.join(choices.CONFIG, 'appearance', 'prompt.sh')       # written by the command appearance
PARTS = {'date': 'Date', 'time': 'Time', 'user': 'Your name', 'host': 'Name of the computer', 'git': 'Branch of git'}      # in the order in which they stand there
BETWEEN = {'/': '/', '·': '·', '|': '|', '': 'Space'}
MARKS = '❯', '$', '➜', 'λ', '»'
FOLDERS = {0: 'All', 4: 'Last 4', 2: 'Last 2', 1: 'Only this one'}
DEFAULTS = {'prompt_hide': [], 'prompt_between': '/', 'prompt_mark': '❯', 'prompt_folders': 4, 'prompt_lines': 1,
            'prompt_red': False, 'prompt_greeting': True, 'prompt_form': 'parts', 'prompt_own': ''}
LONGEST = 2000          # letters of an own one


def printable(c):
    """Also the signs of the terminal's letters, such as the branch of git, which Python does not know."""
    return c.isprintable() or '\ue000' <= c <= '\uf8ff'


def valid(key, value):
    if key == 'prompt_hide':
        return isinstance(value, list) and all(isinstance(name, str) for name in value)     # also one that is no longer there
    if type(value) is not type(DEFAULTS[key]):
        return False
    if key == 'prompt_own':
        return len(value) <= LONGEST and all(map(printable, value))
    return value in {'prompt_between': BETWEEN, 'prompt_mark': MARKS, 'prompt_folders': FOLDERS, 'prompt_lines': (1, 2),
                     'prompt_form': ('parts', 'own')}.get(key, (True, False))


def text(wish):
    from . import own_prompt
    lines = ['hide ' + ' '.join(name for name in PARTS if name in wish['prompt_hide'])] if wish['prompt_hide'] else []
    lines += [('%s %s' % (key, wish['prompt_' + key])).rstrip() for key in ('between', 'mark', 'folders', 'lines')
              if wish['prompt_' + key] != DEFAULTS['prompt_' + key]]
    lines += ['red'] * wish['prompt_red'] + ['quiet'] * (not wish['prompt_greeting'])
    if wish['prompt_form'] == 'own' and wish['prompt_own']:
        lines.append('own ' + own_prompt.for_bash(wish))        # a space at its end counts
    return '# Written by the Settings window.\n%s\n' % '\n'.join(lines) if lines else ''


def use(wish):
    new = text(wish)
    if new:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE + '.new', 'w') as f:
            f.write(new)
        os.replace(FILE + '.new', FILE)
    elif os.path.exists(FILE):
        os.remove(FILE)


def is_read():
    """Does ~/.bashrc look at the file? One that is not from here does not."""
    try:
        with open(BASHRC, errors='replace') as f:
            return os.path.basename(FILE) in f.read()
    except OSError:
        return False


def colours():
    """Name: 'red;green;blue', as ~/.bashrc has them."""
    found = {'accent': '107;170;238', 'accent2': '80;143;236', 'dim': '87;99;107', 'soft': '151;165;175', 'text': '226;228;232'}
    try:
        with open(COLOURS) as f:
            found.update(re.findall(r"^__ui_(\w+)='(\d{1,3};\d{1,3};\d{1,3})'$", f.read(), re.M))
    except OSError:
        pass
    return found


def example(wish, folder='~/Documents/projects/website/src/pages', branch='main'):
    """The prompt as it will look: [(text, colour, colour behind it or None, bold)]."""
    colour = {name: '#%02x%02x%02x' % tuple(min(255, int(n)) for n in value.split(';')) for name, value in colours().items()}
    now = {'date': (time.strftime('%d.%m.%Y'), colour['soft'], None, False), 'time': (time.strftime('%H:%M'), colour['soft'], None, False),
           'user': (getpass.getuser(), colour['accent'], None, True),
           'host': (socket.gethostname().split('.')[0], colour['accent2'], None, False)}
    parts = []
    for name in now:
        if name not in wish['prompt_hide']:
            parts += ([(wish['prompt_between'] or ' ', colour['dim'], None, False)] if parts else []) + [now[name]]
    names = folder.split('/')
    keep = wish['prompt_folders']
    if keep == 1:
        folder = names[-1]
    elif keep and len(names) > keep + 1:
        folder = '/'.join([names[0], '...', *names[-keep:]])
    parts += [(' ', colour['dim'], None, False)] * bool(parts) + [(folder, colour['text'], None, True)]
    if 'git' not in wish['prompt_hide']:
        parts += [(' (', colour['dim'], None, False), ('\ue0a0 ' + branch, colour['accent2'], None, False), (')', colour['dim'], None, False)]
    return parts + [('\n' if wish['prompt_lines'] == 2 else ' ', colour['dim'], None, False), (wish['prompt_mark'] + ' ', colour['accent'], None, True)]
