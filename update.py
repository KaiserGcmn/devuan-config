#!/usr/bin/python3
"""Copy the current settings into this repository and look for private data.

    ./update.py          copy everything in files.txt, then check
    ./update.py check    only check

Nothing is committed or uploaded. The check takes this computer's own network
addresses, Wi-Fi names, disk ids, serial numbers and e-mail address and fails
if one of them, or anything that looks like a key, is in the repository. It also
fails if parts.txt, the list of install.sh, does not mention a file.
"""
import fnmatch
import glob
import json
import os
import pwd
import re
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.realpath(__file__))
HOME = os.path.expanduser('~')
USER = pwd.getpwuid(os.getuid())
COPIED = ('home', 'system', 'src')


def read_list():
    wanted, left_out = [], []
    with open(os.path.join(REPO, 'files.txt')) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('!'):
                left_out.append(os.path.expanduser(line[1:]))
                continue
            path, _, place = (part.strip() for part in line.partition('->'))
            wanted.append((path, place))
    return wanted, left_out


def copy_all():
    wanted, left_out = read_list()

    def skip(path):
        return any(fnmatch.fnmatch(path, pattern) for pattern in left_out)

    def copy(source, target):
        if skip(source):
            return
        if os.path.isdir(source) and not os.path.islink(source):
            for name in sorted(os.listdir(source)):
                copy(os.path.join(source, name), os.path.join(target, name))
            return
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(source, target, follow_symlinks=False)

    for folder in COPIED:
        shutil.rmtree(os.path.join(REPO, folder), ignore_errors=True)
    missing = []
    for path, place in wanted:
        found = sorted(glob.glob(os.path.expanduser(path), include_hidden=True))
        if not found:
            missing.append(path)
        for source in found:
            if place:
                target = place
            elif source.startswith(HOME + '/'):
                target = 'home' + source[len(HOME):]
            else:
                target = 'system' + source
            copy(source, os.path.join(REPO, target))
    with open(os.path.join(REPO, 'vscode-extensions.txt'), 'w') as f:
        f.write(output('code', '--list-extensions'))
    return missing


def text_files():
    for folder, names, files in os.walk(REPO):
        if '.git' in names:
            names.remove('.git')
        for name in files:
            path = os.path.join(folder, name)
            if os.path.islink(path) or name == 'private.local':
                continue
            with open(path, 'rb') as f:
                yield path, f.read()


def private_rules():
    """(kind, rest) of each line in private.local, which stays on this computer."""
    path = os.path.join(REPO, 'private.local')
    if not os.path.exists(path):
        print('private.local is missing: nothing is taken out except the user name')
        return
    with open(path) as f:
        for line in f:
            if line.strip() and not line.startswith('#'):
                kind, rest = line.rstrip('\n').split(' ', 1)
                yield kind, rest


def edit(place, change):
    path = os.path.join(REPO, place)
    with open(path) as f:
        old = f.read()
    new = change(old)
    if new == old:
        sys.exit(f'{place}: the part to leave out was not found; check it by hand')
    with open(path, 'w') as f:
        f.write(new)


def original_look():
    """Undo my own colours and pointer: they are not the default.

    The colours are written by the appearance command. The pointer theme that I use is
    drawn from a game: install.sh offers it and fetches the drawings. My fastfetch logo
    has the emblem of a company in it, so its font is taken out too.
    """
    for place, pattern, original in (
            ('home/.Xresources', r'(?<=^Xcursor\.theme: ).*', 'red-and-black'),
            ('home/.Xresources', r'(?<=^URxvt\.pointerColor:       ).*', '#ff0000'),
            ('home/.Xresources', r'^! The last font holds the fastfetch logo.*\n', ''),
            ('home/.Xresources', r',xft:Fastfetch Logo:\S*$', ''),
            ('home/.xprofile', r'(?<=^export XCURSOR_THEME=).*', 'red-and-black'),
            ('home/.gtkrc-2.0', r'(?<=^gtk-cursor-theme-name=).*', '"red-and-black"'),
            ('home/.config/gtk-3.0/settings.ini', r'(?<=^gtk-cursor-theme-name=).*', 'red-and-black'),
            ('home/.config/gtk-4.0/settings.ini', r'(?<=^gtk-cursor-theme-name=).*', 'red-and-black'),
            ('home/.config/xsettingsd/xsettingsd.conf', r'(?<=^Gtk/CursorThemeName ).*', '"red-and-black"'),
            ('home/.icons/default/index.theme', r'(?<=^Inherits=).*', 'red-and-black'),
            ('home/.config/xsettingsd/xsettingsd.conf', r'(?<=")AMOLED-Black-\w+(?=")', 'AMOLED-Black'),
            ('home/.config/xsettingsd/xsettingsd.conf', r'(?<=^Gtk/EnableAnimations )\d', '1'),
            ('home/.config/qt5ct/qt5ct.conf', r'(?<=^color_scheme_path=).*',
             '/usr/share/qt5ct/colors/amoled-black.conf'),
            ('home/.config/flameshot/flameshot.ini', r'(?<=^uiColor=).*', '#3760a3'),
            ('home/.config/flameshot/flameshot.ini', r'(?<=^contrastUiColor=).*', '#6baaee')):
        path = os.path.join(REPO, place)
        with open(path) as f:
            text = f.read()
        with open(path, 'w') as f:
            f.write(re.sub(pattern, original, text, flags=re.M))


