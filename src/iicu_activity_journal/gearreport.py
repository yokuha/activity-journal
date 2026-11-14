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

"""Gear evaluation: bikes, wheelsets, tyres, chains and plausibility hints.

* Bikes: distance and time per bike as set on the activities in intervals.icu.
* Wheelsets and tyres: from the ``IICU-LRS`` notes, optionally anchored by
  ``IICU-STAND`` baselines (state at the beginning of a day).
* Chains: waxing and changes found in ``IICU-EQUIP`` notes.
* Hints: soft rules from ``gear.toml`` and wheelset/bike combinations that
  differ from the usual one (wheelsets get swapped, so these are only hints).
"""

from collections import defaultdict
from dataclasses import dataclass, field

from iicu_activity_journal.gearlog import collect_notes, norm, parse_equip, parse_lrs, parse_stand


@dataclass
class Usage:
    km: float = 0.0
    hours: float = 0.0
    uses: int = 0
    first: object = None
    last: object = None
    baseline: bool = False


@dataclass
class GearReport:
    bikes: dict = field(default_factory=dict)  # name -> Usage
    no_bike: list = field(default_factory=list)
    wheelsets: dict = field(default_factory=dict)  # name -> Usage
    tyres: dict = field(default_factory=dict)  # (wheelset, position, tyre, size) -> Usage
    chains: list = field(default_factory=list)  # EquipEvent
    equipment: list = field(default_factory=list)  # other EquipEvent
    hints: list = field(default_factory=list)  # str
    anomalies: list = field(default_factory=list)  # (Note, str)


def _km(entry):
    return (entry.distance or 0) / 1000


def _hours(entry):
    return (entry.moving_time or 0) / 3600


def _is_ride(entry):
    return entry.kind == 'activity' and 'ride' in entry.type.lower()


def _add(usage, entry):
    usage.km += _km(entry)
    usage.hours += _hours(entry)
    usage.uses += 1
    day = entry.start.date()
    usage.first = min(usage.first or day, day)
    usage.last = max(usage.last or day, day)


def _accumulate(uses, baselines):
    """Sum ``uses`` (``(key, entry)``) per key on top of the latest baseline."""
    latest = {}
    for base in sorted(baselines, key=lambda b: b.day):
        latest[(base.kind, base.key)] = base
    result = defaultdict(Usage)
    for (_, key), base in latest.items():
        result[key] = Usage(km=base.km, hours=base.hours or 0.0, baseline=True)
    for key, entry in uses:
        base = latest.get(('wheelset', key)) or latest.get(('tyre', key))
        if base is None or entry.start.date() >= base.day:
            _add(result[key], entry)
    return dict(result)


def bike_names(archive):
    return {str(g['id']): g.get('name') or str(g['id']) for g in archive.gear}


def check_rules(entry, bike, config):
    """Messages for the soft rules that ``entry`` on ``bike`` breaks."""
    messages = []
    km = _km(entry)
    for rule in config.rules:
        if rule.types and entry.type.lower() not in {t.lower() for t in rule.types}:
            continue
        if rule.min_km is not None and km <= rule.min_km:
            continue
        if rule.max_km is not None and km > rule.max_km:
            continue
        name = norm(bike)
        if any(norm(b) == name for b in rule.not_bikes) or (
                rule.only_bikes and not any(norm(b) == name for b in rule.only_bikes)):
            messages.append(rule.name)
    return messages


