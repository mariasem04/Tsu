from backend.parser.models import BuildingRecord
from backend.parser.references import MISSING_ADDRESS_TEXT
from backend.parser.rooms import (
    clean_room_raw_text,
    matches_room_query,
    normalize_room_code,
    resolve_room_info,
)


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
        9: BuildingRecord(
            building_number=9,
            label='№ 9',
            address='ул. Советская, д.181и',
            address_status='found',
            department_name='ИП',
            raw_building='№ 9',
            raw_address='ул. Советская, д.181и',
        ),
        12: BuildingRecord(
            building_number=12,
            label='№ 12',
            address=MISSING_ADDRESS_TEXT,
            address_status='missing_address',
            department_name='Корпус без адреса',
            raw_building='№ 12',
            raw_address='',
        ),
    }


def test_normalize_room_code_ignores_spaces_and_hyphens() -> None:
    assert normalize_room_code('501 - К9') == normalize_room_code('501-К9')
    assert normalize_room_code('501 - К9') == normalize_room_code('501  К9')
    assert normalize_room_code('501 - К9') == normalize_room_code('501-K9')
    assert normalize_room_code('501 - К9') == '501к9'


def test_clean_room_raw_text_joins_midword_pdf_wraps() -> None:
    assert clean_room_raw_text('303 -\nТехнопар\nк -\nМеркури\nй') == '303 - Технопарк - Меркурий'
    assert (
        clean_room_raw_text('Тренажерны\nй зал -\nАтлетико\nЮГ')
        == 'Тренажерный зал - Атлетико ЮГ'
    )
    assert clean_room_raw_text('Откр.стадио\nн') == 'Откр.стадион'
    assert clean_room_raw_text('303 - БМ\n- ТП') == '303 - БМ - ТП'


def test_resolve_room_info_matches_building_and_handles_edge_cases() -> None:
    buildings = _sample_buildings()

    r_ok = resolve_room_info('501 - К9', buildings)
    assert r_ok is not None
    assert r_ok.building_matched is True
    assert r_ok.building_number == 9
    assert r_ok.building_label == '№ 9'
    assert r_ok.building_address == 'ул. Советская, д.181и'
    assert r_ok.address_status == 'found'
    assert r_ok.room_number == '501'

    r_no_addr = resolve_room_info('204-К12', buildings)
    assert r_no_addr is not None
    assert r_no_addr.building_matched is True
    assert r_no_addr.building_label == '№ 12'
    assert r_no_addr.building_address == MISSING_ADDRESS_TEXT
    assert r_no_addr.address_status == 'missing_address'

    r_unknown = resolve_room_info('305 - К8', buildings)
    assert r_unknown is not None
    assert r_unknown.building_matched is False
    assert r_unknown.building_number is None
    assert r_unknown.building_label is None
    assert r_unknown.raw_code == '305 - К8'
    assert r_unknown.address_status == 'unknown_building'

    r_moodle = resolve_room_info('СДО Moodle', buildings)
    assert r_moodle is not None
    assert r_moodle.building_matched is False
    assert r_moodle.raw_code == 'СДО Moodle'
    assert r_moodle.address_status == 'not_applicable'


def test_matches_room_query_supports_full_code_and_room_number_only() -> None:
    buildings = _sample_buildings()
    room_k4 = resolve_room_info('501 - К4', buildings)
    room_k9 = resolve_room_info('501-К9', buildings)
    assert room_k4 is not None and room_k9 is not None

    assert matches_room_query(room_k9, '501 - К9') is True
    assert matches_room_query(room_k9, '501-К9') is True
    assert matches_room_query(room_k4, '501-К9') is False

    assert matches_room_query(room_k4, '501') is True
    assert matches_room_query(room_k9, '501') is True
    assert matches_room_query(room_k4, '502') is False
