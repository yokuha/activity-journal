# activity-journal -- create a journal of the notes of your own intervals.icu activities.
# Copyright (C) 2026 yokuha <jokuha@icloud.com>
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

"""Strength sessions: effort sets per muscle and side, muscle heat map, set table.

The ``strength`` field of an activity holds the structured exercises
(``{exercises: [{name, muscles, secondary, superset, sets: [{type, reps, kg,
seconds, rpe}]}]}``). Effort sets of a set: 1.0 (normal, failure, drop) or 0.1
(warmup), times 1 for the primary and 0.5 for the secondary muscles. An
exercise whose name ends in " links"/" rechts" counts for that side only.

The figure is drawn from ``muscles/muscles-male.svg`` (extracted by
``tools/extract_muscle_svg.py``; MIT, Copyright 2025 Luca Wahlen). Drawing
needs matplotlib (color map) and, for the PDF, cairosvg or ``rsvg-convert``.
"""

import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

SVG_NS = 'http://www.w3.org/2000/svg'
TEMPLATE = Path(__file__).with_name('muscles') / 'muscles-male.svg'

SET_WEIGHTS = {'normal': 1.0, 'failure': 1.0, 'drop': 1.0, 'warmup': 0.1}
PRIMARY, SECONDARY = 1.0, 0.5
SIDES = ('left', 'right')

# intervals.icu muscle -> areas of the figure; hip-flexors have none.
AREAS = {
    'abs': ['abs'], 'obliques': ['obliques'], 'serratus': ['obliques'],
    'chest': ['chest'], 'shoulders': ['frontDelts', 'sideDelts', 'rearDelts'],
    'traps': ['traps'], 'lats': ['lats'], 'lower-back': ['lowerBack'],
    'biceps': ['biceps'], 'brachialis': ['biceps'], 'triceps': ['triceps'],
    'forearms': ['forearms'], 'glutes': ['glutes'], 'quads': ['quads'],
    'hamstrings': ['hamstrings'], 'adductors': ['adductors'],
    'abductors': ['abductors'], 'calves': ['calves'], 'soleus': ['calves'],
    'tibialis': ['shins'], 'neck': ['neck'], 'hip-flexors': [],
}

SCALE_MAX = 4.0
THRESHOLD = 0.15
CMAP_RANGE = (0.15, 1.0)
GREY = '#d9d9d9'
BODY = '#f2f2f2'
VIEWBOX = (40, -60, 944, 1170)  # x, y, width, height: labels above, legend below


def exercise_sides(name):
    name = name.rstrip()
    if name.endswith(' links'):
        return ('left',)
    if name.endswith(' rechts'):
        return ('right',)
    return SIDES


def set_weight(raw_set):
    return SET_WEIGHTS.get(raw_set.get('type') or 'normal', 1.0)


def exercises(strength):
    return (strength or {}).get('exercises') or []


def muscle_effort(strength):
    """``{(intervals.icu muscle, side): effort sets}``."""
    effort = defaultdict(float)
    for exercise in exercises(strength):
        sets = sum(set_weight(s) for s in exercise.get('sets') or [])
        for muscles, factor in ((exercise.get('muscles') or [], PRIMARY),
                                (exercise.get('secondary') or [], SECONDARY)):
            for muscle in muscles:
                for side in exercise_sides(exercise.get('name') or ''):
                    effort[muscle, side] += sets * factor
    return dict(effort)


def area_effort(strength):
    """``{(area of the figure, side): effort sets}``."""
    effort = defaultdict(float)
    for (muscle, side), value in muscle_effort(strength).items():
        for area in AREAS.get(muscle, []):
            effort[area, side] += value
    return dict(effort)


def total_effort(strength):
    """Effort sets of the session; a two-sided exercise counts once."""
    total = 0.0
    for exercise in exercises(strength):
        sets = sum(set_weight(s) for s in exercise.get('sets') or [])
        total += sets * (PRIMARY * len(exercise.get('muscles') or [])
                         + SECONDARY * len(exercise.get('secondary') or []))
    return total


def count_sets(strength):
    """``(all sets, warmup sets)``."""
    sets = [s for e in exercises(strength) for s in e.get('sets') or []]
    return len(sets), sum(1 for s in sets if s.get('type') == 'warmup')


