from collections.abc import Iterator
from datetime import date, datetime, timezone

import pytest
from sqlalchemy.orm import Session

from backend.storage.db import Base, engine
from backend.storage.models import Group, Lesson, SourceFile, WeekInterval

GROUP_CODE = "0401/1003"
SOURCE_FILE_ID = "test-source"
SOURCE_URL = "https://example.test/schedule.pdf"


@pytest.fixture
def database() -> Iterator[None]:
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    with Session(engine) as session:
        session.add(
            SourceFile(
                file_id=SOURCE_FILE_ID,
                faculty="ФИТиЭ",
                faculty_slug="fitie",
                education_level="бакалавриат",
                group_code=GROUP_CODE,
                source_url=SOURCE_URL,
                local_filename="schedule.pdf",
                collected_at=datetime(2026, 11, 1, tzinfo=timezone.utc),
                status="parsed",
                sha256="0" * 64,
                file_size_bytes=1024,
                page_count=1,
            )
        )
        session.flush()
        session.add(
            Group(
                group_code=GROUP_CODE,
                faculty="ФИТиЭ",
                faculty_slug="fitie",
                education_level="бакалавриат",
                source_file_id=SOURCE_FILE_ID,
                source_url=SOURCE_URL,
            )
        )
        session.flush()
        session.add_all(
            [
                WeekInterval(
                    start_date=date(2026, 11, 9),
                    end_date=date(2026, 11, 15),
                    parity="odd",
                    raw_text="09.11.2026-15.11.2026",
                    source_url="https://example.test/weeks",
                ),
                WeekInterval(
                    start_date=date(2026, 11, 16),
                    end_date=date(2026, 11, 22),
                    parity="even",
                    raw_text="16.11.2026-22.11.2026",
                    source_url="https://example.test/weeks",
                ),
            ]
        )
        session.add(
            Lesson(
                lesson_id="test-lesson",
                source_file_id=SOURCE_FILE_ID,
                source_url=SOURCE_URL,
                faculty="ФИТиЭ",
                education_level="бакалавриат",
                group_code=GROUP_CODE,
                day_of_week="понедельник",
                weekday_index=1,
                week_parity="even",
                pair_number=1,
                start_time="09:00",
                end_time="10:30",
                subject="Математический анализ",
                lesson_type="лекция",
                teacher="Иванов И. И.",
                room_raw_code="101 - К9",
                room_normalized_code="101к9",
                room_number="101",
                building_number=9,
                building_label="К9",
                building_address="ул. Тестовая, 1",
                address_status="адрес найден",
                building_matched=True,
                raw_cell_text="Математический анализ",
            )
        )
        session.commit()
    yield
    Base.metadata.drop_all(engine)
