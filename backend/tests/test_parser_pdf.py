from datetime import date, datetime, timezone
from pathlib import Path

from backend.parser.cell_parser import parse_cell_content
from backend.parser.models import (
    BellSlot,
    BuildingRecord,
    DeferredCellRecord,
    LessonRecord,
    RejectedFileRecord,
    SourceFileMeta,
    WeekInterval,
)
from backend.parser.pdf_backend import open_pdf
from backend.parser.pdf_parser import parse_day_header, parse_schedule_pdf, parse_slot_header
from backend.parser.qa_report import (
    build_group_summaries,
    build_qa_report,
    filter_lessons_for_group_on_date,
)


def _sample_bells() -> list[BellSlot]:
    return [
        BellSlot(
            pair_number=1,
            start_time='09:00',
            end_time='10:30',
            raw_text='1 пара 9.00 - 10.30',
        ),
        BellSlot(
            pair_number=2,
            start_time='10:40',
            end_time='12:10',
            raw_text='2 пара 10.40 - 12.10',
        ),
        BellSlot(
            pair_number=3,
            start_time='12:30',
            end_time='14:00',
            raw_text='3 пара 12.30 - 14.00',
        ),
    ]


def _sample_buildings() -> dict[int, BuildingRecord]:
    return {
        4: BuildingRecord(
            building_number=4,
            label='№ 4',
            address='ул. Советская, д.6',
            address_status='found',
            department_name='ИЭИТиКИ',
            raw_building='№ 4',
            raw_address='ул. Советская, д.6',
        ),
    }


def test_cell_parity_plain_fraction_and_empty_halves() -> None:
    plain = parse_cell_content('Базы данных (Лекции)\nПрофессор, д.н., Соловьев Д. С.')
    assert plain.defer_reason is None
    assert len(plain.entries) == 1
    assert plain.entries[0].week_parity == 'both'
    assert plain.entries[0].subject == 'Базы данных'
    assert plain.entries[0].lesson_type == 'Лекции'
    assert plain.entries[0].teacher == 'Профессор, д.н., Соловьев Д. С.'

    by_line = parse_cell_content(
        'Физика (Лекции)\nИванов И. И.\n-----\nХимия (Практ. раб.)\nПетров П. П.'
    )
    assert by_line.defer_reason is None
    assert [e.week_parity for e in by_line.entries] == ['odd', 'even']
    assert [e.subject for e in by_line.entries] == ['Физика', 'Химия']

    by_slash = parse_cell_content(
        'Физика (Лекции)\nИванов И. И. / Химия (Практ. раб.)\nПетров П. П.'
    )
    assert by_slash.defer_reason is None
    assert [e.week_parity for e in by_slash.entries] == ['odd', 'even']

    odd_only = parse_cell_content('Физика (Лекции)\nИванов И. И.\n-----\n')
    assert odd_only.defer_reason is None
    assert len(odd_only.entries) == 1
    assert odd_only.entries[0].week_parity == 'odd'

    even_only = parse_cell_content('— / Химия (Практ. раб.)\nПетров П. П.')
    assert even_only.defer_reason is None
    assert len(even_only.entries) == 1
    assert even_only.entries[0].week_parity == 'even'


def test_cell_defers_all_required_ambiguous_and_unreadable_cases() -> None:
    slash_in_word = parse_cell_content('UI/UX дизайн (Лекции)\nИванов И. И.')
    assert slash_in_word.defer_reason == 'slash_in_subject'
    assert slash_in_word.entries == []

    slash_in_title = parse_cell_content('Физика / Химия (Лекции)\nИванов И. И.')
    assert slash_in_title.defer_reason == 'slash_in_subject'

    two_slashes = parse_cell_content('А (Лекции) / Б (Практ. раб.) / В (Лаб. раб.)')
    assert two_slashes.defer_reason == 'two_fractions'

    line_and_slash = parse_cell_content('А (Лекции) / Б (Лекции)\n-----\nВ (Лаб. раб.)')
    assert line_and_slash.defer_reason == 'two_fractions'

    subgroup_and_fraction = parse_cell_content(
        '1 п/г Алгебра (Практ. раб.) / 2 п/г Геометрия (Практ. раб.)'
    )
    assert subgroup_and_fraction.defer_reason == 'subgroup_mixed_with_fraction'

    unreadable = parse_cell_content('??? ### \ufffd')
    assert unreadable.defer_reason == 'unreadable_text'

    teacher_only = parse_cell_content('Доцент, к.н., Клыгина Е. В.')
    assert teacher_only.defer_reason == 'unreadable_text'