def color(value):
    """Fill color for an effort value on the fixed 0..4+ scale."""
    if value < THRESHOLD:
        return GREY
    from matplotlib import colormaps
    from matplotlib.colors import to_hex

    low, high = CMAP_RANGE
    return to_hex(colormaps['YlOrRd'](low + (high - low) * min(value, SCALE_MAX) / SCALE_MAX))


def area_value(effort, area, side):
    if side == 'center':
        return max(effort.get((area, s), 0.0) for s in SIDES)
    return effort.get((area, side), 0.0)


def _element(tag, text=None, **attrs):
    element = ET.Element(f'{{{SVG_NS}}}{tag}', {k.replace('_', '-'): str(v)
                                                for k, v in attrs.items()})
    element.text = text
    return element


def heatmap_svg(strength):
    """SVG text of the muscle figure colored by effort sets."""
    ET.register_namespace('', SVG_NS)
    root = ET.parse(TEMPLATE).getroot()
    effort = area_effort(strength)
    for path in root.iter(f'{{{SVG_NS}}}path'):
        muscle = path.get('data-muscle')
        if muscle == 'none':
            path.set('fill', BODY)
            path.set('stroke', 'none')
        elif muscle:
            path.set('fill', color(area_value(effort, muscle, path.get('data-side'))))
    root.set('viewBox', ' '.join(str(v) for v in VIEWBOX))
    font = dict(font_family='DejaVu Sans, sans-serif', fill='#444444', text_anchor='middle')
    root.append(_element('text', 'front', x=262, y=-15, font_size=44, **font))
    root.append(_element('text', 'back', x=763, y=-15, font_size=44, **font))
    labels = ['0', '1', '2', '3', '4+']
    size, gap = 44, 90
    left = 512 - (len(labels) * gap - (gap - size)) / 2
    for number, label in enumerate(labels):
        x = left + number * gap
        root.append(_element('rect', x=x, y=1005, width=size, height=size,
                             fill=color(float(number)), stroke='#9a9a9a', stroke_width=1))
        root.append(_element('text', label, x=x + size / 2, y=1088, font_size=34, **font))
    return ET.tostring(root, encoding='unicode')


def svg_to_pdf(svg_path, pdf_path):
    """Convert with cairosvg or, if that is unavailable, ``rsvg-convert``."""
    try:
        import cairosvg
    except (ImportError, OSError):
        cairosvg = None
    if cairosvg is not None:
        cairosvg.svg2pdf(url=str(svg_path), write_to=str(pdf_path))
        return
    if shutil.which('rsvg-convert') is None:
        raise RuntimeError('cairosvg or rsvg-convert is needed for the muscle figures.')
    subprocess.run(['rsvg-convert', '-f', 'pdf', '-o', str(pdf_path), str(svg_path)],
                   check=True)


def write_figure(strength, directory, name):
    """Write ``<name>.svg`` and ``<name>.pdf`` to ``directory``; return the SVG path."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    svg_path = directory / f'{name}.svg'
    svg_path.write_text(heatmap_svg(strength), encoding='utf-8')
    svg_to_pdf(svg_path, svg_path.with_suffix('.pdf'))
    return svg_path


def _number(value):
    return f'{value:g}'


def format_set(raw_set):
    kg, reps, seconds = raw_set.get('kg'), raw_set.get('reps'), raw_set.get('seconds')
    if kg is not None and reps is not None:
        text = f'{_number(kg)} × {reps}'
    elif reps is not None:
        text = str(reps)
    elif seconds is not None:
        text = f'{_number(seconds)} s'
    else:
        text = '?'
    return f'*{text}*' if raw_set.get('type') == 'warmup' else text


def set_types(sets):
    counts = defaultdict(int)
    for raw_set in sets:
        counts[raw_set.get('type') or 'normal'] += 1
    return ', '.join(f'{n} {kind}' for kind, n in counts.items())


def set_rows(strength):
    """Table rows: exercise, sets, RPE, set types, superset."""
    rows = []
    for exercise in exercises(strength):
        sets = exercise.get('sets') or []
        rpe = [_number(s['rpe']) for s in sets if s.get('rpe') is not None]
        rows.append([
            exercise.get('name') or '?',
            ', '.join(format_set(s) for s in sets),
            ', '.join(rpe),
            set_types(sets),
            exercise.get('superset') or '',
        ])
    return rows
