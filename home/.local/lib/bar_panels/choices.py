"""A file with the settings that were changed. What is not in it is at its default."""
import json
import os
import sys

CONFIG = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')


def accepted(valid, key, value):
    try:
        return valid(key, value)
    except TypeError:       # a list or a table where a word belongs
        return False


def read(file, valid):
    """What is in the file, without anything that valid(key, value) does not accept."""
    try:
        with open(file) as f:
            found = json.load(f)
        return {key: value for key, value in found.items() if accepted(valid, key, value)}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, AttributeError) as e:
        print('%s: %s' % (file, e), file=sys.stderr, flush=True)
        return {}


def write(file, values):
    os.makedirs(os.path.dirname(file), exist_ok=True)
    with open(file + '.new', 'w') as f:
        json.dump(values, f, indent=2)
        f.write('\n')
    os.replace(file + '.new', file)