def clean():
    """Take out what is personal or belongs only to this computer."""
    original_look()
    for kind, rest in private_rules():
        if kind == 'edit':
            place, pattern = rest.split(' ', 1)
            edit(place, lambda text: re.sub(pattern, '', text))
    for path, data in text_files():
        if b'\0' in data or os.path.relpath(path, REPO).split('/')[0] not in COPIED:
            continue
        new = data.replace(HOME.encode(), b'/home/USER')
        new = re.sub(rb'\b' + re.escape(USER.pw_name.encode()) + rb'\b', b'USER', new)
        if new != data:
            with open(path, 'wb') as f:
                f.write(new)


def output(*command):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=20).stdout
    except FileNotFoundError:
        return ''


def private_values():
    """(kind, value) pairs that identify this computer or its user."""
    values = set()
    for path in glob.glob('/sys/class/net/*/address') + glob.glob('/sys/class/bluetooth/*/address'):
        with open(path) as f:
            values.add(('network address', f.read().strip()))
    for line in output('bluetoothctl', 'devices').splitlines() + output('bluetoothctl', 'list').splitlines():
        match = re.search(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}', line)
        if match:
            values.add(('Bluetooth address', match[0]))
    for line in output('nmcli', '-t', '-f', 'NAME,UUID,TYPE', 'connection', 'show').splitlines():
        name, uuid, kind = line.rsplit(':', 2)
        values.add(('connection id', uuid))
        if 'wireless' in kind:
            values.add(('Wi-Fi name', name.replace('\\:', ':')))
    for line in output('nmcli', '-t', '-f', 'BSSID', 'device', 'wifi', 'list', '--rescan', 'no').splitlines():
        values.add(('Wi-Fi address', line.replace('\\:', ':')))
    for name in os.listdir('/dev/disk/by-uuid'):
        values.add(('disk id', name))
    if os.path.isdir('/dev/disk/by-partuuid'):
        for name in os.listdir('/dev/disk/by-partuuid'):
            values.add(('disk id', name))
    for device in json.loads(output('lsblk', '-dJo', 'SERIAL') or '{"blockdevices": []}')['blockdevices']:
        values.add(('disk serial number', device['serial'] or ''))
    for path in glob.glob('/sys/bus/usb/devices/*/serial'):
        with open(path) as f:
            values.add(('USB serial number', f.read().strip()))
    for path in glob.glob('/etc/machine-id') + glob.glob('/var/lib/dbus/machine-id'):
        with open(path) as f:
            values.add(('machine id', f.read().strip()))
    values.add(('host name', os.uname().nodename))
    values.add(('user name', USER.pw_name))
    values.add(('real name', USER.pw_gecos.split(',')[0]))
    values.add(('e-mail', output('git', 'config', '--global', 'user.email').strip()))
    values.update(('private word', rest) for kind, rest in private_rules() if kind == 'word')
    return {(kind, value) for kind, value in values
            if len(value) >= 5 and value != '00:' * 5 + '00'
            and not re.fullmatch(r'[0-9a-f]{4,}:[0-9a-f]{2}:[0-9a-f]{2}\.\d', value)}  # PCI slots


LOOKS_PRIVATE = {
    'private key': rb'-----BEGIN [A-Z ]*PRIVATE KEY',
    'token': rb'\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[\w-]{20,}|AKIA[0-9A-Z]{16}|xox[abp]-[\w-]{10,})',
    'password': rb'''(?i)\b(password|passwd|psk|secret|api_?key)["']?\s*[=:]\s*["'][^"'\s]{6,}["']''',
    'network address': rb'\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b',
    'e-mail': rb'[\w.+-]+@(?:gmail|hotmail|outlook|yahoo|icloud|proton\w*|[\w.-]*edu)\.[a-z.]+',
    'home folder': rb'/home/(?!USER\b)[A-Za-z][\w.-]*',
}
# Authors named in licences and patches.
PUBLIC = re.compile(r'^licenses/|(^|/)(LICENSE|COPYING)[^/]*$')


def parts():
    """The paths named in parts.txt, which tells install.sh what to do with them."""
    with open(os.path.join(REPO, 'parts.txt')) as f:
        return [line.split(' -> ')[0].strip() for line in f if line.strip() and line[0] not in '#[']


def check_parts():
    """Every copied file belongs to a part of install.sh, and every path there exists."""
    named, good = parts(), True
    for path, _ in text_files():
        place = os.path.relpath(path, REPO)
        if place.split('/')[0] in ('home', 'system', 'system-root') and not any(
                place == name or place.startswith(name + '/') for name in named):
            print(f'not in parts.txt: {place}')
            good = False
    for name in named:
        if not os.path.exists(os.path.join(REPO, name)):
            print(f'in parts.txt, but missing: {name}')
            good = False
    return good


def check():
    found = []
    # The GitHub name differs from the login name only in its capitals.
    values = [(kind, re.compile(rb'(?<![\w])' + re.escape(value.encode()) + rb'(?![\w])',
                                0 if kind == 'user name' else re.I))
              for kind, value in private_values()]
    patterns = values + [(kind, re.compile(p)) for kind, p in LOOKS_PRIVATE.items()]
    count = 0
    for path, data in text_files():
        count += 1
        place = os.path.relpath(path, REPO)
        for kind, pattern in patterns:
            if kind == 'e-mail' and PUBLIC.search(place):
                continue
            for match in pattern.finditer(data):
                line = data.count(b'\n', 0, match.start()) + 1
                found.append(f'{place}:{line}: {kind}')
    for line in sorted(set(found)):
        print(line)
    print(f'{count} files checked for {len(values)} values of this computer: '
          + (f'{len(set(found))} places to look at' if found else 'nothing private found'))
    return not found


def main():
    if sys.argv[1:] not in ([], ['check']):
        sys.exit(__doc__)
    if not sys.argv[1:]:
        missing = copy_all()
        clean()
        for path in missing:
            print(f'not found: {path}')
    results = check_parts(), check()
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    main()
