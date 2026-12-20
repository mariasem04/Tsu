from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

WeekParity = Literal['odd', 'even', 'both']
IntervalParity = Literal['odd', 'even']
DateParityStatus = Literal['odd', 'even', 'undefined']
FileStatus = Literal['ok', 'download_error', 'open_error', 'no_text_layer', 'corrupted']
AddressStatus = Literal['found', 'missing_address', 'unknown_building', 'not_applicable']
CellStatus = Literal['parsed', 'empty', 'deferred']


class SourceFileMeta(BaseModel):
    file_id: str
    faculty: str
    faculty_slug: str
    education_level: str
    group_code: str
    source_url: str
    local_filename: str | None = None
    collected_at: datetime
    status: FileStatus
    error_reason: str | None = None
    sha256: str | None = None
    file_size_bytes: int | None = None
    page_count: int | None = None


class RejectedFileRecord(BaseModel):
    file_id: str
    faculty: str
    group_code: str
    source_url: str
    local_filename: str | None = None
    collected_at: datetime
    status: FileStatus
    reason: str
    sha256: str | None = None


class WeekInterval(BaseModel):
    start_date: date
    end_date: date
    parity: IntervalParity
    raw_text: str
    source_url: str


class WeekAnomaly(BaseModel):
    parity: IntervalParity
    raw_text: str
    reason: str
    source_url: str


class WeekDiscrepancy(BaseModel):
    subdivision_name: str
    subdivision_url: str
    parity: IntervalParity
    row_index: int
    institute_raw: str | None = None
    other_raw: str | None = None
    reason: str


class WeekGridData(BaseModel):
    source_url: str
    collected_at: datetime
    intervals: list[WeekInterval] = Field(default_factory=list)
    anomalies: list[WeekAnomaly] = Field(default_factory=list)
    discrepancies: list[WeekDiscrepancy] = Field(default_factory=list)


class DateParityResult(BaseModel):
    target_date: date
    status: DateParityStatus
    label: str
    interval: WeekInterval | None = None


class BellSlot(BaseModel):
    pair_number: int
    start_time: str
    end_time: str
    raw_text: str


class BellScheduleData(BaseModel):
    source_url: str
    collected_at: datetime
    slots: list[BellSlot] = Field(default_factory=list)


class BuildingRecord(BaseModel):
    building_number: int
    label: str
    address: str
    address_status: AddressStatus
    department_name: str | None = None
    raw_building: str
    raw_address: str


class BuildingsData(BaseModel):
    source_url: str
    collected_at: datetime
    buildings: list[BuildingRecord] = Field(default_factory=list)


class RoomInfo(BaseModel):
    raw_code: str
    normalized_code: str
    room_number: str | None = None
    building_number: int | None = None
    building_label: str | None = None
    building_address: str | None = None
    address_status: AddressStatus
    building_matched: bool


class ScheduleCell(BaseModel):
    source_file_id: str
    page_number: int
    row_index: int
    day_of_week: str | None = None
    lesson_date: date | None = None
    pair_number_raw: str | None = None
    raw_text: str
    raw_room: str | None = None
    status: CellStatus
    defer_reason: str | None = None


class LessonRecord(BaseModel):
    lesson_id: str
    source_file_id: str
    source_url: str
    faculty: str
    education_level: str
    group_code: str
    day_of_week: str
    weekday_index: int
    lesson_date: date | None = None
    week_parity: WeekParity
    pair_number: int
    start_time: str | None = None
    end_time: str | None = None
    subject: str
    lesson_type: str | None = None
    teacher: str | None = None
    subgroup: str | None = None
    room: RoomInfo | None = None
    raw_cell_text: str


class DeferredCellRecord(BaseModel):
    source_file_id: str
    source_url: str
    faculty: str
    group_code: str
    page_number: int
    row_index: int
    day_of_week: str | None = None
    lesson_date: date | None = None
    pair_number_raw: str | None = None
    raw_text: str
    raw_room: str | None = None
    reason: str
    details: str | None = None


class GroupSummary(BaseModel):
    group_code: str
    faculty: str
    faculty_slug: str
    education_level: str
    source_file_id: str
    source_url: str
    lessons_count: int
    deferred_cells_count: int


class QaReport(BaseModel):
    collected_at: datetime
    rejected_files_count: int
    deferred_cells_count: int
    deferred_by_reason: dict[str, int] = Field(default_factory=dict)
    deferred_cells: list[DeferredCellRecord] = Field(default_factory=list)


class ParseSummary(BaseModel):
    collected_at: datetime
    total_discovered_files: int
    files_ok: int
    files_rejected: int
    total_groups: int
    total_lessons: int
    total_deferred_cells: int
    week_intervals_count: int
    week_anomalies_count: int
    week_discrepancies_count: int
    bell_slots_count: int
    buildings_count: int
