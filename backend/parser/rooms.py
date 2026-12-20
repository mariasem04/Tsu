import re

from backend.parser.models import AddressStatus, BuildingRecord, RoomInfo

SHORT_RUSSIAN_WORDS = frozenset(
    {
        'в',
        'во',
        'до',
        'за',
        'из',
        'к',
        'ко',
        'на',
        'не',
        'но',
        'о',
        'об',
        'от',
        'по',
        'с',
        'со',
        'у',
        'и',
    }
)

DASH_CHARS_PATTERN = re.compile(r'[\s\-–—−]+')
BUILDING_CODE_PATTERN = re.compile(
    r'(?:^|[\s\-–—−,(])(?:[КкKk]|корп\.?|корпус)\s*(\d+)\b'
)
ROOM_WITH_BUILDING_PATTERN = re.compile(
    r'^\s*([0-9A-Za-zА-Яа-яЁё/.]+?)\s*(?:[-–—−]|\s)+\s*(?:[КкKk]|корп\.?|корпус)\s*(\d+)\s*$'
)
ONLY_ROOM_NUMBER_PATTERN = re.compile(r'^\s*(\d+[А-Яа-яЁёA-Za-z]?)\s*$')
LEADING_ROOM_NUMBER_PATTERN = re.compile(r'^\s*(\d+[А-Яа-яЁёA-Za-z]?)(?:\s*[-–—−]|\s|$)')


def clean_room_raw_text(raw_room: str) -> str:
    lines = [line.strip() for line in raw_room.splitlines() if line.strip()]
    if not lines:
        return ''
    merged = lines[0]
    for next_line in lines[1:]:
        parts = next_line.split(' ', 1)
        first_token = parts[0].rstrip('-–—−.,')
        rest = parts[1].lstrip() if len(parts) > 1 else ''
        is_preposition = (
            first_token in SHORT_RUSSIAN_WORDS and bool(rest) and rest[0].isalpha()
        )
        is_wrapped_tail = (
            bool(merged)
            and merged[-1].isalpha()
            and bool(first_token)
            and first_token.islower()
            and len(first_token) <= 2
            and not is_preposition
            and not next_line.startswith('-')
        )
        if is_wrapped_tail:
            merged = f'{merged}{next_line}'
        else:
            merged = f'{merged} {next_line}'
    return ' '.join(merged.split())


def normalize_room_code(raw_code: str) -> str:
    cleaned = clean_room_raw_text(raw_code).lower()
    cleaned = re.sub(r'k(?=\d)', 'к', cleaned)
    cleaned = re.sub(r'(?:корпус|корп\.?)\s*(?=\d)', 'к', cleaned)
    return DASH_CHARS_PATTERN.sub('', cleaned)


def extract_room_and_building(raw_code: str) -> tuple[str | None, int | None]:
    cleaned = clean_room_raw_text(raw_code)
    if not cleaned:
        return None, None
    full_match = ROOM_WITH_BUILDING_PATTERN.match(cleaned)
    if full_match:
        return full_match.group(1), int(full_match.group(2))
    building_match = BUILDING_CODE_PATTERN.search(cleaned)
    building_number = int(building_match.group(1)) if building_match else None
    room_match = LEADING_ROOM_NUMBER_PATTERN.match(cleaned)
    room_number = room_match.group(1) if room_match else None
    return room_number, building_number


def resolve_room_info(
    raw_room: str | None,
    buildings_by_number: dict[int, BuildingRecord],
) -> RoomInfo | None:
    if raw_room is None:
        return None
    cleaned = clean_room_raw_text(raw_room)
    if not cleaned:
        return None
    normalized = normalize_room_code(cleaned)
    room_number, building_number = extract_room_and_building(cleaned)
    if building_number is not None and building_number in buildings_by_number:
        building = buildings_by_number[building_number]
        return RoomInfo(
            raw_code=cleaned,
            normalized_code=normalized,
            room_number=room_number,
            building_number=building.building_number,
            building_label=building.label,
            building_address=building.address,
            address_status=building.address_status,
            building_matched=True,
        )
    status: AddressStatus = 'unknown_building' if building_number is not None else 'not_applicable'
    return RoomInfo(
        raw_code=cleaned,
        normalized_code=normalized,
        room_number=room_number,
        building_number=None,
        building_label=None,
        building_address=None,
        address_status=status,
        building_matched=False,
    )


def matches_room_query(room: RoomInfo, query: str) -> bool:
    stripped = query.strip()
    if not stripped:
        return False
    only_number = ONLY_ROOM_NUMBER_PATTERN.match(stripped)
    if only_number and room.room_number is not None:
        return room.room_number.lower() == only_number.group(1).lower()
    normalized_query = normalize_room_code(stripped)
    if not normalized_query:
        return False
    return normalized_query == room.normalized_code
