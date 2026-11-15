import csv
from datetime import date

from iicu_activity_journal import archive as ar
from iicu_activity_journal.activitystore import read_activities, write_activities
from iicu_activity_journal.store import read_json_gz


def test_date_chunks_cover_range_without_overlap():
    chunks = list(ar.date_chunks(date(2020, 1, 1), date(2020, 1, 10), 4))
    assert chunks == [(date(2020, 1, 1), date(2020, 1, 4)),
                      (date(2020, 1, 5), date(2020, 1, 8)),
                      (date(2020, 1, 9), date(2020, 1, 10))]


def test_activities_sorted_and_deduplicated(make_client, tmp_path):
    rows = [{'id': 'i2', 'start_date_local': '2020-02-01T00:00:00'},
            {'id': 'i1', 'start_date_local': '2020-01-01T00:00:00'},
            {'id': 'i2', 'start_date_local': '2020-02-01T00:00:00'}]
    client, _ = make_client({'/activities': rows, '/activities.csv': []})
    result = ar.archive_activities(client, tmp_path, date(2020, 1, 1), date(2020, 3, 1))
    assert [a['id'] for a in result] == ['i1', 'i2']
    assert [a['id'] for a in read_activities(tmp_path)] == ['i1', 'i2']


def test_per_activity_refresh_rules(make_client, tmp_path, activities):
    directory = tmp_path / 'activity-messages'
    client, session = make_client({'/messages': [{'id': 1, 'content': 'hello'}]})
    today = date(2026, 11, 12)
    kwargs = dict(label='message', pause=0, today=today, sleep=lambda _s: None)
    endpoint = 'activity/{id}/messages'

    loaded, failed = ar.sync_per_activity(client, activities, directory, endpoint, **kwargs)
    assert (loaded, failed) == (2, 0)
    assert read_json_gz(directory / 'i1.json.gz')[0]['content'] == 'hello'

    # Second run: only the recent activity is fetched again.
    session.calls.clear()
    loaded, _ = ar.sync_per_activity(client, activities, directory, endpoint, **kwargs)
    assert loaded == 1 and 'i2' in session.calls[0][0]

    # --force fetches everything.
    loaded, _ = ar.sync_per_activity(client, activities, directory, endpoint,
                                     force=True, **kwargs)
    assert loaded == 2


def test_failed_fetch_is_counted_not_fatal(make_client, tmp_path, activities):
    client, _ = make_client({})  # everything 404
    loaded, failed = ar.sync_per_activity(
        client, activities, tmp_path / 'd', 'activity/{id}', label='detail',
        pause=0, sleep=lambda _s: None)
    assert (loaded, failed) == (0, 2)


def test_events_and_gear_saved_sorted(make_client, tmp_path):
    client, _ = make_client({
        '/events': [{'id': 2, 'category': 'NOTE', 'start_date_local': '2021-01-01T00:00:00'},
                    {'id': 1, 'category': 'HOLIDAY', 'start_date_local': '2020-01-01T00:00:00'}],
        '/gear': [{'id': 'g2', 'name': 'Z'}, {'id': 'g1', 'name': 'A', 'distance': 1234}],
    })
    ar.archive_events(client, tmp_path, date(2020, 1, 1), date(2021, 1, 1))
    assert [e['id'] for e in read_json_gz(tmp_path / 'events.json.gz')] == [1, 2]
    ar.archive_gear(client, tmp_path)
    assert [g['id'] for g in read_json_gz(tmp_path / 'gear.json.gz')] == ['g1', 'g2']


def test_wellness_csv_only_rows_with_hrv(make_client, tmp_path):
    client, _ = make_client({'/wellness': [
        {'id': '2024-01-02', 'hrv': 55.5, 'baevskySI': 80},
        {'id': '2024-01-01', 'weight': 70},
    ]})
    ar.archive_wellness(client, tmp_path, date(2024, 1, 1), date(2024, 1, 2))
    assert len(read_json_gz(tmp_path / 'wellness.json.gz')) == 2
    with open(tmp_path / ar.HRV_CSV_NAME, newline='', encoding='utf-8') as fh:
        rows = list(csv.reader(fh))
    assert rows == [['date', 'hrv_rmssd', 'hrv_sdnn', 'baevsky_si'],
                    ['2024-01-02', '55.5', '', '80']]


