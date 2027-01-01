r"""A prompt of the user's own: a PS1 as bash knows it, in which words like {time} can stand too, for the parts that the
desktop's prompt has. A part has its colour; what is written after it is grey, like the marks between the parts. A PS1
from elsewhere has none of these words and stays as it is. This module needs no GTK."""
import getpass
import re
import subprocess

from . import colors, prompt

GREY = r'\[\e[0;38;2;${__ui_dim}m\]'
# The word: what the page calls it, and what bash gets for it. ~/.bashrc knows the names with __.
PARTS = {
    'date': ('Date', r'\[\e[0;38;2;${__ui_soft}m\]\D{%d.%m.%Y}'), 'time': ('Time', r'\[\e[0;38;2;${__ui_soft}m\]\D{%H:%M}'),
    'user': ('Your name', r'\[\e[1;38;2;${__ui_accent}m\]\u'), 'host': ('Computer', r'\[\e[0;38;2;${__ui_accent2}m\]\h'),
    'flag': ('Flag', '${__ps_flag_now}'), 'folder': ('Folder', r'\[\e[1;38;2;${__ui_text}m\]\w'), 'git': ('Branch', '${__ps_git}'),
    'mark': ('Mark', '${__ps_mark}')}
INKS = {
    'accent': ('Accent', r'\[\e[0;38;2;${__ui_accent}m\]'), 'grey': ('Grey', GREY), 'white': ('White', r'\[\e[0;38;2;${__ui_text}m\]'),
    'green': ('Green', r'\[\e[0;32m\]'), 'yellow': ('Yellow', r'\[\e[0;33m\]'), 'red': ('Red', r'\[\e[0;31m\]'),
    'bold': ('Bold', r'\[\e[1m\]')}
WORD = re.compile(r'(?<!\$)\{(\w+|#[0-9a-fA-F]{6})\}')          # ${name} belongs to bash
FOLDER = '/you/Documents/projects/website/src/pages'       # of the example
RUN = r'''
__ps_flag_now=$'\e[0;48;2;227;10;23;1;38;2;255;255;255m☾★\e[0m' __ps_status=0
__ps_git=$' \e[0;38;2;'"$__ui_dim"$'m(\e[0;38;2;'"$__ui_accent2"$'m\uE0A0 main\e[0;38;2;'"$__ui_dim"$'m)\e[0m'
__ps_mark=$'\e[1;38;2;'"$__ui_accent"$'m'"$2"$'\e[0m'
HOME=/you PWD=$3 PROMPT_DIRTRIM=$4
printf %s "${1@P}"
'''


def for_bash(wish):
    """The own prompt as a PS1: with what bash gets for the words in braces."""
    used = []

    def one(m):
        word = m[1]
        if word.startswith('#'):
            new = r'\[\e[0;38;2;%d;%d;%dm\]' % tuple(int(word[i:i + 2], 16) for i in (1, 3, 5))
        elif word in INKS:
            new = INKS[word][1]
        elif word in PARTS:
            new = PARTS[word][1] + GREY
            if word == 'folder' and wish['prompt_folders'] == 1:
                new = new.replace(r'\w', r'\W')
        else:
            return m[0]
        used.append(word)
        return new
    form = WORD.sub(one, wish['prompt_own'])
    return form + r'\[\e[0m\]' if used else form


def from_parts(wish):
    """What the parts show, written as a prompt of one's own: something to start from."""
    parts = (wish['prompt_between'] or ' ').join('{%s}' % name for name in prompt.PARTS if name != 'git' and name not in wish['prompt_hide'])
    return '%s{folder}%s%s{mark} ' % (parts + ' ' if parts else '', '' if 'git' in wish['prompt_hide'] else '{git}',
                                      r'\n' if wish['prompt_lines'] == 2 else ' ')


def clean(text):
    """One line of letters. A line from somebody's ~/.bashrc, PS1='...', is taken too."""
    lines = [line for line in text.splitlines() if line.strip()]
    line = next((line for line in lines if re.match(r'\s*(export\s+)?PS1=', line)), lines[0] if lines else '')
    m = re.match(r'\s*(?:export\s+)?PS1=(.*)$', line)
    if m:
        line = m[1]
        quoted = re.match(r'''\$?(['"])(.*)\1\s*([#;].*)?$''', line)
        if quoted:
            line = quoted[2] if quoted[1] == "'" else re.sub(r'\\([\\$"`])', r'\1', quoted[2])
    return ''.join(c for c in line if c.isprintable())[:prompt.LONGEST]