def test_cell_preserves_printed_subgroup() -> None:
    with_pg = parse_cell_content('1 п/г Программирование (Лаб. раб.)\nДоцент, Петров А. А.')
    assert with_pg.defer_reason is None
    assert len(with_pg.entries) == 1
    assert with_pg.entries[0].subgroup == '1 п/г'
    assert with_pg.entries[0].subject == 'Программирование'

    with_code = parse_cell_content(
        'Китайский язык ИК 21-01 (Лаб. раб.) - Ассистент, Чжан Ю.'
    )
    assert with_code.defer_reason is None
    assert with_code.entries[0].subgroup == 'ИК 21-01'
    assert with_code.entries[0].subject == 'Китайский язык'
    assert with_code.entries[0].teacher == 'Ассистент, Чжан Ю.'


def test_parse_day_header_handles_biweekly_clipped_and_single_dates() -> None:
    bi = parse_day_header('Понедельник 09.11.2026 / 16.11.2026')
    assert bi is not None
    assert bi.day_of_week == 'Понедельник'
    assert bi.odd_date == date(2026, 11, 9)
    assert bi.even_date == date(2026, 11, 16)
    assert bi.is_single_date is False

    clipped_right = parse_day_header('Четверг 10.12.2026 / 17.12.2')
    assert clipped_right is not None
    assert clipped_right.odd_date == date(2026, 12, 10)
    assert clipped_right.even_date == date(2026, 12, 17)

    clipped_left = parse_day_header('Среда .2026 / 16.12.2026')
    assert clipped_left is not None
    assert clipped_left.odd_date == date(2026, 12, 9)
    assert clipped_left.even_date == date(2026, 12, 16)

    one_sided = parse_day_header('Понедельник 21.12.2026 / -')
    assert one_sided is not None
    assert one_sided.odd_date == date(2026, 12, 21)
    assert one_sided.even_date is None

    single = parse_day_header('Среда 02.12.2026')
    assert single is not None
    assert single.is_single_date is True
    assert single.odd_date == date(2026, 12, 2)


def test_parse_slot_header_detects_number_and_bell_fallback() -> None:
    bells = _sample_bells()
    s1 = parse_slot_header('2 пара\n10:40 : 12:10', bells)
    assert s1 is not None
    assert s1.pair_number == 2

    s8 = parse_slot_header('8 урок\n15:05 : 15:50', bells)
    assert s8 is not None
    assert s8.pair_number == 8

    s_fallback = parse_slot_header('10:40 : 12:10', bells)
    assert s_fallback is not None
    assert s_fallback.pair_number == 2