def build_gear_report(archive, config, since=None, until=None):
    """Evaluate the archive; ``since`` limits the bike totals, ``until`` everything."""
    names = bike_names(archive)
    entries = [e for e in archive.entries if until is None or e.start.date() <= until]
    report = GearReport()

    for entry in sorted(entries, key=lambda e: e.start):
        if not _is_ride(entry):
            continue
        if since is not None and entry.start.date() < since:
            continue
        bike = names.get(str(entry.gear_id)) if entry.gear_id else None
        if bike is None:
            if _km(entry) > 0:
                report.no_bike.append(entry)
            continue
        _add(report.bikes.setdefault(bike, Usage()), entry)
        for message in check_rules(entry, bike, config):
            report.hints.append(f'{entry.start:%Y-%m-%d} {entry.name or entry.id} '
                                f'({_km(entry):.0f} km, {bike}): {message}')

    wheelset_uses, tyre_uses, baselines = [], [], []
    wheelsets_by_name = {w.name: w for w in config.wheelsets}
    seen = set()
    for note in collect_notes(entries):
        if note.tag == 'IICU-LRS' and note.entry.kind == 'activity':
            uses, anomalies = parse_lrs(note, config)
            report.anomalies.extend(anomalies)
            for use in uses:
                if (note.entry.id, use.position) in seen:
                    report.anomalies.append((note, f'{use.position} wheel noted twice'))
                    continue
                seen.add((note.entry.id, use.position))
                tyre_uses.append(((use.wheelset, use.position, use.tyre, use.size), note.entry))
            for name in {u.wheelset for u in uses if u.wheelset}:
                wheelset_uses.append((name, note.entry))
                bike = names.get(str(note.entry.gear_id))
                usual = wheelsets_by_name[name].bike
                if bike and usual and norm(bike) != norm(usual):
                    report.hints.append(
                        f'{note.entry.start:%Y-%m-%d} {note.entry.name or note.entry.id}: '
                        f'{name} usually sits on {usual}, activity has {bike}')
        elif note.tag == 'IICU-EQUIP':
            for event in parse_equip(note):
                (report.chains if event.kind != 'other' else report.equipment).append(event)
        elif note.tag == 'IICU-STAND':
            baselines.extend(parse_stand(note, config))

    wheel_base = [b for b in baselines if b.kind == 'wheelset']
    tyre_base = [b for b in baselines if b.kind == 'tyre']
    report.wheelsets = _accumulate(wheelset_uses, wheel_base)
    report.tyres = _accumulate(tyre_uses, tyre_base)
    report.chains.sort(key=lambda e: e.entry.start)
    report.hints.sort()
    return report


def chain_summary(events):
    """Dates of the waxing and of the change notes."""
    waxed = [e.entry.start.date() for e in events if e.kind == 'chain_wax']
    changed = [e.entry.start.date() for e in events if e.kind == 'chain_change']
    return waxed, changed


def _table(headers, rows):
    widths = [max(len(str(r[i])) for r in [headers, *rows]) for i in range(len(headers))]
    fmt = '  '.join(f'{{:<{w}}}' if i == 0 else f'{{:>{w}}}' for i, w in enumerate(widths))
    return [fmt.format(*headers), *(fmt.format(*map(str, r)) for r in rows)]


def _usage_row(label, usage):
    speed = f'{usage.km / usage.hours:.1f}' if usage.hours else '-'
    mark = '*' if usage.baseline else ''
    return [label, f'{usage.km:.0f}{mark}', f'{usage.hours:.1f}', speed, usage.uses,
            f'{usage.first:%Y-%m-%d}' if usage.first else '-']


def format_report(report, limit=40):
    """The report as lines of plain text."""
    head = ['Gear', 'km', 'h', 'km/h', 'rides', 'since']
    out = ['Bikes (gear set on the activities in intervals.icu)']
    rows = [_usage_row(n, u) for n, u in sorted(report.bikes.items(), key=lambda i: -i[1].km)]
    out += _table(head, rows) if rows else ['  none']
    out.append(f'Rides without a bike: {len(report.no_bike)}'
               f' ({sum(_km(e) for e in report.no_bike):.0f} km)')

    out += ['', 'Wheelsets (IICU-LRS notes; * = includes a IICU-STAND baseline)']
    rows = [_usage_row(n, u) for n, u in sorted(report.wheelsets.items(),
                                               key=lambda i: -i[1].km)]
    out += _table(head, rows) if rows else ['  none']

    out += ['', 'Tyres']
    rows = []
    for (wheelset, position, tyre, size), usage in sorted(
            report.tyres.items(), key=lambda i: (str(i[0][0]), i[0][1], -i[1].km)):
        rows.append(_usage_row(f'{wheelset or "?"} {position} {tyre} {size}', usage))
    out += _table(head, rows) if rows else ['  none']

    waxed, changed = chain_summary(report.chains)
    out += ['', f'Chains: {len(waxed)} waxing note(s), {len(changed)} change note(s)']
    for event in report.chains:
        out.append(f'  {event.entry.start:%Y-%m-%d} {event.kind}: {event.text[:90]}')
    if report.equipment:
        out += ['', 'Other equipment notes']
        out += [f'  {e.entry.start:%Y-%m-%d} {e.text[:90]}' for e in report.equipment]

    out += ['', f'Hints ({len(report.hints)}, soft)']
    out += [f'  {h}' for h in report.hints[:limit]]
    if len(report.hints) > limit:
        out.append(f'  ... {len(report.hints) - limit} more')
    if report.anomalies:
        out += ['', f'Notes that could not be read completely ({len(report.anomalies)})']
        out += [f'  {n.entry.start:%Y-%m-%d} {n.entry.id}: {m}'
                for n, m in report.anomalies[:limit]]
    return out

