import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

from backend.parser.fetcher import BytesFetcher, default_fetch_bytes, default_fetch_html
from backend.parser.models import (
    DateParityResult,
    IntervalParity,
    WeekAnomaly,
    WeekDiscrepancy,
    WeekGridData,
    WeekInterval,
)

INSTITUTE_WEEKS_URL = (
    'https://www.tsutmb.ru/institutes/culture/obuchenie/raspisanie/'
    'raspisanie-nedel-po-chislitelyu-i-znamenatelyu/'
)

OTHER_SUBDIVISION_WEEK_SOURCES: tuple[tuple[str, str, str], ...] = (
    (
        'imfit',
        'Инженерно-технический институт',
        'https://www.tsutmb.ru/institutes/imfit/obuchenie/raspisanie/raspredelenie-nedel/',
    ),
    (
        'med',
        'Институт медицины и здоровьесбережения',
        'https://www.tsutmb.ru/institutes/med/obuchenie/raspisanie/raspredelenie-nedel/',
    ),
    (
        'ped',
        'Институт педагогики',
        'https://www.tsutmb.ru/institutes/ped/obuchenie/raspisanie/raspredelenie-nedel/',
    ),
    (
        'law',
        'Институт права и национальной безопасности',
        'https://www.tsutmb.ru/institutes/law/obuchenie/raspisanie/'
        'raspisanie-nedel-po-chislitelyu-i-znamenatelyu/',
    ),
    (
        'history',
        'Факультет истории, политологии и филологии',
        'https://www.tsutmb.ru/institutes/history/obuchenie/raspisanie/raspisanie-nedel/',
    ),
    (
        'sport',
        'Факультет физической культуры и спорта',
        'https://www.tsutmb.ru/institutes/sport/obuchenie/raspisaniu/'
        'raspisanie_nedel_po_chislitelyu_i_znamenatelyu/',
    ),
)

DATE_RANGE_PATTERN = re.compile(
    r'(\d{2}\.\d{2}\.\d{4})\s*[-–—]\s*(\d{2}\.\d{2}\.\d{4})'
)

PARITY_LABELS: dict[str, str] = {
    'odd': 'нечётная',
    'even': 'чётная',
    'undefined': 'неделя не определена',
}


@dataclass(frozen=True)
class RawWeekCell:
    row_index: int
    parity: IntervalParity
    raw_text: str
    start_date: date | None
    end_date: date | None
    error: str | None


class _HtmlTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._current_table: list[list[str]] | None = None
        self._current_row: list[str] | None = None
        self._current_cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == 'table':
            self._current_table = []
        elif tag == 'tr' and self._current_table is not None:
            self._current_row = []
        elif tag in ('td', 'th') and self._current_row is not None:
            self._current_cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ('td', 'th') and self._current_cell is not None and self._current_row is not None:
            self._current_row.append(' '.join(''.join(self._current_cell).split()))
            self._current_cell = None
        elif tag == 'tr' and self._current_row is not None and self._current_table is not None:
            if any(self._current_row):
                self._current_table.append(self._current_row)
            self._current_row = None
        elif tag == 'table' and self._current_table is not None:
            if self._current_table:
                self.tables.append(self._current_table)
            self._current_table = None

    def handle_data(self, data: str) -> None:
        if self._current_cell is not None:
            self._current_cell.append(data)


def extract_html_tables(html: str) -> list[list[list[str]]]:
    parser = _HtmlTableParser()
    parser.feed(html)
    return parser.tables


def _parse_ru_date(value: str) -> date | None:
    try:
        return datetime.strptime(value, '%d.%m.%Y').date()
    except ValueError:
        return None


def _parse_week_cell(row_index: int, parity: IntervalParity, raw_text: str) -> RawWeekCell:
    cleaned = ' '.join(raw_text.split())
    match = DATE_RANGE_PATTERN.search(cleaned)
    if not match:
        return RawWeekCell(
            row_index=row_index,
            parity=parity,
            raw_text=cleaned,
            start_date=None,
            end_date=None,
            error='не распознан диапазон дат',
        )
    start_dt = _parse_ru_date(match.group(1))
    end_dt = _parse_ru_date(match.group(2))
    if start_dt is None or end_dt is None:
        return RawWeekCell(
            row_index=row_index,
            parity=parity,
            raw_text=cleaned,
            start_date=start_dt,
            end_date=end_dt,
            error='некорректная календарная дата',
        )
    if start_dt > end_dt:
        return RawWeekCell(
            row_index=row_index,
            parity=parity,
            raw_text=cleaned,
            start_date=start_dt,
            end_date=end_dt,
            error='дата начала позже даты окончания',
        )
    return RawWeekCell(
        row_index=row_index,
        parity=parity,
        raw_text=cleaned,
        start_date=start_dt,
        end_date=end_dt,
        error=None,
    )


