from backend.parser.references import (
    MISSING_ADDRESS_TEXT,
    lookup_bell_slot,
    parse_bell_schedule,
    parse_buildings_table,
)

SAMPLE_BELLS_HTML = (
    '<table>'
    '<tr><th>Высшее образование</th><th>Среднее профессиональное образование</th></tr>'
    '<tr><td>1 пара 9.00 - 10.30</td><td>1 урок 8:30 - 9:15</td></tr>'
    '<tr><td>2 пара 10.40 - 12.10</td><td>2 урок 9:25 - 10:10</td></tr>'
    '<tr><td>3 пара 12.30 - 14.00</td><td>3 урок 10:20 - 11:05</td></tr>'
    '<tr><td>4 пара 14.10 - 15.40</td><td>4 урок 11:25 - 12:10</td></tr>'
    '<tr><td>5 пара 15.50 - 17.20</td><td>5 урок 12:20 - 13:05</td></tr>'
    '<tr><td>6 пара 17.30 - 19.00</td><td>6 урок 13:15 - 14:00</td></tr>'
    '<tr><td>7 пара 19.10 - 20.40</td><td>7 урок 14:10 - 14:55</td></tr>'
    '<tr><td>8 пара 20.50 - 22.20</td><td>8 урок 15:05 - 15:50</td></tr>'
    '</table>'
)

SAMPLE_BUILDINGS_HTML = (
    '<table>'
    '<tr><th>Учебный корпус</th><th>Адрес</th><th>Наименование структурного подразделения</th></tr>'
    '<tr><td>№ 4</td><td>ул. Советская, д.6</td><td>Институт экономики</td></tr>'
    '<tr><td>№ 9</td><td>ул. Советская, д.181и</td><td>Институт педагогики</td></tr>'
    '<tr><td>№ 12</td><td></td><td>Новый корпус</td></tr>'
    '</table>'
)


def test_parse_bell_schedule_keeps_only_pairs_1_to_7() -> None:
    data = parse_bell_schedule(SAMPLE_BELLS_HTML)
    assert len(data.slots) == 7
    assert data.slots[0].pair_number == 1
    assert data.slots[0].start_time == '09:00'
    assert data.slots[0].end_time == '10:30'
    assert data.slots[6].pair_number == 7
    assert data.slots[6].start_time == '19:10'
    assert data.slots[6].end_time == '20:40'

    assert lookup_bell_slot(3, data.slots) is not None
    assert lookup_bell_slot(0, data.slots) is None
    assert lookup_bell_slot(8, data.slots) is None


def test_parse_buildings_table_handles_found_and_missing_address() -> None:
    data = parse_buildings_table(SAMPLE_BUILDINGS_HTML)
    assert len(data.buildings) == 3

    b4 = data.buildings[0]
    assert b4.building_number == 4
    assert b4.label == '№ 4'
    assert b4.address == 'ул. Советская, д.6'
    assert b4.address_status == 'found'

    b9 = data.buildings[1]
    assert b9.building_number == 9
    assert b9.label == '№ 9'

    b12 = data.buildings[2]
    assert b12.building_number == 12
    assert b12.address == MISSING_ADDRESS_TEXT
    assert b12.address_status == 'missing_address'
