#!/usr/bin/env python3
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

"""One-time extraction of the male muscle figure into a static SVG template.

Source: the npm package @lucawahlen/vue-human-muscle-anatomy 1.1.0 (MIT,
Copyright 2025 Luca Wahlen). Usage::

    curl -L -o pkg.tgz https://registry.npmjs.org/@lucawahlen/vue-human-muscle-anatomy/-/vue-human-muscle-anatomy-1.1.0.tgz
    tar -xzf pkg.tgz
    python tools/extract_muscle_svg.py package/dist/vue-human-muscle-anatomy.js \\
        src/iicu_activity_journal/muscles/muscles-male.svg

The render function of the male figure is parsed as text (nothing of the
package is executed). Every muscle path holds several subpaths, front and
back; they are split by view and body side at the body midline (center of
their bounding box) and stored as one ``<path>`` per muscle, view and side::

    <path data-muscle="quads" data-view="front" data-side="right" data-cx="..." d="..."/>

Front view: viewer-left is the right body side; back view: viewer-left is the
left body side. Subpaths within ``CENTER_TOLERANCE`` of the midline get
``data-side="center"``. Needs ``svgelements``.
"""

import re
import sys
from collections import defaultdict
from pathlib import Path

from svgelements import Path as SvgPath

MID_FRONT = 262.0
MID_BACK = 763.0
VIEW_SPLIT = 512.0
CENTER_TOLERANCE = 6.0
OUTLINE_STYLE = 'fill="#f2f2f2" stroke="#9a9a9a" stroke-width="1.5"'
MUSCLE_STYLE = 'fill="#d9d9d9" stroke="#ffffff" stroke-width="1"'

HEADER = """<?xml version="1.0" encoding="UTF-8"?>
<!-- Muscle figure (male) from @lucawahlen/vue-human-muscle-anatomy 1.1.0,
     Copyright (c) 2025 Luca Wahlen, MIT License (see LICENSE-muscles.txt).
     Split into views and body sides by tools/extract_muscle_svg.py. -->
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
"""


def male_section(js):
    start = js.index('l.gender === "male"')
    end = js.index('l.gender === "female"')
    return js[start:end]


def path_blocks(section):
    """``(id or None, d)`` of every ``C("path", {...})`` in the section."""
    for block in re.findall(r'C\("path", \{(.*?)\}', section, flags=re.DOTALL):
        d = re.search(r'(?<![\w])d: "([^"]*)"', block)
        ident = re.search(r'(?<![\w])id: "([^"]*)"', block)
        if d:
            yield (ident.group(1) if ident else None), d.group(1)


def back_outline(section):
    group = re.search(r'id: "outline-back".*?transform: "([^"]*)".*?d: "([^"]*)"',
                      section, flags=re.DOTALL)
    return group.group(1), group.group(2)


def classify(cx):
    """``(view, side)`` of a subpath with bounding-box center ``cx``."""
    if cx < VIEW_SPLIT:
        view, mid, viewer_left = 'front', MID_FRONT, 'right'
    else:
        view, mid, viewer_left = 'back', MID_BACK, 'left'
    if abs(cx - mid) <= CENTER_TOLERANCE:
        return view, 'center'
    viewer_right = 'left' if viewer_left == 'right' else 'right'
    return view, viewer_left if cx < mid else viewer_right


def split_muscle(d):
    """``{(view, side): ([d of subpaths], [cx])}``."""
    parts = defaultdict(lambda: ([], []))
    for sub in SvgPath(d).as_subpaths():
        sub = SvgPath(sub)
        x0, _y0, x1, _y1 = sub.bbox()
        cx = (x0 + x1) / 2
        ds, cxs = parts[classify(cx)]
        ds.append(sub.d())
        cxs.append(cx)
    return parts


def build(js):
    section = male_section(js)
    transform, back_d = back_outline(section)
    lines = [HEADER,
             f'<g id="outline-back" transform="{transform}">'
             f'<path {OUTLINE_STYLE} d="{back_d}"/></g>\n']
    for ident, d in path_blocks(section):
        if ident == 'outline-front':
            lines.append(f'<path id="outline-front" {OUTLINE_STYLE} d="{d}"/>\n')
    for ident, d in path_blocks(section):
        if ident and ident.startswith('outline'):
            continue
        muscle = ident or 'none'
        for (view, side), (ds, cxs) in sorted(split_muscle(d).items()):
            cx = sum(cxs) / len(cxs)
            lines.append(f'<path data-muscle="{muscle}" data-view="{view}" '
                         f'data-side="{side}" data-cx="{cx:.1f}" {MUSCLE_STYLE} '
                         f'd="{" ".join(ds)}"/>\n')
    lines.append('</svg>\n')
    return ''.join(lines)


def main(argv):
    if len(argv) != 3:
        sys.exit(__doc__)
    svg = build(Path(argv[1]).read_text(encoding='utf-8'))
    Path(argv[2]).parent.mkdir(parents=True, exist_ok=True)
    Path(argv[2]).write_text(svg, encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv)
