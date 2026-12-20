import re
from datetime import datetime, timezone
from pathlib import Path

from backend.parser.fetcher import BytesFetcher, default_fetch_bytes, default_fetch_html
from backend.parser.models import (
    AddressStatus,
    BellScheduleData,
    BellSlot,
    BuildingRecord,
    BuildingsData,
)
from backend.parser.weeks import extract_html_tables

BELLS_URL = 'https://www.tsutmb.ru/institutes/culture/obuchenie/raspisanie/raspisanie-zvonkov/'
BUILDINGS_URL = (
    'https://www.tsutmb.ru/institutes/culture/obuchenie/raspisanie/svedeniya-po-korpusam-universiteta/'
)
MISSING_ADDRESS_TEXT = 'адрес на сайте корпусов не найден'

BELL_SLOT_PATTERN = re.compile(
    r'(\d+)\s*пара\D*(\d{1,2})[.:](\d{2})\s*[-–—]\s*(\d{1,2})[.:](\d{2})',
    re.IGNORECASE,
)
BUILDING_NUMBER_PATTERN = re.compile(r'(?:№|N|№\s*)?\s*(\d+)')


def _format_hhmm(hour_str: str, minute_str: str) -> str:
    return f'{int(hour_str):02d}:{int(minute_str):02d}'


def parse_bell_schedule(
    html: str,
    source_url: str = BELLS_URL,
    collected_at: datetime | None = None,
) -> BellScheduleData:
    tables = extract_html_tables(html)
    slots_by_number: dict[int, BellSlot] = {}
    for table in tables:
        if not table:
            continue
        header = [cell.lower() for cell in table[0]]
        higher_col = next(
            (idx for idx, cell in enumerate(header) if 'высш' in cell),
            0,
        )
        start_row = 1 if any('образован' in cell or 'пара' in cell for cell in header) else 0
        for row in table[start_row:]:
            if higher_col >= len(row):
                continue
            cell_text = row[higher_col].strip()
            match = BELL_SLOT_PATTERN.search(cell_text)
            if not match:
                continue
            pair_number = int(match.group(1))
            if not 1 <= pair_number <= 7:
                continue
            slots_by_number[pair_number] = BellSlot(
                pair_number=pair_number,
                start_time=_format_hhmm(match.group(2), match.group(3)),
                end_time=_format_hhmm(match.group(4), match.group(5)),
                raw_text=cell_text,
            )
    slots = [slots_by_number[num] for num in sorted(slots_by_number)]
    return BellScheduleData(
        source_url=source_url,
        collected_at=collected_at or datetime.now(timezone.utc),
        slots=slots,
    )


def lookup_bell_slot(pair_number: int, slots: list[BellSlot]) -> BellSlot | None:
    if not 1 <= pair_number <= 7:
        return None
    for slot in slots:
        if slot.pair_number == pair_number:
            return slot
    return None


def parse_buildings_table(
    html: str,
    source_url: str = BUILDINGS_URL,
    collected_at: datetime | None = None,
) -> BuildingsData:
    tables = extract_html_tables(html)
    records_by_number: dict[int, BuildingRecord] = {}
    for table in tables:
        if not table:
            continue
        header = [cell.lower() for cell in table[0]]
        if not any('корпус' in cell for cell in header):
            continue
        bldg_col = next((i for i, c in enumerate(header) if 'корпус' in c), 0)
        addr_col = next((i for i, c in enumerate(header) if 'адрес' in c), 1)
        dept_col = next((i for i, c in enumerate(header) if 'подразделен' in c or 'наимен' in c), 2)
        for row in table[1:]:
            if bldg_col >= len(row):
                continue
            raw_building = row[bldg_col].strip()
            match = BUILDING_NUMBER_PATTERN.search(raw_building)
            if not match:
                continue
            building_number = int(match.group(1))
            raw_address = row[addr_col].strip() if addr_col < len(row) else ''
            department = row[dept_col].strip() if dept_col < len(row) else ''
            cleaned_address = raw_address.strip('-–— ')
            if cleaned_address:
                address = raw_address
                address_status: AddressStatus = 'found'
            else:
                address = MISSING_ADDRESS_TEXT
                address_status = 'missing_address'
            records_by_number[building_number] = BuildingRecord(
                building_number=building_number,
                label=f'№ {building_number}',
                address=address,
                address_status=address_status,
                department_name=department or None,
                raw_building=raw_building,
                raw_address=raw_address,
            )
    buildings = [records_by_number[num] for num in sorted(records_by_number)]
    return BuildingsData(
        source_url=source_url,
        collected_at=collected_at or datetime.now(timezone.utc),
        buildings=buildings,
    )


def collect_bell_schedule(
    raw_dir: Path,
    source_url: str = BELLS_URL,
    fetcher: BytesFetcher | None = None,
    force_download: bool = False,
    collected_at: datetime | None = None,
) -> BellScheduleData:
    pages_dir = raw_dir / 'pages'
    pages_dir.mkdir(parents=True, exist_ok=True)
    loader = fetcher or default_fetch_bytes
    page_path = pages_dir / 'raspisanie_zvonkov.html'
    if page_path.exists() and not force_download:
        html = page_path.read_text(encoding='utf-8')
    else:
        html = default_fetch_html(source_url, loader)
        page_path.write_text(html, encoding='utf-8')
    return parse_bell_schedule(html, source_url=source_url, collected_at=collected_at)


def collect_buildings(
    raw_dir: Path,
    source_url: str = BUILDINGS_URL,
    fetcher: BytesFetcher | None = None,
    force_download: bool = False,
    collected_at: datetime | None = None,
) -> BuildingsData:
    pages_dir = raw_dir / 'pages'
    pages_dir.mkdir(parents=True, exist_ok=True)
    loader = fetcher or default_fetch_bytes
    page_path = pages_dir / 'svedeniya_po_korpusam.html'
    if page_path.exists() and not force_download:
        html = page_path.read_text(encoding='utf-8')
    else:
        html = default_fetch_html(source_url, loader)
        page_path.write_text(html, encoding='utf-8')
    return parse_buildings_table(html, source_url=source_url, collected_at=collected_at)
