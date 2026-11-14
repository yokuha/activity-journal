"""Gear evaluation with synthetic data."""

from datetime import date, datetime

from click.testing import CliRunner

from iicu_activity_journal.cli import main
from iicu_activity_journal.entries import Archive, Entry, Message
from iicu_activity_journal.gearconfig import GearConfig, Rule, Wheelset, load_gear_config
from iicu_activity_journal.gearlog import collect_notes, parse_lrs, parse_stand
from iicu_activity_journal.gearreport import build_gear_report, format_report

CONFIG = GearConfig(
    wheelsets=[Wheelset('CRC1400', ['CRC 1400'], 'Cross'), Wheelset('Aerycs', [], 'Road')],
    tyres={'G-One RX': ['Pro RX']},
    strip=['DT Swiss'],
    rules=[Rule('no gravel on the road bike', types=['GravelRide'], not_bikes=['Road']),
           Rule('long rides not on the city bike', min_km=25, not_bikes=['City'])],
)
GEAR = [{'id': 'b1', 'name': 'Road'}, {'id': 'b2', 'name': 'Cross'}, {'id': 'b3', 'name': 'City'}]


def ride(number, day, km, gear='b1', kind='Ride', notes=(), description=''):
    return Entry(
        id=f'i{number}', kind='activity', start=datetime.fromisoformat(f'{day}T10:00:00'),
        name=f'Ride {number}', type=kind, distance=km * 1000, moving_time=km * 120,
        gear_id=gear, note=description, messages=[Message('me', n) for n in notes])


LRS = 'IICU-LRS\nVR CRC1400 Pro RX 40-622 3,5 bar\nHR CRC 1400 Pro RX 40-622 3.8 bar'


def test_parse_lrs_handles_typos_and_aliases():
    entry = ride(1, '2026-10-01', 10, notes=[
        'IICU-LRS\nVR Aerycs DT Swiss Pro RX 40-622 3,5 bar\nVR Aerycs G-One RX 40-622 3 --> 3.5',
    ])
    note = collect_notes([entry])[0]
    uses, anomalies = parse_lrs(note, CONFIG)
    assert [(u.position, u.wheelset, u.tyre, u.pressure) for u in uses] == [
        ('front', 'Aerycs', 'G-One RX', 3.5), ('rear', 'Aerycs', 'G-One RX', 3.0)]
    assert len(anomalies) == 1

    uses, _ = parse_lrs(collect_notes([ride(2, '2026-10-02', 5, notes=[
        'IICU-LRS\nVR CRC1400 Pro RX 40-622\nVH CRC1400 Pro RX 40-622'])])[0], CONFIG)
    assert [u.position for u in uses] == ['front', 'rear']


def test_parse_stand():
    entry = ride(1, '2026-08-09', 0, notes=[
        'IICU-STAND\nLaufradsatz Aerycs: 1200 km, 50,5 h\nReifen VR Aerycs Pro RX 40-622: 800 km'])
    baselines = parse_stand(collect_notes([entry])[0], CONFIG)
    assert (baselines[0].kind, baselines[0].key, baselines[0].km, baselines[0].hours) == (
        'wheelset', 'Aerycs', 1200.0, 50.5)
    assert baselines[1].key == ('Aerycs', 'front', 'G-One RX', '40-622')


def test_report_bikes_wheelsets_and_hints():
    entries = [
        ride(1, '2026-09-01', 30, gear='b2', notes=[LRS]),
        ride(2, '2026-09-02', 40, gear='b3', kind='GravelRide'),
        ride(3, '2026-09-03', 50, gear='b1', kind='GravelRide', notes=[LRS]),
        ride(4, '2026-09-04', 12, gear=None),
        ride(5, '2026-09-05', 20, gear='b2', notes=[
            'IICU-EQUIPMENT\nKette gewachst. Sattel getauscht.']),
    ]
    report = build_gear_report(Archive({}, entries, gear=GEAR), CONFIG)
    assert round(report.bikes['Cross'].km) == 50
    assert len(report.no_bike) == 1
    assert round(report.wheelsets['CRC1400'].km) == 80
    hints = '\n'.join(report.hints)
    assert 'long rides not on the city bike' in hints
    assert 'no gravel on the road bike' in hints
    assert 'CRC1400 usually sits on Cross, activity has Road' in hints
    assert [e.kind for e in report.chains] == ['chain_wax']
    assert any('Sattel' in e.text for e in report.equipment)
    assert 'Wheelsets' in '\n'.join(format_report(report))


def test_baseline_and_until():
    entries = [
        ride(1, '2026-08-01', 100, gear='b2', notes=[LRS]),
        ride(2, '2026-08-09', 0, gear='b2',
             notes=['IICU-STAND\nLaufradsatz CRC1400: 500 km, 20 h']),
        ride(3, '2026-08-10', 30, gear='b2', notes=[LRS]),
        ride(4, '2026-09-10', 30, gear='b2', notes=[LRS]),
    ]
    report = build_gear_report(Archive({}, entries, gear=GEAR), CONFIG)
    assert round(report.wheelsets['CRC1400'].km) == 560 and report.wheelsets['CRC1400'].baseline
    report = build_gear_report(Archive({}, entries, gear=GEAR), CONFIG, until=date(2026, 8, 31))
    assert round(report.wheelsets['CRC1400'].km) == 530


def test_load_gear_config(tmp_path):
    path = tmp_path / 'gear.toml'
    path.write_text('strip=["X"]\n[wheelsets."A"]\naliases=["a b"]\nbike="Road"\n'
                    '[[rules]]\nname="r"\nmin_km=25\nnot_bikes=["City"]\n', encoding='utf-8')
    config = load_gear_config(path)
    assert config.wheelsets[0].aliases == ['a b'] and config.rules[0].min_km == 25
    assert load_gear_config(tmp_path / 'none.toml').wheelsets == []


def test_gear_command(archive_dir):
    result = CliRunner().invoke(main, ['gear', '--archive-dir', str(archive_dir)])
    assert result.exit_code == 0, result.output
    assert 'Bikes' in result.output
