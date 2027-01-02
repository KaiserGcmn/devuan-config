"""The Terminal page of the settings window: what bash writes before a command. ~/.bashrc reads
the choices before each prompt, so a terminal that is open follows; the example on the page is what bash writes."""
import getpass
import os
import pty
import re
import select
import socket
import subprocess
import time

import room

r = room.Room(299)
r.env.update(USER=os.environ.get('USER', ''), PROMPT_COMMAND='')
USER, HOST = getpass.getuser(), socket.gethostname().split('.')[0]
FOLDER = r.home + '/Documents/projects/website/src/pages'
ASK = '''
import sys
sys.path.insert(0, %r)
from bar_panels import desktop, prompt
print(''.join(text for text, *_ in prompt.example(desktop.load())), end='')
''' % (room.LIB + '/lib')
plain = lambda text: re.sub(r'\x1b\][^\x07]*\x07|\x1b\[[\d;]*m|[\x01\x02]', '', text)


def bash(before='true', folder=FOLDER, term='rxvt-unicode-256color', after='__ps1_prompt; printf %s "${PS1@P}"'):
    """What a new bash writes, and its complaints."""
    done = subprocess.run(['bash', '--norc', '--noprofile', '-i', '-c', '. ~/.bashrc; %s; %s' % (before, after)], cwd=folder,
                          env=dict(r.env, TERM=term), stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return done.stdout, [line for line in done.stderr.splitlines() if not re.search('job control|process group|ioctl', line)]


def written(terminal):
    """What the open terminal says until it is quiet."""
    said = b''
    while select.select([terminal], [], [], 2 if not said else 0.5)[0]:
        said += os.read(terminal, 65536)
    return plain(said.decode()).replace('\x1b[?2004h', '').replace('\x1b[?2004l', '')


example = lambda: subprocess.run(['/usr/bin/python3', '-c', ASK], env=r.env, capture_output=True, text=True).stdout


def same(text, *parts):
    """The page and bash agree, and these parts are in it (or not, with !)."""
    for _ in range(2):                          # the minute can change between the two
        mine, (real, wrong) = example(), bash()
        if plain(real) == mine:
            break
    r.say(plain(real) == mine and not wrong and all((part[1:] not in mine) if part[0] == '!' else part in mine for part in parts),
          '%s: %r%s' % (text, mine, '' if plain(real) == mine else ' but bash: %r %s' % (plain(real), wrong)))


try:
    os.makedirs(FOLDER)
    os.makedirs(r.home + '/$(touch hacked)')
    git = lambda *words: subprocess.run(['git', '-c', 'user.name=x', '-c', 'user.email=x@x', *words], cwd=FOLDER, env=r.env, capture_output=True)
    git('init', '-q', '-b', 'main')
    git('commit', '-q', '--allow-empty', '-m', 'x')
    r.write('.config/desktop.json', {'prompt_greeting': False, 'bar_seconds': False})
    with open(r.config + '/bash-prompt.conf', 'w') as f:
        f.write('quiet\n')
    # a terminal that is open all the time
    pid, terminal = pty.fork()
    if not pid:
        os.chdir(FOLDER)
        os.execvpe('bash', ['bash', '--noprofile'], dict(r.env, TERM='rxvt-unicode-256color'))
    first = written(terminal)
    r.say(first.count('❯') == 1 and len(first) < 200, 'quiet: a terminal opens with nothing but this: %r' % first)
    r.page('terminal')
    same('as it is without a choice', '/%s ~/.../projects/website/src/pages (\ue0a0 main) ❯ ' % HOST)
    r.picture('terminal')
    for name in ('Date', 'Name of the computer', 'Branch of git'):
        r.press('switch', name)
    r.say(r.until(lambda: r.chosen().get('prompt_hide') == ['date', 'host', 'git']), 'three parts less: %s' % r.chosen())
    same('without them', '!(', '!.20', '!//')
    for button in ('·', '➜', 'Last 2', 'Two'):
        r.press('button', button)
    r.say(r.until(lambda: r.read('.config/bash-prompt.conf').split('\n')[1:] == ['hide date host git', 'between ·', 'mark ➜', 'folders 2', 'lines 2', 'quiet', '']), 'the file: %r' % r.read('.config/bash-prompt.conf'))
    same('another form', '%s ~/.../src/pages\n➜ ' % USER)
    os.write(terminal, b'\n')
    now = written(terminal)
    r.say(now.endswith('%s ~/.../src/pages\r\n➜ ' % USER), 'the open terminal has it with its next line: %r' % now)
    r.picture('terminal-2')
    r.press('button', 'Space')
    r.press('button', 'Only this one')
    r.press('button', 'One')
    same('and another', ' %s pages ➜ ' % USER)
    red = lambda before: '229;100;110' in bash(before)[0]
    r.say(not red('false'), 'no red mark by itself')
    r.press('switch', 'Red mark after an error')
    r.say(r.until(lambda: r.chosen().get('prompt_red')) and red('false') and not red('true'), 'a red one after an error only')
    for name in ('Time', 'Your name'):
        r.press('switch', name)
    same('only the folder', '!' + USER)
    r.say(example() == 'pages ➜ ', 'nothing is left before it')
    r.press('switch', 'The logo and this computer')
    r.say(r.until(lambda: 'prompt_greeting' not in r.chosen() and 'quiet' not in r.read('.config/bash-prompt.conf')), 'the logo is written again')

    # ---- bash by itself
    said, wrong = bash('PROMPT_DIRTRIM=0; cd ~/\\$*')
    r.say('$(touch hacked)' in said and not wrong and not any('hacked' in os.listdir(f) for f in (r.home, FOLDER, r.home + '/$(touch hacked)')), 'the name of a folder runs nothing')
    for line in ('between $(touch hacked)', 'between `touch hacked`', 'mark $(touch hacked)', 'folders $(touch hacked)', 'folders', 'mark', 'lines', 'hide', '$(touch hacked)', '\\', '"', '\x00'):
        with open(r.config + '/bash-prompt.conf', 'w') as f:
            f.write(line + '\n')
        said, wrong = bash()
        r.say(said and not wrong and not any('hacked' in os.listdir(f) for f in (r.home, FOLDER)), 'nonsense: %r' % line)
    with open(r.config + '/bash-prompt.conf', 'w') as f:
        f.write('hide date flag\n')             # from the time when there was a flag
    said, wrong = bash()
    r.say(re.match(r'\d\d:\d\d/', plain(said)) and '☾' not in said and not wrong, 'a part that is no longer there does no harm: %r' % plain(said))
    os.remove(r.config + '/bash-prompt.conf')
    said, wrong = bash(term='linux')
    r.say('\x1b' not in said and plain(said).endswith('(main) $ ') and not wrong, 'a terminal without these colours: %r' % said)
    said, _ = bash('PS1="(venv) $PS1"')
    r.say(plain(said).startswith('(venv) '), 'what others put before it stays: %r' % plain(said)[:20])
    said, _ = bash('x=5; (exit 7)', after='eval "$PROMPT_COMMAND"; echo $?')
    r.say(said.split()[-1:] == ['0'] or said.split()[-1:] == ['7'], 'the command before each prompt ends well: %r' % said[-5:])

    # ---- somebody else's ~/.bashrc
    for w in r.windows():
        r.key('Escape')
    r.until(lambda: not r.windows())
    with open(r.home + '/.bashrc', 'w') as f:
        f.write('PS1="$ "\n')
    r.page('terminal')
    r.say('Terminal' not in r.texts() and 'Overview' in r.texts(), 'the page is not there when ~/.bashrc does not look at the file')
    os.close(terminal)
    os.waitpid(pid, 0)
finally:
    r.close()
