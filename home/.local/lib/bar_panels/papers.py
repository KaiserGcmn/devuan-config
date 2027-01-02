"""The wallpapers of the user (2027-01-02): copies of the pictures, GIFs and videos that were chosen, in ~/.config/dwm-desktop/wallpapers.
They are used from there, so the file that was chosen may be moved or deleted. And a small copy of each for the list in the settings."""
import filecmp
import hashlib
import itertools
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

from gi.repository import Gio, GLib

from . import choices, colors, picture

KEPT = os.path.join(choices.CONFIG, 'dwm-desktop', 'wallpapers')
CACHE = os.path.join(os.path.dirname(picture.CACHE), 'pictures')
SMALL = 480, 300


def kind(path):
    """picture, GIF or video; None for a file that is none of them."""
    guess = Gio.content_type_guess(path, None)[0]
    return 'GIF' if guess == 'image/gif' else 'Video' if guess.startswith('video/') else \
        'Picture' if guess.startswith('image/') and 'svg' not in guess else None


def ending(path):
    """What its name should end with, by what is in it; '' if that is no picture and no video."""
    try:
        about = Gio.File.new_for_path(path).query_info('standard::content-type', Gio.FileQueryInfoFlags.NONE, None).get_content_type()
    except GLib.Error:
        return ''
    found = mimetypes.guess_extension(about or '') or ''
    return found if kind('x' + found) else ''


def kept():
    """The copies by name."""
    found = [e for e in os.scandir(KEPT) if not e.name.startswith('.') and e.is_file() and kind(e.name)] if os.path.isdir(KEPT) else []
    return [e.path for e in sorted(found, key=lambda e: e.name.lower())]


def keep(path):
    """Copy this file to the others; gives the copy, or None if it cannot be shown. The same file twice is one."""
    if os.path.dirname(os.path.realpath(path)) == os.path.realpath(KEPT):
        return path
    name, end = os.path.splitext(os.path.basename(path).lstrip('.'))
    if not kind(path):                  # such as one from a web page, without an ending
        name, end = name + end, ending(path)
        if not end:
            return None
    name = re.sub(r'%(?=\d*d)', '_', name)      # ffmpeg takes %20d for the number of a picture
    os.makedirs(KEPT, exist_ok=True)
    for old in os.scandir(KEPT):        # cut off by a shutdown
        if old.name.startswith('.new-') and time.time() - old.stat().st_ctime > 3600:
            os.remove(old.path)
    for number in itertools.count(1):
        target = os.path.join(KEPT, '%s%s%s' % (name, ' %d' % number if number > 1 else '', end))
        if not os.path.lexists(target):
            break
        if filecmp.cmp(path, target, shallow=False):
            return target
    handle, new = tempfile.mkstemp(prefix='.new-', suffix=end, dir=KEPT)
    os.close(handle)
    try:
        shutil.copyfile(path, new)
        shutil.copystat(path, new)
        os.chmod(new, 0o644)
        os.rename(new, target)
    except OSError:
        os.remove(new)
        raise
    if small(target):
        return target
    os.remove(target)
    return None


def remove(path):
    """Delete a copy for good. The file it was made from stays."""
    if os.path.dirname(path) == KEPT:
        for file in [path, *small_ones(path)]:
            os.remove(file)


def first_folder():
    """Where to look for new ones."""
    pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or colors.HOME
    return next((p for p in (os.path.join(top, name) for top in (colors.HOME, pictures) for name in ('wallpapers', 'Wallpapers')) if os.path.isdir(p)), pictures)


# ---------------------------------------------------------------- small pictures
def small_ones(path):
    """The small copies of this file in the cache; an old one too, if the file has changed."""
    name = hashlib.md5(path.encode('utf-8', 'surrogateescape')).hexdigest()
    return [os.path.join(CACHE, f) for f in os.listdir(CACHE) if f.startswith(name) and f.endswith('.jpg')] if os.path.isdir(CACHE) else []


def small(path):
    """A small copy of a picture, or of a moment of a video; None if it cannot be read."""
    try:
        name = hashlib.md5(path.encode('utf-8', 'surrogateescape')).hexdigest()
        target = os.path.join(CACHE, '%s-%x.jpg' % (name, os.stat(path).st_mtime_ns))
        if os.path.exists(target):
            return target
        os.makedirs(CACHE, exist_ok=True)
        for old in small_ones(path):
            os.remove(old)
        size, new = '%d:%d' % SMALL, '%s.%d' % (target, threading.get_ident())
        for start in (['-ss', '1'], []) if kind(path) == 'Video' else ([],):       # the first moment of a video is often black
            subprocess.run(['nice', 'ffmpeg', '-nostdin', '-loglevel', 'quiet', '-y', *start, '-i', path, '-an', '-frames:v', '1', '-vf',
                            'scale=%s:force_original_aspect_ratio=increase,crop=%s' % (size, size), '-q:v', '3', '-f', 'mjpeg', new],
                           stdin=subprocess.DEVNULL, timeout=20)
            if os.path.exists(new) and os.path.getsize(new):
                os.replace(new, target)
                return target
        if os.path.exists(new):
            os.remove(new)
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def forget_old(most=300):
    """Keep the cache small: the copies that were made first go."""
    try:
        for entry in sorted(os.scandir(CACHE), key=lambda e: -e.stat().st_mtime)[most:]:
            os.remove(entry.path)
    except OSError:
        pass
