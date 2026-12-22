"""Effort sets, muscle figure and set table of strength sessions (synthetic data)."""

import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

from iicu_activity_journal import pandoc_strength_filter_file, render
from iicu_activity_journal import strength as st
from iicu_activity_journal.config import JournalConfig
from iicu_activity_journal.entries import load_archive
from iicu_activity_journal.store import read_json_gz, write_json_gz

W, N = {'type': 'warmup'}, {'type': 'normal'}


def ex(name, muscles=None, secondary=None, sets=(), **extra):
    return {'name': name, 'muscles': muscles, 'secondary': secondary,
            'sets': [dict(s) for s in sets], **extra}


def both(name, muscles, secondary, sets):
    """The same exercise for the left and the right side."""
    return [ex(f'{name} links', muscles, secondary, sets),
            ex(f'{name} rechts', muscles, secondary, sets)]


# Same structure as the session i224625021 (2026-12-18), names shortened.
SESSION = {'exercises': [
    ex('Foam roll', sets=[W]), ex('Stretching', sets=[W]), ex('Mobility', sets=[W]),
    *both('Sit-ups', ['abs'], ['hip-flexors'], [W, W]),
    ex('Glute bridges', ['glutes'], ['hamstrings', 'lower-back'], [W]),
    ex('Calf raises', ['calves'], ['soleus'], [W, W]),
    ex('Dead bugs', ['abs'], ['hip-flexors'], [N, N]),
    *both('Side planks', ['obliques'], ['abductors', 'shoulders'], [N, N]),
    *both('Pallof press', ['obliques'], ['abs', 'shoulders'], [N, N]),
    *both('Leg extension', ['quads'], None, [N, N, N]),
    ex('Chest press', ['chest'], ['triceps', 'shoulders'], [N, N, N]),
    *both('Leg press', ['quads', 'glutes'], ['hamstrings'], [W, W, N, N]),
    *both('Row', ['lats'], ['biceps', 'forearms'], [N, N, N]),
    *both('Calf raises machine', ['calves'], ['soleus'], [N, N]),
    *both('Shoulder press', ['shoulders'], ['triceps'], [N, N]),
]}


def test_set_weights_and_secondary_muscles():
    session = {'exercises': [ex('A', ['quads'], ['glutes'], [
        {'type': 'normal'}, {'type': 'failure'}, {'type': 'drop'}, {'type': 'warmup'}])]}
    effort = st.muscle_effort(session)
    assert effort['quads', 'left'] == effort['quads', 'right'] == pytest.approx(3.1)
    assert effort['glutes', 'left'] == pytest.approx(1.55)


def test_side_from_exercise_name():
    effort = st.muscle_effort({'exercises': [ex('Curl links', ['biceps'], None, [N])]})
    assert effort == {('biceps', 'left'): 1.0}
    assert st.exercise_sides('Curl rechts') == ('right',)
    assert st.exercise_sides('Curl') == ('left', 'right')


def test_exercises_without_muscles_do_not_count():
    session = {'exercises': [ex('Foam roll', sets=[N, N])]}
    assert st.muscle_effort(session) == {}
    assert st.total_effort(session) == 0


def test_example_session_values():
    effort = st.area_effort(SESSION)
    expected = {'quads': 5.2, 'abs': 3.2, 'glutes': 2.3, 'calves': 3.3, 'frontDelts': 5.5,
                'sideDelts': 5.5, 'rearDelts': 5.5, 'lowerBack': 0.05}
    for area, value in expected.items():
        for side in st.SIDES:
            assert effort[area, side] == pytest.approx(value), area
    assert not any(area == 'hip-flexors' for area, _ in effort)
    assert st.count_sets(SESSION) == (51, 14)


def test_color_threshold_and_scale():
    pytest.importorskip('matplotlib')
    assert st.color(0) == st.color(0.14) == st.GREY
    assert st.color(0.15) != st.GREY
    assert st.color(4) == st.color(9)
    assert st.color(1) != st.color(3)


def _colored(svg):
    root = ET.fromstring(svg)
    return [p for p in root.iter(f'{{{st.SVG_NS}}}path')
            if p.get('data-muscle') not in (None, 'none') and p.get('fill') != st.GREY]


