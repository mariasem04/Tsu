import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel

from backend.parser.fetcher import (
    INSTITUTE_SCHEDULE_ROOT_URL,
    BytesFetcher,
    collect_institute_pdfs,
)
from backend.parser.models import (
    BellScheduleData,
    BuildingsData,
    DeferredCellRecord,
    LessonRecord,
    ParseSummary,
    WeekGridData,
)
from backend.parser.pdf_parser import parse_schedule_pdf
from backend.parser.qa_report import build_group_summaries, build_qa_report
from backend.parser.references import (
    BELLS_URL,
    BUILDINGS_URL,
    collect_bell_schedule,
    collect_buildings,
)
from backend.parser.weeks import (
    INSTITUTE_WEEKS_URL,
    OTHER_SUBDIVISION_WEEK_SOURCES,
    collect_week_grid,
)

logger = logging.getLogger(__name__)


def _write_json(path: Path, payload: object) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2) + '\n'
    path.write_bytes(text.encode('utf-8'))


def _dump_models(items: list[BaseModel]) -> list[dict[str, object]]:
    return [item.model_dump(mode='json') for item in items]


def run_parser_pipeline(
    data_dir: Path,
    schedule_root_url: str = INSTITUTE_SCHEDULE_ROOT_URL,
    weeks_url: str = INSTITUTE_WEEKS_URL,
    other_week_sources: tuple[tuple[str, str, str], ...] = OTHER_SUBDIVISION_WEEK_SOURCES,
    bells_url: str = BELLS_URL,
    buildings_url: str = BUILDINGS_URL,
    fetcher: BytesFetcher | None = None,
    force_download: bool = False,
    collected_at: datetime | None = None,
) -> ParseSummary:
    logger.info(
        'Начат парсинг расписания: data_dir=%s, force_download=%s',
        data_dir,
        force_download,
    )
    raw_dir = data_dir / 'raw'
    processed_dir = data_dir / 'processed'
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    timestamp = collected_at or datetime.now(timezone.utc)

    logger.info('Получение списка опубликованных PDF и файлов расписания')
    source_files, rejected_files = collect_institute_pdfs(
        raw_dir=raw_dir,
        root_url=schedule_root_url,
        fetcher=fetcher,
        force_download=force_download,
        collected_at=timestamp,
    )
    logger.info(
        'PDF обработаны: найдено=%d, доступно=%d, отклонено=%d',
        len(source_files),
        sum(1 for item in source_files if item.status == 'ok'),
        len(rejected_files),
    )
    for rejected in rejected_files:
        logger.warning(
            'PDF не взят: группа=%s, статус=%s, причина=%s',
            rejected.group_code,
            rejected.status,
            rejected.reason,
        )

    logger.info('Получение сетки недель института и сверка сеток')
    try:
        week_grid = collect_week_grid(
            raw_dir=raw_dir,
            institute_url=weeks_url,
            other_sources=other_week_sources,
            fetcher=fetcher,
            force_download=force_download,
            collected_at=timestamp,
        )
    except Exception as exc:
        logger.warning('Сетка недель недоступна: %s. Продолжается разбор локальных данных', exc)
        week_grid = WeekGridData(source_url=weeks_url, collected_at=timestamp)

    logger.info(
        'Сетка недель обработана: интервалов=%d, аномалий=%d, расхождений=%d',
        len(week_grid.intervals),
        len(week_grid.anomalies),
        len(week_grid.discrepancies),
    )
    logger.info('Получение времени звонков и сведений о корпусах')
    try:
        bell_schedule = collect_bell_schedule(
            raw_dir=raw_dir,
            source_url=bells_url,
            fetcher=fetcher,
            force_download=force_download,
            collected_at=timestamp,
        )
    except Exception as exc:
        logger.warning('Расписание звонков недоступно: %s. Время пар не будет подставлено', exc)
        bell_schedule = BellScheduleData(source_url=bells_url, collected_at=timestamp)

    try:
        buildings = collect_buildings(
            raw_dir=raw_dir,
            source_url=buildings_url,
            fetcher=fetcher,
            force_download=force_download,
            collected_at=timestamp,
        )
    except Exception as exc:
        logger.warning(
            'Справочник корпусов недоступен: %s. Адреса корпусов не будут подставлены',
            exc,
        )
        buildings = BuildingsData(source_url=buildings_url, collected_at=timestamp)
    logger.info(
        'Справочники обработаны: пар=%d, корпусов=%d',
        len(bell_schedule.slots),
        len(buildings.buildings),
    )

    buildings_by_number = {item.building_number: item for item in buildings.buildings}
    pdfs_dir = raw_dir / 'pdfs'

    all_lessons: list[LessonRecord] = []
    all_deferred: list[DeferredCellRecord] = []

    parseable_files = [
        item for item in source_files if item.status == 'ok' and item.local_filename is not None
    ]
    logger.info('Начат разбор PDF: файлов=%d', len(parseable_files))
    for file_index, meta in enumerate(parseable_files, start=1):
        if meta.status != 'ok' or meta.local_filename is None:
            continue
        pdf_path = pdfs_dir / meta.local_filename
        logger.info(
            'Разбор файла %d/%d: группа=%s, файл=%s',
            file_index,
            len(parseable_files),
            meta.group_code,
            meta.local_filename,
        )
        file_lessons, file_deferred = parse_schedule_pdf(
            pdf_path=pdf_path,
            source_meta=meta,
            bell_slots=bell_schedule.slots,
            buildings_by_number=buildings_by_number,
            week_intervals=week_grid.intervals,
        )
        all_lessons.extend(file_lessons)
        all_deferred.extend(file_deferred)
        logger.info(
            'Файл разобран: группа=%s, занятий=%d, отложенных ячеек=%d',
            meta.group_code,
            len(file_lessons),
            len(file_deferred),
        )

    groups = build_group_summaries(source_files, all_lessons, all_deferred)
    qa_report = build_qa_report(all_deferred, rejected_files, collected_at=timestamp)

    summary = ParseSummary(
        collected_at=timestamp,
        total_discovered_files=len(source_files),
        files_ok=sum(1 for item in source_files if item.status == 'ok'),
        files_rejected=len(rejected_files),
        total_groups=len(groups),
        total_lessons=len(all_lessons),
        total_deferred_cells=qa_report.deferred_cells_count,
        week_intervals_count=len(week_grid.intervals),
        week_anomalies_count=len(week_grid.anomalies),
        week_discrepancies_count=len(week_grid.discrepancies),
        bell_slots_count=len(bell_schedule.slots),
        buildings_count=len(buildings.buildings),
    )

    logger.info('Запись подготовленных файлов в %s', processed_dir)
    _write_json(processed_dir / 'source_files.json', _dump_models(list(source_files)))
    _write_json(processed_dir / 'rejected_files.json', _dump_models(list(rejected_files)))
    _write_json(processed_dir / 'week_grid.json', week_grid.model_dump(mode='json'))
    _write_json(processed_dir / 'bell_schedule.json', bell_schedule.model_dump(mode='json'))
    _write_json(processed_dir / 'buildings.json', buildings.model_dump(mode='json'))
    _write_json(processed_dir / 'groups.json', _dump_models(list(groups)))
    _write_json(processed_dir / 'lessons.json', _dump_models(list(all_lessons)))
    _write_json(processed_dir / 'qa_report.json', qa_report.model_dump(mode='json'))
    _write_json(processed_dir / 'summary.json', summary.model_dump(mode='json'))

    logger.info(
        'Парсинг завершён: групп=%d, PDF=%d, занятий=%d, отложенных ячеек=%d, файлов не взято=%d',
        summary.total_groups,
        summary.total_discovered_files,
        summary.total_lessons,
        summary.total_deferred_cells,
        summary.files_rejected,
    )

    return summary