def run(form, wish):
    """What bash makes of a PS1: (text, complaints). No program is found there, so none is started."""
    env = {'PATH': '/nonexistent', 'LC_ALL': 'C.UTF-8', 'USER': getpass.getuser(),
           **{'__ui_' + name: colour for name, colour in prompt.colours().items()}}
    try:
        done = subprocess.run(['/bin/bash', '--norc', '--noprofile', '-c', RUN, 'bash', form.replace('$?', '${__ps_status}'),
                               wish['prompt_mark'], FOLDER, str(wish['prompt_folders'])],
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=2, env=env)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return '', str(e)
    return done.stdout.decode(errors='replace'), done.stderr.decode(errors='replace')


def problem(wish):
    """Why the own prompt cannot be used, or None."""
    if not wish['prompt_own'].strip():
        return 'Write something first.'
    wrong = re.search(r'bad substitution|unexpected .*|syntax error.*|unterminated.*|timed out.*', run(for_bash(wish), wish)[1])
    return 'bash does not understand this: %s' % wrong[0] if wrong else None


def example(wish):
    """The own prompt as it will look, as prompt.example(). Commands in it are not run here: … stands for them."""
    form, before = for_bash(wish), None
    while before != form:               # those inside others first
        before, form = form, re.sub(r'\$\([^()]*\)|`[^`]*`', '…', form)
    return pieces(run(form.replace('$(', '('), wish)[0])


def pieces(text):
    """Text with the codes of a terminal, taken apart."""
    settings = colors.LOOK.settings
    eight, bright = ['#2b3238', *[None] * 6, '#d1d7dd'], ['#57636b', *[None] * 6, '#ffffff']
    for key, (_, _, light, number) in colors.TERMINAL.items():
        eight[number], bright[number] = colors.shown(settings, key), light

    def many(n):                        # one of the 256 colours
        if n < 16:
            return (eight + bright)[n]
        if n < 232:
            return '#%02x%02x%02x' % tuple(v and 55 + 40 * v for v in ((n - 16) // 36, (n - 16) // 6 % 6, (n - 16) % 6))
        return '#%02x%02x%02x' % ((8 + 10 * (n - 232),) * 3)
    found, ink, ground, bold, turned, codes = [], None, None, False, False, []
    text = re.sub(r'\x1b\][^\x07\x1b]*(\x07|\x1b\\)|[\x01\x02\r\x07]', '', text)        # the first: the title of the window
    for i, part in enumerate(re.split(r'\x1b\[([\d;]*)([A-Za-z])', text)):
        if i % 3 == 0:
            part = ''.join(c for c in part if c == '\n' or c.isprintable() or '\ue000' <= c <= '\uf8ff')
            if part:
                found.append((part, *((ground or '#000000', ink or '#d1d7dd') if turned else (ink or '#d1d7dd', ground)), bold))
        elif i % 3 == 1:
            codes = [min(255, int(n or 0)) for n in part.split(';')]
        elif part == 'm':
            while codes:
                n = codes.pop(0)
                if n == 0:
                    ink, ground, bold, turned = None, None, False, False
                elif n in (1, 22):
                    bold = n == 1
                elif n in (7, 27):
                    turned = n == 7
                elif n in (38, 48):
                    how, colour = codes.pop(0) if codes else 0, None
                    if how == 2 and len(codes) >= 3:
                        colour = '#%02x%02x%02x' % tuple(codes.pop(0) for _ in range(3))
                    elif how == 5 and codes:
                        colour = many(codes.pop(0))
                    ink, ground = (colour, ground) if n == 38 else (ink, colour)
                elif 30 <= n <= 37 or n == 39:
                    ink = eight[n - 30] if n < 38 else None
                elif 40 <= n <= 47 or n == 49:
                    ground = eight[n - 40] if n < 48 else None
                elif 90 <= n <= 97:
                    ink = bright[n - 90]
                elif 100 <= n <= 107:
                    ground = bright[n - 100]
    return found
