"""Printers, through the commands of CUPS. This module needs no GTK."""
import os
import re
import shutil
import subprocess
import urllib.parse

TEST_PAGE = '/usr/share/cups/data/default-testpage.pdf'


class Failed(Exception):
    pass


def here():
    return bool(shutil.which('lpstat') and os.path.exists('/run/cups/cups.sock'))


def run(*words, timeout=10):
    env = dict(os.environ, LC_ALL='C', PATH=os.environ.get('PATH', '/usr/bin') + ':/usr/sbin')
    try:
        done = subprocess.run(words, capture_output=True, text=True, timeout=timeout, env=env, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failed(str(e))
    if done.returncode:
        raise Failed(re.sub(r'^\w+: (Error - )?', '', done.stderr.strip()) or '%s failed' % words[0])
    return done.stdout


def printers():
    """([{'name', 'where', 'state', 'jobs'}], the one that is used when nobody asks)."""
    try:
        text = run('lpstat', '-p', '-d', '-v', '-o')
    except Failed as e:
        if 'No destinations' in str(e):
            return [], None
        raise
    where = dict(re.findall(r'(?m)^device for (\S+): (.*)$', text))
    found = []
    for name, state in re.findall(r'(?m)^printer (\S+) (.*)$', text):
        jobs = re.findall(r'(?m)^%s-\d+\s' % re.escape(name), text)
        found.append({'name': name, 'where': where.get(name, ''), 'jobs': len(jobs),
                      'state': 'Switched off' if 'disabled' in state else 'Prints' if 'now printing' in state else 'Ready'})
    usual = re.search(r'(?m)^system default destination: (\S+)', text)
    return found, usual[1] if usual else None


def found(known=()):
    """[(address, name)] of printers that are plugged in or answer in the network, and are not set up."""
    hits = []
    for address in re.findall(r'(?m)^(?:direct|network) (\w+://\S+)$', run('lpinfo', '-v', timeout=20)):
        if address in known or not address.startswith(('usb://', 'ipp://', 'ipps://', 'dnssd://')):
            continue
        plain = urllib.parse.unquote(address)
        name = ' '.join(re.sub(r'\?.*|\._.*', '', plain.partition('://')[2]).split('/')).strip()
        hits.append((address, name or plain))
    return hits


def address(words):
    """What was typed: a whole address, or only the one of the printer in the network."""
    words = words.strip()
    if re.fullmatch(r'(ipps?|socket|lpd|http)://\S+', words):
        return words
    if re.fullmatch(r'[\w.-]+', words):
        return 'ipp://%s/ipp/print' % words
    raise Failed('This is no address: %s' % (words or 'nothing was typed'))


def add(where, title):
    """A printer that knows IPP Everywhere, as nearly all since 2012 do, needs no driver."""
    name = re.sub(r'\W+', '_', title, flags=re.ASCII).strip('_')[:40] or 'Printer'
    run('lpadmin', '-p', name, '-v', where, '-E', '-m', 'everywhere', timeout=40)
    return name


def remove(name):
    run('lpadmin', '-x', name)


def use(name):
    run('lpadmin', '-d', name)


def stop(name):
    run('cancel', '-a', name)


def test(name):
    run('lp', '-d', name, TEST_PAGE)
