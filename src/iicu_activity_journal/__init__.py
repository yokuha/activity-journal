# activity-journal -- create a journal of the notes of your own intervals.icu activities.
# Copyright (C) 2023,2024 yokuha <jokuha@icloud.com>
#
# intervals.icu authorization and functionality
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

import os.path

pandoc_config_file = os.path.join(os.path.dirname(__file__), 'pandoc.yaml')
pandoc_emoji_filter_file = os.path.join(os.path.dirname(__file__), 'emoji.lua')
pandoc_pagebreak_filter_file = os.path.join(os.path.dirname(__file__), 'pagebreak.lua')
pandoc_strength_filter_file = os.path.join(os.path.dirname(__file__), 'strength.lua')
