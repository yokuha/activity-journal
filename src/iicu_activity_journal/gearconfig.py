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

"""Settings for the gear report (a TOML file kept with the archive).

Example ``gear.toml``::

    strip = ["DT Swiss"]          # words removed from tyre names

    [wheelsets."CRC1400"]         # the name used in the report
    aliases = ["CRC 1400"]        # other spellings in the IICU-LRS notes
    bike = "Cross Race"           # usual bike (only a hint, wheels get swapped)

    [tyres]                       # canonical name = other spellings
    "G-One RX" = ["Pro RX", "i24z35 G-One RX"]

    [[rules]]                     # plausibility checks, hints only
    name = "Gravel rides are not done on the Arca"
    types = ["GravelRide"]
    not_bikes = ["Arca"]
"""

import sys
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


@dataclass
class Wheelset:
    name: str
    aliases: list[str] = field(default_factory=list)
    bike: str | None = None


@dataclass
class Rule:
    name: str
    types: list[str] = field(default_factory=list)
    min_km: float | None = None
    max_km: float | None = None
    not_bikes: list[str] = field(default_factory=list)
    only_bikes: list[str] = field(default_factory=list)


@dataclass
class GearConfig:
    wheelsets: list[Wheelset] = field(default_factory=list)
    tyres: dict[str, list[str]] = field(default_factory=dict)
    strip: list[str] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)


def load_gear_config(path):
    """Read ``gear.toml``; a missing file means an empty configuration."""
    if path is None or not Path(path).is_file():
        return GearConfig()
    with open(path, 'rb') as fh:
        data = tomllib.load(fh)
    wheelsets = [Wheelset(name, list(cfg.get('aliases', [])), cfg.get('bike'))
                 for name, cfg in data.get('wheelsets', {}).items()]
    rules = [Rule(name=r.get('name', 'rule'), types=list(r.get('types', [])),
                  min_km=r.get('min_km'), max_km=r.get('max_km'),
                  not_bikes=list(r.get('not_bikes', [])),
                  only_bikes=list(r.get('only_bikes', [])))
             for r in data.get('rules', [])]
    return GearConfig(
        wheelsets=wheelsets,
        tyres={k: list(v) for k, v in data.get('tyres', {}).items()},
        strip=list(data.get('strip', [])), rules=rules)