def test_right_side_colors_viewer_left_in_front_and_viewer_right_in_back():
    pytest.importorskip('matplotlib')
    svg = st.heatmap_svg({'exercises': [
        ex('Lunge rechts', ['quads', 'hamstrings', 'abs'], None, [N, N])]})
    colored = _colored(svg)
    front = [p for p in colored if p.get('data-view') == 'front']
    back = [p for p in colored if p.get('data-view') == 'back']
    assert front and back
    assert {p.get('data-muscle') for p in colored} == {'quads', 'hamstrings', 'abs'}
    # Center subpaths (abs) take the higher side value; all others lie on one side.
    sided = [p for p in colored if p.get('data-side') != 'center']
    assert all(float(p.get('data-cx')) < st_mid('front') for p in sided
               if p.get('data-view') == 'front')
    assert all(float(p.get('data-cx')) > st_mid('back') for p in sided
               if p.get('data-view') == 'back')
    assert any(p.get('data-side') == 'center' for p in colored)


def st_mid(view):
    return 262 if view == 'front' else 763


def test_template_sides_match_geometry():
    root = ET.parse(st.TEMPLATE).getroot()
    for path in root.iter(f'{{{st.SVG_NS}}}path'):
        if path.get('data-muscle') in (None, 'none') or path.get('data-side') == 'center':
            continue
        cx, view = float(path.get('data-cx')), path.get('data-view')
        viewer_left = cx < st_mid(view)
        body_right = viewer_left if view == 'front' else not viewer_left
        assert path.get('data-side') == ('right' if body_right else 'left')


def test_set_rows():
    rows = st.set_rows({'exercises': [
        ex('Press', ['chest'], None, [{'type': 'warmup', 'kg': 20, 'reps': 10},
                                      {'type': 'normal', 'kg': 37.5, 'reps': 8, 'rpe': 7.5}],
           superset='1'),
        ex('Plank', ['abs'], None, [{'type': 'normal', 'seconds': 60}])]})
    assert rows == [['Press', '*20 × 10*, 37.5 × 8', '7.5', '1 warmup, 1 normal', '1'],
                    ['Plank', '60 s', '', '1 normal', '']]


@pytest.fixture
def strength_archive(archive_dir):
    path = archive_dir / 'activities.json.gz'
    records = read_json_gz(path)
    records.append({'id': 'i16', 'type': 'WeightTraining', 'name': 'Studio',
                    'start_date_local': '2026-05-08T18:00:00', 'elapsed_time': 3600,
                    'icu_rpe': 6, 'calories': 410, 'kg_lifted': 11540.4, 'strength': SESSION,
                    'description': 'Felt good'})
    write_json_gz(path, records)
    return archive_dir


def test_journal_strength_head_table_and_figure(strength_archive, tmp_path):
    pytest.importorskip('matplotlib')
    pytest.importorskip('cairosvg')
    md_path = tmp_path / 'j.md'
    text = render.build_journal(load_archive(strength_archive), JournalConfig(), md_path,
                                types=['WeightTraining'])[0].file_data_text
    head = text[text.index('<!-- strength-head -->'):text.index('<!-- /strength-head -->')]
    assert '## Studio' in head
    assert ('Total weight = 11540 kg, effort sets = 67.1, exercises = 23, '
            'sets = 51 (14 warmup), duration = 1:00 h, RPE = 6, calories = 410 kcal') in head
    assert '![Effort sets per muscle group](j-figures/i16.svg)' in head
    assert text.index('<!-- strength-sets -->') < text.index('|Leg press links|')
    assert text.index('|Leg press links|') < text.index('Felt good')
    assert (tmp_path / 'j-figures' / 'i16.svg').is_file()
    assert (tmp_path / 'j-figures' / 'i16.pdf').read_bytes().startswith(b'%PDF')


def test_session_without_strength_has_no_figure_or_table(archive_dir, tmp_path):
    md_path = tmp_path / 'j.md'
    text = render.build_journal(load_archive(archive_dir), JournalConfig(), md_path,
                                types=['WeightTraining'])[0].file_data_text
    assert '## Strength' in text
    assert 'strength-head' not in text and 'strength-sets' not in text
    assert not (tmp_path / 'j-figures').exists()


def test_strength_filter_puts_figure_next_to_head(tmp_path):
    if shutil.which('pandoc') is None:
        pytest.skip('pandoc not installed')
    source = tmp_path / 'a.md'
    source.write_text('<!-- strength-head -->\n\n## Title\n\nNumbers\n\n![x](f/i1.svg)\n\n'
                      '<!-- /strength-head -->\n\n<!-- strength-sets -->\n\n'
                      '|A|B|C|D|E|\n|-|-|-|-|-|\n|1|2|3|4|5|\n')
    latex = subprocess.run(
        ['pandoc', '-f', 'gfm', '-t', 'latex', '--lua-filter', str(pandoc_strength_filter_file),
         str(source)], capture_output=True, text=True, check=True).stdout
    assert latex.index('\\begin{minipage}') < latex.index('Title') < latex.index('f/i1.pdf')
    assert 'i1.svg' not in latex
    assert '\\small' in latex and '0.4000' in latex
