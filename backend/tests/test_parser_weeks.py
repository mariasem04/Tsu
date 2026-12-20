from datetime import date

from backend.parser.weeks import (
    compare_week_grids,
    parse_institute_week_grid,
    parse_week_table_cells,
    resolve_week_parity,
)

SAMPLE_INSTITUTE_HTML = (
    '<table>'
    '<tr><th>Числитель</th><th>Знаменатель</th></tr>'
    '<tr><td>09.11.2026-15.11.2026</td><td>16.11.2026-22.11.2026</td></tr>'
    '<tr><td>23.11.2026-29.11.2026</td><td>30.12.2026-06.12.2026</td></tr>'
    '<tr><td>07.12.2026-13.12.2026</td><td>14.12.2026-20.12.2026</td></tr>'
    '</table>'
)

SAMPLE_OTHER_HTML = (
    '<table>'
    '<tr><th>ЧИСЛИТЕЛЬ</th><th>ЗНАМЕНАТЕЛЬ</th></tr>'
    '<tr><td>09.11.2026 – 15.11.2026</td><td>16.11.2026 – 22.11.2026</td></tr>'
    '<tr><td>23.11.2026 – 29.11.2026</td><td>30.11.2026 – 06.12.2026</td></tr>'
    '<tr><td>07.12.2026 – 13.12.2026</td><td>14.12.2026 – 20.12.2026</td></tr>'
    '</table>'
)


def test_parse_institute_week_grid_handles_intervals_and_anomalies() -> None:
    intervals, anomalies, _ = parse_institute_week_grid(SAMPLE_INSTITUTE_HTML)
    assert len(intervals) == 5
    assert len(anomalies) == 1
    assert anomalies[0].raw_text == '30.12.2026-06.12.2026'
    assert anomalies[0].parity == 'even'


def test_resolve_week_parity_respects_sunday_boundary_and_outside_dates() -> None:
    intervals, _, _ = parse_institute_week_grid(SAMPLE_INSTITUTE_HTML)

    mon_odd = resolve_week_parity(date(2026, 11, 9), intervals)
    assert mon_odd.status == 'odd'
    assert mon_odd.label == 'нечётная'

    sun_odd = resolve_week_parity(date(2026, 11, 15), intervals)
    assert sun_odd.status == 'odd'
    assert sun_odd.label == 'нечётная'

    mon_even = resolve_week_parity(date(2026, 11, 16), intervals)
    assert mon_even.status == 'even'
    assert mon_even.label == 'чётная'

    sun_even = resolve_week_parity(date(2026, 11, 22), intervals)
    assert sun_even.status == 'even'
    assert sun_even.label == 'чётная'

    outside = resolve_week_parity(date(2026, 8, 15), intervals)
    assert outside.status == 'undefined'
    assert outside.label == 'неделя не определена'
    assert outside.interval is None

    gap_date = resolve_week_parity(date(2026, 12, 2), intervals)
    assert gap_date.status == 'undefined'
    assert gap_date.label == 'неделя не определена'


def test_compare_week_grids_records_discrepancies() -> None:
    _, _, inst_cells = parse_institute_week_grid(SAMPLE_INSTITUTE_HTML)
    other_cells = parse_week_table_cells(SAMPLE_OTHER_HTML)

    diffs = compare_week_grids(
        institute_cells=inst_cells,
        subdivision_name='ИМиЗ',
        subdivision_url='https://example.test/med',
        other_cells=other_cells,
    )
    assert len(diffs) == 1
    assert diffs[0].row_index == 2
    assert diffs[0].parity == 'even'
    assert diffs[0].institute_raw == '30.12.2026-06.12.2026'
    assert diffs[0].other_raw == '30.11.2026 – 06.12.2026'


def test_compare_week_grids_flags_missing_table() -> None:
    _, _, inst_cells = parse_institute_week_grid(SAMPLE_INSTITUTE_HTML)
    diffs = compare_week_grids(
        institute_cells=inst_cells,
        subdivision_name='ФИПиФ',
        subdivision_url='https://example.test/history',
        other_cells=[],
    )
    assert len(diffs) == 1
    assert 'не найдена' in diffs[0].reason