def test_qa_report_keeps_rejected_files_separate_from_deferred_cells() -> None:
    now = datetime(2026, 12, 11, 16, 0, tzinfo=timezone.utc)
    rejected = [
        RejectedFileRecord(
            file_id='bad_file',
            faculty='ФИТиЭ',
            group_code='0401/9999',
            source_url='https://example.test/bad.pdf',
            collected_at=now,
            status='no_text_layer',
            reason='pdf не содержит текстового слоя',
        )
    ]
    deferred = [
        DeferredCellRecord(
            source_file_id='good_file',
            source_url='https://example.test/good.pdf',
            faculty='ФИТиЭ',
            group_code='0401/2004',
            page_number=1,
            row_index=3,
            raw_text='UI/UX (Лекции)',
            reason='slash_in_subject',
        ),
        DeferredCellRecord(
            source_file_id='bad_file',
            source_url='https://example.test/bad.pdf',
            faculty='ФИТиЭ',
            group_code='0401/9999',
            page_number=1,
            row_index=1,
            raw_text='???',
            reason='unreadable_text',
        ),
    ]
    report = build_qa_report(deferred, rejected, collected_at=now)
    assert report.rejected_files_count == 1
    assert report.deferred_cells_count == 1
    assert report.deferred_by_reason == {'slash_in_subject': 1}
    assert report.deferred_cells[0].source_file_id == 'good_file'


def test_build_group_summaries_and_date_filter() -> None:
    now = datetime(2026, 12, 11, 16, 0, tzinfo=timezone.utc)
    meta = SourceFileMeta(
        file_id='fite_0401_3004',
        faculty='ФИТиЭ',
        faculty_slug='fite',
        education_level='БАКАЛАВРИАТ',
        group_code='0401/3004',
        source_url='https://example.test/0401-3004.pdf',
        local_filename='fite__0401-3004.pdf',
        collected_at=now,
        status='ok',
    )
    lesson_mon = LessonRecord(
        lesson_id='l1',
        source_file_id='fite_0401_3004',
        source_url=meta.source_url,
        faculty='ФИТиЭ',
        education_level='БАКАЛАВРИАТ',
        group_code='0401/3004',
        day_of_week='Понедельник',
        weekday_index=1,
        lesson_date=date(2026, 12, 7),
        week_parity='odd',
        pair_number=3,
        start_time='12:30',
        end_time='14:00',
        subject='Программирование',
        lesson_type='Лаб. раб.',
        teacher='Доцент, Анурьева М. С.',
        subgroup=None,
        room=None,
        raw_cell_text='Программирование (Лаб. раб.)',
    )
    intervals = [
        WeekInterval(
            start_date=date(2026, 12, 7),
            end_date=date(2026, 12, 13),
            parity='odd',
            raw_text='07.12.2026-13.12.2026',
            source_url='https://example.test/weeks',
        )
    ]

    summaries = build_group_summaries([meta], [lesson_mon], [])
    assert len(summaries) == 1
    assert summaries[0].lessons_count == 1

    found = filter_lessons_for_group_on_date(
        [lesson_mon],
        '0401/3004',
        date(2026, 12, 7),
        intervals,
    )
    assert len(found) == 1
    assert (
        filter_lessons_for_group_on_date([lesson_mon], '0401/3004', date(2026, 12, 13), intervals)
        == []
    )
    assert (
        filter_lessons_for_group_on_date([lesson_mon], '0401/3004', date(2026, 12, 25), intervals)
        == []
    )


def test_parse_schedule_pdf_handles_empty_table_pdf(tmp_path: Path) -> None:
    pdf_path = tmp_path / 'plain.pdf'
    document = open_pdf()
    page = document.new_page()
    page.insert_text((72.0, 72.0), 'Header without table')
    pdf_path.write_bytes(document.tobytes())
    document.close()

    meta = SourceFileMeta(
        file_id='plain',
        faculty='ФИТиЭ',
        faculty_slug='fite',
        education_level='БАКАЛАВРИАТ',
        group_code='0401/0000',
        source_url='https://example.test/plain.pdf',
        local_filename='plain.pdf',
        collected_at=datetime(2026, 12, 11, 16, 0, tzinfo=timezone.utc),
        status='ok',
    )
    lessons, deferred = parse_schedule_pdf(
        pdf_path=pdf_path,
        source_meta=meta,
        bell_slots=_sample_bells(),
        buildings_by_number=_sample_buildings(),
        week_intervals=[],
    )
    assert lessons == []
    assert deferred == []
