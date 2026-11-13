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

"""Athlete information for the journal: thresholds, zones, yearly FTP/weight.

Everything here is a pure function on the archived data and returns plain
rows, so the Markdown rendering stays separate.
"""

# Field codes of the custom fields (Tymewear) with a label and unit; fields not
# listed here (and not in IGNORED_FIELDS) are shown with their code.
FIELD_LABELS = {
    'VT1power': ('VT1 power', 'W'),
    'VT2power': ('VT2 power', 'W'),
    'VTEpower': ('VTe power', 'W'),
    'VO2maxpowertyme': ('VO2max power', 'W'),
    'VO2maxtyme': ('VO2max (Tymewear)', 'ml/kg/min'),
    'VTe': ('VTe ventilation', 'L/min'),
    'VT1': ('VT1 ventilation', 'L/min'),
    'VT2': ('VT2 ventilation', 'L/min'),
    'VTtZ4': ('VT Z4 ventilation', 'L/min'),
    'VO2max': ('VO2max ventilation', 'L/min'),
    'BRrest': ('Breathing rate, rest', '/min'),
    'VTenduranebreathingrate': ('Breathing rate, endurance', '/min'),
    'BRVT1': ('Breathing rate at VT1', '/min'),
    'BRVT2': ('Breathing rate at VT2', '/min'),
    'BRmax': ('Breathing rate, max', '/min'),
    'DFAa1VT1': ('DFA-α₁ at VT1', ''),
    'DFAa1VT2': ('DFA-α₁ at VT2', ''),
}
IGNORED_FIELDS = {'BMR', 'DCN', 'BP', 'BPpower'}


def find_setting(settings, sport):
    """Sport settings entry whose ``types`` contain ``sport``."""
    return next((s for s in settings if sport in (s.get('types') or [])), None)


def location(athlete):
    """``City (State), Country`` and time zone as one line, or ``''``."""
    place = athlete.get('city') or ''
    if athlete.get('state'):
        place += f' ({athlete["state"]})'
    if athlete.get('country'):
        place += (', ' if place else '') + athlete['country']
    zone = athlete.get('timezone')
    return ' · '.join(part for part in (place, f'time zone {zone}' if zone else '') if part)


def _fmt(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def thresholds(setting):
    """Header and one row of the main thresholds of a sport."""
    names = [('FTP', 'ftp', 'W'), ('LTHR', 'lthr', 'bpm'), ('Max HR', 'max_hr', 'bpm'),
             ('P max', 'p_max', 'W')]
    pairs = [(label, f'{_fmt(setting[key])} {unit}')
             for label, key, unit in names if setting.get(key)]
    return [p[0] for p in pairs], [p[1] for p in pairs]


def custom_fields(setting, custom_items):
    """Rows ``[label, value]`` of the custom fields of a sport setting."""
    names = {c['content'].get('code'): c['content'].get('name')
             for c in custom_items if c.get('type') == 'ACTIVITY_FIELD'}
    order = list(FIELD_LABELS)
    values = {code: value for code, value in (setting.get('custom_field_values') or {}).items()
              if code not in IGNORED_FIELDS and value is not None}
    rows = []
    for code in sorted(values, key=lambda c: (order.index(c) if c in order else len(order), c)):
        label, unit = FIELD_LABELS.get(code, (names.get(code) or code, ''))
        rows.append([label, f'{_fmt(values[code])} {unit}'.strip()])
    return rows


def _ranges(uppers, names, unit, scale=1.0):
    """Zone rows from ascending upper bounds; ``999`` and above means open."""
    rows, lower = [], None
    for number, upper in enumerate(uppers, 1):
        name = names[number - 1] if names and number <= len(names) else ''
        top = None if upper >= 999 else round(upper * scale)
        if top is None:
            span = f'≥ {lower}'
        elif lower is None:
            span = f'≤ {top}'
        else:
            span = f'{lower}–{top}'
        rows.append([f'Z{number}', name, span, unit])
        lower = None if top is None else top + 1
    return rows


def power_zones(setting):
    ftp = setting.get('ftp')
    if not ftp or not setting.get('power_zones'):
        return []
    uppers = setting['power_zones']
    rows = _ranges(uppers, setting.get('power_zone_names'), 'W', ftp / 100)
    return [row + [f'{upper} %' if upper < 999 else '']
            for row, upper in zip(rows, uppers, strict=True)]


def hr_zones(setting):
    if not setting.get('hr_zones'):
        return []
    return _ranges(setting['hr_zones'], setting.get('hr_zone_names'), 'bpm')


def custom_zones(setting, custom_items):
    """``(title, rows)`` for each custom zone set used by the sport.

    Zone limits are anchored to custom fields (e.g. ``VT1``); they are
    resolved against the current values of the sport settings.
    """
    values = setting.get('custom_field_values') or {}
    by_id = {c.get('id'): c for c in custom_items if c.get('type') == 'ZONES'}

    def limit(anchor, factor):
        if not anchor:
            return _fmt(factor) if factor is not None else ''
        return _fmt(round(values[anchor] * factor, 2)) if anchor in values else '?'

    result = []
    for zone_id in setting.get('custom_zones_ids') or []:
        item = by_id.get(zone_id)
        if not item:
            continue
        content = item['content']
        rows = [[zone['name'], limit(zone.get('start_anchor'), zone.get('start')),
                 limit(zone.get('end_anchor'), zone.get('end'))]
                for zone in content.get('zones', [])]
        result.append((content.get('name', str(zone_id)), rows))
    return result


def yearly_ftp_weight(entries):
    """Rows ``[year, max bike FTP, weight min..max]``.

    The FTP of running or other activities is not mixed in; the weight comes
    from all activities.
    """
    years = {}
    for entry in entries:
        if entry.kind != 'activity':
            continue
        bucket = years.setdefault(entry.start.year, {'ftp': [], 'weight': []})
        if entry.ftp and 'Ride' in entry.type:
            bucket['ftp'].append(entry.ftp)
        if entry.weight:
            bucket['weight'].append(entry.weight)
    rows = []
    for year in sorted(years):
        ftp, weight = years[year]['ftp'], years[year]['weight']
        rows.append([
            str(year),
            f'{max(ftp):.0f} W' if ftp else '—',
            f'{min(weight):.1f}–{max(weight):.1f} kg' if weight else '—',
        ])
    return rows
