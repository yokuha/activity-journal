# activity-journal -- create a journal of the notes of your own intervals.icu activities.
# Copyright (C) 2023-2026 yokuha <jokuha@icloud.com>
#
# This program is free software: you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation, either version 3 of the License, or (at your option) any later
# version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License along with
# this program. If not, see <https://www.gnu.org/licenses/>.

"""Parse the equipment notes (``IICU-LRS``, ``IICU-EQUIP``, ``IICU-STAND``).

An ``IICU-`` note starts with the tag on its own line. The notes are written
by hand, so the parsers are tolerant and report what they could not read.

``IICU-LRS``    one line per wheel: ``VR|HR <wheelset> <tyre> <width>-<bead> <x,y> bar``
``IICU-EQUIP``  free text; chain changes and waxing are recognized
                (``IICU-EQUIPMENT`` and ``IICU-BIKE`` mean the same)
``IICU-STAND``  state at a date: ``Laufradsatz <name>: <km> km[, <h> h]`` and
                ``Reifen VR|HR <tyre> <size>: <km> km[, <h> h]``
"""

import re
from dataclasses import dataclass

TAG_ALIASES = {'IICU-EQUIPMENT': 'IICU-EQUIP', 'IICU-BIKE': 'IICU-EQUIP'}
HEADER = re.compile(r'^\s*(IICU-[A-Za-z0-9_]+)[ \t]*(?:\n(.*))?$', re.S)
POSITIONS = {'VR': 'front', 'HR': 'rear', 'VH': 'rear'}  # VH: typo for HR
SIZE = re.compile(r'(\d{2,3})\s*-\s*(\d{3})')
NUMBER = r'(\d+(?:[.,]\d+)?)'
LINE_LRS = re.compile(r'^(VR|HR|VH)\s+(.+)$')
LINE_STAND = re.compile(
    rf'^(Laufradsatz|LRS|Reifen)\s+(.+?)\s*:\s*{NUMBER}\s*km(?:\s*,?\s*{NUMBER}\s*h)?\s*$',
    re.I)


@dataclass
class Note:
    tag: str
    body: str
    entry: object  # the Entry (activity or event) the note belongs to
    source: str  # 'message', 'description' or 'event'


@dataclass
class TyreUse:
    entry: object
    position: str
    wheelset: str | None
    tyre: str
    size: str
    pressure: float | None


@dataclass
class EquipEvent:
    entry: object
    kind: str  # chain_wax, chain_change or other
    text: str


@dataclass
class Baseline:
    day: object
    kind: str  # 'wheelset' or 'tyre'
    key: object
    km: float
    hours: float | None


def _num(text):
    return float(text.replace(',', '.'))


def norm(text):
    return re.sub(r'[^a-z0-9]', '', text.lower())


def collect_notes(entries):
    """All ``IICU-`` notes of activities (messages, description) and events."""
    notes = []
    for entry in entries:
        texts = [(m.content, 'message') for m in entry.messages]
        texts.append((entry.note, 'event' if entry.kind == 'event' else 'description'))
        for text, source in texts:
            match = HEADER.match(text or '')
            if match:
                tag = match.group(1).upper()
                notes.append(Note(TAG_ALIASES.get(tag, tag), (match.group(2) or '').strip(),
                                  entry, source))
    return notes


def match_wheelset(text, wheelsets):
    """Find the configured wheelset in ``text``: ``(wheelset, first, last)``.

    Aliases are compared ignoring case, spaces and punctuation; the longest
    match wins. ``first``/``last`` delimit the matched tokens.
    """
    tokens = text.split()
    best = None
    for wheelset in wheelsets:
        for alias in [wheelset.name, *wheelset.aliases]:
            target = norm(alias)
            for size in range(1, 7):
                for i in range(len(tokens) - size + 1):
                    if norm(''.join(tokens[i:i + size])) == target and (
                            best is None or len(target) > best[0]):
                        best = (len(target), wheelset, i, i + size)
    return None if best is None else best[1:]


def canonical_tyre(text, config):
    """Tidy a tyre name and apply the configured aliases."""
    for word in config.strip:
        text = re.sub(re.escape(word), ' ', text, flags=re.I)
    text = re.sub(r'\s+', ' ', text.replace(',', ' ')).strip(' ,;')
    for canonical, aliases in config.tyres.items():
        if norm(text) in {norm(canonical), *map(norm, aliases)}:
            return canonical
    return text


def _split_wheel(text, config):
    """``(wheelset name or None, tyre, size, rest after the size)`` of a wheel text."""
    size = SIZE.search(text)
    head, rest = (text[:size.start()], text[size.end():]) if size else (text, '')
    found = match_wheelset(head, config.wheelsets)
    tokens = head.split()
    if found:
        wheelset, first, last = found
        tokens = tokens[:first] + tokens[last:]
    tyre = canonical_tyre(' '.join(tokens), config)
    return (found[0].name if found else None, tyre,
            f'{size.group(1)}-{size.group(2)}' if size else '', rest)


def parse_lrs(note, config):
    """``(tyre uses, anomalies)`` of an ``IICU-LRS`` note."""
    uses, anomalies, seen = [], [], set()
    for line in note.body.splitlines():
        match = LINE_LRS.match(line.strip())
        if not match:
            continue
        position = POSITIONS[match.group(1)]
        if position in seen and match.group(1) == 'VR':
            position = 'rear'  # a second "VR" line is taken as the rear wheel
            anomalies.append((note, 'second VR line read as rear wheel'))
        wheelset, tyre, size, rest = _split_wheel(match.group(2), config)
        if not size:
            anomalies.append((note, f'no tyre size in "{line.strip()[:60]}"'))
            continue
        if wheelset is None:
            anomalies.append((note, f'unknown wheelset in "{line.strip()[:60]}"'))
        seen.add(position)
        pressure = re.search(NUMBER, rest)
        uses.append(TyreUse(note.entry, position, wheelset, tyre, size,
                            _num(pressure.group(1)) if pressure else None))
    return uses, anomalies


def classify_equip(text):
    low = text.lower()
    if 'kette' in low:
        if 'wachs' in low:
            return 'chain_wax'
        if re.search(r'gewechselt|angebaut|aufgelegt|montiert|getauscht', low):
            return 'chain_change'
    return 'other'


def parse_equip(note):
    """One event per sentence/line of an ``IICU-EQUIP`` note."""
    parts = (f.strip() for f in re.split(r'(?<=[.!?])\s+|\n', note.body))
    fragments = [f for f in parts if f and not re.fullmatch(r'\(.*\)', f)]
    return [EquipEvent(note.entry, classify_equip(f), f) for f in fragments]


def parse_stand(note, config):
    """Baselines of an ``IICU-STAND`` note (state at the beginning of the day)."""
    baselines = []
    for line in note.body.splitlines():
        match = LINE_STAND.match(line.strip())
        if not match:
            continue
        kind, text = match.group(1).lower(), match.group(2)
        km = _num(match.group(3))
        hours = _num(match.group(4)) if match.group(4) else None
        day = note.entry.start.date()
        if kind == 'reifen':
            pos = LINE_LRS.match(text)
            if not pos:
                continue
            wheelset, tyre, size, _ = _split_wheel(pos.group(2), config)
            baselines.append(Baseline(day, 'tyre',
                                      (wheelset, POSITIONS[pos.group(1)], tyre, size), km, hours))
        else:
            found = match_wheelset(text, config.wheelsets)
            baselines.append(Baseline(day, 'wheelset', found[0].name if found else text,
                                      km, hours))
    return baselines