def _find_week_table(tables: list[list[list[str]]]) -> list[list[str]] | None:
    for table in tables:
        if not table:
            continue
        header_text = ' '.join(table[0]).lower()
        if 'числител' in header_text and 'знаменател' in header_text:
            return table
    return None


def parse_week_table_cells(html: str) -> list[RawWeekCell]:
    tables = extract_html_tables(html)
    table = _find_week_table(tables)
    if table is None:
        return []
    header = [cell.lower() for cell in table[0]]
    odd_col = next((i for i, cell in enumerate(header) if 'числител' in cell), 0)
    even_col = next((i for i, cell in enumerate(header) if 'знаменател' in cell), 1)
    cells: list[RawWeekCell] = []
    for row_index, row in enumerate(table[1:], start=1):
        for col_index, parity in ((odd_col, 'odd'), (even_col, 'even')):
            if col_index >= len(row):
                continue
            text = row[col_index].strip()
            if not text:
                continue
            typed_parity: IntervalParity = 'odd' if parity == 'odd' else 'even'
            cells.append(_parse_week_cell(row_index, typed_parity, text))
    return cells


def parse_institute_week_grid(
    html: str,
    source_url: str = INSTITUTE_WEEKS_URL,
) -> tuple[list[WeekInterval], list[WeekAnomaly], list[RawWeekCell]]:
    raw_cells = parse_week_table_cells(html)
    intervals: list[WeekInterval] = []
    anomalies: list[WeekAnomaly] = []
    for cell in raw_cells:
        if cell.error is not None or cell.start_date is None or cell.end_date is None:
            anomalies.append(
                WeekAnomaly(
                    parity=cell.parity,
                    raw_text=cell.raw_text,
                    reason=cell.error or 'некорректный интервал',
                    source_url=source_url,
                )
            )
            continue
        if cell.end_date.weekday() != 6:
            anomalies.append(
                WeekAnomaly(
                    parity=cell.parity,
                    raw_text=cell.raw_text,
                    reason='интервал не закрывается воскресеньем',
                    source_url=source_url,
                )
            )
        intervals.append(
            WeekInterval(
                start_date=cell.start_date,
                end_date=cell.end_date,
                parity=cell.parity,
                raw_text=cell.raw_text,
                source_url=source_url,
            )
        )
    intervals.sort(key=lambda item: item.start_date)
    return intervals, anomalies, raw_cells


