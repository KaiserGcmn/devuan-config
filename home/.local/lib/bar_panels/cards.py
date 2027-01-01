"""The sound cards: how each one is used (music or calls on Bluetooth headphones, speakers or headphones on others), and the
codec of Bluetooth. All of it is asked and changed with pactl."""
import json
import re

from .common import out

BLUETOOTH = 'bluez_card.'
KINDS = (('a2dp', 'Music, good sound'), ('headset', 'Calls, with its microphone'), ('handsfree', 'Calls, with its microphone'),
         ('bap', 'Music, LE Audio'))


def pactl(*words):
    return out(['pactl', *words])


def label(name, text, all_names):
    """PulseAudio describes a profile for programmers: 'Play HiFi quality Music (HDMI1, HDMI2, Mic1, Speaker)'."""
    if name == 'off':
        return 'Off'
    for start, words in KINDS:
        if name.startswith(start):
            return words
    parts = lambda n: set(re.split(r',\s*', n[n.index('(') + 1:-1])) if re.fullmatch(r'[^()]+\([^()]+\)', n) else set()
    each = [parts(n) for n in all_names if n != 'off']
    if len(each) > 1 and all(each):     # what this one has and not all of them have
        own = [part for part in re.split(r',\s*', name[name.index('(') + 1:-1]) if not all(part in e for e in each)]
        if own:
            return ', '.join(re.sub(r'(?<=\D)1$', '', part) for part in own)
    return re.sub(r'\s*\(.*', '', text) if all(each) and each else text


def cards():
    """[{'name', 'title', 'now', 'ways': [(profile, label)], 'address'}]; only the ways that can be used now."""
    try:
        data = json.loads(pactl('-f', 'json', 'list', 'cards') or '[]')
    except ValueError:
        data = []
    found = []
    for card in data:
        ways = {name: p for name, p in (card.get('profiles') or {}).items() if p.get('available') or name == card.get('active_profile')}
        about, name = card.get('properties') or {}, card.get('name', '')
        order = sorted(ways, key=lambda n: -ways[n].get('priority', 0))
        found.append({'name': name, 'title': about.get('device.description') or about.get('alsa.card_name') or name,
                      'now': card.get('active_profile'), 'ways': [(n, label(n, ways[n].get('description') or n, order)) for n in order],
                      'address': name[len(BLUETOOTH):].replace('_', ':') if name.startswith(BLUETOOTH) else None})
    return found


def use(card, way):
    pactl('set-card-profile', card, way)


def message(card, *words):
    """The codecs are asked through a message to the card, whose answer is JSON."""
    try:
        return json.loads(pactl('send-message', '/card/%s/bluez' % card, *words) or 'null')
    except ValueError:
        return None


def codecs(card):
    """([(codec, name)], the one in use) of connected headphones."""
    found = [(c['name'], c.get('description') or c['name']) for c in message(card, 'list-codecs') or [] if isinstance(c, dict) and c.get('name')]
    return found, message(card, 'get-codec') if found else None


def use_codec(card, codec):
    message(card, 'switch-codec', json.dumps(codec))
