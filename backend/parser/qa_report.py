from collections import Counter
from datetime import date, datetime, timezone

from backend.parser.models import (
    DeferredCellRecord,
    GroupSummary,
    LessonRecord,
    QaReport,
    RejectedFileRecord,
    SourceFileMeta,
    WeekInterval,
)
from backend.parser.weeks import resolve_week_parity


def build_qa_report(
    deferred_cells: list[DeferredCellRecord],
    rejected_files: list[RejectedFileRecord],
    collected_at: datetime | None = None,
) -> QaReport:
    rejected_ids = {item.file_id for item in rejected_files}
    clean_deferred = [
        cell for cell in deferred_cells if cell.source_file_id not in rejected_ids
    ]
    counts = Counter(cell.reason for cell in clean_deferred)
    return QaReport(
        collected_at=collected_at or datetime.now(timezone.utc),
        rejected_files_count=len(rejected_files),
        deferred_cells_count=len(clean_deferred),
        deferred_by_reason=dict(sorted(counts.items())),
        deferred_cells=clean_deferred,
    )


def build_group_summaries(
    source_files: list[SourceFileMeta],
    lessons: list[LessonRecord],
    deferred_cells: list[DeferredCellRecord],
) -> list[GroupSummary]:
    lessons_by_file = Counter(item.source_file_id for item in lessons)
    deferred_by_file = Counter(item.source_file_id for item in deferred_cells)
    summaries: list[GroupSummary] = []
    for meta in source_files:
        if meta.status != 'ok':
            continue
        summaries.append(
            GroupSummary(
                group_code=meta.group_code,
                faculty=meta.faculty,
                faculty_slug=meta.faculty_slug,
                education_level=meta.education_level,
                source_file_id=meta.file_id,
                source_url=meta.source_url,
                lessons_count=lessons_by_file[meta.file_id],
                deferred_cells_count=deferred_by_file[meta.file_id],
            )
        )
    summaries.sort(key=lambda item: (item.faculty, item.group_code))
    return summaries


def filter_lessons_for_group_on_date(
    lessons: list[LessonRecord],
    group_code: str,
    target_date: date,
    week_intervals: list[WeekInterval],
) -> list[LessonRecord]:
    if target_date.weekday() == 6:
        return []
    parity_result = resolve_week_parity(target_date, week_intervals)
    if parity_result.status == 'undefined':
        return []
    group_lessons = [item for item in lessons if item.group_code == group_code]
    exact_dated = [item for item in group_lessons if item.lesson_date == target_date]
    if exact_dated:
        return sorted(exact_dated, key=lambda item: (item.pair_number, item.subgroup or ''))
    target_weekday = target_date.weekday() + 1
    timeless = [
        item
        for item in group_lessons
        if item.lesson_date is None
        and item.weekday_index == target_weekday
        and item.week_parity in ('both', parity_result.status)
    ]
    return sorted(timeless, key=lambda item: (item.pair_number, item.subgroup or ''))
