import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from backend.parser.pdf_backend import open_pdf
from backend.parser.pipeline import run_parser_pipeline


def _make_simple_pdf() -> bytes:
    document = open_pdf()
    page = document.new_page()
    page.insert_text((72.0, 72.0), 'Schedule 0401/2004')
    raw = document.tobytes()
    document.close()
    return raw


def test_run_parser_pipeline_writes_all_processed_artifacts(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level('INFO', logger='backend.parser.pipeline')
    root_url = 'https://example.test/schedule/'
    fite_url = 'https://example.test/schedule/fite/'
    weeks_url = 'https://example.test/weeks/'
    other_weeks_url = 'https://example.test/other_weeks/'
    bells_url = 'https://example.test/bells/'
    buildings_url = 'https://example.test/buildings/'
    good_pdf_url = 'https://example.test/files/0401-2004.pdf'
    bad_pdf_url = 'https://example.test/files/0401-2005.pdf'

    pages: dict[str, bytes] = {
        root_url: (
            '<a href="/schedule/fite/">Факультет информационных технологий и экономики</a>'
        ).encode('utf-8'),
        fite_url: (
            '<h1>Факультет информационных технологий и экономики</h1>'
            '<h3><b>Очная форма обучения</b></h3>'
            '<h4><b>БАКАЛАВРИАТ</b></h4>'
            '<p><a href="/files/0401-2004.pdf">0401/2004</a> '
            '<a href="/files/0401-2005.pdf">0401/2005</a></p>'
            '<h3><b>Очно-заочная форма обучения</b></h3>'
            '<p><a href="/files/0401-3160.pdf">0401/3160</a></p>'
        ).encode('utf-8'),
        weeks_url: (
            '<table>'
            '<tr><th>Числитель</th><th>Знаменатель</th></tr>'
            '<tr><td>07.12.2026-13.12.2026</td><td>14.12.2026-20.12.2026</td></tr>'
            '</table>'
        ).encode('utf-8'),
        other_weeks_url: (
            '<table>'
            '<tr><th>Числитель</th><th>Знаменатель</th></tr>'
            '<tr><td>07.12.2026-13.12.2026</td><td>14.12.2026-21.12.2026</td></tr>'
            '</table>'
        ).encode('utf-8'),
        bells_url: (
            '<table>'
            '<tr><th>Высшее образование</th></tr>'
            '<tr><td>1 пара 9.00 - 10.30</td></tr>'
            '<tr><td>2 пара 10.40 - 12.10</td></tr>'
            '</table>'
        ).encode('utf-8'),
        buildings_url: (
            '<table>'
            '<tr><th>Учебный корпус</th><th>Адрес</th><th>Подразделение</th></tr>'
            '<tr><td>№ 4</td><td>ул. Советская, д.6</td><td>ИЭИТиКИ</td></tr>'
            '</table>'
        ).encode('utf-8'),
        good_pdf_url: _make_simple_pdf(),
        bad_pdf_url: b'corrupted-file',
    }

    def fake_fetcher(url: str) -> bytes:
        return pages[url]

    summary = run_parser_pipeline(
        data_dir=tmp_path / 'data',
        schedule_root_url=root_url,
        weeks_url=weeks_url,
        other_week_sources=(('other', 'Другой институт', other_weeks_url),),
        bells_url=bells_url,
        buildings_url=buildings_url,
        fetcher=fake_fetcher,
        collected_at=datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc),
    )

    assert summary.total_discovered_files == 2
    assert summary.files_ok == 1
    assert summary.files_rejected == 1
    assert summary.week_intervals_count == 2
    assert summary.week_discrepancies_count == 1
    assert summary.bell_slots_count == 2
    assert summary.buildings_count == 1
    assert 'Начат парсинг расписания' in caplog.text
    assert 'Разбор файла 1/1' in caplog.text
    assert 'PDF не взят: группа=0401/2005' in caplog.text
    assert 'Парсинг завершён' in caplog.text

    processed = tmp_path / 'data' / 'processed'
    expected_files = (
        'source_files.json',
        'rejected_files.json',
        'week_grid.json',
        'bell_schedule.json',
        'buildings.json',
        'groups.json',
        'lessons.json',
        'qa_report.json',
        'summary.json',
    )
    for filename in expected_files:
        path = processed / filename
        assert path.exists()
        json.loads(path.read_text(encoding='utf-8'))
