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

"""The activity list is stored per month: ``activities/YYYY-MM.json.gz``.

Only the current month changes from day to day, so a git repository of the
archive grows by a few dozen KB per commit instead of the size of the whole
list. Records without a usable start date go to ``activities/undated.json.gz``.
The former single file ``activities.json.gz`` is still read (and removed by the
next write), so an archive can be migrated at any time.
"""

import re
from collections import defaultdict
from pathlib import Path

from iicu_activity_journal.store import read_json_gz, write_json_gz

ACTIVITIES_DIR = 'activities'
LEGACY_NAME = 'activities.json.gz'
UNDATED = 'undated'
MONTH = re.compile(r'\d{4}-\d{2}')


def month_key(record):
    month = (record.get('start_date_local') or '')[:7]
    return month if MONTH.fullmatch(month) else UNDATED


def _sort_key(record):
    return (record.get('start_date_local') or '', str(record['id']))


def activity_files(out):
    directory = Path(out) / ACTIVITIES_DIR
    return sorted(directory.glob('*.json.gz')) if directory.is_dir() else []


def has_activities(out):
    return bool(activity_files(out)) or (Path(out) / LEGACY_NAME).is_file()


def read_activities(out):
    """All activity records of an archive, sorted by start date."""
    out = Path(out)
    files = activity_files(out)
    if files:
        records = [r for path in files for r in read_json_gz(path)]
    elif (out / LEGACY_NAME).is_file():
        records = read_json_gz(out / LEGACY_NAME)
    else:
        raise FileNotFoundError(
            f'No activities found in {out}; run "iicu-journal archive all" first.')
    return sorted(records, key=_sort_key)


def write_activities(out, records):
    """Write the records per month; return the number of month files written.

    Month files without records are removed, and so is the legacy single file.
    """
    out = Path(out)
    months = defaultdict(list)
    for record in records:
        months[month_key(record)].append(record)
    for month, items in months.items():
        write_json_gz(out / ACTIVITIES_DIR / f'{month}.json.gz', sorted(items, key=_sort_key))
    for path in activity_files(out):
        if path.name[:-len('.json.gz')] not in months:
            path.unlink()
    (out / LEGACY_NAME).unlink(missing_ok=True)
    return len(months)