def test_partial_run_extends_instead_of_replacing(make_client, tmp_path):
    write_activities(tmp_path, [
        {'id': 'i1', 'start_date_local': '2020-01-01T10:00:00', 'name': 'old'},
        {'id': 'i2', 'start_date_local': '2026-10-05T10:00:00', 'name': 'stale'},
        {'id': 'i3', 'start_date_local': '2026-10-06T10:00:00', 'name': 'deleted at source'},
    ])
    client, _ = make_client({'/activities': [
        {'id': 'i2', 'start_date_local': '2026-10-05T10:00:00', 'name': 'fresh'}]})
    ar.archive_activities(client, tmp_path, date(2026, 10, 1), date(2026, 11, 1))
    saved = {a['id']: a['name'] for a in read_activities(tmp_path)}
    assert saved == {'i1': 'old', 'i2': 'fresh'}
    assert not (tmp_path / 'activities.csv.gz').exists()


def test_partial_wellness_run_keeps_older_days(make_client, tmp_path):
    from iicu_activity_journal.store import write_json_gz
    write_json_gz(tmp_path / 'wellness.json.gz', [{'id': '2020-01-01', 'hrv': 40}])
    client, _ = make_client({'/wellness': [{'id': '2026-10-02', 'hrv': 60}]})
    ar.archive_wellness(client, tmp_path, date(2026, 10, 1), date(2026, 10, 3))
    assert [r['id'] for r in read_json_gz(tmp_path / 'wellness.json.gz')] == [
        '2020-01-01', '2026-10-02']
    csv_text = (tmp_path / ar.HRV_CSV_NAME).read_text()
    assert '2020-01-01,40' in csv_text and '2026-10-02,60' in csv_text


def test_hrv_csv_keeps_rows_from_an_older_csv(make_client, tmp_path):
    (tmp_path / ar.HRV_CSV_NAME).write_text(
        'date,hrv_rmssd,hrv_sdnn,baevsky_si\n2019-05-05,33,,70\n')
    client, _ = make_client({'/wellness': [{'id': '2026-10-02', 'hrv': 60}]})
    ar.archive_wellness(client, tmp_path, date(2026, 10, 1), date(2026, 10, 3))
    text = (tmp_path / ar.HRV_CSV_NAME).read_text()
    assert '2019-05-05,33,,70' in text and '2026-10-02,60' in text


def test_activities_are_stored_per_month(tmp_path):
    from iicu_activity_journal.store import write_json_gz
    legacy = [
        {'id': 'i1', 'start_date_local': '2026-09-30T10:00:00'},
        {'id': 'i2', 'start_date_local': '2026-10-01T10:00:00'},
        {'id': 'i3', 'start_date_local': '2026-10-02T10:00:00'},
        {'id': 'i4'},
    ]
    write_json_gz(tmp_path / 'activities.json.gz', legacy)
    assert [a['id'] for a in read_activities(tmp_path)] == ['i4', 'i1', 'i2', 'i3']

    assert write_activities(tmp_path, read_activities(tmp_path)) == 3
    assert not (tmp_path / 'activities.json.gz').exists()
    names = sorted(p.name for p in (tmp_path / 'activities').iterdir())
    assert names == ['2026-09.json.gz', '2026-10.json.gz', 'undated.json.gz']
    assert [a['id'] for a in read_json_gz(tmp_path / 'activities' / '2026-10.json.gz')] == [
        'i2', 'i3']

    # A month that is empty after a refresh disappears; unchanged files stay byte-identical.
    before = (tmp_path / 'activities' / '2026-09.json.gz').read_bytes()
    write_activities(tmp_path, [a for a in read_activities(tmp_path) if a['id'] != 'i4'])
    assert not (tmp_path / 'activities' / 'undated.json.gz').exists()
    assert (tmp_path / 'activities' / '2026-09.json.gz').read_bytes() == before


def test_migrate_command(archive_dir):
    from click.testing import CliRunner

    from iicu_activity_journal.cli import main
    result = CliRunner().invoke(main, ['archive', 'migrate', '--archive-dir', str(archive_dir)])
    assert result.exit_code == 0, result.output
    assert not (archive_dir / 'activities.json.gz').exists()
    assert (archive_dir / 'activities' / '2026-05.json.gz').is_file()
    result = CliRunner().invoke(main, ['gear', '--archive-dir', str(archive_dir)])
    assert result.exit_code == 0, result.output