def compare_week_grids(
    institute_cells: list[RawWeekCell],
    subdivision_name: str,
    subdivision_url: str,
    other_cells: list[RawWeekCell],
) -> list[WeekDiscrepancy]:
    discrepancies: list[WeekDiscrepancy] = []
    if not other_cells:
        discrepancies.append(
            WeekDiscrepancy(
                subdivision_name=subdivision_name,
                subdivision_url=subdivision_url,
                parity='odd',
                row_index=0,
                institute_raw=None,
                other_raw=None,
                reason='таблица сетки недель не найдена на странице подразделения',
            )
        )
        return discrepancies

    inst_map: dict[tuple[int, IntervalParity], RawWeekCell] = {
        (cell.row_index, cell.parity): cell for cell in institute_cells
    }
    other_map: dict[tuple[int, IntervalParity], RawWeekCell] = {
        (cell.row_index, cell.parity): cell for cell in other_cells
    }
    all_keys = sorted(set(inst_map) | set(other_map))
    for row_index, parity in all_keys:
        inst_cell = inst_map.get((row_index, parity))
        other_cell = other_map.get((row_index, parity))
        if inst_cell is None and other_cell is not None:
            discrepancies.append(
                WeekDiscrepancy(
                    subdivision_name=subdivision_name,
                    subdivision_url=subdivision_url,
                    parity=parity,
                    row_index=row_index,
                    institute_raw=None,
                    other_raw=other_cell.raw_text,
                    reason='дополнительный интервал в сетке другого подразделения',
                )
            )
            continue
        if inst_cell is not None and other_cell is None:
            discrepancies.append(
                WeekDiscrepancy(
                    subdivision_name=subdivision_name,
                    subdivision_url=subdivision_url,
                    parity=parity,
                    row_index=row_index,
                    institute_raw=inst_cell.raw_text,
                    other_raw=None,
                    reason='интервал отсутствует в сетке другого подразделения',
                )
            )
            continue
        assert inst_cell is not None and other_cell is not None
        if (
            inst_cell.start_date != other_cell.start_date
            or inst_cell.end_date != other_cell.end_date
            or inst_cell.error != other_cell.error
        ):
            reason = 'несовпадение границ интервала'
            if inst_cell.error and not other_cell.error:
                reason = (
                    f'ошибка в таблице института ({inst_cell.error}) '
                    'при валидном интервале у подразделения'
                )
            elif other_cell.error and not inst_cell.error:
                reason = f'ошибка в таблице подразделения ({other_cell.error})'
            discrepancies.append(
                WeekDiscrepancy(
                    subdivision_name=subdivision_name,
                    subdivision_url=subdivision_url,
                    parity=parity,
                    row_index=row_index,
                    institute_raw=inst_cell.raw_text,
                    other_raw=other_cell.raw_text,
                    reason=reason,
                )
            )
    return discrepancies


def resolve_week_parity(
    target_date: date,
    intervals: list[WeekInterval],
) -> DateParityResult:
    for interval in intervals:
        if interval.start_date <= target_date <= interval.end_date:
            return DateParityResult(
                target_date=target_date,
                status=interval.parity,
                label=PARITY_LABELS[interval.parity],
                interval=interval,
            )
    return DateParityResult(
        target_date=target_date,
        status='undefined',
        label=PARITY_LABELS['undefined'],
        interval=None,
    )


def collect_week_grid(
    raw_dir: Path,
    institute_url: str = INSTITUTE_WEEKS_URL,
    other_sources: tuple[tuple[str, str, str], ...] = OTHER_SUBDIVISION_WEEK_SOURCES,
    fetcher: BytesFetcher | None = None,
    force_download: bool = False,
    collected_at: datetime | None = None,
) -> WeekGridData:
    pages_dir = raw_dir / 'pages'
    pages_dir.mkdir(parents=True, exist_ok=True)
    loader = fetcher or default_fetch_bytes
    timestamp = collected_at or datetime.now(timezone.utc)

    inst_path = pages_dir / 'weeks_institute.html'
    if inst_path.exists() and not force_download:
        inst_html = inst_path.read_text(encoding='utf-8')
    else:
        inst_html = default_fetch_html(institute_url, loader)
        inst_path.write_text(inst_html, encoding='utf-8')

    intervals, anomalies, institute_cells = parse_institute_week_grid(inst_html, institute_url)

    discrepancies: list[WeekDiscrepancy] = []
    for slug, name, url in other_sources:
        other_path = pages_dir / f'weeks_{slug}.html'
        try:
            if other_path.exists() and not force_download:
                other_html = other_path.read_text(encoding='utf-8')
            else:
                other_html = default_fetch_html(url, loader)
                other_path.write_text(other_html, encoding='utf-8')
            other_cells = parse_week_table_cells(other_html)
            discrepancies.extend(
                compare_week_grids(
                    institute_cells=institute_cells,
                    subdivision_name=name,
                    subdivision_url=url,
                    other_cells=other_cells,
                )
            )
        except Exception as exc:
            discrepancies.append(
                WeekDiscrepancy(
                    subdivision_name=name,
                    subdivision_url=url,
                    parity='odd',
                    row_index=0,
                    institute_raw=None,
                    other_raw=None,
                    reason=f'не удалось загрузить сетку подразделения: {exc}',
                )
            )

    return WeekGridData(
        source_url=institute_url,
        collected_at=timestamp,
        intervals=intervals,
        anomalies=anomalies,
        discrepancies=discrepancies,
    )
